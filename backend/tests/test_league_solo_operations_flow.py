"""Spielbetrieb der Solo-Liga (#2815, Rest aus #1629): Eine Solo-Season startet und läuft bis zum Abschluss - über die echten Routen,
ohne Team-Begriffe und ohne Team-ID. Dazu die Gegenprobe der Team-Liga. Nur erfundene Namen.
"""
import pathlib
import re
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from league_match_world import POOL, without_score_duty, without_veto  # noqa: E402
from league_solo_world import SOLO_SIZES, solo_match_world  # noqa: E402
from league_start_world import ADMIN, ok, season_body  # noqa: E402
from models import now_utc  # noqa: E402

LONG_AGO = (now_utc() - timedelta(days=90)).isoformat()

STAFFELN = "/api/admin/leagues/staffeln"
GAME = {"name": "Probe Shooter", "slug": "probe-shooter",
        "match_modes": [{"mode": "stellung", "label": "Stellung"}, {"mode": "suchen", "label": "Suchen"}]}
# Team-Wörter, die eine Person in der Solo-Liga nie lesen soll („Teamgröße“ o. ä. kommt in diesen Texten nicht vor).
TEAM_WORDS = re.compile(r"Co-Team|Captain|Kapitän|Teamleitung|\bTeams?\b|\beuer\b|\beure[nmrs]?\b|\beuch\b|\bihr\b", re.IGNORECASE)


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def solo_season(flow, players: int = 4) -> dict:
    """Solo-Liga mit Season (1 gegen 1, Best of 1, ohne Veto und ohne Punkte-Pflicht), Liga 1, Staffel A und ``players`` Personen,
    zugeteilt über „Spieler zuteilen“. Der Pool liegt an der Staffel, wie ihn die Season beim Übertragen setzt."""
    lead = await flow.add_staff()
    flow.act_as(lead)
    game = ok(await flow.post("/api/games", json=GAME))
    league = ok(await flow.post(ADMIN, json={"name": "Duell Liga", "game_id": game["id"], "participant_kind": "solo"}))
    season = ok(await flow.post(f"{ADMIN}/{league['id']}/seasons", json=season_body(
        **SOLO_SIZES, best_of=1, game_mode_order=["stellung"], lineup_mode="series")))
    await without_veto(flow, season)
    await without_score_duty(flow, season)
    division = ok(await flow.post(f"{ADMIN}/seasons/{season['id']}/divisions", json={}))
    tid = ok(await flow.post(f"{ADMIN}/divisions/{division['id']}/staffeln", json={}))["tournament_id"]
    await flow.db.map_pools.insert_one({"id": new_id(), "scope": "tournament", "scope_id": tid, "tournament_id": tid, "version": 1,
                                        "game_id": game["id"], "modes": POOL, "created_at": now_utc().isoformat()})
    people = [await flow.add_user(name=f"Duellant {chr(65 + index)}") for index in range(players)]
    for person in people:
        ok(await flow.post(f"/api/tournaments/{tid}/squad-registrations", json={"user_id": person["id"]}))
    return {"lead": lead, "game": game, "league": league, "season": season, "division": division, "tid": tid, "people": people}


async def fixed_matches(flow, tid: str) -> list[dict]:
    return await flow.db.matches_v2.find({"tournament_id": tid, "is_preview": {"$ne": True}}, {"_id": 0}).sort("order", 1).to_list(100)


async def play(flow, world: dict, match: dict) -> None:
    """Beide Personen checken ein, die Heimseite meldet 1:0, die Gegenseite bestätigt mit derselben Meldung."""
    regs = {row["id"]: row async for row in flow.db.tournament_registrations.find({"tournament_id": world["tid"]}, {"_id": 0})}
    home, away = (regs[slot["registration_id"]] for slot in match["slots"])
    people = {person["id"]: person for person in world["people"]}
    await flow.db.matches_v2.update_one({"id": match["id"]}, {"$set": {"scheduled_at": now_utc().isoformat()}})
    for side in (home, away):
        flow.act_as(people[side["user_id"]])
        done = await flow.post(f"/api/matches/{match['id']}/checkin", json={})
        assert done.status_code == 200, done.text
    report = {"results": [{"registration_id": home["id"], "rank": 1, "score": 1}, {"registration_id": away["id"], "rank": 2, "score": 0}],
              "games": [{"position": 1, "mode": "stellung", "map_id": "map-hafen", "winner_registration_id": home["id"]}]}
    for side in (home, away):
        flow.act_as(people[side["user_id"]])
        sent = await flow.post(f"/api/matches/{match['id']}/report", json=report)
        assert sent.status_code == 200, sent.text
    stored = await flow.db.matches_v2.find_one({"id": match["id"]}, {"_id": 0})
    assert stored["status"] == "completed", stored["status"]


@pytest.mark.asyncio
async def test_a_solo_season_starts_and_runs_to_the_close_without_team_words_or_team_ids(flow):
    world = await solo_season(flow)
    tid = world["tid"]

    # Liga starten: fester Spielplan, Status „live“ - in der Solo-Staffel wie beim Co-Team.
    flow.act_as(world["lead"])
    started = await flow.post(f"/api/tournaments/{tid}/status", json={"status": "live"})
    assert started.status_code == 200, started.text
    matches = await fixed_matches(flow, tid)
    assert len(matches) == 6, "jeder gegen jeden bei vier Personen"
    regs = await flow.db.tournament_registrations.find({"tournament_id": tid}, {"_id": 0}).to_list(10)
    assert all(row["team_id"] is None and row["user_id"] for row in regs)

    # Matchseite: Begriffe je Person.
    first = matches[0]
    home = next(row for row in regs if row["id"] == first["slots"][0]["registration_id"])
    flow.act_as(next(person for person in world["people"] if person["id"] == home["user_id"]))
    page = (await flow.get(f"/api/matches/{first['id']}/page")).json()
    assert page["league"]["participant_kind"] == "solo", page["league"]
    assert page["checkin"]["auto_present"] is True

    for match in matches:
        await play(flow, world, match)
    # Die Protestfrist ist vorbei (wie in test_league_final_flow): das Ergebnis steht.
    await flow.db.matches_v2.update_many({"tournament_id": tid}, {"$set": {"completed_at": LONG_AGO}})

    # Abschluss: Endstand je Person, ohne Team-ID.
    flow.act_as(world["lead"])
    closing = ok(await flow.get(f"{ADMIN}/seasons/{world['season']['id']}/closing"))
    row = next(item for item in closing["staffeln"] if item["tournament_id"] == tid)
    assert row.get("can_close") is not False, {k: v for k, v in row.items() if k in ("blockers", "problems", "reasons", "hint", "warnings")} or row.keys()
    closed = await flow.post(f"{STAFFELN}/{tid}/close", json={"confirm": True})
    assert closed.status_code == 200, closed.text
    final = await flow.db.league_final_tables.find_one({"tournament_id": tid, "active": True}, {"_id": 0})
    assert final["team_ids"] == [] and len(final["player_ids"]) == 4
    assert all(side.get("team_id") is None and len(side["player_ids"]) == 1 for side in final["sides"].values())
    assert all(not item.get("team_id") for item in final["rows"])

    # Was die Personen lesen: keine Team-Wörter.
    ids = [person["id"] for person in world["people"]]
    notes = await flow.db.notifications.find({"user_id": {"$in": ids}}, {"_id": 0, "title": 1, "body": 1}).to_list(500)
    assert notes, "die Personen hören vom Spielbetrieb"
    wrong = [note for note in notes if TEAM_WORDS.search(f"{note.get('title')} {note.get('body')}")]
    assert not wrong, wrong
    closed = [note for note in notes if note.get("title") == "Staffel abgeschlossen"]
    assert len(closed) >= 3, "jede Person hört vom Abschluss (der Meister mit dem Saisonende-Moment)"


# ---------------------------------------------------------------- Einzelne Flächen des Spielbetriebs

async def lead_of(flow, world: dict, *capabilities: str) -> dict:
    user = await flow.add_user(name="Ligaleitung")
    await flow.db.league_staff.insert_one({"id": new_id(), "league_id": world["league"]["id"], "user_id": user["id"],
                                           "capabilities": list(capabilities), "created_at": now_utc().isoformat()})
    return user


async def notes_of(flow, user: dict, reason: str | None = None) -> list[dict]:
    query = {"user_id": user["id"], **({"meta.reason": reason} if reason else {})}
    return await flow.db.notifications.find(query, {"_id": 0, "title": 1, "body": 1, "meta": 1}).to_list(100)


def team_free(notes: list[dict]) -> list[dict]:
    return [note for note in notes if TEAM_WORDS.search(f"{note.get('title')} {note.get('body')}")]


@pytest.mark.asyncio
async def test_the_veto_speaks_to_the_person(flow):
    from services.checkin_rules import DEFAULTS as CHECKIN_DEFAULTS

    steps = [{"kind": "pick", "mode": "stellung", "team": "A", "position": 1}, {"kind": "pick", "mode": "suchen", "team": "B", "position": 2},
             {"kind": "decider", "mode": "stellung", "team": None, "position": 3}]
    world = await solo_match_world(flow, checkin={**CHECKIN_DEFAULTS, "min_present": 1},
                                   veto_rules={"enabled": True, "team_a": "home", "step_seconds": 60, "steps": steps})
    await flow.db.matches_v2.update_one({"id": world["match"]["id"]}, {"$set": {"scheduled_at": now_utc().isoformat()}})
    for name in ("Duellant A", "Duellant B"):
        flow.act_as(world["users"][name])
        done = await flow.post(f"/api/matches/{world['match']['id']}/checkin", json={})
        assert done.status_code == 200, done.text
    first = await notes_of(flow, world["users"]["Duellant A"], "veto_start")
    assert [note["title"] for note in first] == ["Veto läuft – du bist am Zug"], first
    assert "du beginnst" in first[0]["body"]
    ready = await notes_of(flow, world["users"]["Duellant B"], "checkin_ready")
    assert ready and not team_free(ready), ready
    flow.act_as(world["users"]["Fremd"])
    refused = await flow.post(f"/api/matches/{world['match']['id']}/veto/pick", json={"map_id": "map-hafen", "version": 1})
    assert refused.status_code == 403 and "Captain" not in refused.json()["detail"], refused.text
    flow.act_as(world["users"]["Duellant A"])
    page = (await flow.get(f"/api/matches/{world['match']['id']}/page")).json()
    assert page["checkin"]["veto"]["status"] == "running" and page["checkin"]["veto"]["own_turn"] is True


@pytest.mark.asyncio
async def test_check_in_and_report_hints_address_the_person(flow):
    from services.checkin_rules import DEFAULTS as CHECKIN_DEFAULTS

    world = await solo_match_world(flow, checkin={**CHECKIN_DEFAULTS, "min_present": 1})
    await flow.db.matches_v2.update_one({"id": world["match"]["id"]}, {"$set": {"scheduled_at": now_utc().isoformat()}})
    flow.act_as(world["users"]["Duellant A"])
    hint = (await flow.get(f"/api/matches/{world['match']['id']}/page")).json()["report_hint"]
    assert "du und Duellant B haben noch nicht eingecheckt" in hint, hint
    flow.act_as(world["users"]["Fremd"])
    refused = await flow.post(f"/api/matches/{world['match']['id']}/checkin", json={})
    assert refused.status_code == 403 and refused.json()["detail"].startswith("Einchecken können nur die beiden Spieler"), refused.text


@pytest.mark.asyncio
async def test_an_incident_is_answered_by_the_other_person_without_team_words(flow):
    world = await solo_match_world(flow)
    match_id = world["match"]["id"]
    flow.act_as(world["users"]["Duellant A"])
    reported = await flow.post(f"/api/matches/{match_id}/incidents", json={
        "kind": "disconnect", "position": 1, "proposal": "replay", "note": "Verbindung brach in Runde zwei ab."})
    assert reported.status_code == 200, reported.text
    incident_id = reported.json()["incident_id"]
    flow.act_as(world["users"]["Fremd"])
    stranger = await flow.post(f"/api/matches/{match_id}/incidents", json={
        "kind": "disconnect", "position": 1, "proposal": "replay", "note": "Ich bin gar nicht dabei."})
    assert stranger.status_code == 403 and "Captain" not in stranger.json()["detail"], stranger.text
    flow.act_as(world["users"]["Duellant B"])
    answered = await flow.post(f"/api/matches/{match_id}/incidents/{incident_id}/answer", json={"accept": True})
    assert answered.status_code == 200, answered.text
    agreed = await notes_of(flow, world["users"]["Duellant A"], "incident_answered")
    assert agreed and "deinem Vorschlag" in agreed[0]["body"], agreed
    assert not team_free(await notes_of(flow, world["users"]["Duellant B"])), "die Gegenseite liest nur Wörter für Personen"


@pytest.mark.asyncio
async def test_sanctions_in_a_solo_season_hit_the_person_and_its_entry(flow):
    world = await solo_match_world(flow)
    lead = await lead_of(flow, world, "sanctions", "matches", "results")
    url = f"{ADMIN}/seasons/{world['season']['id']}/sanctions"
    flow.act_as(lead)
    overview = ok(await flow.get(url))
    assert overview["participant_kind"] == "solo"
    kinds = {row["key"]: row["targets"] for row in overview["kinds"]}
    assert "team_ban" not in kinds and kinds["point_deduction"] == ["player"] and kinds["match_loss"] == ["player"]
    squads = overview["targets"][0]["squads"]
    assert {row["registration_id"] for row in squads} == {world["reg_a"]["id"], world["reg_b"]["id"]}
    assert all(row["squad_id"] is None and [person["id"] for person in row["players"]] == [row["user_id"]] for row in squads)

    base = {"rule_ref": "Anlage C.4", "reason": "Nachweis liegt der Leitung vor."}
    person = world["users"]["Duellant A"]["id"]
    as_squad = await flow.post(url, json={**base, "kind": "point_deduction", "target_type": "squad", "registration_id": world["reg_a"]["id"],
                                          "points": 3})
    assert as_squad.status_code == 422 and "Person" in as_squad.json()["detail"], as_squad.text
    team_ban = await flow.post(url, json={**base, "kind": "team_ban", "target_type": "player", "user_id": person,
                                          "ends_at": "2099-01-01T00:00:00+00:00"})
    assert team_ban.status_code == 422 and "Teamsperre" in team_ban.json()["detail"], team_ban.text
    stranger = await flow.post(url, json={**base, "kind": "point_deduction", "target_type": "player", "user_id": world["users"]["Fremd"]["id"],
                                          "points": 3})
    assert stranger.status_code == 422 and "spielt in dieser Season nicht" in stranger.json()["detail"], stranger.text

    deducted = await flow.post(url, json={**base, "kind": "point_deduction", "target_type": "player", "user_id": person, "points": 3})
    assert deducted.status_code == 200, deducted.text
    doc = await flow.db.competition_sanctions.find_one({"kind": "point_deduction"}, {"_id": 0})
    assert doc["registration_id"] == world["reg_a"]["id"] and doc["user_id"] == person and doc["team_id"] is None and doc["squad_id"] is None
    staffel = await flow.db.tournaments.find_one({"id": world["tournament"]["id"]}, {"_id": 0, "point_deductions": 1})
    assert [row["registration_id"] for row in staffel["point_deductions"]] == [world["reg_a"]["id"]]

    banned = await flow.post(url, json={**base, "kind": "player_ban", "target_type": "player", "user_id": person, "matches": 1})
    assert banned.status_code == 200, banned.text
    told = await notes_of(flow, world["users"]["Duellant A"], "league_sanction")
    assert told and not team_free(told), told


@pytest.mark.asyncio
async def test_the_reminder_before_the_match_reaches_both_people(flow):
    from services import league_reminders
    from services.league_reminder_rules import DEFAULTS as REMINDER_DEFAULTS

    world = await solo_match_world(flow, reminder_rules={**REMINDER_DEFAULTS, "upcoming": True})
    now = now_utc()
    start = now + timedelta(hours=int(REMINDER_DEFAULTS["upcoming_early_hours"]))
    await flow.db.matches_v2.update_one({"id": world["match"]["id"]}, {"$set": {"scheduled_at": start.isoformat(), "status": "scheduled"}})
    tournament = await flow.db.tournaments.find_one({"id": world["tournament"]["id"]}, {"_id": 0})
    counts = await league_reminders.sweep(flow.db, [tournament], now=now)
    assert counts[league_reminders.EARLY] == 1, counts
    for name, other in (("Duellant A", "Duellant B"), ("Duellant B", "Duellant A")):
        upcoming = [note for note in await notes_of(flow, world["users"][name]) if str(note.get("title")).startswith("Liga-Spiel in")]
        assert len(upcoming) == 1 and f"gegen {other}" in upcoming[0]["body"], (name, upcoming)
        assert not team_free(upcoming)


@pytest.mark.asyncio
async def test_assigning_a_person_after_the_start_is_a_late_entry_like_a_co_team(flow):
    """Sonderweg „Spieler zuteilen“ nach „Liga starten“: dieselbe Nachmeldung wie beim Co-Team - erst die Vorschau, dann die Spiele;
    die Prüfungen des Zuteilens (schon in der Staffel, Konto gesperrt) gelten weiter."""
    world = await solo_season(flow, players=3)
    tid = world["tid"]
    flow.act_as(world["lead"])
    ok(await flow.post(f"/api/tournaments/{tid}/status", json={"status": "live"}))
    start = (now_utc() - timedelta(days=10)).isoformat()
    await flow.db.league_seasons.update_one({"id": world["season"]["id"]}, {"$set": {"start_date": start}})
    await flow.db.tournaments.update_many({"id": tid}, {"$set": {"start_date": start}})
    before = await fixed_matches(flow, tid)

    again = await flow.post(f"/api/tournaments/{tid}/squad-registrations", json={"user_id": world["people"][0]["id"]})
    assert again.status_code == 409 and "steht schon in dieser Staffel" in again.json()["detail"], again.text
    banned = await flow.add_user(name="Gesperrt")
    await flow.db.users.update_one({"id": banned["id"]}, {"$set": {"is_banned": True}})
    refused = await flow.post(f"/api/tournaments/{tid}/squad-registrations", json={"user_id": banned["id"]})
    assert refused.status_code == 400, refused.text

    late_person = await flow.add_user(name="Duellant Spaet")
    assigned = ok(await flow.post(f"/api/tournaments/{tid}/squad-registrations", json={"user_id": late_person["id"]}))["registration"]
    assert assigned["late_entry"]["state"] == "open" and assigned["team_id"] is None
    assert await fixed_matches(flow, tid) == before, "das Zuteilen allein legt kein Spiel an"
    url = f"{STAFFELN}/{tid}/late-entries/{assigned['id']}"
    preview = ok(await flow.get(url))
    assert preview["pairings"], preview
    ok(await flow.post(url, json={"fingerprint": preview["fingerprint"]}))
    added = [match for match in await fixed_matches(flow, tid) if assigned["id"] in {slot["registration_id"] for slot in match["slots"]}]
    assert len(added) == len(preview["pairings"])
    told = await notes_of(flow, late_person)
    assert told and not team_free(told), told


@pytest.mark.asyncio
async def test_a_broadcast_to_all_players_reaches_every_person_of_the_solo_season(flow):
    """Die Rundnachricht im Leitstand: In der Solo-Liga zeigt das Web nur den Kreis „Alle Spieler“ - er erreicht jede Person."""
    world = await solo_match_world(flow)
    lead = await lead_of(flow, world, "matches", "results", "broadcast", "season")
    flow.act_as(lead)
    answer = await flow.post(f"{ADMIN}/seasons/{world['season']['id']}/broadcast/preview", json={"audience": "players", "scope": "season"})
    assert answer.status_code == 200, answer.text
    assert answer.json()["recipients"] == 2
