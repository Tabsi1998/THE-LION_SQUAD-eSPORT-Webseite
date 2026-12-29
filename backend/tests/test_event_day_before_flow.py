"""Erinnerung am Tag vorher (#1676): Packliste je Spiel, Anfahrt und Parken, je Anmeldung genau einmal.

- Die Verwaltung pflegt je Event Gruß, „Anfahrt und Parken“ und die Packliste je Spiel (``day_before``) - zu lange Zeilen lehnt
  der Server mit Satz ab, ``null`` schaltet die Erinnerung ab.
- Der Job ``event_day_before`` (17:00 Wiener Zeit) schreibt allen Angemeldeten eines Events, das am nächsten Wiener Tag beginnt:
  „Mitbringen“ des Events plus die Zeilen der Spiele, die die Person - selbst oder mit ihrem Team - bei einem Turnier des Events
  spielt. Warteliste und Abgemeldete bekommen nichts.
- Ohne eigene Anmeldung am Event erinnert sie die Spieler der Turniere des Events (mit Aufstellung die Aufgestellten).
- Kein Doppelversand: ein zweiter Lauf schickt nichts, Event und Turnier zusammen ergeben eine Nachricht; wird das Event verschoben, kommt am neuen Vortag eine neue Erinnerung.

Feste Uhrzeiten im Juni 2030 (Sommerzeit); Namen sind erfunden, es wird nichts echt verschickt.
"""
import asyncio
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from services import event_day_before  # noqa: E402

KIND = "event_day_before"
START = "2030-06-15T16:00:00+00:00"  # Sa 15. Juni 2030, 18:00 in Wien
DOOR = "2030-06-15T15:30:00+00:00"   # Einlass 17:30
EVE = datetime(2030, 6, 14, 15, 0, tzinfo=timezone.utc)  # Fr 14. Juni, 17:00 in Wien
DAY_BEFORE = {
    "enabled": True,
    "message": "Schön, dass du dabei bist!",
    "arrival": "Parken im Hof hinter der Halle, mit dem Bus Linie 4 bis Sporthalle.",
    "packing": [{"game_id": "game-fc", "items": ["Controller", "Headset"]},
                {"game_id": "game-kart", "items": ["Lenkrad", " ", "headset"]}],
}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def person(flow, name, *, role="player"):
    user = await flow.add_user(role=role, name=name)
    fields = {"email": f"{name}@lionsquad-test.at"}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    user.update(fields)
    return user


async def register(flow, event, user):
    flow.act_as(user)
    response = await flow.post(f"/api/events/{event['id']}/registrations", json={"companion_count": 0})
    assert response.status_code == 200, response.text
    return response.json()


async def setup_event(flow, **extra):
    """Drei Plätze: paula spielt FC, max mit seinem Team Kart, lena ohne Turnier; otto steht auf der Warteliste."""
    leitung = await person(flow, "leitung", role="tournament_admin")
    flow.act_as(leitung)
    payload = {"name": "Sommer-LAN", "status": "registration_open", "visibility": "public", "has_registration": True,
               "max_participants": 3, "location": "Sporthalle", "address": "Hallenweg 1", "postal_code": "6020", "city": "Innsbruck",
               "start_date": START, "door_time": DOOR, "bring_along": ["Gute Laune", "Headset"], "day_before": DAY_BEFORE, **extra}
    response = await flow.post("/api/events", json=payload)
    assert response.status_code == 200, response.text
    event = response.json()
    people = {name: await person(flow, name) for name in ("paula", "max", "lena", "otto")}
    for name in ("paula", "max", "lena", "otto"):
        await register(flow, event, people[name])
    team_id = new_id()
    await flow.db.teams.insert_one({"id": team_id, "name": "Kart-Crew", "member_ids": [people["max"]["id"]]})
    for game_id in ("game-fc", "game-kart", "game-chess"):
        await flow.db.tournaments.insert_one({"id": f"t-{game_id}", "slug": f"t-{game_id}-{event['id']}", "event_id": event["id"], "game_id": game_id, "name": game_id})
    await flow.db.tournament_registrations.insert_many([
        {"id": new_id(), "tournament_id": "t-game-fc", "user_id": people["paula"]["id"], "status": "approved"},
        {"id": new_id(), "tournament_id": "t-game-kart", "team_id": team_id, "user_id": "someone-else", "status": "approved"},
        # Abgelehnt zählt nicht: lena bekommt keine Zeilen für Schach.
        {"id": new_id(), "tournament_id": "t-game-chess", "user_id": people["lena"]["id"], "status": "rejected"},
    ])
    return leitung, event, people


async def reminders(flow, user):
    return await flow.db.notifications.find({"user_id": user["id"], "kind": KIND}, {"_id": 0}).to_list(10)


async def mails(flow, user):
    return await flow.db.mail_jobs.find({"template_key": "event_day_before", "to": user["email"], "subject": {"$regex": "^Morgen"}},
                                        {"_id": 0}).to_list(10)


@pytest.mark.asyncio
async def test_admin_keeps_texts_and_refuses_too_long_lines(flow):
    leitung, event, _people = await setup_event(flow)
    stored = await flow.db.events.find_one({"id": event["id"]}, {"_id": 0, "day_before": 1})
    # Leere Zeilen fallen weg, der Rest bleibt, wie die Verwaltung ihn schrieb.
    assert stored["day_before"]["packing"][1] == {"game_id": "game-kart", "items": ["Lenkrad", "headset"]}
    assert stored["day_before"]["arrival"].startswith("Parken im Hof")
    flow.act_as(leitung)
    long_line = {**DAY_BEFORE, "packing": [{"game_id": "game-fc", "items": ["x" * 81]}]}
    response = await flow.put(f"/api/events/{event['id']}", json={"day_before": long_line})
    assert response.status_code == 400
    assert "höchstens 80 Zeichen" in response.json()["detail"]
    twice = {**DAY_BEFORE, "packing": [{"game_id": "game-fc", "items": ["A"]}, {"game_id": "game-fc", "items": ["B"]}]}
    response = await flow.put(f"/api/events/{event['id']}", json={"day_before": twice})
    assert response.status_code == 400
    off = await flow.put(f"/api/events/{event['id']}", json={"day_before": None})
    assert off.status_code == 200, off.text
    stored = await flow.db.events.find_one({"id": event["id"]}, {"_id": 0, "day_before": 1})
    assert stored.get("day_before") is None


@pytest.mark.asyncio
async def test_day_before_sends_packing_per_game_once(flow):
    _leitung, event, people = await setup_event(flow)
    # Zwei Tage vorher: noch nichts.
    early = await event_day_before.send_day_before(flow.db, now=datetime(2030, 6, 13, 15, 0, tzinfo=timezone.utc))
    assert early["events"] == 0
    result = await event_day_before.send_day_before(flow.db, now=EVE)
    assert result == {"day": "2030-06-15", "events": 1, "due": 3, "sent": 3}

    [paula] = await reminders(flow, people["paula"])
    assert paula["title"] == "Morgen ist es so weit: Sommer-LAN"
    assert paula["meta"]["category"] == "tournament_updates"
    assert paula["body"].startswith("Morgen ist es so weit – Einlass ab 17:30. Schön, dass du dabei bist!")
    # „Mitbringen“ des Events plus FC; das Headset nur einmal.
    assert "Pack ein: Gute Laune, Headset, Controller." in paula["body"]
    assert "Ort: Sporthalle, Hallenweg 1, 6020 Innsbruck." in paula["body"]
    assert "Anfahrt und Parken: Parken im Hof" in paula["body"]
    assert paula["url"].startswith("/events/")

    [max_] = await reminders(flow, people["max"])
    assert "Pack ein: Gute Laune, Headset, Lenkrad." in max_["body"]  # über das Team, „headset“ zählt als Headset
    [lena] = await reminders(flow, people["lena"])
    assert "Pack ein: Gute Laune, Headset." in lena["body"]
    assert await reminders(flow, people["otto"]) == []  # Warteliste

    [mail] = await mails(flow, people["paula"])
    assert mail["subject"] == "Morgen ist es so weit: Sommer-LAN"

    again = await event_day_before.send_day_before(flow.db, now=EVE)
    assert again["sent"] == 0 and again["due"] == 0
    assert len(await reminders(flow, people["paula"])) == 1
    assert len(await mails(flow, people["paula"])) == 1
    # Der Merker bleibt bis 14 Tage nach Beginn, dann löscht ihn die Datenbank (TTL auf ``expires_at``).
    claim = await flow.db[event_day_before.CLAIMS].find_one({"user_id": people["paula"]["id"]})
    begins = datetime.fromisoformat(event["start_date"]).astimezone(timezone.utc)
    assert claim["expires_at"].replace(tzinfo=timezone.utc) == begins + timedelta(days=14)


@pytest.mark.asyncio
async def test_switched_off_cancelled_and_moved_events(flow):
    leitung, event, people = await setup_event(flow, day_before={**DAY_BEFORE, "enabled": False})
    switched_off = await event_day_before.send_day_before(flow.db, now=EVE)
    assert switched_off["events"] == 0
    flow.act_as(leitung)
    response = await flow.put(f"/api/events/{event['id']}", json={"day_before": DAY_BEFORE})
    assert response.status_code == 200, response.text
    first = await event_day_before.send_day_before(flow.db, now=EVE)
    assert first["sent"] == 3
    # Verschoben auf den nächsten Tag: am neuen Vortag eine neue Erinnerung, je Person wieder genau eine.
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"start_date": "2030-06-16T16:00:00+00:00", "door_time": None}})
    later = datetime(2030, 6, 15, 15, 0, tzinfo=timezone.utc)
    moved = await event_day_before.send_day_before(flow.db, now=later)
    assert moved["sent"] == 3
    moved_again = await event_day_before.send_day_before(flow.db, now=later)
    assert moved_again["sent"] == 0
    rows = await reminders(flow, people["paula"])
    assert len(rows) == 2 and "los geht es um 18:00" in rows[-1]["body"]
    # Abgesagt: nichts mehr.
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"status": "cancelled", "start_date": "2030-06-17T16:00:00+00:00"}})
    cancelled = await event_day_before.send_day_before(flow.db, now=datetime(2030, 6, 16, 15, 0, tzinfo=timezone.utc))
    assert cancelled["events"] == 0


@pytest.mark.asyncio
async def test_event_without_own_registration_reminds_tournament_players_once(flow):
    """Nur Turniere, keine eigene Anmeldung am Event: die Spieler der Turniere bekommen die Erinnerung, mit ihren Spielen.
    Wer bei zwei Turnieren spielt, bekommt eine Nachricht mit beiden Packlisten; mit Aufstellung nur die Aufgestellten."""
    leitung = await person(flow, "leitung", role="tournament_admin")
    flow.act_as(leitung)
    payload = {"name": "Turniertag", "status": "registration_open", "visibility": "public", "has_registration": False,
               "location": "Sporthalle", "start_date": START, "day_before": DAY_BEFORE}
    response = await flow.post("/api/events", json=payload)
    assert response.status_code == 200, response.text
    event = response.json()
    people = {name: await person(flow, name) for name in ("paula", "max", "bank")}
    team_id = new_id()
    await flow.db.teams.insert_one({"id": team_id, "name": "Kart-Crew", "member_ids": [people["max"]["id"], people["bank"]["id"]]})
    for game_id in ("game-fc", "game-kart"):
        await flow.db.tournaments.insert_one({"id": f"t-{game_id}", "slug": f"t-{game_id}-{event['id']}", "event_id": event["id"], "game_id": game_id, "name": game_id})
    await flow.db.tournament_registrations.insert_many([
        {"id": new_id(), "tournament_id": "t-game-fc", "user_id": people["paula"]["id"], "status": "approved"},
        {"id": new_id(), "tournament_id": "t-game-kart", "user_id": people["paula"]["id"], "status": "pending"},
        # Das Team spielt mit Aufstellung: max spielt, bank sitzt draußen.
        {"id": new_id(), "tournament_id": "t-game-kart", "team_id": team_id, "status": "approved", "lineup": [people["max"]["id"]]},
    ])

    result = await event_day_before.send_day_before(flow.db, now=EVE)
    assert result == {"day": "2030-06-15", "events": 1, "due": 2, "sent": 2}
    [paula] = await reminders(flow, people["paula"])
    assert "Pack ein: Controller, Headset, Lenkrad." in paula["body"]
    [max_] = await reminders(flow, people["max"])
    assert "Pack ein: Lenkrad, headset." in max_["body"]
    assert await reminders(flow, people["bank"]) == []
    again = await event_day_before.send_day_before(flow.db, now=EVE)
    assert again["sent"] == 0
    assert len(await mails(flow, people["paula"])) == 1


@pytest.mark.asyncio
async def test_event_and_tournament_registration_get_one_reminder(flow):
    _leitung, event, people = await setup_event(flow)
    # paula steht beim Event und beim Turnier: eine Nachricht. otto (Warteliste am Event) spielt FC: Er ist morgen dabei.
    await flow.db.tournament_registrations.insert_one(
        {"id": new_id(), "tournament_id": "t-game-fc", "user_id": people["otto"]["id"], "status": "approved"})
    result = await event_day_before.send_day_before(flow.db, now=EVE)
    assert result["sent"] == 4
    assert len(await reminders(flow, people["paula"])) == 1
    [otto] = await reminders(flow, people["otto"])
    assert "Controller" in otto["body"]


@pytest.mark.asyncio
async def test_parallel_run_finds_the_claim_and_sends_nothing(flow, monkeypatch):
    """Ein zweiter Server legt paulas Vermerk an, nachdem dieser Lauf sie noch offen gesehen hat: Er schickt ihr nichts."""
    _leitung, event, people = await setup_event(flow)
    original = event_day_before._audience

    async def audience_then_other_server(db, row, key):
        open_people = await original(db, row, key)
        assert people["paula"]["id"] in open_people
        await db[event_day_before.CLAIMS].insert_one({"_id": f"{key}:{people['paula']['id']}", "key": key,
                                                      "event_id": row["id"], "user_id": people["paula"]["id"]})
        return open_people

    monkeypatch.setattr(event_day_before, "_audience", audience_then_other_server)
    result = await event_day_before.send_day_before(flow.db, now=EVE)
    assert result == {"day": "2030-06-15", "events": 1, "due": 3, "sent": 2}
    assert await reminders(flow, people["paula"]) == []
    assert await mails(flow, people["paula"]) == []
    assert len(await reminders(flow, people["lena"])) == 1


@pytest.mark.asyncio
async def test_two_runs_at_once_send_each_reminder_once(flow):
    _leitung, _event, people = await setup_event(flow)
    first, second = await asyncio.gather(event_day_before.send_day_before(flow.db, now=EVE),
                                         event_day_before.send_day_before(flow.db, now=EVE))
    assert first["sent"] + second["sent"] == 3
    for name in ("paula", "max", "lena"):
        assert len(await reminders(flow, people[name])) == 1
        assert len(await mails(flow, people[name])) == 1


@pytest.mark.asyncio
async def test_cancelled_draft_and_archived_tournaments_do_not_count(flow):
    """Spieler eines abgesagten, archivierten oder Entwurfs-Turniers bekommen weder Erinnerung noch dessen Packliste."""
    _leitung, event, people = await setup_event(flow)
    await flow.db.tournaments.update_one({"id": "t-game-fc"}, {"$set": {"status": "cancelled"}})
    gone = {}
    for status in ("cancelled", "draft", "archived"):
        gone[status] = await person(flow, f"spieler-{status}")
        await flow.db.tournaments.insert_one({"id": f"t-{status}", "slug": f"t-{status}-{event['id']}", "event_id": event["id"], "game_id": "game-fc", "status": status})
        await flow.db.tournament_registrations.insert_one(
            {"id": new_id(), "tournament_id": f"t-{status}", "user_id": gone[status]["id"], "status": "approved"})
    result = await event_day_before.send_day_before(flow.db, now=EVE)
    assert result["sent"] == 3
    for user in gone.values():
        assert await reminders(flow, user) == []
    [paula] = await reminders(flow, people["paula"])  # am Event angemeldet, aber ohne Controller: FC ist abgesagt
    assert "Pack ein: Gute Laune, Headset." in paula["body"]


def test_the_kind_has_a_topic_importance_channel_and_own_mail():
    from services.mail_catalog import CATALOG, code_templates
    from services.notification_preferences import NOTIFICATION_KIND_CATEGORY, TEMPLATE_CATEGORY, notification_importance
    from services.push_notifications import PUSH_CHANNELS

    assert NOTIFICATION_KIND_CATEGORY[KIND] == "tournament_updates"
    # Wie die Dienst- und Abstimmungs-Erinnerung wichtig: Wer nur Wichtiges zulässt, bekommt die Packliste trotzdem.
    assert notification_importance(KIND) == "important"
    assert PUSH_CHANNELS[KIND] == "lion_tournaments"
    assert event_day_before.TEMPLATE == KIND and KIND in CATALOG and TEMPLATE_CATEGORY[KIND] == "tournament_updates"
    assert KIND in code_templates()


def test_text_without_extras_stays_short():
    title, body = event_day_before.reminder_text({"start_date": START, "is_online": True, "location": "Discord"}, [])
    assert title == "Morgen ist es so weit"
    assert body == "Morgen ist es so weit – los geht es um 18:00. Wir freuen uns auf dich!"


def test_online_event_leaves_out_arrival():
    event = {"start_date": START, "is_online": True, "location": "Discord", "day_before": {"arrival": "Parken im Hof"}}
    _, body = event_day_before.reminder_text(event, [])
    assert "Anfahrt" not in body and "Discord" not in body
