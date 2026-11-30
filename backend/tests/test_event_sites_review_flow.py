"""Standorte mit Plänen (#2636), Korrekturrunde nach dem Review: die Fälle P1-P7 und die Kleinigkeiten.

- P1: Entscheidet die Abstimmung einen Plan mit eigener Zeit, bekommen die Teilnehmer des Standorts eine Nachricht.
- P2: Die Maske ändert bei abgeleiteter Zeit die geplante Zeit; Speichern nur des Namens zählt keine Runde weiter.
- P3: Findet ein Standort wieder statt, gilt der Sieger der beendeten Abstimmung.
- P4: Bei mehreren Antworten fällt nur der abgesagte Plan aus der Stimme.
- P5: Wer nur zu einem wegfallenden Standort kommen wollte, bekommt einen eigenen Satz.
- P6: Mehrere Standorte mit Plänen brauchen je einen eigenen Beginn.
- P7: Die Frist der Mindestanzahl muss vor dem neuen Beginn liegen.

Namen, Orte und Zeiten sind erfunden; es wird nichts echt verschickt.
"""
import logging
import pathlib
import sys
from datetime import timedelta

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import test_event_sites_flow as base  # noqa: E402
from test_event_sites_flow import act, at, flow, same, setup_silvester, site_poll, stored, vote  # noqa: E402,F401


def notes_with(flow, text):
    return flow.db.notifications.find({"body": {"$regex": text}}, {"_id": 0}).to_list(50)


# --------------------------------------------------------------------------- P1
@pytest.mark.asyncio
async def test_p1_the_poll_deciding_a_plan_with_its_own_time_tells_the_site(flow):
    leitung, event, people = await setup_silvester(flow)
    poll = await site_poll(flow, leitung, event)
    assert (await vote(flow, people["paula"], event, poll, "plan-c")).status_code == 200
    flow.act_as(leitung)
    assert (await flow.post(f"/api/admin/events/{event['id']}/polls/{poll['id']}/close")).status_code == 200
    doc = await stored(flow, event)
    assert same(doc["start_date"], base.at(15)) and doc["locations"][0]["chosen_by"] == "poll"
    assert not doc.get("site_notices")
    notes = await notes_with(flow, "Abgestimmt: Rodeln findet als Plan C statt")
    # Nur wer zum Rodeln kommt - Otto kommt nur zur Party.
    assert sorted(note["user_id"] for note in notes) == sorted([people["paula"]["id"], people["max"]["id"]])
    assert all("Rodelbahn Kühtai" in note["body"] and "15:00" in note["body"] for note in notes)
    assert all(note["meta"]["dedupe_key"] == f"event-site:{event['id']}:{doc['site_round']}:{note['user_id']}" for note in notes)


@pytest.mark.asyncio
async def test_p1_a_poll_decision_without_new_time_or_place_sends_nothing(flow):
    leitung, event, people = await setup_silvester(flow)
    poll = await site_poll(flow, leitung, event)
    assert (await vote(flow, people["paula"], event, poll, "plan-a")).status_code == 200
    flow.act_as(leitung)
    assert (await flow.post(f"/api/admin/events/{event['id']}/polls/{poll['id']}/close")).status_code == 200
    assert (await stored(flow, event))["locations"][0]["chosen_plan"] == "plan-a"
    assert await flow.db.notifications.count_documents({"kind": "event_message"}) == 0


@pytest.mark.asyncio
async def test_the_scheduler_sends_a_pending_poll_notice_once(flow):
    from services import event_site_actions

    leitung, event, people = await setup_silvester(flow)
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"site_notices": [
        {"round": 7, "location_key": "rodeln", "title": "Rodeln: abgestimmt", "message": "Abgestimmt: Rodeln findet als Plan C statt.",
         "starts_at": base.at(15)}]}})
    assert await event_site_actions.deliver_pending(flow.db) == 2
    assert await event_site_actions.deliver_pending(flow.db) == 0
    assert not (await stored(flow, event)).get("site_notices")


# --------------------------------------------------------------------------- Abgesagter Sieger
@pytest.mark.asyncio
async def test_a_cancelled_poll_winner_without_runner_up_leaves_the_site_open(flow):
    leitung, event, people = await setup_silvester(flow)
    poll = await site_poll(flow, leitung, event)
    assert (await vote(flow, people["paula"], event, poll, "plan-a")).status_code == 200
    assert (await vote(flow, people["max"], event, poll, "plan-a")).status_code == 200
    flow.act_as(leitung)
    assert (await flow.post(f"/api/admin/events/{event['id']}/polls/{poll['id']}/close")).status_code == 200
    preview = (await act(flow, leitung, event, action="cancel_plan", location_key="rodeln", plan_key="plan-a", reason="Vereist", dry_run=True)).json()
    assert preview["hint"] == "Die Abstimmung über „Rodeln“ ist beendet – bitte danach einen Plan festlegen."
    done = await act(flow, leitung, event, action="cancel_plan", location_key="rodeln", plan_key="plan-a", reason="Vereist")
    assert done.status_code == 200, done.text
    rodeln = (await stored(flow, event))["locations"][0]
    assert rodeln.get("chosen_plan") is None and done.json()["decided_by_poll"] is None
    # Der Sieger heißt weiter „Plan A“, auch abgesagt - nie der rohe Code.
    flow.act_as(leitung)
    admin = (await flow.get(f"/api/admin/events/{event['id']}/polls")).json()[0]
    assert admin["result"]["winner"] == "plan-a" and admin["result"]["winner_label"] == "Plan A"


@pytest.mark.asyncio
async def test_a_cancelled_poll_winner_falls_back_to_the_next_best_with_message(flow):
    leitung, event, people = await setup_silvester(flow, skip_otto=False)
    poll = await site_poll(flow, leitung, event)
    for name, choice in (("paula", "plan-a"), ("max", "plan-a"), ("otto", "plan-c")):
        assert (await vote(flow, people[name], event, poll, choice)).status_code == 200
    flow.act_as(leitung)
    assert (await flow.post(f"/api/admin/events/{event['id']}/polls/{poll['id']}/close")).status_code == 200
    preview = (await act(flow, leitung, event, action="cancel_plan", location_key="rodeln", plan_key="plan-a", reason="Vereist", dry_run=True)).json()
    assert "Nach der Abstimmung gilt jetzt Plan C" in preview["message"] and preview["must_notify"] is True
    done = await act(flow, leitung, event, action="cancel_plan", location_key="rodeln", plan_key="plan-a", reason="Vereist")
    assert done.json()["decided_by_poll"] == "plan-c"
    doc = await stored(flow, event)
    assert (doc["locations"][0]["chosen_plan"], doc["locations"][0]["chosen_by"]) == ("plan-c", "poll")
    assert same(doc["start_date"], base.at(15)) and done.json()["notice"]["notified"] == 3


# --------------------------------------------------------------------------- P2
@pytest.mark.asyncio
async def test_p2_the_form_changes_the_planned_time_while_the_time_is_derived(flow):
    leitung, event, _people = await setup_silvester(flow)
    assert (await act(flow, leitung, event, action="cancel_site", location_key="rodeln", reason="Sturm")).status_code == 200
    doc = await stored(flow, event)
    round_before = doc["site_round"]
    flow.act_as(leitung)
    assert (await flow.patch(f"/api/events/{event['id']}", json={"name": "Silvester 2"})).status_code == 200
    assert (await stored(flow, event))["site_round"] == round_before
    # Die geplante Zeit zurückgeschickt (so zeigt die Maske sie): nichts ändert sich.
    assert (await flow.patch(f"/api/events/{event['id']}", json={"start_date": base.at(14)})).status_code == 200
    assert same((await stored(flow, event))["planned_times"]["start_date"], base.at(14))
    # Bewusst 19:00 als geplanter Beginn - auch wenn gerade abgeleitet 19:00 gilt (Nachprüfung P10).
    assert (await flow.patch(f"/api/events/{event['id']}", json={"start_date": doc["start_date"]})).status_code == 200
    assert same((await stored(flow, event))["planned_times"]["start_date"], base.at(19))
    # Eine neue geplante Zeit: gilt wieder, wenn alle Standorte stattfinden.
    assert (await flow.patch(f"/api/events/{event['id']}", json={"start_date": base.at(13)})).status_code == 200
    doc = await stored(flow, event)
    assert same(doc["start_date"], base.at(19)) and same(doc["planned_times"]["start_date"], base.at(13))


# --------------------------------------------------------------------------- P3
@pytest.mark.asyncio
async def test_p3_a_site_that_takes_place_again_gets_the_poll_winner(flow):
    leitung, event, people = await setup_silvester(flow)
    poll = await site_poll(flow, leitung, event)
    assert (await vote(flow, people["paula"], event, poll, "plan-b")).status_code == 200
    assert (await act(flow, leitung, event, action="cancel_site", location_key="rodeln", reason="Sturm")).status_code == 200
    done = await act(flow, leitung, event, action="reopen_site", location_key="rodeln")
    assert done.status_code == 200 and done.json()["decided_by_poll"] == "plan-b"
    rodeln = (await stored(flow, event))["locations"][0]
    assert (rodeln["chosen_plan"], rodeln["chosen_by"]) == ("plan-b", "poll")
    reopened = await notes_with(flow, "Rodeln findet doch statt")
    assert reopened and all("Nach der Abstimmung gilt jetzt Plan B (Rodelbahn Gaisalm)" in note["body"] for note in reopened)


@pytest.mark.asyncio
async def test_p3_without_a_winner_the_preview_asks_to_choose(flow):
    leitung, event, _people = await setup_silvester(flow)
    await site_poll(flow, leitung, event)
    assert (await act(flow, leitung, event, action="cancel_site", location_key="rodeln", reason="Sturm")).status_code == 200
    preview = (await act(flow, leitung, event, action="reopen_site", location_key="rodeln", dry_run=True)).json()
    assert preview["hint"] == "Die Abstimmung über „Rodeln“ ist beendet – bitte danach einen Plan festlegen."


# --------------------------------------------------------------------------- P4
@pytest.mark.asyncio
async def test_p4_with_several_answers_only_the_cancelled_plan_leaves_the_vote(flow):
    leitung, event, people = await setup_silvester(flow)
    flow.act_as(leitung)
    options = [{"code": f"plan-{letter}", "label": f"Plan {letter.upper()}"} for letter in "abc"]
    poll = (await flow.post(f"/api/admin/events/{event['id']}/polls",
                            json={"question": "Wo?", "options": options, "location_key": "rodeln", "max_choices": 2})).json()
    flow.act_as(people["paula"])
    assert (await flow.put(f"/api/events/{event['id']}/polls/{poll['id']}/vote", json={"choices": ["plan-a", "plan-b"]})).status_code == 200
    flow.act_as(people["max"])
    assert (await flow.put(f"/api/events/{event['id']}/polls/{poll['id']}/vote", json={"choices": ["plan-b"]})).status_code == 200
    done = await act(flow, leitung, event, action="cancel_plan", location_key="rodeln", plan_key="plan-b", reason="Lift zu")
    assert done.json()["votes_removed"] == 2 and done.json()["revote"]["notified"] == 2
    rows = await flow.db.event_poll_votes.find({"poll_id": poll["id"]}, {"_id": 0}).to_list(10)
    assert [row["choices"] for row in rows] == [["plan-a"]]


# --------------------------------------------------------------------------- P5
@pytest.mark.asyncio
async def test_p5_who_only_came_for_the_dropped_site_gets_an_own_sentence(flow):
    leitung, event, people = await setup_silvester(flow)
    preview = (await act(flow, leitung, event, action="cancel_site", location_key="party", reason="Sturm", dry_run=True)).json()
    assert preview["only_here"] == 1 and preview["recipients"] == 3
    assert (await act(flow, leitung, event, action="cancel_site", location_key="party", reason="Sturm")).status_code == 200
    otto = await flow.db.notifications.find_one({"user_id": people["otto"]["id"], "kind": "event_message"}, {"_id": 0})
    assert "Der Teil, zu dem du kommen wolltest, fällt aus. Kommst du trotzdem zu Rodeln?" in otto["body"]
    paula = await flow.db.notifications.find_one({"user_id": people["paula"]["id"], "kind": "event_message"}, {"_id": 0})
    assert "Der Teil, zu dem du kommen wolltest" not in paula["body"]
    reg = await flow.db.event_registrations.find_one({"user_id": people["otto"]["id"]}, {"_id": 0})
    assert reg["skipped_locations"] == ["rodeln"]


# --------------------------------------------------------------------------- P6
@pytest.mark.asyncio
async def test_p6_several_sites_with_plans_need_an_own_start(flow):
    leitung = await base.person(flow, "leitung", role="tournament_admin")
    flow.act_as(leitung)
    locations = base.sites()
    locations[1] = {**locations[1], "start_date": None, "end_date": None, "door_time": None}
    response = await flow.post("/api/events", json={"name": "S", "start_date": at(14), "locations": locations})
    assert response.status_code == 400 and "eigenen Beginn" in response.json()["detail"]
    assert "Silvesterparty" in response.json()["detail"]


# --------------------------------------------------------------------------- P7
@pytest.mark.asyncio
async def test_p7_the_minimum_deadline_must_stay_before_the_new_start(flow):
    leitung, event, _people = await setup_silvester(flow)
    assert (await act(flow, leitung, event, action="cancel_site", location_key="rodeln", reason="Sturm")).status_code == 200
    flow.act_as(leitung)
    set_minimum = await flow.patch(f"/api/events/{event['id']}", json={"min_registrations": {"count": 2, "deadline": at(16)}})
    assert set_minimum.status_code == 200, set_minimum.text
    preview = (await act(flow, leitung, event, action="reopen_site", location_key="rodeln", dry_run=True)).json()
    assert "Frist der Mindestanzahl" in preview["minimum_problem"]
    refused = await act(flow, leitung, event, action="reopen_site", location_key="rodeln")
    assert refused.status_code == 409 and "Frist" in refused.json()["detail"]
    assert (await stored(flow, event))["locations"][0]["status"] == "cancelled"


@pytest.mark.asyncio
async def test_p7_the_shortfall_job_says_so_when_the_deadline_was_after_the_start(flow, caplog):
    from services import event_minimum
    from models import now_utc

    now = now_utc()
    await flow.db.events.insert_one({"id": "ev-late", "name": "Spät", "status": "registration_open", "has_registration": True,
                                     "start_date": (now - timedelta(minutes=30)).isoformat(),
                                     "min_registrations": {"count": 5, "deadline": (now - timedelta(minutes=5)).isoformat()}})
    with caplog.at_level(logging.WARNING, logger="tls.events.minimum"):
        await event_minimum.shortfall_sweep(flow.db, now)
    assert any("Frist lag nach dem Beginn" in record.getMessage() for record in caplog.records)


# --------------------------------------------------------------------------- Gleichzeitig an zwei Standorten
@pytest.mark.asyncio
async def test_two_actions_at_two_sites_at_once_both_tell_their_people(flow, monkeypatch):
    from services import event_site_actions, event_sites

    leitung, event, people = await setup_silvester(flow)
    original = event_sites.write_places
    raced = {}

    async def other_first(db, event_doc, places, **kwargs):
        if not raced:
            raced["done"] = True
            await event_site_actions.run(flow.db, await stored(flow, event),
                                         {"action": "cancel_plan", "location_key": "rodeln", "plan_key": "plan-c", "reason": "zu weit",
                                          "notify": True}, leitung)
        return await original(db, event_doc, places, **kwargs)

    monkeypatch.setattr(event_sites, "write_places", other_first)
    result = await event_site_actions.run(flow.db, await stored(flow, event),
                                          {"action": "cancel_site", "location_key": "party", "reason": "Sturm"}, leitung)
    assert result["dropped"] is True
    doc = await stored(flow, event)
    assert doc["site_round"] == 2 and doc["locations"][0]["plans"][2]["status"] == "cancelled" and doc["locations"][1]["status"] == "cancelled"
    keys = {note["meta"]["dedupe_key"].rsplit(":", 1)[0] for note in await flow.db.notifications.find({"kind": "event_message"}, {"_id": 0}).to_list(20)}
    assert keys == {f"event-site:{event['id']}:1", f"event-site:{event['id']}:2"}


@pytest.mark.asyncio
async def test_a_stale_preview_round_is_refused_under_the_lock(flow):
    leitung, event, _people = await setup_silvester(flow)
    await site_poll(flow, leitung, event)
    assert (await act(flow, leitung, event, action="cancel_plan", location_key="rodeln", plan_key="plan-c", reason="x")).status_code == 200
    stale = await act(flow, leitung, event, action="cancel_plan", location_key="rodeln", plan_key="plan-b", reason="y", expected_round=0)
    assert stale.status_code == 409 and "neu laden" in stale.json()["detail"]


# --------------------------------------------------------------------------- Kleinigkeiten
@pytest.mark.asyncio
async def test_small_rules(flow):
    leitung, event, people = await setup_silvester(flow)
    # Plan absagen informiert nur, wer zum Standort kommt.
    done = await act(flow, leitung, event, action="cancel_plan", location_key="rodeln", plan_key="plan-b", reason="Lift", notify=True)
    told = {note["user_id"] for note in await flow.db.notifications.find({"kind": "event_message"}, {"_id": 0}).to_list(10)}
    assert done.status_code == 200 and people["otto"]["id"] not in told and len(told) == 2
    # Festlegen auf den schon festgelegten Plan: 409, keine neue Runde.
    assert (await act(flow, leitung, event, action="choose_plan", location_key="rodeln", plan_key="plan-a")).status_code == 200
    round_now = (await stored(flow, event))["site_round"]
    again = await act(flow, leitung, event, action="choose_plan", location_key="rodeln", plan_key="plan-a")
    assert again.status_code == 409 and (await stored(flow, event))["site_round"] == round_now
    # Abstimmung für einen festgelegten Standort: 409 mit Hinweis.
    flow.act_as(leitung)
    options = [{"code": "plan-a", "label": "A"}, {"code": "plan-c", "label": "C"}]
    poll = await flow.post(f"/api/admin/events/{event['id']}/polls", json={"question": "Wo?", "options": options, "location_key": "rodeln"})
    assert poll.status_code == 409 and "schon ein Plan festgelegt" in poll.json()["detail"]
    # Absage zurücknehmen holt nur einen Standort zurück, den die Pläne abgesagt haben - nicht einen, den die Leitung absagte.
    assert (await act(flow, leitung, event, action="cancel_site", location_key="rodeln", reason="Sturm")).status_code == 200
    back = await act(flow, leitung, event, action="reopen_plan", location_key="rodeln", plan_key="plan-b")
    assert back.status_code == 200 and back.json()["reopened"] is False
    assert (await stored(flow, event))["locations"][0]["cancelled_by"] == "lead"


@pytest.mark.asyncio
async def test_a_new_door_time_alone_needs_a_message(flow):
    leitung, event, _people = await setup_silvester(flow)
    doc = await stored(flow, event)
    places = doc["locations"]
    places[0]["plans"][1]["start_date"] = base.at(14)
    places[0]["plans"][1]["door_time"] = base.at(13)
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"locations": places}})
    preview = (await act(flow, leitung, event, action="choose_plan", location_key="rodeln", plan_key="plan-b", dry_run=True)).json()
    assert preview["changes"]["time_changed"] is True and preview["must_notify"] is True


@pytest.mark.asyncio
async def test_a_calendar_day_at_a_cancelled_site_disappears(flow):
    leitung = await base.person(flow, "leitung", role="tournament_admin")
    flow.act_as(leitung)
    day1, day2 = base.DAY, base.DAY + timedelta(days=1)
    locations = [{"key": "halle", "name": "Halle", "city": "Telfs", "start_date": at(10), "end_date": at(18)},
                 {"key": "garten", "name": "Garten", "city": "Telfs", "start_date": at(10, next_day=True), "end_date": at(18, next_day=True)}]
    days = [{"date": day1.isoformat(), "start": "10:00", "end": "18:00", "location_key": "halle"},
            {"date": day2.isoformat(), "start": "10:00", "end": "18:00", "location_key": "garten"}]
    event = (await flow.post("/api/events", json={"name": "Zwei Tage", "status": "scheduled", "visibility": "public",
                                                  "locations": locations, "days": days})).json()
    assert (await act(flow, leitung, event, action="cancel_site", location_key="halle", reason="Wasserschaden")).status_code == 200
    flow.act_as(None)
    calendar = (await flow.get("/api/calendar")).json()
    mine = [item for item in calendar["items"] if item.get("event_id") == event["id"]]
    assert [item["location"] for item in mine] == ["Garten"]


@pytest.mark.asyncio
async def test_closing_twice_sends_the_poll_notice_once(flow):
    leitung, event, people = await setup_silvester(flow)
    poll = await site_poll(flow, leitung, event)
    assert (await vote(flow, people["paula"], event, poll, "plan-c")).status_code == 200
    flow.act_as(leitung)
    for _ in range(2):
        assert (await flow.post(f"/api/admin/events/{event['id']}/polls/{poll['id']}/close")).status_code == 200
    # Lesen nach dem Ende (Seite, Verwaltung) schickt auch nichts doppelt.
    await flow.get(f"/api/admin/events/{event['id']}/polls")
    assert len(await notes_with(flow, "Abgestimmt")) == 2


# --------------------------------------------------------------------------- Nachprüfung: Zustellung
NOTICE = {"round": 5, "location_key": "rodeln", "plan_key": "plan-c", "title": "Rodeln: abgestimmt",
          "message": "Abgestimmt: Rodeln findet als Plan C statt.", "starts_at": None, "sending_at": None}


async def with_notice(flow, event, *, chosen="plan-c", **overrides):
    doc = await stored(flow, event)
    places = doc["locations"]
    places[0].update(chosen_plan=chosen, chosen_by="poll")
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"locations": places, "site_notices": [{**NOTICE, **overrides}]}})


@pytest.mark.asyncio
async def test_a_claimed_notice_is_sent_by_one_run_only(flow):
    """Zwei Zustellungen „gleichzeitig“: Die erste hält die Frist (``sending_at``), die zweite geht leer aus. Erst nach Ablauf
    der Frist darf ein anderer Lauf - und auch dann geht je Person genau eine Nachricht hinaus."""
    from models import now_utc
    from services import event_site_actions

    leitung, event, people = await setup_silvester(flow)
    await with_notice(flow, event, sending_at=now_utc().isoformat())
    assert await event_site_actions.deliver_notices(flow.db, event["id"]) == 0
    assert len(await notes_with(flow, "Abgestimmt")) == 0 and (await stored(flow, event))["site_notices"]
    # Der erste Lauf hing: nach der Frist übernimmt der nächste.
    stale = (now_utc() - timedelta(seconds=event_site_actions.NOTICE_LEASE_SECONDS + 5)).isoformat()
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"site_notices.0.sending_at": stale}})
    assert await event_site_actions.deliver_notices(flow.db, event["id"]) == 2
    await with_notice(flow, event)   # dieselbe Runde noch einmal (Wiederholung nach Absturz)
    await event_site_actions.deliver_notices(flow.db, event["id"])
    notes = await notes_with(flow, "Abgestimmt")
    assert sorted(note["user_id"] for note in notes) == sorted([people["paula"]["id"], people["max"]["id"]])
    assert all(note["meta"].get("unique_dedupe") is True for note in notes)


@pytest.mark.asyncio
async def test_an_outdated_notice_is_dropped(flow):
    from services import event_site_actions

    leitung, event, _people = await setup_silvester(flow)
    # Inzwischen gilt ein anderer Plan: die Nachricht über Plan C wäre falsch.
    await with_notice(flow, event, chosen="plan-a")
    assert await event_site_actions.deliver_notices(flow.db, event["id"]) == 0
    assert not (await stored(flow, event)).get("site_notices") and len(await notes_with(flow, "Abgestimmt")) == 0


@pytest.mark.asyncio
async def test_cancelling_the_winner_of_an_unfrozen_poll_sends_no_outdated_vote_message(flow):
    """Frist vorbei, noch nicht eingefroren - die Leitung sagt genau den Sieger ab: Das Einfrieren legt „Abgestimmt: Plan C“
    ab, der Schritt sagt C danach ab. Die Nachricht über C geht nicht hinaus, nur die der Leitung."""
    from models import now_utc

    leitung, event, people = await setup_silvester(flow)
    poll = await site_poll(flow, leitung, event)
    assert (await vote(flow, people["paula"], event, poll, "plan-c")).status_code == 200
    # Die Stimme kam vor der Frist, die Frist ist seit fünf Minuten vorbei.
    await flow.db.event_poll_votes.update_many({"poll_id": poll["id"]}, {"$set": {"voted_at": (now_utc() - timedelta(minutes=10)).isoformat()}})
    await flow.db.event_polls.update_one({"id": poll["id"]}, {"$set": {"closes_at": (now_utc() - timedelta(minutes=5)).isoformat()}})
    done = await act(flow, leitung, event, action="cancel_plan", location_key="rodeln", plan_key="plan-c", reason="Lift zu", notify=True)
    assert done.status_code == 200, done.text
    assert (await flow.db.event_polls.find_one({"id": poll["id"]}, {"_id": 0}))["final_result"]["winner"] == "plan-c"
    doc = await stored(flow, event)
    assert not doc.get("site_notices") and doc["locations"][0].get("chosen_plan") != "plan-c"
    assert len(await notes_with(flow, "Abgestimmt")) == 0
    assert len(await notes_with(flow, "Plan C .*fällt aus")) == 2
