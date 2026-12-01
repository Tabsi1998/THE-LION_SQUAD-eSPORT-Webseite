"""Gespeicherte Akzentfarbe mit dem alten Standard (#2729) liest sich überall als Vereinsfarbe #23AAE1:
öffentliche Einstellungen, Verwaltung (das Formular speichert beim nächsten Sichern die neue), Web-Manifest.
Eine bewusst andere Farbe bleibt, wie sie ist. Gespeichert wird beim Lesen nichts."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services.brand_colors import BRAND_HEX, LEGACY_BRAND_HEX  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def _save_color(flow, color):
    await flow.db.settings.update_one({"id": "branding"}, {"$set": {"primary_color": color}}, upsert=True)


@pytest.mark.asyncio
async def test_alter_standard_liest_sich_als_vereinsfarbe(flow):
    admin = await flow.add_user(role="club_admin", name="admin")
    await _save_color(flow, LEGACY_BRAND_HEX.lower())

    assert (await flow.get("/api/settings/public")).json()["primary_color"] == BRAND_HEX
    assert (await flow.get("/api/manifest.webmanifest")).json()["theme_color"] == BRAND_HEX
    flow.act_as(admin)
    assert (await flow.get("/api/settings/branding")).json()["primary_color"] == BRAND_HEX
    stored = await flow.db.settings.find_one({"id": "branding"}, {"_id": 0})
    assert stored["primary_color"] == LEGACY_BRAND_HEX.lower(), "Lesen schreibt nichts um"


@pytest.mark.asyncio
async def test_eigene_akzentfarbe_bleibt_ohne_wert_die_vereinsfarbe(flow):
    await _save_color(flow, "#FF8A3D")
    assert (await flow.get("/api/settings/public")).json()["primary_color"] == "#FF8A3D"
    await flow.db.settings.update_one({"id": "branding"}, {"$unset": {"primary_color": ""}})
    assert (await flow.get("/api/settings/public")).json()["primary_color"] == BRAND_HEX
