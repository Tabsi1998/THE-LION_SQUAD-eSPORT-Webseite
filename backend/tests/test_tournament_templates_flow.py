"""Turnier aus Vorlage (#1658): fertige Vorlagen, eigene Vorlagen speichern, umbenennen, entfernen, Vorschau und Anlegen -
mit den Phasen der Vorlage, immer als Entwurf, ohne Teilnehmer, Spiele und Startgeld. Rechte: nur der Bereich
Turnierleitung."""
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402

BASE = "/api/tournament-templates"


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def in_days(days: int, hour: int = 18) -> datetime:
    """Termine relativ zu heute - sonst kippt der Test von selbst."""
    day = datetime.now(timezone.utc) + timedelta(days=days)
    return day.replace(hour=hour, minute=0, second=0, microsecond=0)


async def add_game(flow, name="Probe-Kart") -> str:
    game_id = new_id()
    await flow.db.games.insert_one({"id": game_id, "name": name, "slug": f"spiel-{game_id[:6]}"})
    return game_id


async def source_tournament(flow, game_id: str) -> dict:
    start = in_days(20)
    tournament = await flow.create_tournament(
        title="Kart-Cup Frühling", game_id=game_id, format="ffa_custom_bracket", event_mode="local", best_of=4,
        max_participants=12, rules="Blaue Panzer erlaubt", prize_pool="Pokal", location="Vereinslokal",
        start_date=start.isoformat(), end_date=(start + timedelta(hours=3)).isoformat(),
        check_in_from=(start - timedelta(minutes=45)).isoformat(), check_in_until=(start - timedelta(minutes=5)).isoformat(),
        registration_open_until=(start - timedelta(days=2)).isoformat(),
        billing={"enabled": True, "price_cents": 500}, discord_skip=True, visibility="members",
    )
    await flow.db.tournament_stages.insert_many([
        {"id": new_id(), "tournament_id": tournament["id"], "name": "Vorläufe", "number": 1, "stage_type": "ffa_single_elimination",
         "match_type": "ffa", "status": "completed", "settings": {"match_size": 3, "qualifiers_per_match": 1, "seeds": ["x"],
                                                                  "generated_at": "2026-01-01"}},
        {"id": new_id(), "tournament_id": tournament["id"], "name": "Finale", "number": 2, "stage_type": "simple",
         "match_type": "ffa", "status": "running", "settings": {"match_size": 4}},
    ])
    player = await flow.add_user(name="Paula")
    await flow.register(tournament, player)
    await flow.db.matches_v2.insert_one({"id": new_id(), "tournament_id": tournament["id"], "status": "completed"})
    return tournament


@pytest.mark.asyncio
async def test_builtin_templates_are_listed_and_create_a_draft_with_their_stage(flow):
    flow.act_as(await flow.add_staff())
    game_id = await add_game(flow, "Mario Kart 8 Deluxe")

    listed = await flow.get(BASE)
    assert listed.status_code == 200, listed.text
    keys = [template["key"] for template in listed.json()["builtin"]]
    assert keys == ["ko-vor-ort", "mario-kart-serie", "liga-spieltag"]
    assert listed.json()["saved"] == []

    start = in_days(30)
    deadline = start - timedelta(days=3)
    body = {"source": {"kind": "builtin", "key": "mario-kart-serie"}, "answers": {
        "title": "Kart-Abend", "start_date": start.isoformat(), "location": "Vereinslokal", "game_id": game_id,
        "registration_open_until": deadline.isoformat(),
    }}
    preview = await flow.post(f"{BASE}/preview", json=body)
    assert preview.status_code == 200, preview.text
    shown = preview.json()
    assert shown["tournament"]["format"] == "ffa_custom_bracket" and shown["tournament"]["status"] == "draft"
    assert shown["game_name"] == "Mario Kart 8 Deluxe"
    assert [stage["stage_type"] for stage in shown["stages"]] == ["ffa_custom_bracket"]
    assert await flow.db.tournaments.count_documents({}) == 0, "die Vorschau legt nichts an"

    created = await flow.post(f"{BASE}/create", json=body)
    assert created.status_code == 200, created.text
    tournament = await flow.db.tournaments.find_one({"id": created.json()["id"]}, {"_id": 0})
    assert tournament["status"] == "draft" and tournament["title"] == "Kart-Abend"
    assert tournament["event_mode"] == "local" and tournament["best_of"] == 4 and tournament["location"] == "Vereinslokal"
    assert datetime.fromisoformat(tournament["registration_open_until"]) == deadline
    assert datetime.fromisoformat(tournament["check_in_from"]) == start - timedelta(minutes=45)
    assert datetime.fromisoformat(tournament["end_date"]) == start + timedelta(minutes=180)
    stages = await flow.db.tournament_stages.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(10)
    assert [(s["stage_type"], s["settings"]["match_size"]) for s in stages] == [("ffa_custom_bracket", 4)]
    [entry] = await flow.db.audit_logs.find({"action": "tournament.create_from_template"}, {"_id": 0}).to_list(5)
    assert entry["data"]["template"] == "mario-kart-serie"


@pytest.mark.asyncio
async def test_saved_template_keeps_settings_and_stages_but_not_people_results_or_fee(flow):
    staff = await flow.add_staff()
    game_id = await add_game(flow)
    source = await source_tournament(flow, game_id)
    flow.act_as(staff)

    saved = await flow.post(BASE, json={"tournament_id": source["id"], "name": "  Kart   Cup  "})
    assert saved.status_code == 200, saved.text
    template = saved.json()
    assert template["name"] == "Kart Cup" and template["needs_game"] is False and template["game_name"] == "Probe-Kart"
    settings = template["settings"]
    assert settings["rules"] == "Blaue Panzer erlaubt" and settings["prize_pool"] == "Pokal" and settings["discord_skip"] is True
    for asked in ("title", "start_date", "location", "event_id", "status", "billing", "registration_open_until"):
        assert asked not in settings
    assert template["timing"] == {"check_in_opens_minutes": 45, "check_in_closes_minutes": 5, "duration_minutes": 180,
                                  "registration_closes_minutes": 2 * 24 * 60}
    assert [(s["name"], s["stage_type"], s["number"]) for s in template["stages"]] == [
        ("Vorläufe", "ffa_single_elimination", 1), ("Finale", "simple", 2)]
    assert template["stages"][0]["settings"] == {"match_size": 3, "qualifiers_per_match": 1}, "ohne Setzliste und Zeitstempel"

    duplicate = await flow.post(BASE, json={"tournament_id": source["id"], "name": "kart cup"})
    assert duplicate.status_code == 409

    start = in_days(60)
    created = await flow.post(f"{BASE}/create", json={"source": {"kind": "saved", "key": template["id"]},
                                                      "answers": {"title": "Kart-Cup Herbst", "start_date": start.isoformat()}})
    assert created.status_code == 200, created.text
    tid = created.json()["id"]
    copy = await flow.db.tournaments.find_one({"id": tid}, {"_id": 0})
    assert copy["status"] == "draft" and copy["game_id"] == game_id and copy["visibility"] == "members"
    assert copy["rules"] == "Blaue Panzer erlaubt" and not copy.get("location")
    assert not (copy.get("billing") or {}).get("enabled"), "Startgeld wird nicht übernommen"
    assert datetime.fromisoformat(copy["registration_open_until"]) == start - timedelta(days=2)
    assert await flow.db.tournament_registrations.count_documents({"tournament_id": tid}) == 0
    assert await flow.db.matches_v2.count_documents({"tournament_id": tid}) == 0, "die Phasen der Vorlage ersetzen die Vorschau"
    stages = await flow.db.tournament_stages.find({"tournament_id": tid}, {"_id": 0}).sort("number", 1).to_list(10)
    assert [(s["name"], s["status"]) for s in stages] == [("Vorläufe", "pending"), ("Finale", "pending")]
    source_stages = await flow.db.tournament_stages.count_documents({"tournament_id": source["id"]})
    assert source_stages == 2, "die Quelle bleibt unverändert"

    renamed = await flow.patch(f"{BASE}/{template['id']}", json={"name": "Kart-Cup Standard"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "Kart-Cup Standard"
    removed = await flow.delete(f"{BASE}/{template['id']}")
    assert removed.status_code == 200
    assert (await flow.get(BASE)).json()["saved"] == []
    again = await flow.delete(f"{BASE}/{template['id']}")
    assert again.status_code == 404


@pytest.mark.asyncio
async def test_copy_a_tournament_directly_and_into_an_event(flow):
    staff = await flow.add_staff()
    game_id = await add_game(flow)
    source = await source_tournament(flow, game_id)
    start = in_days(40)
    event_id = new_id()
    await flow.db.events.insert_one({"id": event_id, "slug": f"lan-{event_id[:6]}", "title": "Vereins-LAN", "name": "Vereins-LAN",
                                     "start_date": start.isoformat(), "end_date": (start + timedelta(days=1)).isoformat(),
                                     "location": "Turnhalle"})
    flow.act_as(staff)

    created = await flow.post(f"{BASE}/create", json={"source": {"kind": "tournament", "key": source["slug"]},
                                                      "answers": {"title": "Kart-Cup LAN", "event_id": event_id}})
    assert created.status_code == 200, created.text
    copy = await flow.db.tournaments.find_one({"id": created.json()["id"]}, {"_id": 0})
    assert copy["event_id"] == event_id and copy["status"] == "draft" and copy["slug"] != source["slug"]
    assert datetime.fromisoformat(copy["start_date"]) == start, "ohne Beginn gilt der Beginn des Events"

    late = await flow.post(f"{BASE}/create", json={"source": {"kind": "tournament", "key": source["id"]},
                                                   "answers": {"title": "Zu spät", "event_id": event_id,
                                                               "start_date": in_days(90).isoformat()}})
    assert late.status_code == 400, "passt nicht in den Zeitraum des Events"


@pytest.mark.asyncio
async def test_answers_are_checked(flow):
    flow.act_as(await flow.add_staff())
    start = in_days(10)
    no_game = await flow.post(f"{BASE}/preview", json={"source": {"kind": "builtin", "key": "ko-vor-ort"},
                                                       "answers": {"title": "Abend", "start_date": start.isoformat()}})
    assert no_game.status_code == 422 and "Spiel" in no_game.json()["detail"]
    game_id = await add_game(flow)
    no_title = await flow.post(f"{BASE}/preview", json={"source": {"kind": "builtin", "key": "ko-vor-ort"},
                                                        "answers": {"title": " ", "game_id": game_id}})
    assert no_title.status_code == 422
    after_start = await flow.post(f"{BASE}/preview", json={"source": {"kind": "builtin", "key": "ko-vor-ort"}, "answers": {
        "title": "Abend", "game_id": game_id, "start_date": start.isoformat(),
        "registration_open_until": (start + timedelta(hours=1)).isoformat()}})
    assert after_start.status_code == 422 and "Anmeldeschluss" in after_start.json()["detail"]
    unknown = await flow.post(f"{BASE}/preview", json={"source": {"kind": "builtin", "key": "gibt-es-nicht"},
                                                       "answers": {"title": "Abend", "game_id": game_id}})
    assert unknown.status_code == 404


@pytest.mark.asyncio
async def test_a_league_staffel_is_not_a_template(flow):
    staff = await flow.add_staff()
    staffel = await flow.create_tournament(game_id=await add_game(flow), format="league",
                                           league_context={"season_id": "s1", "division": "A"})
    flow.act_as(staff)
    saved = await flow.post(BASE, json={"tournament_id": staffel["id"], "name": "Liga"})
    assert saved.status_code == 422
    copied = await flow.post(f"{BASE}/create", json={"source": {"kind": "tournament", "key": staffel["id"]},
                                                     "answers": {"title": "Neue Liga"}})
    assert copied.status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["player", "moderator"])
async def test_only_the_tournament_area_uses_templates(flow, role):
    flow.act_as(await flow.add_user(role=role))
    assert (await flow.get(BASE)).status_code == 403
    created = await flow.post(f"{BASE}/create", json={"source": {"kind": "builtin", "key": "ko-vor-ort"},
                                                      "answers": {"title": "X", "game_id": "g"}})
    assert created.status_code == 403
    removed = await flow.delete(f"{BASE}/irgendwas")
    assert removed.status_code == 403
