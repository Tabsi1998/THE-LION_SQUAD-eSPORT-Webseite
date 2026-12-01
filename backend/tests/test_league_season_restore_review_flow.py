"""Absage zurücknehmen (#2745) - Funde aus dem Review: Konto löschen und Auskunft, abgebrochenes Zurücknehmen fortsetzen, liegengebliebene
Anträge, der Altweg über das Protokoll, Texte und öffentliche Ansichten. Über die echten Routen, nur erfundene Namen.
"""
import pathlib
import re
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from league_application_world import application_world, decide, submitted  # noqa: E402
from league_start_world import ok  # noqa: E402
from models import now_utc  # noqa: E402
from services import league_season_cancel  # noqa: E402
from test_league_season_restore_flow import (  # noqa: E402,F401 - ``flow`` ist die Fixture
    CANCEL_REASON, RESTORE_REASON, cancel, flow, holder, mixed_world, restore, restored_notes, season_url,
)


async def section_rows(flow, user_id: str, key: str) -> list[dict]:
    from routes.dsgvo_routes import _user_data_sections

    _kind, produce = dict(await _user_data_sections(flow.db, user_id))[key]
    return [row async for row in produce()]


# ---------------------------------------------------------------- 1. Konto löschen und Auskunft (P4)

@pytest.mark.asyncio
async def test_an_erased_lead_does_not_come_back_with_the_restore(flow):
    """Wer vor der Absage entschieden und abgesagt hat und dann sein Konto löscht: Seine Kennung steht weder im festgehaltenen Stand
    (``before_cancel``) noch an der Season - und kommt mit dem Zurücknehmen nicht wieder an den Antrag."""
    from services.account_erasure import erase_related

    w = await application_world(flow, teams=1)
    decider = await holder(flow, w["league"]["id"], ["manage", "applications"])
    application = await submitted(flow, w, w["teams"][0])
    ok(await decide(flow, w, application, "accept", tournament_id=w["tid"], actor=decider))
    flow.act_as(decider)
    ok(await flow.post(f"{season_url(w)}/cancel", json={"reason": CANCEL_REASON}))
    # Die Auskunft vor dem Löschen nennt beides: den Antrag (über den festgehaltenen Stand) und die eigene Absage.
    assert application["id"] in [row["id"] for row in await section_rows(flow, decider["id"], "league_applications")]
    cancels = await section_rows(flow, decider["id"], "league_season_cancels")
    assert cancels == [{"season_id": w["season"]["id"], "league_id": w["league"]["id"], "name": w["season"]["name"],
                        "my_steps": [{"action": "cancel", "at": cancels[0]["my_steps"][0]["at"], "reason": CANCEL_REASON}]}]

    await erase_related(flow.db, decider, now_utc().isoformat())

    row = await flow.db.league_applications.find_one({"id": application["id"]}, {"_id": 0})
    assert row["before_cancel"]["decided_by"] is None and row["before_cancel"]["status"] == "accepted"
    assert (await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0}))["cancelled_by"] is None
    ok(await restore(flow, w))
    row = await flow.db.league_applications.find_one({"id": application["id"]}, {"_id": 0})
    assert row["status"] == "accepted" and row["decided_by"] is None
    entry = (await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0}))["cancel_history"][-1]
    assert entry["cancelled_by"] is None and entry["restored_by"] == w["lead"]["id"]
    assert await section_rows(flow, decider["id"], "league_season_cancels") == []


@pytest.mark.asyncio
async def test_an_erased_restorer_leaves_the_history(flow):
    from services.account_erasure import erase_related

    w = await application_world(flow, teams=1)
    other = await holder(flow, w["league"]["id"], ["manage"])
    ok(await cancel(flow, w))
    ok(await restore(flow, w, actor=other))
    assert [step["action"] for step in (await section_rows(flow, other["id"], "league_season_cancels"))[0]["my_steps"]] == ["restore"]
    lead_steps = (await section_rows(flow, w["lead"]["id"], "league_season_cancels"))[0]["my_steps"]
    assert [step["action"] for step in lead_steps] == ["cancel"] and lead_steps[0]["reason"] == CANCEL_REASON

    await erase_related(flow.db, other, now_utc().isoformat())

    entry = (await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0}))["cancel_history"][-1]
    assert entry["restored_by"] is None and entry["cancelled_by"] == w["lead"]["id"] and entry["restore_reason"] == RESTORE_REASON


def test_the_registry_names_the_season_cancels_in_the_export():
    from services import personal_data

    assert "league_season_cancels" in personal_data.PERSONAL["league_applications"].export
    assert "league_seasons" in personal_data.CLUB_CONTENT


# ---------------------------------------------------------------- 2. Abgebrochenes Zurücknehmen fortsetzen (P8)

async def broken_restore(flow, w: dict, monkeypatch, step: str) -> None:
    """Ein Zurücknehmen, das nach der Season abbricht (``step``: ``_restore_staffeln`` bzw. ``_restore_applications``)."""
    import pytest as _pytest

    original = getattr(league_season_cancel, step)

    async def broken(*args, **kwargs):
        raise RuntimeError("Abbruch mitten im Zurücknehmen")

    monkeypatch.setattr(league_season_cancel, step, broken)
    league = await flow.db.leagues.find_one({"id": w["league"]["id"]}, {"_id": 0})
    season = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})
    with _pytest.raises(RuntimeError):
        await league_season_cancel.restore(flow.db, league, season, RESTORE_REASON, w["lead"])
    monkeypatch.setattr(league_season_cancel, step, original)


@pytest.mark.asyncio
async def test_a_broken_restore_is_offered_to_resume_in_plan_page_and_readiness(flow, monkeypatch):
    w = await mixed_world(flow)
    ok(await cancel(flow, w))
    await broken_restore(flow, w, monkeypatch, "_restore_staffeln")
    flow.act_as(w["lead"])

    plan = ok(await flow.get(f"{season_url(w)}/restore-plan"))
    page = ok(await flow.get(season_url(w)))
    readiness = ok(await flow.get(f"{season_url(w)}/readiness"))

    assert plan["resume"] is True and plan["can_restore"] is True and plan["problems"] == []
    assert plan["hints"][0] == league_season_cancel.RESUME
    assert [row["id"] for row in plan["staffeln"]] == [w["tid"]] and plan["applications"] == 4
    assert page["season"]["status"] == "draft" and page["restore_pending"] is True
    assert [row["text"] for row in readiness["warnings"] if row["code"] == "restore_unfinished"] == [league_season_cancel.RESUME_WARNING]

    again = ok(await restore(flow, w))

    assert again["already"] is True and again["staffeln"] == 1 and again["applications"] == 4
    assert len(await restored_notes(flow, w["teams"][0]["captain"])) == 1
    flow.act_as(w["lead"])
    after = ok(await flow.get(f"{season_url(w)}/restore-plan"))
    assert after["resume"] is False and after["can_restore"] is False and after["restored"] is True
    assert ok(await flow.get(season_url(w)))["restore_pending"] is False
    assert not [row for row in ok(await flow.get(f"{season_url(w)}/readiness"))["warnings"] if row["code"] == "restore_unfinished"]


@pytest.mark.asyncio
async def test_a_season_never_cancelled_has_nothing_pending(flow):
    w = await application_world(flow, teams=1)
    flow.act_as(w["lead"])

    assert ok(await flow.get(season_url(w)))["restore_pending"] is False
    assert ok(await flow.get(f"{season_url(w)}/restore-plan"))["resume"] is False


# ---------------------------------------------------------------- 3. Liegengebliebene Anträge (P6)

@pytest.mark.asyncio
async def test_an_application_left_behind_never_runs_again_nor_pushes_out_the_newer_one(flow):
    from flow_harness import new_id

    w = await application_world(flow, teams=1)
    old = await submitted(flow, w, w["teams"][0])
    sid = w["season"]["id"]
    ok(await cancel(flow, w))
    # Inzwischen ein neuerer Antrag desselben Co-Teams (etwa von Hand angelegt): Er hält den Schlüssel.
    stored = await flow.db.league_applications.find_one({"id": old["id"]}, {"_id": 0})
    newer = {**stored, "id": new_id(), "status": "submitted", "active_key": f"{sid}:{stored['squad_id']}", "history": []}
    for key in ("season_cancelled", "before_cancel", "decided_by", "decided_at", "decision_reason"):
        newer.pop(key, None)
    await flow.db.league_applications.insert_one(dict(newer))

    first = ok(await restore(flow, w))

    left = await flow.db.league_applications.find_one({"id": old["id"]}, {"_id": 0})
    assert left["status"] == "rejected" and "season_cancelled" not in left and "before_cancel" not in left
    assert left["restore_skipped"] == league_season_cancel.SKIPPED_TAKEN and left["history"][-1]["restore_skipped"] == "taken"
    assert any("Inzwischen ist eine andere Anmeldung offen" in hint for hint in first["hints"])
    assert await restored_notes(flow, w["teams"][0]["captain"]) == [], "der liegengebliebene Antrag bringt keine Nachricht"
    flow.act_as(w["lead"])
    assert ok(await flow.get(season_url(w)))["restore_pending"] is False

    # Zweiter Durchgang: Absagen trifft nur den neueren Antrag, Zurücknehmen bringt genau ihn zurück.
    ok(await cancel(flow, w))
    second = ok(await restore(flow, w))

    rows = {row["id"]: row for row in await flow.db.league_applications.find({"season_id": sid}, {"_id": 0}).to_list(None)}
    assert rows[newer["id"]]["status"] == "submitted" and rows[old["id"]]["status"] == "rejected"
    assert second["applications"] == 1 and second["hints"] == []


@pytest.mark.asyncio
async def test_an_application_of_an_erased_account_stays_rejected_and_hears_nothing(flow):
    from league_solo_world import solo_application_world, submitted_person
    from services.account_erasure import erase_related

    w = await solo_application_world(flow, players=2)
    gone, stays = w["players"]
    erased = await submitted_person(flow, w, gone)
    await submitted_person(flow, w, stays)
    ok(await cancel(flow, w))
    await erase_related(flow.db, gone, now_utc().isoformat())

    answer = ok(await restore(flow, w))

    row = await flow.db.league_applications.find_one({"id": erased["id"]}, {"_id": 0})
    assert row["status"] == "rejected" and row["restore_skipped"] == league_season_cancel.SKIPPED_ERASED and "season_cancelled" not in row
    assert answer["applications"] == 1 and any("Das Konto ist gelöscht" in hint for hint in answer["hints"])
    assert await flow.db.notifications.count_documents({"meta.reason": "league_season_restored", "user_id": {"$in": [gone["id"], None]}}) == 0
    assert len(await restored_notes(flow, stays)) == 1
    # Ein weiterer Durchgang fasst ihn nicht mehr an.
    ok(await cancel(flow, w))
    ok(await restore(flow, w))
    again = await flow.db.league_applications.find_one({"id": erased["id"]}, {"_id": 0})
    assert again["history"] == row["history"] and again["status"] == "rejected"


# ---------------------------------------------------------------- 5. Texte: Punkt nach dem Grund, Hinweis zu den Terminen

def test_a_reason_without_punctuation_gets_a_full_stop():
    assert league_season_cancel.sentence("Zu wenige Anmeldungen") == "Zu wenige Anmeldungen."
    assert league_season_cancel.sentence("Zu wenige Anmeldungen.") == "Zu wenige Anmeldungen."
    assert league_season_cancel.sentence("Doch genug Teams!") == "Doch genug Teams!"
    assert league_season_cancel.sentence("Halle „gesperrt“") == "Halle „gesperrt“."
    assert league_season_cancel.sentence("Er sagte „Nein.“") == "Er sagte „Nein.“"


@pytest.mark.asyncio
async def test_cancel_and_restore_messages_end_the_reason_with_a_full_stop(flow):
    w = await application_world(flow, teams=1)
    await submitted(flow, w, w["teams"][0])
    captain = w["teams"][0]["captain"]
    flow.act_as(w["lead"])
    ok(await flow.post(f"{season_url(w)}/cancel", json={"reason": "Zu wenige Anmeldungen"}))

    answer = ok(await restore(flow, w, reason="Neuer Anlauf im Jänner"))

    cancelled = await flow.db.notifications.find_one({"user_id": captain["id"], "meta.reason": "league_season_cancelled"}, {"_id": 0})
    assert "Grund: Zu wenige Anmeldungen. Betroffen:" in cancelled["body"]
    body = (await restored_notes(flow, captain))[0]["body"]
    assert "Grund: Neuer Anlauf im Jänner. Betroffen:" in body
    assert answer["dates"] in body, "die Antwort nennt dieselben Termine wie die Nachricht"


@pytest.mark.asyncio
async def test_the_restore_answer_says_whether_dates_are_set(flow):
    from datetime import timedelta

    w = await application_world(flow, teams=1)
    ok(await cancel(flow, w))
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {"start_date": (now_utc() - timedelta(days=3)).isoformat(),
                                                                                  "application_closes_at": (now_utc() - timedelta(days=4)).isoformat()}})
    assert ok(await restore(flow, w))["dates_set"] is False

    ok(await cancel(flow, w))
    await flow.db.league_seasons.update_one({"id": w["season"]["id"]}, {"$set": {"start_date": (now_utc() + timedelta(days=30)).isoformat()}})
    answer = ok(await restore(flow, w))
    assert answer["dates_set"] is True and "Start: " in answer["dates"]


# ---------------------------------------------------------------- 7. Öffentliche Ansichten ohne Reste der Absage (P9)

# Bilder, PDF, Kalender und Ausfuhren tragen keinen JSON-Inhalt der Season - und rendern teuer.
BINARY = re.compile(r"(image|share|pdf|png|svg|/og|ics|calendar|export|print|card|download|file|banner|avatar|logo|sitemap|feed|qr)", re.I)
LEFTOVERS = ("cancel_history", "restore_reason", "restored_by", "cancelled_by", "before_cancel", "status_before_cancel",
             "cancelled_predecessor_id", "restored_with_season", "season_restored", "restore_skipped", "cancelled_with_season",
             "cancel_registration_ids", "restore_told", "restore_skipped_round", "restore_demoted", "told_registrations", "cancel_seats",
             "seats_at_cancel", "telling_until")


@pytest.mark.asyncio
async def test_no_public_or_app_view_shows_what_the_cancel_and_restore_left_behind(flow):
    """Jede GET-Route außerhalb der Verwaltung - Ligaseite, Staffel, Turnier, TV, Archiv, App - als Gast, als Captain und als Mitglied: Keine
    Antwort nennt ``cancel_history`` oder die Felder, die Absage und Zurücknehmen an Season, Staffel und Antrag hinterlassen."""
    import asyncio

    from route_inventory import app_routes
    from test_league_season_restore_flow import mixed_world

    w = await mixed_world(flow)
    ok(await cancel(flow, w))
    # Ein Rest bleibt absichtlich liegen: Ein Antrag, der beim Zurücknehmen abgelehnt bleibt, trägt ``restore_skipped``.
    ok(await restore(flow, w))
    side = w["teams"][0]
    values = {"slug_or_id": [w["tid"]], "tid": [w["tid"]], "tournament": [w["tid"]], "tournament_id": [w["tid"]], "league_slug": [w["league"]["slug"]],
              "slug": [w["league"]["slug"]], "season_slug": [w["season"]["slug"]], "sid": [w["season"]["id"]], "team_id": [side["team"]["id"]],
              "squad_id": [side["squad"]["id"]], "team_ref": [side["squad"]["id"]], "staffel_ref": ["A", w["tid"]], "user_id": [side["captain"]["id"]],
              "username": [side["captain"]["username"]]}
    member = await flow.add_user(name="Mitglied ohne Team")
    found: dict[str, list[str]] = {}
    checked = 0
    for method, path in app_routes():
        names = re.findall(r"\{([^}:]+)", path)
        if method != "GET" or path.startswith("/api/admin") or any(name not in values for name in names) or BINARY.search(path):
            continue
        urls = [path]
        for name in names:
            urls = [re.sub(r"\{" + name + r"(:[^}]*)?\}", value, url) for url in urls for value in values[name]]
        for person in (None, side["captain"], member):
            flow.act_as(person)
            for url in urls:
                try:
                    response = await asyncio.wait_for(flow.get(url), timeout=20)
                except Exception:  # noqa: BLE001 - ein Fehler (oder Hängen) einer fremden Route ist hier kein Fund
                    continue
                checked += 1
                # Als Feld (``"key":``) - der Grund einer Nachricht wie ``league_season_restored`` ist kein Rest.
                leaked = [key for key in LEFTOVERS if f'"{key}":' in response.text.replace('": ', '":')]
                if leaked:
                    found.setdefault(url, []).extend(leaked)
    assert checked > 100, checked
    assert found == {}, found
    # Gegenprobe: Die Verwaltung zeigt ``cancel_history`` - dieselbe Suche findet es dort.
    flow.act_as(w["lead"])
    admin = await flow.get(season_url(w))
    assert '"cancel_history":' in admin.text.replace('": ', '":')

async def forget_snapshots(flow, season_id: str) -> None:
    """Wie eine Absage vor #2745: ohne festgehaltenen Stand an Antrag und Staffel."""
    await flow.db.league_applications.update_many({"season_id": season_id}, {"$unset": {"before_cancel": ""}})
    await flow.db.tournaments.update_many({"league_context.season_id": season_id}, {"$unset": {"status_before_cancel": ""}})


async def decision_fields(flow, application_id: str) -> dict:
    row = await flow.db.league_applications.find_one({"id": application_id}, {"_id": 0})
    return {key: row[key] for key in ("status", "decided_by", "decided_at", "decision_reason", "auto_problem", "active_key") if key in row}


def close_in_time(first: str, second: str) -> bool:
    from datetime import datetime

    return abs((datetime.fromisoformat(first) - datetime.fromisoformat(second)).total_seconds()) < 1


@pytest.mark.asyncio
async def test_the_old_way_through_the_log_invents_nothing_and_never_takes_a_restore_step(flow):
    w = await application_world(flow, teams=3)
    a, b, c = [await submitted(flow, w, side) for side in w["teams"]]
    ok(await decide(flow, w, a, "review"))
    ok(await decide(flow, w, b, "accept", tournament_id=w["tid"]))
    await flow.db.league_applications.update_one({"id": c["id"]}, {"$set": {"auto_problem": "Probe: Kader zu klein"}})
    sid = w["season"]["id"]
    before = {row["id"]: await decision_fields(flow, row["id"]) for row in (a, b, c)}

    ok(await cancel(flow, w))
    await forget_snapshots(flow, sid)
    ok(await restore(flow, w))

    after = {row["id"]: await decision_fields(flow, row["id"]) for row in (a, b, c)}
    # In Prüfung: keine erfundenen Entscheidungsfelder.
    assert after[a["id"]] == before[a["id"]] and "decided_by" not in after[a["id"]]
    # Angenommen: wer und warum wie vorher, der Zeitpunkt aus der Historie (auf die Sekunde).
    assert {key: after[b["id"]][key] for key in ("status", "decided_by", "decision_reason", "active_key")} == \
        {key: before[b["id"]][key] for key in ("status", "decided_by", "decision_reason", "active_key")}
    assert close_in_time(after[b["id"]]["decided_at"], before[b["id"]]["decided_at"])
    # Der Hinweis der Season kommt aus dem Protokoll der Absage zurück.
    assert after[c["id"]] == before[c["id"]] and after[c["id"]]["auto_problem"] == "Probe: Kader zu klein"

    # Zweiter Durchgang: A wird inzwischen angenommen. Das Protokoll hat jetzt zwei Absagen - es zählt nur die passende.
    ok(await decide(flow, w, a, "accept", tournament_id=w["tid"]))
    mid = {row["id"]: await decision_fields(flow, row["id"]) for row in (a, b, c)}
    ok(await cancel(flow, w))
    await forget_snapshots(flow, sid)
    ok(await restore(flow, w))

    final = {row["id"]: await decision_fields(flow, row["id"]) for row in (a, b, c)}
    assert final[a["id"]]["status"] == "accepted" and final[a["id"]]["decided_by"] == mid[a["id"]]["decided_by"]
    assert final[b["id"]]["decision_reason"] == mid[b["id"]]["decision_reason"] != RESTORE_REASON, "nie der Schritt eines Zurücknehmens"
    assert final[b["id"]]["decided_at"] == mid[b["id"]]["decided_at"]
    assert final[c["id"]] == mid[c["id"]]
