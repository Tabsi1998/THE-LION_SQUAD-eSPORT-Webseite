"""Absage zurücknehmen (#2766), Invariante über viele Abläufe: Jede gespeicherte Spieler-Frist ist am Ende ihre ursprüngliche Frist plus die
Zeit, in der ihre Uhr in der Absage stand (``Frist + (Ende - max(Absage, Fensterbeginn))``, wenn sie in die Absage reichte), nie doppelt
und nie zu wenig. Was nach dem Zurücknehmen entstand, rechnet schon mit der Ruhezeit und bleibt. Fristen der Leitung bleiben. Nichts läuft
in der Absage aus und bleibt ausgelaufen. Durchgespielt werden Entstehung vor, in und nach der Absage sowie zwischen den Schritten, Abbruch
an jeder Stelle mit Fortsetzen, Doppelklick und später zweiter Klick, der Weg über die Staffel und über die Season. Nur erfundene Namen.
"""
import pathlib
import sys
from datetime import timedelta

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_league_staffel_restore_flow import ADMIN, build, cancel_staffel, flow, new_id, now_utc, ok, restore, running  # noqa: E402,F401
from services.date_text import as_utc  # noqa: E402
from services.league_veto_rules import RUNNING  # noqa: E402


class HardAbort(BaseException):
    """Wie ein beendeter Prozess: nichts fängt es ab."""


def iso(moment):
    return moment.isoformat()


def plant(match_id: str, born, *, opened=None, veto_at=None) -> tuple[dict, list[tuple]]:
    """Alle Objektarten an einem Spiel, entstanden ``born``; ``opened`` ist der Beginn der Fenster (Entscheidung, Meldung). Gibt den
    ``$set`` fürs Spiel und die Erwartungen ``(Pfad, Frist, Fensterbeginn, Spieler?)`` zurück."""
    opened = opened or born - timedelta(hours=10)
    protest = {"id": f"p-{match_id}", "kind": "protest", "state": "open", "at": iso(born), "registration_id": "a",
               "evidence_from": iso(opened), "evidence_until": iso(opened + timedelta(hours=48)),
               "target_at": iso(born + timedelta(hours=30)), "escalate_at": iso(born + timedelta(hours=40)),
               "statement": {"registration_id": "b", "due_at": iso(born + timedelta(hours=48)), "text": None, "at": None},
               "moss_requests": [{"id": f"q-{match_id}", "state": "requested", "at": iso(born), "due_at": iso(born + timedelta(hours=24))}]}
    appeal = {"id": f"a-{match_id}", "kind": "appeal", "state": "open", "at": iso(born), "registration_id": "a",
              "against": {"type": "forfeit", "decided_at": iso(opened)}, "evidence_from": iso(opened),
              "evidence_until": iso(opened + timedelta(hours=48))}
    objection = {"id": f"o-{match_id}", "kind": "objection", "state": "open", "at": iso(born), "registration_id": "b",
                 "evidence_from": iso(born - timedelta(hours=2)), "evidence_until": iso(born + timedelta(hours=46))}
    decided = {"id": f"d-{match_id}", "kind": "protest", "state": "decided", "at": iso(born - timedelta(hours=5)), "resolved_at": iso(born),
               "appeal_until": iso(born + timedelta(hours=48))}
    # Verlängerte Stellungnahme: vor Ablauf verlängert (die Uhr lief durch, seit dem Einreichen) bzw. nach Ablauf (die Uhr startete neu).
    early_at, late_at = born + timedelta(hours=1), born + timedelta(hours=50)
    extended_early = {"id": f"e-{match_id}", "kind": "protest", "state": "open", "at": iso(born), "registration_id": "a",
                      "statement": {"registration_id": "b", "due_at": iso(born + timedelta(hours=96)), "text": None, "at": None,
                                    "extended_at": iso(early_at), "extended_from": iso(born + timedelta(hours=48))}}
    extended_late = {"id": f"l-{match_id}", "kind": "protest", "state": "open", "at": iso(born), "registration_id": "a",
                     "statement": {"registration_id": "b", "due_at": iso(late_at + timedelta(hours=48)), "text": None, "at": None,
                                   "extended_at": iso(late_at), "extended_from": iso(late_at)}}
    veto_started = veto_at or born
    match_set = {"disputes": [protest, appeal, objection, decided, extended_early, extended_late],
                 "schedule_deadline_at": iso(born + timedelta(hours=72)),
                 "schedule_status": "proposed", "flow.veto": {"status": RUNNING, "started_at": iso(veto_started),
                                                              "deadline_at": iso(veto_started + timedelta(minutes=40)), "steps": []},
                 "incidents": [{"id": f"i-{match_id}", "state": "proposed", "answer_deadline": iso(born + timedelta(hours=5))}]}
    expect = [
        ("disputes.0.evidence_until", protest["evidence_until"], protest["evidence_from"], True),
        ("disputes.0.statement.due_at", protest["statement"]["due_at"], protest["at"], True),
        ("disputes.0.moss_requests.0.due_at", protest["moss_requests"][0]["due_at"], protest["at"], True),
        ("disputes.0.target_at", protest["target_at"], None, False),
        ("disputes.0.escalate_at", protest["escalate_at"], None, False),
        ("disputes.1.evidence_until", appeal["evidence_until"], appeal["evidence_from"], True),
        ("disputes.2.evidence_until", objection["evidence_until"], objection["evidence_from"], True),
        ("disputes.3.appeal_until", decided["appeal_until"], decided["resolved_at"], True),
        ("disputes.4.statement.due_at", extended_early["statement"]["due_at"], extended_early["at"], True),
        ("disputes.5.statement.due_at", extended_late["statement"]["due_at"], iso(late_at), True, late_at),
        ("schedule_deadline_at", match_set["schedule_deadline_at"], iso(born), True),
        ("flow.veto.deadline_at", match_set["flow.veto"]["deadline_at"], iso(veto_started), True),
        ("incidents.0.answer_deadline", match_set["incidents"][0]["answer_deadline"], None, False),
    ]
    return match_set, expect


def dig(doc, path: str):
    for part in path.split("."):
        doc = doc[int(part)] if part.isdigit() else doc[part]
    return doc


def expected(deadline, origin, player: bool, begin, end, born) -> object:
    due = as_utc(deadline)
    if not player or born >= end or due <= begin:
        return due
    return due + (end - max(begin, as_utc(origin)))


async def plant_on(flow, tid: str, match_id: str, born, *, rested: dict | None = None, veto_at=None) -> list[tuple]:
    """Objekte an ein Spiel (und eine Strafe der Staffel) pflanzen. ``rested``: entstanden nach dem Zurücknehmen - die Fristen rechnen dann
    schon mit der Ruhezeit, wie die App sie berechnet."""
    from services.matchday_schedule import after_rests

    match_set, expect = plant(match_id, born, veto_at=veto_at)
    if rested:
        match_set["disputes"] = [dict(row) for row in match_set["disputes"]]
        for path, deadline, origin, player, *_born in expect:
            if player and path.startswith("disputes."):
                index, rest = path.split(".", 2)[1:]
                target = match_set["disputes"][int(index)]
                keys = rest.split(".")
                holder = target
                for key in keys[:-1]:
                    holder = holder[int(key)] if key.isdigit() else holder[key]
                holder[keys[-1]] = iso(after_rests(rested, deadline, since=origin))
    await flow.db.matches_v2.update_one({"id": match_id}, {"$set": {**match_set, "updated_at": iso(now_utc())}})
    await flow.db.match_schedule_proposals.insert_one({"id": new_id(), "match_id": match_id, "status": "pending", "created_at": iso(born)})
    sanction_id = new_id()
    await flow.db.competition_sanctions.insert_one({"id": sanction_id, "tournament_id": tid, "state": "final", "appeal": None, "final_at": iso(born),
                                                    "appeal_until": iso(born + timedelta(hours=48))})
    stored = await flow.db.matches_v2.find_one({"id": match_id}, {"_id": 0})
    return [(match_id, path, dig(stored, path), origin, player, (extra or [born])[0]) for path, _deadline, origin, player, *extra in expect] + [
        (f"sanction:{sanction_id}", "appeal_until", iso(born + timedelta(hours=48)), iso(born), True, born)]


async def current(flow, ref: str, path: str):
    if ref.startswith("sanction:"):
        row = await flow.db.competition_sanctions.find_one({"id": ref.split(":", 1)[1]}, {"_id": 0})
        return row[path]
    return dig(await flow.db.matches_v2.find_one({"id": ref}, {"_id": 0}), path)


async def sweeps(flow) -> None:
    """Die Zeit-Jobs laufen zwischen den Schritten: Verfahren und Veto."""
    from services import league_procedure_sweep, league_veto_sweep

    await league_procedure_sweep.sweep(flow.db)
    await league_veto_sweep.sweep(flow.db)


ABORTS = ["none", "before_write", "after_status", "in_tell", "before_finish"]
CLICKS = ["once", "double", "late"]


@pytest.mark.parametrize("click", CLICKS)
@pytest.mark.parametrize("abort", ABORTS)
@pytest.mark.asyncio
async def test_every_player_deadline_moves_exactly_by_its_stopped_time_on_the_staffel_way(flow, monkeypatch, abort, click):
    from services import league_staffel_restore as staffel_restore

    w = await running(flow)
    rows = await flow.db.matches_v2.find({"tournament_id": w["tid"], "is_preview": {"$ne": True}, "id": {"$ne": w["match"]}},
                                         {"_id": 0, "id": 1}).sort("id", 1).to_list(None)
    await cancel_staffel(flow, w)
    begin = now_utc().replace(microsecond=0) - timedelta(days=10)
    staffel = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    snap = staffel["staffel_cancel"]
    snap["cancelled_at"] = iso(begin)
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$set": {"staffel_cancel": snap}})
    # Ein Veto, das kurz vor der Absage begann und in sie hineinreicht.
    plans = await plant_on(flow, w["tid"], rows[0]["id"], begin - timedelta(hours=6), veto_at=begin - timedelta(minutes=10))
    plans += await plant_on(flow, w["tid"], rows[1]["id"], begin + timedelta(days=3))

    hooks = {"before_write": "_write_back", "after_status": "_status_log", "in_tell": "_tell"}
    if abort in hooks:
        async def killed(*args, **kwargs):
            raise HardAbort()

        monkeypatch.setattr(staffel_restore, hooks[abort], killed)
        league, season, tournament = await _docs(flow, w)
        with pytest.raises(HardAbort):
            await staffel_restore.restore(flow.db, league, season, tournament, "Grund für die Probe", w["lead"])
        monkeypatch.undo()
    elif abort == "before_finish":
        async def later(*args, **kwargs):
            return None

        monkeypatch.setattr(staffel_restore, "_finish", later)
        ok(await restore(flow, w))
        monkeypatch.undo()
    else:
        ok(await restore(flow, w))
    await sweeps(flow)
    # Zwischen den Schritten bzw. nach dem Zurücknehmen entsteht etwas Neues auf einem Spiel ohne Merker - schon mit Ruhezeit gerechnet.
    fresh = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    if fresh.get("status") != "cancelled":
        plans += await plant_on(flow, w["tid"], rows[2]["id"], now_utc(), rested=fresh)
    ok(await restore(flow, w))
    if click == "double":
        ok(await restore(flow, w))
    await sweeps(flow)
    if click == "late":
        ok(await restore(flow, w))

    entry = (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["staffel_cancel_history"][-1]
    end = as_utc(entry["restored_at"])
    assert entry.get("finished_at")
    wrong = []
    for ref, path, deadline, origin, player, born in plans:
        want = expected(deadline, origin, player, begin, end, born)
        got = as_utc(await current(flow, ref, path))
        if got != want:
            wrong.append((ref[:12], path, born >= end, str(got - want) if got and want else got))
    assert wrong == []
    # Nichts ist in der Absage ausgelaufen und so geblieben.
    for row in rows[:2]:
        protest = (await flow.db.matches_v2.find_one({"id": row["id"]}, {"_id": 0}))["disputes"][0]
        assert not protest["statement"].get("expired_at") and protest["moss_requests"][0]["state"] == "requested"
        veto = (await flow.db.matches_v2.find_one({"id": row["id"]}, {"_id": 0}))["flow"]["veto"]
        assert veto["status"] == RUNNING and not veto["steps"]


async def _docs(flow, w):
    league = await flow.db.leagues.find_one({"id": w["league"]["id"]}, {"_id": 0})
    season = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})
    tournament = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    return league, season, tournament


@pytest.mark.parametrize("abort", ["none", "before_finish"])
@pytest.mark.parametrize("click", CLICKS)
@pytest.mark.asyncio
async def test_every_player_deadline_moves_exactly_on_the_season_way(flow, monkeypatch, abort, click):
    from services import league_season_cancel

    w = await build(flow, 2)
    rows = await flow.db.matches_v2.find({"tournament_id": w["tid"]}, {"_id": 0, "id": 1}).sort("id", 1).to_list(None)
    for row in rows:
        await flow.db.matches_v2.update_one({"id": row["id"]}, {"$set": {"is_preview": False}})
    flow.act_as(w["lead"])
    ok(await flow.post(f"{ADMIN}/seasons/{w['season']['id']}/cancel", json={"reason": "Die ganze Season fällt aus"}))
    begin = now_utc().replace(microsecond=0) - timedelta(days=6)
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {"cancelled_at": iso(begin)}})
    plans = await plant_on(flow, w["tid"], rows[0]["id"], begin - timedelta(hours=6), veto_at=begin - timedelta(minutes=10))
    if len(rows) > 1:
        plans += await plant_on(flow, w["tid"], rows[1]["id"], begin + timedelta(days=2))

    url = f"{ADMIN}/seasons/{w['season']['id']}/restore"
    if abort == "before_finish":
        async def later(*args, **kwargs):
            return None

        monkeypatch.setattr(league_season_cancel, "_finish", later)
        flow.act_as(w["lead"])
        ok(await flow.post(url, json={"reason": "Die Season findet doch statt"}))
        monkeypatch.undo()
    flow.act_as(w["lead"])
    ok(await flow.post(url, json={"reason": "Die Season findet doch statt"}))
    if click == "double":
        ok(await flow.post(url, json={"reason": "Noch einmal geklickt"}))
    await sweeps(flow)
    if click == "late":
        ok(await flow.post(url, json={"reason": "Alter Tab, viel später"}))

    entry = (await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0}))["cancel_history"][-1]
    end = as_utc(entry["restored_at"])
    assert entry.get("finished_at")
    wrong = []
    for ref, path, deadline, origin, player, born in plans:
        want = expected(deadline, origin, player, begin, end, born)
        got = as_utc(await current(flow, ref, path))
        if got != want:
            wrong.append((ref[:12], path, str(got - want) if got and want else got))
    assert wrong == []


def test_a_protest_filed_after_the_restore_is_never_moved_again():
    """Probe ``probe_double``: Protest nach dem Zurücknehmen, sein Fenster begann vor der Absage - er rechnet schon mit der Ruhezeit und
    darf beim Fortsetzen nicht noch einmal verlängert werden."""
    from datetime import datetime, timezone

    from services.league_staffel_restore import _moved_disputes
    from services.match_disputes import league_window_of

    begin = datetime(2026, 3, 1, 10, tzinfo=timezone.utc)
    end = begin + timedelta(days=11)
    rested = {"id": "t", "format": "league", "deadline_rests": [{"from": iso(begin), "to": iso(end)}]}
    decided = begin - timedelta(hours=10)
    match = {"status": "completed", "completed_at": iso(decided)}
    filed = end + timedelta(minutes=2)
    window = league_window_of(match, rested, 48, filed)
    row = {"id": "p", "kind": "protest", "state": "open", "at": iso(filed), "evidence_until": window["until"], "evidence_from": iso(decided),
           "statement": {"registration_id": "b", "due_at": iso(filed + timedelta(hours=48))}, "moss_requests": []}

    out, touched = _moved_disputes([row], begin, end, match=match)

    assert not touched and out[0]["evidence_until"] == window["until"]


@pytest.mark.asyncio
async def test_a_time_jump_after_an_abort_before_the_write_still_moves_every_deadline_exactly(flow, monkeypatch):
    """Abbruch vor dem Zurückschreiben, Fortsetzen zwei Tage später: Die Staffel war die ganze Zeit abgesagt. Schon verschobene Fristen
    rücken um die Zeit seither nach, in der Zwischenzeit (noch abgesagt) entstandene Objekte - auch ein Veto-Schritt - bekommen die ganze
    Zeit. Nichts verliert die zwei Tage, kein Veto läuft sofort aus."""
    from services import league_staffel_restore as staffel_restore

    w = await running(flow)
    rows = await flow.db.matches_v2.find({"tournament_id": w["tid"], "is_preview": {"$ne": True}, "id": {"$ne": w["match"]}},
                                         {"_id": 0, "id": 1}).sort("id", 1).to_list(None)
    await cancel_staffel(flow, w)
    begin = now_utc().replace(microsecond=0) - timedelta(days=10)
    staffel = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    snap = staffel["staffel_cancel"]
    snap["cancelled_at"] = iso(begin)
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$set": {"staffel_cancel": snap}})
    plans = await plant_on(flow, w["tid"], rows[0]["id"], begin - timedelta(hours=6), veto_at=begin - timedelta(minutes=10))
    plans += await plant_on(flow, w["tid"], rows[1]["id"], begin + timedelta(days=3))
    first = now_utc() - timedelta(days=2)

    async def killed(*args, **kwargs):
        raise HardAbort()

    monkeypatch.setattr(staffel_restore, "now_utc", lambda: first)
    monkeypatch.setattr(staffel_restore, "_write_back", killed)
    league, season, tournament = await _docs(flow, w)
    with pytest.raises(HardAbort):
        await staffel_restore.restore(flow.db, league, season, tournament, "Grund für die Probe", w["lead"])
    monkeypatch.undo()
    assert (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["status"] == "cancelled"
    await sweeps(flow)
    # In der Zwischenzeit, noch abgesagt: neue Objekte samt Veto-Schritt - ohne Ruhezeit gerechnet, die Absage dauert ja noch.
    plans += await plant_on(flow, w["tid"], rows[2]["id"], first + timedelta(days=1))

    ok(await restore(flow, w))

    entry = (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["staffel_cancel_history"][-1]
    end = as_utc(entry["restored_at"])
    assert entry.get("finished_at") and end > first + timedelta(days=1)
    rests = (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["deadline_rests"]
    assert rests == [{"from": iso(begin), "to": entry["restored_at"]}], "die Ruhezeit endet am tatsächlichen Zurückschreiben"
    wrong = []
    for ref, path, deadline, origin, player, born in plans:
        want = expected(deadline, origin, player, begin, end, born)
        got = as_utc(await current(flow, ref, path))
        if got != want:
            wrong.append((ref[:12], path, str(got - want) if got and want else got))
    assert wrong == []


@pytest.mark.asyncio
async def test_the_season_way_aborted_midway_and_resumed_later_moves_every_deadline_exactly(flow, monkeypatch):
    """Season-Weg mit mehreren Spielen: Abbruch nach dem Zurückschreiben der Season, bevor die Staffeln zurückkommen, Fortsetzen zwei Tage
    später. Objekte aus der Zeit vor, in und nach der Absage - auch aus der Zwischenzeit - landen genau auf der Formel."""
    from services import league_season_cancel

    w = await build(flow, 4)
    rows = await flow.db.matches_v2.find({"tournament_id": w["tid"]}, {"_id": 0, "id": 1}).sort("id", 1).to_list(None)
    for row in rows:
        await flow.db.matches_v2.update_one({"id": row["id"]}, {"$set": {"is_preview": False}})
    flow.act_as(w["lead"])
    ok(await flow.post(f"{ADMIN}/seasons/{w['season']['id']}/cancel", json={"reason": "Die ganze Season fällt aus"}))
    begin = now_utc().replace(microsecond=0) - timedelta(days=8)
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {"cancelled_at": iso(begin)}})
    plans = await plant_on(flow, w["tid"], rows[0]["id"], begin - timedelta(hours=6), veto_at=begin - timedelta(minutes=10))
    plans += await plant_on(flow, w["tid"], rows[1]["id"], begin + timedelta(days=2))
    first = now_utc() - timedelta(days=2)

    async def killed(*args, **kwargs):
        raise HardAbort()

    monkeypatch.setattr(league_season_cancel, "now_utc", lambda: first)
    monkeypatch.setattr(league_season_cancel, "_restore_staffeln", killed)
    league, season, _staffel = await _docs(flow, w)
    with pytest.raises(HardAbort):
        await league_season_cancel.restore(flow.db, league, season, "Die Season findet doch statt", w["lead"])
    monkeypatch.undo()
    await sweeps(flow)
    plans += await plant_on(flow, w["tid"], rows[2]["id"], first + timedelta(days=1))

    flow.act_as(w["lead"])
    ok(await flow.post(f"{ADMIN}/seasons/{w['season']['id']}/restore", json={"reason": "Die Season findet doch statt"}))
    ok(await flow.post(f"{ADMIN}/seasons/{w['season']['id']}/restore", json={"reason": "Noch einmal geklickt"}))

    entry = (await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0}))["cancel_history"][-1]
    staffel = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    end = as_utc(staffel["staffel_restoring_at"])
    assert entry.get("finished_at") and staffel["status"] != "cancelled" and end > first + timedelta(days=1)
    wrong = []
    for ref, path, deadline, origin, player, born in plans:
        want = expected(deadline, origin, player, begin, end, born)
        got = as_utc(await current(flow, ref, path))
        if got != want:
            wrong.append((ref[:12], path, str(got - want) if got and want else got))
    assert wrong == []


def test_boundaries_born_exactly_at_the_restore_and_deadline_exactly_at_the_cancel():
    from datetime import datetime, timezone

    from services.league_staffel_restore import moved

    begin = datetime(2026, 3, 1, 10, tzinfo=timezone.utc)
    end = begin + timedelta(days=5)
    assert moved(iso(end + timedelta(days=1)), iso(begin - timedelta(hours=1)), begin, end, created=iso(end)) is None, "genau am Zurücknehmen entstanden"
    assert moved(iso(begin), iso(begin - timedelta(hours=1)), begin, end, created=iso(begin - timedelta(hours=1))) is None, \
        "genau am Beginn der Absage abgelaufen"
    assert as_utc(moved(iso(begin + timedelta(seconds=1)), iso(begin - timedelta(hours=1)), begin, end)) == begin + timedelta(seconds=1) + (end - begin)


@pytest.mark.parametrize("rest_days", [1, 10])
def test_a_statement_extended_before_it_ran_out_keeps_its_whole_rest(rest_days):
    """Probe ``probe_extend``: Die Leitung verlängert die Stellungnahme 12 h vor der Absage, die alte Frist lief noch - die Uhr lief
    durchgehend seit dem Einreichen. Nach dem Zurücknehmen bleibt genau der Rest von der Absage an."""
    from datetime import datetime, timezone

    from services.league_staffel_restore import _moved_disputes

    day = timedelta(days=1)
    begin = datetime(2026, 3, 10, 12, tzinfo=timezone.utc)
    end = begin + rest_days * day
    filed = begin - day
    old_due = filed + 2 * day
    new_due = old_due + 2 * day
    row = {"id": "p", "kind": "protest", "state": "open", "at": iso(filed), "moss_requests": [],
           "statement": {"registration_id": "b", "due_at": iso(new_due), "text": None, "at": None,
                         "extended_at": iso(begin - day / 2), "extended_from": iso(old_due)}}

    out, _touched = _moved_disputes([row], begin, end)

    assert as_utc(out[0]["statement"]["due_at"]) - end == new_due - begin
