"""Live-Abstimmung am Event-Abend (#1670): das Publikum stimmt am Handy ab, der TV zeigt die Balken.

- Arten: Spiel des Abends, Publikumsliebling, Beste Aktion (``audience``). Eine Live-Abstimmung wartet, bis die Leitung
  sie öffnet; vorher und nach dem Beenden nimmt sie keine Stimme an (Sperre).
- Eine Stimme je Person und Abstimmung - wer noch einmal abstimmt, ändert seine Stimme, zählt aber nur einmal.
- Eine Antwort kann eine Person nennen: Gewinnt sie mit klarer Mehrheit, zählt das für das Abzeichen „Vom Publikum
  gewählt“. Die Kennung steht nur in der Verwaltung, nie auf der Event-Seite oder am TV.
- Der TV braucht den Anzeige-Schlüssel des Events und zeigt nur Zahlen.

Namen sind erfunden; es wird nichts echt verschickt.
"""
import json
import pathlib
import sys
from contextlib import asynccontextmanager
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import now_utc  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def person(flow, name, *, role="player"):
    user = await flow.add_user(role=role, name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"email": f"{name}@lionsquad-test.at"}})
    return user


async def setup_event(flow):
    """Drei Angemeldete (anna, ben, cleo) und eine Person, die nicht dabei ist (fremd)."""
    leitung = await person(flow, "leitung", role="tournament_admin")
    flow.act_as(leitung)
    payload = {"name": "Winterabend", "status": "registration_open", "visibility": "public", "has_registration": True,
               "max_participants": 10, "location": "Vereinsheim", "start_date": (now_utc() + timedelta(days=3)).isoformat()}
    response = await flow.post("/api/events", json=payload)
    assert response.status_code == 200, response.text
    event = response.json()
    people = {name: await person(flow, name) for name in ("anna", "ben", "cleo", "fremd")}
    for name in ("anna", "ben", "cleo"):
        flow.act_as(people[name])
        response = await flow.post(f"/api/events/{event['id']}/registrations", json={"companion_count": 0})
        assert response.status_code == 200, response.text
    return leitung, event, people


async def create_live(flow, leitung, event, *, audience="crowd_favourite", options=None, **extra):
    flow.act_as(leitung)
    body = {"question": "", "audience": audience,
            "options": options or [{"label": "Anna"}, {"label": "Ben"}, {"label": "Cleo"}], **extra}
    return await flow.post(f"/api/admin/events/{event['id']}/polls", json=body)


async def vote(flow, user, event, poll, code):
    flow.act_as(user)
    return await flow.put(f"/api/events/{event['id']}/polls/{poll['id']}/vote", json={"choices": [code]})


async def admin_action(flow, leitung, event, poll, action):
    flow.act_as(leitung)
    return await flow.post(f"/api/admin/events/{event['id']}/polls/{poll['id']}/{action}")


def codes(poll):
    return {option["label"]: option["code"] for option in poll["options"]}


@pytest.mark.asyncio
async def test_live_poll_waits_for_the_lead_takes_one_vote_per_person_and_locks_after_close(flow):
    leitung, event, people = await setup_event(flow)
    response = await create_live(flow, leitung, event, max_choices=3, results_visibility="after_close")
    assert response.status_code == 200, response.text
    poll = response.json()
    # Eine Antwort je Person und Ergebnis live - egal, was die Maske schickt; ohne Frage heißt sie wie ihre Art.
    assert poll["status"] == "waiting" and poll["audience"] == "crowd_favourite"
    assert poll["question"] == "Publikumsliebling" and poll["audience_label"] == "Publikumsliebling"
    assert poll["max_choices"] == 1 and poll["results_visibility"] == "live" and poll["opened_at"] is None
    code = codes(poll)

    early = await vote(flow, people["anna"], event, poll, code["Ben"])
    assert early.status_code == 409 and "noch nicht geöffnet" in early.json()["detail"]
    assert await flow.db.event_poll_votes.count_documents({"poll_id": poll["id"]}) == 0

    opened = await admin_action(flow, leitung, event, poll, "open")
    assert opened.status_code == 200, opened.text
    assert opened.json()["status"] == "open" and opened.json()["opened_at"]
    assert await flow.db.audit_logs.count_documents({"action": "event.poll.open"}) == 1
    # Zweimal öffnen ändert nichts.
    assert (await admin_action(flow, leitung, event, poll, "open")).status_code == 200
    assert await flow.db.audit_logs.count_documents({"action": "event.poll.open"}) == 1

    assert (await vote(flow, people["anna"], event, poll, code["Ben"])).status_code == 200
    assert (await vote(flow, people["anna"], event, poll, code["Cleo"])).status_code == 200
    assert (await vote(flow, people["ben"], event, poll, code["Cleo"])).status_code == 200
    assert (await vote(flow, people["fremd"], event, poll, code["Ben"])).status_code == 403
    flow.act_as(people["cleo"])
    two = await flow.put(f"/api/events/{event['id']}/polls/{poll['id']}/vote", json={"choices": [code["Anna"], code["Ben"]]})
    assert two.status_code == 400

    assert await flow.db.event_poll_votes.count_documents({"poll_id": poll["id"]}) == 2
    flow.act_as(leitung)
    admin = (await flow.get(f"/api/admin/events/{event['id']}/polls")).json()[0]
    counts = {row["label"]: row["count"] for row in admin["result"]["counts"]}
    assert counts == {"Anna": 0, "Ben": 0, "Cleo": 2} and admin["voters_count"] == 2

    closed = await admin_action(flow, leitung, event, poll, "close")
    assert closed.status_code == 200 and closed.json()["status"] == "closed"
    late = await vote(flow, people["cleo"], event, poll, code["Anna"])
    assert late.status_code == 409
    assert await flow.db.event_poll_votes.count_documents({"poll_id": poll["id"]}) == 2
    # Eine beendete Live-Abstimmung öffnet nicht wieder.
    assert (await admin_action(flow, leitung, event, poll, "open")).status_code == 409


@pytest.mark.asyncio
async def test_open_is_only_for_live_polls_and_bad_input_is_refused(flow):
    leitung, event, people = await setup_event(flow)
    flow.act_as(leitung)
    normal = await flow.post(f"/api/admin/events/{event['id']}/polls",
                             json={"question": "Welche Pizza?", "options": [{"label": "Margherita"}, {"label": "Salami"}]})
    assert normal.status_code == 200 and normal.json()["status"] == "open" and normal.json()["audience"] is None
    assert (await admin_action(flow, leitung, event, normal.json(), "open")).status_code == 400

    assert (await create_live(flow, leitung, event, audience="bestes_essen")).status_code == 400
    unknown = await create_live(flow, leitung, event, options=[{"label": "Anna", "user_id": "gibt-es-nicht"}, {"label": "Ben"}])
    assert unknown.status_code == 400
    same = people["anna"]["id"]
    doubled = [{"label": "Anna", "user_id": same}, {"label": "Anna (2)", "user_id": same}]
    twice = await create_live(flow, leitung, event, options=doubled)
    assert twice.status_code == 400

    poll = (await create_live(flow, leitung, event)).json()
    flow.act_as(leitung)
    more = await flow.patch(f"/api/admin/events/{event['id']}/polls/{poll['id']}", json={"max_choices": 2})
    assert more.status_code == 400
    hidden = await flow.patch(f"/api/admin/events/{event['id']}/polls/{poll['id']}", json={"results_visibility": "after_close"})
    assert hidden.status_code == 400


@pytest.mark.asyncio
async def test_live_poll_announces_itself_on_open_and_never_reminds(flow):
    from services import event_polls

    leitung, event, people = await setup_event(flow)
    closes = (now_utc() + timedelta(hours=1)).isoformat()
    response = await create_live(flow, leitung, event, notify=True, closes_at=closes, reminder_hours=3)
    assert response.status_code == 200, response.text
    poll = response.json()
    # Wartend kündigt sie sich nicht an - und eine Erinnerung gibt es bei einer Live-Abstimmung nie.
    assert poll["notice"] is None and poll["reminder_hours"] == 0
    assert await flow.db.notifications.count_documents({"kind": "event_message"}) == 0
    stored = await flow.db.event_polls.find_one({"id": poll["id"]}, {"_id": 0})
    assert event_polls.reminder_at({**stored, "reminder_hours": 3}) is None
    swept = await event_polls.reminder_sweep(flow.db)
    assert swept == {"polls": 0, "notified": 0}
    flow.act_as(leitung)
    remind = await flow.patch(f"/api/admin/events/{event['id']}/polls/{poll['id']}", json={"reminder_hours": 2})
    assert remind.status_code == 400

    opened = await admin_action(flow, leitung, event, poll, "open")
    assert opened.status_code == 200, opened.text
    assert opened.json()["notice"]["notified"] == 3
    notes = await flow.db.notifications.find({"kind": "event_message"}, {"_id": 0}).to_list(10)
    assert sorted(note["user_id"] for note in notes) == sorted(people[name]["id"] for name in ("anna", "ben", "cleo"))
    assert all("Jetzt live" in note["body"] for note in notes)
    # Zweimal öffnen kündigt nicht zweimal an.
    again = await admin_action(flow, leitung, event, poll, "open")
    assert again.status_code == 200
    assert await flow.db.notifications.count_documents({"kind": "event_message"}) == 3

    quiet = (await create_live(flow, leitung, event, audience="best_action")).json()
    assert (await admin_action(flow, leitung, event, quiet, "open")).json().get("notice") is None
    assert await flow.db.notifications.count_documents({"kind": "event_message"}) == 3


@pytest.mark.asyncio
async def test_clear_winner_counts_for_the_badge_a_tie_does_not(flow, monkeypatch):
    from services import achievement_queue
    from services.achievement_counters import REGISTRY, Context

    asked = []

    async def fake_request(user_ids, reason="", sources=None, **_kwargs):
        asked.append((list(user_ids), reason, set(sources or [])))

    monkeypatch.setattr(achievement_queue, "request_evaluation", fake_request)
    leitung, event, people = await setup_event(flow)
    options = [{"label": "Anna", "user_id": people["anna"]["id"]}, {"label": "Ben", "user_id": people["ben"]["id"]}]
    poll = (await create_live(flow, leitung, event, audience="best_action", options=options)).json()
    assert {row["name"] for row in poll["option_people"].values()} == {"anna", "ben"}
    code = codes(poll)
    # Öffentlich steht die Person hinter einer Antwort nirgends.
    flow.act_as(people["cleo"])
    page = (await flow.get(f"/api/events/{event['slug']}")).json()
    assert people["anna"]["id"] not in json.dumps(page["polls"])

    await admin_action(flow, leitung, event, poll, "open")
    for name in ("anna", "ben", "cleo"):
        assert (await vote(flow, people[name], event, poll, code["Anna"] if name != "ben" else code["Ben"])).status_code == 200
    await admin_action(flow, leitung, event, poll, "close")
    stored = await flow.db.event_polls.find_one({"id": poll["id"]}, {"_id": 0})
    assert stored["final_result"]["outcome"] == "winner" and stored["final_result"]["winner"] == code["Anna"]
    assert asked == [([people["anna"]["id"]], "event_audience_vote", {"event"})]
    assert await REGISTRY["audience_votes_won"].compute(Context(flow.db, people["anna"]["id"])) == 1
    assert await REGISTRY["audience_votes_won"].compute(Context(flow.db, people["ben"]["id"])) == 0

    tie = (await create_live(flow, leitung, event, audience="game_of_night", options=options)).json()
    code = codes(tie)
    await admin_action(flow, leitung, event, tie, "open")
    await vote(flow, people["anna"], event, tie, code["Anna"])
    await vote(flow, people["ben"], event, tie, code["Ben"])
    await admin_action(flow, leitung, event, tie, "close")
    assert len(asked) == 1
    assert await REGISTRY["audience_votes_won"].compute(Context(flow.db, people["anna"]["id"])) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("ended", ["completed", "results_published", "archived"])
async def test_ending_the_event_ends_the_running_live_poll_and_rewards_the_winner(flow, monkeypatch, ended):
    from services import achievement_queue
    from services.achievement_counters import REGISTRY, Context

    asked = []

    async def fake_request(user_ids, reason="", sources=None, **_kwargs):
        asked.append(list(user_ids))

    monkeypatch.setattr(achievement_queue, "request_evaluation", fake_request)
    leitung, event, people = await setup_event(flow)
    options = [{"label": "Anna", "user_id": people["anna"]["id"]}, {"label": "Ben", "user_id": people["ben"]["id"]}]
    running = (await create_live(flow, leitung, event, options=options)).json()
    waiting = (await create_live(flow, leitung, event, audience="best_action", options=options)).json()
    code = codes(running)
    await admin_action(flow, leitung, event, running, "open")
    for name in ("anna", "cleo"):
        assert (await vote(flow, people[name], event, running, code["Anna"])).status_code == 200

    # Die Leitung setzt das Event auf einen Endstand, ohne vorher „Jetzt beenden“ zu tippen.
    flow.act_as(leitung)
    response = await flow.put(f"/api/events/{event['id']}", json={"status": ended})
    assert response.status_code == 200, response.text
    stored = await flow.db.event_polls.find_one({"id": running["id"]}, {"_id": 0})
    assert stored["closed_at"] and stored["final_result"]["outcome"] == "winner"
    assert stored["final_result"]["winner_user_id"] == people["anna"]["id"]
    assert asked == [[people["anna"]["id"]]]
    assert await REGISTRY["audience_votes_won"].compute(Context(flow.db, people["anna"]["id"])) == 1
    # Die noch nicht geöffnete endet ohne Stimmen und ohne Gewinner.
    untouched = await flow.db.event_polls.find_one({"id": waiting["id"]}, {"_id": 0})
    assert untouched["closed_at"] and untouched["final_result"]["outcome"] != "winner"
    # Eine spätere Abmeldung verschiebt den Sieg nicht mehr.
    flow.act_as(people["cleo"])
    await flow.delete(f"/api/events/{event['id']}/registrations/me")
    again = await flow.db.event_polls.find_one({"id": running["id"]}, {"_id": 0})
    assert again["final_result"] == stored["final_result"]


@pytest.mark.asyncio
async def test_ending_the_event_waits_while_a_live_poll_is_locked(flow, monkeypatch):
    from services import event_poll_freeze

    monkeypatch.setattr(event_poll_freeze, "POLL_LOCK_WAIT", 0.05)
    leitung, event, _people = await setup_event(flow)
    poll = (await create_live(flow, leitung, event)).json()
    await admin_action(flow, leitung, event, poll, "open")
    # Ein anderer Worker hält die Sperre der Abstimmung (etwa eine Stimme, die gerade ankommt) - wie in der echten
    # Datenbank mit eindeutigem Index je Sperre.
    await flow.db.mutation_locks.create_index("resource", unique=True)
    await flow.db.mutation_locks.insert_one({"resource": f"event_poll:{poll['id']}", "owner": "anderer-worker",
                                             "expires_at": now_utc() + timedelta(minutes=5)})
    flow.act_as(leitung)
    busy = await flow.put(f"/api/events/{event['id']}", json={"status": "archived"})
    assert busy.status_code == 409 and "Gespeichert ist noch nichts" in busy.json()["detail"]
    assert (await flow.db.events.find_one({"id": event["id"]}))["status"] == "registration_open"
    assert (await flow.db.event_polls.find_one({"id": poll["id"]}))["closed_at"] is None
    await flow.db.mutation_locks.delete_many({"owner": "anderer-worker"})
    done = await flow.put(f"/api/events/{event['id']}", json={"status": "archived"})
    assert done.status_code == 200, done.text
    assert (await flow.db.event_polls.find_one({"id": poll["id"]}))["final_result"] is not None


@pytest.mark.asyncio
async def test_ending_the_event_ends_no_live_poll_while_another_is_locked(flow, monkeypatch):
    """Zwei Live-Abstimmungen, die zweite ist gesperrt: 409, und auch die erste läuft weiter - nichts ist festgeschrieben."""
    from services import event_poll_freeze

    monkeypatch.setattr(event_poll_freeze, "POLL_LOCK_WAIT", 0.05)
    leitung, event, people = await setup_event(flow)
    polls = sorted([(await create_live(flow, leitung, event)).json(),
                    (await create_live(flow, leitung, event, audience="best_action")).json()], key=lambda poll: poll["id"])
    for poll in polls:
        await admin_action(flow, leitung, event, poll, "open")
    await flow.db.mutation_locks.create_index("resource", unique=True)
    await flow.db.mutation_locks.insert_one({"resource": f"event_poll:{polls[1]['id']}", "owner": "anderer-worker",
                                             "expires_at": now_utc() + timedelta(minutes=5)})
    flow.act_as(leitung)
    busy = await flow.put(f"/api/events/{event['id']}", json={"status": "completed"})
    assert busy.status_code == 409 and "Gespeichert ist noch nichts" in busy.json()["detail"]
    assert (await flow.db.events.find_one({"id": event["id"]}))["status"] == "registration_open"
    for poll in polls:
        stored = await flow.db.event_polls.find_one({"id": poll["id"]}, {"_id": 0})
        assert stored.get("closed_at") is None and stored.get("final_result") is None
    # Die erste nimmt weiter Stimmen an, und ihre Sperre ist wieder frei.
    response = await vote(flow, people["anna"], event, polls[0], codes(polls[0])["Anna"])
    assert response.status_code == 200, response.text
    assert await flow.db.mutation_locks.count_documents({"resource": f"event_poll:{polls[0]['id']}"}) == 0


@pytest.mark.asyncio
async def test_a_failed_event_save_leaves_the_live_poll_running(flow, monkeypatch):
    """Die Sperren sind geholt, dann schlägt das Speichern fehl (jemand hat an den Standorten etwas geändert): Die
    Live-Abstimmung bleibt offen und lässt sich weiter beenden."""
    from services import event_polls

    leitung, event, people = await setup_event(flow)
    poll = (await create_live(flow, leitung, event)).json()
    await admin_action(flow, leitung, event, poll, "open")
    held = event_polls.live_polls_held

    @asynccontextmanager
    async def held_then_sites_change(db, event_id):
        async with held(db, event_id) as end:
            await db.events.update_one({"id": event_id}, {"$inc": {"site_round": 1}})  # ein anderer Worker war schneller
            yield end

    monkeypatch.setattr(event_polls, "live_polls_held", held_then_sites_change)
    flow.act_as(leitung)
    failed = await flow.put(f"/api/events/{event['id']}", json={"status": "completed", "locations": []})
    assert failed.status_code == 409 and "nicht gespeichert" in failed.json()["detail"]
    assert (await flow.db.events.find_one({"id": event["id"]}))["status"] == "registration_open"
    stored = await flow.db.event_polls.find_one({"id": poll["id"]}, {"_id": 0})
    assert stored.get("closed_at") is None and stored.get("final_result") is None
    response = await vote(flow, people["anna"], event, poll, codes(poll)["Anna"])
    assert response.status_code == 200, response.text
    monkeypatch.setattr(event_polls, "live_polls_held", held)
    flow.act_as(leitung)
    done = await flow.put(f"/api/events/{event['id']}", json={"status": "completed"})
    assert done.status_code == 200, done.text
    assert (await flow.db.event_polls.find_one({"id": poll["id"]}, {"_id": 0}))["final_result"]["outcome"] == "winner"


async def won_by_anna(flow, monkeypatch):
    """Anna gewinnt eine beendete Live-Abstimmung; ihre und Bens Antwort nennen die beiden."""
    from services import achievement_queue

    async def fake_request(*_args, **_kwargs):
        return None

    monkeypatch.setattr(achievement_queue, "request_evaluation", fake_request)
    leitung, event, people = await setup_event(flow)
    options = [{"label": "Anna", "user_id": people["anna"]["id"]}, {"label": "Ben", "user_id": people["ben"]["id"]}]
    poll = (await create_live(flow, leitung, event, options=options)).json()
    code = codes(poll)
    await admin_action(flow, leitung, event, poll, "open")
    for name in ("anna", "cleo"):
        await vote(flow, people[name], event, poll, code["Anna"])
    await admin_action(flow, leitung, event, poll, "close")
    return leitung, event, people, poll, code


@pytest.mark.asyncio
async def test_after_the_end_the_person_behind_an_answer_stays(flow, monkeypatch):
    """Review: Nach dem Ende verschiebt keine Änderung an den Antworten den Sieg auf jemand anderen."""
    from services.achievement_counters import REGISTRY, Context

    leitung, event, people, poll, code = await won_by_anna(flow, monkeypatch)
    stored = await flow.db.event_polls.find_one({"id": poll["id"]}, {"_id": 0})
    assert stored["final_result"]["winner_user_id"] == people["anna"]["id"]
    url = f"/api/admin/events/{event['id']}/polls/{poll['id']}"
    flow.act_as(leitung)
    swapped = [{"code": code["Anna"], "label": "Anna", "user_id": people["cleo"]["id"]},
               {"code": code["Ben"], "label": "Ben", "user_id": people["ben"]["id"]}]
    response = await flow.patch(url, json={"options": swapped})
    assert response.status_code == 409, response.text
    assert "bleibt" in response.json()["detail"]
    cleared = [{"code": code["Anna"], "label": "Anna", "user_id": None}, {"code": code["Ben"], "label": "Ben", "user_id": people["ben"]["id"]}]
    response = await flow.patch(url, json={"options": cleared})
    assert response.status_code == 409, response.text
    # Umbenennen geht weiter; ohne ``user_id`` bleibt die Person stehen, statt still herauszufallen.
    response = await flow.patch(url, json={"options": [{"code": code["Anna"], "label": "Anna (Siegerin)"}, {"code": code["Ben"], "label": "Ben"}]})
    assert response.status_code == 200, response.text
    assert {row["user_id"] for row in response.json()["option_people"].values()} == {people["anna"]["id"], people["ben"]["id"]}
    # Selbst wenn die Antworten in der Datenbank anders stünden: gezählt wird die Person aus dem eingefrorenen Ergebnis.
    await flow.db.event_polls.update_one({"id": poll["id"]}, {"$set": {"options.0.user_id": people["ben"]["id"], "options.1.user_id": None}})
    assert await REGISTRY["audience_votes_won"].compute(Context(flow.db, people["anna"]["id"])) == 1
    assert await REGISTRY["audience_votes_won"].compute(Context(flow.db, people["ben"]["id"])) == 0


@pytest.mark.asyncio
async def test_while_running_a_patch_without_user_id_keeps_the_person(flow):
    leitung, event, people = await setup_event(flow)
    options = [{"label": "Anna", "user_id": people["anna"]["id"]}, {"label": "Ben"}]
    poll = (await create_live(flow, leitung, event, options=options)).json()
    code = codes(poll)
    url = f"/api/admin/events/{event['id']}/polls/{poll['id']}"
    flow.act_as(leitung)
    response = await flow.patch(url, json={"options": [{"code": code["Anna"], "label": "Anna B."}, {"code": code["Ben"], "label": "Ben"}]})
    assert response.status_code == 200, response.text
    assert response.json()["option_people"][code["Anna"]]["user_id"] == people["anna"]["id"]
    # Solange sie läuft, lässt sich die Person ausdrücklich wechseln oder herausnehmen.
    response = await flow.patch(url, json={"options": [{"code": code["Anna"], "label": "Anna B.", "user_id": None},
                                                       {"code": code["Ben"], "label": "Ben", "user_id": people["ben"]["id"]}]})
    assert response.status_code == 200, response.text
    assert {key: row["user_id"] for key, row in response.json()["option_people"].items()} == {code["Ben"]: people["ben"]["id"]}


@pytest.mark.asyncio
async def test_account_erasure_drops_the_person_from_answers_and_win_and_the_export_names_it(flow, monkeypatch):
    from routes import dsgvo_routes
    from services import account_erasure
    from services.achievement_counters import REGISTRY, Context

    leitung, event, people, poll, code = await won_by_anna(flow, monkeypatch)
    export = await dsgvo_routes._user_data_export(flow.db, people["anna"]["id"])
    assert export["event_poll_people"] == [{"event_id": event["id"], "poll_id": poll["id"], "question": poll["question"],
                                            "audience": "crowd_favourite", "options": ["Anna"], "won": True}]
    assert [row["won"] for row in (await dsgvo_routes._user_data_export(flow.db, people["ben"]["id"]))["event_poll_people"]] == [False]
    assert (await dsgvo_routes._user_data_export(flow.db, people["cleo"]["id"]))["event_poll_people"] == []

    await account_erasure.erase_related(flow.db, people["anna"], now_utc().isoformat())
    stored = await flow.db.event_polls.find_one({"id": poll["id"]}, {"_id": 0})
    assert people["anna"]["id"] not in json.dumps(stored)
    assert [option["label"] for option in stored["options"]] == ["Anna", "Ben"]
    assert stored["final_result"]["winner"] == code["Anna"] and stored["final_result"]["winner_user_id"] is None
    assert stored["options"][1]["user_id"] == people["ben"]["id"]
    assert await REGISTRY["audience_votes_won"].compute(Context(flow.db, people["anna"]["id"])) == 0


@pytest.mark.asyncio
async def test_tv_needs_the_event_key_and_shows_only_numbers_then_the_winner(flow):
    leitung, event, people = await setup_event(flow)
    options = [{"label": "Anna", "user_id": people["anna"]["id"]}, {"label": "Ben"}]
    poll = (await create_live(flow, leitung, event, options=options)).json()
    flow.act_as(leitung)
    key = (await flow.post("/api/tv/keys", json={"event_id": event["id"], "label": "Beamer Saal"})).json()["token"]
    url = f"/api/events/{event['slug']}/display/abstimmung"

    flow.act_as(None)
    for wrong in (None, "falsch"):
        assert (await flow.get(url, params={"key": wrong} if wrong else None)).status_code == 403
    board = (await flow.get(url, params={"key": key})).json()
    assert board["poll"] is None and board["waiting"] == 1 and board["event"]["name"] == "Winterabend"

    await admin_action(flow, leitung, event, poll, "open")
    code = codes(poll)
    await vote(flow, people["anna"], event, poll, code["Ben"])
    await vote(flow, people["ben"], event, poll, code["Ben"])
    flow.act_as(None)
    board = (await flow.get(url, params={"key": key})).json()
    assert board["poll"]["status"] == "open" and board["waiting"] == 0
    assert {row["label"]: row["count"] for row in board["poll"]["result"]["counts"]} == {"Anna": 0, "Ben": 2}
    text = json.dumps(board)
    assert people["anna"]["id"] not in text and people["ben"]["id"] not in text

    await admin_action(flow, leitung, event, poll, "close")
    flow.act_as(None)
    board = (await flow.get(url, params={"key": key})).json()
    assert board["poll"]["status"] == "closed" and board["poll"]["result"]["winner_label"] == "Ben"


def test_tv_picks_the_running_poll_before_the_last_closed_one():
    from services.event_audience_tv import pick

    now = now_utc()
    earlier, later = (now - timedelta(minutes=30)).isoformat(), (now - timedelta(minutes=5)).isoformat()
    waiting = {"id": "w", "audience": "best_action", "opened_at": None}
    closed = {"id": "c", "audience": "game_of_night", "opened_at": earlier, "closed_at": later}
    running = {"id": "r", "audience": "crowd_favourite", "opened_at": earlier}
    normal = {"id": "n", "opened_at": later}
    assert pick([waiting, closed, running, normal], now)["id"] == "r"
    assert pick([waiting, closed, normal], now)["id"] == "c"
    assert pick([waiting, normal], now) is None
