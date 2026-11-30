"""Standorte mit Plänen A/B/C (#2636) am Beispiel Silvester: Rodeln (Pläne A, B, C - Abstimmung) und Party im
Vereinsheim (fix). Die Leitung sagt Pläne ab, legt fest oder sagt den ganzen Standort ab - die Zeit rückt nach.

- Plan absagen mit Stimmen: wer dafür gestimmt hat, bekommt eine Nachricht und stimmt neu ab; gewertet wird nur unter
  den übrigen Plänen.
- Alle Pläne abgesagt: Rodeln entfällt, Beginn und Ende kommen aus den übrigen Standorten - auf der Seite, im Kalender,
  in der ICS-Datei, in der Verwaltung und in der Nachricht dieselbe Zeit.
- Plan mit eigener Uhrzeit festgelegt: die Event-Zeit folgt.
- Standort abgewählt („komme nur zur Party“): keine Stimme über die Rodel-Pläne, die Zählung je Standort stimmt.
- Altes Event mit Event-weiten Plänen (#2613): unverändert.
- Gleichzeitiges Absagen und Abstimmen: konsistent.

Namen, Orte und Zeiten sind erfunden; es wird nichts echt verschickt.
"""
import asyncio
import pathlib
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import now_utc  # noqa: E402

VIENNA = ZoneInfo("Europe/Vienna")
DAY = (now_utc() + timedelta(days=40)).astimezone(VIENNA).date()


def at(hour: int, minute: int = 0, *, next_day: bool = False) -> str:
    day = DAY + timedelta(days=1) if next_day else DAY
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=VIENNA).isoformat()


def same(a, b) -> bool:
    return datetime.fromisoformat(str(a)).astimezone(timezone.utc) == datetime.fromisoformat(str(b)).astimezone(timezone.utc)


RODEL_PLANS = [
    {"name": "Rodelbahn Hochegg", "address": "Hocheggweg 1", "postal_code": "6410", "city": "Telfs", "note": "Treffpunkt Parkplatz"},
    {"name": "Rodelbahn Gaisalm", "address": "Gaisweg 5", "postal_code": "6410", "city": "Telfs"},
    # Plan C mit eigener Uhrzeit: weiter weg, darum später.
    {"name": "Rodelbahn Kühtai", "city": "Kühtai", "start_date": at(15), "end_date": at(18)},
]


def sites(plans=RODEL_PLANS):
    return [
        {"key": "rodeln", "name": "Rodeln", "start_date": at(14), "end_date": at(17), "door_time": at(13, 30), "plans": plans},
        {"key": "party", "name": "Silvesterparty", "address": "Dorfstraße 1", "postal_code": "6410", "city": "Telfs",
         "start_date": at(19), "end_date": at(2, next_day=True), "door_time": at(18, 30)},
    ]


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    # Die Sperre je Abstimmung braucht den eindeutigen Index - wie in der Produktion (init_indexes).
    await instance.db.mutation_locks.create_index("resource", unique=True)
    try:
        yield instance
    finally:
        await shutdown()


async def person(flow, name, *, role="player"):
    user = await flow.add_user(role=role, name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"email": f"{name}@lionsquad-test.at"}})
    user["email"] = f"{name}@lionsquad-test.at"
    return user


async def setup_silvester(flow, *, skip_otto=True):
    """Paula und Max kommen zu allem, Otto nur zur Party; Max bringt eine Begleitperson mit."""
    leitung = await person(flow, "leitung", role="tournament_admin")
    flow.act_as(leitung)
    payload = {"name": "Silvester", "status": "registration_open", "visibility": "public", "has_registration": True,
               "allow_companions": True, "max_companions_per_registration": 2,
               "start_date": at(14), "end_date": at(2, next_day=True), "door_time": at(13, 30), "locations": sites()}
    response = await flow.post("/api/events", json=payload)
    assert response.status_code == 200, response.text
    event = response.json()
    people = {name: await person(flow, name) for name in ("paula", "max", "otto")}
    for name, user in people.items():
        flow.act_as(user)
        body = {"companion_count": 1 if name == "max" else 0}
        if name == "otto" and skip_otto:
            body["skipped_locations"] = ["rodeln"]
        registered = await flow.post(f"/api/events/{event['id']}/registrations", json=body)
        assert registered.status_code == 200, registered.text
    return leitung, event, people


async def stored(flow, event):
    return await flow.db.events.find_one({"id": event["id"]}, {"_id": 0})


async def act(flow, leitung, event, **body):
    flow.act_as(leitung)
    return await flow.post(f"/api/admin/events/{event['id']}/sites/action", json=body)


async def site_poll(flow, leitung, event):
    flow.act_as(leitung)
    options = [{"code": f"plan-{letter}", "label": f"Plan {letter.upper()}"} for letter in "abc"]
    response = await flow.post(f"/api/admin/events/{event['id']}/polls",
                               json={"question": "Wo rodeln wir?", "options": options, "location_key": "rodeln"})
    assert response.status_code == 200, response.text
    return response.json()


async def vote(flow, user, event, poll, choice):
    flow.act_as(user)
    return await flow.put(f"/api/events/{event['id']}/polls/{poll['id']}/vote", json={"choices": [choice]})


# --------------------------------------------------------------------------- Hinterlegen
@pytest.mark.asyncio
async def test_sites_with_plans_are_saved_and_shown_as_a_schedule(flow):
    _leitung, event, _people = await setup_silvester(flow)
    doc = await stored(flow, event)
    rodeln, party = doc["locations"]
    assert [plan["key"] for plan in rodeln["plans"]] == ["plan-a", "plan-b", "plan-c"]
    assert all(plan["status"] == "open" for plan in rodeln["plans"]) and rodeln["status"] == "active"
    assert party["plans"] == [] and party["status"] == "active"
    # Der erste Standort mit Plan A steht in den Ortsfeldern - Listen, Kalender und App lesen sie.
    assert (doc["location"], doc["address"]) == ("Rodelbahn Hochegg", "Hocheggweg 1")
    assert same(doc["start_date"], at(14)) and "planned_times" not in doc

    flow.act_as(None)
    page = (await flow.get(f"/api/events/{event['slug']}")).json()
    first, second = page["locations"]
    assert first["has_plans"] and first["current_plan"] == "plan-a" and first["decided"] is False
    assert [(plan["label"], plan["status"]) for plan in first["plans"]] == [("Plan A", "open"), ("Plan B", "open"), ("Plan C", "open")]
    assert first["plans"][2]["own_time"] is True and first["address_line"] == "Hocheggweg 1, 6410 Telfs"
    assert second["name"] == "Silvesterparty" and second["has_plans"] is False and second["cancelled"] is False
    assert "site_round" not in page and "planned_times" not in page


@pytest.mark.asyncio
async def test_invalid_site_plans_and_skips_are_refused(flow):
    leitung = await person(flow, "leitung", role="tournament_admin")
    flow.act_as(leitung)
    one = await flow.post("/api/events", json={"name": "Silvester", "locations": sites(RODEL_PLANS[:1])})
    assert one.status_code == 400 and "mindestens zwei" in one.json()["detail"]
    wrong = await flow.post("/api/events", json={"name": "Silvester", "locations": sites([RODEL_PLANS[0], {**RODEL_PLANS[1], "start_date": at(16), "end_date": at(9)}, RODEL_PLANS[2]])})
    assert wrong.status_code == 400 and "Ende" in wrong.json()["detail"]
    _leitung, event, people = await setup_silvester(flow)
    flow.act_as(people["paula"])
    await flow.delete(f"/api/events/{event['id']}/registrations/me")
    everything = await flow.post(f"/api/events/{event['id']}/registrations", json={"skipped_locations": ["rodeln", "party"]})
    assert everything.status_code == 400 and "Mindestens einen" in everything.json()["detail"]
    unknown = await flow.post(f"/api/events/{event['id']}/registrations", json={"skipped_locations": ["mond"]})
    assert unknown.status_code == 400


# --------------------------------------------------------------------------- Plan absagen mit Stimmen
@pytest.mark.asyncio
async def test_cancelling_a_plan_with_votes_tells_the_voters_and_counts_only_the_other_plans(flow):
    leitung, event, people = await setup_silvester(flow)
    poll = await site_poll(flow, leitung, event)
    assert poll["site_poll"] is True and poll["place_plan_poll"] is False
    assert (await vote(flow, people["paula"], event, poll, "plan-b")).status_code == 200
    assert (await vote(flow, people["max"], event, poll, "plan-b")).status_code == 200

    preview = await act(flow, leitung, event, action="cancel_plan", location_key="rodeln", plan_key="plan-b",
                        reason="Lift außer Betrieb", dry_run=True)
    assert preview.status_code == 200, preview.text
    assert preview.json()["voters"] == 2 and preview.json()["must_notify"] is False
    done = await act(flow, leitung, event, action="cancel_plan", location_key="rodeln", plan_key="plan-b",
                     reason="Lift außer Betrieb", expected_round=preview.json()["round"])
    assert done.status_code == 200, done.text
    assert done.json()["votes_removed"] == 2 and done.json()["revote"]["notified"] == 2

    notes = await flow.db.notifications.find({"title": {"$regex": "neu abstimmen"}}, {"_id": 0}).to_list(10)
    assert sorted(note["user_id"] for note in notes) == sorted([people["paula"]["id"], people["max"]["id"]])
    assert all("Plan B" in note["body"] and "Lift außer Betrieb" in note["body"] for note in notes)

    # Neu wählen: Plan B geht nicht mehr, Plan A schon. Die Seite zeigt B gesperrt, mit Grund.
    again = await vote(flow, people["paula"], event, poll, "plan-b")
    assert again.status_code == 409 and "abgesagt" in again.json()["detail"]
    assert (await vote(flow, people["paula"], event, poll, "plan-a")).status_code == 200
    page = (await flow.get(f"/api/events/{event['slug']}")).json()
    shown = next(item for item in page["polls"] if item["id"] == poll["id"])
    assert [option["code"] for option in shown["options"]] == ["plan-a", "plan-c"]
    assert shown["cancelled_options"] == [{"code": "plan-b", "label": "Plan B", "reason": "Lift außer Betrieb"}]
    assert shown["rights"][0]["state"] == "used" and shown["rights"][0]["choices"] == ["plan-a"]
    assert page["locations"][0]["plans"][1]["cancelled"] is True

    flow.act_as(leitung)
    admin = (await flow.get(f"/api/admin/events/{event['id']}/polls")).json()[0]
    assert {row["code"]: row["count"] for row in admin["result"]["counts"]} == {"plan-a": 1, "plan-c": 0}
    assert admin["result"]["winner"] == "plan-a"
    # Beenden: die Abstimmung entscheidet den Standort, ohne dass die Leitung etwas tun muss.
    assert (await flow.post(f"/api/admin/events/{event['id']}/polls/{poll['id']}/close")).status_code == 200
    rodeln = (await stored(flow, event))["locations"][0]
    assert (rodeln["chosen_plan"], rodeln["chosen_by"]) == ("plan-a", "poll")


# --------------------------------------------------------------------------- Alle Pläne abgesagt
@pytest.mark.asyncio
async def test_all_plans_cancelled_drops_the_site_and_the_time_moves_everywhere(flow):
    leitung, event, people = await setup_silvester(flow)
    # Plan C (eigene Zeit) und A fallen weg - B gilt jetzt, die Zeit bleibt: keine Pflicht-Nachricht, niemand bekommt etwas.
    for plan in ("plan-c", "plan-a"):
        response = await act(flow, leitung, event, action="cancel_plan", location_key="rodeln", plan_key=plan, reason="zu wenig Schnee")
        assert response.status_code == 200, response.text
        assert response.json()["changes"]["time_changed"] is False
    assert await flow.db.notifications.count_documents({"kind": "event_message"}) == 0
    assert (await stored(flow, event))["location"] == "Rodelbahn Gaisalm"

    preview = (await act(flow, leitung, event, action="cancel_plan", location_key="rodeln", plan_key="plan-b",
                         reason="zu wenig Schnee", dry_run=True)).json()
    assert preview["dropped"] is True and preview["must_notify"] is True and preview["recipients"] == 3
    assert preview["message"].startswith("Rodeln fällt aus: zu wenig Schnee.") and "19:00" in preview["message"]
    assert "Silvesterparty" in preview["message"]
    text = "Rodeln fällt aus, wir starten um 19 Uhr im Vereinsheim."
    done = await act(flow, leitung, event, action="cancel_plan", location_key="rodeln", plan_key="plan-b",
                     reason="zu wenig Schnee", message=text)
    assert done.status_code == 200, done.text
    assert done.json()["dropped"] is True and done.json()["notice"]["notified"] == 3
    assert same(done.json()["start_date"], at(19)) and same(done.json()["end_date"], at(2, next_day=True))

    doc = await stored(flow, event)
    assert same(doc["start_date"], at(19)) and same(doc["door_time"], at(18, 30))
    assert same(doc["planned_times"]["start_date"], at(14))
    assert (doc["location"], doc["address"]) == ("Silvesterparty", "Dorfstraße 1")
    assert doc["locations"][0]["status"] == "cancelled" and "zu wenig Schnee" in doc["locations"][0]["cancel_reason"]

    notes = await flow.db.notifications.find({"kind": "event_message"}, {"_id": 0}).to_list(10)
    assert len(notes) == 3 and all(note["body"] == text for note in notes)
    assert await flow.db.mail_jobs.count_documents({"template_key": "event_message"}) == 3

    # Überall dieselbe Zeit: Seite (Countdown, Fakten), Kalender, ICS-Datei, Liste und Verwaltung.
    flow.act_as(None)
    page = (await flow.get(f"/api/events/{event['slug']}")).json()
    assert same(page["start_date"], at(19)) and page["location"] == "Silvesterparty"
    assert page["locations"][0]["cancelled"] is True and page["locations"][0]["cancel_reason"]
    calendar = (await flow.get("/api/calendar")).json()
    item = next(entry for entry in calendar["items"] if entry["id"] == event["id"])
    assert same(item["start"], at(19)) and item["location"] == "Silvesterparty, Telfs"
    ics = (await flow.get(f"/api/calendar/events/{event['slug']}.ics")).text
    start_utc = datetime.fromisoformat(at(19)).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    assert start_utc in ics or datetime.fromisoformat(at(19)).strftime("%Y%m%dT%H%M%S") in ics
    listed = (await flow.get("/api/events", params={"compact": True})).json()
    rows = listed["items"] if isinstance(listed, dict) else listed
    assert same(next(row for row in rows if row["id"] == event["id"])["start_date"], at(19))

    # „Findet doch statt“: Die geplante Zeit kommt zurück, die Ableitung endet.
    reopened = await act(flow, leitung, event, action="reopen_plan", location_key="rodeln", plan_key="plan-a")
    assert reopened.status_code == 200 and reopened.json()["reopened"] is True
    doc = await stored(flow, event)
    assert same(doc["start_date"], at(14)) and doc["planned_times"] is None and doc["location"] == "Rodelbahn Hochegg"


@pytest.mark.asyncio
async def test_the_last_site_cannot_be_cancelled_and_a_reason_is_needed(flow):
    leitung, event, _people = await setup_silvester(flow)
    no_reason = await act(flow, leitung, event, action="cancel_site", location_key="rodeln")
    assert no_reason.status_code == 400 and "Grund" in no_reason.json()["detail"]
    assert (await act(flow, leitung, event, action="cancel_site", location_key="rodeln", reason="Sturm")).status_code == 200
    last = await act(flow, leitung, event, action="cancel_site", location_key="party", reason="Sturm")
    assert last.status_code == 409 and "ganze Event" in last.json()["detail"]
    stale = await act(flow, leitung, event, action="reopen_site", location_key="rodeln", expected_round=0)
    assert stale.status_code == 409 and "neu laden" in stale.json()["detail"]


# --------------------------------------------------------------------------- Plan mit eigener Zeit
@pytest.mark.asyncio
async def test_choosing_a_plan_with_its_own_time_moves_the_event_time(flow):
    leitung, event, people = await setup_silvester(flow)
    preview = (await act(flow, leitung, event, action="choose_plan", location_key="rodeln", plan_key="plan-c", dry_run=True)).json()
    assert preview["changes"]["time_changed"] is True and preview["must_notify"] is True
    # Nur wer zum Rodeln kommt, erfährt es - Otto kommt nur zur Party.
    assert preview["recipients"] == 2 and "Plan C" in preview["message"]
    done = await act(flow, leitung, event, action="choose_plan", location_key="rodeln", plan_key="plan-c")
    assert done.status_code == 200, done.text
    doc = await stored(flow, event)
    assert same(doc["start_date"], at(15)) and same(doc["end_date"], at(2, next_day=True)) and doc["door_time"] is None
    assert doc["location"] == "Rodelbahn Kühtai" and doc["locations"][0]["chosen_by"] == "lead"
    notes = await flow.db.notifications.find({"kind": "event_message"}, {"_id": 0}).to_list(10)
    assert sorted(note["user_id"] for note in notes) == sorted([people["paula"]["id"], people["max"]["id"]])
    flow.act_as(None)
    page = (await flow.get(f"/api/events/{event['slug']}")).json()
    assert page["locations"][0]["decided"] is True and page["locations"][0]["current_plan"] == "plan-c"
    assert same(page["locations"][0]["start_date"], at(15))


# --------------------------------------------------------------------------- Standort abgewählt
@pytest.mark.asyncio
async def test_a_skipped_site_gives_no_vote_and_the_count_per_site_is_right(flow):
    leitung, event, people = await setup_silvester(flow)
    poll = await site_poll(flow, leitung, event)
    otto = await vote(flow, people["otto"], event, poll, "plan-a")
    assert otto.status_code == 403 and "Standort" in otto.json()["detail"]
    page = (await flow.get(f"/api/events/{event['slug']}")).json()
    shown = next(item for item in page["polls"] if item["id"] == poll["id"])
    assert shown["can_vote"] is False and shown["reason"] == "location_skipped"
    assert page["own_registration"]["skipped_locations"] == ["rodeln"]

    flow.act_as(leitung)
    admin = (await flow.get(f"/api/admin/events/{event['id']}")).json()
    counts = {site["key"]: site["attendance"] for site in admin["sites"]}
    # Rodeln: Paula, Max und seine Begleitung; Party: dazu Otto.
    assert counts["rodeln"] == {"registrations": 2, "people": 3, "waitlist": 0}
    assert counts["party"] == {"registrations": 3, "people": 4, "waitlist": 0}
    polls = (await flow.get(f"/api/admin/events/{event['id']}/polls")).json()
    assert polls[0]["eligible_count"] == 2

    # Otto kommt doch zum Rodeln: ab dann stimmt er mit.
    flow.act_as(people["otto"])
    changed = await flow.patch(f"/api/events/{event['id']}/registrations/me", json={"skipped_locations": []})
    assert changed.status_code == 200 and changed.json()["skipped_locations"] == []
    assert (await vote(flow, people["otto"], event, poll, "plan-a")).status_code == 200


# --------------------------------------------------------------------------- Altes Event
@pytest.mark.asyncio
async def test_an_old_event_with_event_wide_plans_runs_unchanged(flow):
    leitung = await person(flow, "leitung", role="tournament_admin")
    flow.act_as(leitung)
    plans = [{"name": "Rodelbahn Hochegg", "city": "Telfs"}, {"name": "Vereinsheim", "city": "Telfs"}]
    event = (await flow.post("/api/events", json={"name": "Altes Silvester", "status": "scheduled", "start_date": at(14),
                                                  "place_plans": plans})).json()
    switched = await flow.post(f"/api/admin/events/{event['id']}/place-plan", json={"key": "plan-b"})
    assert switched.status_code == 200 and switched.json()["changed"] is True
    doc = await stored(flow, event)
    assert doc["location"] == "Vereinsheim" and "site_round" not in doc and "planned_times" not in doc
    flow.act_as(None)
    page = (await flow.get(f"/api/events/{event['slug']}")).json()
    assert page["place_plan"]["label"] == "Plan B" and len(page["place_plans"]) == 2
    assert [place["name"] for place in page["locations"]] == ["Vereinsheim"] and page["locations"][0]["plans"] == []
    assert same(page["start_date"], at(14))


# --------------------------------------------------------------------------- Gleichzeitig
@pytest.mark.asyncio
async def test_a_vote_arriving_while_the_plan_is_cancelled_waits_and_is_refused(flow, monkeypatch):
    """Die Stimme kommt, während die Absage unter der Sperre der Abstimmung läuft: Sie wartet und sieht danach die Absage."""
    from services import event_polls, event_site_actions

    leitung, event, people = await setup_silvester(flow)
    poll = await site_poll(flow, leitung, event)
    assert (await vote(flow, people["max"], event, poll, "plan-b")).status_code == 200
    original = event_site_actions._apply_to_poll
    racing = {}

    async def with_vote_in_between(*args, **kwargs):
        racing["task"] = asyncio.create_task(event_polls.cast(flow.db, await stored(flow, event), poll["id"], people["paula"], ["plan-b"]))
        await asyncio.sleep(0.05)   # die Stimme wartet jetzt auf die Sperre
        return await original(*args, **kwargs)

    monkeypatch.setattr(event_site_actions, "_apply_to_poll", with_vote_in_between)
    result = await event_site_actions.run(flow.db, await stored(flow, event),
                                          {"action": "cancel_plan", "location_key": "rodeln", "plan_key": "plan-b", "reason": "Lift zu"}, leitung)
    assert result["votes_removed"] == 1
    with pytest.raises(event_polls.PollError) as refused:
        await racing["task"]
    assert refused.value.status == 409 and "abgesagt" in refused.value.detail
    assert await flow.db.event_poll_votes.count_documents({"poll_id": poll["id"], "choices": "plan-b"}) == 0
    told = {note["user_id"] for note in await flow.db.notifications.find({"title": {"$regex": "neu abstimmen"}}, {"_id": 0}).to_list(10)}
    assert told == {people["max"]["id"]}


@pytest.mark.asyncio
async def test_cancelling_and_voting_at_the_same_time_stays_consistent(flow):
    """Beides zugleich, ohne feste Reihenfolge: Keine Stimme für den abgesagten Plan bleibt, wer eine hatte, weiß es."""
    from services import event_polls, event_site_actions

    leitung, event, people = await setup_silvester(flow)
    poll = await site_poll(flow, leitung, event)
    assert (await vote(flow, people["max"], event, poll, "plan-b")).status_code == 200

    async def paula_votes():
        try:
            await event_polls.cast(flow.db, await stored(flow, event), poll["id"], people["paula"], ["plan-b"])
            return 200
        except event_polls.PollError as exc:
            return exc.status

    result, voted = await asyncio.gather(
        event_site_actions.run(flow.db, await stored(flow, event),
                               {"action": "cancel_plan", "location_key": "rodeln", "plan_key": "plan-b", "reason": "Lift zu"}, leitung),
        paula_votes(),
    )
    assert voted in (200, 409)
    assert await flow.db.event_poll_votes.count_documents({"poll_id": poll["id"], "choices": "plan-b"}) == 0
    told = {note["user_id"] for note in await flow.db.notifications.find({"title": {"$regex": "neu abstimmen"}}, {"_id": 0}).to_list(10)}
    assert people["max"]["id"] in told and (people["paula"]["id"] in told) == (voted == 200)
    assert result["votes_removed"] == len(told)
    stored_poll = await flow.db.event_polls.find_one({"id": poll["id"]}, {"_id": 0})
    assert [option.get("cancelled", False) for option in stored_poll["options"]] == [False, True, False]


@pytest.mark.asyncio
async def test_saving_the_form_keeps_the_state_and_refuses_removing_voted_plans(flow):
    leitung, event, _people = await setup_silvester(flow)
    assert (await act(flow, leitung, event, action="cancel_plan", location_key="rodeln", plan_key="plan-a", reason="Vereist")).status_code == 200
    # Eine Maske, die vor der Absage geöffnet wurde: Der Zustand bleibt, Texte ändern sich.
    form = sites()
    form[0]["plans"] = [{**plan, "key": f"plan-{letter}"} for plan, letter in zip(RODEL_PLANS, "abc")]
    form[0]["plans"][1]["note"] = "Neu: Parken beim Lift"
    flow.act_as(leitung)
    saved = await flow.patch(f"/api/events/{event['id']}", json={"locations": form})
    assert saved.status_code == 200, saved.text
    rodeln = (await stored(flow, event))["locations"][0]
    assert rodeln["plans"][0]["status"] == "cancelled" and rodeln["plans"][1]["note"] == "Neu: Parken beim Lift"
    # Mit Abstimmung über die Pläne wird ein Plan abgesagt, nicht entfernt.
    await site_poll_without(flow, leitung, event)
    form[0]["plans"] = form[0]["plans"][:2]
    removed = await flow.patch(f"/api/events/{event['id']}", json={"locations": form})
    assert removed.status_code == 409 and "absagen statt entfernen" in removed.json()["detail"]


async def site_poll_without(flow, leitung, event):
    """Eine Abstimmung nur über die offenen Pläne B und C (A ist abgesagt)."""
    flow.act_as(leitung)
    options = [{"code": "plan-b", "label": "Plan B"}, {"code": "plan-c", "label": "Plan C"}]
    response = await flow.post(f"/api/admin/events/{event['id']}/polls",
                               json={"question": "Wo rodeln wir?", "options": options, "location_key": "rodeln"})
    assert response.status_code == 200, response.text
    cancelled = await flow.post(f"/api/admin/events/{event['id']}/polls",
                                json={"question": "Und nochmal?", "options": [{"code": "plan-a", "label": "A"}, {"code": "plan-b", "label": "B"}],
                                      "location_key": "party"})
    assert cancelled.status_code == 400
    return response.json()
