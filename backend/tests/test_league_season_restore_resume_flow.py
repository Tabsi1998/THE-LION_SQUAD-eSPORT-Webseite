"""Absage zurücknehmen (#2745) - zweite Prüfrunde: Fortsetzen nach einem Abbruch (Protokoll, Plätze, Empfänger, Nachrichten), Absagen
gesperrt, solange ein Zurücknehmen offen ist, Zählungen der Vorschau, Merker und Löschen je Eintrag, Satzzeichen am Grund. Über die echten
Routen, nur erfundene Namen.
"""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from league_application_world import application_world, decide, submitted  # noqa: E402
from league_start_world import ok  # noqa: E402
from services import league_applications, league_season_cancel  # noqa: E402
from test_league_season_restore_flow import (  # noqa: E402,F401 - ``flow`` ist die Fixture
    RESTORE_REASON, cancel, flow, restore, restored_notes, season_url,
)


async def break_restore(flow, w: dict, monkeypatch, step: str, error: type = RuntimeError) -> None:
    """Ein Zurücknehmen, das bei ``step`` abbricht - die Season ist dann schon zurück."""
    original = getattr(league_season_cancel, step)

    async def broken(*args, **kwargs):
        raise error("Abbruch mitten im Zurücknehmen")

    monkeypatch.setattr(league_season_cancel, step, broken)
    league = await flow.db.leagues.find_one({"id": w["league"]["id"]}, {"_id": 0})
    season = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})
    try:
        await league_season_cancel.restore(flow.db, league, season, RESTORE_REASON, w["lead"])
    except error:
        pass
    monkeypatch.setattr(league_season_cancel, step, original)


async def restore_logs(flow, season_id: str) -> list[dict]:
    return await flow.db.audit_logs.find({"action": "league.season.restore", "target_id": season_id}, {"_id": 0}).to_list(None)


# ---------------------------------------------------------------- MUSS 1: Protokoll auch beim Fortsetzen

@pytest.mark.asyncio
async def test_resuming_a_broken_restore_writes_the_log_exactly_once(flow, monkeypatch):
    w = await application_world(flow, teams=2)
    first = await submitted(flow, w, w["teams"][0])
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_restore_applications")
    assert await restore_logs(flow, w["season"]["id"]) == [], "der abgebrochene Lauf schreibt keins"

    again = ok(await restore(flow, w))
    ok(await restore(flow, w))

    logs = await restore_logs(flow, w["season"]["id"])
    assert again["already"] is True and len(logs) == 1
    assert logs[0]["data"]["round"] == 1 and logs[0]["data"]["applications"] == [first["id"]] and logs[0]["data"]["staffeln"] == [w["tid"]]
    assert logs[0]["actor_id"] == w["lead"]["id"] and logs[0]["data"]["reason"] == RESTORE_REASON and logs[0]["data"]["resumed"] is True
    assert logs[0]["data"]["people"] == 2


@pytest.mark.asyncio
async def test_a_restore_broken_while_telling_is_offered_to_resume_and_tells_the_rest(flow, monkeypatch):
    """Bricht das Zurücknehmen beim Verschicken ab, ist es nicht fertig (``finished_at`` fehlt): Die Seite bietet „Zurücknehmen
    fortsetzen“ an, das Fortsetzen holt die Nachrichten nach - ohne zweites Protokoll."""
    w = await application_world(flow, teams=1)
    await submitted(flow, w, w["teams"][0])
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_restore_audience")
    captain = w["teams"][0]["captain"]
    flow.act_as(w["lead"])

    page = ok(await flow.get(season_url(w)))
    plan = ok(await flow.get(f"{season_url(w)}/restore-plan"))

    assert page["restore_pending"] is True and plan["resume"] is True and plan["can_restore"] is True
    assert plan["people"] == 2, "Captain und Vertreter haben noch keine Nachricht"
    # Ohne Nachrichten kein Protokoll (N2) - es käme sonst mit „0 Personen“.
    assert await restored_notes(flow, captain) == [] and await restore_logs(flow, w["season"]["id"]) == []
    ok(await restore(flow, w))
    logs = await restore_logs(flow, w["season"]["id"])
    assert len(await restored_notes(flow, captain)) == 1 and len(logs) == 1
    assert logs[0]["data"]["people"] == 2 and logs[0]["data"]["resumed"] is True
    flow.act_as(w["lead"])
    assert ok(await flow.get(season_url(w)))["restore_pending"] is False
    assert ok(await flow.get(f"{season_url(w)}/restore-plan"))["people"] == 0


# ---------------------------------------------------------------- MUSS 2: keine Überbuchung beim Fortsetzen

async def seat_world(flow, *, waitlist: bool) -> dict:
    """Ein Startplatz, das Co-Team A angenommen (ohne Zuteilung), abgesagt - dann bricht das Zurücknehmen nach der Season ab, und das Fenster
    ist offen: Co-Team B bekommt den Platz."""
    w = await application_world(flow, teams=3, application_slots=1, application_waitlist=waitlist)
    w["first"] = await submitted(flow, w, w["teams"][0])
    ok(await decide(flow, w, w["first"], "accept"))
    return w


@pytest.mark.asyncio
@pytest.mark.parametrize("waitlist", [True, False])
async def test_a_seat_given_away_meanwhile_is_not_overbooked(flow, monkeypatch, waitlist):
    w = await seat_world(flow, waitlist=waitlist)
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_restore_applications")
    second = await submitted(flow, w, w["teams"][1])
    ok(await decide(flow, w, second, "accept"))
    season = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})
    assert (await league_applications.seat_stats(flow.db, season))["taken"] == 1
    name = (await flow.db.league_applications.find_one({"id": w["first"]["id"]}, {"_id": 0}))["display_name"]
    # Ohne Warteliste ein eigener Hinweis (letzte Prüfrunde): „ausgeschaltet“ statt „kein Platz“.
    expected = league_season_cancel.SEAT_WAITLIST if waitlist else league_season_cancel.SEAT_INBOX_NO_WAITLIST
    target = "waitlist" if waitlist else "submitted"
    flow.act_as(w["lead"])

    plan = ok(await flow.get(f"{season_url(w)}/restore-plan"))
    answer = ok(await restore(flow, w))

    assert expected.format(name=name) in plan["hints"] and plan["applications_by_status"][target] == 1
    assert plan["applications_by_status"]["accepted"] == 0
    assert expected.format(name=name) in answer["hints"]
    row = await flow.db.league_applications.find_one({"id": w["first"]["id"]}, {"_id": 0})
    assert row["status"] == target and row["restore_demoted"] == "accepted" and row["history"][-1]["demoted_from"] == "accepted"
    if not waitlist:
        assert "decided_by" not in row and "auto_accepted" not in row
    stats = await league_applications.seat_stats(flow.db, await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0}))
    assert stats["taken"] <= stats["slots"] == 1
    body = (await restored_notes(flow, w["teams"][0]["captain"]))[0]["body"]
    assert "war der Startplatz inzwischen vergeben" in body


@pytest.mark.asyncio
async def test_a_free_seat_brings_the_acceptance_back_unchanged(flow):
    w = await seat_world(flow, waitlist=True)
    ok(await cancel(flow, w))

    answer = ok(await restore(flow, w))

    row = await flow.db.league_applications.find_one({"id": w["first"]["id"]}, {"_id": 0})
    assert row["status"] == "accepted" and "restore_demoted" not in row and answer["hints"] == []


@pytest.mark.asyncio
async def test_a_demoted_application_loses_its_marker_with_the_next_cancel(flow, monkeypatch):
    w = await seat_world(flow, waitlist=True)
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_restore_applications")
    ok(await decide(flow, w, await submitted(flow, w, w["teams"][1]), "accept"))
    ok(await restore(flow, w))

    ok(await cancel(flow, w))

    row = await flow.db.league_applications.find_one({"id": w["first"]["id"]}, {"_id": 0})
    assert row["status"] == "rejected" and "restore_demoted" not in row and row["before_cancel"]["status"] == "waitlist"


# ---------------------------------------------------------------- MUSS 3: nur die von der Absage Betroffenen

@pytest.mark.asyncio
async def test_a_team_added_after_the_break_does_not_hear_the_season_is_back(flow, monkeypatch):
    w = await application_world(flow, teams=3)
    await submitted(flow, w, w["teams"][0])
    flow.act_as(w["lead"])
    seated, newcomer = w["teams"][1], w["teams"][2]
    ok(await flow.post(f"/api/tournaments/{w['tid']}/squad-registrations", json={"team_id": seated["team"]["id"], "squad_id": seated["squad"]["id"]}))
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_restore_applications")
    # Die Staffel ist schon zurück: Die Leitung teilt ein neues Co-Team zu (Sonderweg).
    flow.act_as(w["lead"])
    ok(await flow.post(f"/api/tournaments/{w['tid']}/squad-registrations", json={"team_id": newcomer["team"]["id"], "squad_id": newcomer["squad"]["id"]}))

    ok(await restore(flow, w))

    assert await restored_notes(flow, newcomer["captain"]) == [] and await restored_notes(flow, newcomer["vice"]) == []
    assert len(await restored_notes(flow, seated["captain"])) == 1, "wer vor der Absage zugeteilt war, hört es"
    assert len(await restored_notes(flow, w["teams"][0]["captain"])) == 1


# ---------------------------------------------------------------- Klein: Absagen gesperrt, solange ein Zurücknehmen offen ist

@pytest.mark.asyncio
async def test_cancelling_is_refused_while_a_restore_is_open(flow, monkeypatch):
    w = await application_world(flow, teams=2)
    await submitted(flow, w, w["teams"][0])
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_restore_applications")
    flow.act_as(w["lead"])

    plan = ok(await flow.get(f"{season_url(w)}/cancel-plan"))
    refused = await cancel(flow, w)

    assert plan["can_cancel"] is False and plan["problems"] == [league_season_cancel.RESTORE_OPEN]
    assert refused.status_code == 409 and refused.json()["detail"] == league_season_cancel.RESTORE_OPEN
    assert await flow.db.notifications.count_documents({"meta.dedupe_key": {"$regex": ":2$"}}) == 0
    ok(await restore(flow, w))
    assert ok(await cancel(flow, w))["already"] is False, "fertig zurückgenommen - Absagen geht wieder"


# ---------------------------------------------------------------- Klein: eigene Zahl für Liegengebliebene

@pytest.mark.asyncio
async def test_the_plan_counts_left_behind_applications_apart_from_hand_rejected(flow, monkeypatch):
    """Liegengebliebene zählen unter ``skipped`` - und nur in ihrer Runde (vierte Prüfrunde): beim Fortsetzen dieser Runde ja, nach einer
    erneuten Absage nicht mehr. Von Hand Abgelehntes zählt immer als ``kept_rejected``."""
    from flow_harness import new_id

    w = await application_world(flow, teams=2)
    old = await submitted(flow, w, w["teams"][0])
    hand = await submitted(flow, w, w["teams"][1])
    ok(await decide(flow, w, hand, "reject", reason="Kader passt nicht zur Season"))
    ok(await cancel(flow, w))
    stored = await flow.db.league_applications.find_one({"id": old["id"]}, {"_id": 0})
    newer = {**stored, "id": new_id(), "status": "submitted", "active_key": f"{w['season']['id']}:{stored['squad_id']}", "history": []}
    for key in ("season_cancelled", "before_cancel", "decided_by", "decided_at", "decision_reason"):
        newer.pop(key, None)
    await flow.db.league_applications.insert_one(dict(newer))
    await break_restore(flow, w, monkeypatch, "_finish")
    flow.act_as(w["lead"])

    resumed = ok(await flow.get(f"{season_url(w)}/restore-plan"))
    ok(await restore(flow, w))
    ok(await cancel(flow, w))
    flow.act_as(w["lead"])
    again = ok(await flow.get(f"{season_url(w)}/restore-plan"))

    assert resumed["resume"] is True and resumed["kept_rejected"] == 1 and resumed["skipped"] == 1
    assert again["kept_rejected"] == 1 and again["skipped"] == 0


# ---------------------------------------------------------------- Klein: Löschen je Eintrag

@pytest.mark.asyncio
async def test_scrubbing_touches_only_the_entries_of_the_person(flow):
    w = await application_world(flow, teams=1)
    ok(await cancel(flow, w))
    ok(await restore(flow, w))
    ok(await cancel(flow, w))
    ok(await restore(flow, w))
    sid = w["season"]["id"]
    await flow.db.league_seasons.update_one({"id": sid}, {"$set": {"cancel_history.1.restored_by": "jemand-anderes"}})
    before = (await flow.db.league_seasons.find_one({"id": sid}, {"_id": 0}))["cancel_history"]

    await league_season_cancel.scrub_person(flow.db, w["lead"]["id"])

    after = (await flow.db.league_seasons.find_one({"id": sid}, {"_id": 0}))["cancel_history"]
    assert len(after) == len(before) == 2
    assert [entry["cancelled_by"] for entry in after] == [None, None]
    assert [entry["restored_by"] for entry in after] == [None, "jemand-anderes"]
    assert [{k: v for k, v in entry.items() if k not in ("cancelled_by", "restored_by")} for entry in after] == \
        [{k: v for k, v in entry.items() if k not in ("cancelled_by", "restored_by")} for entry in before]


# ---------------------------------------------------------------- Klein: kein „:.“ am Grund

def test_a_reason_ending_in_a_colon_or_semicolon_ends_in_a_full_stop():
    assert league_season_cancel.sentence("Grund folgt:") == "Grund folgt."
    assert league_season_cancel.sentence("Halle gesperrt;") == "Halle gesperrt."
    assert league_season_cancel.sentence("Zu wenige Teams,") == "Zu wenige Teams."
    assert league_season_cancel.sentence("Neuer Anlauf") == "Neuer Anlauf."
