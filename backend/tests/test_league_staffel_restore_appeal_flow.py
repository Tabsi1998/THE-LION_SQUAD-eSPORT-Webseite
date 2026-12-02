"""Absage zurücknehmen (#2766), Abschlussprüfung: Fristen der Verfahren nach dem, der handeln muss - Spieler-Fristen ruhen über die Dauer einer
zurückgenommenen Absage, Fristen der Leitung nicht -, und Anzeige und Einlegen rechnen immer gleich. Gespeicherte Fristen rücken nur um die
Zeit nach hinten, in der sie in der Absage schon liefen, und ein später zweiter Klick verschiebt nichts mehr. Nur erfundene Namen.
"""
import inspect
import pathlib
import sys
from datetime import timedelta
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_league_staffel_restore_flow import ADMIN, build, cancel_staffel, flow, new_id, now_utc, ok, restore, running  # noqa: E402,F401
from services.date_text import as_utc  # noqa: E402

PLAIN = {"id": "t-probe", "format": "league", "league_context": {"league_id": "l", "season_id": "s"}, "event_mode": "online",
         "start_date": "2026-01-05T18:00:00+00:00", "matchday_days": 7}


def rested(decided):
    """Eine Ruhezeit, die eine Stunde nach der Entscheidung begann und vor einer Stunde endete."""
    return {**PLAIN, "deadline_rests": [{"from": (decided + timedelta(hours=1)).isoformat(), "to": (now_utc() - timedelta(hours=1)).isoformat()}]}


# ---------------------------------------------------------------- HOCH 1: Einspruch - Anzeige, Matchseite und Einlegen rechnen gleich

@pytest.mark.asyncio
async def test_an_appeal_shown_at_the_season_end_can_be_filed_on_the_match_page(flow):
    """Kampflos-Wertung vor 60 Stunden, dazwischen eine Absage: Saisonende, Matchseite und Einlegen sagen alle „Frist läuft“ - nie
    Anzeige „bis …“ und beim Einlegen 409."""
    from services import league_protest_settings
    from services.league_final import running_deadlines
    from services.league_procedures import League, page_block, submit_appeal

    now = now_utc()
    decided = now - timedelta(hours=60)
    tournament = {**rested(decided), "id": new_id()}
    match = {"id": new_id(), "tournament_id": tournament["id"], "status": "forfeit", "completed_at": decided.isoformat(), "slots": []}
    await flow.db.tournaments.insert_one(dict(tournament))
    await flow.db.matches_v2.insert_one(dict(match))
    settings = league_protest_settings.effective(tournament, None)
    league = League(tournament=tournament, season=None, settings=settings)

    shown = [row for row in running_deadlines(match, tournament, settings, now) if row["kind"] == "appeal"]
    viewer = SimpleNamespace(acting=True, sides=["a"], lead=False, can_decide=False, override=False, registration_ids=["a"])
    page = await page_block(flow.db, match, league, {"id": "u"}, now=now, viewer=viewer)
    filed = await submit_appeal(flow.db, match, league, user={"id": "u"}, registration_id="a", against_type="forfeit", ref_id=match["id"],
                                reason="Die Wertung stimmt aus unserer Sicht nicht.")

    appealable = page["procedure_form"]["appealable"]
    assert shown and appealable and as_utc(appealable["until"]) == as_utc(shown[0]["until"])
    assert filed["entry"]["kind"] == "appeal" and as_utc(filed["entry"]["evidence_until"]) == as_utc(shown[0]["until"])


def test_each_procedure_deadline_belongs_to_whoever_has_to_act():
    """Spieler-Fristen (Stellungnahme, Nachweise, MOSS-Datei, Einspruch) ruhen über die Absage, Fristen der Leitung (Zielfrist,
    Eskalation) nicht - und jede Stelle in ``league_procedures`` nimmt die passende Rechnung."""
    from services import league_procedures as procedures

    decided = now_utc() - timedelta(hours=60)
    league = SimpleNamespace(tournament=rested(decided))
    plain = SimpleNamespace(tournament=PLAIN)
    assert procedures._player_hours(league, decided, 48) > procedures._player_hours(plain, decided, 48)
    assert procedures._lead_hours(league, decided, 48) == procedures._lead_hours(plain, decided, 48)
    assert procedures.appeal_deadline(league.tournament, decided, 48) == procedures._player_hours(league, decided, 48)
    # Je Stelle: (Spieler-Fristen, Einspruchsfristen, Fristen der Leitung).
    expected = {"_statement_slot": (1, 0, 0), "extend_statement": (1, 0, 0), "request_moss": (1, 0, 0), "_decided": (0, 1, 0),
                "submit": (2, 0, 1), "submit_appeal": (0, 2, 1), "page_block": (0, 1, 0), "assign": (0, 0, 2)}
    for name, counts in expected.items():
        source = inspect.getsource(getattr(procedures, name))
        assert (source.count("_player_hours("), source.count("appeal_deadline("), source.count("_lead_hours(")) == counts, name
    module = inspect.getsource(procedures)
    assert module.count("_player_hours(") - 1 == sum(counts[0] for counts in expected.values()), "keine Spieler-Frist ohne Einordnung"
    assert module.count("_lead_hours(") - 1 == sum(counts[2] for counts in expected.values()), "keine Frist der Leitung ohne Einordnung"


# ---------------------------------------------------------------- HOCH 2: später zweiter Klick, Fristen aus der Zeit danach

@pytest.mark.asyncio
async def test_a_late_second_season_restore_moves_nothing_that_came_after(flow):
    from services.league_veto_rules import RUNNING

    w = await build(flow, 2)
    match = await flow.db.matches_v2.find_one({"tournament_id": w["tid"]}, {"_id": 0})
    await flow.db.matches_v2.update_one({"id": match["id"]}, {"$set": {"is_preview": False}})
    flow.act_as(w["lead"])
    ok(await flow.post(f"{ADMIN}/seasons/{w['season']['id']}/cancel", json={"reason": "Die ganze Season fällt aus"}))
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {"cancelled_at": (now_utc() - timedelta(days=4)).isoformat()}})
    ok(await flow.post(f"{ADMIN}/seasons/{w['season']['id']}/restore", json={"reason": "Die Season findet doch statt"}))
    veto_due = now_utc() + timedelta(minutes=2)
    await flow.db.matches_v2.update_one({"id": match["id"]}, {"$set": {"flow.veto": {"status": RUNNING, "deadline_at": veto_due.isoformat(), "steps": []}},
                                                              "$unset": {"rest_shifted_for": ""}})
    sanction_id = new_id()
    appeal_until = now_utc() + timedelta(hours=48)
    await flow.db.competition_sanctions.insert_one({"id": sanction_id, "tournament_id": w["tid"], "season_id": w["season"]["id"],
                                                    "state": "final", "appeal": None, "appeal_until": appeal_until.isoformat()})

    second = ok(await flow.post(f"{ADMIN}/seasons/{w['season']['id']}/restore", json={"reason": "Alter Tab, noch einmal geklickt"}))

    assert second["already"] is True
    assert as_utc((await flow.db.matches_v2.find_one({"id": match["id"]}, {"_id": 0}))["flow"]["veto"]["deadline_at"]) == veto_due
    assert as_utc((await flow.db.competition_sanctions.find_one({"id": sanction_id}, {"_id": 0}))["appeal_until"]) == appeal_until


@pytest.mark.asyncio
async def test_a_late_second_staffel_restore_moves_nothing_either(flow):
    w = await running(flow)
    await cancel_staffel(flow, w)
    ok(await restore(flow, w))
    sanction_id = new_id()
    appeal_until = now_utc() + timedelta(hours=48)
    await flow.db.competition_sanctions.insert_one({"id": sanction_id, "tournament_id": w["tid"], "state": "final", "appeal": None,
                                                    "appeal_until": appeal_until.isoformat()})

    assert ok(await restore(flow, w))["already"] is True

    assert as_utc((await flow.db.competition_sanctions.find_one({"id": sanction_id}, {"_id": 0}))["appeal_until"]) == appeal_until


def test_a_deadline_born_during_the_cancel_moves_only_by_the_rest_of_it():
    from services.league_staffel_restore import moved

    end = now_utc().replace(microsecond=0)
    begin = end - timedelta(days=10)
    due = end - timedelta(days=1)
    assert as_utc(moved(due, begin - timedelta(days=1), begin, end)) == due + timedelta(days=10), "vor der Absage: die ganze Dauer"
    assert as_utc(moved(due, end - timedelta(days=3), begin, end)) == due + timedelta(days=3), "in der Absage: nur der Rest"
    assert moved(end + timedelta(days=2), end + timedelta(hours=1), begin, end) is None, "nach dem Zurücknehmen: bleibt"
    assert moved(begin - timedelta(hours=1), begin - timedelta(days=2), begin, end) is None, "vor der Absage abgelaufen: bleibt"


@pytest.mark.asyncio
async def test_stored_procedure_deadlines_of_players_move_those_of_the_lead_stay(flow):
    """An einem Verfahren: Nachweise, Stellungnahme, MOSS-Datei und Einspruch gegen den Entscheid rücken nach hinten; Ziel- und
    Eskalationsfrist der Leitung nicht. Eine Strafe aus der Zeit der Absage rückt nur um den Rest."""
    w = await running(flow)
    match = await flow.db.matches_v2.find_one({"tournament_id": w["tid"], "is_preview": {"$ne": True}, "id": {"$ne": w["match"]}}, {"_id": 0})
    await cancel_staffel(flow, w)
    staffel = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    snap = staffel["staffel_cancel"]
    begin = now_utc() - timedelta(days=4)
    snap["cancelled_at"] = begin.isoformat()
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$set": {"staffel_cancel": snap}})
    opened = begin - timedelta(hours=2)
    due = (begin + timedelta(hours=10)).isoformat()
    dispute = {"id": "d1", "kind": "protest", "state": "decided", "at": opened.isoformat(), "resolved_at": opened.isoformat(),
               "evidence_until": due, "appeal_until": due, "target_at": due, "escalate_at": due,
               "statement": {"registration_id": "x", "due_at": due, "at": None},
               "moss_requests": [{"id": "q1", "state": "requested", "at": opened.isoformat(), "due_at": due}]}
    await flow.db.matches_v2.update_one({"id": match["id"]}, {"$set": {"disputes": [dispute]}})
    late = begin + timedelta(days=3)
    sanction_id = new_id()
    await flow.db.competition_sanctions.insert_one({"id": sanction_id, "tournament_id": w["tid"], "state": "final", "appeal": None,
                                                    "final_at": late.isoformat(), "appeal_until": (late + timedelta(hours=48)).isoformat()})

    ok(await restore(flow, w))

    end = as_utc((await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["staffel_cancel_history"][-1]["restored_at"])
    row = (await flow.db.matches_v2.find_one({"id": match["id"]}, {"_id": 0}))["disputes"][0]
    shifted = as_utc(due) + (end - begin)
    assert as_utc(row["evidence_until"]) == shifted and as_utc(row["appeal_until"]) == shifted
    assert as_utc(row["statement"]["due_at"]) == shifted and as_utc(row["moss_requests"][0]["due_at"]) == shifted
    assert row["target_at"] == due and row["escalate_at"] == due, "Fristen der Leitung bleiben"
    sanction = await flow.db.competition_sanctions.find_one({"id": sanction_id}, {"_id": 0})
    assert as_utc(sanction["appeal_until"]) == late + timedelta(hours=48) + (end - late)
