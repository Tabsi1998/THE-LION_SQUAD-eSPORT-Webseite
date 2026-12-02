"""Absage zurücknehmen (#2766), fünfte Prüfrunde: Verfahren in einer abgesagten Staffel. Nachweise rücken ab dem Beginn ihres Fensters nach
hinten (nicht ab dem Einreichen), ein Zeit-Job mit altem Stand überschreibt die Verschiebung nicht, und Spieler-Fristen laufen in der
Absage nicht aus - Altdaten, bei denen sie es taten, holt das Zurücknehmen zurück. Nur erfundene Namen.
"""
import pathlib
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_league_staffel_restore_flow import cancel_staffel, flow, new_id, now_utc, ok, plan, restore, running  # noqa: E402,F401
from services.date_text import as_utc  # noqa: E402

B = datetime(2026, 3, 1, 10, tzinfo=timezone.utc)
E = B + timedelta(days=11)
LEAGUE = {"id": "t", "format": "league", "league_context": {"league_id": "l", "season_id": "s"}, "event_mode": "online"}
RESTED = {**LEAGUE, "deadline_rests": [{"from": B.isoformat(), "to": E.isoformat()}]}


def iso(moment):
    return moment.isoformat()


# ---------------------------------------------------------------- MITTEL 1: Nachweise ab Beginn ihres Fensters

@pytest.mark.parametrize("stored", [True, False])
def test_a_protest_filed_during_the_cancel_keeps_its_whole_window(stored):
    """Entscheidung 10 h vor der Absage, Protest 20 h in der Absage: Nach dem Zurücknehmen endet die Frist für Nachweise wie das Protestfenster
    mit Ruhezeit - das Team verliert keine 20 Stunden. Mit ``evidence_from`` und bei Altdaten ohne (aus der Entscheidung hergeleitet)."""
    from services.staffel_restore_core import _moved_disputes
    from services.match_disputes import league_window_of

    decided = B - timedelta(hours=10)
    match = {"status": "completed", "completed_at": iso(decided)}
    filed = B + timedelta(hours=20)
    window = league_window_of(match, LEAGUE, 48, filed)
    row = {"id": "p", "kind": "protest", "state": "open", "at": iso(filed), "evidence_until": window["until"], "moss_requests": [],
           **({"evidence_from": iso(decided)} if stored else {})}

    out, touched = _moved_disputes([row], B, E, match=match)

    after = league_window_of(match, RESTED, 48, E + timedelta(hours=1))
    assert touched and as_utc(out[0]["evidence_until"]) == as_utc(after["until"])


@pytest.mark.parametrize("stored", [True, False])
def test_an_appeal_filed_during_the_cancel_keeps_its_whole_window(stored):
    from services.league_procedures import appeal_deadline
    from services.staffel_restore_core import _moved_disputes

    decided = B - timedelta(hours=10)
    row = {"id": "a", "kind": "appeal", "state": "open", "at": iso(B + timedelta(hours=20)), "evidence_until": iso(decided + timedelta(hours=48)),
           "against": {"type": "forfeit", "decided_at": iso(decided)}, **({"evidence_from": iso(decided)} if stored else {})}

    out, _touched = _moved_disputes([row], B, E)

    assert as_utc(out[0]["evidence_until"]) == appeal_deadline(RESTED, decided, 48)


@pytest.mark.asyncio
async def test_filing_stores_where_the_evidence_window_began(flow):
    from services import league_protest_settings
    from services.league_procedures import League, submit_appeal

    decided = now_utc() - timedelta(hours=5)
    tournament = {**LEAGUE, "id": new_id()}
    match = {"id": new_id(), "tournament_id": tournament["id"], "status": "forfeit", "completed_at": iso(decided), "slots": []}
    await flow.db.tournaments.insert_one(dict(tournament))
    await flow.db.matches_v2.insert_one(dict(match))
    league = League(tournament=tournament, season=None, settings=league_protest_settings.effective(tournament, None))

    filed = await submit_appeal(flow.db, match, league, user={"id": "u"}, registration_id="a", against_type="forfeit", ref_id=match["id"],
                                reason="Die Wertung stimmt aus unserer Sicht nicht.")

    assert as_utc(filed["entry"]["evidence_from"]) == decided


# ---------------------------------------------------------------- MITTEL 2: Zeit-Job mit altem Stand, Abschluss erst nach der Verschiebung

async def with_statement(flow, w, due) -> dict:
    match = await flow.db.matches_v2.find_one({"tournament_id": w["tid"], "is_preview": {"$ne": True}, "id": {"$ne": w["match"]}}, {"_id": 0})
    opened = as_utc(due) - timedelta(hours=40)
    dispute = {"id": "d1", "kind": "protest", "state": "open", "at": iso(opened), "registration_id": "a",
               "statement": {"registration_id": "b", "due_at": iso(due), "text": None, "at": None}, "moss_requests": []}
    await flow.db.matches_v2.update_one({"id": match["id"]}, {"$set": {"disputes": [dispute], "updated_at": iso(opened)}})
    return await flow.db.matches_v2.find_one({"id": match["id"]}, {"_id": 0})


async def backdate(flow, w, begin) -> None:
    staffel = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    snap = staffel["staffel_cancel"]
    snap["cancelled_at"] = iso(begin)
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$set": {"staffel_cancel": snap}})


@pytest.mark.asyncio
async def test_a_sweep_that_read_before_the_restore_does_not_undo_the_shift(flow):
    from services import league_procedures as procedures

    w = await running(flow)
    await cancel_staffel(flow, w)
    begin = now_utc() - timedelta(days=4)
    await backdate(flow, w, begin)
    due = begin + timedelta(hours=10)
    stale = await with_statement(flow, w, due)

    ok(await restore(flow, w))

    row = dict(stale["disputes"][0])
    row["statement"] = {**row["statement"], "expired_at": iso(now_utc())}
    with pytest.raises(procedures.ProcedureProblem):
        await procedures._save_row(flow.db, stale, row)
    stored = (await flow.db.matches_v2.find_one({"id": stale["id"]}, {"_id": 0}))["disputes"][0]["statement"]
    assert as_utc(stored["due_at"]) > due and not stored.get("expired_at")


@pytest.mark.asyncio
async def test_without_the_shift_the_restore_is_not_finished_and_the_resume_does_it(flow, monkeypatch):
    from services import league_staffel_restore as staffel_restore
    from services import staffel_restore_core

    w = await running(flow)
    await cancel_staffel(flow, w)
    begin = now_utc() - timedelta(days=4)
    await backdate(flow, w, begin)
    due = begin + timedelta(hours=10)
    match = await with_statement(flow, w, due)

    async def lost(*args, **kwargs):
        return 0

    # Vorab-Verschieben (``league_staffel_restore``) und Nachholen nach dem Zurückschreiben (``staffel_restore_core.after_restore``).
    monkeypatch.setattr(staffel_restore, "_shift_stored", lost)
    monkeypatch.setattr(staffel_restore_core, "_shift_stored", lost)
    ok(await restore(flow, w))
    monkeypatch.undo()
    entry = (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["staffel_cancel_history"][-1]
    assert "finished_at" not in entry and ok(await plan(flow, w))["resume"] is True

    ok(await restore(flow, w))

    entry = (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["staffel_cancel_history"][-1]
    stored = (await flow.db.matches_v2.find_one({"id": match["id"]}, {"_id": 0}))["disputes"][0]["statement"]
    assert entry["finished_at"] and as_utc(stored["due_at"]) > due


# ---------------------------------------------------------------- Befund 3: Spieler-Fristen laufen in der Absage nicht aus

@pytest.mark.asyncio
async def test_in_a_cancelled_staffel_statement_and_moss_do_not_lapse_but_the_lead_escalates():
    from services import league_procedure_notify as notify
    from services import league_procedure_sweep

    names = {notify.escalated: "escalated", notify.statement_expired: "statement_expired", notify.moss_missing: "moss_missing",
             notify.target_reached: "target_reached"}
    now = now_utc()
    row = {"id": "p", "kind": "protest", "state": "open", "at": iso(now - timedelta(days=3)), "escalate_at": iso(now - timedelta(hours=1)),
           "statement": {"registration_id": "b", "due_at": iso(now - timedelta(hours=2))},
           "moss_requests": [{"id": "r", "state": "requested", "due_at": iso(now - timedelta(hours=2))}]}
    league = SimpleNamespace(tournament={**LEAGUE, "status": "cancelled"}, settings={})

    out, todo = await league_procedure_sweep._step(None, {}, league, row, now)

    assert [names[send] for send, _args in todo] == ["escalated"]
    assert not out["statement"].get("expired_at") and out["moss_requests"][0]["state"] == "requested"
    live = SimpleNamespace(tournament={**LEAGUE, "status": "live"}, settings={})
    _out, todo = await league_procedure_sweep._step(None, {}, live, row, now)
    assert {names[send] for send, _args in todo} == {"escalated", "statement_expired", "moss_missing"}


def test_lapses_from_old_data_during_the_cancel_come_back():
    """Altdaten: Lief in der Absage eine Stellungnahme oder MOSS-Anforderung aus, holt das Zurücknehmen sie zurück - mit der verschobenen
    Frist. Was vor der Absage auslief, bleibt ausgelaufen."""
    from services.staffel_restore_core import _moved_disputes

    opened = B - timedelta(hours=5)
    lapsed_in = B + timedelta(days=1)
    row = {"id": "p", "kind": "protest", "state": "open", "at": iso(opened),
           "statement": {"registration_id": "b", "due_at": iso(B + timedelta(hours=10)), "expired_at": iso(lapsed_in)},
           "moss_requests": [{"id": "in", "state": "missing", "at": iso(opened), "due_at": iso(B + timedelta(hours=10)), "missing_at": iso(lapsed_in)},
                             {"id": "before", "state": "missing", "at": iso(opened - timedelta(days=2)), "due_at": iso(B - timedelta(hours=1)),
                              "missing_at": iso(B - timedelta(minutes=30))}]}

    out, touched = _moved_disputes([row], B, E)

    statement, requests = out[0]["statement"], {item["id"]: item for item in out[0]["moss_requests"]}
    assert touched and statement["expired_at"] is None and as_utc(statement["due_at"]) == B + timedelta(hours=10) + (E - B)
    assert requests["in"]["state"] == "requested" and "missing_at" not in requests["in"]
    assert requests["before"]["state"] == "missing"
