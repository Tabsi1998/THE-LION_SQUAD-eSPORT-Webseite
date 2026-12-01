"""Absage zurücknehmen (#2745) - vierte Prüfrunde: Plätze netto gegen die Belegung zur Absage (N1, Proben der Nachprüfung), Altdaten,
ein zweites Zurücknehmen ändert nichts mehr, Nachrichten offen über die Merker, Personenzahl aus den Merkern, Herabgestufte mit ihrem
heutigen Stand. Über die echten Routen, nur erfundene Namen.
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
    cancel, flow, mixed_world, restore, restored_notes, season_url, state,
)
from test_league_season_restore_resume_flow import break_restore, restore_logs  # noqa: E402

REASON = "Neuer Anlauf mit Termin"


async def status(flow, application_id: str) -> str:
    return (await flow.db.league_applications.find_one({"id": application_id}, {"_id": 0}))["status"]


async def break_after_first_application(flow, w: dict, monkeypatch) -> None:
    """Ein Zurücknehmen, das nach dem ersten zurückgeholten Antrag abbricht."""
    calls = {"n": 0}
    original = league_applications._audit

    async def audit(db, action, *args, **kwargs):
        result = await original(db, action, *args, **kwargs)
        if action == "restore":
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("Abbruch nach dem ersten Antrag")
        return result

    monkeypatch.setattr(league_applications, "_audit", audit)
    league = await flow.db.leagues.find_one({"id": w["league"]["id"]}, {"_id": 0})
    season = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})
    with pytest.raises(RuntimeError):
        await league_season_cancel.restore(flow.db, league, season, REASON, w["lead"])
    monkeypatch.setattr(league_applications, "_audit", original)


# ---------------------------------------------------------------- N1 netto: Proben der Nachprüfung

@pytest.mark.asyncio
async def test_a_waitlisted_team_accepted_in_the_gap_does_not_overbook(flow, monkeypatch):
    """2 Plätze: W (Warteliste, zuerst eingereicht), A und B angenommen. Abbruch nach W, in der Lücke nimmt die Leitung W an. Das Fortsetzen
    bringt nicht A, B und W als angenommen (3 von 2) - einer rückt auf die Warteliste, mit Hinweis."""
    w = await application_world(flow, teams=4, application_slots=2, application_waitlist=True)
    wl = await submitted(flow, w, w["teams"][0])
    a = await submitted(flow, w, w["teams"][1])
    b = await submitted(flow, w, w["teams"][2])
    ok(await decide(flow, w, a, "accept"))
    ok(await decide(flow, w, b, "accept"))
    ok(await decide(flow, w, wl, "waitlist"))
    ok(await cancel(flow, w))
    await break_after_first_application(flow, w, monkeypatch)
    assert await status(flow, wl["id"]) == "waitlist"
    ok(await decide(flow, w, wl, "accept"))

    answer = ok(await restore(flow, w))

    season = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})
    stats = await league_applications.seat_stats(flow.db, season)
    assert stats["taken"] <= 2, stats
    assert [await status(flow, row["id"]) for row in (wl, a, b)] == ["accepted", "accepted", "waitlist"], "die zuletzt eingereichte rückt"
    assert any("Startplatz ist inzwischen vergeben" in hint for hint in answer["hints"])


@pytest.mark.asyncio
async def test_assigning_a_restored_application_in_the_gap_demotes_nobody(flow, monkeypatch):
    """3 Plätze, A, B, C angenommen, dann Plätze auf 2 (vor der Absage legal überbucht). Abbruch nach A, in der Lücke wird A zugeteilt.
    Niemand kam dazu - das Fortsetzen bringt B und C als angenommen."""
    w = await application_world(flow, teams=4, application_slots=3, application_waitlist=True)
    apps = [await submitted(flow, w, side) for side in w["teams"][:3]]
    for row in apps:
        ok(await decide(flow, w, row, "accept"))
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {"application_slots": 2}})
    ok(await cancel(flow, w))
    await break_after_first_application(flow, w, monkeypatch)
    ok(await decide(flow, w, apps[0], "assign", tournament_id=w["tid"]))

    answer = ok(await restore(flow, w))

    assert [await status(flow, row["id"]) for row in apps] == ["accepted", "accepted", "accepted"]
    assert answer["hints"] == []


@pytest.mark.asyncio
async def test_a_withdrawal_and_a_new_entry_in_the_gap_demote_nobody(flow, monkeypatch):
    """2 Plätze, A und B angenommen. Abbruch nach A, in der Lücke zieht A zurück und C wird angenommen: netto gleich viele - B kommt
    angenommen zurück."""
    w = await application_world(flow, teams=3, application_slots=2, application_waitlist=True)
    a, b = [await submitted(flow, w, side) for side in w["teams"][:2]]
    for row in (a, b):
        ok(await decide(flow, w, row, "accept"))
    ok(await cancel(flow, w))
    await break_after_first_application(flow, w, monkeypatch)
    flow.act_as(w["teams"][0]["captain"])
    ok(await flow.post(f"/api/leagues/{w['league']['slug']}/{w['season']['slug']}/applications/{a['id']}/withdraw"))
    ok(await decide(flow, w, await submitted(flow, w, w["teams"][2]), "accept"))

    ok(await restore(flow, w))

    assert await status(flow, b["id"]) == "accepted"


@pytest.mark.asyncio
async def test_old_cancels_without_the_seat_count_restore_like_the_new_ones(flow):
    """Altdaten (Season 1, vor dieser Fassung abgesagt): ohne ``before_cancel``, ``status_before_cancel``, ``cancel_registration_ids`` und
    ``cancel_seats`` - dasselbe Ergebnis wie mit."""
    w = await mixed_world(flow)
    before = await state(flow, w["season"]["id"])
    ok(await cancel(flow, w))
    sid = w["season"]["id"]
    await flow.db.league_applications.update_many({"season_id": sid}, {"$unset": {"before_cancel": ""}})
    await flow.db.tournaments.update_many({"league_context.season_id": sid}, {"$unset": {"status_before_cancel": ""}})
    await flow.db.league_seasons.update_one({"id": sid}, {"$unset": {"cancel_registration_ids": "", "cancel_seats": ""}})

    ok(await restore(flow, w))

    after = await state(flow, sid)
    assert after["season"] == before["season"] and after["staffeln"] == before["staffeln"]
    assert {key: row["status"] for key, row in after["applications"].items()} == {key: row["status"] for key, row in before["applications"].items()}


# ---------------------------------------------------------------- Ein zweites Zurücknehmen ändert nichts mehr

@pytest.mark.asyncio
async def test_restoring_a_finished_restore_again_changes_nothing(flow, monkeypatch):
    w = await mixed_world(flow)
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_restore_audience")
    ok(await restore(flow, w))
    season_before = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})
    log_before = await restore_logs(flow, w["season"]["id"])
    apps_before = await flow.db.league_applications.find({"season_id": w["season"]["id"]}, {"_id": 0}).to_list(None)

    ok(await restore(flow, w))
    ok(await restore(flow, w))

    assert await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0}) == season_before
    assert await restore_logs(flow, w["season"]["id"]) == log_before
    assert await flow.db.league_applications.find({"season_id": w["season"]["id"]}, {"_id": 0}).to_list(None) == apps_before
    entry = season_before["cancel_history"][-1]
    assert "tell_failed" not in entry and "telling_until" not in entry and entry["finished_at"]


# ---------------------------------------------------------------- Nachrichten offen über die Merker, Personenzahl aus den Merkern

@pytest.mark.asyncio
async def test_a_hard_abort_while_telling_is_resumed_and_logged_as_resumed(flow, monkeypatch):
    """Das Verschicken bricht hart ab (kein Fehler, nichts verschickt): nicht fertig, und das Fortsetzen ist ein echtes Fortsetzen."""
    w = await application_world(flow, teams=1)
    await submitted(flow, w, w["teams"][0])
    ok(await cancel(flow, w))
    original = league_season_cancel._tell_restored

    async def killed(db, league, season):
        return 0

    monkeypatch.setattr(league_season_cancel, "_tell_restored", killed)
    ok(await restore(flow, w))
    monkeypatch.setattr(league_season_cancel, "_tell_restored", original)
    flow.act_as(w["lead"])
    assert ok(await flow.get(season_url(w)))["restore_pending"] is True and await restore_logs(flow, w["season"]["id"]) == []
    # Der Merker „verschickt gerade“ des abgebrochenen Laufs ist abgelaufen.
    entry_path = f"cancel_history.{len((await flow.db.league_seasons.find_one({'id': w['season']['id']}))['cancel_history']) - 1}"
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {f"{entry_path}.telling_until": "2000-01-01T00:00:00+00:00"}})

    ok(await restore(flow, w))

    logs = await restore_logs(flow, w["season"]["id"])
    assert len(logs) == 1 and logs[0]["data"]["resumed"] is True and logs[0]["data"]["people"] == 2
    assert len(await restored_notes(flow, w["teams"][0]["captain"])) == 1


@pytest.mark.asyncio
async def test_the_people_count_survives_an_abort_between_sending_and_marking(flow, monkeypatch):
    """Verschickt, dann Abbruch vor den Merkern der Staffel-Anmeldungen: Das Fortsetzen verschickt nichts neu, das Protokoll zählt trotzdem
    alle, die Bescheid bekommen haben."""
    w = await application_world(flow, teams=2)
    await submitted(flow, w, w["teams"][0])
    side = w["teams"][1]
    flow.act_as(w["lead"])
    ok(await flow.post(f"/api/tournaments/{w['tid']}/squad-registrations", json={"team_id": side["team"]["id"], "squad_id": side["squad"]["id"]}))
    ok(await cancel(flow, w))
    original = league_season_cancel._mark_told_registrations

    async def broken(*args, **kwargs):
        raise RuntimeError("Abbruch vor den Merkern")

    monkeypatch.setattr(league_season_cancel, "_mark_told_registrations", broken)
    ok(await restore(flow, w))
    monkeypatch.setattr(league_season_cancel, "_mark_told_registrations", original)
    sent = await flow.db.notifications.count_documents({"meta.reason": "league_season_restored"})
    assert sent == 4 and await restore_logs(flow, w["season"]["id"]) == []

    ok(await restore(flow, w))

    logs = await restore_logs(flow, w["season"]["id"])
    assert await flow.db.notifications.count_documents({"meta.reason": "league_season_restored"}) == 4
    assert len(logs) == 1 and logs[0]["data"]["people"] == 4


# ---------------------------------------------------------------- Herabgestufte mit ihrem heutigen Stand

@pytest.mark.asyncio
async def test_a_demoted_application_accepted_meanwhile_reads_its_current_state(flow, monkeypatch):
    w = await application_world(flow, teams=2, application_slots=1, application_waitlist=True)
    first = await submitted(flow, w, w["teams"][0])
    ok(await decide(flow, w, first, "accept"))
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_restore_applications")
    ok(await decide(flow, w, await submitted(flow, w, w["teams"][1]), "accept"))
    # Herabgestuft - dann bricht das Verschicken ab, und die Leitung nimmt den Antrag doch wieder an.
    original = league_season_cancel.restore_texts

    def broken(*args, **kwargs):
        raise RuntimeError("Abbruch beim Verschicken")

    monkeypatch.setattr(league_season_cancel, "restore_texts", broken)
    ok(await restore(flow, w))
    monkeypatch.setattr(league_season_cancel, "restore_texts", original)
    assert await status(flow, first["id"]) == "waitlist" and await restored_notes(flow, w["teams"][0]["captain"]) == []
    await flow.db.league_applications.update_one({"id": first["id"]}, {"$set": {"status": "accepted"}})

    ok(await restore(flow, w))

    body = (await restored_notes(flow, w["teams"][0]["captain"]))[0]["body"]
    assert "Startplatz inzwischen vergeben" not in body and "Die Anmeldung gilt wieder mit ihrem Stand von vor der Absage." in body


# ---------------------------------------------------------------- Letzte Prüfrunde: Texte und ein fertiges Zurücknehmen (P2, P3, P7)

async def demoted_then_tell_breaks(flow, w: dict, monkeypatch) -> dict:
    """1 Platz, A angenommen, abgesagt. Abbruch nach der Season, in der Lücke bekommt B den Platz. Das Fortsetzen stuft A herab - und das
    Verschicken bricht ab. Gibt A zurück."""
    first = await submitted(flow, w, w["teams"][0])
    ok(await decide(flow, w, first, "accept"))
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_restore_applications")
    ok(await decide(flow, w, await submitted(flow, w, w["teams"][1]), "accept"))
    original = league_season_cancel.restore_texts

    def broken(*args, **kwargs):
        raise RuntimeError("Abbruch beim Verschicken")

    monkeypatch.setattr(league_season_cancel, "restore_texts", broken)
    ok(await restore(flow, w))
    monkeypatch.setattr(league_season_cancel, "restore_texts", original)
    return first


@pytest.mark.asyncio
async def test_p2_a_demoted_application_moved_on_reads_where_it_stands_now(flow, monkeypatch):
    """Herabgestuft auf die Warteliste, dann stellt die Leitung den Antrag auf „in Prüfung“: Die Nachricht nennt „in Prüfung“ - weder „gilt
    wieder mit Stand von vor der Absage“ noch „Startplatz vergeben“."""
    w = await application_world(flow, teams=2, application_slots=1, application_waitlist=True)
    first = await demoted_then_tell_breaks(flow, w, monkeypatch)
    assert await status(flow, first["id"]) == "waitlist"
    await flow.db.league_applications.update_one({"id": first["id"]}, {"$set": {"status": "in_review"}})

    ok(await restore(flow, w))

    body = (await restored_notes(flow, w["teams"][0]["captain"]))[0]["body"]
    assert "steht inzwischen in Prüfung bei der Liga-Leitung" in body
    assert "gilt wieder mit ihrem Stand" not in body and "Startplatz" not in body


@pytest.mark.asyncio
async def test_p2_a_demoted_application_set_back_to_its_old_state_reads_it_holds_again(flow, monkeypatch):
    """Umgekehrt: Die Leitung stellt den herabgestuften Antrag auf genau den alten Stand zurück (angenommen) - dann „gilt wieder“."""
    w = await application_world(flow, teams=2, application_slots=1, application_waitlist=True)
    first = await demoted_then_tell_breaks(flow, w, monkeypatch)
    await flow.db.league_applications.update_one({"id": first["id"]}, {"$set": {"status": "accepted"}})

    ok(await restore(flow, w))

    body = (await restored_notes(flow, w["teams"][0]["captain"]))[0]["body"]
    assert "Die Anmeldung gilt wieder mit ihrem Stand von vor der Absage." in body and "inzwischen" not in body


@pytest.mark.asyncio
async def test_p3_a_full_waitlist_reads_its_own_sentence(flow, monkeypatch):
    """1 Platz, Warteliste mit Limit 1: A angenommen, W1 auf der Warteliste. Nach einem Abbruch kommt N auf die Warteliste - W1 rückt in den
    Eingang und liest „auf der Warteliste kein Platz mehr“, nicht „Startplatz vergeben“."""
    w = await application_world(flow, teams=3, application_slots=1, application_waitlist=True, application_waitlist_limit=1)
    a = await submitted(flow, w, w["teams"][0])
    w1 = await submitted(flow, w, w["teams"][1])
    ok(await decide(flow, w, a, "accept"))
    ok(await decide(flow, w, w1, "waitlist"))
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_restore_applications")
    ok(await decide(flow, w, await submitted(flow, w, w["teams"][2]), "waitlist"))

    answer = ok(await restore(flow, w))

    assert await status(flow, w1["id"]) == "submitted" and await status(flow, a["id"]) == "accepted"
    assert any("Die Warteliste ist inzwischen voll" in hint for hint in answer["hints"])
    body = (await restored_notes(flow, w["teams"][1]["captain"]))[0]["body"]
    assert "auf der Warteliste inzwischen kein Platz mehr" in body and "Startplatz" not in body


@pytest.mark.asyncio
async def test_p3_a_switched_off_waitlist_gets_its_own_hint_and_sentence(flow, monkeypatch):
    w = await application_world(flow, teams=2, application_slots=1, application_waitlist=False)
    first = await submitted(flow, w, w["teams"][0])
    ok(await decide(flow, w, first, "accept"))
    ok(await cancel(flow, w))
    await break_restore(flow, w, monkeypatch, "_restore_applications")
    ok(await decide(flow, w, await submitted(flow, w, w["teams"][1]), "accept"))

    answer = ok(await restore(flow, w))

    name = (await flow.db.league_applications.find_one({"id": first["id"]}, {"_id": 0}))["display_name"]
    assert league_season_cancel.SEAT_INBOX_NO_WAITLIST.format(name=name) in answer["hints"]
    assert not any("auf der Warteliste ist kein Platz" in hint for hint in answer["hints"])
    body = (await restored_notes(flow, w["teams"][0]["captain"]))[0]["body"]
    assert "eine Warteliste gibt es nicht" in body


@pytest.mark.asyncio
async def test_p7_restoring_a_finished_restore_sends_nothing_even_after_the_bell_was_cleared(flow):
    w = await application_world(flow, teams=1)
    await submitted(flow, w, w["teams"][0])
    ok(await cancel(flow, w))
    ok(await restore(flow, w))
    captain = w["teams"][0]["captain"]
    assert len(await restored_notes(flow, captain)) == 1
    await flow.db.notifications.delete_many({"user_id": captain["id"], "meta.reason": "league_season_restored"})
    mails = await flow.db.mail_jobs.count_documents({})

    answer = ok(await restore(flow, w))

    assert answer["already"] is True and answer["notified"] == 0 and answer["message"] == league_season_cancel.ALREADY_RESTORED
    assert await restored_notes(flow, captain) == [] and await flow.db.mail_jobs.count_documents({}) == mails
