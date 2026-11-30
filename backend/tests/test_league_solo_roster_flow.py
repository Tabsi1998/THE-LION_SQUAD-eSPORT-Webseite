"""Kader und Berechtigung je Person in der Solo-Liga (#1629, P3, S8). Erfundene Namen und IDs.

In einer Solo-Staffel ist der Kader die Person selbst: Kaderregeln (Mindest-/Höchstkader, ein Team je Season, Wartezeit, Stichtag,
Transfers) gelten dort nicht - auch wenn die Season sie trägt. Es bleiben die Regeln je Person: Spiel-ID (Format, einmal je Season),
Plattform, Mindestalter, Kontosperre und Sperren der Liga-Leitung. Dieselbe Prüfung (``league_eligibility``) gilt für Anmeldung, Aufstellung
und Check-in; aufgestellt und eingecheckt wird automatisch die Person, ohne Liste. Team-Ligen bleiben, wie sie sind (Gegenproben unten).
"""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from league_solo_world import TEAM_LEFTOVERS, duel_ids, solo_match_world  # noqa: E402
from models import now_utc  # noqa: E402
from services import checkin_rules, league_eligibility, league_open_points, league_roster  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def uid(world: dict, name: str) -> str:
    return world["users"][name]["id"]


async def lead_of(flow, world: dict) -> dict:
    lead = await flow.add_user(name="Ligaleitung")
    await flow.db.league_staff.insert_one({"id": new_id(), "league_id": world["league"]["id"], "user_id": lead["id"],
                                           "capabilities": ["matches", "results", "roster"], "created_at": now_utc().isoformat()})
    return lead


def two_nil(world: dict, **extra) -> dict:
    """Duellant A gewinnt 2:0 (Hafen in Stellung, Turm in Suchen)."""
    win, lose = world["reg_a"]["id"], world["reg_b"]["id"]
    games = [{"position": 1, "mode": "stellung", "map_id": "map-hafen", "winner_registration_id": win, "scores": {win: 250, lose: 180}},
             {"position": 2, "mode": "suchen", "map_id": "map-turm", "winner_registration_id": win}]
    return {"results": [{"registration_id": win, "rank": 1, "score": 2}, {"registration_id": lose, "rank": 2, "score": 0}],
            "games": games, **extra}


async def state_of(flow, world: dict, name: str, squad_id: str | None = None) -> dict:
    tournament = await flow.db.tournaments.find_one({"id": world["tournament"]["id"]}, {"_id": 0})
    ctx = await league_eligibility.context_for_tournament(flow.db, tournament, [uid(world, name)])
    return league_eligibility.status(ctx, uid(world, name), squad_id)


# ---------------------------------------------------------------- Die eine Prüfung je Person

@pytest.mark.asyncio
async def test_squad_rules_never_reach_a_person_in_a_solo_staffel(flow):
    """Ein Kader-Eintrag aus einem Co-Team (spät gekommen, Wartezeit läuft) - in der Solo-Staffel zählt er nicht."""
    world = await solo_match_world(flow, with_ids=True)
    await flow.db.league_rosters.insert_one({
        "id": new_id(), "season_id": world["season"]["id"], "league_id": world["league"]["id"], "user_id": uid(world, "Duellant A"),
        "squad_ids": ["altes-co-team"], "late_squad_ids": ["altes-co-team"], "wait_from": {"altes-co-team": now_utc().isoformat()},
        "player_ids": {"activision_id": "Duellreg_a#1000001"}, "id_text": "Duellreg_a#1000001", "locked_at": now_utc().isoformat()})
    row = await state_of(flow, world, "Duellant A")
    assert row["ok"] is True and row["state"] == "locked", row
    # Auch mit einem Co-Team als Angabe: In der Solo-Staffel gibt es keines.
    assert (await state_of(flow, world, "Duellant A", "altes-co-team"))["ok"] is True


@pytest.mark.asyncio
async def test_the_rules_of_the_person_still_hold_in_the_solo_staffel(flow):
    world = await solo_match_world(flow, with_ids=True, season={"min_age": 18})
    assert (await state_of(flow, world, "Duellant A"))["state"] == "age_missing"
    await flow.db.users.update_one({"id": uid(world, "Duellant A")}, {"$set": {"birth_date": "1990-01-01"}})
    assert (await state_of(flow, world, "Duellant A"))["ok"] is True
    # Spiel-ID: dieselbe ID wie eine schon festgehaltene einer anderen Person - nie mit Namen.
    await flow.db.league_rosters.insert_one({"id": new_id(), "season_id": world["season"]["id"], "user_id": uid(world, "Duellant B"),
                                             "player_ids": {"activision_id": "Gleich#1234567"}, "locked_at": now_utc().isoformat()})
    await flow.db.users.update_one({"id": uid(world, "Duellant A")}, {"$set": duel_ids("Gleich#1234567")})
    taken = await state_of(flow, world, "Duellant A")
    assert taken["state"] == "taken" and "Duellant B" not in taken["reason"]
    await flow.db.users.update_one({"id": uid(world, "Duellant A")}, {"$set": {**duel_ids(None)}})
    assert (await state_of(flow, world, "Duellant A"))["state"] == "missing"
    await flow.db.users.update_one({"id": uid(world, "Duellant A")}, {"$set": {"is_banned": True}})
    assert (await state_of(flow, world, "Duellant A"))["state"] == "banned"


# ---------------------------------------------------------------- Check-in: die Person selbst

def soon() -> str:
    return now_utc().replace(microsecond=0).isoformat()


async def checkin_world(flow, **season) -> dict:
    """Check-in-Regeln mit „mindestens 3 Anwesende“ (Rest einer Team-Vorgabe) - in der Solo-Staffel reicht die Person."""
    world = await solo_match_world(flow, season=season or None, checkin={**checkin_rules.DEFAULTS, "min_present": 3})
    await flow.db.matches_v2.update_one({"id": world["match"]["id"]}, {"$set": {"scheduled_at": soon()}})
    return world


async def checkin(flow, world: dict, name: str, present: list[str] | None = None):
    flow.act_as(world["users"][name])
    return await flow.post(f"/api/matches/{world['match']['id']}/checkin", json={"present": present or []})


@pytest.mark.asyncio
async def test_the_person_checks_in_alone_without_a_list(flow):
    world = await checkin_world(flow)
    done = await checkin(flow, world, "Duellant A")
    assert done.status_code == 200, done.text
    stored = await flow.reload(world["match"])
    assert stored["flow"]["checkin"][world["reg_a"]["id"]]["present"] == [uid(world, "Duellant A")]
    again = await checkin(flow, world, "Duellant A", [uid(world, "Duellant A")])
    assert again.status_code == 200 and again.json()["idempotent_replay"] is True, "dieselbe Person, derselbe Eintrag"
    flow.act_as(world["users"]["Duellant A"])
    block = (await flow.get(f"/api/matches/{world['match']['id']}/page")).json()["checkin"]
    assert block["min_present"] == 1 and block["auto_present"] is True and block["rules"]["min_present"] == 1


@pytest.mark.asyncio
async def test_check_in_refuses_others_and_a_person_who_may_not_play(flow):
    world = await checkin_world(flow, min_age=18)
    other = await checkin(flow, world, "Duellant A", [uid(world, "Fremd")])
    assert other.status_code == 422 and "Kader" in other.json()["detail"]
    flow.act_as(world["users"]["Duellant A"])
    block = (await flow.get(f"/api/matches/{world['match']['id']}/page")).json()["checkin"]
    assert block["can_checkin"] is False and "Geburtsdatum" in block["checkin_hint"], block["checkin_hint"]
    assert "Kader" not in block["checkin_hint"], "kein Co-Team-Satz für eine Person"
    refused = await checkin(flow, world, "Duellant A")
    assert refused.status_code == 422 and "Geburtsdatum" in refused.json()["detail"], refused.text
    await flow.db.users.update_one({"id": uid(world, "Duellant A")}, {"$set": {"birth_date": "1990-01-01"}})
    assert (await checkin(flow, world, "Duellant A")).status_code == 200


@pytest.mark.asyncio
async def test_the_check_in_rules_of_a_solo_season_keep_one_person_present(flow):
    world = await solo_match_world(flow)
    flow.act_as(await flow.add_staff())
    url = f"/api/admin/leagues/seasons/{world['season']['id']}/checkin-rules"
    refused = await flow.put(url, json={"min_present": 2})
    assert refused.status_code == 422 and "Solo-Liga" in refused.json()["detail"], refused.text
    saved = await flow.put(url, json={"min_present": 1, "opens_minutes_before": 20})
    assert saved.status_code == 200, saved.text
    assert saved.json()["checkin_rules"]["min_present"] == 1 and saved.json()["defaults"]["min_present"] == 1
    assert (await flow.get(url)).json()["participant_kind"] == "solo", "die Verwaltung sperrt das Feld"


# ---------------------------------------------------------------- Aufstellung: automatisch die Person

async def report(flow, world: dict, name: str, **extra):
    flow.act_as(world["users"][name])
    return await flow.post(f"/api/matches/{world['match']['id']}/report", json=two_nil(world, **extra))


@pytest.mark.asyncio
async def test_the_report_lists_the_person_without_a_lineup_step(flow):
    world = await solo_match_world(flow)
    first = await report(flow, world, "Duellant A")
    assert first.status_code == 200, first.text
    stored = await flow.reload(world["match"])
    assert stored["reports"][-1]["lineup"] == [uid(world, "Duellant A")]
    second = await report(flow, world, "Duellant B")
    assert second.status_code == 200, second.text
    done = await flow.reload(world["match"])
    assert done["status"] == "completed"
    assert done["lineups"] == {world["reg_a"]["id"]: [uid(world, "Duellant A")], world["reg_b"]["id"]: [uid(world, "Duellant B")]}
    assert not done.get("lineups_missing")
    flow.act_as(world["users"]["Duellant A"])
    league = (await flow.get(f"/api/matches/{world['match']['id']}/page")).json()["league"]
    assert league["auto_lineup"] is True


@pytest.mark.asyncio
async def test_a_confirmation_from_the_app_and_the_automation_list_the_person(flow):
    """Bestätigt die Gegenseite ohne Maps (App) oder gar nicht (48-h-Automatik), fehlt in der Solo-Staffel trotzdem keine Liste."""
    from services import match_deadline_sweep

    app = await solo_match_world(flow)
    assert (await report(flow, app, "Duellant A")).status_code == 200
    flow.act_as(app["users"]["Duellant B"])
    confirmed = await flow.post(f"/api/matches/{app['match']['id']}/report", json={"results": two_nil(app)["results"]})
    assert confirmed.status_code == 200, confirmed.text
    done = await flow.reload(app["match"])
    assert done["status"] == "completed" and not done.get("lineups_missing")
    assert done["lineups"][app["reg_b"]["id"]] == [uid(app, "Duellant B")]

    auto = await solo_match_world(flow)
    assert (await report(flow, auto, "Duellant A")).status_code == 200
    stored = await flow.reload(auto["match"])
    stored["reports"][-1]["at"] = (now_utc() - timedelta(hours=72)).isoformat()
    await flow.db.matches_v2.update_one({"id": stored["id"]}, {"$set": {"reports": stored["reports"]}})
    tournament = await flow.db.tournaments.find_one({"id": auto["tournament"]["id"]}, {"_id": 0})
    assert await match_deadline_sweep._auto_confirm(flow.db, tournament, stored["id"], None, now_utc() + timedelta(days=10)) == 1
    done = await flow.reload(auto["match"])
    assert done["status"] == "completed" and done["lineups_missing"] == []
    assert done["lineups"] == {auto["reg_a"]["id"]: [uid(auto, "Duellant A")], auto["reg_b"]["id"]: [uid(auto, "Duellant B")]}
    assert await flow.db.notifications.count_documents({"meta.reason": {"$regex": "lineup"}}) == 0, "keine Erinnerung „Liste fehlt“"


async def born(flow, world: dict, *names: str) -> None:
    for name in names:
        await flow.db.users.update_one({"id": uid(world, name)}, {"$set": {"birth_date": "1990-01-01"}})


async def app_confirm(flow, world: dict, name: str):
    flow.act_as(world["users"][name])
    return await flow.post(f"/api/matches/{world['match']['id']}/report", json={"results": two_nil(world)["results"]})


@pytest.mark.asyncio
async def test_a_person_who_may_not_play_cannot_confirm_from_the_app(flow):
    """Review MUSS 1 (A): Bestätigt eine Person ohne Geburtsdatum (Mindestalter 18) aus der App, gilt das Ergebnis nicht - 422 mit dem
    eigenen Grund, wie beim Check-in. Ist sie spielberechtigt, geht es."""
    world = await solo_match_world(flow, season={"min_age": 18})
    await born(flow, world, "Duellant A")
    assert (await report(flow, world, "Duellant A")).status_code == 200
    refused = await app_confirm(flow, world, "Duellant B")
    assert refused.status_code == 422 and "Duellant B" in refused.json()["detail"] and "Geburtsdatum" in refused.json()["detail"], refused.text
    stored = await flow.reload(world["match"])
    assert stored["status"] != "completed" and not stored.get("lineups") and len(stored["reports"]) == 1
    await born(flow, world, "Duellant B")
    assert (await app_confirm(flow, world, "Duellant B")).status_code == 200
    done = await flow.reload(world["match"])
    assert done["status"] == "completed" and done["lineups"][world["reg_b"]["id"]] == [uid(world, "Duellant B")]


@pytest.mark.asyncio
async def test_the_automation_lists_only_people_who_may_play_and_tells_the_lead(flow):
    """Review MUSS 1 (B): Die 48-h-Automatik trägt nur spielberechtigte Personen ein. Eine gesperrte Person bleibt in ``lineups_missing``;
    statt einer Bitte zum Nachtragen (geht in der Solo-Liga nicht) hört die Leitung davon, mit Protokoll."""
    from services import match_deadline_sweep

    world = await solo_match_world(flow)
    lead = await lead_of(flow, world)
    assert (await report(flow, world, "Duellant A")).status_code == 200
    await flow.db.users.update_one({"id": uid(world, "Duellant B")}, {"$set": {"is_banned": True}})
    stored = await flow.reload(world["match"])
    stored["reports"][-1]["at"] = (now_utc() - timedelta(hours=72)).isoformat()
    await flow.db.matches_v2.update_one({"id": stored["id"]}, {"$set": {"reports": stored["reports"]}})
    tournament = await flow.db.tournaments.find_one({"id": world["tournament"]["id"]}, {"_id": 0})
    assert await match_deadline_sweep._auto_confirm(flow.db, tournament, stored["id"], None, now_utc() + timedelta(days=10)) == 1
    done = await flow.reload(world["match"])
    assert done["status"] == "completed"
    assert done["lineups"] == {world["reg_a"]["id"]: [uid(world, "Duellant A")]}
    assert done["lineups_missing"] == [world["reg_b"]["id"]]
    notes = await flow.db.notifications.find({"meta.reason": "solo_person_blocked"}, {"_id": 0}).to_list(10)
    assert [row["user_id"] for row in notes] == [lead["id"]] and "Duellant B" in notes[0]["body"], notes
    assert await flow.db.notifications.count_documents({"meta.reason": "lineup_missing"}) == 0, "niemand soll nachtragen, was es nicht gibt"
    audit = await flow.db.audit_logs.find_one({"action": "match.lineup.person_blocked"}, {"_id": 0})
    assert audit and audit["data"]["registration_ids"] == [world["reg_b"]["id"]]
    # Ein zweiter Lauf meldet und protokolliert nicht noch einmal (Nachprüfung, Kleinigkeit 2).
    from services import league_games

    await league_games.tell_missing_lineups(flow.db, done, [world["reg_b"]["id"]])
    assert await flow.db.notifications.count_documents({"meta.reason": "solo_person_blocked"}) == 1
    assert await flow.db.audit_logs.count_documents({"action": "match.lineup.person_blocked"}) == 1

    # Nach der Frist (Nachprüfung, SOLLTE 1): keine Sackgasse - kein „überfällig“, keine Team-Nachricht, keine Leitstand-Aufgabe.
    # Die Gegenprobe für Team-Staffeln steht in test_league_participants_flow (Nachricht) und test_league_desk_flow (Aufgabe).
    assert await match_deadline_sweep.sweep_overdue_lineups(flow.db, now=now_utc() + timedelta(days=30)) == 0
    after = await flow.reload(world["match"])
    assert not after.get("lineup_overdue_at")
    assert await flow.db.notifications.count_documents({"meta.reason": "lineup_overdue"}) == 0
    flow.act_as(lead)
    board = await flow.get(f"/api/admin/leagues/seasons/{world['season']['id']}/desk")
    assert board.status_code == 200, board.text
    assert not next((row["items"] for row in board.json()["groups"] if row["key"] == "lineups"), [])
    # Auch ein älterer Stand mit Merker zeigt in der Solo-Staffel weder Aufgabe noch „überfällig“.
    await flow.db.matches_v2.update_one({"id": world["match"]["id"]}, {"$set": {"lineup_overdue_at": now_utc().isoformat()}})
    board = await flow.get(f"/api/admin/leagues/seasons/{world['season']['id']}/desk")
    assert not next((row["items"] for row in board.json()["groups"] if row["key"] == "lineups"), [])
    flow.act_as(world["users"]["Duellant A"])
    assert (await flow.get(f"/api/matches/{world['match']['id']}/page")).json()["league"]["lineup_overdue"] is False


@pytest.mark.asyncio
async def test_the_lead_enters_a_result_without_a_person_who_may_not_play(flow):
    """Review SOLLTE 2: wie in Team-Ligen - die Leitung trägt das Ergebnis ein, die nicht spielberechtigte Seite steht ohne Liste in
    ``lineups_missing``. Eine fremde Person bleibt 422. Ebenso ein gelöschtes Konto."""
    world = await solo_match_world(flow, season={"min_age": 18})
    await born(flow, world, "Duellant A")
    flow.act_as(await lead_of(flow, world))
    url = f"/api/matches/{world['match']['id']}/result"
    stranger = await flow.post(url, json={**two_nil(world), "lineups": {world["reg_b"]["id"]: [uid(world, "Fremd")]}, "reason": "per Discord"})
    assert stranger.status_code == 422 and "Kader" in stranger.json()["detail"], stranger.text
    entered = await flow.post(url, json={**two_nil(world), "reason": "Ergebnis per Discord"})
    assert entered.status_code == 200, entered.text
    done = await flow.reload(world["match"])
    assert done["lineups"] == {world["reg_a"]["id"]: [uid(world, "Duellant A")]} and done["lineups_missing"] == [world["reg_b"]["id"]]
    from services.match_overview import own_match_tasks

    regs = await flow.db.tournament_registrations.find({"user_id": uid(world, "Duellant B")}, {"_id": 0}).to_list(5)
    tasks = await own_match_tasks(flow.db, world["users"]["Duellant B"], regs)
    assert not [row for row in tasks if row["task"] == "lineup"], "kein „Aufstellung nachtragen“ in der Solo-Liga"

    gone = await solo_match_world(flow, lineup_mode="per_map")
    await flow.db.users.update_one({"id": uid(gone, "Duellant B")}, {"$set": {"is_active": False, "is_banned": True, "display_name": "Gelöschter User"}})
    flow.act_as(await lead_of(flow, gone))
    entered = await flow.post(f"/api/matches/{gone['match']['id']}/result", json={**two_nil(gone), "reason": "Ergebnis per Discord"})
    assert entered.status_code == 200, entered.text
    done = await flow.reload(gone["match"])
    assert all(game["lineups"] == {gone["reg_a"]["id"]: [uid(gone, "Duellant A")]} for game in done["games"])
    assert done["lineups_missing"] == [gone["reg_b"]["id"]]
    erased = await solo_match_world(flow)
    await flow.db.users.delete_one({"id": uid(erased, "Duellant A")})
    flow.act_as(await lead_of(flow, erased))
    again = await flow.post(f"/api/matches/{erased['match']['id']}/result", json={**two_nil(erased), "reason": "Konto ganz entfernt"})
    assert again.status_code == 200, again.text
    done = await flow.reload(erased["match"])
    assert done["lineups"] == {erased["reg_b"]["id"]: [uid(erased, "Duellant B")]}, "ein Konto, das es nicht mehr gibt, steht auf keiner Liste"
    assert done["lineups_missing"] == [erased["reg_a"]["id"]]


@pytest.mark.asyncio
async def test_a_solo_report_takes_nobody_else(flow):
    world = await solo_match_world(flow)
    other = await report(flow, world, "Duellant A", lineup=[uid(world, "Fremd")])
    assert other.status_code == 422 and "Kader" in other.json()["detail"], other.text
    await flow.db.users.update_one({"id": uid(world, "Duellant A")}, {"$set": {"is_banned": True}})
    banned = await report(flow, world, "Duellant B")
    assert banned.status_code == 200, "die eigene Seite ist spielberechtigt"


@pytest.mark.asyncio
async def test_per_map_lineups_are_the_person_too(flow):
    world = await solo_match_world(flow, lineup_mode="per_map")
    first = await report(flow, world, "Duellant A")
    assert first.status_code == 200, first.text
    games = (await flow.reload(world["match"]))["reports"][-1]["games"]
    assert all(game["lineups"] == {world["reg_a"]["id"]: [uid(world, "Duellant A")]} for game in games)
    assert (await report(flow, world, "Duellant B")).status_code == 200
    done = await flow.reload(world["match"])
    assert done["status"] == "completed" and not done.get("lineups_missing")
    assert all(set(game["lineups"]) == {world["reg_a"]["id"], world["reg_b"]["id"]} for game in done["games"])


@pytest.mark.asyncio
async def test_the_lead_enters_a_solo_result_without_lists(flow):
    world = await solo_match_world(flow)
    flow.act_as(await lead_of(flow, world))
    entered = await flow.post(f"/api/matches/{world['match']['id']}/result", json={**two_nil(world), "reason": "Ergebnis per Discord"})
    assert entered.status_code == 200, entered.text
    done = await flow.reload(world["match"])
    assert done["lineups"] == {world["reg_a"]["id"]: [uid(world, "Duellant A")], world["reg_b"]["id"]: [uid(world, "Duellant B")]}
    assert not done.get("lineups_missing")


# ---------------------------------------------------------------- Kaderübersicht, eigener Stand, Stichtag

@pytest.mark.asyncio
async def test_the_roster_overview_lists_each_person_without_squad_rules(flow):
    world = await solo_match_world(flow, with_ids=True, season={"min_age": 18})
    flow.act_as(await lead_of(flow, world))
    answer = await flow.get(f"/api/admin/leagues/seasons/{world['season']['id']}/roster")
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["kind"] == "solo"
    names = sorted(row["display_name"] for row in body["squads"])
    assert names == ["Duellant A", "Duellant B"]
    row = next(row for row in body["squads"] if row["display_name"] == "Duellant A")
    assert row["squad_id"] is None and row["member_count"] == 1 and row["short"] is False and row["min_squad_size"] == 1
    assert [player["id"] for player in row["players"]] == [uid(world, "Duellant A")]
    assert row["players"][0]["eligibility"]["state"] == "age_missing" and "birth_date" not in str(body)
    rules = body["rules"]
    assert rules["participant_kind"] == "solo" and rules["min_age"] == 18
    assert rules["one_team_per_season"] is False and rules["new_player_wait_days"] == 0 and rules["roster_deadline"] is None
    assert rules["transfer_windows"] == [] and rules["max_squad_size"] is None
    assert body["season"]["roster_deadline"] is None, "der Stichtag gilt nur für Co-Teams"


@pytest.mark.asyncio
async def test_the_lead_approves_a_new_id_of_a_person(flow):
    world = await solo_match_world(flow, with_ids=True)
    flow.act_as(await lead_of(flow, world))
    approved = await flow.post(f"/api/admin/leagues/seasons/{world['season']['id']}/roster/{uid(world, 'Duellant A')}/approve",
                               json={"reason": "Konto gewechselt, per Discord belegt"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["state"] == "locked"
    stranger = await flow.post(f"/api/admin/leagues/seasons/{world['season']['id']}/roster/{uid(world, 'Fremd')}/approve",
                               json={"reason": "Konto gewechselt"})
    assert stranger.status_code == 404
    assert stranger.json()["detail"] == "Diese Person spielt in dieser Season nicht.", "kein Co-Team-Satz in der Solo-Liga"


@pytest.mark.asyncio
async def test_a_solo_season_has_no_roster_deadline(flow):
    world = await solo_match_world(flow)
    flow.act_as(await lead_of(flow, world))
    refused = await flow.put(f"/api/admin/leagues/seasons/{world['season']['id']}/roster-settings", json={"roster_deadline": "2026-12-01"})
    assert refused.status_code == 409 and "Solo-Liga" in refused.json()["detail"], refused.text
    cleared = await flow.put(f"/api/admin/leagues/seasons/{world['season']['id']}/roster-settings", json={"roster_deadline": None})
    assert cleared.status_code == 200, "einen alten Stichtag entfernen geht"


@pytest.mark.asyncio
async def test_the_person_sees_the_own_state_and_id_of_the_solo_season(flow):
    world = await solo_match_world(flow, with_ids=True, season={"min_age": 18})
    # Wie beim Zuteilen (S.1): Die Spiel-ID der Person wird für die Season festgehalten - die Person ist ihr eigener Kader.
    tournament = await flow.db.tournaments.find_one({"id": world["tournament"]["id"]}, {"_id": 0})
    found = await league_roster.after_assign(flow.db, tournament, world["reg_a"], {"id": None, "member_ids": [uid(world, "Duellant A")]}, None)
    assert found[uid(world, "Duellant A")]["state"] == "locked"
    flow.act_as(world["users"]["Duellant A"])
    items = (await flow.get("/api/me/league-eligibility")).json()["items"]
    assert len(items) == 1 and items[0]["season_id"] == world["season"]["id"] and items[0]["state"] == "age_missing"
    assert items[0]["squad_id"] is None and items[0]["squad_name"] is None
    ids = (await flow.get("/api/me/league-ids")).json()["items"]
    assert [row["season_id"] for row in ids] == [world["season"]["id"]]
    flow.act_as(world["users"]["Fremd"])
    assert (await flow.get("/api/me/league-eligibility")).json()["items"] == []


# ---------------------------------------------------------------- Erinnerung vor dem ersten Spiel

@pytest.mark.asyncio
async def test_the_person_hears_what_is_missing_before_the_first_match(flow):
    world = await solo_match_world(flow, season={"min_age": 18}, checkin=dict(checkin_rules.DEFAULTS))
    await flow.db.matches_v2.update_one({"id": world["match"]["id"]}, {"$set": {"scheduled_at": (now_utc() + timedelta(hours=3)).isoformat()}})
    sent = await league_open_points.remind_before_first_match(flow.db)
    assert sent == 2, "je Person eine Nachricht, keine Kader-Übersicht"
    notes = await flow.db.notifications.find({"meta.reason": "league_open_points"}, {"_id": 0}).to_list(10)
    assert {row["user_id"] for row in notes} == {uid(world, "Duellant A"), uid(world, "Duellant B")}
    assert all(row["title"] == "Angabe für die Liga fehlt" and "Geburtsdatum" in row["body"] for row in notes)
    assert await league_open_points.remind_before_first_match(flow.db) == 0, "einmal"


@pytest.mark.asyncio
async def test_open_points_of_a_person_have_no_squad_shortfall(flow):
    world = await solo_match_world(flow, season={"min_age": 18})
    tournament = await flow.db.tournaments.find_one({"id": world["tournament"]["id"]}, {"_id": 0})
    ctx = await league_eligibility.context_for_tournament(flow.db, tournament, [uid(world, "Duellant A")])
    points = league_eligibility.open_points(ctx, {"id": None, "member_ids": [uid(world, "Duellant A")]},
                                            minimum=league_eligibility.ready_minimum(tournament))
    assert points["shortfall"] is None and [row["state"] for row in points["players"]] == ["age_missing"]


# ---------------------------------------------------------------- Gegenproben: Team-Ligen wie vorher

@pytest.mark.asyncio
async def test_team_leagues_keep_every_squad_rule(flow):
    from test_league_roster_flow import id_world

    w = await id_world(flow, deadline="2020-01-01")
    await flow.db.league_seasons.update_one({"id": w["season_id"]}, {"$set": {k: v for k, v in TEAM_LEFTOVERS.items() if k != "roster_deadline"}})
    staff = await flow.add_staff()
    flow.act_as(staff)
    body = (await flow.get(f"/api/admin/leagues/seasons/{w['season_id']}/roster")).json()
    assert "kind" not in body and "participant_kind" not in body["rules"]
    assert body["rules"]["one_team_per_season"] is True and body["rules"]["new_player_wait_days"] == 7
    assert body["rules"]["roster_deadline"] == "2020-01-01" and body["rules"]["transfer_open"] is True
    assert all(row["squad_id"] for row in body["squads"]), "Zeilen je Co-Team wie bisher"
    saved = await flow.put(f"/api/admin/leagues/seasons/{w['season_id']}/roster-settings", json={"roster_deadline": "2026-12-01"})
    assert saved.status_code == 200, saved.text
    checkin = await flow.put(f"/api/admin/leagues/seasons/{w['season_id']}/checkin-rules", json={"min_present": 3})
    assert checkin.status_code == 200 and checkin.json()["checkin_rules"]["min_present"] == 3, checkin.text
    assert "participant_kind" not in (await flow.get(f"/api/admin/leagues/seasons/{w['season_id']}/checkin-rules")).json()
    tournament = await flow.db.tournaments.find_one({"id": w["tournament"]["id"]}, {"_id": 0})
    member = w["users"]["Mila"]["id"]
    await flow.db.league_rosters.update_one({"season_id": w["season_id"], "user_id": member},
                                            {"$set": {"late_squad_ids": [w["squad_a"]["id"]]}}, upsert=True)
    ctx = await league_eligibility.context_for_tournament(flow.db, tournament, [member])
    assert league_eligibility.status(ctx, member, w["squad_a"]["id"])["state"] == "late", "der Stichtag greift im Co-Team weiter"
    stranger = await flow.add_user(name="Niemand")
    refused = await flow.post(f"/api/admin/leagues/seasons/{w['season_id']}/roster/{stranger['id']}/approve", json={"reason": "Konto gewechselt"})
    assert refused.status_code == 404 and refused.json()["detail"] == "Diese Person spielt in keinem Co-Team dieser Season."
