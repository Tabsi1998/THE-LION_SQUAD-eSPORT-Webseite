"""Absage einer Staffel zurücknehmen (#2766) - Funde aus dem Review und Fabians Entscheidungen vom 02.12.2026: Fristen ruhen für die Dauer
der Absage, Fortsetzen nach einem harten Abbruch, erneutes Absagen nur nach dem Fortsetzen, Überbuchung gegen die Plätze zur Absage,
keine Reste in der Antwort auf das Speichern, Doppelklick in der Lücke, Hinweise zu alten Startterminen. Nur erfundene Namen.
"""
import pathlib
import sys
from datetime import timedelta

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_league_staffel_restore_flow import (  # noqa: E402,F401 - ``flow`` ist die Fixture
    ADMIN, build, cancel_staffel, docs, flow, new_id, now_utc, ok, old_cancel, plan, players, restore, restored_notes, running,
    staffel_restore,
)
from services.date_text import as_utc  # noqa: E402


async def staffel(flow, w):
    return await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})


async def backdate_cancel(flow, w, days: float) -> str:
    """Die Absage ``days`` Tage zurückdatieren - damit Fristen in ihre Dauer fallen."""
    row = await staffel(flow, w)
    snap = row["staffel_cancel"]
    snap["cancelled_at"] = (now_utc() - timedelta(days=days)).isoformat()
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$set": {"staffel_cancel": snap}})
    return snap["cancelled_at"]


async def open_match(flow, w, index: int = 0) -> dict:
    rows = await flow.db.matches_v2.find({"tournament_id": w["tid"], "is_preview": {"$ne": True}, "id": {"$ne": w.get("match")}},
                                         {"_id": 0}).sort("id", 1).to_list(None)
    return rows[index]


class HardAbort(BaseException):
    """Wie ein beendeter Prozess: kein ``Exception``, nichts fängt es ab."""


# ---------------------------------------------------------------- A: Fristen ruhen für die Dauer der Absage (Fabian, 02.12.2026)

def test_after_rests_shifts_a_deadline_by_the_rest_that_began_before_it():
    from services.rest_times import after_rests

    base = now_utc().replace(microsecond=0)
    rest = {"deadline_rests": [{"from": (base - timedelta(days=10)).isoformat(), "to": base.isoformat()}]}
    due = base - timedelta(days=9)
    assert after_rests(rest, due) == due + timedelta(days=10)
    assert after_rests(rest, base - timedelta(days=11)) == base - timedelta(days=11), "vor der Absage abgelaufen bleibt abgelaufen"
    # Begann die Frist erst in der Ruhezeit, zählt nur der Rest der Ruhezeit.
    assert after_rests(rest, base + timedelta(hours=1), since=base - timedelta(days=2)) == base + timedelta(days=2, hours=1)
    assert after_rests({}, due) == due and after_rests(rest, None) is None


@pytest.mark.asyncio
async def test_after_the_restore_nothing_is_confirmed_or_marked_overdue_because_of_the_cancel(flow):
    """Eine Meldung kurz vor der Absage und ein Termin, dessen „überfällig“ in die Absage fiel: Nach dem Zurücknehmen wertet der Fristen-Job
    nichts, und niemand bekommt „Spiel überfällig“ - die Fristen laufen um die Dauer der Absage länger."""
    from services import league_schedule, league_schedule_sweep
    from services.match_deadline_sweep import sweep
    from services.match_deadlines import auto_confirm_due

    w = await running(flow)
    reported, missing = await open_match(flow, w, 0), await open_match(flow, w, 1)
    side = reported["slots"][0]["registration_id"]
    await flow.db.matches_v2.update_one({"id": reported["id"]}, {"$set": {
        "status": "scheduled", "reports": [{"registration_id": side, "at": (now_utc() - timedelta(days=12)).isoformat(), "results": []}]}})
    await flow.db.matches_v2.update_one({"id": missing["id"]}, {"$set": {
        "status": "scheduled", "scheduled_at": (now_utc() - timedelta(days=11, hours=12)).isoformat()}})
    await cancel_staffel(flow, w)
    await backdate_cancel(flow, w, 11)

    preview = ok(await plan(flow, w))
    ok(await restore(flow, w))

    assert "Offene Fristen verlängern sich um 11 Tage – um die Dauer der Absage." in " ".join(preview["hints"])
    tournament = await staffel(flow, w)
    assert len(tournament["deadline_rests"]) == 1
    match = await flow.db.matches_v2.find_one({"id": reported["id"]}, {"_id": 0})
    assert auto_confirm_due(match, tournament) > now_utc(), "die Bestätigungsfrist läuft nach dem Zurücknehmen weiter"
    result = await sweep(flow.db)
    assert result["confirmed"] == 0
    assert (await flow.db.matches_v2.find_one({"id": reported["id"]}, {"_id": 0}))["status"] == "scheduled"
    reminded, marked = await league_schedule_sweep.overdue(flow.db, tournament, league_schedule.normalize({}), now_utc())
    assert (reminded, marked) == (0, 0)
    assert await flow.db.notifications.count_documents({"meta.reason": "result_overdue"}) == 0


@pytest.mark.asyncio
async def test_stored_deadlines_move_once_and_a_cancelled_staffel_lets_no_veto_run_out(flow):
    """Gespeicherte Fristen (Antwortfrist auf einen Terminvorschlag, laufendes Veto) verschieben sich beim Zurücknehmen genau einmal um die
    Dauer der Absage. Solange die Staffel abgesagt ist, lässt der Veto-Job nichts auslaufen."""
    from services import league_veto_sweep
    from services.league_veto_rules import RUNNING

    w = await running(flow)
    proposal, veto = await open_match(flow, w, 0), await open_match(flow, w, 1)
    await cancel_staffel(flow, w)
    cancelled_at = as_utc(await backdate_cancel(flow, w, 5))
    proposal_due = cancelled_at + timedelta(hours=2)
    veto_due = cancelled_at + timedelta(minutes=1)
    await flow.db.matches_v2.update_one({"id": proposal["id"]}, {"$set": {"schedule_status": "proposed", "schedule_deadline_at": proposal_due.isoformat()}})
    await flow.db.matches_v2.update_one({"id": veto["id"]}, {"$set": {"flow.veto": {"status": RUNNING, "deadline_at": veto_due.isoformat(), "steps": []}}})

    assert (await league_veto_sweep.sweep(flow.db))["auto"] == 0
    assert (await flow.db.matches_v2.find_one({"id": veto["id"]}, {"_id": 0}))["flow"]["veto"]["deadline_at"] == veto_due.isoformat()

    ok(await restore(flow, w))
    entry = (await staffel(flow, w))["staffel_cancel_history"][-1]
    shift = as_utc(entry["restored_at"]) - cancelled_at
    moved = await flow.db.matches_v2.find_one({"id": proposal["id"]}, {"_id": 0})
    assert as_utc(moved["schedule_deadline_at"]) == proposal_due + shift
    assert as_utc((await flow.db.matches_v2.find_one({"id": veto["id"]}, {"_id": 0}))["flow"]["veto"]["deadline_at"]) == veto_due + shift
    # Ein zweiter Lauf (Fortsetzen) verschiebt nichts noch einmal.
    league, season, tournament = await docs(flow, w)
    await staffel_restore._after_back(flow.db, tournament, entry)
    assert as_utc((await flow.db.matches_v2.find_one({"id": proposal["id"]}, {"_id": 0}))["schedule_deadline_at"]) == proposal_due + shift


@pytest.mark.asyncio
async def test_before_the_start_no_deadline_rests(flow):
    w = await build(flow, 2)
    await cancel_staffel(flow, w)
    ok(await restore(flow, w))
    assert "deadline_rests" not in await staffel(flow, w)


# ---------------------------------------------------------------- M1: Fortsetzen holt die Spielzeit nach (Probe p4)

@pytest.mark.asyncio
async def test_a_hard_abort_before_the_clock_is_settled_is_redone_by_the_resume(flow, monkeypatch):
    import services.match_pause as match_pause

    w = await running(flow)
    match = await open_match(flow, w)
    await flow.db.matches_v2.update_one({"id": match["id"]}, {"$set": {"status": "in_progress",
                                                                       "started_at": (now_utc() - timedelta(minutes=30)).isoformat()}})
    await cancel_staffel(flow, w)
    snap = (await staffel(flow, w))["staffel_cancel"]
    snap["cancelled_at"] = (now_utc() - timedelta(minutes=10)).isoformat()
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$set": {"staffel_cancel": snap}})

    async def killed(*args, **kwargs):
        raise HardAbort()

    monkeypatch.setattr(match_pause, "settle_pause", killed)
    league, season, tournament = await docs(flow, w)
    with pytest.raises(HardAbort):
        await staffel_restore.restore(flow.db, league, season, tournament, "Grund für die Probe", w["lead"])
    monkeypatch.undo()
    assert (await staffel(flow, w))["status"] == "live"

    ok(await restore(flow, w))

    played = await flow.db.matches_v2.find_one({"id": match["id"]}, {"_id": 0})
    assert (played.get("paused_seconds") or 0) >= 590 and played["pause_settled_for"] == snap["cancelled_at"]
    assert await flow.db.audit_logs.count_documents({"action": "tournament.status.change", "data.via": "staffel_restore"}) == 1
    entry = (await staffel(flow, w))["staffel_cancel_history"][-1]
    assert entry["finished_at"] and entry["resumed_by"] == w["lead"]["id"]


@pytest.mark.asyncio
async def test_a_normal_restore_settles_the_clock_once(flow):
    w = await running(flow)
    match = await open_match(flow, w)
    await flow.db.matches_v2.update_one({"id": match["id"]}, {"$set": {"status": "in_progress",
                                                                       "started_at": (now_utc() - timedelta(minutes=30)).isoformat()}})
    await cancel_staffel(flow, w)
    snap = (await staffel(flow, w))["staffel_cancel"]
    snap["cancelled_at"] = (now_utc() - timedelta(minutes=10)).isoformat()
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$set": {"staffel_cancel": snap}})

    ok(await restore(flow, w))
    ok(await restore(flow, w))

    played = await flow.db.matches_v2.find_one({"id": match["id"]}, {"_id": 0})
    assert 590 <= (played.get("paused_seconds") or 0) <= 700


# ---------------------------------------------------------------- N1: erneut absagen erst nach dem Fortsetzen (Probe p5)

@pytest.mark.asyncio
async def test_cancelling_again_waits_until_an_open_restore_is_resumed(flow, monkeypatch):
    w = await build(flow, 3)
    await cancel_staffel(flow, w)
    original = staffel_restore.send_league_mail
    calls = {"count": 0}

    async def breaks_after_one(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] > 1:
            raise RuntimeError("Mailserver weg")
        return await original(*args, **kwargs)

    monkeypatch.setattr(staffel_restore, "send_league_mail", breaks_after_one)
    ok(await restore(flow, w))
    monkeypatch.setattr(staffel_restore, "send_league_mail", original)
    flow.act_as(w["lead"])

    refused = await flow.post(f"/api/tournaments/{w['tid']}/status", json={"status": "cancelled", "reason": "Wieder abgesagt"})

    assert refused.status_code == 409 and refused.json()["detail"] == staffel_restore.RESTORE_OPEN
    assert (await staffel(flow, w))["status"] == "draft"
    ok(await restore(flow, w))
    for user_id in await players(flow, w):
        assert len(await restored_notes(flow, user_id)) == 1
    flow.act_as(w["lead"])
    ok(await flow.post(f"/api/tournaments/{w['tid']}/status", json={"status": "cancelled", "reason": "Wieder abgesagt"}))


# ---------------------------------------------------------------- N2: Überbuchung gegen die Plätze zur Absage (Probe p6)

@pytest.mark.asyncio
async def test_a_waitlist_entry_promoted_during_the_cancel_counts_as_new(flow):
    w = await build(flow, 3)
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$set": {"max_participants": 3}})
    template = await flow.db.tournament_registrations.find_one({"tournament_id": w["tid"]}, {"_id": 0})
    team_id = new_id()
    # Ein eigenes Team: eigener ``identity_key`` wie bei jeder Team-Anmeldung (``squad_registration``, eindeutiger Index).
    waiting = {**template, "id": new_id(), "squad_id": new_id(), "team_id": team_id, "display_name": "Wartende Eins",
               "identity_key": f"{w['tid']}:team:{team_id}", "status": "waitlist", "created_at": (now_utc() - timedelta(days=1)).isoformat()}
    waiting.pop("league_squad_key", None)
    await flow.db.tournament_registrations.insert_one(waiting)
    await cancel_staffel(flow, w)
    assert (await staffel(flow, w))["staffel_cancel"]["seat_ids"] and waiting["id"] not in (await staffel(flow, w))["staffel_cancel"]["seat_ids"]
    await flow.db.tournament_registrations.update_one({"id": waiting["id"]}, {"$set": {"status": "approved"}})

    preview = ok(await plan(flow, w))
    refused = await restore(flow, w)

    assert refused.status_code == 409 and "1 Co-Team dazugekommen" in refused.json()["detail"] and "4 bei 3 Plätzen" in refused.json()["detail"]
    assert preview["can_restore"] is False
    assert (await staffel(flow, w))["status"] == "cancelled"


# ---------------------------------------------------------------- N3: die Antwort auf das Speichern (Probe p8)

@pytest.mark.asyncio
async def test_saving_a_cancelled_or_restored_staffel_returns_no_cancel_fields(flow):
    w = await running(flow)
    await cancel_staffel(flow, w)
    flow.act_as(w["lead"])
    saved = ok(await flow.put(f"/api/tournaments/{w['tid']}", json={"description": "Neue Beschreibung"}))
    assert not set(staffel_restore.PRIVATE_FIELDS) & set(saved)
    ok(await restore(flow, w))
    flow.act_as(w["lead"])
    saved = ok(await flow.put(f"/api/tournaments/{w['tid']}", json={"description": "Noch eine Beschreibung"}))
    assert not set(staffel_restore.PRIVATE_FIELDS) & set(saved)
    assert "staffel_cancel_history" in await staffel(flow, w) and "deadline_rests" in await staffel(flow, w)


# ---------------------------------------------------------------- N4: Doppelklick in der Lücke zwischen Verschicken und Abschluss

@pytest.mark.asyncio
async def test_a_second_click_between_message_and_finish_is_no_resume(flow, monkeypatch):
    w = await build(flow, 2)
    await cancel_staffel(flow, w)
    original = staffel_restore._finish

    async def later(*args, **kwargs):
        return None

    monkeypatch.setattr(staffel_restore, "_finish", later)
    ok(await restore(flow, w))
    monkeypatch.setattr(staffel_restore, "_finish", original)
    entry = (await staffel(flow, w))["staffel_cancel_history"][-1]
    assert "finished_at" not in entry and "telling_until" not in entry and entry["told_registrations"]

    ok(await restore(flow, w))

    entry = (await staffel(flow, w))["staffel_cancel_history"][-1]
    assert entry["finished_at"] and "resumed_by" not in entry
    audit = await flow.db.audit_logs.find_one({"action": "league.staffel.restore"}, {"_id": 0})
    assert audit["data"]["resumed"] is False


# ---------------------------------------------------------------- p9: Start in der Vergangenheit; Season beendet

@pytest.mark.asyncio
async def test_a_start_in_the_past_is_named_in_the_plan_and_before_starting(flow):
    w = await build(flow, 4)
    past = (now_utc() - timedelta(days=21)).date().isoformat() + "T00:00:00"
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {"start_date": past}})
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$set": {"start_date": past}})
    await old_cancel(flow, w)

    preview = ok(await plan(flow, w))
    ok(await restore(flow, w))
    flow.act_as(w["lead"])
    check = ok(await flow.get(f"/api/tournaments/{w['tid']}/planning-check"))

    assert any("liegt in der Vergangenheit" in hint and "Vorgaben übertragen" in hint for hint in preview["hints"])
    assert [row for row in check["warnings"] if row["type"] == "start_in_past"]


@pytest.mark.asyncio
async def test_a_closed_season_says_what_to_do(flow):
    w = await build(flow, 2)
    await cancel_staffel(flow, w)
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {"status": "archived"}})

    refused = await restore(flow, w)

    assert refused.status_code == 409 and refused.json()["detail"] == staffel_restore.SEASON_CLOSED
    assert "Stand der Season zurück" in staffel_restore.SEASON_CLOSED
