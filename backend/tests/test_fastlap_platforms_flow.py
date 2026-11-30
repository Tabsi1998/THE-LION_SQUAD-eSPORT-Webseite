"""Fast Lap mit mehreren Plattformen (Crossplay, #2679): derselbe Baustein wie beim Turnier.

- Anlegen und Ändern nehmen ``platforms`` als Liste, ``platform`` (Text, für die App) wird daraus gebildet.
- Alte Texte wie „PC / PS5 / Xbox“ zerlegt der Server beim Lesen (Seite, Liste, kompakt) - ohne Migration.
- Die Teilen-Vorschau nennt „Crossplay: PC, PS5, Xbox Series“.
Erfundene Challenges.
"""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    await instance.db.mutation_locks.create_index("resource", unique=True)
    try:
        yield instance
    finally:
        await shutdown()


async def lead(flow):
    staff = await flow.add_staff(name="Leitung Fast Lap")
    flow.act_as(staff)
    return staff


@pytest.mark.asyncio
async def test_create_and_update_with_several_platforms(flow):
    await lead(flow)
    response = await flow.post("/api/f1/challenges", json={"title": "Fast Lap Crossplay", "platforms": ["Xbox", "PS5", "PC"]})
    assert response.status_code == 200, response.text
    created = response.json()
    assert created["platforms"] == ["PC", "PlayStation 5", "Xbox Series"]
    assert created["platform"] == "PC · PlayStation 5 · Xbox Series"
    stored = await flow.db.f1_challenges.find_one({"id": created["id"]})
    assert stored["platforms"] == ["PC", "PlayStation 5", "Xbox Series"]

    changed = await flow.patch(f"/api/f1/challenges/{created['id']}", json={"platforms": ["Steam Deck"]})
    assert changed.status_code == 200, changed.text
    assert changed.json()["platforms"] == ["Steam Deck"] and changed.json()["platform"] == "Steam Deck"

    cleared = await flow.patch(f"/api/f1/challenges/{created['id']}", json={"platforms": []})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["platforms"] == [] and cleared.json()["platform"] is None


@pytest.mark.asyncio
async def test_without_platforms_nothing_changes(flow):
    """Ohne ``platforms`` verhält sich alles wie vorher: ein Text bleibt ein Text, leer bleibt leer."""
    await lead(flow)
    plain = (await flow.post("/api/f1/challenges", json={"title": "Fast Lap ohne"})).json()
    assert plain["platform"] is None and plain["platforms"] == []
    typed = (await flow.post("/api/f1/challenges", json={"title": "Fast Lap Text", "platform": "PC"})).json()
    assert typed["platform"] == "PC" and typed["platforms"] == ["PC"]


@pytest.mark.asyncio
async def test_old_text_reads_as_a_list_and_share_preview_says_crossplay(flow):
    await flow.db.f1_challenges.insert_one({
        "id": "fl-cross", "slug": "fl-cross", "title": "Fast Lap Alt", "status": "registration_open",
        "visibility": "public", "platform": "PC / PS5 / Xbox", "created_at": "2026-11-30T10:00:00+00:00"})
    await flow.db.f1_challenges.insert_one({
        "id": "fl-single", "slug": "fl-single", "title": "Fast Lap Einzeln", "status": "registration_open",
        "visibility": "public", "platform": "Swich 2", "created_at": "2026-11-30T09:00:00+00:00"})
    flow.act_as(None)

    detail = (await flow.get("/api/f1/challenges/fl-cross")).json()
    assert detail["platforms"] == ["PC", "PlayStation 5", "Xbox Series"]
    assert detail["platform"] == "PC · PlayStation 5 · Xbox Series"
    assert (await flow.db.f1_challenges.find_one({"id": "fl-cross"}))["platform"] == "PC / PS5 / Xbox"

    for params in ({"compact": "true"}, {}):
        response = await flow.get("/api/f1/challenges", params=params)
        assert response.status_code == 200, response.text
        rows = {row["id"]: row for row in response.json()}
        assert rows["fl-cross"]["platforms"] == ["PC", "PlayStation 5", "Xbox Series"]
        assert rows["fl-single"]["platforms"] == ["Switch 2"] and rows["fl-single"]["platform"] == "Switch 2"

    meta = await flow.get("/api/seo/meta", params={"path": "/fastlap/fl-cross"})
    assert meta.status_code == 200, meta.text
    assert "Crossplay: PC, PS5, Xbox Series" in meta.json()["description"]
    single = (await flow.get("/api/seo/meta", params={"path": "/fastlap/fl-single"})).json()
    assert "Switch 2" in single["description"] and "Crossplay" not in single["description"]
