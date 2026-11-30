"""Abstimmung vor Statuswechsel einfrieren (#2627, Folge zu #2612 und #2615).

Bisher stand das Ergebnis erst beim ersten Lesen nach der Frist fest. Änderte die Leitung vorher den Status einer
Anmeldung (nicht erschienen, Storno, Absage) oder entfernte eine Begleitung, fielen deren Stimmen beim späteren Einfrieren
heraus. Jetzt:

- vor jedem Statuswechsel einer Anmeldung und vor dem Entfernen von Begleitpersonen werden die abgelaufenen, noch nicht
  eingefrorenen Abstimmungen des Events eingefroren - unter der Sperre der Abstimmung;
- zusätzlich friert ein Zeitjob (``event_poll_freeze``) abgelaufene Abstimmungen kurz nach der Frist ein;
- doppelt laufen schadet nicht: eingefroren wird genau einmal.

Namen sind erfunden; es wird nichts echt verschickt. Die Uhr der Abstimmungen und Anmeldungen steht fest und springt im
Test über die Frist.
"""
import pathlib
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import now_utc  # noqa: E402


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


async def setup_event(flow):
    """paula (mit Begleitung Anna, Konto verknüpft) und max sind angemeldet."""
    leitung = await person(flow, "leitung", role="tournament_admin")
    flow.act_as(leitung)
    payload = {"name": "Silvesterparty", "status": "registration_open", "visibility": "public", "has_registration": True,
               "allow_companions": True, "max_companions_per_registration": 2, "location": "Vereinsheim",
               "start_date": (now_utc() + timedelta(days=30)).isoformat()}
    response = await flow.post("/api/events", json=payload)
    assert response.status_code == 200, response.text
    event = response.json()
    people = {name: await person(flow, name) for name in ("paula", "max")}
    flow.act_as(people["paula"])
    paula = await flow.post(f"/api/events/{event['id']}/registrations", json={"companions": [{"name": "Gast Anna"}]})
    assert paula.status_code == 200, paula.text
    flow.act_as(people["max"])
    max_ = await flow.post(f"/api/events/{event['id']}/registrations", json={"companion_count": 0})
    assert max_.status_code == 200, max_.text
    registrations = {"paula": paula.json(), "max": max_.json()}
    anna_id = paula.json()["companions"][0]["id"]
    flow.act_as(people["paula"])
    link = await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{anna_id}/link", json={})
    assert link.status_code == 200, link.text
    token = link.json()["url"].split("access=")[1].split("&")[0]
    anna = await person(flow, "anna")
    flow.act_as(anna)
    claimed = await flow.post(f"/api/events/{event['id']}/companion/account", params={"access": token})
    assert claimed.status_code == 200, claimed.text
    people["anna"] = anna
    return leitung, event, people, registrations, anna_id


async def poll_with_votes(flow, clock, leitung, event, people):
    """Eine Abstimmung mit Frist morgen - paula, max und Anna stimmen für Antwort A."""
    flow.act_as(leitung)
    closes = clock.now + timedelta(days=1)
    body = {"question": "Welche Rodelbahn?", "options": [{"label": "Rodelbahn A"}, {"label": "Rodelbahn B"}],
            "max_choices": 1, "results_visibility": "after_close", "voters": "with_companions", "closes_at": closes.isoformat()}
    response = await flow.post(f"/api/admin/events/{event['id']}/polls", json=body)
    assert response.status_code == 200, response.text
    poll = response.json()
    code = poll["options"][0]["code"]
    for name in ("paula", "max", "anna"):
        flow.act_as(people[name])
        voted = await flow.put(f"/api/events/{event['id']}/polls/{poll['id']}/vote", json={"choices": [code]})
        assert voted.status_code == 200, voted.text
    return poll, code, closes


async def stored(flow, poll):
    return await flow.db.event_polls.find_one({"id": poll["id"]}, {"_id": 0})


async def final_after_read(flow, leitung, event, poll):
    """Das Ergebnis, wie es nach dem ersten Lesen dasteht - vor #2627 fror erst dieses Lesen ein."""
    view = await admin_result(flow, leitung, event, poll)
    final = (await stored(flow, poll))["final_result"]
    assert view["result"]["valid"] == final["valid"]
    return final


async def admin_result(flow, leitung, event, poll):
    flow.act_as(leitung)
    rows = (await flow.get(f"/api/admin/events/{event['id']}/polls")).json()
    return next(row for row in rows if row["id"] == poll["id"])


# --------------------------------------------------------------------------- Statuswechsel nach der Frist, ungelesen
@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["no_show", "cancelled"])
async def test_status_change_by_the_lead_after_the_deadline_keeps_the_vote(flow, clock, status):
    """Frist vorbei, niemand hat gelesen, die Leitung setzt max auf „Nicht erschienen“ bzw. storniert: max zählt noch."""
    leitung, event, people, registrations, _anna = await setup_event(flow)
    poll, code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    clock.now = closes + timedelta(minutes=5)
    assert (await stored(flow, poll)).get("final_result") is None
    flow.act_as(leitung)
    changed = await flow.patch(f"/api/events/{event['id']}/registrations/{registrations['max']['id']}", json={"status": status})
    assert changed.status_code == 200, changed.text
    final = await final_after_read(flow, leitung, event, poll)
    assert final["valid"] == 3 and final["counts"][code] == 3
    view = await admin_result(flow, leitung, event, poll)
    assert view["result"]["valid"] == 3 and view["voters_count"] == 3


@pytest.mark.asyncio
async def test_own_cancel_after_the_deadline_keeps_the_vote(flow, clock):
    """Storno durch die Person selbst (Abmelden) - auch das kommt erst nach dem Einfrieren."""
    leitung, event, people, _registrations, _anna = await setup_event(flow)
    poll, code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    clock.now = closes + timedelta(minutes=5)
    flow.act_as(people["paula"])
    left = await flow.delete(f"/api/events/{event['id']}/registrations/me")
    assert left.status_code == 200, left.text
    final = await final_after_read(flow, leitung, event, poll)
    # paula und ihre Begleitung Anna zählen noch - beide stimmten vor der Frist.
    assert final["valid"] == 3 and final["counts"][code] == 3


@pytest.mark.asyncio
async def test_cancelling_the_event_after_the_deadline_keeps_the_votes(flow, clock):
    """Absage des Events: alle Anmeldungen werden storniert, Begleit-Stimmen gelöscht - das Ergebnis steht vorher fest."""
    leitung, event, people, _registrations, _anna = await setup_event(flow)
    poll, code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    clock.now = closes + timedelta(minutes=5)
    flow.act_as(leitung)
    cancelled = await flow.patch(f"/api/events/{event['id']}", json={"status": "cancelled"})
    assert cancelled.status_code == 200, cancelled.text
    final = await final_after_read(flow, leitung, event, poll)
    assert final["valid"] == 3 and final["counts"][code] == 3


@pytest.mark.asyncio
async def test_removing_a_companion_after_the_deadline_keeps_her_vote(flow, clock):
    """Die Leitung entfernt Anna nach der Frist: Link und Stimme gehen, das Ergebnis enthält die Stimme noch."""
    leitung, event, people, registrations, anna_id = await setup_event(flow)
    poll, code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    clock.now = closes + timedelta(minutes=5)
    flow.act_as(leitung)
    removed = await flow.delete(f"/api/events/{event['id']}/registrations/{registrations['paula']['id']}/companions/{anna_id}")
    assert removed.status_code == 200, removed.text
    assert await flow.db.event_poll_votes.count_documents({"voter_key": f"companion:{anna_id}"}) == 0
    final = await final_after_read(flow, leitung, event, poll)
    assert final["valid"] == 3 and final["counts"][code] == 3


@pytest.mark.asyncio
async def test_removing_her_own_companion_after_the_deadline_keeps_the_vote(flow, clock):
    """Dasselbe, wenn paula ihre Begleitung selbst aus der Anmeldung nimmt."""
    leitung, event, people, _registrations, _anna = await setup_event(flow)
    poll, code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    clock.now = closes + timedelta(minutes=5)
    flow.act_as(people["paula"])
    edited = await flow.patch(f"/api/events/{event['id']}/registrations/me", json={"companions": []})
    assert edited.status_code == 200, edited.text
    final = await final_after_read(flow, leitung, event, poll)
    assert final["valid"] == 3 and final["counts"][code] == 3


@pytest.mark.asyncio
async def test_unlinking_the_companion_account_after_the_deadline_keeps_her_vote(flow, clock):
    """Die Leitung löst Annas Verknüpfung mit dem Konto: ihre Stimme als Begleitung geht, das Ergebnis behält sie."""
    leitung, event, people, registrations, anna_id = await setup_event(flow)
    poll, code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    clock.now = closes + timedelta(minutes=5)
    flow.act_as(leitung)
    unlinked = await flow.delete(f"/api/events/{event['id']}/registrations/{registrations['paula']['id']}/companions/{anna_id}/account")
    assert unlinked.status_code == 200, unlinked.text
    final = await final_after_read(flow, leitung, event, poll)
    assert final["valid"] == 3 and final["counts"][code] == 3


@pytest.mark.asyncio
async def test_account_erasure_after_the_deadline_keeps_the_votes(flow, clock):
    """Kontolöschung von paula: ihre Stimme und die ihrer Begleitung gehen - das Ergebnis der abgelaufenen Abstimmung nicht."""
    from services import account_erasure

    leitung, event, people, _registrations, _anna = await setup_event(flow)
    poll, code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    clock.now = closes + timedelta(minutes=5)
    await account_erasure.erase_related(flow.db, people["paula"], clock.now.isoformat())
    assert await flow.db.event_poll_votes.count_documents({"poll_id": poll["id"]}) == 1
    final = await final_after_read(flow, leitung, event, poll)
    assert final["valid"] == 3 and final["counts"][code] == 3


@pytest.mark.asyncio
async def test_a_change_before_the_deadline_freezes_nothing(flow, clock):
    """Vor der Frist bleibt alles offen: eine Abmeldung nimmt die Stimme aus dem laufenden Stand, eingefroren wird nichts."""
    leitung, event, people, registrations, _anna = await setup_event(flow)
    poll, code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    flow.act_as(leitung)
    changed = await flow.patch(f"/api/events/{event['id']}/registrations/{registrations['max']['id']}", json={"status": "no_show"})
    assert changed.status_code == 200, changed.text
    assert (await stored(flow, poll)).get("final_result") is None
    clock.now = closes + timedelta(minutes=5)
    assert (await admin_result(flow, leitung, event, poll))["result"]["valid"] == 2


# --------------------------------------------------------------------------- Zeitjob
@pytest.mark.asyncio
async def test_the_job_freezes_shortly_after_the_deadline_and_only_once(flow, clock):
    from services import event_polls

    leitung, event, people, registrations, _anna = await setup_event(flow)
    poll, code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    # Vor der Frist: nichts zu tun.
    assert (await event_polls.freeze_sweep(flow.db))["frozen"] == 0
    assert (await stored(flow, poll)).get("final_result") is None
    clock.now = closes + timedelta(seconds=30)
    first = await event_polls.freeze_sweep(flow.db)
    assert first["frozen"] == 1
    frozen = (await stored(flow, poll))["final_result"]
    assert frozen["valid"] == 3
    # Doppelter Lauf: nichts mehr - Zeitpunkt und Zahlen bleiben.
    clock.now = closes + timedelta(minutes=2)
    assert (await event_polls.freeze_sweep(flow.db))["frozen"] == 0
    assert (await stored(flow, poll))["final_result"] == frozen
    # Danach ändert ein Statuswechsel nichts mehr - und friert auch nicht noch einmal ein.
    flow.act_as(leitung)
    changed = await flow.patch(f"/api/events/{event['id']}/registrations/{registrations['max']['id']}", json={"status": "no_show"})
    assert changed.status_code == 200
    assert (await stored(flow, poll))["final_result"] == frozen


@pytest.mark.asyncio
async def test_freezing_an_event_twice_freezes_once(flow, clock):
    from services import event_polls

    leitung, event, people, _registrations, _anna = await setup_event(flow)
    poll, _code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    clock.now = closes + timedelta(minutes=1)
    assert await event_polls.freeze_ended(flow.db, event["id"]) == 1
    before = (await stored(flow, poll))["final_result"]
    clock.now = closes + timedelta(minutes=3)
    assert await event_polls.freeze_ended(flow.db, event["id"]) == 0
    assert (await stored(flow, poll))["final_result"] == before


@pytest.mark.asyncio
async def test_the_job_leaves_open_polls_and_polls_without_deadline_alone(flow, clock):
    from services import event_polls

    leitung, event, people, _registrations, _anna = await setup_event(flow)
    flow.act_as(leitung)
    body = {"question": "Ohne Frist?", "options": [{"label": "Ja"}, {"label": "Nein"}], "max_choices": 1}
    open_poll = (await flow.post(f"/api/admin/events/{event['id']}/polls", json=body)).json()
    clock.now = clock.now + timedelta(days=5)
    assert (await event_polls.freeze_sweep(flow.db))["frozen"] == 0
    assert (await stored(flow, open_poll)).get("final_result") is None


# --------------------------------------------------------------------------- Weitere Wege (Review-Runde)
@pytest.mark.asyncio
async def test_re_registering_after_the_deadline_does_not_bring_back_an_old_vote(flow, clock):
    """max stimmt, meldet sich vor der Frist ab (zählt nicht mehr) und nach der Frist wieder an: Seine alte Stimme zählt nicht."""
    leitung, event, people, _registrations, _anna = await setup_event(flow)
    poll, code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    flow.act_as(people["max"])
    left = await flow.delete(f"/api/events/{event['id']}/registrations/me")
    assert left.status_code == 200, left.text
    clock.now = closes + timedelta(minutes=5)
    flow.act_as(people["max"])
    again = await flow.post(f"/api/events/{event['id']}/registrations", json={"companion_count": 0})
    assert again.status_code == 200, again.text
    final = await final_after_read(flow, leitung, event, poll)
    assert final["valid"] == 2 and final["counts"][code] == 2


@pytest.mark.asyncio
async def test_a_new_link_that_unlinks_the_account_after_the_deadline_keeps_the_vote(flow, clock):
    """paula erzeugt für Anna einen neuen Link und löst dabei die Verknüpfung: Annas Stimme geht, das Ergebnis behält sie."""
    leitung, event, people, _registrations, anna_id = await setup_event(flow)
    poll, code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    clock.now = closes + timedelta(minutes=5)
    flow.act_as(people["paula"])
    link = await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{anna_id}/link", json={"unlink_account": True})
    assert link.status_code == 200, link.text
    assert await flow.db.event_poll_votes.count_documents({"voter_key": f"companion:{anna_id}"}) == 0
    final = await final_after_read(flow, leitung, event, poll)
    assert final["valid"] == 3 and final["counts"][code] == 3


@pytest.mark.asyncio
async def test_account_erasure_of_the_companion_after_the_deadline_keeps_her_vote(flow, clock):
    """Kontolöschung von Anna (Begleitung mit Konto, ``detach_account``): Stimme weg, Ergebnis bleibt."""
    from services import account_erasure

    leitung, event, people, _registrations, anna_id = await setup_event(flow)
    poll, code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    clock.now = closes + timedelta(minutes=5)
    await account_erasure.erase_related(flow.db, people["anna"], clock.now.isoformat())
    assert await flow.db.event_poll_votes.count_documents({"voter_key": f"companion:{anna_id}"}) == 0
    final = await final_after_read(flow, leitung, event, poll)
    assert final["valid"] == 3 and final["counts"][code] == 3


# --------------------------------------------------------------------------- Sperre belegt
@pytest.fixture
def short_waits(monkeypatch):
    from services import event_poll_freeze

    monkeypatch.setattr(event_poll_freeze, "POLL_LOCK_WAIT", 0.05)
    monkeypatch.setattr(event_poll_freeze, "FORCE_WAIT_SECONDS", 0.05, raising=False)
    monkeypatch.setattr(event_poll_freeze, "FORCE_ATTEMPTS", 2, raising=False)


@asynccontextmanager
async def held(flow, poll):
    """Ein anderer Worker hält die Sperre der Abstimmung (etwa eine hängende Stimme) - länger, als die Wege warten. Wie in der
    echten Datenbank mit eindeutigem Index je Sperre."""
    await flow.db.mutation_locks.create_index("resource", unique=True)
    resource = f"event_poll:{poll['id']}"
    await flow.db.mutation_locks.insert_one({"resource": resource, "owner": "anderer-worker",
                                             "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5)})
    try:
        yield
    finally:
        await flow.db.mutation_locks.delete_many({"resource": resource, "owner": "anderer-worker"})


@pytest.mark.asyncio
async def test_cancelling_with_a_busy_poll_refuses_and_changes_nothing(flow, clock, short_waits):
    leitung, event, people, _registrations, _anna = await setup_event(flow)
    poll, code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    clock.now = closes + timedelta(minutes=5)
    flow.act_as(leitung)
    async with held(flow, poll):
        refused = await flow.patch(f"/api/events/{event['id']}", json={"status": "cancelled"})
    assert refused.status_code == 409, refused.text
    assert "gleich noch einmal" in refused.json()["detail"]
    assert (await flow.db.events.find_one({"id": event["id"]}))["status"] != "cancelled"
    assert await flow.db.event_registrations.count_documents({"event_id": event["id"], "status": "cancelled"}) == 0
    assert (await stored(flow, poll)).get("final_result") is None
    # Danach geht es, und alle Stimmen zählen.
    flow.act_as(leitung)
    cancelled = await flow.patch(f"/api/events/{event['id']}", json={"status": "cancelled"})
    assert cancelled.status_code == 200, cancelled.text
    final = await final_after_read(flow, leitung, event, poll)
    assert final["valid"] == 3 and final["counts"][code] == 3


@pytest.mark.asyncio
async def test_a_status_change_with_a_busy_poll_refuses_and_changes_nothing(flow, clock, short_waits):
    leitung, event, people, registrations, _anna = await setup_event(flow)
    poll, _code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    clock.now = closes + timedelta(minutes=5)
    flow.act_as(leitung)
    async with held(flow, poll):
        refused = await flow.patch(f"/api/events/{event['id']}/registrations/{registrations['max']['id']}", json={"status": "no_show"})
    assert refused.status_code == 409, refused.text
    assert (await flow.db.event_registrations.find_one({"id": registrations["max"]["id"]}))["status"] == "registered"
    assert (await stored(flow, poll)).get("final_result") is None


@pytest.mark.asyncio
async def test_account_erasure_with_a_busy_poll_freezes_without_the_lock(flow, clock, short_waits):
    """Die Löschung wartet mehrmals; bleibt die Sperre belegt, friert sie ohne Sperre ein - die Abstimmung ist zu, gezählt
    wird nur bis zum Ende, geschrieben nur, solange ``final_result`` fehlt."""
    from services import account_erasure

    leitung, event, people, _registrations, _anna = await setup_event(flow)
    poll, code, closes = await poll_with_votes(flow, clock, leitung, event, people)
    clock.now = closes + timedelta(minutes=5)
    async with held(flow, poll):
        await account_erasure.erase_related(flow.db, people["paula"], clock.now.isoformat())
        final = (await stored(flow, poll)).get("final_result")
    assert final and final["valid"] == 3 and final["counts"][code] == 3


def test_the_job_is_planned():
    """Der Zeitjob steht im Scheduler - jede Minute, auf einem Replikat."""
    text = (pathlib.Path(__file__).resolve().parents[1] / "services" / "scheduler.py").read_text(encoding="utf-8")
    assert '_single_replica("event_poll_freeze"' in text and "freeze_sweep" in text
