"""Fast Lap und Event als Vorlage kopieren (#1658, aus #1385): übernommene und nicht übernommene Felder je Art, Status
Entwurf, Adresse eindeutig, Zeiten wandern mit, ein Event mit seinen Turnieren und Fast Laps. Rechte: nur der Bereich
Turnierleitung."""
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def in_days(days: int, hour: int = 18) -> datetime:
    """Termine relativ zu heute - sonst kippt der Test von selbst."""
    return (datetime.now(timezone.utc) + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)


async def add_fastlap(flow, **extra) -> dict:
    start = extra.pop("start", in_days(10))
    challenge = {
        "id": new_id(), "slug": f"fastlap-{new_id()[:6]}", "title": "Monza-Hotlap", "status": "completed", "vehicle": "F1 2026",
        "weather": "trocken", "max_attempts": 5, "points_per_position": [10, 6, 3], "visibility": "public",
        "start_date": start.isoformat(), "end_date": (start + timedelta(hours=4)).isoformat(),
        "billing": {"enabled": True, "price_cents": 300}, **extra,
    }
    await flow.db.f1_challenges.insert_one(dict(challenge))
    track_id = new_id()
    await flow.db.f1_tracks.insert_one({"id": track_id, "challenge_id": challenge["id"], "name": "Monza", "order_index": 0,
                                        "target_time_ms": 81000})
    await flow.db.f1_lap_times.insert_one({"id": new_id(), "challenge_id": challenge["id"], "track_id": track_id, "time_ms": 82000})
    return challenge


@pytest.mark.asyncio
async def test_fastlap_copy_keeps_settings_and_tracks_but_not_times_or_fee(flow):
    staff = await flow.add_staff()
    source = await add_fastlap(flow)
    flow.act_as(staff)
    start = in_days(375)
    copied = await flow.post(f"/api/copies/fastlap/{source['id']}", json={"title": "Monza-Hotlap 2", "start_date": start.isoformat()})
    assert copied.status_code == 200, copied.text
    new = await flow.db.f1_challenges.find_one({"id": copied.json()["id"]}, {"_id": 0})
    assert new["status"] == "draft" and new["slug"] != source["slug"]
    assert new["vehicle"] == "F1 2026" and new["max_attempts"] == 5 and new["points_per_position"] == [10, 6, 3]
    assert datetime.fromisoformat(new["start_date"]) == start
    assert datetime.fromisoformat(new["end_date"]) == start + timedelta(hours=4), "das Ende wandert mit"
    assert not (new.get("billing") or {}).get("enabled"), "Startgeld wird nicht übernommen"
    tracks = await flow.db.f1_tracks.find({"challenge_id": new["id"]}, {"_id": 0}).to_list(10)
    assert [(t["name"], t["target_time_ms"]) for t in tracks] == [("Monza", 81000)]
    assert await flow.db.f1_lap_times.count_documents({"challenge_id": new["id"]}) == 0
    assert await flow.db.f1_tracks.count_documents({"challenge_id": source["id"]}) == 1, "die Quelle bleibt"
    [entry] = await flow.db.audit_logs.find({"action": "fastlap.copy"}, {"_id": 0}).to_list(5)
    assert entry["data"] == {"source_id": source["id"], "tracks": 1}


@pytest.mark.asyncio
async def test_event_copy_with_its_tournaments_and_fastlaps(flow):
    staff = await flow.add_staff()
    start = in_days(20)
    event_id = new_id()
    await flow.db.events.insert_one({
        "id": event_id, "slug": f"lan-{event_id[:6]}", "name": "Vereins-LAN", "status": "completed", "visibility": "public",
        "location": "Turnhalle", "program": "Ab 10 Uhr", "start_date": start.isoformat(),
        "end_date": (start + timedelta(hours=8)).isoformat(), "registration_closes_at": (start - timedelta(days=2)).isoformat(),
        "billing": {"enabled": True, "price_cents": 1000}, "newsletter_sent_at": "2026-01-01T00:00:00+00:00",
    })
    game_id = new_id()
    await flow.db.games.insert_one({"id": game_id, "name": "Probe-Kart", "slug": f"kart-{game_id[:6]}"})
    cup = await flow.create_tournament(title="LAN-Cup", game_id=game_id, event_id=event_id, start_date=(start + timedelta(hours=2)).isoformat(),
                                       rules="Fair bleiben")
    await flow.register(cup, await flow.add_user(name="Paula"))
    await flow.create_tournament(title="LAN-Liga", game_id=game_id, event_id=event_id, format="league",
                                 league_context={"season_id": "s1", "division": "A"})
    await add_fastlap(flow, event_id=event_id, start=start + timedelta(hours=1))
    flow.act_as(staff)

    new_start = start + timedelta(weeks=52)
    copied = await flow.post(f"/api/copies/event/{event_id}", json={"name": "Vereins-LAN 2", "start_date": new_start.isoformat(),
                                                                       "with_program": True})
    assert copied.status_code == 200, copied.text
    result = copied.json()
    event = await flow.db.events.find_one({"id": result["id"]}, {"_id": 0})
    assert event["status"] == "draft" and event["location"] == "Turnhalle" and event["program"] == "Ab 10 Uhr"
    assert datetime.fromisoformat(event["start_date"]) == new_start
    assert datetime.fromisoformat(event["registration_closes_at"]) == new_start - timedelta(days=2)
    assert not (event.get("billing") or {}).get("enabled") and not event.get("newsletter_sent_at")
    assert [t["title"] for t in result["copied_tournaments"]] == ["LAN-Cup"]
    assert result["skipped_tournaments"] == 1, "die Liga-Staffel wird nicht kopiert"
    new_cup = await flow.db.tournaments.find_one({"id": result["copied_tournaments"][0]["id"]}, {"_id": 0})
    assert new_cup["status"] == "draft" and new_cup["event_id"] == event["id"] and new_cup["rules"] == "Fair bleiben"
    assert datetime.fromisoformat(new_cup["start_date"]) == new_start + timedelta(hours=2)
    assert await flow.db.tournament_registrations.count_documents({"tournament_id": new_cup["id"]}) == 0
    [lap] = result["copied_fastlaps"]
    new_lap = await flow.db.f1_challenges.find_one({"id": lap["id"]}, {"_id": 0})
    assert new_lap["event_id"] == event["id"] and new_lap["status"] == "draft"
    assert datetime.fromisoformat(new_lap["start_date"]) == new_start + timedelta(hours=1)

    alone = await flow.post(f"/api/copies/event/{event_id}", json={"name": "Nur das Event"})
    assert alone.status_code == 200, alone.text
    assert alone.json()["copied_tournaments"] == [] and alone.json()["copied_fastlaps"] == []


@pytest.mark.asyncio
async def test_a_multi_day_event_moves_its_days(flow):
    staff = await flow.add_staff()
    first = in_days(30).date()
    event_id = new_id()
    days = [{"date": first.isoformat(), "start": "10:00", "end": "22:00"},
            {"date": (first + timedelta(days=1)).isoformat(), "start": "10:00", "end": "18:00"}]
    await flow.db.events.insert_one({"id": event_id, "slug": f"wochenende-{event_id[:6]}", "name": "LAN-Wochenende", "status": "completed",
                                     "visibility": "public", "days": days, "start_date": f"{first.isoformat()}T08:00:00+00:00"})
    flow.act_as(staff)
    new_first = first + timedelta(weeks=52)
    copied = await flow.post(f"/api/copies/event/{event_id}", json={"name": "LAN-Wochenende 2",
                                                                       "start_date": f"{new_first.isoformat()}T08:00:00+00:00"})
    assert copied.status_code == 200, copied.text
    event = await flow.db.events.find_one({"id": copied.json()["id"]}, {"_id": 0})
    assert [day["date"] for day in event["days"]] == [new_first.isoformat(), (new_first + timedelta(days=1)).isoformat()]
    assert [day["start"] for day in event["days"]] == ["10:00", "10:00"]


@pytest.mark.asyncio
async def test_answers_are_checked(flow):
    staff = await flow.add_staff()
    source = await add_fastlap(flow)
    flow.act_as(staff)
    blank = await flow.post(f"/api/copies/fastlap/{source['id']}", json={"title": "   "})
    assert blank.status_code == 422
    missing = await flow.post("/api/copies/fastlap/gibt-es-nicht", json={"title": "X"})
    assert missing.status_code == 404
    no_event = await flow.post(f"/api/copies/fastlap/{source['id']}", json={"title": "X", "event_id": "gibt-es-nicht"})
    assert no_event.status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["player", "moderator"])
async def test_only_the_tournament_area_copies(flow, role):
    source = await add_fastlap(flow)
    flow.act_as(await flow.add_user(role=role))
    fastlap = await flow.post(f"/api/copies/fastlap/{source['id']}", json={"title": "X"})
    assert fastlap.status_code == 403
    event = await flow.post("/api/copies/event/irgendwas", json={"name": "X"})
    assert event.status_code == 403
