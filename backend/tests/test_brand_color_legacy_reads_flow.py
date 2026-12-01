"""Altwert-Erkennung beim Lesen (#2729, Fix-Runde): Liga-Akzent, Akzent einer von Hand angelegten Erfolgs-Gruppe und
Material-Farbe einer Stufe mit dem alten Standard zeigen sich als Vereinsfarbe #23AAE1. Eine eigene Farbe und „keine
Farbe“ bleiben, wie sie sind. In der Datenbank ändert das Lesen nichts."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
import badges  # noqa: E402
from services import achievement_share, achievement_visibility, league_look  # noqa: E402
from services.brand_colors import BRAND_HEX, LEGACY_BRAND_HEX  # noqa: E402

OLD = LEGACY_BRAND_HEX.lower()


def test_liga_akzent_mit_altem_standard_zeigt_die_vereinsfarbe():
    assert league_look.effective({"accent_color": OLD})["accent_color"] == BRAND_HEX
    assert league_look.effective({"accent_color": "#FF8A3D"})["accent_color"] == "#FF8A3D"
    assert league_look.effective({"accent_color": ""})["accent_color"] is None
    assert league_look.effective(None)["accent_color"] is None


def test_als_naechstes_zeigt_gruppen_akzent_und_material_in_vereinsfarbe():
    group = {"code": "eigene", "name": "Eigene", "category": "match", "accent_color": OLD, "tiers": [
        {"code": "eigene_1", "name": "Eigene I", "rank": 1, "level": 1, "target": 10, "current": 4, "material": "platinum",
         "material_color": LEGACY_BRAND_HEX},
    ]}
    other = {**group, "code": "andere", "accent_color": None,
             "tiers": [{**group["tiers"][0], "code": "andere_1", "material_color": "#B9F2FF"}]}
    rows = {row["group_code"]: row for row in achievement_visibility.next_up([group, other])}
    assert rows["eigene"]["group_accent"] == BRAND_HEX and rows["eigene"]["material_color"] == BRAND_HEX
    assert rows["andere"]["group_accent"] is None and rows["andere"]["material_color"] == "#B9F2FF"


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        await badges.seed_badges()
        achievement_visibility.reset_rarity_cache()
        yield instance
    finally:
        achievement_visibility.reset_rarity_cache()
        await shutdown()


@pytest.mark.asyncio
async def test_von_hand_angelegte_gruppe_und_stufe_lesen_sich_in_vereinsfarbe(flow):
    user = await flow.add_user(role="player", name="paula")
    await flow.db.achievement_groups.insert_one({
        "code": "von_hand", "name": "Von Hand", "category": "community", "icon": "star", "art": "star", "accent_color": OLD,
        "description": "Eigene Gruppe.", "public": True, "sort_order": 999})
    await flow.db.achievements.insert_one({
        "code": "von_hand_1", "group_code": "von_hand", "name": "Von Hand I", "rank": 1, "level": 1, "points": 5,
        "material": "platinum", "material_name": "Platin", "material_color": LEGACY_BRAND_HEX, "manual_only": True})
    assert await badges.award_achievement(user["id"], "von_hand_1")

    rows = [row for row in await badges.list_user_awards(user["id"], user) if row.get("group_code", row.get("code", "")).startswith("von_hand")
            or row.get("group_name") == "Von Hand"]
    assert rows and rows[0]["group_accent"] == BRAND_HEX

    award = await flow.db.user_achievements.find_one({"user_id": user["id"], "tier_code": "von_hand_1"}, {"_id": 0, "id": 1})
    payload = await achievement_share.share_payload(flow.db, award["id"])
    if payload is not None:  # nur öffentliche Profile haben eine Teilen-Karte
        assert payload["material_color"] == BRAND_HEX

    stored_group = await flow.db.achievement_groups.find_one({"code": "von_hand"}, {"_id": 0})
    stored_tier = await flow.db.achievements.find_one({"code": "von_hand_1"}, {"_id": 0})
    assert stored_group["accent_color"] == OLD and stored_tier["material_color"] == LEGACY_BRAND_HEX, "Lesen schreibt nichts um"
