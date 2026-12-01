"""Dienstplan für Helfer (#2635, Stufe 1): Rechte, Einteilen mit Sperre und Stand, Veröffentlichen mit genau einer Nachricht je
Person, „Mein Dienst“ nur für Eingeteilte, Hinweis beim Verschieben, Datenschutz. Namen sind erfunden.

Termine relativ zu heute (das Event liegt zehn Tage voraus); die Uhrzeiten der Blöcke (12:00–16:00) liegen in Sommer- und
Winterzeit im Event. Listen aus der Datenbank werden nie nach ihrer Reihenfolge verglichen."""
import asyncio
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import InterleavedReads, make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402
from services import duty_roster, duty_time  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def person(flow, name: str, *, areas=(), role: str = "player", **fields) -> dict:
    user = await flow.add_user(role=role, name=name)
    extra = {"areas": list(areas), **fields}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": extra})
    user.update(extra)
    return user


async def make_event(flow, *, days_ahead: int = 10, visibility: str = "public", hours: int = 12, **extra) -> dict:
    start = (now_utc() + timedelta(days=days_ahead)).replace(hour=8, minute=0, second=0, microsecond=0)
    event = {"id": new_id(), "slug": f"fruehlingsfest-{new_id()[:6]}", "name": "Frühlingsfest", "status": "scheduled",
             "visibility": visibility, "start_date": start.isoformat(), "end_date": (start + timedelta(hours=hours)).isoformat(), **extra}
    await flow.db.events.insert_one(dict(event))
    return event


def day_of(event: dict) -> str:
    return duty_time.event_days(event)[0]["date"]


def base(event: dict) -> str:
    return f"/api/admin/events/{event['id']}/duty"


async def ok(response, status: int = 200) -> dict:
    assert response.status_code == status, response.text
    return response.json()


async def add_area(flow, event: dict, version: int, name: str = "Einlass", **fields) -> dict:
    return await ok(await flow.post(f"{base(event)}/areas", json={"version": version, "name": name, **fields}))


async def add_shift(flow, event: dict, view: dict, user: dict, area_name: str, start: str = "12:00", end: str = "16:00", *,
                    kind: str = "duty", status: int = 200) -> dict:
    area = next(area for area in view["roster"]["areas"] if area["name"] == area_name)
    response = await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": user["id"], "area_id": area["id"],
                                                               "kind": kind, "event_day": day_of(event), "start": start, "end": end})
    return await ok(response, status)


async def planned(flow, event: dict, lead: dict, helpers: list[dict]) -> dict:
    """Zwei Bereiche (Einlass mit Ansprechperson und Telefon, Bar) und je Helfer ein Dienst - abwechselnd."""
    flow.act_as(lead)
    view = await add_area(flow, event, 0, "Einlass", tasks=["Bänder ausgeben", "Taschen ansehen"], place="Haupteingang",
                          contact_user_id=lead["id"], contact_phone="+43 660 1234567", color="#23AAE1")
    view = await add_area(flow, event, view["roster"]["version"], "Bar")
    for index, helper in enumerate(helpers):
        view = await add_shift(flow, event, view, helper, "Einlass" if index % 2 == 0 else "Bar")
    return view


async def notes(flow, user: dict) -> list[dict]:
    return await flow.db.notifications.find({"user_id": user["id"], "kind": "duty_roster"}, {"_id": 0}).to_list(50)


# ---------------------------------------------------------------- Rechte

@pytest.mark.asyncio
async def test_einteilen_duerfen_turnierleitung_und_vereinsverwaltung_mit_zwei_faktor(flow):
    event = await make_event(flow)
    allowed = [await person(flow, "Leitung", areas=["tournaments"]), await person(flow, "Vorstand", areas=["club"]),
               await flow.add_user(role="tournament_admin", name="Turnierleitung")]
    for lead in allowed:
        flow.act_as(lead)
        assert (await flow.get(base(event))).status_code == 200, lead["display_name"]
        assert (await flow.get("/api/admin/duty-rosters")).status_code == 200
    refused = [await person(flow, "Community"), await person(flow, "Moderation", role="moderator"),
               await person(flow, "Redaktion", areas=["content"]),
               await person(flow, "Ohne Zwei-Faktor", areas=["tournaments"], auth_mfa_verified=False)]
    for other in refused:
        flow.act_as(other)
        assert (await flow.get(base(event))).status_code == 403, other["display_name"]
        assert (await flow.post(f"{base(event)}/areas", json={"version": 0, "name": "Einlass"})).status_code == 403
        assert (await flow.post(f"{base(event)}/publish", json={"version": 0})).status_code == 403
    assert await flow.db.duty_rosters.count_documents({}) == 0
    flow.act_as(None)
    assert (await flow.get(base(event))).status_code == 401


@pytest.mark.asyncio
async def test_personensuche_findet_alle_konten_aber_nur_fuer_die_leitung(flow):
    lead = await person(flow, "Leitung", areas=["club"])
    community = await person(flow, "Zoe Gastfreundlich")
    flow.act_as(lead)
    hits = await ok(await flow.get("/api/admin/people/search", params={"purpose": "duty_roster", "q": "Zoe"}))
    assert [hit["id"] for hit in hits] == [community["id"]] and hits[0]["context"] == "Community"
    flow.act_as(community)
    assert (await flow.get("/api/admin/people/search", params={"purpose": "duty_roster", "q": "Zoe"})).status_code == 403


# ---------------------------------------------------------------- Einteilen

@pytest.mark.asyncio
async def test_ueberschneidung_ist_gesperrt_pause_im_dienst_nicht_und_der_stand_schuetzt(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    helper = await person(flow, "Anna Helferin")
    event = await make_event(flow)
    view = await planned(flow, event, lead, [helper])
    version = view["roster"]["version"]
    assert view["shifts"][0]["minutes"] == 240 and view["shifts"][0]["state"] == "new"

    clash = await add_shift(flow, event, view, helper, "Bar", "15:00", "17:00", status=409)
    assert "Überschneidungen bei einer Person gehen nicht" in clash["detail"]
    view = await ok(await flow.get(base(event)))
    assert view["roster"]["version"] == version and len(view["shifts"]) == 1, "nichts gespeichert, kein neuer Stand"

    view = await add_shift(flow, event, view, helper, "Einlass", "14:00", "14:30", kind="break")
    assert sorted(shift["kind"] for shift in view["shifts"]) == ["break", "duty"]
    assert view["roster"]["version"] == version + 1

    stale = await flow.post(f"{base(event)}/shifts", json={"version": version, "user_id": helper["id"], "area_id": view["roster"]["areas"][1]["id"],
                                                            "event_day": day_of(event), "start": "17:00", "end": "18:00"})
    assert stale.status_code == 409 and "jemand anderes" in stale.json()["detail"]
    assert await flow.db.duty_shifts.count_documents({"event_id": event["id"]}) == 2

    # Nachtdienst über Mitternacht: Dauer aus UTC, Ende am nächsten Kalendertag.
    view = await add_shift(flow, event, view, await person(flow, "Ben Nacht"), "Bar", "22:00", "02:00")
    night = next(shift for shift in view["shifts"] if shift["start"] == "22:00")
    assert night["minutes"] == 240 and night["end"] == "02:00"
    assert night["end_at"][:10] > night["start_at"][:10], "das Ende liegt am nächsten Tag"

    # Nur das Ende ändern: der Beginn bleibt, wie er war.
    view = await ok(await flow.patch(f"{base(event)}/shifts/{night['id']}", json={"version": view["roster"]["version"], "end": "03:00"}))
    longer = next(shift for shift in view["shifts"] if shift["id"] == night["id"])
    assert (longer["start"], longer["end"], longer["minutes"]) == ("22:00", "03:00", 300)

    gone = await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": "gibt-es-nicht",
                                                           "area_id": view["roster"]["areas"][0]["id"], "event_day": day_of(event), "start": "12:00", "end": "13:00"})
    assert gone.status_code == 400 and "Person" in gone.json()["detail"]
    wrong_day = await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": helper["id"],
                                                                "area_id": view["roster"]["areas"][0]["id"], "event_day": "2001-01-01", "start": "12:00", "end": "13:00"})
    assert wrong_day.status_code == 400 and "Tag" in wrong_day.json()["detail"]


@pytest.mark.asyncio
async def test_bereich_mit_diensten_laesst_sich_nicht_loeschen_und_hinweise_kommen_mit(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    helper = await person(flow, "Anna Helferin")
    event = await make_event(flow)
    view = await planned(flow, event, lead, [helper])
    einlass = view["roster"]["areas"][0]
    refused = await flow.delete(f"{base(event)}/areas/{einlass['id']}", params={"version": view["roster"]["version"]})
    assert refused.status_code == 409 and "noch Dienste" in refused.json()["detail"]
    # Mindestbesetzung 2 am Einlass, eingeteilt ist eine Person: ein Hinweis, keine Sperre.
    view = await ok(await flow.patch(f"{base(event)}/areas/{einlass['id']}", json={
        "version": view["roster"]["version"], "staffing": [{"event_day": day_of(event), "start": "12:00", "end": "16:00", "min": 2, "want": 3}]}))
    assert [hint["code"] for hint in view["hints"]] == ["understaffed"]
    segments = view["coverage"][einlass["id"]][day_of(event)]
    assert {segment["state"] for segment in segments} == {"short"} and segments[0]["count"] == 1
    # Telefon nur mit Ziffern - und die Farbe ist ein Farbwert.
    bad = await flow.patch(f"{base(event)}/areas/{einlass['id']}", json={"version": view["roster"]["version"], "contact_phone": "ruf mich an"})
    assert bad.status_code == 400
    bar = view["roster"]["areas"][1]
    moved = await ok(await flow.post(f"{base(event)}/areas/{bar['id']}/move", json={"version": view["roster"]["version"], "direction": "up"}))
    assert [area["name"] for area in moved["roster"]["areas"]] == ["Bar", "Einlass"]
    deleted = await ok(await flow.delete(f"{base(event)}/areas/{bar['id']}", params={"version": moved["roster"]["version"]}))
    assert [area["name"] for area in deleted["roster"]["areas"]] == ["Einlass"]


@pytest.mark.asyncio
async def test_event_ohne_termin_hat_keinen_tag_zum_einteilen(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    event = await make_event(flow, start_date=None, end_date=None)
    flow.act_as(lead)
    view = await add_area(flow, event, 0)
    refused = await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": lead["id"],
                                                              "area_id": view["roster"]["areas"][0]["id"], "event_day": "2030-01-01", "start": "12:00", "end": "13:00"})
    assert refused.status_code == 409 and "Termin" in refused.json()["detail"]


# ---------------------------------------------------------------- Veröffentlichen

@pytest.mark.asyncio
async def test_veroeffentlichen_meldet_jeder_person_genau_einmal_genau_ihre_aenderungen(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna, ben, carla = await person(flow, "Anna Helferin"), await person(flow, "Ben Helfer"), await person(flow, "Carla Neu")
    event = await make_event(flow)
    view = await planned(flow, event, lead, [anna, ben])
    assert view["pending"]["first_publish"] is True and view["pending"]["count"] == 2

    published = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    assert published["sent"]["recipients"] == 2 and published["sent"]["first"] is True
    assert published["roster"]["status"] == "published" and published["pending"]["has_changes"] is False
    for helper in (anna, ben):
        rows = await notes(flow, helper)
        assert len(rows) == 1 and rows[0]["title"] == "Frühlingsfest: Dein Dienstplan"
        # Glocke und Push: /dienst/<event> - die App öffnet dafür (bis Stufe 3) die Glocke statt der Event-Seite; die Website leitet weiter.
        assert rows[0]["url"] == f"/dienst/{event['slug']}" and rows[0]["topic"] == "duty_roster"
        assert "+43" not in rows[0]["body"], "nie ein Telefon in der Nachricht"
    mails = await flow.db.mail_jobs.find({"template_key": "duty_roster_published"}, {"_id": 0, "to": 1, "html": 1}).to_list(10)
    assert sorted(mail["to"] for mail in mails) == sorted([anna["email"], ben["email"]])
    # Auch die Mail nennt /dienst/<event>: /events/ ist ein App Link und öffnete in der App die Event-Seite (Review #2635).
    assert all("660" not in mail["html"] and f"/dienst/{event['slug']}" in mail["html"] and "/events/" not in mail["html"] for mail in mails)

    again = await flow.post(f"{base(event)}/publish", json={"version": published["roster"]["version"]})
    assert again.status_code == 409 and "keine Änderungen" in again.json()["detail"]

    # Anna später, Ben entfällt, Carla neu dazu.
    view = published
    anna_shift = next(shift for shift in view["shifts"] if shift["user_id"] == anna["id"])
    view = await ok(await flow.patch(f"{base(event)}/shifts/{anna_shift['id']}", json={"version": view["roster"]["version"], "start": "13:00", "end": "17:00"}))
    ben_shift = next(shift for shift in view["shifts"] if shift["user_id"] == ben["id"])
    view = await ok(await flow.delete(f"{base(event)}/shifts/{ben_shift['id']}", params={"version": view["roster"]["version"]}))
    assert [row["name"] for row in view["removed"]] == ["Ben Helfer"], "entfernt, aber noch nicht gemeldet"
    view = await add_shift(flow, event, view, carla, "Bar")
    pending = {row["name"]: row for row in view["pending"]["people"]}
    assert {name: row["kind"] for name, row in pending.items()} == {"Anna Helferin": "changed", "Ben Helfer": "removed", "Carla Neu": "new"}
    assert pending["Anna Helferin"]["lines"][0].startswith("Geändert:") and "(vorher" in pending["Anna Helferin"]["lines"][0]

    changed = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    assert changed["sent"]["recipients"] == 3 and changed["removed"] == []
    titles = {helper["display_name"]: sorted(row["title"] for row in await notes(flow, helper)) for helper in (anna, ben, carla)}
    assert titles == {
        "Anna Helferin": ["Frühlingsfest: Dein Dienst hat sich geändert", "Frühlingsfest: Dein Dienstplan"],
        "Ben Helfer": ["Frühlingsfest: Dein Dienst entfällt", "Frühlingsfest: Dein Dienstplan"],
        "Carla Neu": ["Frühlingsfest: Dein Dienstplan"],
    }
    assert await flow.db.duty_shifts.count_documents({"user_id": ben["id"]}) == 0, "der entfernte Block ist jetzt weg"
    changed_mails = await flow.db.mail_jobs.find({"template_key": "duty_roster_changed"}, {"_id": 0, "to": 1}).to_list(10)
    assert sorted(mail["to"] for mail in changed_mails) == sorted([anna["email"], ben["email"]])

    # Ein zweiter Lauf derselben Fassung schickt nichts doppelt.
    roster = await flow.db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0})
    resent = await duty_roster._notify(flow.db, event, roster, roster["version"],
                                       {anna["id"]: {"kind": "changed", "lines": ["Geändert: nochmal"]}}, starts={})
    assert resent["notified"] == 0 and len(await notes(flow, anna)) == 2
    audit = await flow.db.audit_logs.find({"action": "duty.publish", "target_id": event["id"]}, {"_id": 0}).to_list(5)
    assert len(audit) == 2 and all("Anna" not in str(row) for row in audit), "im Protokoll nur Kennungen"


@pytest.mark.asyncio
async def test_bereich_geaendert_meldet_nur_wer_dort_eingeteilt_ist(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Helferin"), await person(flow, "Ben Helfer")
    event = await make_event(flow)
    view = await planned(flow, event, lead, [anna, ben])
    view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    einlass = view["roster"]["areas"][0]
    view = await ok(await flow.patch(f"{base(event)}/areas/{einlass['id']}", json={"version": view["roster"]["version"], "place": "Seiteneingang"}))
    assert [(row["name"], row["lines"]) for row in view["pending"]["people"]] == [("Anna Helferin", ["Bereich Einlass: Ort geändert"])]
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    assert len(await notes(flow, anna)) == 2 and len(await notes(flow, ben)) == 1


@pytest.mark.asyncio
async def test_gleichzeitig_veroeffentlichen_geht_genau_einmal_hinaus(flow, monkeypatch):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    helpers = [await person(flow, f"Helfer {index}") for index in range(3)]
    event = await make_event(flow)
    view = await planned(flow, event, lead, helpers)
    from routes import duty_roster_routes

    # Beide lesen den Plan, bevor einer schreibt - wie zwei Worker auf echtem MongoDB.
    gate = InterleavedReads(flow.db, "duty_rosters")
    monkeypatch.setattr(duty_roster_routes, "get_db", lambda: gate)
    first, second = await asyncio.gather(
        flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}),
        flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}),
    )
    assert sorted([first.status_code, second.status_code]) == [200, 409]
    for helper in helpers:
        assert len(await notes(flow, helper)) == 1
    assert await flow.db.mail_jobs.count_documents({"template_key": "duty_roster_published"}) == 3
    roster = await flow.db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0})
    assert roster["published_version"] == view["roster"]["version"] + 1


@pytest.mark.asyncio
async def test_leerer_plan_wird_nicht_veroeffentlicht(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    event = await make_event(flow)
    flow.act_as(lead)
    view = await add_area(flow, event, 0)
    refused = await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]})
    assert refused.status_code == 400 and "Noch niemand" in refused.json()["detail"]


# ---------------------------------------------------------------- Mein Dienst

@pytest.mark.asyncio
async def test_mein_dienst_nur_fuer_eingeteilte_mit_ganzem_plan_und_telefon_nur_im_eigenen_bereich(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna, ben, other = await person(flow, "Anna Helferin"), await person(flow, "Ben Helfer"), await person(flow, "Nicht eingeteilt")
    event = await make_event(flow, visibility="members")
    view = await planned(flow, event, lead, [anna, ben])
    url = f"/api/events/{event['slug']}/dienst"
    flow.act_as(anna)
    assert (await flow.get(url)).status_code == 404, "vor dem Veröffentlichen gibt es nichts zu sehen"
    flow.act_as(lead)
    view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))

    flow.act_as(anna)
    mine = await ok(await flow.get(url))
    assert [(block["start"], block["end"]) for block in mine["mine"]] == [("12:00", "16:00")]
    areas = {area["name"]: area for area in mine["areas"]}
    assert areas["Einlass"]["contact_phone"] == "+43 660 1234567" and areas["Einlass"]["contact_name"] == "Leitung"
    assert areas["Einlass"]["tasks"] == ["Bänder ausgeben", "Taschen ansehen"] and areas["Einlass"]["mine"] is True
    assert areas["Bar"]["contact_phone"] is None and areas["Bar"]["mine"] is False
    names = sorted(block["name"] for day in mine["plan"] for area in day["areas"] for block in area["blocks"])
    assert names == ["Anna Helferin", "Ben Helfer"], "der ganze Plan mit Namen"
    assert mine["event"]["url"] is None, "die vereinsinterne Event-Seite bleibt zu - der Dienst geht trotzdem"
    assert mine["first_seen"] is True
    assert (await flow.db.duty_shifts.find_one({"user_id": anna["id"]}, {"_id": 0}))["seen_at"]
    assert (await ok(await flow.get(url)))["first_seen"] is False

    flow.act_as(ben)
    assert "+43" not in (await flow.get(url)).text, "Telefon nur für den eigenen Bereich"
    for outsider in (other, lead, None):
        flow.act_as(outsider)
        assert (await flow.get(url)).status_code == 404

    # Nicht veröffentlichte Änderungen sieht die Helferin noch nicht.
    flow.act_as(lead)
    shift = next(row for row in view["shifts"] if row["user_id"] == anna["id"])
    await ok(await flow.patch(f"{base(event)}/shifts/{shift['id']}", json={"version": view["roster"]["version"], "start": "13:00", "end": "17:00"}))
    flow.act_as(anna)
    assert [(block["start"], block["end"]) for block in (await ok(await flow.get(url)))["mine"]] == [("12:00", "16:00")]


@pytest.mark.asyncio
async def test_dienst_uebersicht_und_merker_fuer_community_helfer(flow):
    from routes.auth_routes import with_areas

    lead = await person(flow, "Leitung", areas=["club"])
    anna, nobody = await person(flow, "Anna Helferin"), await person(flow, "Niemand")
    parent = await make_event(flow, days_ahead=9, hours=40)
    event = await make_event(flow, parent_event_id=parent["id"])
    view = await planned(flow, event, lead, [anna])
    assert (await with_areas(anna))["has_duty_roster"] is False, "erst mit dem Veröffentlichen"
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    assert (await with_areas(anna))["has_duty_roster"] is True and (await with_areas(nobody))["has_duty_roster"] is False

    flow.act_as(anna)
    rows = (await ok(await flow.get("/api/users/me/duty")))["rosters"]
    assert [(row["title"], row["url"], row["unseen"], row["parent"]) for row in rows] == [
        ("Frühlingsfest", f"/events/{event['slug']}/dienst", True, "Frühlingsfest")]
    await flow.get(f"/api/events/{event['slug']}/dienst")
    assert (await ok(await flow.get("/api/users/me/duty")))["rosters"][0]["unseen"] is False
    flow.act_as(nobody)
    assert (await ok(await flow.get("/api/users/me/duty")))["rosters"] == []

    flow.act_as(lead)
    overview = {row["id"]: row for row in (await ok(await flow.get("/api/admin/duty-rosters")))["events"]}
    assert overview[event["id"]]["roster"]["status"] == "published" and overview[event["id"]]["parent"] == "Frühlingsfest"
    assert overview[parent["id"]]["roster"] is None


# ---------------------------------------------------------------- Rund ums Event

@pytest.mark.asyncio
async def test_verschoben_heisst_dienstplan_pruefen_und_loeschen_nimmt_den_plan_mit(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Helferin")
    event = await make_event(flow)
    view = await planned(flow, event, lead, [anna])
    moved_start = (now_utc() + timedelta(days=11)).replace(hour=8, minute=0, second=0, microsecond=0)
    patched = await flow.patch(f"/api/events/{event['id']}", json={"start_date": moved_start.isoformat(),
                                                                   "end_date": (moved_start + timedelta(hours=12)).isoformat()})
    assert patched.status_code == 200, patched.text
    view = await ok(await flow.get(base(event)))
    assert view["roster"]["schedule_changed_at"], "Hinweis „Dienstplan prüfen“"
    assert view["shifts"][0]["event_day"] == day_of(event), "kein Block verschiebt sich von selbst"
    assert any(hint["code"] == "outside" for hint in view["hints"])
    checked = await ok(await flow.post(f"{base(event)}/schedule-checked", json={"version": view["roster"]["version"]}))
    assert checked["roster"]["schedule_changed_at"] is None

    deleted = await flow.delete(f"/api/events/{event['id']}")
    assert deleted.status_code == 200, deleted.text
    assert await flow.db.duty_rosters.count_documents({"event_id": event["id"]}) == 0
    assert await flow.db.duty_shifts.count_documents({"event_id": event["id"]}) == 0


@pytest.mark.asyncio
async def test_zeitumstellung_ueber_die_route(flow):
    """Feste Nacht der Zeitumstellung im Oktober: hier hängt nichts an „jetzt“."""
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Nacht")
    event = {"id": new_id(), "slug": "herbstnacht", "name": "Herbstnacht", "status": "scheduled", "visibility": "public",
             "start_date": "2027-10-30T16:00:00+00:00", "end_date": "2027-10-31T05:00:00+00:00"}
    await flow.db.events.insert_one(dict(event))
    flow.act_as(lead)
    view = await add_area(flow, event, 0, "Bar")
    view = await add_shift(flow, event, view, anna, "Bar", "22:00", "06:00")
    assert view["shifts"][0]["minutes"] == 9 * 60, "die Nacht hat eine Stunde mehr"
    assert (view["shifts"][0]["start"], view["shifts"][0]["end"]) == ("22:00", "06:00")


# ---------------------------------------------------------------- Datenschutz

@pytest.mark.asyncio
async def test_auskunft_und_loeschung(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Helferin")
    event = await make_event(flow)
    flow.act_as(lead)
    view = await add_area(flow, event, 0, "Einlass", contact_user_id=anna["id"], contact_phone="+43 660 7654321")
    view = await add_shift(flow, event, view, anna, "Einlass")
    view = await add_shift(flow, event, view, lead, "Einlass")
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))

    flow.act_as(anna)
    export = (await flow.get("/api/dsgvo/export-my-data")).json()
    assert len(export["duty_shifts"]) == 1 and export["duty_shifts"][0]["event_id"] == event["id"]
    assert lead["id"] not in str(export["duty_shifts"]), "keine Kennungen anderer"
    assert export["duty_contacts"] == [{"event_id": event["id"], "area": "Einlass", "contact_phone": "+43 660 7654321"}]

    assert (await flow.post("/api/dsgvo/anonymize-me")).status_code == 200
    assert await flow.db.duty_shifts.count_documents({"user_id": anna["id"]}) == 0
    assert await flow.db.duty_shifts.count_documents({"user_id": lead["id"]}) == 1
    roster = await flow.db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0})
    for area in roster["areas"] + roster["published_areas"]:
        assert area["contact_user_id"] is None and area["contact_phone"] is None


# ---------------------------------------------------------------- Absage (Review #2635, Punkt 1)

@pytest.mark.asyncio
async def test_absage_meldet_allen_eingeteilten_dienst_entfaellt_je_durchgang_einmal(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Helferin"), await person(flow, "Ben Helfer")
    event = await make_event(flow)
    view = await planned(flow, event, lead, [anna, ben])
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))

    async def cancelled_titles(helper):
        return [row["title"] for row in await notes(flow, helper) if "abgesagt" in row["title"]]

    cancelled = await ok(await flow.patch(f"/api/events/{event['id']}", json={"status": "cancelled", "cancel_reason": "Halle gesperrt"}))
    assert cancelled["cancellation"]["duty"] == {"recipients": 2, "notified": 2, "mails": 2}
    for helper in (anna, ben):
        assert await cancelled_titles(helper) == ["Frühlingsfest: Dienst entfällt – Event abgesagt"]
    # Der Grund steht in Glocke und Push (Text der Nachricht) und in der Mail (Review #2635).
    body = next(row["body"] for row in await notes(flow, anna) if "abgesagt" in row["title"])
    assert body.startswith("Das Event ist abgesagt. Grund: Halle gesperrt. Entfällt: ")
    first_mail = await flow.db.mail_jobs.find_one({"template_key": "duty_roster_changed", "to": anna["email"]}, {"_id": 0, "html": 1})
    assert "Grund: Halle gesperrt" in first_mail["html"]
    # Noch einmal „abgesagt“ speichern: derselbe Durchgang, nichts doppelt.
    assert (await flow.patch(f"/api/events/{event['id']}", json={"status": "cancelled"})).status_code == 200
    assert len(await cancelled_titles(anna)) == 1
    # Zurückgenommen und wieder abgesagt: ein neuer Durchgang, eine neue Nachricht.
    assert (await flow.patch(f"/api/events/{event['id']}", json={"status": "scheduled"})).status_code == 200
    assert (await flow.patch(f"/api/events/{event['id']}", json={"status": "cancelled"})).status_code == 200
    assert len(await cancelled_titles(anna)) == 2
    mails = await flow.db.mail_jobs.find({"template_key": "duty_roster_changed", "to": anna["email"]}, {"_id": 0, "html": 1}).to_list(5)
    # Dazwischen die Mail „findet doch statt“ der zurückgenommenen Absage.
    assert sum("findet doch statt" in mail["html"] for mail in mails) == 1
    mails = [mail for mail in mails if "findet doch statt" not in mail["html"]]
    assert len(mails) == 2 and all("abgesagt" in mail["html"] and "660" not in mail["html"] and f"/dienst/{event['slug']}" in mail["html"] for mail in mails)
    flow.act_as(anna)
    assert (await ok(await flow.get(f"/api/events/{event['slug']}/dienst")))["event"]["cancelled"] is True


@pytest.mark.asyncio
async def test_absage_ohne_veroeffentlichten_plan_meldet_nichts(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Helferin")
    event = await make_event(flow)
    await planned(flow, event, lead, [anna])
    cancelled = await ok(await flow.patch(f"/api/events/{event['id']}", json={"status": "cancelled"}))
    # Ohne Eingeteilte bleibt die Antwort der Absage wie ohne Dienstplan.
    assert "duty" not in cancelled["cancellation"]
    assert await notes(flow, anna) == []


# ---------------------------------------------------------------- Verschoben über Standorte (Review #2635, Punkt 3)

@pytest.mark.asyncio
async def test_standort_abgesagt_verschiebt_die_zeit_und_meldet_dienstplan_pruefen(flow):
    from datetime import datetime

    from services.duty_time import VIENNA

    await flow.db.mutation_locks.create_index("resource", unique=True)
    lead = await flow.add_user(role="tournament_admin", name="Leitung")
    anna = await person(flow, "Anna Helferin")
    day = (now_utc() + timedelta(days=40)).astimezone(VIENNA).date()

    def at(hour, *, next_day=False):
        when = day + timedelta(days=1) if next_day else day
        return datetime(when.year, when.month, when.day, hour, 0, tzinfo=VIENNA).isoformat()

    flow.act_as(lead)
    created = await flow.post("/api/events", json={
        "name": "Silvester", "status": "scheduled", "visibility": "public", "start_date": at(14), "end_date": at(2, next_day=True),
        "locations": [{"key": "rodeln", "name": "Rodeln", "city": "Telfs", "start_date": at(14), "end_date": at(17)},
                      {"key": "party", "name": "Party", "city": "Telfs", "start_date": at(19), "end_date": at(2, next_day=True)}]})
    event = await ok(created)
    view = await add_area(flow, event, 0, "Bar")
    view = await add_shift(flow, event, view, anna, "Bar", "19:00", "23:00")
    assert view["roster"]["schedule_changed_at"] is None
    done = await flow.post(f"/api/admin/events/{event['id']}/sites/action", json={"action": "cancel_site", "location_key": "rodeln", "reason": "Sturm"})
    assert done.status_code == 200, done.text
    view = await ok(await flow.get(base(event)))
    assert view["roster"]["schedule_changed_at"], "die Zeit rückte über den Standort - „Dienstplan prüfen“"


# ---------------------------------------------------------------- Löschen (Review #2635, Punkt 4)

@pytest.mark.asyncio
async def test_event_mit_veroeffentlichtem_plan_laesst_sich_nicht_loeschen(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Helferin")
    event = await make_event(flow)
    view = await planned(flow, event, lead, [anna])
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    refused = await flow.delete(f"/api/events/{event['id']}")
    assert refused.status_code == 409 and "veröffentlichten Dienstplan" in refused.json()["detail"]
    assert await flow.db.events.count_documents({"id": event["id"]}) == 1
    assert await flow.db.duty_shifts.count_documents({"event_id": event["id"]}) == 1


# ---------------------------------------------------------------- Aufbau und Abbau (Review #2635, Punkt 8)

@pytest.mark.asyncio
async def test_aufbau_tag_einstellen_und_dort_einteilen(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Helferin")
    event = await make_event(flow)
    view = await planned(flow, event, lead, [])
    too_many = await flow.put(f"{base(event)}/rules", json={"version": view["roster"]["version"], "setup_days": 4})
    assert too_many.status_code == 400 and too_many.json()["detail"] == "„Aufbau-Tage vor dem Event“: erlaubt sind 0 bis 3 Tage."
    view = await ok(await flow.put(f"{base(event)}/rules", json={"version": view["roster"]["version"], "setup_days": 1, "teardown_days": 1}))
    kinds = [(day["kind"], day["title"]) for day in view["event"]["days"]]
    assert kinds == [("setup", "Aufbau"), ("event", ""), ("teardown", "Abbau")]
    setup_day = view["event"]["days"][0]["date"]
    area = view["roster"]["areas"][0]
    view = await ok(await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": anna["id"], "area_id": area["id"],
                                                                   "event_day": setup_day, "start": "16:00", "end": "20:00"}))
    assert view["shifts"][0]["event_day"] == setup_day and view["hints"] == []


# ---------------------------------------------------------------- Kleinigkeiten aus dem Review (#2635)

@pytest.mark.asyncio
async def test_telefon_nur_ueber_dienst_nicht_ueber_pause_und_entfaellt_mit_beginn(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Helferin"), await person(flow, "Ben Helfer")
    event = await make_event(flow)
    flow.act_as(lead)
    view = await add_area(flow, event, 0, "Einlass", contact_user_id=lead["id"], contact_phone="+43 660 1234567")
    view = await add_area(flow, event, view["roster"]["version"], "Bar")
    view = await add_shift(flow, event, view, anna, "Bar", "12:00", "16:00")
    view = await add_shift(flow, event, view, anna, "Einlass", "14:00", "14:30", kind="break")
    view = await add_shift(flow, event, view, ben, "Bar", "12:00", "16:00")
    view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    flow.act_as(anna)
    areas = {area["name"]: area for area in (await ok(await flow.get(f"/api/events/{event['slug']}/dienst")))["areas"]}
    assert areas["Einlass"]["contact_phone"] is None and areas["Einlass"]["mine"] is False, "eine Pause im Bereich reicht nicht"
    assert areas["Bar"]["mine"] is True
    # Ben entfällt: die Nachricht trägt den Beginn des entfallenen Dienstes - zeitkritisch, nicht in der Ruhezeit hängen.
    flow.act_as(lead)
    ben_shift = next(shift for shift in view["shifts"] if shift["user_id"] == ben["id"])
    view = await ok(await flow.delete(f"{base(event)}/shifts/{ben_shift['id']}", params={"version": view["roster"]["version"]}))
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    gone = next(row for row in await notes(flow, ben) if row["title"].endswith("Dein Dienst entfällt"))
    assert gone["meta"]["starts_at"] == ben_shift["start_at"] and gone["meta"]["timely"] is True


@pytest.mark.asyncio
async def test_kontoloeschung_laesst_keine_stille_luecke_und_keine_kennung(flow):
    """Review #2635: Ein veröffentlichter Dienst wird zur Lücke mit Hinweis; ein umgeteilter Block meldet der vorigen Person „Entfällt“;
    im Abbild bleibt keine Kennung; die Auskunft nennt auch das veröffentlichte Abbild."""
    lead = await person(flow, "Leitung", areas=["tournaments"])
    ben, anna, carla, dora = (await person(flow, "Ben Helfer"), await person(flow, "Anna Helferin"), await person(flow, "Carla Weg"),
                              await person(flow, "Dora Neu"))
    event = await make_event(flow)
    flow.act_as(lead)
    view = await add_area(flow, event, 0, "Einlass", contact_user_id=carla["id"], contact_phone="+43 660 5555555")
    view = await add_shift(flow, event, view, ben, "Einlass", "12:00", "14:00")
    view = await add_shift(flow, event, view, carla, "Einlass", "14:00", "16:00")
    view = await add_shift(flow, event, view, dora, "Einlass", "16:00", "18:00")
    view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    ben_shift = next(shift for shift in view["shifts"] if shift["user_id"] == ben["id"])
    dora_shift = next(shift for shift in view["shifts"] if shift["user_id"] == dora["id"])
    # Ben → Anna (noch nicht gemeldet), Dora → Carla (noch nicht gemeldet).
    view = await ok(await flow.patch(f"{base(event)}/shifts/{ben_shift['id']}", json={"version": view["roster"]["version"], "user_id": anna["id"]}))
    view = await ok(await flow.patch(f"{base(event)}/shifts/{dora_shift['id']}", json={"version": view["roster"]["version"], "user_id": carla["id"]}))
    # Die Auskunft nennt auch das veröffentlichte Abbild der Bereiche.
    await flow.db.duty_rosters.update_one({"event_id": event["id"]}, {"$set": {"areas.0.contact_user_id": None, "areas.0.contact_phone": None}})
    flow.act_as(carla)
    export = (await flow.get("/api/dsgvo/export-my-data")).json()
    assert export["duty_contacts"] == [{"event_id": event["id"], "area": "Einlass", "contact_phone": "+43 660 5555555"}]
    for gone in (anna, carla):
        flow.act_as(gone)
        assert (await flow.post("/api/dsgvo/anonymize-me")).status_code == 200
    rows = await flow.db.duty_shifts.find({"event_id": event["id"]}, {"_id": 0}).to_list(10)
    assert all(carla["id"] not in str(row) and anna["id"] not in str(row) for row in rows), "keine Kennung mehr - auch nicht im Abbild"

    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    assert any(hint["code"] == "vacated" for hint in view["hints"]), "die Leitung sieht die frei gewordene Lücke"
    pending = {row["name"]: row["kind"] for row in view["pending"]["people"]}
    assert pending == {"Ben Helfer": "removed", "Dora Neu": "removed"}, "Ben und Dora erfahren beim Veröffentlichen, dass ihr Dienst entfällt"
    assert "Gelöschtes Konto" in [row["name"] for row in view["removed"]]
    flow.act_as(ben)
    assert (await ok(await flow.get(f"/api/events/{event['slug']}/dienst")))["mine"], "bis zum Veröffentlichen gilt Bens Stand"
    flow.act_as(lead)
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    assert await flow.db.duty_shifts.count_documents({"event_id": event["id"]}) == 0


@pytest.mark.asyncio
async def test_uebersicht_kommende_zuerst_vergangene_zuletzt_mit_mehr_laden(flow):
    lead = await person(flow, "Leitung", areas=["club"])
    later = await make_event(flow, days_ahead=20)
    past = await make_event(flow, days_ahead=-5)
    soon = await make_event(flow, days_ahead=3)
    flow.act_as(lead)
    body = await ok(await flow.get("/api/admin/duty-rosters"))
    # Die Reihenfolge legt der Server fest (nach Datum), nicht die Datenbank.
    assert [row["id"] for row in body["events"]] == [soon["id"], later["id"], past["id"]]
    assert [row["past"] for row in body["events"]] == [False, False, True] and body["more"] is False
    body = await ok(await flow.get("/api/admin/duty-rosters?limit=2"))
    assert [row["id"] for row in body["events"]] == [soon["id"], later["id"]] and body["more"] is True
    assert (await flow.get("/api/admin/duty-rosters?limit=0")).status_code == 422


# ---------------------------------------------------------------- Dritte Runde (Review #2635)

@pytest.mark.asyncio
async def test_verschoben_dienst_liegt_jetzt_auf_aufbau_tag_bis_die_leitung_ihn_anfasst(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Helferin"), await person(flow, "Ben Helfer")
    event = await make_event(flow)
    view = await planned(flow, event, lead, [anna, ben])
    view = await ok(await flow.put(f"{base(event)}/rules", json={"version": view["roster"]["version"], "setup_days": 1}))
    assert [hint for hint in view["hints"] if hint["code"] == "day_changed"] == []
    # Das Event rückt einen Tag nach hinten: der alte Event-Tag ist jetzt der Aufbau-Tag - die Dienste bleiben dort.
    moved_start = (now_utc() + timedelta(days=11)).replace(hour=8, minute=0, second=0, microsecond=0)
    patched = await flow.patch(f"/api/events/{event['id']}", json={"start_date": moved_start.isoformat(),
                                                                   "end_date": (moved_start + timedelta(hours=12)).isoformat()})
    assert patched.status_code == 200, patched.text
    view = await ok(await flow.get(base(event)))
    assert [(day["kind"], day["date"]) for day in view["event"]["days"]][0] == ("setup", day_of(event))
    moved = sorted((hint for hint in view["hints"] if hint["code"] == "day_changed"), key=lambda hint: hint["text"])
    assert [hint["level"] for hint in moved] == ["warn", "warn"]
    assert "liegt jetzt auf einem Aufbau-Tag statt auf einem Event-Tag" in moved[0]["text"] and moved[0]["text"].startswith("Anna Helferin:")
    anna_shift = next(row for row in view["shifts"] if row["user_id"] == anna["id"])
    assert moved[0]["shift_ids"] == [anna_shift["id"]] and "day_changed" in anna_shift["hints"]
    # Angefasst (gespeichert, auch unverändert): der Hinweis zu diesem Dienst ist weg.
    view = await ok(await flow.patch(f"{base(event)}/shifts/{anna_shift['id']}", json={"version": view["roster"]["version"]}))
    assert [hint["text"].split(":")[0] for hint in view["hints"] if hint["code"] == "day_changed"] == ["Ben Helfer"]
    # „Geprüft“ bestätigt den Rest.
    view = await ok(await flow.post(f"{base(event)}/schedule-checked", json={"version": view["roster"]["version"]}))
    assert [hint for hint in view["hints"] if hint["code"] == "day_changed"] == []


@pytest.mark.asyncio
async def test_zusatztage_reduzieren_geht_nicht_solange_dort_dienste_liegen(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Helferin"), await person(flow, "Ben Helfer")
    event = await make_event(flow)
    view = await planned(flow, event, lead, [])
    view = await ok(await flow.put(f"{base(event)}/rules", json={"version": view["roster"]["version"], "setup_days": 2, "teardown_days": 1}))
    days = view["event"]["days"]
    near_setup, teardown = days[1]["date"], days[-1]["date"]
    area = view["roster"]["areas"][0]["id"]
    for user, day, start, end, kind in ((anna, near_setup, "10:00", "14:00", "duty"), (anna, teardown, "09:00", "13:00", "duty"),
                                        (ben, teardown, "09:00", "13:00", "duty"), (ben, teardown, "11:00", "11:30", "break")):
        view = await ok(await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": user["id"], "area_id": area,
                                                                       "kind": kind, "event_day": day, "start": start, "end": end}))
    blocked = await flow.put(f"{base(event)}/rules", json={"version": view["roster"]["version"], "teardown_days": 0})
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == ("Auf den wegfallenden Tagen liegen noch 2 Dienste und 1 Pause. Erst dort entfernen oder auf einen "
                                        "anderen Tag legen.")
    # Der leere, frühere Aufbau-Tag darf weg - der Tag direkt vor dem Event bleibt.
    view = await ok(await flow.put(f"{base(event)}/rules", json={"version": view["roster"]["version"], "setup_days": 1}))
    assert [day["kind"] for day in view["event"]["days"]] == ["setup", "event", "teardown"]
    assert (await flow.put(f"{base(event)}/rules", json={"version": view["roster"]["version"], "setup_days": 0})).json()["detail"] == (
        "Auf den wegfallenden Tagen liegt noch 1 Dienst. Erst dort entfernen oder auf einen anderen Tag legen.")


@pytest.mark.asyncio
async def test_absage_zurueckgenommen_dienst_gilt_wieder_je_durchgang_einmal_mit_hinweis_fuer_die_leitung(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Helferin"), await person(flow, "Ben Helfer")
    event = await make_event(flow)
    view = await planned(flow, event, lead, [anna, ben])
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    url = f"/api/events/{event['id']}"

    async def back_titles(helper):
        return [row for row in await notes(flow, helper) if "doch statt" in row["title"]]

    await ok(await flow.patch(url, json={"status": "cancelled", "cancel_reason": "Halle gesperrt"}))
    assert await back_titles(anna) == []
    reopened = await ok(await flow.patch(url, json={"status": "scheduled"}))
    assert reopened["duty_reinstated"]["recipients"] == 2
    for helper in (anna, ben):
        rows = await back_titles(helper)
        assert [row["title"] for row in rows] == ["Frühlingsfest: Event findet doch statt – dein Dienst gilt wieder"]
        assert "12:00–16:00" in rows[0]["body"] and rows[0]["url"] == f"/dienst/{event['slug']}"
        assert rows[0]["meta"]["starts_at"] and "+43" not in rows[0]["body"]
    mails = await flow.db.mail_jobs.find({"template_key": "duty_roster_changed", "to": anna["email"]}, {"_id": 0, "html": 1}).to_list(10)
    assert sum("findet doch statt" in mail["html"] for mail in mails) == 1
    # Die Leitung sieht, dass die Eingeteilten „gilt wieder“ bekommen haben.
    view = await ok(await flow.get(base(event)))
    hint = next(hint for hint in view["hints"] if hint["code"] == "reinstated")
    assert "2 Eingeteilte" in hint["text"] and hint["level"] == "info"
    # Noch einmal speichern: derselbe Durchgang, nichts doppelt.
    await ok(await flow.patch(url, json={"status": "scheduled"}))
    assert len(await back_titles(anna)) == 1
    # Wieder abgesagt: der Hinweis geht; zurückgenommen: ein neuer Durchgang, eine neue Nachricht.
    await ok(await flow.patch(url, json={"status": "cancelled", "cancel_reason": "doch nicht"}))
    assert not any(hint["code"] == "reinstated" for hint in (await ok(await flow.get(base(event))))["hints"])
    await ok(await flow.patch(url, json={"status": "registration_open"}))
    assert len(await back_titles(anna)) == 2
    # Mit dem nächsten Veröffentlichen ist der Hinweis erledigt.
    view = await ok(await flow.get(base(event)))
    shift = next(row for row in view["shifts"] if row["user_id"] == anna["id"])
    view = await ok(await flow.patch(f"{base(event)}/shifts/{shift['id']}", json={"version": view["roster"]["version"], "start": "12:30"}))
    view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    assert not any(hint["code"] == "reinstated" for hint in view["hints"])


@pytest.mark.asyncio
async def test_absage_zurueckgenommen_ohne_veroeffentlichten_plan_meldet_nichts(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Helferin")
    event = await make_event(flow)
    await planned(flow, event, lead, [anna])
    await ok(await flow.patch(f"/api/events/{event['id']}", json={"status": "cancelled"}))
    reopened = await ok(await flow.patch(f"/api/events/{event['id']}", json={"status": "scheduled"}))
    assert "duty_reinstated" not in reopened and await notes(flow, anna) == []


@pytest.mark.asyncio
async def test_kontoloeschung_frei_geworden_nur_fuer_veroeffentlichte_dienste_die_noch_gelten(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Helferin")
    event = await make_event(flow)
    view = await planned(flow, event, lead, [anna])
    view = await add_shift(flow, event, view, anna, "Einlass", "14:00", "14:30", kind="break")
    view = await add_shift(flow, event, view, anna, "Bar", "17:00", "18:00")
    view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    # Den späten Dienst hat die Leitung schon entfernt (noch nicht gemeldet) - er ist keine neue Lücke.
    late = next(row for row in view["shifts"] if row["start"] == "17:00")
    await ok(await flow.delete(f"{base(event)}/shifts/{late['id']}", params={"version": view["roster"]["version"]}))
    flow.act_as(anna)
    assert (await flow.post("/api/dsgvo/anonymize-me")).status_code == 200
    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    vacated = [hint["text"] for hint in view["hints"] if hint["code"] == "vacated"]
    assert len(vacated) == 1 and "12:00–16:00 · Einlass" in vacated[0], vacated
    assert await flow.db.duty_shifts.count_documents({"event_id": event["id"], "vacated": True}) == 1
    # Die schon entfernten Blöcke stehen weiter unter „Entfernt, noch nicht gemeldet“ - ohne Namen.
    assert sorted(row["name"] for row in view["removed"]) == ["Gelöschtes Konto", "Gelöschtes Konto", "Gelöschtes Konto"]


@pytest.mark.asyncio
async def test_kuenftiges_event_mit_veroeffentlichtem_plan_laesst_sich_nicht_archivieren(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"], role="tournament_admin")
    anna = await person(flow, "Anna Helferin")
    event = await make_event(flow)
    view = await planned(flow, event, lead, [anna])
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    blocked = await flow.patch(f"/api/events/{event['id']}", json={"status": "archived"})
    assert blocked.status_code == 409 and "veröffentlichten Dienstplan" in blocked.json()["detail"]
    assert (await flow.db.events.find_one({"id": event["id"]}))["status"] == "scheduled"
    # Erst absagen (die Eingeteilten erfahren „entfällt“), dann archivieren.
    await ok(await flow.patch(f"/api/events/{event['id']}", json={"status": "cancelled"}))
    await ok(await flow.patch(f"/api/events/{event['id']}", json={"status": "archived"}))


@pytest.mark.asyncio
async def test_vergangenes_event_mit_veroeffentlichtem_plan_laesst_sich_archivieren(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"], role="tournament_admin")
    anna = await person(flow, "Anna Helferin")
    event = await make_event(flow, days_ahead=-3)
    view = await planned(flow, event, lead, [anna])
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    await ok(await flow.patch(f"/api/events/{event['id']}", json={"status": "archived"}))


# ---------------------------------------------------------------- Nacharbeit (Review #2635)

@pytest.mark.asyncio
async def test_gilt_wieder_nur_bei_geplantem_status_und_auch_ueber_den_entwurf(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Helferin")
    event = await make_event(flow)
    view = await planned(flow, event, lead, [anna])
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    url = f"/api/events/{event['id']}"

    async def back():
        return len([row for row in await notes(flow, anna) if "doch statt" in row["title"]])

    # Abgesagt -> Entwurf: noch nichts; -> geplant: die offene Absage wird beantwortet, genau einmal.
    await ok(await flow.patch(url, json={"status": "cancelled", "cancel_reason": "Halle gesperrt"}))
    drafted = await ok(await flow.patch(url, json={"status": "draft"}))
    assert "duty_reinstated" not in drafted and await back() == 0
    reopened = await ok(await flow.patch(url, json={"status": "scheduled"}))
    assert reopened["duty_reinstated"]["recipients"] == 1 and await back() == 1
    await ok(await flow.patch(url, json={"status": "draft"}))
    await ok(await flow.patch(url, json={"status": "registration_open"}))
    assert await back() == 1, "ohne neue Absage keine neue Nachricht"
    # Abgesagt -> beendet: nichts.
    await ok(await flow.patch(url, json={"status": "cancelled", "cancel_reason": "doch nicht"}))
    finished = await ok(await flow.patch(url, json={"status": "completed"}))
    assert "duty_reinstated" not in finished and await back() == 1


@pytest.mark.asyncio
async def test_gilt_wieder_nicht_fuer_ein_vergangenes_event(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Helferin")
    event = await make_event(flow, days_ahead=-3)
    view = await planned(flow, event, lead, [anna])
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    await ok(await flow.patch(f"/api/events/{event['id']}", json={"status": "cancelled", "cancel_reason": "Sturm"}))
    reopened = await ok(await flow.patch(f"/api/events/{event['id']}", json={"status": "scheduled"}))
    assert "duty_reinstated" not in reopened
    assert not [row for row in await notes(flow, anna) if "doch statt" in row["title"]]


@pytest.mark.asyncio
async def test_geprueft_erledigt_auch_den_hinweis_absage_zurueckgenommen(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Helferin")
    event = await make_event(flow)
    view = await planned(flow, event, lead, [anna])
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    await ok(await flow.patch(f"/api/events/{event['id']}", json={"status": "cancelled", "cancel_reason": "Sturm"}))
    await ok(await flow.patch(f"/api/events/{event['id']}", json={"status": "scheduled"}))
    view = await ok(await flow.get(base(event)))
    hint = next(hint for hint in view["hints"] if hint["code"] == "reinstated")
    # Ohne Änderung am Plan gibt es nichts zu veröffentlichen - „Geprüft“ erledigt den Hinweis.
    assert hint["recipients"] == 1 and view["pending"]["has_changes"] is False and view["roster"]["schedule_changed_at"] is None
    view = await ok(await flow.post(f"{base(event)}/schedule-checked", json={"version": view["roster"]["version"]}))
    assert not any(hint["code"] == "reinstated" for hint in view["hints"])
