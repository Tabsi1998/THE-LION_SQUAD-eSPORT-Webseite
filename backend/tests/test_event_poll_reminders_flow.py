"""Erinnerung vor Fristende einer Abstimmung (#2618, Folge zu #2612).

- Je Abstimmung einstellbar, wie lange vor der Frist erinnert wird (``reminder_hours``): Vorgabe 24 Stunden, 0 schaltet
  sie ab. Ohne Frist gibt es keine Erinnerung.
- Der Zeitjob ``event_poll_reminders`` schreibt allen, die abstimmen dürfen und noch nicht abgestimmt haben - genau einmal
  je Person und Abstimmung (``dedupe_key``), über ``create_user_notification`` (Glocke, App-Push, Browser, Discord nach
  den Einstellungen der Person). Begleitpersonen mit eigenem, verknüpftem Konto zählen mit, wenn die Abstimmung sie
  abstimmen lässt.
- Wer schon abgestimmt hat, auf der Warteliste steht oder abgemeldet ist, bekommt nichts. Ist die Abstimmung kürzer als
  der Vorlauf, entfällt die Erinnerung (die Leute wissen gerade erst davon).

Namen sind erfunden; es wird nichts echt verschickt. Die Uhr der Abstimmungen steht fest.
"""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import now_utc  # noqa: E402

KIND = "event_poll_reminder"


class Clock:
    def __init__(self):
        self.now = now_utc().replace(microsecond=0)

    def __call__(self):
        return self.now


@pytest_asyncio.fixture
async def clock(monkeypatch):
    from services import access_links, event_companions, event_poll_freeze, event_polls, event_registration

    value = Clock()
    for module in (access_links, event_companions, event_poll_freeze, event_polls, event_registration):
        monkeypatch.setattr(module, "now_utc", value)
    return value


@pytest_asyncio.fixture
async def flow(clock):
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def person(flow, name, *, role="player"):
    user = await flow.add_user(role=role, name=name)
    fields = {"email": f"{name}@lionsquad-test.at", "is_club_member": True}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    user.update(fields)
    return user


async def register(flow, event, user, **body):
    flow.act_as(user)
    response = await flow.post(f"/api/events/{event['id']}/registrations", json=body or {"companion_count": 0})
    assert response.status_code == 200, response.text
    return response.json()


async def setup_event(flow):
    """Vier Plätze: paula (mit Begleitung Anna, Konto verknüpft), max und lena sind angemeldet, otto auf der Warteliste.
    lena meldet sich wieder ab."""
    leitung = await person(flow, "leitung", role="tournament_admin")
    flow.act_as(leitung)
    payload = {"name": "Silvesterparty", "status": "registration_open", "visibility": "public", "has_registration": True,
               "max_participants": 4, "allow_companions": True, "max_companions_per_registration": 2, "location": "Vereinsheim",
               "start_date": (now_utc() + timedelta(days=30)).isoformat()}
    response = await flow.post("/api/events", json=payload)
    assert response.status_code == 200, response.text
    event = response.json()
    people = {name: await person(flow, name) for name in ("paula", "max", "lena", "otto")}
    paula = await register(flow, event, people["paula"], companions=[{"name": "Gast Anna"}])
    for name in ("max", "lena", "otto"):
        await register(flow, event, people[name])
    flow.act_as(people["lena"])
    left = await flow.delete(f"/api/events/{event['id']}/registrations/me")
    assert left.status_code == 200
    anna_id = paula["companions"][0]["id"]
    flow.act_as(people["paula"])
    link = await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{anna_id}/link", json={})
    assert link.status_code == 200, link.text
    token = link.json()["url"].split("access=")[1].split("&")[0]
    anna = await person(flow, "anna")
    flow.act_as(anna)
    assert (await flow.post(f"/api/events/{event['id']}/companion/account", params={"access": token})).status_code == 200
    people["anna"] = anna
    status = {row["user_id"]: row["status"] for row in await flow.db.event_registrations.find({"event_id": event["id"]}, {"_id": 0}).to_list(10)}
    assert status[people["otto"]["id"]] == "waitlist" and status[people["lena"]["id"]] == "cancelled"
    return leitung, event, people


async def create_poll(flow, leitung, event, **extra):
    flow.act_as(leitung)
    body = {"question": "Welche Rodelbahn?", "options": [{"label": "Rodelbahn A"}, {"label": "Rodelbahn B"}], "max_choices": 1,
            **extra}
    response = await flow.post(f"/api/admin/events/{event['id']}/polls", json=body)
    assert response.status_code == 200, response.text
    return response.json()


async def vote(flow, user, event, poll):
    flow.act_as(user)
    response = await flow.put(f"/api/events/{event['id']}/polls/{poll['id']}/vote", json={"choices": [poll["options"][0]["code"]]})
    assert response.status_code == 200, response.text


async def reminded(flow) -> dict[str, list[dict]]:
    rows = await flow.db.notifications.find({"kind": KIND}, {"_id": 0}).to_list(50)
    out: dict[str, list[dict]] = {}
    for row in rows:
        out.setdefault(row["user_id"], []).append(row)
    return out


async def sweep(flow):
    from services import event_polls

    return await event_polls.reminder_sweep(flow.db)


# --------------------------------------------------------------------------- Wer bekommt sie
@pytest.mark.asyncio
async def test_reminder_goes_once_to_voters_without_a_vote(flow, clock):
    leitung, event, people = await setup_event(flow)
    closes = clock.now + timedelta(days=3)
    poll = await create_poll(flow, leitung, event, closes_at=closes.isoformat(), voters="with_companions")
    assert poll["reminder_hours"] == 24 and poll["reminded_at"] is None
    await vote(flow, people["paula"], event, poll)

    # 25 Stunden vorher: noch nichts.
    clock.now = closes - timedelta(hours=25)
    assert (await sweep(flow))["notified"] == 0
    assert await reminded(flow) == {}

    clock.now = closes - timedelta(hours=23, minutes=55)
    first = await sweep(flow)
    assert first["notified"] == 2
    notes = await reminded(flow)
    # max (angemeldet) und Anna (Begleitung mit Konto) - nicht paula (hat abgestimmt), nicht otto (Warteliste), nicht lena (abgemeldet).
    assert set(notes) == {people["max"]["id"], people["anna"]["id"]}
    note = notes[people["max"]["id"]][0]
    assert "Welche Rodelbahn?" in note["body"] and note["title"].startswith("Silvesterparty")
    assert note["url"] == f"/events/{event['slug']}"
    assert note["meta"]["category"] == "tournament_updates" and note["meta"]["poll_id"] == poll["id"]
    assert note["meta"]["dedupe_key"] == f"event-poll-reminder:{poll['id']}:{people['max']['id']}"

    # Doppelter Lauf: keine zweite Nachricht - auch nicht, wenn die Marke an der Abstimmung fehlt (Absturz nach dem Senden).
    assert (await sweep(flow))["notified"] == 0
    await flow.db.event_polls.update_one({"id": poll["id"]}, {"$set": {"reminded_at": None}})
    assert (await sweep(flow))["notified"] == 0
    assert all(len(rows) == 1 for rows in (await reminded(flow)).values())
    assert (await flow.db.event_polls.find_one({"id": poll["id"]}))["reminded_at"]


@pytest.mark.asyncio
async def test_companions_only_when_they_vote_on_this_poll(flow, clock):
    leitung, event, people = await setup_event(flow)
    closes = clock.now + timedelta(days=3)
    await create_poll(flow, leitung, event, closes_at=closes.isoformat())
    clock.now = closes - timedelta(hours=2)
    await sweep(flow)
    assert set(await reminded(flow)) == {people["paula"]["id"], people["max"]["id"]}


@pytest.mark.asyncio
async def test_everybody_voted_means_no_reminder(flow, clock):
    leitung, event, people = await setup_event(flow)
    closes = clock.now + timedelta(days=3)
    poll = await create_poll(flow, leitung, event, closes_at=closes.isoformat())
    for name in ("paula", "max"):
        await vote(flow, people[name], event, poll)
    clock.now = closes - timedelta(hours=1)
    assert (await sweep(flow))["notified"] == 0
    assert await reminded(flow) == {}


# --------------------------------------------------------------------------- Wann nicht
@pytest.mark.asyncio
async def test_switched_off_means_nothing(flow, clock):
    leitung, event, _people = await setup_event(flow)
    closes = clock.now + timedelta(days=3)
    poll = await create_poll(flow, leitung, event, closes_at=closes.isoformat(), reminder_hours=0)
    assert poll["reminder_hours"] == 0
    clock.now = closes - timedelta(hours=1)
    assert (await sweep(flow))["notified"] == 0
    assert await reminded(flow) == {}


@pytest.mark.asyncio
async def test_without_deadline_after_the_deadline_and_after_closing_nothing(flow, clock):
    leitung, event, _people = await setup_event(flow)
    await create_poll(flow, leitung, event)
    closes = clock.now + timedelta(days=3)
    late = await create_poll(flow, leitung, event, closes_at=closes.isoformat(), question="Zu spät?")
    closed = await create_poll(flow, leitung, event, closes_at=closes.isoformat(), question="Schon beendet?")
    flow.act_as(leitung)
    assert (await flow.post(f"/api/admin/events/{event['id']}/polls/{closed['id']}/close")).status_code == 200
    # Der Job lief bis nach der Frist nicht (etwa ein Neustart): dann keine Erinnerung mehr.
    clock.now = closes + timedelta(minutes=1)
    assert (await sweep(flow))["notified"] == 0
    assert await reminded(flow) == {}
    assert (await flow.db.event_polls.find_one({"id": late["id"]})).get("reminded_at") is None


@pytest.mark.asyncio
async def test_a_poll_shorter_than_the_lead_time_sends_no_reminder(flow, clock):
    leitung, event, _people = await setup_event(flow)
    closes = clock.now + timedelta(hours=6)
    long_lead = await create_poll(flow, leitung, event, closes_at=closes.isoformat())
    # Die Verwaltung sieht dann keinen Zeitpunkt (die Maske sagt „kürzer als der Vorlauf“).
    assert long_lead["reminder_hours"] == 24 and long_lead["reminder_at"] is None
    clock.now = closes - timedelta(hours=1)
    assert (await sweep(flow))["notified"] == 0
    # Mit kürzerem Vorlauf schon.
    short = await create_poll(flow, leitung, event, closes_at=(clock.now + timedelta(hours=6)).isoformat(), reminder_hours=3,
                              question="Kurz gefragt?")
    clock.now = clock.now + timedelta(hours=3, minutes=1)
    assert (await sweep(flow))["notified"] == 2
    assert {row["meta"]["poll_id"] for rows in (await reminded(flow)).values() for row in rows} == {short["id"]}


@pytest.mark.asyncio
async def test_a_cancelled_event_sends_no_reminder(flow, clock):
    leitung, event, _people = await setup_event(flow)
    closes = clock.now + timedelta(days=3)
    await create_poll(flow, leitung, event, closes_at=closes.isoformat())
    flow.act_as(leitung)
    assert (await flow.patch(f"/api/events/{event['id']}", json={"status": "cancelled"})).status_code == 200
    clock.now = closes - timedelta(hours=1)
    assert (await sweep(flow))["notified"] == 0


# --------------------------------------------------------------------------- Einstellung
@pytest.mark.asyncio
@pytest.mark.parametrize("value", [-1, 169, "bald", 2.5])
async def test_invalid_reminder_settings_are_refused(flow, value):
    leitung, event, _people = await setup_event(flow)
    flow.act_as(leitung)
    body = {"question": "Welche Rodelbahn?", "options": [{"label": "A"}, {"label": "B"}], "reminder_hours": value}
    response = await flow.post(f"/api/admin/events/{event['id']}/polls", json=body)
    assert response.status_code in (400, 422), response.text
    if response.status_code == 400:
        assert "Erinnerung" in response.json()["detail"]


@pytest.mark.asyncio
async def test_the_reminder_is_changed_when_editing_and_shown_to_the_staff(flow, clock):
    leitung, event, people = await setup_event(flow)
    closes = clock.now + timedelta(days=3)
    poll = await create_poll(flow, leitung, event, closes_at=closes.isoformat())
    url = f"/api/admin/events/{event['id']}/polls/{poll['id']}"
    flow.act_as(leitung)
    changed = await flow.patch(url, json={"reminder_hours": 6})
    assert changed.status_code == 200, changed.text
    assert changed.json()["reminder_hours"] == 6
    assert changed.json()["reminder_at"] == (closes - timedelta(hours=6)).isoformat()
    clock.now = closes - timedelta(hours=7)
    assert (await sweep(flow))["notified"] == 0
    clock.now = closes - timedelta(hours=5)
    assert (await sweep(flow))["notified"] == 2
    flow.act_as(leitung)
    rows = (await flow.get(f"/api/admin/events/{event['id']}/polls")).json()
    assert rows[0]["reminded_at"]
    # Öffentlich steht davon nichts.
    flow.act_as(people["max"])
    public = (await flow.get(f"/api/events/{event['slug']}")).json()["polls"][0]
    assert "reminded_at" not in public and "reminder_hours" not in public
    # Eine Abstimmung ohne Frist zeigt keinen Zeitpunkt.
    open_poll = await create_poll(flow, leitung, event, question="Ohne Frist?")
    assert open_poll["reminder_hours"] == 24 and open_poll["reminder_at"] is None


@pytest.mark.asyncio
async def test_older_polls_without_the_field_use_the_default(flow, clock):
    leitung, event, _people = await setup_event(flow)
    closes = clock.now + timedelta(days=3)
    poll = await create_poll(flow, leitung, event, closes_at=closes.isoformat())
    await flow.db.event_polls.update_one({"id": poll["id"]}, {"$unset": {"reminder_hours": "", "reminded_at": ""}})
    clock.now = closes - timedelta(hours=12)
    assert (await sweep(flow))["notified"] == 2


# --------------------------------------------------------------------------- Kataloge und Job
def test_the_kind_has_a_topic_importance_and_channel():
    from services.notification_preferences import NOTIFICATION_KIND_CATEGORY, notification_importance
    from services.push_notifications import PUSH_CHANNELS

    assert NOTIFICATION_KIND_CATEGORY[KIND] == "tournament_updates"
    assert notification_importance(KIND) == "important"
    assert PUSH_CHANNELS[KIND] == "lion_tournaments"


# --------------------------------------------------------------------------- Review-Runde
@pytest.mark.asyncio
async def test_parallel_runs_send_one_reminder_per_person(flow, clock):
    """``unique_dedupe``: Laufen zwei Jobs zugleich, hält der Teilindex je Person und Schlüssel die zweite Zeile auf."""
    import asyncio

    await flow.db.notifications.create_index([("user_id", 1), ("unique_dedupe_key", 1)], unique=True, sparse=True)
    leitung, event, people = await setup_event(flow)
    closes = clock.now + timedelta(days=3)
    poll = await create_poll(flow, leitung, event, closes_at=closes.isoformat(), voters="with_companions")
    clock.now = closes - timedelta(hours=2)
    await asyncio.gather(sweep(flow), sweep(flow))
    notes = await reminded(flow)
    assert set(notes) == {people["paula"]["id"], people["max"]["id"], people["anna"]["id"]}
    assert all(len(rows) == 1 for rows in notes.values())
    key = f"event-poll-reminder:{poll['id']}:{people['max']['id']}"
    assert notes[people["max"]["id"]][0]["unique_dedupe_key"] == key


@pytest.mark.asyncio
async def test_a_failed_person_is_caught_up_on_the_next_run(flow, clock, monkeypatch):
    """Schlägt das Anlegen bei einer Person fehl, bleibt ``reminded_at`` leer - der nächste Lauf holt nur sie nach."""
    from services import user_notifications

    leitung, event, people = await setup_event(flow)
    closes = clock.now + timedelta(days=3)
    poll = await create_poll(flow, leitung, event, closes_at=closes.isoformat())
    original = user_notifications.create_user_notification
    broken = {people["max"]["id"]}

    async def flaky(user_id, *args, **kwargs):
        if user_id in broken:
            raise RuntimeError("Datenbank kurz weg")
        return await original(user_id, *args, **kwargs)

    monkeypatch.setattr(user_notifications, "create_user_notification", flaky)
    clock.now = closes - timedelta(hours=2)
    first = await sweep(flow)
    assert first["notified"] == 1
    assert (await flow.db.event_polls.find_one({"id": poll["id"]})).get("reminded_at") is None
    broken.clear()
    clock.now = closes - timedelta(hours=1, minutes=55)
    second = await sweep(flow)
    assert second["notified"] == 1
    notes = await reminded(flow)
    assert set(notes) == {people["paula"]["id"], people["max"]["id"]} and all(len(rows) == 1 for rows in notes.values())
    assert (await flow.db.event_polls.find_one({"id": poll["id"]}))["reminded_at"]
    assert (await sweep(flow))["notified"] == 0


@pytest.mark.asyncio
async def test_after_sending_the_reminder_cannot_be_changed(flow, clock):
    leitung, event, _people = await setup_event(flow)
    closes = clock.now + timedelta(days=3)
    poll = await create_poll(flow, leitung, event, closes_at=closes.isoformat(), reminder_hours=6)
    clock.now = closes - timedelta(hours=5)
    assert (await sweep(flow))["notified"] == 2
    url = f"/api/admin/events/{event['id']}/polls/{poll['id']}"
    flow.act_as(leitung)
    changed = await flow.patch(url, json={"reminder_hours": 12})
    assert changed.status_code == 409, changed.text
    assert "hinausgegangen" in changed.json()["detail"]
    # Dieselbe Zahl (die Maske schickt sie beim Umbenennen mit) geht.
    renamed = await flow.patch(url, json={"question": "Welche Rodelbahn am 31.?", "reminder_hours": 6})
    assert renamed.status_code == 200, renamed.text
    assert (await flow.db.event_polls.find_one({"id": poll["id"]}))["reminder_hours"] == 6


@pytest.mark.asyncio
async def test_null_on_update_changes_nothing(flow, clock):
    leitung, event, _people = await setup_event(flow)
    poll = await create_poll(flow, leitung, event, closes_at=(clock.now + timedelta(days=3)).isoformat(), reminder_hours=6)
    flow.act_as(leitung)
    changed = await flow.patch(f"/api/admin/events/{event['id']}/polls/{poll['id']}", json={"reminder_hours": None})
    assert changed.status_code == 200, changed.text
    assert changed.json()["reminder_hours"] == 6
    assert (await flow.db.event_polls.find_one({"id": poll["id"]}))["reminder_hours"] == 6


@pytest.mark.asyncio
async def test_a_draft_event_sends_no_reminder(flow, clock):
    leitung, event, _people = await setup_event(flow)
    closes = clock.now + timedelta(days=3)
    poll = await create_poll(flow, leitung, event, closes_at=closes.isoformat())
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"status": "draft"}})
    clock.now = closes - timedelta(hours=1)
    assert (await sweep(flow))["notified"] == 0
    assert await reminded(flow) == {}
    assert (await flow.db.event_polls.find_one({"id": poll["id"]})).get("reminded_at") is None


@pytest.mark.asyncio
async def test_all_channels_off_means_nothing_and_no_retry(flow, clock):
    """Hat jemand alle Wege abgeschaltet, entsteht keine Zeile - das ist kein Fehler, die Abstimmung gilt als erinnert."""
    leitung, event, people = await setup_event(flow)
    off = {key: False for key in ("in_app", "push", "browser", "discord", "email")}
    await flow.db.users.update_one({"id": people["max"]["id"]}, {"$set": {"notification_preferences": off}})
    closes = clock.now + timedelta(days=3)
    poll = await create_poll(flow, leitung, event, closes_at=closes.isoformat())
    clock.now = closes - timedelta(hours=1)
    assert (await sweep(flow))["notified"] == 1
    assert set(await reminded(flow)) == {people["paula"]["id"]}
    assert (await flow.db.event_polls.find_one({"id": poll["id"]}))["reminded_at"]


@pytest.mark.asyncio
async def test_quiet_hours_past_the_deadline_keep_only_the_bell(flow, clock, monkeypatch):
    """Endet die Ruhezeit erst nach der Frist, wäre der Push danach überholt: Die Erinnerung liegt nur in der Glocke. Endet
    sie vorher, wird wie sonst zurückgehalten."""
    from services import quiet_hours

    leitung, event, people = await setup_event(flow)
    closes = clock.now + timedelta(days=3)
    late = await create_poll(flow, leitung, event, closes_at=closes.isoformat(), question="Spät?")
    early = await create_poll(flow, leitung, event, closes_at=(closes + timedelta(hours=12)).isoformat(), reminder_hours=13,
                              question="Früh genug?")
    quiet_end = (closes + timedelta(hours=1)).isoformat()

    async def holding(db, user, kind, meta, now=None):
        return quiet_end

    monkeypatch.setattr(quiet_hours, "hold_until", holding)
    clock.now = closes - timedelta(hours=1)
    assert (await sweep(flow))["notified"] == 4
    rows = await flow.db.notifications.find({"kind": KIND}, {"_id": 0}).to_list(20)
    by_poll = {}
    for row in rows:
        by_poll.setdefault(row["meta"]["poll_id"], []).append(row)
    assert all(row.get("in_app_visible") and not row.get("quiet_hold_until") and not row.get("quiet_held_channels")
               for row in by_poll[late["id"]])
    assert all(row.get("quiet_hold_until") == quiet_end for row in by_poll[early["id"]])


def test_the_job_is_planned():
    text = (pathlib.Path(__file__).resolve().parents[1] / "services" / "scheduler.py").read_text(encoding="utf-8")
    assert '_single_replica("event_poll_reminders"' in text and "reminder_sweep" in text
