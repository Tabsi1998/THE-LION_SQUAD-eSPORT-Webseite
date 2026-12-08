"""Dienstplan (#2635, Stufe 2): Erinnerungen am Vortag und kurz vor Beginn - Wiener Kalendertag auch in den Nächten der
Zeitumstellung, je Erinnerung genau einmal, nicht an Pausen, entfernte Blöcke oder abgesagte Events, keine bei Dienst direkt davor,
Ruhezeit: „kurz vor Beginn“ bricht durch, der Vortag wartet. Keine Mail. Feste Tage im März und Oktober 2027; Namen sind erfunden."""
import pathlib
import sys
from datetime import datetime, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from services import duty_reminders, quiet_hours  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


async def person(flow, name: str, *, areas=(), **fields) -> dict:
    user = await flow.add_user(role="player", name=name)
    extra = {"areas": list(areas), **fields}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": extra})
    user.update(extra)
    return user


async def ok(response, status: int = 200) -> dict:
    assert response.status_code == status, response.text
    return response.json()


async def plan(flow, event: dict, lead: dict, rows: list[tuple]) -> dict:
    """Bereiche Einlass und Bar, dann je Zeile (Person, Bereich, von, bis, Art) ein Block - veröffentlicht."""
    base = f"/api/admin/events/{event['id']}/duty"
    flow.act_as(lead)
    view = await ok(await flow.post(f"{base}/areas", json={"version": 0, "name": "Einlass", "place": "Haupteingang",
                                                            "contact_user_id": lead["id"], "contact_phone": "+43 660 1234567"}))
    view = await ok(await flow.post(f"{base}/areas", json={"version": view["roster"]["version"], "name": "Bar"}))
    areas = {area["name"]: area["id"] for area in view["roster"]["areas"]}
    day = view["event"]["days"][0]["date"]
    for user, area, start, end, kind in rows:
        view = await ok(await flow.post(f"{base}/shifts", json={"version": view["roster"]["version"], "user_id": user["id"], "area_id": areas[area],
                                                                 "kind": kind, "event_day": day, "start": start, "end": end}))
    return await ok(await flow.post(f"{base}/publish", json={"version": view["roster"]["version"]}))


async def reminders(flow, user: dict) -> list[dict]:
    return await flow.db.notifications.find({"user_id": user["id"], "kind": "duty_reminder"}, {"_id": 0}).to_list(50)


async def spring(flow):
    """Frühjahrsmesse am Sonntag der Umstellung auf Sommerzeit (28.03.2027, 23 Stunden)."""
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Helferin"), await person(flow, "Ben Theke")
    event = {"id": new_id(), "slug": "fruehjahrsmesse", "name": "Frühjahrsmesse", "status": "scheduled", "visibility": "public",
             "start_date": "2027-03-28T06:00:00+00:00", "end_date": "2027-03-28T21:30:00+00:00"}
    await flow.db.events.insert_one(dict(event))
    view = await plan(flow, event, lead, [
        (anna, "Einlass", "10:00", "14:00", "duty"), (anna, "Einlass", "12:00", "12:30", "break"), (anna, "Bar", "14:00", "18:00", "duty"),
        (ben, "Bar", "22:30", "23:30", "duty"),
    ])
    return lead, anna, ben, event, view


@pytest.mark.asyncio
async def test_vortag_je_person_eine_nachricht_mit_allen_diensten_des_wiener_tages(flow, monkeypatch):
    lead, anna, ben, event, _view = await spring(flow)
    now = utc("2027-03-27T16:00:00")  # 17:00 Wiener Zeit am Samstag
    monkeypatch.setattr(quiet_hours, "now_utc", lambda: now)
    # Mails aus dem Aufbau (Veröffentlichen) zählen nicht mit - gezählt wird, was die Erinnerung dazulegt (#2672).
    duty_mails = {"template_key": {"$regex": "^duty"}, "to": anna["email"]}
    mails_before = await flow.db.mail_jobs.count_documents(duty_mails)
    assert duty_reminders.vienna_day_window(datetime(2027, 3, 28).date()) == (utc("2027-03-27T23:00:00"), utc("2027-03-28T22:00:00"))
    result = await duty_reminders.send_day_before(flow.db, now=now)
    assert result == {"day": "2027-03-28", "people": 2, "sent": 2}
    [anna_note] = await reminders(flow, anna)
    assert anna_note["title"] == "Frühjahrsmesse: Morgen hast du 2 Dienste"
    assert anna_note["body"] == "10:00–14:00 Einlass (Haupteingang); 14:00–18:00 Bar. Alles weitere unter „Mein Dienst“."
    assert anna_note["url"] == "/dienst/fruehjahrsmesse" and anna_note["topic"] == "duty_roster"
    [ben_note] = await reminders(flow, ben)
    assert ben_note["title"] == "Frühjahrsmesse: Morgen hast du Dienst" and ben_note["body"].startswith("22:30–23:30 Bar")
    assert "660" not in anna_note["body"] and "Lena" not in anna_note["body"], "nie Telefon oder fremde Namen"
    assert await reminders(flow, lead) == []
    # Ein zweiter Lauf schickt nichts doppelt; keine Mail.
    assert (await duty_reminders.send_day_before(flow.db, now=now))["sent"] == 0
    mails_after = await flow.db.mail_jobs.count_documents(duty_mails)
    assert mails_after == mails_before
    # Zwei Tage vorher ist es noch nicht soweit.
    assert (await duty_reminders.send_day_before(flow.db, now=utc("2027-03-26T16:00:00")))["people"] == 0


@pytest.mark.asyncio
async def test_vortag_sagt_heute_nacht_fuer_dienste_vor_sechs_uhr(flow):
    """Review #2635: Ein Dienst um 00:30 ist am Vorabend „heute Nacht“, nicht „morgen“."""
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    nina, otto = await person(flow, "Nina Nacht"), await person(flow, "Otto Nacht")
    event = {"id": new_id(), "slug": "nachtmesse", "name": "Nachtmesse", "status": "scheduled", "visibility": "public",
             "start_date": "2027-03-27T23:00:00+00:00", "end_date": "2027-03-28T21:50:00+00:00"}
    await flow.db.events.insert_one(dict(event))
    await plan(flow, event, lead, [(nina, "Einlass", "00:30", "01:30", "duty"), (nina, "Bar", "23:00", "23:45", "duty"),
                                   (otto, "Bar", "05:30", "07:00", "duty")])
    await duty_reminders.send_day_before(flow.db, now=utc("2027-03-27T16:00:00"))
    [both] = await reminders(flow, nina)
    assert both["title"] == "Nachtmesse: Heute Nacht und morgen hast du 2 Dienste"
    assert both["body"].startswith("heute Nacht 00:30–01:30 Einlass (Haupteingang); morgen 23:00–23:45 Bar.")
    [night] = await reminders(flow, otto)
    assert night["title"] == "Nachtmesse: Heute Nacht um 05:30 hast du Dienst"
    assert night["body"].startswith("05:30–07:00 Bar.")


@pytest.mark.asyncio
async def test_vortag_im_oktober_hat_der_tag_25_stunden(flow):
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    carla = await person(flow, "Carla Nacht")
    event = {"id": new_id(), "slug": "herbstnacht", "name": "Herbstnacht", "status": "scheduled", "visibility": "public",
             "start_date": "2027-10-31T09:00:00+00:00", "end_date": "2027-10-31T23:00:00+00:00"}
    await flow.db.events.insert_one(dict(event))
    await plan(flow, event, lead, [(carla, "Bar", "23:15", "23:45", "duty")])
    assert duty_reminders.vienna_day_window(datetime(2027, 10, 31).date()) == (utc("2027-10-30T22:00:00"), utc("2027-10-31T23:00:00"))
    result = await duty_reminders.send_day_before(flow.db, now=utc("2027-10-30T15:00:00"))
    assert result["sent"] == 1, "23:15 Winterzeit liegt noch am selben Wiener Tag"
    assert (await reminders(flow, carla))[0]["body"].startswith("23:15–23:45 Bar")


@pytest.mark.asyncio
async def test_kurz_vor_beginn_einmal_nicht_bei_dienst_direkt_davor_und_mit_beginn_im_schluessel(flow, monkeypatch):
    lead, anna, ben, event, view = await spring(flow)
    clock = {"now": utc("2027-03-28T07:10:00")}  # 09:10 Sommerzeit
    monkeypatch.setattr(quiet_hours, "now_utc", lambda: clock["now"])
    assert await duty_reminders.send_soon(flow.db, now=clock["now"]) == {"due": 1, "sent": 1}
    [note] = await reminders(flow, anna)
    assert note["title"] == "Frühjahrsmesse: Dein Dienst beginnt um 10:00"
    assert note["meta"]["timely"] is True and note["meta"]["starts_at"] == "2027-03-28T08:00:00+00:00"
    assert (await duty_reminders.send_soon(flow.db, now=utc("2027-03-28T07:15:00")))["sent"] == 0, "je Dienst einmal"
    # 13:10: die Bar ab 14:00 schließt an den Einlass an - Anna ist schon da.
    assert (await duty_reminders.send_soon(flow.db, now=utc("2027-03-28T11:10:00")))["due"] == 0
    # Noch mehr als eine Stunde bis Ben: nichts.
    assert (await duty_reminders.send_soon(flow.db, now=utc("2027-03-28T19:20:00")))["due"] == 0

    # Die Leitung verschiebt Bens Dienst und veröffentlicht: der neue Beginn wird neu erinnert.
    base = f"/api/admin/events/{event['id']}/duty"
    flow.act_as(lead)
    view = await ok(await flow.get(base))
    ben_block = next(row for row in view["shifts"] if row["user_id"] == ben["id"])
    view = await ok(await flow.patch(f"{base}/shifts/{ben_block['id']}", json={"version": view["roster"]["version"], "start": "20:30", "end": "23:30"}))
    await ok(await flow.post(f"{base}/publish", json={"version": view["roster"]["version"]}))
    clock["now"] = utc("2027-03-28T17:45:00")
    assert (await duty_reminders.send_soon(flow.db, now=clock["now"]))["sent"] == 1
    assert [row["title"] for row in await reminders(flow, ben)] == ["Frühjahrsmesse: Dein Dienst beginnt um 20:30"]


@pytest.mark.asyncio
async def test_es_gilt_der_veroeffentlichte_stand_und_nicht_bei_abgesagten_events(flow):
    """Review #2635, einheitlich: Erinnert wird, wer veröffentlicht eingeteilt ist - auch wenn die Leitung den Block danach entfernt,
    aber noch nicht neu veröffentlicht hat. Erst mit dem Veröffentlichen entfällt er."""
    lead, anna, ben, event, view = await spring(flow)
    base = f"/api/admin/events/{event['id']}/duty"
    flow.act_as(lead)
    ben_block = next(row for row in view["shifts"] if row["user_id"] == ben["id"])
    view = await ok(await flow.delete(f"{base}/shifts/{ben_block['id']}", params={"version": view["roster"]["version"]}))
    day = await duty_reminders.send_day_before(flow.db, now=utc("2027-03-27T16:00:00"))
    assert day["people"] == 2 and len(await reminders(flow, ben)) == 1, "noch veröffentlicht - Ben kennt den Dienst"
    assert (await duty_reminders.send_soon(flow.db, now=utc("2027-03-28T19:45:00")))["due"] == 1
    await ok(await flow.post(f"{base}/publish", json={"version": view["roster"]["version"]}))
    assert (await duty_reminders.send_soon(flow.db, now=utc("2027-03-28T19:50:00")))["due"] == 0, "veröffentlicht entfernt: entfällt"
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"status": "cancelled"}})
    assert (await duty_reminders.send_soon(flow.db, now=utc("2027-03-28T07:10:00")))["due"] == 0
    assert (await duty_reminders.send_day_before(flow.db, now=utc("2027-03-27T16:05:00")))["sent"] == 0


@pytest.mark.asyncio
async def test_ruhezeit_kurz_vor_beginn_bricht_durch_der_vortag_wartet(flow, monkeypatch):
    lead, anna, ben, event, _view = await spring(flow)
    await flow.db.users.update_one({"id": ben["id"]}, {"$set": {"quiet_hours": {"enabled": True, "start": "21:00", "end": "23:00"}}})
    await flow.db.users.update_one({"id": anna["id"]}, {"$set": {"quiet_hours": {"enabled": True, "start": "16:00", "end": "08:00"}}})
    now = utc("2027-03-28T19:45:00")  # 21:45 Sommerzeit - Ben ist in der Ruhezeit, sein Dienst beginnt 22:30
    monkeypatch.setattr(quiet_hours, "now_utc", lambda: now)
    assert (await duty_reminders.send_soon(flow.db, now=now))["sent"] == 1
    [soon] = await reminders(flow, ben)
    assert not soon.get("quiet_hold_until"), "zeitkritisch: kommt sofort"

    evening = utc("2027-03-27T16:00:00")  # 17:00 Winterzeit - Anna ist in der Ruhezeit
    monkeypatch.setattr(quiet_hours, "now_utc", lambda: evening)
    await duty_reminders.send_day_before(flow.db, now=evening)
    [day] = await reminders(flow, anna)
    assert day.get("quiet_hold_until"), "die Erinnerung am Vortag wartet bis nach der Ruhezeit"
