"""Absage einer einzelnen Staffel zurücknehmen (#2766, wie Entscheidung Nr. 310) - über die echten Routen.

Eine einzeln abgesagte Staffel kommt auf ihren Stand von vorher - auch eine aus Season 1, abgesagt mit altem Code ohne Schnappschuss
(der Stand kommt dann aus dem Protokoll). Von Hand Herausgenommenes bleibt draußen, nichts wird überbucht, ein Doppelklick ändert nichts
doppelt, ein Abbruch lässt sich fortsetzen, Spiele und Ergebnisse bleiben. Ist die Season abgesagt, kommt zuerst die Season zurück. Nur
erfundene Namen.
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
from league_start_world import ADMIN, build, ok, start  # noqa: E402
from models import now_utc  # noqa: E402
from services import league_staffel_restore as staffel_restore  # noqa: E402
from services.date_text import as_utc  # noqa: E402

CANCEL_REASON = "Zu wenige Teams für diese Staffel"
RESTORE_REASON = "Zwei Teams sind nachgekommen"
CLOCK_FIELDS = ("paused_seconds", "pause_settled_for")


UNIQUE_KEYS = (
    ("tournaments", "id", {}), ("tournaments", "slug", {}), ("tournament_registrations", "id", {}),
    ("tournament_registrations", "identity_key", {"sparse": True}), ("tournament_registrations", "league_squad_key", {"sparse": True}),
    ("matches_v2", "id", {}), ("match_schedule_proposals", "id", {}), ("competition_sanctions", "id", {}), ("audit_logs", "id", {}),
    ("league_seasons", "id", {}), ("league_applications", "id", {}), ("league_applications", "active_key", {"sparse": True}),
    ("notifications", "id", {}), ("league_staff", "id", {}), ("league_staff", [("league_id", 1), ("user_id", 1)], {}),
)


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    if not instance.real_mongo:
        # Die eindeutigen Schlüssel aus ``database.init_indexes``, die diese Abläufe berühren - mongomock prüft sie nur, wenn es sie
        # kennt. Gegen echtes MongoDB (CI, ``FLOW_MONGO_URL``) legt ``init_indexes`` sie selbst an.
        for collection, key, options in UNIQUE_KEYS:
            await instance.db[collection].create_index(key, unique=True, **options)
    try:
        yield instance
    finally:
        await shutdown()


def staffel_url(world: dict) -> str:
    return f"{ADMIN}/staffeln/{world['tid']}"


async def cancel_staffel(flow, world: dict, reason: str | None = CANCEL_REASON):
    flow.act_as(world["lead"])
    body = {"status": "cancelled", **({"reason": reason} if reason else {})}
    return ok(await flow.post(f"/api/tournaments/{world['tid']}/status", json=body))


async def old_cancel(flow, world: dict, *, log: bool = True, at: str | None = None) -> None:
    """Wie „Staffel absagen“ vor #2766 (auch in Season 1): nur der Stand, eine laufende Pause fällt weg, dazu derselbe Protokolleintrag
    wie damals (``_audit_tournament_action``) - kein ``staffel_cancel``."""
    row = await flow.db.tournaments.find_one({"id": world["tid"]}, {"_id": 0})
    stamp = at or now_utc().isoformat()
    await flow.db.tournaments.update_one({"id": world["tid"]}, {"$set": {"status": "cancelled", "updated_at": stamp},
                                                                "$unset": {"paused_at": "", "paused_until": ""}})
    if log:
        await flow.db.audit_logs.insert_one({"id": new_id(), "action": "tournament.status.change", "target_id": world["tid"],
                                             "actor_id": world["lead"]["id"], "created_at": stamp,
                                             "data": {"previous_status": row["status"], "status": "cancelled", "forced": False,
                                                      "planning_errors": 0, "planning_warnings": 0}})


async def restore(flow, world: dict, *, reason: str = RESTORE_REASON, actor: dict | None = None):
    flow.act_as(actor or world["lead"])
    return await flow.post(f"{staffel_url(world)}/restore", json={"reason": reason})


async def plan(flow, world: dict, actor: dict | None = None):
    flow.act_as(actor or world["lead"])
    return await flow.get(f"{staffel_url(world)}/restore-plan")


async def restored_notes(flow, user_id: str) -> list[dict]:
    return await flow.db.notifications.find({"user_id": user_id, "meta.reason": "league_staffel_restored"}, {"_id": 0}).to_list(None)


async def told_people(flow) -> set[str]:
    return {row["user_id"] for row in await flow.db.notifications.find({"meta.reason": "league_staffel_restored"}, {"_id": 0}).to_list(None)}


async def players(flow, world: dict, statuses=("approved",)) -> set[str]:
    from services.match_audience import player_user_ids

    rows = await flow.db.tournament_registrations.find({"tournament_id": world["tid"], "status": {"$in": list(statuses)}}, {"_id": 0}).to_list(None)
    return await player_user_ids(flow.db, rows)


async def state(flow, tid: str) -> dict:
    """Was „wie vorher“ heißt: Stand, alle Anmeldungen und alle Spiele (ohne die Uhr der Pause), dazu die Anträge der Season."""
    staffel = await flow.db.tournaments.find_one({"id": tid}, {"_id": 0})
    registrations = await flow.db.tournament_registrations.find({"tournament_id": tid}, {"_id": 0}).sort("id", 1).to_list(None)
    matches = await flow.db.matches_v2.find({"tournament_id": tid}, {"_id": 0}).sort("id", 1).to_list(None)
    applications = await flow.db.league_applications.find({"season_id": staffel["league_context"]["season_id"]}, {"_id": 0}).sort("id", 1).to_list(None)
    return {"status": staffel["status"], "registrations": registrations,
            "matches": [{key: value for key, value in row.items() if key not in CLOCK_FIELDS} for row in matches], "applications": applications}


async def holder(flow, league_id: str, capabilities: list[str], **extra) -> dict:
    user = await flow.add_user(name=f"Zuständig {new_id()[:6]}")
    user.update(extra)
    await flow.db.league_staff.insert_one({"id": new_id(), "league_id": league_id, "user_id": user["id"], "capabilities": capabilities,
                                           "created_at": "2026-11-01T00:00:00+00:00"})
    return user


async def docs(flow, world: dict) -> tuple[dict, dict, dict]:
    league = await flow.db.leagues.find_one({"id": world["league"]["id"]}, {"_id": 0})
    season = await flow.db.league_seasons.find_one({"id": world["season"]["id"]}, {"_id": 0})
    tournament = await flow.db.tournaments.find_one({"id": world["tid"]}, {"_id": 0})
    return league, season, tournament


async def running(flow, teams: int = 4, **season) -> dict:
    """Eine gestartete Staffel mit festem Spielplan und einem Ergebnis."""
    w = await build(flow, teams, **season)
    ok(await start(flow, w))
    match = await flow.db.matches_v2.find_one({"tournament_id": w["tid"], "is_preview": {"$ne": True}}, {"_id": 0})
    winner = match["slots"][0]["registration_id"]
    await flow.db.matches_v2.update_one({"id": match["id"]}, {"$set": {"status": "completed", "winner_registration_id": winner,
                                                                       "completed_at": now_utc().isoformat()}})
    w["match"] = match["id"]
    return w


# ---------------------------------------------------------------- Altdaten: Season 1, abgesagt ohne Schnappschuss

@pytest.mark.asyncio
async def test_an_old_cancel_before_the_start_comes_back_from_the_log(flow):
    """Wie in Season 1: Vor dem Start abgesagt, mit dem Protokolleintrag des alten Codes. Der Stand kommt aus dem Protokoll, alles andere
    hat das Absagen nie angefasst - es bleibt, wie es war. Die Nachricht geht an die Spieler aller damals zugeteilten Co-Teams."""
    w = await build(flow, 4)
    before = await state(flow, w["tid"])
    await old_cancel(flow, w)
    affected = await players(flow, w)

    preview = ok(await plan(flow, w))
    answer = ok(await restore(flow, w))

    assert preview["can_restore"] is True and preview["status"] == "draft" and preview["guessed"] is False and preview["hints"] == []
    assert preview["registrations"] == 4 and preview["people"] == len(affected)
    assert answer["already"] is False and answer["status"] == "draft"
    assert await state(flow, w["tid"]) == before
    assert await told_people(flow) == affected
    staffel = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    entry = staffel["staffel_cancel_history"][-1]
    assert entry["status_before"] == "draft" and entry["guessed"] is False and entry["restore_reason"] == RESTORE_REASON
    assert entry["cancelled_by"] == w["lead"]["id"] and entry["finished_at"] and "registration_ids" not in entry
    audit = await flow.db.audit_logs.find_one({"action": "league.staffel.restore"}, {"_id": 0})
    assert audit["target_id"] == w["tid"] and audit["data"]["status"] == "draft" and audit["data"]["reason"] == RESTORE_REASON
    assert audit["data"]["people"] == len(affected) and audit["data"]["registrations"] == 4
    assert await flow.db.audit_logs.count_documents({"action": "tournament.status.change", "data.via": "staffel_restore"}) == 1


@pytest.mark.asyncio
async def test_an_old_cancel_after_the_start_keeps_games_and_results(flow):
    w = await running(flow)
    before = await state(flow, w["tid"])
    await old_cancel(flow, w)

    ok(await restore(flow, w))

    after = await state(flow, w["tid"])
    assert after == before and after["status"] == "live"
    match = await flow.db.matches_v2.find_one({"id": w["match"]}, {"_id": 0})
    assert match["status"] == "completed" and match["winner_registration_id"]


@pytest.mark.asyncio
async def test_without_any_log_a_staffel_comes_back_as_draft_or_paused_with_a_hint(flow):
    """Nichts erfunden: Fehlt auch der Protokolleintrag, kommt eine Staffel ohne festen Spielplan vor den Start, eine mit festem Spielplan
    pausiert zurück - und Blatt und Antwort sagen es. Ohne Zeitpunkt der Absage hören alle, die jetzt in der Staffel stehen."""
    draft = await build(flow, 2)
    await old_cancel(flow, draft, log=False)
    preview = ok(await plan(flow, draft))
    assert preview["status"] == "draft" and preview["guessed"] is True
    assert staffel_restore.GUESSED_DRAFT in preview["hints"] and staffel_restore.NO_CUTOFF in preview["hints"]
    answer = ok(await restore(flow, draft))
    assert answer["status"] == "draft" and staffel_restore.GUESSED_DRAFT in answer["hints"]

    live = await running(flow)
    await old_cancel(flow, live, log=False)
    preview = ok(await plan(flow, live))
    assert preview["status"] == "paused" and staffel_restore.GUESSED_PAUSED in preview["hints"]
    ok(await restore(flow, live))
    staffel = await flow.db.tournaments.find_one({"id": live["tid"]}, {"_id": 0})
    assert staffel["status"] == "paused" and staffel["paused_at"]
    assert staffel["staffel_cancel_history"][-1]["guessed"] is True


@pytest.mark.asyncio
async def test_the_log_of_a_season_cancel_never_counts_for_a_single_restore(flow):
    """Nur die eigene Absage zählt: Ein Eintrag ``via: season_cancel`` (Season abgesagt und zurückgenommen) ist nicht der Stand davor."""
    w = await running(flow)
    await flow.db.audit_logs.insert_one({"id": new_id(), "action": "tournament.status.change", "target_id": w["tid"], "actor_id": None,
                                         "created_at": now_utc().isoformat(),
                                         "data": {"previous_status": "draft", "status": "cancelled", "via": "season_cancel"}})
    await old_cancel(flow, w, at="2026-01-01T00:00:00+00:00")

    preview = ok(await plan(flow, w))

    assert preview["status"] == "live" and preview["guessed"] is False


# ---------------------------------------------------------------- Neues Absagen hält den Stand fest

@pytest.mark.asyncio
async def test_a_new_cancel_keeps_a_snapshot_and_the_restore_uses_it(flow):
    w = await running(flow)
    before = await state(flow, w["tid"])
    ids = sorted(row["id"] for row in before["registrations"])

    cancel_staffel_answer = await cancel_staffel(flow, w)

    staffel = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    snap = staffel["staffel_cancel"]
    assert cancel_staffel_answer["ok"] is True and staffel["status"] == "cancelled"
    assert snap["status_before"] == "live" and snap["reason"] == CANCEL_REASON and snap["cancelled_by"] == w["lead"]["id"]
    assert snap["registration_ids"] == ids and snap["seats"] == 4 and snap["cancelled_at"]
    # Auch der Stand im Protokoll bleibt - er ist der Altweg, falls einmal der Schnappschuss fehlt.
    assert await flow.db.audit_logs.count_documents({"action": "tournament.status.change", "target_id": w["tid"], "data.status": "cancelled"}) == 1
    cancelled_people = {row["user_id"] for row in await flow.db.notifications.find({"kind": "tournament_cancelled"}, {"_id": 0}).to_list(None)}

    preview = ok(await plan(flow, w))
    ok(await restore(flow, w))

    assert preview["status"] == "live" and preview["guessed"] is False and preview["cancel_reason"] == CANCEL_REASON
    assert await state(flow, w["tid"]) == before
    assert await told_people(flow) == cancelled_people, "dieselben Personen wie bei der Absage"
    staffel = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    entry = staffel["staffel_cancel_history"][-1]
    assert "staffel_cancel" not in staffel and entry["registration_ids"] == ids and entry["cancel_reason"] == CANCEL_REASON
    assert sorted(entry["told_registrations"]) == ids


@pytest.mark.asyncio
async def test_a_paused_staffel_comes_back_paused_with_its_pause_until(flow):
    w = await running(flow)
    until = (now_utc().replace(microsecond=0) + timedelta(hours=10)).isoformat()
    flow.act_as(w["lead"])
    ok(await flow.post(f"/api/tournaments/{w['tid']}/status", json={"status": "paused", "paused_until": until}))
    await cancel_staffel(flow, w)

    ok(await restore(flow, w))

    staffel = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    assert staffel["status"] == "paused" and staffel["paused_at"]
    assert as_utc(staffel["paused_until"]) == as_utc(until)


# ---------------------------------------------------------------- Keine Überbuchung (netto)

@pytest.mark.asyncio
async def test_fewer_places_since_the_cancel_take_nobody_out(flow):
    """Es zählt die Belegung zur Absage: Wurde die Staffelgröße seither gesenkt, kommen trotzdem alle zurück, die damals dabei waren."""
    w = await build(flow, 4)
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$set": {"max_participants": 4}})
    before = await state(flow, w["tid"])
    await cancel_staffel(flow, w)
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$set": {"max_participants": 2}})

    preview = ok(await plan(flow, w))
    ok(await restore(flow, w))

    assert preview["can_restore"] is True and preview["problems"] == []
    assert (await state(flow, w["tid"]))["registrations"] == before["registrations"]


@pytest.mark.parametrize("old", [False, True])
@pytest.mark.asyncio
async def test_a_place_given_away_since_the_cancel_is_never_overbooked(flow, old):
    """Kam seit der Absage jemand dazu und wären es damit mehr als ``max(Plätze, Belegung zur Absage)``, nimmt das Zurücknehmen niemanden
    heraus - die Leitung entscheidet (409 mit Text). Wer dazukam, ohne zu überbuchen, bleibt - und hört nichts, er war nie abgesagt."""
    w = await build(flow, 3)
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$set": {"max_participants": 3}})
    if old:
        await old_cancel(flow, w)
    else:
        await cancel_staffel(flow, w)
    template = await flow.db.tournament_registrations.find_one({"tournament_id": w["tid"]}, {"_id": 0})
    # Nach der Absage angelegt - bei Altdaten zählt der Zeitpunkt gegen den des Protokolleintrags.
    team_id = new_id()
    # Ein eigenes Team: eigener ``identity_key`` wie bei jeder Team-Anmeldung (``squad_registration``, eindeutiger Index).
    extra = {**template, "id": new_id(), "squad_id": new_id(), "team_id": team_id, "display_name": "Nachzügler Eins",
             "identity_key": f"{w['tid']}:team:{team_id}", "created_at": (now_utc() + timedelta(minutes=1)).isoformat()}
    extra.pop("league_squad_key", None)
    await flow.db.tournament_registrations.insert_one(extra)

    refused = await restore(flow, w)
    preview = ok(await plan(flow, w))

    assert refused.status_code == 409 and "1 Co-Team dazugekommen" in refused.json()["detail"] and "4 bei 3 Plätzen" in refused.json()["detail"]
    assert preview["can_restore"] is False and preview["problems"] == [refused.json()["detail"]]
    assert (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["status"] == "cancelled"
    await flow.db.tournaments.update_one({"id": w["tid"]}, {"$set": {"max_participants": 4}})
    ok(await restore(flow, w))
    assert (await flow.db.tournament_registrations.find_one({"id": extra["id"]}, {"_id": 0}))["status"] == template["status"]
    assert (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["status"] == "draft"


# ---------------------------------------------------------------- Von Hand herausgenommen bleibt draußen

@pytest.mark.asyncio
async def test_what_was_taken_out_by_hand_stays_out(flow):
    w = await build(flow, 4)
    rows = await flow.db.tournament_registrations.find({"tournament_id": w["tid"]}, {"_id": 0}).sort("id", 1).to_list(None)
    gone_before, gone_after = rows[0], rows[1]
    await flow.db.tournament_registrations.update_one({"id": gone_before["id"]}, {"$set": {"status": "withdrawn"}, "$unset": {"league_squad_key": ""}})
    await cancel_staffel(flow, w)
    await flow.db.tournament_registrations.update_one({"id": gone_after["id"]}, {"$set": {"status": "withdrawn", "updated_at": now_utc().isoformat()},
                                                                                "$unset": {"league_squad_key": ""}})
    from services.match_audience import player_user_ids

    out = await player_user_ids(flow.db, [gone_before, gone_after])

    preview = ok(await plan(flow, w))
    ok(await restore(flow, w))

    assert preview["registrations"] == 2 and preview["removed"] == 1
    assert any("herausgenommen" in hint for hint in preview["hints"])
    for row in (gone_before, gone_after):
        assert (await flow.db.tournament_registrations.find_one({"id": row["id"]}, {"_id": 0}))["status"] == "withdrawn"
    assert not (await told_people(flow)) & out
    assert await told_people(flow) == await players(flow, w)


# ---------------------------------------------------------------- Season abgesagt, mit der Season abgesagt

@pytest.mark.asyncio
async def test_with_the_season_cancelled_the_staffel_waits_for_the_season(flow):
    w = await build(flow, 2)
    await cancel_staffel(flow, w)
    flow.act_as(w["lead"])
    ok(await flow.post(f"{ADMIN}/seasons/{w['season']['id']}/cancel", json={"reason": "Die ganze Season fällt aus"}))

    preview = ok(await plan(flow, w))
    refused = await restore(flow, w)

    assert refused.status_code == 409 and refused.json()["detail"] == staffel_restore.SEASON_FIRST
    assert preview["can_restore"] is False and preview["problems"] == [staffel_restore.SEASON_FIRST]
    assert (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["status"] == "cancelled"


@pytest.mark.asyncio
async def test_a_staffel_cancelled_with_the_season_goes_the_season_way(flow):
    w = await build(flow, 2)
    flow.act_as(w["lead"])
    ok(await flow.post(f"{ADMIN}/seasons/{w['season']['id']}/cancel", json={"reason": "Die ganze Season fällt aus"}))
    refused = await restore(flow, w)
    assert refused.status_code == 409 and refused.json()["detail"] == staffel_restore.SEASON_FIRST
    # Season zurückgenommen, die Staffel aber (etwa nach einem Abbruch) noch mit der Season abgesagt: Weg über die Season.
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {"status": "draft"}})

    refused = await restore(flow, w)

    assert refused.status_code == 409 and refused.json()["detail"] == staffel_restore.WITH_SEASON


@pytest.mark.asyncio
async def test_the_status_field_no_longer_brings_a_cancelled_staffel_back(flow):
    """Zurück nur über „Absage zurücknehmen“ - sonst hörte niemand davon, und der festgehaltene Stand bliebe liegen."""
    w = await build(flow, 2)
    await cancel_staffel(flow, w)
    flow.act_as(w["lead"])

    refused = await flow.post(f"/api/tournaments/{w['tid']}/status", json={"status": "live"})

    assert refused.status_code == 409 and "Absage zurücknehmen" in refused.json()["detail"]
    assert (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["status"] == "cancelled"


@pytest.mark.asyncio
async def test_a_staffel_that_is_not_cancelled_or_reason_too_short(flow):
    w = await build(flow, 2)
    refused = await restore(flow, w)
    assert refused.status_code == 409 and refused.json()["detail"] == staffel_restore.NOT_CANCELLED
    await cancel_staffel(flow, w)
    short = await restore(flow, w, reason=" ja ")
    assert short.status_code == 422
    assert (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["status"] == "cancelled"


# ---------------------------------------------------------------- Doppelklick, Abbruch und Fortsetzen

@pytest.mark.asyncio
async def test_two_clicks_at_once_give_one_restore(flow):
    w = await running(flow)
    await cancel_staffel(flow, w)
    second = await holder(flow, w["league"]["id"], ["manage"])
    league, season, tournament = await docs(flow, w)

    first, other = await asyncio.gather(staffel_restore.restore(flow.db, league, season, tournament, RESTORE_REASON, w["lead"]),
                                        staffel_restore.restore(flow.db, league, season, tournament, "Zweite Leitung nimmt zurück", second))

    assert sorted([first["already"], other["already"]]) == [False, True]
    staffel = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    assert len(staffel["staffel_cancel_history"]) == 1 and staffel["status"] == "live"
    assert await flow.db.audit_logs.count_documents({"action": "league.staffel.restore"}) == 1
    assert await flow.db.audit_logs.count_documents({"action": "tournament.status.change", "data.via": "staffel_restore"}) == 1
    for user_id in await players(flow, w):
        assert len(await restored_notes(flow, user_id)) == 1
    again = ok(await restore(flow, w))
    assert again["already"] is True and again["message"] == staffel_restore.ALREADY_RESTORED and again["notified"] == 0


@pytest.mark.asyncio
async def test_a_restore_that_broke_off_is_resumed_without_a_second_message(flow, monkeypatch):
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
    first = ok(await restore(flow, w))
    monkeypatch.setattr(staffel_restore, "send_league_mail", original)
    staffel = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    entry = staffel["staffel_cancel_history"][-1]
    assert first["already"] is False and staffel["status"] == "draft"
    assert "finished_at" not in entry and "telling_until" not in entry and "told_registrations" not in entry
    assert await flow.db.audit_logs.count_documents({"action": "league.staffel.restore"}) == 0
    preview = ok(await plan(flow, w))
    assert preview["resume"] is True and preview["can_restore"] is True and staffel_restore.RESUME in preview["hints"]
    flow.act_as(w["lead"])
    view = ok(await flow.get(f"/api/tournaments/{w['tid']}?include_draft=true"))
    assert view["staffel_restore"] == {"cancelled_with_season": False, "pending": True}

    again = ok(await restore(flow, w))

    assert again["already"] is True
    for user_id in await players(flow, w):
        assert len(await restored_notes(flow, user_id)) == 1
    entry = (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["staffel_cancel_history"][-1]
    assert entry["finished_at"] and entry["resumed_by"] == w["lead"]["id"]
    audit = await flow.db.audit_logs.find_one({"action": "league.staffel.restore"}, {"_id": 0})
    assert audit["data"]["resumed"] is True and audit["actor_id"] == w["lead"]["id"]
    assert ok(await plan(flow, w))["resume"] is False


@pytest.mark.asyncio
async def test_a_hard_abort_after_the_write_is_finished_by_the_next_click(flow, monkeypatch):
    w = await build(flow, 2)
    await cancel_staffel(flow, w)
    league, season, tournament = await docs(flow, w)

    async def killed(*args, **kwargs):
        raise RuntimeError("Prozess beendet")

    monkeypatch.setattr(staffel_restore, "_tell", killed)
    with pytest.raises(RuntimeError):
        await staffel_restore.restore(flow.db, league, season, tournament, RESTORE_REASON, w["lead"])
    monkeypatch.undo()

    ok(await restore(flow, w))

    for user_id in await players(flow, w):
        assert len(await restored_notes(flow, user_id)) == 1
    assert await flow.db.audit_logs.count_documents({"action": "league.staffel.restore"}) == 1


# ---------------------------------------------------------------- Nachricht, erneute Absage

@pytest.mark.asyncio
async def test_the_message_names_reason_and_staffel_and_goes_once_with_mail(flow):
    w = await running(flow)
    await cancel_staffel(flow, w)
    mails_before = await flow.db.mail_jobs.count_documents({})

    answer = ok(await restore(flow, w))

    people = await players(flow, w)
    assert answer["notified"] == len(people)
    for user_id in people:
        got = await restored_notes(flow, user_id)
        assert len(got) == 1 and got[0]["title"] == "Staffel findet doch statt"
        assert RESTORE_REASON in got[0]["body"] and "Staffel A" in got[0]["body"] and "Spielbetrieb geht weiter" in got[0]["body"]
    assert await flow.db.mail_jobs.count_documents({}) > mails_before


@pytest.mark.asyncio
async def test_cancelling_again_after_a_restore_tells_everyone_again(flow):
    w = await build(flow, 2)
    await cancel_staffel(flow, w)
    ok(await restore(flow, w))
    people = await players(flow, w)

    await cancel_staffel(flow, w, reason="Doch keine Halle frei")
    second = ok(await restore(flow, w))

    for user_id in people:
        cancelled = await flow.db.notifications.count_documents({"user_id": user_id, "kind": "tournament_cancelled"})
        assert cancelled == 2 and len(await restored_notes(flow, user_id)) == 2
    staffel = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    assert second["already"] is False and len(staffel["staffel_cancel_history"]) == 2
    assert staffel["staffel_cancel_history"][-1]["cancel_reason"] == "Doch keine Halle frei"


# ---------------------------------------------------------------- Rechte

@pytest.mark.asyncio
async def test_only_manage_with_two_factor_restores(flow):
    w = await build(flow, 2)
    await cancel_staffel(flow, w)
    season_only = await holder(flow, w["league"]["id"], ["season", "applications", "roster", "matches", "results", "rules"])
    unconfirmed = await holder(flow, w["league"]["id"], ["manage"], auth_mfa_verified=False)
    nobody = await flow.add_user(name="Ohne Ligarecht")

    for person in (season_only, unconfirmed, nobody):
        assert (await plan(flow, w, actor=person)).status_code == 403
        refused = await restore(flow, w, actor=person)
        assert refused.status_code == 403, person["username"]
    assert "Zwei-Faktor" in (await restore(flow, w, actor=unconfirmed)).json()["detail"]
    assert (await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0}))["status"] == "cancelled"
    manager = await holder(flow, w["league"]["id"], ["manage"])
    assert ok(await restore(flow, w, actor=manager))["status"] == "draft"


# ---------------------------------------------------------------- Protokoll, Datenschutz, öffentliche Ansichten

@pytest.mark.asyncio
async def test_the_log_names_the_restore(flow):
    from services.league_desk import log_label

    w = await build(flow, 2)
    await cancel_staffel(flow, w)
    ok(await restore(flow, w))
    flow.act_as(w["lead"])

    log = ok(await flow.get(f"{ADMIN}/seasons/{w['season']['id']}/desk/log?staffel={w['tid']}"))

    assert log_label("league.staffel.restore") == "Staffel · Absage zurückgenommen"
    assert log_label("tournament.status.change", {"previous_status": "cancelled", "status": "live", "via": "staffel_restore"}) \
        == "Staffel · Absage zurückgenommen"
    assert [row["label"] for row in log["items"]].count("Staffel · Absage zurückgenommen") == 2


@pytest.mark.asyncio
async def test_an_erased_lead_falls_out_and_the_export_shows_own_steps(flow):
    from routes.dsgvo_routes import _user_data_sections
    from services import personal_data
    from services.account_erasure import erase_related

    async def section(user_id: str) -> list[dict]:
        _kind, produce = dict(await _user_data_sections(flow.db, user_id))["league_staffel_cancels"]
        return [row async for row in produce()]

    w = await build(flow, 2)
    other = await holder(flow, w["league"]["id"], ["manage"])
    await cancel_staffel(flow, w)
    ok(await restore(flow, w, actor=other))
    await cancel_staffel(flow, w, reason="Noch einmal abgesagt")

    lead_steps = (await section(w["lead"]["id"]))[0]["my_steps"]
    assert [step["action"] for step in lead_steps] == ["cancel", "cancel"] and lead_steps[0]["reason"] == CANCEL_REASON
    assert [step["action"] for step in (await section(other["id"]))[0]["my_steps"]] == ["restore"]

    await erase_related(flow.db, w["lead"], now_utc().isoformat())
    await erase_related(flow.db, other, now_utc().isoformat())

    staffel = await flow.db.tournaments.find_one({"id": w["tid"]}, {"_id": 0})
    assert staffel["staffel_cancel"]["cancelled_by"] is None
    entry = staffel["staffel_cancel_history"][0]
    assert entry["cancelled_by"] is None and entry["restored_by"] is None and entry["restore_reason"] == RESTORE_REASON
    assert await section(w["lead"]["id"]) == [] and await section(other["id"]) == []
    assert "league_staffel_cancels" in personal_data.PERSONAL["league_applications"].export


LEFTOVERS = ("staffel_cancel", "staffel_cancel_history", "status_before", "registration_ids", "told_registrations", "restored_by",
             "restore_reason", "telling_until", "resumed_by", "cancelled_with_season", "restored_with_season", "status_before_cancel")


@pytest.mark.asyncio
async def test_no_public_or_app_view_shows_what_cancel_and_restore_left_behind(flow):
    """Jede GET-Route außerhalb der Verwaltung - als Gast, als Spieler und als Mitglied - für eine öffentliche, gestartete Staffel, die
    abgesagt, zurückgenommen und wieder abgesagt wurde: keine Antwort nennt die Felder von Absage und Zurücknehmen."""
    import re

    from route_inventory import app_routes
    from test_league_season_restore_review_flow import BINARY

    w = await running(flow, 2, visibility="public")
    await cancel_staffel(flow, w)
    ok(await restore(flow, w))
    await cancel_staffel(flow, w, reason="Noch einmal abgesagt")
    league, season, staffel = await docs(flow, w)
    player = sorted(await players(flow, w))[0]
    member = await flow.add_user(name="Mitglied ohne Team")
    user = await flow.db.users.find_one({"id": player}, {"_id": 0})
    registration = await flow.db.tournament_registrations.find_one({"tournament_id": w["tid"]}, {"_id": 0})
    values = {"slug_or_id": [w["tid"]], "tid": [w["tid"]], "tournament": [w["tid"]], "tournament_id": [w["tid"]], "league_slug": [league["slug"]],
              "slug": [league["slug"]], "season_slug": [season["slug"]], "sid": [season["id"]], "team_id": [registration["team_id"]],
              "squad_id": [registration["squad_id"]], "team_ref": [registration["squad_id"]], "staffel_ref": ["A", w["tid"]],
              "user_id": [player], "username": [user["username"]]}
    found: dict[str, list[str]] = {}
    checked = 0
    for method, path in app_routes():
        names = re.findall(r"\{([^}:]+)", path)
        if method != "GET" or path.startswith("/api/admin") or any(name not in values for name in names) or BINARY.search(path) \
                or path.startswith("/openapi"):
            continue
        urls = [path]
        for name in names:
            urls = [re.sub(r"\{" + name + r"(:[^}]*)?\}", value, url) for url in urls for value in values[name]]
        for person in (None, user, member):
            flow.act_as(person)
            for url in urls:
                try:
                    response = await asyncio.wait_for(flow.get(url), timeout=20)
                except Exception:  # noqa: BLE001 - ein Fehler (oder Hängen) einer fremden Route ist hier kein Fund
                    continue
                checked += 1
                leaked = [key for key in LEFTOVERS if f'"{key}":' in response.text.replace('": ', '":')]
                if leaked:
                    found.setdefault(url, []).extend(leaked)
    assert checked > 100, checked
    assert found == {}, found
    # Gegenprobe: Die Verwaltung liest nur, ob ein Zurücknehmen offen ist - nie die Felder selbst.
    flow.act_as(w["lead"])
    admin = ok(await flow.get(f"/api/tournaments/{w['tid']}?include_draft=true"))
    assert admin["staffel_restore"] == {"cancelled_with_season": False, "pending": False} and "staffel_cancel" not in admin
    assert staffel["staffel_cancel"]["reason"] == "Noch einmal abgesagt"


def test_the_public_tournament_view_hides_the_cancel_fields():
    from services.match_public_view import PUBLIC_HIDDEN_TOURNAMENT_FIELDS

    assert set(staffel_restore.PRIVATE_FIELDS) <= PUBLIC_HIDDEN_TOURNAMENT_FIELDS
