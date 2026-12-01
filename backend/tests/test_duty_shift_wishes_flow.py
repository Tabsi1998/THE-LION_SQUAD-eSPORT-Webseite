"""Schicht-Wünsche (#2718) über die Routen: Die Leitung fragt ab (bisher Eingeteilte, Personensuche, früherer Plan), Helfer antworten je
Tag bis zur Frist, das Raster zeigt die Wünsche, „kann nicht“ ist ein Hinweis und nie eine Sperre. Datenschutz: nur eingeladene
Personen sehen ihre Abfrage, Kontolöschung, Auskunft und Frist. Namen sind erfunden.

Das Event liegt zehn Tage voraus. Listen aus der Datenbank werden nie nach ihrer Reihenfolge verglichen."""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402
from services import duty_shift_wishes, duty_time  # noqa: E402
from services.date_text import as_utc  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def person(flow, name: str, *, areas=()) -> dict:
    user = await flow.add_user(role="player", name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"areas": list(areas)}})
    return {**user, "areas": list(areas)}


async def make_event(flow, name: str = "Frühjahrsmesse", days_ahead: int = 10, hours: int = 12) -> dict:
    start = (now_utc() + timedelta(days=days_ahead)).replace(hour=8, minute=0, second=0, microsecond=0)
    event = {"id": new_id(), "slug": f"messe-{new_id()[:6]}", "name": name, "status": "scheduled", "visibility": "public",
             "start_date": start.isoformat(), "end_date": (start + timedelta(hours=hours)).isoformat()}
    await flow.db.events.insert_one(dict(event))
    return event


def day_of(event: dict) -> str:
    return duty_time.event_days(event)[0]["date"]


def base(event: dict) -> str:
    return f"/api/admin/events/{event['id']}/duty"


async def ok(response, status: int = 200) -> dict:
    assert response.status_code == status, response.text
    return response.json()


def shift_id(view: dict, name: str) -> str:
    return next(row["id"] for row in view["roster"]["shift_defs"] if row["name"] == name)


async def plan_with_shifts(flow, event: dict, lead: dict) -> dict:
    flow.act_as(lead)
    view = await ok(await flow.post(f"{base(event)}/areas", json={"version": 0, "name": "Einlass"}))
    return await ok(await flow.put(f"{base(event)}/shift-defs", json={"version": view["roster"]["version"], "shifts": [
        {"name": "Früh", "start": "10:00", "end": "14:00"}, {"name": "Spät", "start": "14:00", "end": "18:00"}]}))


def deadline_of(event: dict) -> str:
    return day_of(event)


@pytest.mark.asyncio
async def test_abfragen_antworten_und_im_raster_sehen(flow):
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna, ben, carla, fremd = [await person(flow, name) for name in ("Anna Wunsch", "Ben Wunsch", "Carla Alt", "Fritz Fremd")]
    # Ein früherer, veröffentlichter Plan mit Carla.
    old = await make_event(flow, "Herbstfest", days_ahead=3)
    flow.act_as(lead)
    old_view = await ok(await flow.post(f"{base(old)}/areas", json={"version": 0, "name": "Bar"}))
    old_view = await ok(await flow.post(f"{base(old)}/shifts", json={"version": old_view["roster"]["version"], "user_id": carla["id"],
                                                                      "area_id": old_view["roster"]["areas"][0]["id"], "event_day": day_of(old),
                                                                      "start": "12:00", "end": "16:00"}))
    await ok(await flow.post(f"{base(old)}/publish", json={"version": old_view["roster"]["version"]}))

    event = await make_event(flow)
    # Ohne Schichten gibt es nichts zu wünschen.
    early = await flow.post(f"{base(event)}/shift-wishes", json={"days": [day_of(event)], "deadline": deadline_of(event), "user_ids": [anna["id"]]})
    assert early.status_code == 409 and "Schichten" in early.json()["detail"]
    view = await plan_with_shifts(flow, event, lead)
    view = await ok(await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": anna["id"],
                                                                    "area_id": view["roster"]["areas"][0]["id"], "event_day": day_of(event),
                                                                    "shift_id": shift_id(view, "Spät")}))
    sources = await ok(await flow.get(f"{base(event)}/wish-sources"))
    assert [(row["event_id"], row["people"]) for row in sources["sources"]] == [(old["id"], 1)]

    view = await ok(await flow.post(f"{base(event)}/shift-wishes", json={
        "days": [day_of(event)], "deadline": deadline_of(event), "include_assigned": True, "user_ids": [ben["id"]], "from_event_id": old["id"]}))
    assert view["asked"]["invited"] == 3 and view["asked"]["new"] == 3 and view["asked"]["mails"] == 0, "Mail nur mit Haken"
    wishes = view["shift_wishes"]
    assert wishes["invited"] == 3 and wishes["answered"] == 0 and wishes["round"]["open"] is True
    assert sorted(row["name"] for row in wishes["rows"]) == ["Anna Wunsch", "Ben Wunsch", "Carla Alt"]
    for helper in (anna, ben, carla):
        note = await flow.db.notifications.find_one({"user_id": helper["id"], "title": {"$regex": "Schicht-Wünsche"}}, {"_id": 0})
        assert note and note["url"] == f"/dienst/{event['slug']}/wuensche" and note["meta"]["category"] == "duty_roster"
    assert not await flow.db.notifications.find_one({"user_id": fremd["id"]}, {"_id": 1})

    # Nicht eingeladen: 404 wie ohne Abfrage.
    flow.act_as(fremd)
    assert (await flow.get(f"/api/events/{event['slug']}/dienst/schicht-wuensche")).status_code == 404
    assert (await flow.put(f"/api/events/{event['slug']}/dienst/schicht-wuensche", json={"answers": [
        {"event_day": day_of(event), "choice": "all"}]})).status_code == 404
    flow.act_as(None)
    assert (await flow.get(f"/api/events/{event['slug']}/dienst/schicht-wuensche")).status_code == 404

    # Ben wünscht Früh, Anna kann nicht (ist aber in Spät eingeteilt), Carla ganzer Tag.
    flow.act_as(ben)
    mine = await ok(await flow.get(f"/api/events/{event['slug']}/dienst/schicht-wuensche"))
    assert mine["open"] is True and [option["label"] for option in mine["days"][0]["options"]] == ["Früh", "Spät", "Ganzer Tag", "Kann nicht"]
    assert mine["days"][0]["options"][0]["time"] == "10:00–14:00"
    mine = await ok(await flow.put(f"/api/events/{event['slug']}/dienst/schicht-wuensche", json={"answers": [
        {"event_day": day_of(event), "choice": shift_id(view, "Früh"), "note": "  ab   9 vor Ort  "}]}))
    assert (mine["days"][0]["choice"], mine["days"][0]["note"]) == (shift_id(view, "Früh"), "ab 9 vor Ort")
    bad = await flow.put(f"/api/events/{event['slug']}/dienst/schicht-wuensche", json={"answers": [{"event_day": day_of(event), "choice": "nacht"}]})
    assert bad.status_code == 400
    other_day = await flow.put(f"/api/events/{event['slug']}/dienst/schicht-wuensche", json={"answers": [{"event_day": "2031-01-01", "choice": "all"}]})
    assert other_day.status_code == 400
    flow.act_as(anna)
    await ok(await flow.put(f"/api/events/{event['slug']}/dienst/schicht-wuensche", json={"answers": [{"event_day": day_of(event), "choice": "cannot"}]}))
    flow.act_as(carla)
    await ok(await flow.put(f"/api/events/{event['slug']}/dienst/schicht-wuensche", json={"answers": [{"event_day": day_of(event), "choice": "all"}]}))

    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    rows = {row["name"]: (row["choice_label"], row["note"]) for row in view["shift_wishes"]["rows"]}
    assert rows == {"Anna Wunsch": ("Kann nicht", ""), "Ben Wunsch": ("Früh", "ab 9 vor Ort"), "Carla Alt": ("Ganzer Tag", "")}
    assert view["shift_wishes"]["answered"] == 3
    # „Kann nicht“ ist ein Hinweis - Anna bleibt eingeteilt.
    cannot = [hint for hint in view["hints"] if hint["code"] == "wish_cannot"]
    assert len(cannot) == 1 and "Anna Wunsch" in cannot[0]["text"] and "Spät 14:00–18:00" in cannot[0]["text"]
    assert len(view["shifts"]) == 1
    # Einteilen trotz „kann nicht“ geht (keine Sperre).
    view = await ok(await flow.post(f"{base(event)}/shifts/bulk", json={"version": view["roster"]["version"], "blocks": [
        {"user_id": ben["id"], "area_id": view["roster"]["areas"][0]["id"], "event_day": day_of(event), "shift_id": shift_id(view, "Früh")}]}))
    assert len(view["shifts"]) == 2

    # Abfrage beenden: danach ändert niemand mehr etwas.
    view = await ok(await flow.post(f"{base(event)}/shift-wishes/close"))
    assert view["shift_wishes"]["round"]["open"] is False
    flow.act_as(carla)
    late = await flow.put(f"/api/events/{event['slug']}/dienst/schicht-wuensche", json={"answers": [{"event_day": day_of(event), "choice": "cannot"}]})
    assert late.status_code == 409 and "Frist" in late.json()["detail"]


@pytest.mark.asyncio
async def test_mail_nur_mit_haken_frist_und_einmal_je_abfrage(flow):
    lead = await person(flow, "Lena Leitung", areas=["club"])
    anna = await person(flow, "Anna Mail")
    event = await make_event(flow)
    await plan_with_shifts(flow, event, lead)
    past = (now_utc() - timedelta(days=2)).date().isoformat()
    bad = await flow.post(f"{base(event)}/shift-wishes", json={"days": [day_of(event)], "deadline": past, "user_ids": [anna["id"]]})
    assert bad.status_code == 400 and "Vergangenheit" in bad.json()["detail"]
    nobody = await flow.post(f"{base(event)}/shift-wishes", json={"days": [day_of(event)], "deadline": deadline_of(event)})
    assert nobody.status_code == 400 and "mindestens eine Person" in nobody.json()["detail"]
    view = await ok(await flow.post(f"{base(event)}/shift-wishes", json={"days": [day_of(event)], "deadline": deadline_of(event),
                                                                          "user_ids": [anna["id"]], "mail": True}))
    assert view["asked"]["notified"] == 1
    assert view["asked"]["mails"] in (0, 1)  # nach den Einstellungen der Person - die Vorlage selbst prüft test_mail_catalog
    # Eine zweite Abfrage mit derselben Frist: die Antworten bleiben; wer schon alles beantwortet hat, bekommt keine Erinnerung.
    flow.act_as(anna)
    await ok(await flow.put(f"/api/events/{event['slug']}/dienst/schicht-wuensche", json={"answers": [{"event_day": day_of(event), "choice": "all"}]}))
    flow.act_as(lead)
    view = await ok(await flow.post(f"{base(event)}/shift-wishes", json={"days": [day_of(event)], "deadline": deadline_of(event), "user_ids": [anna["id"]]}))
    assert view["asked"]["new"] == 0 and view["shift_wishes"]["answered"] == 1
    assert await flow.db.notifications.count_documents({"user_id": anna["id"], "title": {"$regex": "Schicht-Wünsche"}}) == 1
    # Dienst-Übersicht und Merker im Menü auch ohne eingeteilten Dienst.
    flow.act_as(anna)
    overview = await ok(await flow.get("/api/users/me/duty"))
    assert [(row["kind"], row["url"], row["answered"]) for row in overview["shift_wishes"]] == [
        ("shift_wishes", f"/events/{event['slug']}/dienst/wuensche", True)]
    assert (await ok(await flow.get("/api/users/me/duty-rosters")))["shift_wishes"][0]["id"] == event["id"]
    # Nach der Frist: keine Zeile mehr.
    await flow.db.duty_shift_wishes.update_many({"event_id": event["id"]}, {"$set": {"invited_until": (now_utc() - timedelta(minutes=1)).isoformat()}})
    assert (await ok(await flow.get("/api/users/me/duty")))["shift_wishes"] == []


@pytest.mark.asyncio
async def test_wuensche_fallen_genau_30_tage_nach_dem_tag_weg(flow):
    """Review #2718 (L2): wie in DATA_PROTECTION.md - 30 Tage nach dem Tag (nach seinem Ende in Wien), nicht einen Tag später."""
    await flow.db.duty_shift_wishes.insert_one({"id": new_id(), "roster_id": "r", "event_id": "e", "user_id": "u", "event_day": "2026-03-01",
                                                "choice": "all", "note": "Notiz"})
    vienna = duty_time.VIENNA
    from datetime import datetime
    assert await duty_shift_wishes.purge(flow.db, now=datetime(2026, 3, 31, 23, 30, tzinfo=vienna)) == 0, "am 30. Tag danach noch da"
    assert await duty_shift_wishes.purge(flow.db, now=datetime(2026, 4, 1, 0, 30, tzinfo=vienna)) == 1, "danach weg"


@pytest.mark.asyncio
async def test_frist_je_person_nur_laenger_mit_nachricht_und_beendet_bleibt_beendet(flow):
    """Review #2718 (M1): Eine neue Abfrage ändert Frist und Stand der schon Gefragten nie still. Die Frist gilt je Person und
    wird nur länger (das Maximum aus alter und neuer); wird sie länger, kommt einmal „Mehr Zeit …“. Eine beendete Abfrage öffnet
    sich nur für die, die neu gefragt werden."""
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Früh"), await person(flow, "Ben Später")
    event = await make_event(flow, hours=80)
    await plan_with_shifts(flow, event, lead)
    days = [day["date"] for day in duty_time.event_days(event)]
    today = now_utc().astimezone(duty_time.VIENNA).date().isoformat()

    async def deadline(helper):
        flow.act_as(helper)
        view = await ok(await flow.get(f"/api/events/{event['slug']}/dienst/schicht-wuensche"))
        flow.act_as(lead)
        return view["deadline_at"], view["open"]

    async def longer(helper):
        return await flow.db.notifications.count_documents({"user_id": helper["id"], "title": {"$regex": "Mehr Zeit"}})

    await ok(await flow.post(f"{base(event)}/shift-wishes", json={"days": days[:1], "deadline": days[2], "user_ids": [anna["id"]]}))
    anna_before = await deadline(anna)
    # Ben mit kürzerer Frist dazu: Annas Frist bleibt, sie bekommt nichts.
    await ok(await flow.post(f"{base(event)}/shift-wishes", json={"days": days[:1], "deadline": today, "user_ids": [ben["id"]]}))
    assert await deadline(anna) == anna_before
    assert await flow.db.notifications.count_documents({"user_id": anna["id"]}) == 1
    # Kürzere Frist für Anna: es gilt die längere.
    await ok(await flow.post(f"{base(event)}/shift-wishes", json={"days": days[:1], "deadline": days[1], "user_ids": [anna["id"]]}))
    assert (await deadline(anna))[0] == anna_before[0]
    # Längere Frist: „Mehr Zeit …“ genau einmal, auch wenn die Leitung dieselbe Abfrage noch einmal schickt.
    view = await ok(await flow.post(f"{base(event)}/shift-wishes", json={"days": days[:1], "deadline": days[3], "user_ids": [anna["id"]]}))
    assert view["asked"]["extended"] == 1
    assert (await deadline(anna))[0] > anna_before[0]
    await ok(await flow.post(f"{base(event)}/shift-wishes", json={"days": days[:1], "deadline": days[3], "user_ids": [anna["id"]]}))
    assert await longer(anna) == 1 and await longer(ben) == 0
    note = await flow.db.notifications.find_one({"user_id": anna["id"], "title": {"$regex": "Mehr Zeit"}}, {"_id": 0})
    assert note["url"] == f"/dienst/{event['slug']}/wuensche" and "bis" in note["body"]

    # Beenden schließt für alle; eine neue Einladung öffnet nur für Ben wieder.
    await ok(await flow.post(f"{base(event)}/shift-wishes/close"))
    assert (await deadline(anna))[1] is False and (await deadline(ben))[1] is False
    view = await ok(await flow.post(f"{base(event)}/shift-wishes", json={"days": days[:1], "deadline": days[2], "user_ids": [ben["id"]]}))
    assert (await deadline(ben))[1] is True and (await deadline(anna))[1] is False
    assert view["shift_wishes"]["round"]["open"] is True, "die Abfrage läuft - für Ben"
    flow.act_as(anna)
    closed = await flow.put(f"/api/events/{event['slug']}/dienst/schicht-wuensche", json={"answers": [{"event_day": days[0], "choice": "all"}]})
    assert closed.status_code == 409


@pytest.mark.asyncio
async def test_kontoloeschung_auskunft_und_frist(flow):
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Weg"), await person(flow, "Ben Bleibt")
    event = await make_event(flow)
    view = await plan_with_shifts(flow, event, lead)
    await ok(await flow.post(f"{base(event)}/shift-wishes", json={"days": [day_of(event)], "deadline": deadline_of(event),
                                                                  "user_ids": [anna["id"], ben["id"]]}))
    for helper, note in ((anna, "Nur vormittags"), (ben, "")):
        flow.act_as(helper)
        await ok(await flow.put(f"/api/events/{event['slug']}/dienst/schicht-wuensche", json={"answers": [
            {"event_day": day_of(event), "choice": shift_id(view, "Früh"), "note": note}]}))
    flow.act_as(anna)
    rows = (await ok(await flow.get("/api/dsgvo/export-my-data")))["duty_shift_wishes"]
    assert [(row["event_day"], row["choice"], row["note"]) for row in rows] == [(day_of(event), shift_id(view, "Früh"), "Nur vormittags")]
    assert "user_id" not in rows[0] and ben["id"] not in str(rows)

    assert (await flow.post("/api/dsgvo/anonymize-me")).status_code == 200
    assert await flow.db.duty_shift_wishes.count_documents({"user_id": anna["id"]}) == 0
    assert await flow.db.duty_shift_wishes.count_documents({"user_id": ben["id"]}) == 1
    await duty_shift_wishes.scrub_person(flow.db, lead["id"])
    assert await flow.db.duty_shift_wishes.count_documents({"invited_by": lead["id"]}) == 0

    # 30 Tage nach dem Tag: weg. Davor bleibt alles.
    day = duty_time.event_days(event)[0]["start_at"]
    assert await duty_shift_wishes.purge(flow.db, now=as_utc(day) + timedelta(days=20)) == 0
    assert await duty_shift_wishes.purge(flow.db, now=as_utc(day) + timedelta(days=33)) == 1
    assert await flow.db.duty_shift_wishes.count_documents({}) == 0
