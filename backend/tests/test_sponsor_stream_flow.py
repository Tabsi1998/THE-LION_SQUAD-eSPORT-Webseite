"""Haken „Im Stream zeigen“ (#2783): Das Stream-System des Vereins zeigt nur Sponsoren mit ``show_on_stream``.

Bestehende Sponsoren übernehmen einmalig ihren TV-Haken (so wie der Stream bisher zurückfiel), neue starten ohne Haken -
auch die Hauptsponsor-Stufe. ``/api/sponsors`` liefert das Feld für jeden Sponsor, auch für die aus Dolibarr.
Erfundene Firmen, keine echten Sponsoren."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import migrations  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def _sponsor(sid: str, **extra) -> dict:
    return {"id": sid, "name": f"Probefirma {sid}", "logo_url": f"/uploads/{sid}.png", "tier": "gold", "is_active": True, **extra}


@pytest.mark.asyncio
async def test_migration_copies_the_effective_tv_flag_once(flow):
    await flow.db.sponsors.insert_many([
        _sponsor("tv-an", show_on_tv=True),
        _sponsor("tv-aus", show_on_tv=False),
        _sponsor("haupt-vorgabe", tier="main"),  # kein Haken gesetzt: Hauptsponsor zeigt die Stufe am TV
        _sponsor("gold-vorgabe"),
        _sponsor("schon-gesetzt", show_on_tv=True, show_on_stream=False),
        _sponsor("dolibarr", tier="platinum", source="dolibarr", dolibarr_id=7),
    ])

    assert await migrations.migrate_sponsor_show_on_stream(flow.db) == "5 sponsors got show_on_stream"

    stored = {doc["id"]: doc.get("show_on_stream") for doc in await flow.db.sponsors.find({}, {"_id": 0}).to_list(None)}
    assert stored == {"tv-an": True, "tv-aus": False, "haupt-vorgabe": True, "gold-vorgabe": False,
                      "schon-gesetzt": False, "dolibarr": True}

    # Zweiter Lauf zieht nur Fehlendes nach - hier nichts.
    assert await migrations.migrate_sponsor_show_on_stream(flow.db) == "0 sponsors got show_on_stream"
    assert (25, "sponsor_show_on_stream", migrations.migrate_sponsor_show_on_stream) in migrations.MIGRATIONS


@pytest.mark.asyncio
async def test_new_sponsors_start_without_stream_and_the_flag_is_saved(flow):
    flow.act_as(await flow.add_staff())
    main = await flow.post("/api/sponsors", json={"name": "Probefirma Haupt", "tier": "main", "logo_url": "/uploads/haupt.png"})
    assert main.status_code == 200, main.text
    assert (main.json()["show_on_tv"], main.json()["show_on_stream"]) == (True, False)

    saved = await flow.patch(f"/api/sponsors/{main.json()['id']}", json={"show_on_stream": True})
    assert saved.status_code == 200, saved.text
    assert saved.json()["show_on_stream"] is True
    stored = await flow.db.sponsors.find_one({"id": main.json()["id"]}, {"_id": 0})
    assert stored["show_on_stream"] is True

    admin_rows = (await flow.get("/api/sponsors/admin")).json()
    assert [row["show_on_stream"] for row in admin_rows] == [True]


@pytest.mark.asyncio
async def test_public_list_delivers_the_flag_for_every_sponsor_and_filters_by_stream(flow):
    await flow.db.sponsors.insert_many([
        _sponsor("im-stream", show_on_stream=True),
        _sponsor("nur-tv", show_on_tv=True, show_on_stream=False),
        # Frisch aus Dolibarr angelegt, noch ohne Haken: das Feld kommt trotzdem, mit der Vorgabe ``false``.
        _sponsor("aus-dolibarr", tier="main", source="dolibarr", dolibarr_id=9),
    ])
    flow.act_as(None)

    rows = (await flow.get("/api/sponsors")).json()
    assert {row["id"]: row["show_on_stream"] for row in rows} == {"im-stream": True, "nur-tv": False, "aus-dolibarr": False}
    assert next(row for row in rows if row["id"] == "aus-dolibarr")["source"] == "dolibarr"

    stream = (await flow.get("/api/sponsors", params={"placement": "stream"})).json()
    assert [row["id"] for row in stream] == ["im-stream"]
