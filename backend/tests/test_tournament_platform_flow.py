"""Plattform aus einer Liste (#1282): Speichern mit Liste und Freitext, alte Schreibweisen beim Lesen.

- Anlegen und Ändern speichern den Namen aus der Liste („Swich 2“ → „Switch 2“) oder den Freitext unter „Andere“.
- Ohne Migration: gespeicherte Altwerte bleiben in der Datenbank, Turnierseite, Liste (auch kompakt) und die Antwort
  nach dem Speichern nennen den Namen aus der Liste. Unbekannte Werte erscheinen so, wie sie getippt wurden.
Erfundene Turniere und Spiele."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def admin_with_game(flow):
    admin = await flow.add_staff(name="Leitung Plattform")
    flow.act_as(admin)
    await flow.db.games.insert_one({"id": "g-kart", "name": "Kart-Rennen", "slug": "kart-rennen"})
    return admin


async def create(flow, title, platform):
    response = await flow.post("/api/tournaments", json={"title": title, "game_id": "g-kart", "platform": platform})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.asyncio
async def test_create_stores_the_list_name_or_the_free_text(flow):
    await admin_with_game(flow)

    listed = await create(flow, "Kart Cup Liste", "Swich 2")
    assert listed["platform"] == "Switch 2"
    assert (await flow.db.tournaments.find_one({"id": listed["id"]}))["platform"] == "Switch 2"

    other = await create(flow, "Kart Cup Andere", "  Arcade-Automat ")
    assert other["platform"] == "Arcade-Automat"
    assert (await flow.db.tournaments.find_one({"id": other["id"]}))["platform"] == "Arcade-Automat"

    too_long = await flow.post("/api/tournaments", json={"title": "Kart Cup lang", "game_id": "g-kart", "platform": "x" * 61})
    assert too_long.status_code == 422


@pytest.mark.asyncio
async def test_update_maps_known_spellings_and_clears_empty(flow):
    await admin_with_game(flow)
    tournament = await create(flow, "Kart Cup Ändern", "PC")

    changed = await flow.patch(f"/api/tournaments/{tournament['id']}", json={"platform": "Nintendo Switch"})
    assert changed.status_code == 200, changed.text
    assert changed.json()["platform"] == "Switch"
    assert (await flow.db.tournaments.find_one({"id": tournament["id"]}))["platform"] == "Switch"

    cleared = await flow.patch(f"/api/tournaments/{tournament['id']}", json={"platform": ""})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["platform"] is None


@pytest.mark.asyncio
async def test_old_spellings_read_as_the_list_name_without_migration(flow):
    await admin_with_game(flow)
    rows = {
        "t-swich": ("Swich 2", "Switch 2"),
        "t-nsw2": ("Nintendo Switch 2", "Switch 2"),
        "t-nsw": ("Nintendo Switch", "Switch"),
        "t-ps5": ("PS5", "PlayStation 5"),
        "t-retro": ("Retro-Konsole", "Retro-Konsole"),
    }
    for tid, (stored, _label) in rows.items():
        await flow.create_tournament(id=tid, slug=f"cup-{tid}", game_id="g-kart", status="registration_open", platform=stored)
    flow.act_as(None)

    for tid, (stored, label) in rows.items():
        detail = await flow.get(f"/api/tournaments/cup-{tid}")
        assert detail.status_code == 200, detail.text
        assert detail.json()["platform"] == label
        # Keine Migration: in der Datenbank steht weiter der alte Text.
        assert (await flow.db.tournaments.find_one({"id": tid}))["platform"] == stored

    for params in ({"compact": "true", "league": "exclude"}, {"league": "exclude"}):
        response = await flow.get("/api/tournaments", params=params)
        assert response.status_code == 200, response.text
        seen = {row["id"]: row.get("platform") for row in response.json() if row["id"] in rows}
        assert seen == {tid: label for tid, (_stored, label) in rows.items()}


@pytest.mark.asyncio
async def test_saving_another_field_keeps_the_old_text_but_answers_with_the_name(flow):
    await admin_with_game(flow)
    await flow.create_tournament(id="t-alt", slug="cup-alt", game_id="g-kart", status="draft", platform="Swich 2")

    response = await flow.patch("/api/tournaments/t-alt", json={"title": "Kart Cup Altwert"})
    assert response.status_code == 200, response.text
    assert response.json()["platform"] == "Switch 2"
    assert (await flow.db.tournaments.find_one({"id": "t-alt"}))["platform"] == "Swich 2"


# Crossplay (#2679): mehrere Plattformen als Liste, der Text folgt ihr; alte Texte zerlegt der Server beim Lesen.
@pytest.mark.asyncio
async def test_create_and_update_with_several_platforms(flow):
    await admin_with_game(flow)
    response = await flow.post("/api/tournaments", json={
        "title": "Kart Cup Crossplay", "game_id": "g-kart", "platforms": ["Xbox", "PC", "PS5"]})
    assert response.status_code == 200, response.text
    created = response.json()
    assert created["platforms"] == ["PC", "PlayStation 5", "Xbox Series"]
    assert created["platform"] == "PC · PlayStation 5 · Xbox Series"
    stored = await flow.db.tournaments.find_one({"id": created["id"]})
    assert stored["platforms"] == ["PC", "PlayStation 5", "Xbox Series"]
    assert stored["platform"] == "PC · PlayStation 5 · Xbox Series"

    other = await flow.patch(f"/api/tournaments/{created['id']}", json={"platforms": ["PC", "Arcade-Automat"]})
    assert other.status_code == 200, other.text
    assert other.json()["platforms"] == ["PC", "Arcade-Automat"]
    assert other.json()["platform"] == "PC · Arcade-Automat"

    cleared = await flow.patch(f"/api/tournaments/{created['id']}", json={"platforms": []})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["platforms"] == [] and cleared.json()["platform"] is None
    stored = await flow.db.tournaments.find_one({"id": created["id"]})
    assert stored["platforms"] == [] and stored["platform"] is None

    too_long = await flow.patch(f"/api/tournaments/{created['id']}", json={"platforms": ["x" * 61]})
    assert too_long.status_code == 422


@pytest.mark.asyncio
async def test_only_the_text_keeps_the_list_in_step(flow):
    """Ein Aufrufer, der nur ``platform`` schickt, hinterlässt keine alte Liste, die beim Lesen vorginge."""
    await admin_with_game(flow)
    created = (await flow.post("/api/tournaments", json={
        "title": "Kart Cup Schritt", "game_id": "g-kart", "platforms": ["PC", "PS5"]})).json()
    response = await flow.patch(f"/api/tournaments/{created['id']}", json={"platform": "Switch 2"})
    assert response.status_code == 200, response.text
    assert response.json()["platforms"] == ["Switch 2"] and response.json()["platform"] == "Switch 2"
    assert (await flow.db.tournaments.find_one({"id": created["id"]}))["platforms"] == ["Switch 2"]


@pytest.mark.asyncio
async def test_old_crossplay_text_reads_as_a_list_without_migration(flow):
    await admin_with_game(flow)
    await flow.create_tournament(id="t-cross", slug="cup-cross", game_id="g-kart", status="registration_open",
                                 platform="PC / PS5 / Xbox")
    await flow.create_tournament(id="t-none", slug="cup-none", game_id="g-kart", status="registration_open")
    flow.act_as(None)

    detail = (await flow.get("/api/tournaments/cup-cross")).json()
    assert detail["platforms"] == ["PC", "PlayStation 5", "Xbox Series"]
    assert detail["platform"] == "PC · PlayStation 5 · Xbox Series"
    assert (await flow.db.tournaments.find_one({"id": "t-cross"}))["platform"] == "PC / PS5 / Xbox"
    assert "platforms" not in await flow.db.tournaments.find_one({"id": "t-cross"})

    for params in ({"compact": "true", "league": "exclude"}, {"league": "exclude"}):
        response = await flow.get("/api/tournaments", params=params)
        assert response.status_code == 200, response.text
        rows = {row["id"]: row for row in response.json() if row["id"] in {"t-cross", "t-none"}}
        assert rows["t-cross"]["platforms"] == ["PC", "PlayStation 5", "Xbox Series"]
        assert rows["t-none"].get("platforms", []) == [] and rows["t-none"].get("platform") is None
