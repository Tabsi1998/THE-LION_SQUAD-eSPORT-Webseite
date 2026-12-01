"""Absage zurücknehmen (#2745) - dritte Prüfrunde: Herabstufen nur bei neu belegten Plätzen (N1), Protokoll aus dem Eintrag mit festem
Schlüssel (N2), Empfänger aus der Liste der Absage (N3), Herabgestufte über die Antrags-Kennung (N4), Texte, Zählungen und Merker (N5).
Über die echten Routen, nur erfundene Namen.
"""
import asyncio
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from league_application_world import application_world, decide, submitted  # noqa: E402
from league_start_world import ok  # noqa: E402
from services import league_season_cancel  # noqa: E402
from test_league_season_restore_flow import (  # noqa: E402,F401 - ``flow`` ist die Fixture
    RESTORE_REASON, cancel, flow, holder, mixed_world, restore, restored_notes, season_url,
)
from test_league_season_restore_resume_flow import break_restore, restore_logs  # noqa: E402


async def app(flow, application_id: str) -> dict:
    return await flow.db.league_applications.find_one({"id": application_id}, {"_id": 0})


async def set_slots(flow, w: dict, slots: int) -> None:
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {"application_slots": slots}})


async def accepted_world(flow, *, slots: int, teams: int, waitlist: bool = True) -> dict:
    """``teams`` Co-Teams angemeldet und angenommen (ohne Zuteilung), in dieser Reihenfolge eingereicht."""
    w = await application_world(flow, teams=teams + 1, application_slots=slots, application_waitlist=waitlist)
    w["apps"] = []
    for side in w["teams"][:teams]:
        row = await submitted(flow, w, side)
        ok(await decide(flow, w, row, "accept"))
        w["apps"].append(row)
    return w


# ---------------------------------------------------------------- N1: Stand vor der Absage, solange nichts neu belegt ist

@pytest.mark.asyncio
async def test_lowered_slots_without_new_occupants_keep_every_acceptance(flow):
    """2 Plätze, A und B angenommen, dann die Plätze auf 1 gesenkt: Absagen und Zurücknehmen ohne Abbruch bringt beide als angenommen."""
    w = await accepted_world(flow, slots=2, teams=2)
    await set_slots(flow, w, 1)
    ok(await cancel(flow, w))
    flow.act_as(w["lead"])

    plan = ok(await flow.get(f"{season_url(w)}/restore-plan"))
    answer = ok(await restore(flow, w))

    assert plan["applications_by_status"]["accepted"] == 2 and plan["hints"] == []
    assert answer["hints"] == []
    assert [(await app(flow, row["id"]))["status"] for row in w["apps"]] == ["accepted", "accepted"]


@pytest.mark.asyncio
async def test_only_as_many_are_demoted_as_seats_were_newly_taken(flow, monkeypatch):
    """3 Plätze, A, B, C angenommen, Plätze auf 2 gesenkt. Nach einem Abbruch bekommt D einen Platz: Herabgestuft wird genau einer - der
    zuletzt eingereichte (C), nicht zwei."""
    w = await accepted_world(flow, slots=3, teams=3)
    await set_slots(flow, w, 2)
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_restore_applications")
    ok(await decide(flow, w, await submitted(flow, w, w["teams"][3]), "accept"))

    ok(await restore(flow, w))

    a, b, c = [(await app(flow, row["id"]))["status"] for row in w["apps"]]
    assert (a, b, c) == ("accepted", "accepted", "waitlist")


@pytest.mark.asyncio
async def test_carried_applications_are_never_demoted(flow, monkeypatch):
    w = await accepted_world(flow, slots=1, teams=1)
    carried = w["apps"][0]
    # Übernommen aus der Vorgänger-Season (F.2) - ohne Platzprüfung angenommen, beim Neuberechnen mit neuem ``submitted_at``.
    await flow.db.league_applications.update_one({"id": carried["id"]}, {"$set": {"carry_over": {"division_level": 1},
                                                                                   "submitted_at": "2099-01-01T00:00:00+00:00"}})
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_restore_applications")
    ok(await decide(flow, w, await submitted(flow, w, w["teams"][1]), "accept"))

    answer = ok(await restore(flow, w))

    assert (await app(flow, carried["id"]))["status"] == "accepted" and answer["hints"] == []


# ---------------------------------------------------------------- N2: Protokoll aus dem Eintrag, fester Schlüssel

@pytest.mark.asyncio
async def test_a_double_click_writes_one_complete_log_that_is_not_marked_resumed(flow):
    w = await mixed_world(flow)
    ok(await cancel(flow, w))
    league = await flow.db.leagues.find_one({"id": w["league"]["id"]}, {"_id": 0})
    season = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})
    second = await holder(flow, w["league"]["id"], ["manage"])

    await asyncio.gather(league_season_cancel.restore(flow.db, league, season, RESTORE_REASON, w["lead"]),
                         league_season_cancel.restore(flow.db, league, season, "Zweite Leitung", second))

    logs = await restore_logs(flow, w["season"]["id"])
    assert len(logs) == 1 and logs[0]["data"]["people"] == 8 and logs[0]["data"]["resumed"] is False
    assert logs[0]["id"] == f"league.season.restore:{w['season']['id']}:1"
    # Ein weiterer Abschluss (etwa nach einem Abbruch dazwischen) schreibt kein zweites.
    await league_season_cancel._finish(flow.db, league, w["season"]["id"], told=0)
    assert len(await restore_logs(flow, w["season"]["id"])) == 1


@pytest.mark.asyncio
async def test_the_log_keeps_the_predecessor_hint_when_only_the_resume_writes_it(flow, monkeypatch):
    from test_league_season_restore_flow import rights_world
    from test_league_start_rights_flow import successor

    world, second = await rights_world(flow)
    flow.act_as(world["lead"])
    ok(await flow.post(f"{season_url(world, second['id'])}/cancel", json={"reason": "Zu wenige Anmeldungen"}))
    third = await successor(flow, world)
    target = {**world, "season": second}
    await break_restore(flow, target, monkeypatch, "_restore_applications")

    ok(await restore(flow, world, season_id=second["id"]))

    logs = await restore_logs(flow, second["id"])
    assert len(logs) == 1 and {"code": "predecessor_taken", "id": third["id"]} in logs[0]["data"]["notes"]


@pytest.mark.asyncio
async def test_the_log_names_no_team_only_codes_and_ids(flow):
    from flow_harness import new_id

    w = await application_world(flow, teams=1)
    old = await submitted(flow, w, w["teams"][0])
    ok(await cancel(flow, w))
    stored = await app(flow, old["id"])
    newer = {**stored, "id": new_id(), "status": "submitted", "active_key": f"{w['season']['id']}:{stored['squad_id']}", "history": []}
    for key in ("season_cancelled", "before_cancel", "decided_by", "decided_at", "decision_reason"):
        newer.pop(key, None)
    await flow.db.league_applications.insert_one(dict(newer))

    answer = ok(await restore(flow, w))

    log = (await restore_logs(flow, w["season"]["id"]))[0]
    assert any(stored["display_name"] in hint for hint in answer["hints"]), "die Antwort nennt den Namen"
    assert log["data"]["notes"] == [{"code": "application_taken", "id": old["id"]}]
    assert stored["display_name"] not in json.dumps(log["data"], ensure_ascii=False)


# ---------------------------------------------------------------- N3: Empfänger aus der Liste der Absage

@pytest.mark.asyncio
async def test_a_registration_reactivated_with_its_old_date_does_not_hear_the_season_is_back(flow, monkeypatch):
    w = await application_world(flow, teams=2)
    await submitted(flow, w, w["teams"][0])
    flow.act_as(w["lead"])
    side = w["teams"][1]
    ok(await flow.post(f"/api/tournaments/{w['tid']}/squad-registrations", json={"team_id": side["team"]["id"], "squad_id": side["squad"]["id"]}))
    registration = await flow.db.tournament_registrations.find_one({"tournament_id": w["tid"], "squad_id": side["squad"]["id"]}, {"_id": 0})
    # Zur Absage nicht dabei (ausgetreten) - danach wieder angemeldet, mit dem alten ``created_at``.
    await flow.db.tournament_registrations.update_one({"id": registration["id"]}, {"$set": {"status": "withdrawn"}})
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_restore_applications")
    await flow.db.tournament_registrations.update_one({"id": registration["id"]}, {"$set": {"status": registration["status"]}})

    ok(await restore(flow, w))

    assert await restored_notes(flow, side["captain"]) == []
    assert len(await restored_notes(flow, w["teams"][0]["captain"])) == 1


def test_the_old_way_compares_dates_as_moments_not_as_text():
    registration = {"id": "r1", "created_at": "2026-12-01T10:00:00Z"}
    # Als Text stünde „Z“ hinter „.“ - als Zeitpunkt liegt die Anmeldung vor der Absage.
    assert league_season_cancel._before_cancel(registration, None, "2026-12-01T10:00:00.000001+00:00") is True
    assert league_season_cancel._before_cancel({**registration, "created_at": "2026-12-01T11:00:00+01:00"}, None, "2026-12-01T10:00:00Z") is True
    assert league_season_cancel._before_cancel({**registration, "created_at": "2026-12-01T10:00:01Z"}, None, "2026-12-01T10:00:00Z") is False
    assert league_season_cancel._before_cancel(registration, ["r2"], None) is False


# ---------------------------------------------------------------- N4/N5: Herabgestufte über die Kennung, eigener Satz

@pytest.mark.asyncio
async def test_demoted_is_told_by_application_not_by_name(flow, monkeypatch):
    """C vor A eingereicht und angenommen, beide mit demselben Anzeigenamen. Nach einem Abbruch bekommt D einen Platz: A rückt auf die
    Warteliste. Nur A liest das - C hört „gilt wieder“, obwohl beide gleich heißen."""
    w = await accepted_world(flow, slots=2, teams=2)
    c, a = w["apps"]
    for row in (c, a):
        await flow.db.league_applications.update_one({"id": row["id"]}, {"$set": {"display_name": "Doppelname · Eins"}})
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_restore_applications")
    ok(await decide(flow, w, await submitted(flow, w, w["teams"][2]), "accept"))

    ok(await restore(flow, w))

    assert (await app(flow, a["id"]))["status"] == "waitlist" and (await app(flow, c["id"]))["status"] == "accepted"
    a_body = (await restored_notes(flow, w["teams"][1]["captain"]))[0]["body"]
    c_body = (await restored_notes(flow, w["teams"][0]["captain"]))[0]["body"]
    assert "war der Startplatz inzwischen vergeben" in a_body and "gilt die Anmeldung wieder" not in a_body
    assert "Die Anmeldung gilt wieder mit ihrem Stand" not in a_body, "kein „gilt wieder“ für Herabgestufte"
    assert "Startplatz" not in c_body and "Die Anmeldung gilt wieder mit ihrem Stand von vor der Absage." in c_body


# ---------------------------------------------------------------- N5: Zählungen

@pytest.mark.asyncio
async def test_skipped_counts_only_the_last_restore(flow):
    from flow_harness import new_id

    w = await application_world(flow, teams=1)
    old = await submitted(flow, w, w["teams"][0])
    ok(await cancel(flow, w))
    stored = await app(flow, old["id"])
    newer = {**stored, "id": new_id(), "status": "submitted", "active_key": f"{w['season']['id']}:{stored['squad_id']}", "history": []}
    for key in ("season_cancelled", "before_cancel", "decided_by", "decided_at", "decision_reason"):
        newer.pop(key, None)
    await flow.db.league_applications.insert_one(dict(newer))
    ok(await restore(flow, w))
    ok(await cancel(flow, w))
    flow.act_as(w["lead"])
    # Vierte Prüfrunde: Nach einer erneuten Absage zählt nur die aktuelle Runde - der Liegengebliebene aus Runde 1 nicht mehr.
    assert ok(await flow.get(f"{season_url(w)}/restore-plan"))["skipped"] == 0
    ok(await restore(flow, w))
    ok(await cancel(flow, w))
    flow.act_as(w["lead"])

    assert ok(await flow.get(f"{season_url(w)}/restore-plan"))["skipped"] == 0, "Runde 2 ließ nichts liegen"


@pytest.mark.asyncio
async def test_the_resume_plan_counts_nobody_who_already_heard_it(flow, monkeypatch):
    """Brach das Zurücknehmen erst nach den Nachrichten ab, ist es noch offen - aber alle haben Bescheid: Die Vorschau zählt niemanden."""
    w = await mixed_world(flow)
    flow.act_as(w["lead"])
    side = w["teams"][4]
    ok(await flow.post(f"/api/tournaments/{w['tid']}/squad-registrations", json={"team_id": side["team"]["id"], "squad_id": side["squad"]["id"]}))
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_finish")
    flow.act_as(w["lead"])

    plan = ok(await flow.get(f"{season_url(w)}/restore-plan"))

    assert plan["resume"] is True and plan["people"] == 0
    assert len(await restored_notes(flow, side["captain"])) == 1
