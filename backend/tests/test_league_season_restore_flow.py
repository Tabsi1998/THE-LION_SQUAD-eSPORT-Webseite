"""Absage zurücknehmen (#2745, Entscheidung Nr. 310; docs/LIGA.md „Absage zurücknehmen“) - über die echten Routen.

Absagen und Zurücknehmen ergibt denselben Stand wie vorher: Season, Staffeln, Anträge, Staffel-Anmeldungen und Vorgänger. Von Hand
Abgelehntes bleibt abgelehnt, ein zweiter oder gleichzeitiger Klick ändert nichts doppelt, die Nachricht geht genau einmal an die richtigen
Personen, ohne Recht oder Zwei-Faktor gibt es 403, und danach gehen Termine und Staffelstart wieder. Nur erfundene Namen.
"""
import asyncio
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from league_application_world import application_world, decide, submitted  # noqa: E402
from league_rules_world import ADMIN_LEAGUES  # noqa: E402
from league_solo_world import solo_application_world, submitted_person  # noqa: E402
from league_start_world import build as start_build, ok, start  # noqa: E402
from models import now_utc  # noqa: E402
from services import league_season_cancel  # noqa: E402
from services.league_service import SEASON_CANCELLED  # noqa: E402

CANCEL_REASON = "Zu wenige Anmeldungen für einen Spielplan"
RESTORE_REASON = "Neuer Anlauf mit späterem Termin"
APPLICATION_FIELDS = ("status", "active_key", "decided_by", "decided_at", "decision_reason", "auto_accepted", "auto_problem", "assignment",
                      "carry_over")


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def season_url(world: dict, season_id: str | None = None) -> str:
    return f"{ADMIN_LEAGUES}/seasons/{season_id or world['season']['id']}"


async def cancel(flow, world: dict, *, season_id: str | None = None):
    flow.act_as(world["lead"])
    return await flow.post(f"{season_url(world, season_id)}/cancel", json={"reason": CANCEL_REASON})


async def restore(flow, world: dict, *, reason: str = RESTORE_REASON, actor: dict | None = None, season_id: str | None = None):
    flow.act_as(actor or world["lead"])
    return await flow.post(f"{season_url(world, season_id)}/restore", json={"reason": reason})


async def restored_notes(flow, user: dict) -> list[dict]:
    return await flow.db.notifications.find({"user_id": user["id"], "meta.reason": "league_season_restored"}, {"_id": 0}).to_list(None)


async def holder(flow, league_id: str, capabilities: list[str], **extra) -> dict:
    user = await flow.add_user(name=f"Zuständig {new_id()[:6]}")
    user.update(extra)
    await flow.db.league_staff.insert_one({"id": new_id(), "league_id": league_id, "user_id": user["id"], "capabilities": capabilities,
                                           "created_at": "2026-11-01T00:00:00+00:00"})
    return user


async def mixed_world(flow) -> dict:
    """Fünf Co-Teams: A eingereicht, B in Prüfung, C angenommen und zugeteilt, D Warteliste, E von Hand abgelehnt (vor der Absage)."""
    w = await application_world(flow, teams=5, application_waitlist=True)
    a, b, c, d, e = [await submitted(flow, w, side) for side in w["teams"]]
    ok(await decide(flow, w, b, "review"))
    ok(await decide(flow, w, c, "accept", tournament_id=w["tid"]))
    ok(await decide(flow, w, d, "waitlist"))
    ok(await decide(flow, w, e, "reject", reason="Kader passt nicht zur Season"))
    w["apps"] = [a, b, c, d, e]
    return w


async def state(flow, season_id: str) -> dict:
    """Was „wie vorher“ heißt: Season-Stand und Vorgänger, je Staffel der Stand, je Antrag die Felder der Entscheidung, die Staffel-Anmeldungen ganz."""
    season = await flow.db.league_seasons.find_one({"id": season_id}, {"_id": 0})
    staffeln = await flow.db.tournaments.find({"league_context.season_id": season_id}, {"_id": 0, "id": 1, "status": 1}).to_list(None)
    applications = await flow.db.league_applications.find({"season_id": season_id}, {"_id": 0}).to_list(None)
    ids = [row["id"] for row in staffeln]
    registrations = await flow.db.tournament_registrations.find({"tournament_id": {"$in": ids}}, {"_id": 0}).sort("id", 1).to_list(None)
    return {
        "season": {"status": season.get("status"), "predecessor_id": season.get("predecessor_id"),
                   "cancel": {key: season.get(key) for key in ("cancel_reason", "cancelled_at", "cancelled_by", "status_before_cancel",
                                                               "cancelled_predecessor_id")}},
        "staffeln": {row["id"]: row["status"] for row in staffeln},
        "applications": {row["id"]: {key: row.get(key) for key in APPLICATION_FIELDS} for row in applications},
        "registrations": registrations,
    }


# ---------------------------------------------------------------- Vorschau

@pytest.mark.asyncio
async def test_the_plan_lists_what_comes_back(flow):
    w = await mixed_world(flow)
    before = await state(flow, w["season"]["id"])
    ok(await cancel(flow, w))
    flow.act_as(w["lead"])

    plan = ok(await flow.get(f"{season_url(w)}/restore-plan"))

    assert plan["can_restore"] is True and plan["problems"] == [] and plan["cancelled"] is True
    assert plan["status"] == before["season"]["status"] and plan["cancel_reason"] == CANCEL_REASON
    assert plan["staffeln"] == [{"id": w["tid"], "name": "Staffel A", "status": before["staffeln"][w["tid"]], "guessed": False}]
    assert plan["applications"] == 4 and plan["applications_by_status"] == {"submitted": 1, "in_review": 1, "waitlist": 1, "accepted": 1}
    assert plan["kept_rejected"] == 1, "von Hand abgelehnt bleibt abgelehnt"
    assert plan["teams"] == 4 and plan["people"] == 8
    assert plan["hints"] == [] and plan["predecessor"] is None
    assert plan["dates"] and isinstance(plan["dates_set"], bool)
    assert (await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0}))["status"] == "cancelled", "die Vorschau liest nur"


@pytest.mark.asyncio
async def test_a_season_that_is_not_cancelled_cannot_be_restored(flow):
    w = await application_world(flow, teams=1)
    flow.act_as(w["lead"])

    plan = ok(await flow.get(f"{season_url(w)}/restore-plan"))
    refused = await restore(flow, w)

    assert plan["can_restore"] is False and plan["problems"] == [league_season_cancel.NOT_CANCELLED]
    assert refused.status_code == 409 and refused.json()["detail"] == league_season_cancel.NOT_CANCELLED
    assert await flow.db.audit_logs.count_documents({"action": "league.season.restore"}) == 0


@pytest.mark.asyncio
async def test_a_season_finished_before_the_cancel_cannot_be_restored(flow):
    w = await application_world(flow, teams=1)
    ok(await cancel(flow, w))
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {"status_before_cancel": "completed"}})

    refused = await restore(flow, w)

    assert refused.status_code == 409 and refused.json()["detail"] == league_season_cancel.RESTORE_FINISHED
    assert (await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0}))["status"] == "cancelled"


@pytest.mark.asyncio
async def test_the_reason_needs_five_characters(flow):
    w = await application_world(flow, teams=1)
    ok(await cancel(flow, w))

    short = await restore(flow, w, reason=" ja ")

    assert short.status_code == 422 and short.json()["detail"] == league_season_cancel.REASON_SHORT
    assert (await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0}))["status"] == "cancelled"


# ---------------------------------------------------------------- Zurücknehmen: alles wie vorher

@pytest.mark.asyncio
async def test_cancel_then_restore_gives_the_state_from_before(flow):
    w = await mixed_world(flow)
    before = await state(flow, w["season"]["id"])
    ok(await cancel(flow, w))
    cancelled = await state(flow, w["season"]["id"])
    assert cancelled["season"]["status"] == "cancelled" and set(cancelled["staffeln"].values()) == {"cancelled"}
    assert cancelled["registrations"] == before["registrations"], "das Absagen ändert die Staffel-Anmeldungen nicht"

    answer = ok(await restore(flow, w))

    after = await state(flow, w["season"]["id"])
    assert answer["already"] is False and answer["applications"] == 4 and answer["staffeln"] == 1 and answer["hints"] == []
    assert after == before
    season = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})
    entry = season["cancel_history"][-1]
    assert len(season["cancel_history"]) == 1
    assert entry["cancel_reason"] == CANCEL_REASON and entry["restore_reason"] == RESTORE_REASON
    assert entry["cancelled_by"] == w["lead"]["id"] and entry["restored_by"] == w["lead"]["id"] and entry["restored_at"]
    assert entry["status_before_cancel"] == before["season"]["status"]
    # Jeder zurückgeholte Antrag trägt einen neuen Schritt in der Historie; der von Hand abgelehnte bleibt unberührt.
    rows = {row["id"]: row for row in await flow.db.league_applications.find({"season_id": w["season"]["id"]}, {"_id": 0}).to_list(None)}
    for application in w["apps"][:4]:
        row = rows[application["id"]]
        assert row["history"][-1]["season_restored"] is True and row["history"][-1]["reason"] == RESTORE_REASON
        assert row["history"][-2]["season_cancelled"] is True
        assert "season_cancelled" not in row and "before_cancel" not in row
    hand = rows[w["apps"][4]["id"]]
    assert hand["status"] == "rejected" and hand["decision_reason"] == "Kader passt nicht zur Season"
    assert not any(step.get("season_restored") for step in hand["history"])
    staffel = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    assert "cancelled_with_season" not in staffel and "status_before_cancel" not in staffel
    audit = await flow.db.audit_logs.find_one({"action": "league.season.restore"}, {"_id": 0})
    assert audit["actor_id"] == w["lead"]["id"] and audit["data"]["reason"] == RESTORE_REASON
    assert sorted(audit["data"]["applications"]) == sorted(row["id"] for row in w["apps"][:4]) and audit["data"]["staffeln"] == [w["tid"]]
    assert await flow.db.audit_logs.count_documents({"action": "league.application.restore", "data.via": "season_restore"}) == 4
    assert await flow.db.audit_logs.count_documents({"action": "tournament.status.change", "data.via": "season_restore"}) == 1


@pytest.mark.asyncio
async def test_the_desk_log_names_cancel_and_restore(flow):
    from services.league_desk import log_label

    w = await application_world(flow, teams=1)
    ok(await cancel(flow, w))
    ok(await restore(flow, w))
    flow.act_as(w["lead"])

    log = ok(await flow.get(f"{season_url(w)}/desk/log"))

    labels = [row["label"] for row in log["items"]]
    assert log_label("league.season.cancel") == "Season · abgesagt"
    assert log_label("league.season.restore") == "Season · Absage zurückgenommen"
    assert log_label("league.application.restore") == "Anmeldung · Absage zurückgenommen"
    assert "Season · Absage zurückgenommen" in labels, labels


@pytest.mark.asyncio
async def test_the_public_page_shows_the_season_open_again(flow):
    from league_application_world import base_url

    w = await application_world(flow, teams=1)
    ok(await cancel(flow, w))
    ok(await restore(flow, w))
    flow.act_as(None)

    view = ok(await flow.get(base_url(w)))

    assert view["season"]["status"] == "draft" and view["season"]["cancel_reason"] is None and view["season"]["cancelled_at"] is None
    assert view["application"]["state"] == "open" and "cancelled" not in view["application"]
    assert "cancel_history" not in view["season"]


@pytest.mark.asyncio
async def test_an_old_cancel_without_stored_state_comes_back_from_the_log(flow):
    """Season 1 wurde vor #2745 abgesagt: Ohne ``before_cancel`` und ``status_before_cancel`` an Antrag und Staffel liest das
    Zurücknehmen den Stand aus Protokoll und Historie. Fehlt er auch dort, kommt die Staffel als Entwurf zurück - mit Hinweis."""
    w = await mixed_world(flow)
    before = await state(flow, w["season"]["id"])
    ok(await cancel(flow, w))
    await flow.db.league_applications.update_many({"season_id": w["season"]["id"]}, {"$unset": {"before_cancel": ""}})
    await flow.db.tournaments.update_many({"league_context.season_id": w["season"]["id"]}, {"$unset": {"status_before_cancel": ""}})

    ok(await restore(flow, w))

    after = await state(flow, w["season"]["id"])
    assert after["season"] == before["season"] and after["staffeln"] == before["staffeln"]
    for app_id, fields in before["applications"].items():
        assert after["applications"][app_id]["status"] == fields["status"] and after["applications"][app_id]["active_key"] == fields["active_key"]
        assert after["applications"][app_id]["assignment"] == fields["assignment"]


@pytest.mark.asyncio
async def test_a_staffel_without_any_stored_state_comes_back_as_draft_with_a_hint(flow):
    w = await application_world(flow, teams=1)
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$set": {"status": "registration_open"}})
    ok(await cancel(flow, w))
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$unset": {"status_before_cancel": ""}})
    await flow.db.audit_logs.delete_many({"action": "tournament.status.change", "target_id": w["tid"]})
    flow.act_as(w["lead"])

    plan = ok(await flow.get(f"{season_url(w)}/restore-plan"))
    answer = ok(await restore(flow, w))

    hint = league_season_cancel.STAFFEL_GUESSED.format(name="Staffel A")
    assert plan["staffeln"][0]["status"] == "draft" and plan["staffeln"][0]["guessed"] is True and hint in plan["hints"]
    assert hint in answer["hints"]
    assert (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["status"] == "draft"


@pytest.mark.asyncio
async def test_a_staffel_cancelled_on_its_own_stays_cancelled(flow):
    w = await application_world(flow, teams=1, staffeln=2)
    await flow.db.tournaments.update_one({"id": w["tids"][1]}, {"$set": {"status": "cancelled"}})
    ok(await cancel(flow, w))

    ok(await restore(flow, w))

    assert (await flow.db.tournaments.find_one({"id": w["tids"][0]}, {"_id": 0}))["status"] != "cancelled"
    assert (await flow.db.tournaments.find_one({"id": w["tids"][1]}, {"_id": 0}))["status"] == "cancelled"


# ---------------------------------------------------------------- Doppelt und gleichzeitig

@pytest.mark.asyncio
async def test_restoring_twice_changes_nothing_and_tells_nobody_again(flow):
    w = await mixed_world(flow)
    ok(await cancel(flow, w))
    ok(await restore(flow, w))
    after_first = await state(flow, w["season"]["id"])
    notes_before = await flow.db.notifications.count_documents({})
    mails_before = await flow.db.mail_jobs.count_documents({})
    histories = {row["id"]: len(row["history"]) for row in await flow.db.league_applications.find({"season_id": w["season"]["id"]}).to_list(None)}

    again = ok(await restore(flow, w, reason="Noch ein anderer Grund"))

    assert again["already"] is True and again["applications"] == 0 and again["staffeln"] == 0
    assert await state(flow, w["season"]["id"]) == after_first
    assert await flow.db.notifications.count_documents({}) == notes_before
    assert await flow.db.mail_jobs.count_documents({}) == mails_before
    assert {row["id"]: len(row["history"]) for row in await flow.db.league_applications.find({"season_id": w["season"]["id"]}).to_list(None)} == histories
    season = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})
    assert len(season["cancel_history"]) == 1 and season["cancel_history"][0]["restore_reason"] == RESTORE_REASON
    assert await flow.db.audit_logs.count_documents({"action": "league.season.restore"}) == 1


@pytest.mark.asyncio
async def test_two_leads_restoring_at_once_give_one_restore(flow):
    w = await mixed_world(flow)
    ok(await cancel(flow, w))
    second = await holder(flow, w["league"]["id"], ["manage"])
    league = await flow.db.leagues.find_one({"id": w["league"]["id"]}, {"_id": 0})
    season = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})

    first, other = await asyncio.gather(league_season_cancel.restore(flow.db, league, season, RESTORE_REASON, w["lead"]),
                                        league_season_cancel.restore(flow.db, league, season, "Zweite Leitung nimmt zurück", second))

    assert sorted([first["already"], other["already"]]) == [False, True]
    assert await flow.db.audit_logs.count_documents({"action": "league.season.restore"}) == 1
    stored = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})
    assert len(stored["cancel_history"]) == 1
    for application in w["apps"][:4]:
        row = await flow.db.league_applications.find_one({"id": application["id"]}, {"_id": 0})
        assert sum(1 for step in row["history"] if step.get("season_restored")) == 1
    captain = w["teams"][0]["captain"]
    assert len(await restored_notes(flow, captain)) == 1


@pytest.mark.asyncio
async def test_a_restore_that_broke_off_midway_is_finished_by_the_second_click(flow, monkeypatch):
    """Bricht das Zurücknehmen nach der Season ab, holt ein zweiter Klick Staffeln, Anträge und Nachrichten nach - ohne zweites Protokoll."""
    w = await mixed_world(flow)
    ok(await cancel(flow, w))
    original = league_season_cancel._restore_applications

    async def broken(*args, **kwargs):
        raise RuntimeError("Abbruch mitten im Zurücknehmen")

    monkeypatch.setattr(league_season_cancel, "_restore_applications", broken)
    league = await flow.db.leagues.find_one({"id": w["league"]["id"]}, {"_id": 0})
    season = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})
    with pytest.raises(RuntimeError):
        await league_season_cancel.restore(flow.db, league, season, RESTORE_REASON, w["lead"])
    monkeypatch.setattr(league_season_cancel, "_restore_applications", original)
    assert await flow.db.league_applications.count_documents({"season_id": w["season"]["id"], "season_cancelled": True}) == 4

    again = ok(await restore(flow, w))

    assert again["already"] is True and again["applications"] == 4
    assert await flow.db.league_applications.count_documents({"season_id": w["season"]["id"], "season_cancelled": True}) == 0
    assert len(await restored_notes(flow, w["teams"][0]["captain"])) == 1


# ---------------------------------------------------------------- Nachricht

@pytest.mark.asyncio
async def test_the_message_goes_to_the_right_people_exactly_once(flow):
    w = await mixed_world(flow)
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {
        "start_date": (now_utc() - timedelta(days=2)).isoformat(), "application_opens_at": (now_utc() - timedelta(days=9)).isoformat(),
        "application_closes_at": (now_utc() - timedelta(days=3)).isoformat()}})
    ok(await cancel(flow, w))
    mails_before = {side["captain"]["id"]: await flow.db.mail_jobs.count_documents({"to": side["captain"]["email"]}) for side in w["teams"]}

    ok(await restore(flow, w))

    for side in w["teams"][:4]:
        for person in (side["captain"], side["vice"]):
            got = await restored_notes(flow, person)
            assert len(got) == 1, person["username"]
            body = got[0]["body"]
            assert got[0]["title"] == "Season findet doch statt" and got[0]["kind"] == "tournament_registration"
            assert "findet doch statt" in body and RESTORE_REASON in body and side["squad"]["name"] in body
            assert league_season_cancel.DATES_FOLLOW in body, "alte Termine liegen in der Vergangenheit"
        assert await flow.db.mail_jobs.count_documents({"to": side["captain"]["email"]}) == mails_before[side["captain"]["id"]] + 1
        # Nur Captain und Vertreter - weder die Hauptteam-Leitung noch der restliche Kader.
        assert await restored_notes(flow, side["lead"]) == [] and await restored_notes(flow, side["member"]) == []
    hand = w["teams"][4]
    assert await restored_notes(flow, hand["captain"]) == [] and await restored_notes(flow, hand["vice"]) == []
    assert await flow.db.notifications.count_documents({"meta.reason": "league_season_restored"}) == 8


@pytest.mark.asyncio
async def test_the_message_names_the_dates_once_they_lie_ahead(flow):
    w = await application_world(flow, teams=1)
    await submitted(flow, w, w["teams"][0])
    ok(await cancel(flow, w))
    start_day = now_utc() + timedelta(days=30)
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {
        "start_date": start_day.isoformat(), "application_opens_at": (now_utc() + timedelta(days=2)).isoformat(),
        "application_closes_at": (now_utc() + timedelta(days=20)).isoformat()}})

    ok(await restore(flow, w))

    body = (await restored_notes(flow, w["teams"][0]["captain"]))[0]["body"]
    assert "Anmeldung: " in body and "Start: " in body and league_season_cancel.DATES_FOLLOW not in body


@pytest.mark.asyncio
async def test_new_dates_set_on_the_cancelled_season_are_in_the_message(flow):
    """Wer die neuen Termine gleich mitteilen will, setzt sie vor dem Zurücknehmen - das geht auch an der abgesagten Season."""
    w = await application_world(flow, teams=1)
    await submitted(flow, w, w["teams"][0])
    ok(await cancel(flow, w))
    flow.act_as(w["lead"])
    new_start = (now_utc() + timedelta(days=40)).date().isoformat() + "T00:00:00"
    ok(await flow.patch(season_url(w), json={"start_date": new_start}))
    flow.act_as(w["lead"])
    plan = ok(await flow.get(f"{season_url(w)}/restore-plan"))
    assert plan["dates_set"] is True and "Start: " in plan["dates"]

    ok(await restore(flow, w))

    body = (await restored_notes(flow, w["teams"][0]["captain"]))[0]["body"]
    assert plan["dates"] in body


@pytest.mark.asyncio
async def test_a_solo_season_restores_the_same_way_and_tells_each_player_once(flow):
    w = await solo_application_world(flow, players=2)
    a, b = w["players"]
    first = await submitted_person(flow, w, a)
    second = await submitted_person(flow, w, b)
    ok(await decide(flow, w, second, "accept", tournament_id=w["tid"]))
    before = await state(flow, w["season"]["id"])
    ok(await cancel(flow, w))

    ok(await restore(flow, w))

    assert await state(flow, w["season"]["id"]) == before
    for player in (a, b):
        got = await restored_notes(flow, player)
        assert len(got) == 1 and "Deine Anmeldung gilt wieder" in got[0]["body"]
    assert first


@pytest.mark.asyncio
async def test_cancelling_again_after_a_restore_tells_everyone_again(flow):
    """Eine zweite Absage nach dem Zurücknehmen ist eine neue Nachricht - der Schlüssel der ersten hält sie nicht auf."""
    w = await application_world(flow, teams=1)
    await submitted(flow, w, w["teams"][0])
    captain = w["teams"][0]["captain"]
    ok(await cancel(flow, w))
    ok(await restore(flow, w))

    ok(await cancel(flow, w))
    cancelled = await flow.db.notifications.find({"user_id": captain["id"], "meta.reason": "league_season_cancelled"}, {"_id": 0}).to_list(None)
    assert len(cancelled) == 2
    assert (await flow.db.league_applications.find_one({"season_id": w["season"]["id"]}, {"_id": 0}))["status"] == "rejected"

    second = ok(await restore(flow, w))

    assert second["already"] is False and second["applications"] == 1
    assert len(await restored_notes(flow, captain)) == 2
    season = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})
    assert len(season["cancel_history"]) == 2 and season["status"] == "draft"


# ---------------------------------------------------------------- Rechte

@pytest.mark.asyncio
async def test_only_manage_with_two_factor_restores(flow):
    w = await application_world(flow, teams=1)
    ok(await cancel(flow, w))
    season_only = await holder(flow, w["league"]["id"], ["season", "applications", "roster", "matches", "results", "rules"])
    nobody = await flow.add_user(name="Ohne Ligarecht")
    unconfirmed = await holder(flow, w["league"]["id"], ["manage"], auth_mfa_verified=False)
    area = await flow.add_user(name="Bereich ohne Zwei-Faktor")
    area.update(areas=["leagues"], auth_mfa_verified=False)

    for person in (season_only, nobody, unconfirmed, area):
        flow.act_as(person)
        plan = await flow.get(f"{season_url(w)}/restore-plan")
        refused = await restore(flow, w, actor=person)
        assert plan.status_code == 403 and refused.status_code == 403, person["username"]
    assert "Zwei-Faktor" in refused.json()["detail"]
    assert (await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0}))["status"] == "cancelled"
    manager = await holder(flow, w["league"]["id"], ["manage"])
    assert ok(await restore(flow, w, actor=manager))["season"]["status"] != "cancelled"


# ---------------------------------------------------------------- Danach geht alles wieder

@pytest.mark.asyncio
async def test_after_the_restore_dates_change_and_the_staffel_starts(flow):
    w = await start_build(flow, 4)
    ok(await cancel(flow, w))
    flow.act_as(w["lead"])
    refused = await start(flow, w)
    assert refused.status_code == 409

    ok(await restore(flow, w))

    # Termine: Start in die Vergangenheit - die Prüfung erinnert an neue Termine; ein neuer Start nimmt die Erinnerung weg.
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {"start_date": (now_utc() - timedelta(days=1)).isoformat()}})
    flow.act_as(w["lead"])
    readiness = ok(await flow.get(f"{season_url(w)}/readiness"))
    assert [row for row in readiness["warnings"] if row["code"] == "restored_dates"]
    new_start = (now_utc() + timedelta(days=9)).date().isoformat() + "T00:00:00"
    ok(await flow.patch(season_url(w), json={"start_date": new_start}))
    readiness = ok(await flow.get(f"{season_url(w)}/readiness"))
    assert not [row for row in readiness["warnings"] if row["code"] == "restored_dates"]
    # Neue Liga N und Staffel anlegen geht wieder.
    ok(await flow.post(f"{season_url(w)}/divisions", json={}))
    # Die Staffel startet - und mit ihr läuft die Season.
    ok(await start(flow, w))
    assert (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["status"] == "live"
    assert (await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0}))["status"] == "active"


@pytest.mark.asyncio
async def test_after_the_restore_the_window_and_decisions_work_again(flow):
    w = await application_world(flow, teams=2)
    first = await submitted(flow, w, w["teams"][0])
    ok(await cancel(flow, w))

    ok(await restore(flow, w))

    flow.act_as(w["lead"])
    extended = await flow.post(f"{season_url(w)}/application-extension", json={"until": "2030-01-01T00:00:00+00:00", "reason": "Noch eine Woche"})
    assert extended.status_code != 409 or extended.json()["detail"] != SEASON_CANCELLED, extended.text
    accepted = ok(await decide(flow, w, first, "accept", tournament_id=w["tid"]))
    assert accepted["status"] == "accepted"
    later = await submitted(flow, w, w["teams"][1])
    assert later["status"] == "submitted"


# ---------------------------------------------------------------- Vorgänger und Startrechte

async def rights_world(flow) -> tuple[dict, dict]:
    from test_league_start_rights_flow import build as rights_build, ready

    world = await rights_build(flow, levels=2)
    season, _rows = await ready(flow, world)
    return world, season


@pytest.mark.asyncio
async def test_the_predecessor_comes_back_when_nobody_took_it(flow):
    from test_league_start_rights_flow import carried

    world, second = await rights_world(flow)
    before = {key: {field: row.get(field) for field in APPLICATION_FIELDS} for key, row in (await carried(flow, second["id"])).items()}
    ok(await cancel(flow, world, season_id=second["id"]))

    answer = ok(await restore(flow, world, season_id=second["id"]))

    stored = await flow.db.league_seasons.find_one({"id": second["id"]}, {"_id": 0})
    assert stored["predecessor_id"] == world["season"]["id"] and "cancelled_predecessor_id" not in stored
    assert stored["cancel_history"][-1]["predecessor_restored"] is True and answer["hints"] == []
    after = {key: {field: row.get(field) for field in APPLICATION_FIELDS} for key, row in (await carried(flow, second["id"])).items()}
    assert after == before, "Startrechte und übernommene Anmeldungen wie vor der Absage"
    flow.act_as(world["lead"])
    preview = ok(await flow.get(f"{ADMIN_LEAGUES}/seasons/{world['season']['id']}/successor"))
    assert preview["can_create"] is False and preview["successor"]["id"] == second["id"]


@pytest.mark.asyncio
async def test_a_predecessor_taken_meanwhile_stays_free_with_a_clear_hint(flow):
    from test_league_start_rights_flow import successor

    world, second = await rights_world(flow)
    ok(await cancel(flow, world, season_id=second["id"]))
    third = await successor(flow, world)
    flow.act_as(world["lead"])

    plan = ok(await flow.get(f"{ADMIN_LEAGUES}/seasons/{second['id']}/restore-plan"))
    answer = ok(await restore(flow, world, season_id=second["id"]))

    hint = league_season_cancel.PREDECESSOR_TAKEN.format(name=world["season"]["name"], other=third["name"])
    assert plan["can_restore"] is True and plan["predecessor"]["restored"] is False and plan["predecessor"]["taken_by"]["id"] == third["id"]
    assert hint in plan["hints"] and hint in answer["hints"]
    stored = await flow.db.league_seasons.find_one({"id": second["id"]}, {"_id": 0})
    assert stored["status"] != "cancelled" and "predecessor_id" not in stored and "cancelled_predecessor_id" not in stored
    assert stored["cancel_history"][-1]["predecessor_restored"] is False
    assert stored["cancel_history"][-1]["predecessor_taken_by"] == third["id"]
    assert (await flow.db.league_seasons.find_one({"id": third["id"]}, {"_id": 0}))["predecessor_id"] == world["season"]["id"]
    # Nichts geht kaputt: beide Seasons lassen sich öffnen, die übernommenen Anmeldungen der zweiten sind wieder offen.
    ok(await flow.get(f"{ADMIN_LEAGUES}/seasons/{second['id']}"))
    ok(await flow.get(f"{ADMIN_LEAGUES}/seasons/{third['id']}"))
    assert await flow.db.league_applications.count_documents({"season_id": second["id"], "status": "rejected", "season_cancelled": True}) == 0


# ---------------------------------------------------------------- Discord

CHANNEL = "100000000000000042"


async def discord_ready(flow, monkeypatch) -> list[dict]:
    from services import discord_runtime

    sent = []

    async def send_embed(channel_id, embed, buttons=None, **kwargs):
        sent.append({"channel_id": channel_id, "embed": embed})
        return {"ok": True, "message_id": "900000000000000001", "channel_id": channel_id}

    monkeypatch.setattr(discord_runtime.bot, "send_embed", send_embed)
    await flow.db.settings.update_one({"id": "discord"}, {"$set": {"enabled": True, "bot_enabled": True, "channels": {"events": CHANNEL}}},
                                      upsert=True)
    return sent


def switched_on() -> dict:
    from services import league_discord

    return {league_discord.FIELD: {**league_discord.DEFAULTS, "season_end": True, "channel_id": CHANNEL}}


@pytest.mark.asyncio
async def test_discord_hears_the_restore_once_after_the_cancel(flow, monkeypatch):
    from services import league_discord

    sent = await discord_ready(flow, monkeypatch)
    w = await application_world(flow, teams=1)
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": switched_on()})
    ok(await cancel(flow, w))
    assert await league_discord.sweep(flow.db) == {"matchday": 0, "season_end": 1}

    ok(await restore(flow, w))

    assert await league_discord.sweep(flow.db) == {"matchday": 0, "season_end": 1}
    assert await league_discord.sweep(flow.db) == {"matchday": 0, "season_end": 0}, "nie doppelt"
    assert len(sent) == 2 and sent[1]["channel_id"] == CHANNEL
    assert sent[1]["embed"]["title"].startswith("Season findet doch statt") and RESTORE_REASON in sent[1]["embed"]["description"]


@pytest.mark.asyncio
async def test_discord_says_nothing_about_a_restore_when_it_never_heard_the_cancel(flow, monkeypatch):
    from services import league_discord

    sent = await discord_ready(flow, monkeypatch)
    w = await application_world(flow, teams=1)
    ok(await cancel(flow, w))
    assert await league_discord.sweep(flow.db) == {"matchday": 0, "season_end": 0}, "ohne Schalter nichts"

    ok(await restore(flow, w))
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": switched_on()})

    assert await league_discord.sweep(flow.db) == {"matchday": 0, "season_end": 0}
    assert sent == []
