"""Dienstplan (#2635, Stufe 2) über die Routen: Pausen-Vorschläge übernehmen, Vorlagen für Bereiche, Kalender (Einzeldatei und
persönliches Abo ohne fremde Namen und Telefon) und Druck (Namen ja, Telefon nur per Häkchen, nur für die Leitung). Namen sind erfunden.

Das Event liegt zehn Tage voraus. Listen aus der Datenbank werden nie nach ihrer Reihenfolge verglichen."""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402
from services import duty_time, personal_calendar  # noqa: E402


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


async def make_event(flow, **extra) -> dict:
    start = (now_utc() + timedelta(days=10)).replace(hour=8, minute=0, second=0, microsecond=0)
    event = {"id": new_id(), "slug": f"herbstfest-{new_id()[:6]}", "name": "Herbstfest", "status": "scheduled", "visibility": "public",
             "start_date": start.isoformat(), "end_date": (start + timedelta(hours=13)).isoformat(), **extra}
    await flow.db.events.insert_one(dict(event))
    return event


def day_of(event: dict) -> str:
    return duty_time.event_days(event)[0]["date"]


def base(event: dict) -> str:
    return f"/api/admin/events/{event['id']}/duty"


async def ok(response, status: int = 200) -> dict:
    assert response.status_code == status, response.text
    return response.json()


async def shift(flow, event: dict, view: dict, user: dict, area: str, start: str, end: str, kind: str = "duty") -> dict:
    area_id = next(row["id"] for row in view["roster"]["areas"] if row["name"] == area)
    return await ok(await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": user["id"], "area_id": area_id,
                                                                    "kind": kind, "event_day": day_of(event), "start": start, "end": end}))


# ---------------------------------------------------------------- Pausen-Vorschlag

@pytest.mark.asyncio
async def test_pausen_vorschlaege_einzeln_und_alle_uebernehmen_mit_stand(flow):
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    helpers = [await person(flow, name) for name in ("Anna Lang", "Ben Lang", "Carla Lang")]
    event = await make_event(flow)
    flow.act_as(lead)
    view = await ok(await flow.post(f"{base(event)}/areas", json={"version": 0, "name": "Einlass", "staffing": [
        {"event_day": day_of(event), "start": "10:00", "end": "18:00", "min": 2, "want": 3}]}))
    for helper in helpers:
        view = await shift(flow, event, view, helper, "Einlass", "10:00", "18:00")
    rows = view["break_suggestions"]
    assert [(row["name"], row["start"], row["end"], row["staffing_ok"]) for row in rows] == [
        ("Ben Lang", "13:15", "13:45", True), ("Anna Lang", "13:45", "14:15", True), ("Carla Lang", "14:15", "14:45", True)]
    assert {hint["code"] for hint in view["hints"]} == {"no_break"}, "Vorschläge sind nur Vorschläge - nichts geschieht von selbst"
    assert await flow.db.duty_shifts.count_documents({"kind": "break"}) == 0

    stale = await flow.post(f"{base(event)}/break-suggestions", json={"version": view["roster"]["version"] - 1, "ids": [rows[0]["id"]]})
    assert stale.status_code == 409
    unknown = await flow.post(f"{base(event)}/break-suggestions", json={"version": view["roster"]["version"], "ids": ["pause:gibt-es-nicht"]})
    assert unknown.status_code == 409 and "geändert" in unknown.json()["detail"]
    one = await ok(await flow.post(f"{base(event)}/break-suggestions", json={"version": view["roster"]["version"], "ids": [rows[1]["id"]]}))
    assert one["applied"] == 1 and one["roster"]["version"] == view["roster"]["version"] + 1
    pause = next(row for row in one["shifts"] if row["kind"] == "break")
    assert (pause["name"], pause["start"], pause["end"], pause["state"]) == ("Anna Lang", "13:45", "14:15", "new")
    rest = one["break_suggestions"]
    assert [row["name"] for row in rest] == ["Ben Lang", "Carla Lang"]
    all_of_them = await ok(await flow.post(f"{base(event)}/break-suggestions", json={"version": one["roster"]["version"],
                                                                                     "ids": [row["id"] for row in rest]}))
    assert all_of_them["applied"] == 2 and all_of_them["break_suggestions"] == []
    assert [hint["code"] for hint in all_of_them["hints"]] == []
    segments = all_of_them["coverage"][view["roster"]["areas"][0]["id"]][day_of(event)]
    assert min(segment["count"] for segment in segments if segment["staffed"]) >= 2, "die Mindestbesetzung hält"

    flow.act_as(helpers[0])
    assert (await flow.post(f"{base(event)}/break-suggestions", json={"version": 0, "ids": ["x"]})).status_code == 403


# ---------------------------------------------------------------- Vorlagen

@pytest.mark.asyncio
async def test_vorlagen_speichern_aktualisieren_loeschen_nur_fuer_die_leitung(flow):
    lead = await person(flow, "Lena Leitung", areas=["club"])
    flow.act_as(lead)
    saved = await ok(await flow.post("/api/admin/duty-templates", json={"name": "Einlass", "description": "Bänder ausgeben.",
                                                                        "tasks": ["Bänder", " ", "Taschen"], "color": "#4fd1c5", "min": 2, "want": 1}))
    assert saved["updated"] is False
    assert saved["templates"] == [{"id": saved["id"], "name": "Einlass", "description": "Bänder ausgeben.", "tasks": ["Bänder", "Taschen"],
                                   "color": "#4FD1C5", "min": 2, "want": 2, "updated_at": saved["templates"][0]["updated_at"]}]
    again = await ok(await flow.post("/api/admin/duty-templates", json={"name": "  einlass ", "tasks": ["Bänder"], "min": 3, "want": 4}))
    assert again["updated"] is True and again["id"] == saved["id"] and len(again["templates"]) == 1
    assert (again["templates"][0]["min"], again["templates"][0]["want"]) == (3, 4)
    await ok(await flow.post("/api/admin/duty-templates", json={"name": "Bar"}))
    listed = await ok(await flow.get("/api/admin/duty-templates"))
    assert [row["name"] for row in listed["templates"]] == ["Bar", "einlass"]
    assert (await flow.post("/api/admin/duty-templates", json={"name": "Bar", "color": "rot"})).status_code == 400
    stored = await flow.db.duty_area_templates.find_one({"id": saved["id"]}, {"_id": 0})
    assert "contact_phone" not in stored and "contact_user_id" not in stored, "nie Ansprechperson oder Telefon"
    remaining = await ok(await flow.delete(f"/api/admin/duty-templates/{saved['id']}"))
    assert [row["name"] for row in remaining["templates"]] == ["Bar"]
    gone = await flow.delete(f"/api/admin/duty-templates/{saved['id']}")
    assert gone.status_code == 404

    flow.act_as(await person(flow, "Community"))
    assert (await flow.get("/api/admin/duty-templates")).status_code == 403
    assert (await flow.post("/api/admin/duty-templates", json={"name": "X"})).status_code == 403


# ---------------------------------------------------------------- Kalender

async def published(flow, event, lead, anna, ben) -> dict:
    flow.act_as(lead)
    view = await ok(await flow.post(f"{base(event)}/areas", json={"version": 0, "name": "Einlass", "place": "Haupteingang",
                                                                  "contact_user_id": lead["id"], "contact_phone": "+43 660 1234567"}))
    view = await shift(flow, event, view, anna, "Einlass", "12:00", "16:00")
    view = await shift(flow, event, view, anna, "Einlass", "14:00", "14:30", kind="break")
    view = await shift(flow, event, view, ben, "Einlass", "12:00", "16:00")
    return await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))


@pytest.mark.asyncio
async def test_kalender_einzeldatei_und_abo_ohne_fremde_namen_und_telefon(flow):
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Helferin"), await person(flow, "Ben Theke")
    event = await make_event(flow)
    view = await published(flow, event, lead, anna, ben)
    own = next(row for row in view["shifts"] if row["user_id"] == anna["id"] and row["kind"] == "duty")
    pause = next(row for row in view["shifts"] if row["kind"] == "break")

    flow.act_as(anna)
    response = await flow.get(f"/api/calendar/duty/{own['id']}.ics")
    assert response.status_code == 200 and response.headers["cache-control"] == "private, no-store"
    text = response.text.replace("\r\n ", "")
    assert f"UID:club-duty-{own['id']}@lionsquad.at" in text and "SUMMARY:Dienst: Einlass · Herbstfest" in text
    assert "TRIGGER:-PT60M" in text and "Pause 14:00–14:30" in text and "LOCATION:Haupteingang" in text
    assert f"/events/{event['slug']}/dienst" in text
    for secret in ("Ben", "Lena", "1234567"):
        assert secret not in text, secret
    assert (await flow.get(f"/api/calendar/duty/{pause['id']}.ics")).status_code == 404, "eine Pause ist kein eigener Termin"
    other = next(row for row in view["shifts"] if row["user_id"] == ben["id"])
    assert (await flow.get(f"/api/calendar/duty/{other['id']}.ics")).status_code == 404, "nur eigene Dienste"
    flow.act_as(None)
    assert (await flow.get(f"/api/calendar/duty/{own['id']}.ics")).status_code == 401

    # Das persönliche Abo (ohne Sitzung): derselbe Dienst, dieselben Regeln.
    flow.act_as(anna)
    path = (await ok(await flow.post("/api/calendar/personal")))["path"]
    flow.act_as(None)
    feed = (await flow.get(path)).text.replace("\r\n ", "")
    assert f"UID:club-duty-{own['id']}@lionsquad.at" in feed and "Ben" not in feed and "1234567" not in feed
    flow.act_as(anna)
    mine = await ok(await flow.get("/api/calendar/me"))
    duty = [item for item in mine["items"] if item.get("club_kind") == "duty"]
    assert [(item["title"], item["own"]["label"]) for item in duty] == [("Dienst: Einlass · Herbstfest", "Dienst")]

    # Es gilt der veröffentlichte Stand (Review #2635, wie „Mein Dienst“ und die Erinnerungen): entfernt, aber noch nicht
    # veröffentlicht, steht der Dienst noch da - erst mit dem Veröffentlichen fällt er heraus.
    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    view = await ok(await flow.delete(f"{base(event)}/shifts/{own['id']}", params={"version": view["roster"]["version"]}))
    flow.act_as(anna)
    assert (await flow.get(f"/api/calendar/duty/{own['id']}.ics")).status_code == 200
    flow.act_as(lead)
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    flow.act_as(anna)
    assert (await flow.get(f"/api/calendar/duty/{own['id']}.ics")).status_code == 404
    assert personal_calendar  # das Modul liefert den Feed oben


@pytest.mark.asyncio
async def test_kalender_abo_laesst_interne_und_abgesagte_events_aus(flow):
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Helferin"), await person(flow, "Ben Theke")
    internal = await make_event(flow, visibility="internal")
    await published(flow, internal, lead, anna, ben)
    flow.act_as(anna)
    items = await personal_calendar.personal_items(flow.db, anna)
    assert [item for item in items if item.get("club_kind") == "duty"] == [], "„Nur intern“ steht nie im Link"
    await flow.db.events.update_one({"id": internal["id"]}, {"$set": {"visibility": "public", "status": "cancelled"}})
    items = await personal_calendar.personal_items(flow.db, anna)
    assert [item for item in items if item.get("club_kind") == "duty"] == [], "Abgesagtes nie"


# ---------------------------------------------------------------- Schlanke Liste für die App

@pytest.mark.asyncio
async def test_eigene_dienstplaene_als_schlanke_liste(flow):
    """``GET /api/users/me/duty-rosters`` liefert nur die Dienstpläne aus „Mein Dienst“ - die App braucht nicht die ganze Übersicht."""
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Helferin"), await person(flow, "Ben Theke")
    event = await make_event(flow)
    await published(flow, event, lead, anna, ben)
    flow.act_as(anna)
    slim = await ok(await flow.get("/api/users/me/duty-rosters"))
    full = await ok(await flow.get("/api/users/me/duty"))
    # Schicht-Wünsche (#2718) stehen in einer eigenen Liste - die Zeilen von ``rosters`` bleiben für die App, wie sie sind.
    assert sorted(slim) == ["rosters", "shift_wishes"] and slim["rosters"] == full["rosters"] and slim["shift_wishes"] == []
    assert [row["url"] for row in slim["rosters"]] == [f"/events/{event['slug']}/dienst"]
    flow.act_as(await person(flow, "Niemand"))
    assert (await ok(await flow.get("/api/users/me/duty-rosters"))) == {"rosters": [], "shift_wishes": []}
    flow.act_as(None)
    assert (await flow.get("/api/users/me/duty-rosters")).status_code == 401


# ---------------------------------------------------------------- Druck

@pytest.mark.asyncio
async def test_druck_mit_namen_telefon_nur_per_haekchen_und_nur_fuer_die_leitung(flow):
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Helferin"), await person(flow, "Ben Theke")
    event = await make_event(flow)
    await published(flow, event, lead, anna, ben)
    flow.act_as(lead)
    plain = await ok(await flow.get(f"{base(event)}/print"))
    assert (plain["draft"], plain["pending"], plain["phone"]) == (False, False, False)
    assert plain["areas"][0]["contact_name"] == "Lena Leitung" and plain["areas"][0]["contact_phone"] is None
    # Genau das Telefon suchen - „660“ allein kommt auch in zufälligen Kennungen und Zeitstempeln vor.
    assert "1234567" not in str(plain)
    assert sorted((row["name"], row["kind"]) for row in plain["blocks"]) == [
        ("Anna Helferin", "break"), ("Anna Helferin", "duty"), ("Ben Theke", "duty")]
    with_phone = await ok(await flow.get(f"{base(event)}/print", params={"phone": "true"}))
    assert with_phone["areas"][0]["contact_phone"] == "+43 660 1234567" and with_phone["phone"] is True
    # Unveröffentlichte Änderung: der Druck sagt es.
    view = await ok(await flow.get(base(event)))
    ben_block = next(row for row in view["shifts"] if row["user_id"] == ben["id"])
    await ok(await flow.patch(f"{base(event)}/shifts/{ben_block['id']}", json={"version": view["roster"]["version"], "end": "17:00"}))
    assert (await ok(await flow.get(f"{base(event)}/print")))["pending"] is True

    for outsider in (anna, await person(flow, "Redaktion", areas=["content"])):
        flow.act_as(outsider)
        assert (await flow.get(f"{base(event)}/print", params={"phone": "true"})).status_code == 403
    flow.act_as(None)
    assert (await flow.get(f"{base(event)}/print")).status_code == 401
