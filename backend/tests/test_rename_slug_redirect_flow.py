"""Umbenennen von News, Events und Turnieren (#2608): die Adresse folgt dem Titel, die alte leitet weiter.

Geprüft über die echten Routen, genau so, wie die Masken speichern:

- Titel bzw. Name ändern (mit oder ohne den alten Slug im selben Speichern) → der Server baut den Slug neu aus dem Titel
  und merkt sich den alten in ``slug_history``.
- ``GET /api/<art>/<alter-slug>`` antwortet mit 301 auf ``/api/<art>/<neuer-slug>``; der neue liefert das Objekt.
- Die Link-Vorschau (``/api/seo/meta``, ``/api/seo/preview``), über die Website und Crawler alte Links auflösen, nennt die
  neue Adresse.
- Mehrfach umbenannt: jede frühere Adresse führt auf die heutige; zurück auf einen alten Namen gibt keine Schleife.
- Ein selbst gesetzter Slug gilt; ein belegter Name bekommt ``-2``.

Alle Namen sind erfunden.
"""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402


@pytest_asyncio.fixture
async def flow(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


# ------------------------------------------------------------------ Aufbau je Art
async def _event(flow, slug: str, name: str) -> dict:
    doc = {
        "id": new_id(), "slug": slug, "name": name, "status": "scheduled", "visibility": "public", "event_type": "general",
        "start_date": "2030-04-10T09:00:00+00:00", "end_date": "2030-04-10T18:00:00+00:00", "location": "Gemeindesaal Quarnbach",
        "description": f"Beschreibung {name}",
    }
    await flow.db.events.insert_one(dict(doc))
    return doc


async def _news(flow, slug: str, title: str) -> dict:
    doc = {
        "id": new_id(), "slug": slug, "title": title, "excerpt": "Kurz.", "content": "Text", "published": True,
        "published_at": "2026-09-01T10:00:00+00:00", "created_at": "2026-09-01T10:00:00+00:00", "visibility": "public",
        "category": "events",
    }
    await flow.db.news_posts.insert_one(dict(doc))
    return doc


async def _tournament(flow, slug: str, title: str) -> dict:
    return await flow.create_tournament(slug=slug, title=title)


# Art: (Aufbau, API-Pfad, öffentlicher Pfad, Feld für den Titel)
KINDS = {
    "events": (_event, "/api/events", "/events", "name"),
    "news": (_news, "/api/news", "/news", "title"),
    "tournaments": (_tournament, "/api/tournaments", "/tournaments", "title"),
}


async def _staff(flow) -> dict:
    # Superadmin darf alle drei Masken speichern (Redaktion, Turnierleitung).
    return await flow.add_user(role="superadmin", name="Leitung Fennoweg")


async def _rename(flow, kind: str, item: dict, title: str, **extra) -> dict:
    _, api, _, field = KINDS[kind]
    res = await flow.patch(f"{api}/{item['id']}", json={field: title, **extra})
    assert res.status_code == 200, res.text
    return await getattr(flow.db, {"events": "events", "news": "news_posts", "tournaments": "tournaments"}[kind]).find_one(
        {"id": item["id"]}, {"_id": 0})


async def _assert_redirects(flow, kind: str, old_slug: str, new_slug: str, item_id: str) -> None:
    _, api, public, _ = KINDS[kind]
    old = await flow.get(f"{api}/{old_slug}")
    assert old.status_code == 301, (kind, old_slug, old.status_code, old.text)
    assert old.headers["location"] == f"{api}/{new_slug}"
    current = await flow.get(old.headers["location"])
    assert current.status_code == 200, current.text
    assert current.json()["id"] == item_id and current.json()["slug"] == new_slug
    meta = (await flow.get("/api/seo/meta", params={"path": f"{public}/{old_slug}"})).json()
    assert meta["redirect"].endswith(f"{public}/{new_slug}"), meta
    preview = await flow.get("/api/seo/preview", params={"path": f"{public}/{old_slug}"})
    assert preview.status_code == 301 and preview.headers["location"].endswith(f"{public}/{new_slug}")
    # Die neue Adresse selbst leitet nicht weiter.
    assert "redirect" not in (await flow.get("/api/seo/meta", params={"path": f"{public}/{new_slug}"})).json()


# ------------------------------------------------------------------ Tests
@pytest.mark.asyncio
@pytest.mark.parametrize("kind", list(KINDS))
async def test_new_title_builds_new_address_and_old_one_redirects(flow, kind):
    build = KINDS[kind][0]
    item = await build(flow, "fruehjahrsabend-quarnbach", "Frühjahrsabend Quarnbach")
    flow.act_as(await _staff(flow))

    # So speichert die Maske: Titel geändert, der alte Slug geht unverändert mit.
    saved = await _rename(flow, kind, item, "Sommerabend Quarnbach", slug="fruehjahrsabend-quarnbach")
    assert saved["slug"] == "sommerabend-quarnbach"
    assert saved["slug_history"] == ["fruehjahrsabend-quarnbach"]

    flow.act_as(None)
    await _assert_redirects(flow, kind, "fruehjahrsabend-quarnbach", "sommerabend-quarnbach", item["id"])


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", list(KINDS))
async def test_every_earlier_address_leads_to_the_current_one_without_loops(flow, kind):
    build = KINDS[kind][0]
    item = await build(flow, "zetakorn-cup", "Zetakorn Cup")
    flow.act_as(await _staff(flow))

    # Nur der Titel (ohne Slug) - etwa über die Schnittstelle oder den Inhalte-Helfer.
    assert (await _rename(flow, kind, item, "Zetakorn Masters"))["slug"] == "zetakorn-masters"
    third = await _rename(flow, kind, item, "Zetakorn Finale")
    assert third["slug"] == "zetakorn-finale"
    assert third["slug_history"] == ["zetakorn-masters", "zetakorn-cup"]

    flow.act_as(None)
    for old in ("zetakorn-cup", "zetakorn-masters"):
        await _assert_redirects(flow, kind, old, "zetakorn-finale", item["id"])

    # Zurück auf den ersten Namen: der Slug gilt wieder, steht nicht mehr in der Historie - keine Schleife.
    flow.act_as(await _staff(flow))
    back = await _rename(flow, kind, item, "Zetakorn Cup")
    assert back["slug"] == "zetakorn-cup"
    assert back["slug_history"] == ["zetakorn-finale", "zetakorn-masters"]
    flow.act_as(None)
    direct = await flow.get(f"{KINDS[kind][1]}/zetakorn-cup")
    assert direct.status_code == 200 and direct.json()["id"] == item["id"]
    await _assert_redirects(flow, kind, "zetakorn-finale", "zetakorn-cup", item["id"])


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", list(KINDS))
async def test_own_slug_wins_and_taken_name_gets_a_number(flow, kind):
    build = KINDS[kind][0]
    item = await build(flow, "quibbel-abend", "Quibbel Abend")
    other = await build(flow, "wolpertix-nacht", "Wolpertix Nacht")
    flow.act_as(await _staff(flow))

    # Ein anderer Slug als der bisherige gilt so, wie er eingetragen ist (auch mit neuem Titel).
    own = await _rename(flow, kind, item, "Quibbel Abend 2030", slug="quibbel-2030")
    assert own["slug"] == "quibbel-2030" and own["slug_history"] == ["quibbel-abend"]

    # Derselbe Titel wie ein anderes Objekt der Art: die Adresse bekommt -2, das andere behält seine.
    taken = await _rename(flow, kind, item, "Wolpertix Nacht", slug="quibbel-2030")
    assert taken["slug"] == "wolpertix-nacht-2"
    assert taken["slug_history"] == ["quibbel-2030", "quibbel-abend"]

    flow.act_as(None)
    mine = await flow.get(f"{KINDS[kind][1]}/wolpertix-nacht")
    assert mine.status_code == 200 and mine.json()["id"] == other["id"]
    await _assert_redirects(flow, kind, "quibbel-abend", "wolpertix-nacht-2", item["id"])


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", list(KINDS))
async def test_old_address_taken_by_a_new_item_belongs_to_the_new_one(flow, kind):
    """Bekommt später ein anderes Objekt den alten Namen, gehört ihm die Adresse - die Weiterleitung endet dort."""
    build = KINDS[kind][0]
    item = await build(flow, "hallenkeller-lan", "Hallenkeller LAN")
    flow.act_as(await _staff(flow))
    await _rename(flow, kind, item, "Hallenkeller LAN Herbst")
    newcomer = await build(flow, "hallenkeller-lan", "Hallenkeller LAN")

    flow.act_as(None)
    res = await flow.get(f"{KINDS[kind][1]}/hallenkeller-lan")
    assert res.status_code == 200 and res.json()["id"] == newcomer["id"]
    meta = (await flow.get("/api/seo/meta", params={"path": f"{KINDS[kind][2]}/hallenkeller-lan"})).json()
    assert "redirect" not in meta


@pytest.mark.asyncio
async def test_unchanged_title_keeps_the_address(flow):
    """Speichern ohne neuen Titel (andere Felder) lässt Slug und Historie in Ruhe - für alle drei Arten."""
    flow.act_as(await _staff(flow))
    for kind, (build, api, _, _) in KINDS.items():
        item = await build(flow, f"ruhig-{kind}", f"Ruhig {kind}")
        extra = {"description": "Neu"} if kind != "news" else {"excerpt": "Neu"}
        res = await flow.patch(f"{api}/{item['id']}", json={"slug": f"ruhig-{kind}", **extra})
        assert res.status_code == 200, res.text
        stored = await getattr(flow.db, {"events": "events", "news": "news_posts", "tournaments": "tournaments"}[kind]).find_one(
            {"id": item["id"]}, {"_id": 0})
        assert stored["slug"] == f"ruhig-{kind}" and not stored.get("slug_history"), (kind, stored.get("slug_history"))
