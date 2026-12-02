"""Fristen nach dem Zurücknehmen einer Absage (#2766, Fabian 02.12.2026, Mittel 3): Spieler-Fristen ruhen für die Dauer der Absage, Fristen der
Leitung nicht. Je Aufrufer derselbe Fall mit und ohne Ruhezeit, dazu Wächter (jeder Aufrufer sagt es ausdrücklich, keine Feldliste vergisst die
Ruhezeiten), der feste alte Termin eines Verschiebungsantrags und das Zurücknehmen über die Season. Nur erfundene Namen.
"""
import ast
import inspect
import pathlib
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_league_staffel_restore_flow import ADMIN, build, docs, flow, new_id, now_utc, ok  # noqa: E402,F401 - ``flow`` ist die Fixture
from services.date_text import as_utc  # noqa: E402

BACKEND = pathlib.Path(__file__).resolve().parents[1]
REST_END = datetime(2026, 6, 10, 12, tzinfo=timezone.utc)
REST = timedelta(days=5)
START = REST_END - timedelta(days=6)  # Die Frist beginnt einen Tag vor der Absage.
PLAIN = {"id": "t-probe", "format": "league", "league_context": {"league_id": "l", "season_id": "s"}, "event_mode": "online",
         "start_date": "2026-01-05T18:00:00+00:00", "matchday_days": 7}
RESTED = {**PLAIN, "deadline_rests": [{"from": (REST_END - REST).isoformat(), "to": REST_END.isoformat()}]}


def both(compute):
    """Dieselbe Rechnung ohne und mit Ruhezeit."""
    return compute(PLAIN), compute(RESTED)


# ---------------------------------------------------------------- Grundregel

def test_overlapping_rests_count_once():
    from services.matchday_schedule import after_rests

    rests = {"deadline_rests": [{"from": "2026-06-10T00:00:00+00:00", "to": "2026-06-15T00:00:00+00:00"},
                                {"from": "2026-06-12T00:00:00+00:00", "to": "2026-06-17T00:00:00+00:00"}]}
    due = datetime(2026, 6, 11, tzinfo=timezone.utc)
    assert after_rests(rests, due) == due + timedelta(days=7)


def test_response_deadline_asks_every_caller_about_rests():
    from services.matchday_schedule import response_deadline

    with pytest.raises(TypeError):
        response_deadline(RESTED, START, 48)  # noqa - ohne ``rests`` geht es nicht
    assert response_deadline(RESTED, START, 48, rests=True) == START + timedelta(hours=48) + REST
    assert response_deadline(RESTED, START, 48, rests=False) == START + timedelta(hours=48)


def test_every_response_deadline_call_says_rests_explicitly():
    """Wächter: Kein Aufruf im Backend lässt ``rests`` weg - nichts wird still über den Aufrufer gesteuert."""
    missing = []
    for path in sorted((BACKEND / "services").rglob("*.py")) + sorted((BACKEND / "routes").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", None)) == "response_deadline":
                if not any(keyword.arg == "rests" for keyword in node.keywords):
                    missing.append(f"{path.name}:{node.lineno}")
    assert missing == []


def test_no_tournament_projection_for_deadlines_forgets_the_rests():
    """Wächter: Eine Feldliste von Turnieren, die Fristen rechnet (sie nimmt Sperrzeiten mit), nimmt auch ``deadline_rests`` mit."""
    missing = []
    for path in sorted((BACKEND / "services").rglob("*.py")) + sorted((BACKEND / "routes").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                keys = {key.value for key in node.keys if isinstance(key, ast.Constant)}
                if "blocked_periods" in keys and "_id" in keys and "deadline_rests" not in keys:
                    missing.append(f"{path.name}:{node.lineno}")
    assert missing == []


# ---------------------------------------------------------------- VERLÄNGERN: Spieler-Fristen

def test_result_confirmation_rests():
    from services.match_deadlines import auto_confirm_due

    match = {"id": "m", "status": "waiting_result", "slots": [{"registration_id": "a"}, {"registration_id": "b"}],
             "reports": [{"registration_id": "a", "at": START.isoformat(), "results": []}]}
    plain, rested = both(lambda tournament: auto_confirm_due(match, tournament))
    assert rested == plain + REST


def test_check_in_no_show_proposal_rests():
    from services.checkin_rules import no_show_info

    # Das Spiel war kurz vor der Absage angesetzt - das Check-in-Fenster schloss erst in ihr.
    scheduled = REST_END - REST - timedelta(minutes=5)
    match = {"id": "m", "status": "scheduled", "scheduled_at": scheduled.isoformat(), "slots": [{"registration_id": "a"}, {"registration_id": "b"}]}
    plain, rested = both(lambda tournament: no_show_info(match, {**tournament, "checkin_rules": {"enabled": True}})["due_at"])
    assert rested == plain + REST


def test_result_missing_and_overdue_rest():
    from services.league_schedule_sweep import result_reminder_window_open

    rules = {"result_reminder_hours": 30, "result_overdue_hours": 60}
    now = START + timedelta(hours=31)
    plain, rested = both(lambda tournament: result_reminder_window_open(START, rules, now, tournament))
    assert (plain, rested) == (True, False)


def test_home_rule_and_answer_deadline_rest():
    from services.league_schedule import home_rule_at, normalize
    from services.league_schedule_sweep import home_rule_problem

    rules = normalize({})
    match = {"id": "m", "status": "scheduled", "slots": [{"registration_id": "a"}, {"registration_id": "b"}]}
    proposal = {"id": "p", "status": "pending", "actor_registration_id": "a", "created_at": START.isoformat(),
                "scheduled_at": (REST_END + timedelta(days=30)).isoformat()}
    now = START + timedelta(hours=int(rules["home_rule_hours"]) + 1)
    plain, rested = both(lambda tournament: home_rule_problem(tournament, match, proposal, rules, now))
    assert plain != "Frist läuft noch" and rested == "Frist läuft noch"
    page_plain, page_rested = both(lambda tournament: home_rule_at(tournament, match, [proposal], rules))
    assert page_plain != page_rested


def test_protest_and_appeal_windows_rest():
    from services.league_final import running_deadlines
    from services.match_disputes import league_window_of

    match = {"id": "m", "status": "forfeit", "completed_at": START.isoformat(), "slots": []}
    now = START + timedelta(hours=60)
    plain, rested = both(lambda tournament: league_window_of(match, tournament, 48, now))
    assert plain["open"] is False and rested["open"] is True and as_utc(rested["until"]) == START + timedelta(hours=48) + REST
    settings = {"protest_hours": 48, "appeal_hours": 48}
    plain, rested = both(lambda tournament: running_deadlines(match, tournament, settings, now))
    assert plain == [] and {row["kind"] for row in rested} == {"protest", "appeal"}


def test_sanction_appeal_and_lineup_amend_rest():
    from services.league_games import amend_deadline_for
    from services.league_sanctions import _appeal_until

    plain, rested = both(lambda tournament: as_utc(_appeal_until(None, tournament, START)))
    assert rested == plain + REST
    plain, rested = both(lambda tournament: amend_deadline_for(tournament, {"completed_at": START.isoformat()}))
    assert rested == plain + REST


def test_new_schedule_deadline_starts_now():
    """Ein neuer Vorschlag beginnt jetzt - eine vergangene Ruhezeit verlängert ihn nicht (``since`` ist jetzt)."""
    from routes.match_routes import _schedule_deadline

    rests = {**PLAIN, "deadline_rests": [{"from": (now_utc() - timedelta(days=9)).isoformat(), "to": (now_utc() - timedelta(days=2)).isoformat()}]}
    due = as_utc(_schedule_deadline({"settings": {}}, rests))
    assert abs((due - now_utc()) - timedelta(hours=72)) < timedelta(minutes=1)


# ---------------------------------------------------------------- NICHT VERLÄNGERN: Fristen der Leitung, Aufbewahrung, Vorfälle

def test_procedures_of_the_lead_do_not_rest():
    from services import league_procedure_sweep
    from services.league_procedures import _lead_hours

    plain, rested = both(lambda tournament: _lead_hours(SimpleNamespace(tournament=tournament), START, 48))
    assert plain == rested == START + timedelta(hours=48)
    assert inspect.getsource(league_procedure_sweep._step).count("rests=False") == 2


def test_proof_retention_never_ends_before_the_rested_protest_deadline():
    """Die Aufbewahrung ruht selbst nicht, endet aber nie vor der Protestfrist der Spieler - und die ist über die Ruhezeit verlängert
    (Spieler verlieren kein Recht): Löschdatum = max(Aufbewahrungsende, Protestfrist mit Ruhezeit)."""
    from services import match_proofs
    from services.match_proof_retention import protest_window

    hours = match_proofs.setting(PLAIN, None, "protest_hours")
    match = {"id": "m", "status": "completed", "completed_at": START.isoformat()}
    plain, rested = both(lambda tournament: protest_window(match, tournament, None))
    assert plain == (False, START + timedelta(hours=hours))
    assert rested == (False, START + timedelta(hours=hours) + REST)


@pytest.mark.asyncio
async def test_proofs_stay_while_the_rested_protest_deadline_runs(flow):
    """Season längst vorbei (samt ``evidence_keep_days``), das Spiel entschieden - aber die Protestfrist läuft dank der Ruhezeit noch: Der
    Nachweis bleibt. Ohne Ruhezeit wäre er fällig."""
    from services import match_proofs
    from services.match_proof_retention import _expired_league

    current = now_utc()
    hours = match_proofs.setting(PLAIN, None, "protest_hours")
    decided = current - timedelta(hours=hours + 1)
    season = {"id": new_id(), "closed_at": (current - timedelta(days=400)).isoformat()}
    await flow.db.league_seasons.insert_one(dict(season))
    match_id = new_id()
    await flow.db.matches_v2.insert_one({"id": match_id, "status": "completed", "completed_at": decided.isoformat()})
    rested = {**PLAIN, "id": new_id(), "league_context": {"league_id": "l", "season_id": season["id"]},
              "deadline_rests": [{"from": (decided + timedelta(hours=1)).isoformat(), "to": (current - timedelta(hours=1)).isoformat()}]}
    plain = {**rested, "id": new_id()}
    plain.pop("deadline_rests")
    for tournament in (rested, plain):
        await flow.db.match_proof_photos.insert_one({"id": new_id(), "status": "attached", "tournament_id": tournament["id"], "match_id": match_id,
                                                     "created_at": decided.isoformat(), "context": {"kind": "result"}})

    expired = await _expired_league(flow.db, current, {rested["id"]: rested, plain["id"]: plain})

    assert [row["tournament_id"] for row in expired] == [plain["id"]]


@pytest.mark.asyncio
async def test_the_veto_job_does_not_even_load_vetos_of_a_cancelled_staffel(flow, monkeypatch):
    """Der 10-Sekunden-Job fragt abgesagte Staffeln gar nicht erst ab - sonst holte er für dieselben Vetos immer wieder die Sperre."""
    from services import league_veto_sweep
    from services.league_veto_rules import RUNNING

    tid = new_id()
    await flow.db.tournaments.insert_one({"id": tid, "status": "cancelled", "league_context": {"league_id": "l", "season_id": "s"}})
    await flow.db.matches_v2.insert_one({"id": new_id(), "tournament_id": tid, "started_at": None,
                                         "flow": {"veto": {"status": RUNNING, "deadline_at": (now_utc() - timedelta(hours=1)).isoformat()}}})
    settled = []

    async def counting(db, row, now):
        settled.append(row["id"])
        return 0

    monkeypatch.setattr(league_veto_sweep, "_settle", counting)
    await league_veto_sweep.sweep(flow.db)
    assert settled == []


# ---------------------------------------------------------------- Mittel 1: Verschiebungsantrag endet am alten Termin

@pytest.mark.asyncio
async def test_a_reschedule_request_ends_at_its_old_time_for_job_page_and_accept_alike(flow):
    from services import league_schedule
    from services.league_schedule_sweep import expire_requests

    old_time = (now_utc() - timedelta(days=2)).isoformat()
    tournament = {**PLAIN, "id": new_id(), "deadline_rests": [{"from": (now_utc() - timedelta(days=5)).isoformat(), "to": now_utc().isoformat()}]}
    match = {"id": new_id(), "tournament_id": tournament["id"], "status": "scheduled", "scheduled_at": old_time,
             "slots": [{"registration_id": "a"}, {"registration_id": "b"}],
             "reschedule_requests": [{"id": "r1", "status": "pending", "from_at": old_time, "to_at": (now_utc() + timedelta(days=3)).isoformat(),
                                      "requested_at": (now_utc() - timedelta(days=6)).isoformat(), "requested_registration_id": "a"}]}
    await flow.db.matches_v2.insert_one(dict(match))
    rules = league_schedule.normalize({})
    page_refusal = league_schedule.request_refusal(match, rules, now_utc())

    closed = await expire_requests(flow.db, tournament, now_utc())

    stored = await flow.db.matches_v2.find_one({"id": match["id"]}, {"_id": 0})
    assert closed == 1 and stored["reschedule_requests"][0]["status"] == "expired"
    assert page_refusal is not None, "die Matchseite sieht denselben Antrag als vorbei"


@pytest.mark.asyncio
async def test_a_stored_sanction_appeal_moves_with_the_restore(flow):
    """Die Einspruchsfrist einer Strafe steht an der Strafe - sie rückt beim Zurücknehmen um die Dauer der Absage nach hinten, einmal."""
    from test_league_staffel_restore_flow import cancel_staffel, restore, running

    w = await running(flow)
    await cancel_staffel(flow, w)
    staffel = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    snap = staffel["staffel_cancel"]
    snap["cancelled_at"] = (now_utc() - timedelta(days=3)).isoformat()
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$set": {"staffel_cancel": snap}})
    until = as_utc(snap["cancelled_at"]) + timedelta(hours=5)
    sanction_id = new_id()
    await flow.db.competition_sanctions.insert_one({"id": sanction_id, "tournament_id": w["tid"], "season_id": w["season"]["id"],
                                                    "state": "final", "appeal": None, "appeal_until": until.isoformat()})

    ok(await restore(flow, w))
    ok(await restore(flow, w))

    entry = (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["staffel_cancel_history"][-1]
    stored = await flow.db.competition_sanctions.find_one({"id": sanction_id}, {"_id": 0})
    assert as_utc(stored["appeal_until"]) == until + (as_utc(entry["restored_at"]) - as_utc(snap["cancelled_at"]))


# ---------------------------------------------------------------- Mittel 4: Zurücknehmen über die Season

@pytest.mark.asyncio
async def test_the_season_restore_moves_stored_deadlines_once_and_lets_no_veto_run_out(flow):
    from services import league_veto_sweep
    from services.league_veto_rules import RUNNING

    w = await build(flow, 2)
    match = await flow.db.matches_v2.find_one({"tournament_id": w["tid"]}, {"_id": 0})
    await flow.db.matches_v2.update_one({"id": match["id"]}, {"$set": {"is_preview": False}})
    flow.act_as(w["lead"])
    ok(await flow.post(f"{ADMIN}/seasons/{w['season']['id']}/cancel", json={"reason": "Die ganze Season fällt aus"}))
    cancelled_at = (now_utc() - timedelta(days=4)).isoformat()
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {"cancelled_at": cancelled_at}})
    veto_due = as_utc(cancelled_at) + timedelta(minutes=1)
    await flow.db.matches_v2.update_one({"id": match["id"]}, {"$set": {
        "flow.veto": {"status": RUNNING, "deadline_at": veto_due.isoformat(), "steps": []},
        "incidents": [{"id": "i1", "state": "proposed", "answer_deadline": veto_due.isoformat()}]}})

    ok(await flow.post(f"{ADMIN}/seasons/{w['season']['id']}/restore", json={"reason": "Die Season findet doch statt"}))
    ok(await flow.post(f"{ADMIN}/seasons/{w['season']['id']}/restore", json={"reason": "Noch einmal geklickt"}))

    season = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})
    shift = as_utc(season["cancel_history"][-1]["restored_at"]) - as_utc(cancelled_at)
    stored = await flow.db.matches_v2.find_one({"id": match["id"]}, {"_id": 0})
    assert as_utc(stored["flow"]["veto"]["deadline_at"]) == veto_due + shift, "genau einmal verschoben"
    assert stored["incidents"][0]["answer_deadline"] == veto_due.isoformat(), "Vorfälle sind Fristen der Leitung"
    assert (await league_veto_sweep.sweep(flow.db))["auto"] == 0
    assert "deadline_rests" not in (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})), "vor dem Start: kein Spielbetrieb"
