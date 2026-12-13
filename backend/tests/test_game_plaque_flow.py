"""Spiel-Plakette (#1317): Kürzel auf der Farbe des Spiels. Die Verwaltung speichert und leert die Farbe; ohne Farbe gilt
eine Ersatzfarbe aus der Spiel-ID - stabil und dieselbe wie in ``frontend/src/lib/gamePlaque.js``. Jede Antwort mit Spiel
liefert die Farbe aufgelöst mit."""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import GameUpdate, now_utc  # noqa: E402
from services import game_plaque  # noqa: E402
from services.brand_colors import BRAND_HEX  # noqa: E402

# Dieselben Beispiele stehen in frontend/src/lib/gamePlaque.test.js - ändert sich die Rechnung, schlagen beide an.
FALLBACK_SAMPLES = {
    "": "#9C4A26",
    "mk8": "#7A5A2E",
    "rocket-league": "#9C4A26",
    "3f2a9c1e-7b4d-4e8a-9f10-2c6d8e4b1a55": "#35666E",
}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def _luminance(hex_color: str) -> float:
    def channel(value: int) -> float:
        c = value / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def test_fallback_is_stable_and_matches_the_website():
    for game_id, color in FALLBACK_SAMPLES.items():
        assert game_plaque.fallback_color(game_id) == color, game_id
        assert game_plaque.fallback_color(game_id) == game_plaque.fallback_color(game_id)
    assert game_plaque.color_of({"id": "mk8", "plaque_color": "#ff8800"}) == "#FF8800", "gewählt schlägt abgeleitet"
    assert game_plaque.color_of({"id": "mk8", "plaque_color": "rot"}) == "#7A5A2E", "Unsinn in der Datenbank fällt zurück"


def test_fallback_colors_carry_white_text_and_avoid_the_color_roles():
    roles = {BRAND_HEX, "#FF3B30", "#FF9F43", "#1FD08E", "#FFD700", "#9F7AEA"}  # #1305
    for color in game_plaque.FALLBACK_PALETTE:
        ratio = (1.05) / (_luminance(color) + 0.05)
        assert ratio >= 4.5, f"{color}: Weiß nur {ratio:.2f} : 1"
        assert color not in roles


def test_the_form_accepts_only_hex_and_empty_clears():
    assert GameUpdate(plaque_color=" #2e5e8c ").plaque_color == "#2E5E8C"
    assert GameUpdate(plaque_color="").plaque_color is None
    with pytest.raises(ValueError):
        GameUpdate(plaque_color="#12345")
    with pytest.raises(ValueError):
        GameUpdate(plaque_color="red")


@pytest.mark.asyncio
async def test_admin_saves_and_clears_the_color(flow):
    flow.act_as(await flow.add_user(role="superadmin", name="admin"))
    created = await flow.post("/api/games", json={"name": "Mario Kart 8", "short_name": "MK8", "plaque_color": "#e60012"})
    assert created.status_code == 200, created.text
    game = created.json()
    assert game["plaque_color"] == "#E60012" and game["plaque_color_set"] is True

    cleared = await flow.patch(f"/api/games/{game['id']}", json={"plaque_color": ""})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["plaque_color_set"] is False
    assert cleared.json()["plaque_color"] == game_plaque.fallback_color(game["id"])
    stored = await flow.db.games.find_one({"id": game["id"]})
    assert stored.get("plaque_color") is None, "geleert wird gespeichert, nicht die Ersatzfarbe"

    listed = (await flow.get("/api/games")).json()
    row = next(item for item in listed if item["id"] == game["id"])
    assert row["plaque_color"] == game_plaque.fallback_color(game["id"]) and row["plaque_color_set"] is False

    bad = await flow.patch(f"/api/games/{game['id']}", json={"plaque_color": "rot"})
    assert bad.status_code == 422


async def _world(flow):
    start = (now_utc() + timedelta(days=5)).replace(microsecond=0).isoformat()
    await flow.db.games.insert_many([
        {"id": "g-mk", "slug": "mk8", "name": "Mario Kart 8", "short_name": "MK8", "plaque_color": "#E60012"},
        {"id": "g-rl", "slug": "rl", "name": "Rocket League", "short_name": "RL"},
    ])
    await flow.db.tournaments.insert_many([
        {"id": "t-mk", "slug": "mk-cup", "title": "MK Cup", "status": "registration_open", "visibility": "public", "is_public": True,
         "start_date": start, "registration_open_until": start, "game_id": "g-mk", "game_name": "Mario Kart 8"},
        {"id": "t-rl", "slug": "rl-cup", "title": "RL Cup", "status": "registration_open", "visibility": "public", "is_public": True,
         "start_date": start, "game_id": "g-rl", "game_name": "Rocket League"},
    ])


@pytest.mark.asyncio
async def test_calendar_items_carry_the_plaque(flow):
    await _world(flow)
    flow.act_as(None)
    items = (await flow.get("/api/calendar")).json()["items"]
    by_id = {item["id"]: item for item in items}
    assert by_id["t-mk"]["game"] == {"id": "g-mk", "name": "Mario Kart 8", "short_name": "MK8", "plaque_color": "#E60012"}
    assert by_id["t-mk-anmeldeschluss"]["game"]["short_name"] == "MK8", "auch der Anmeldeschluss zeigt das Spiel"
    assert by_id["t-rl"]["game"]["plaque_color"] == game_plaque.fallback_color("g-rl")
    feed = await flow.get("/api/calendar/feed.ics")
    assert feed.status_code == 200 and "MK Cup" in feed.text


@pytest.mark.asyncio
async def test_tournament_list_and_game_chips_carry_the_plaque(flow):
    await _world(flow)
    flow.act_as(None)
    page = (await flow.get("/api/tournaments", params={"compact": "true", "paged": "true"})).json()
    cards = {item["id"]: item for item in page["items"]}
    assert cards["t-mk"]["game"]["plaque_color"] == "#E60012" and cards["t-mk"]["game"]["short_name"] == "MK8"
    assert cards["t-rl"]["game"]["plaque_color"] == game_plaque.fallback_color("g-rl")
    chips = {game["id"]: game for game in page["games"]}
    assert chips["g-mk"]["short_name"] == "MK8" and chips["g-mk"]["plaque_color"] == "#E60012"

    detail = (await flow.get("/api/tournaments/mk-cup")).json()
    assert detail["game"]["plaque_color"] == "#E60012"


@pytest.mark.asyncio
async def test_profile_and_dashboard_carry_the_plaque(flow):
    await _world(flow)
    paula = await flow.add_user(role="player", name="Paulaplakette")
    await flow.db.users.update_one({"id": paula["id"]}, {"$set": {"privacy_public_profile": True}})
    await flow.db.tournament_registrations.insert_one(
        {"id": "r-paula", "tournament_id": "t-mk", "user_id": paula["id"], "status": "approved", "display_name": "Paula"})
    flow.act_as(paula)
    profile = await flow.get(f"/api/users/public/{paula['username']}")
    assert profile.status_code == 200, profile.text
    rows = {row["id"]: row for row in profile.json()["tournaments"]}
    assert rows["t-mk"]["game"]["plaque_color"] == "#E60012" and rows["t-mk"]["game"]["short_name"] == "MK8"

    dashboard = await flow.get("/api/mobile/dashboard")
    assert dashboard.status_code == 200, dashboard.text
    mine = {row["id"]: row for row in dashboard.json()["me"]["tournaments"]}
    assert mine["t-mk"]["game"]["plaque_color"] == "#E60012" and mine["t-mk"]["game"]["short_name"] == "MK8"
