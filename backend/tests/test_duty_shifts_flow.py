"""Schichten im Dienstplan (#2718) über die Routen: Schichten je Event und je Bereich, Schicht-Raster mit Mehrfachauswahl (alles oder
nichts), Schicht-Zeiten ändern zieht die Blöcke mit (gesammelt bis „Änderungen veröffentlichen“), Nacht über Mitternacht, Aufbau-Tag,
„halber Tag frei“, Mein Dienst, Druck und Schicht-Sätze. Namen sind erfunden.

Das Event liegt zehn Tage voraus (08:00–20:00 UTC, in Wien 09:00/10:00 bis 21:00/22:00). Listen aus der Datenbank werden nie nach
ihrer Reihenfolge verglichen."""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402
from services import duty_time  # noqa: E402
from services.date_text import as_utc  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def person(flow, name: str, *, areas=(), role: str = "player") -> dict:
    user = await flow.add_user(role=role, name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"areas": list(areas)}})
    return {**user, "areas": list(areas)}


async def make_event(flow) -> dict:
    start = (now_utc() + timedelta(days=10)).replace(hour=8, minute=0, second=0, microsecond=0)
    event = {"id": new_id(), "slug": f"messe-{new_id()[:6]}", "name": "Frühjahrsmesse", "status": "scheduled", "visibility": "public",
             "start_date": start.isoformat(), "end_date": (start + timedelta(hours=12)).isoformat()}
    await flow.db.events.insert_one(dict(event))
    return event


def day_of(event: dict) -> str:
    return duty_time.event_days(event)[0]["date"]


def base(event: dict) -> str:
    return f"/api/admin/events/{event['id']}/duty"


async def ok(response, status: int = 200) -> dict:
    assert response.status_code == status, response.text
    return response.json()


def area_id(view: dict, name: str) -> str:
    return next(area["id"] for area in view["roster"]["areas"] if area["name"] == name)


def shift_id(view: dict, name: str) -> str:
    return next(row["id"] for row in view["roster"]["shift_defs"] if row["name"] == name)


async def setup_plan(flow, event: dict, lead: dict, shifts=None) -> dict:
    """Einlass (Mindestens 2, Wunsch 3 am Vormittag) und Bar; Schichten Früh 10–14 und Spät 14–18."""
    flow.act_as(lead)
    view = await ok(await flow.post(f"{base(event)}/areas", json={"version": 0, "name": "Einlass", "staffing": [
        {"event_day": day_of(event), "start": "10:00", "end": "14:00", "min": 2, "want": 3}]}))
    view = await ok(await flow.post(f"{base(event)}/areas", json={"version": view["roster"]["version"], "name": "Bar"}))
    return await ok(await flow.put(f"{base(event)}/shift-defs", json={"version": view["roster"]["version"], "shifts": shifts or [
        {"name": "Früh", "start": "10:00", "end": "14:00"}, {"name": "Spät", "start": "14:00", "end": "18:00"}]}))


async def bulk(flow, event: dict, view: dict, people: list[dict], area: str, shift: str, *, status: int = 200, day: str | None = None) -> dict:
    blocks = [{"user_id": helper["id"], "area_id": area_id(view, area), "event_day": day or day_of(event), "shift_id": shift_id(view, shift)}
              for helper in people]
    return await ok(await flow.post(f"{base(event)}/shifts/bulk", json={"version": view["roster"]["version"], "blocks": blocks}), status)


@pytest.mark.asyncio
async def test_mehrere_personen_in_einem_schritt_und_ueberschneidung_sperrt_alles(flow):
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna, ben, carla, dora = [await person(flow, name) for name in ("Anna Früh", "Ben Früh", "Carla Früh", "Dora Neu")]
    event = await make_event(flow)
    view = await setup_plan(flow, event, lead)
    assert sorted((row["name"], row["start"], row["end"], row["days"]) for row in view["roster"]["shift_defs"]) == [
        ("Früh", "10:00", "14:00", None), ("Spät", "14:00", "18:00", None)]
    assert len(view["shift_cells"]) == 4, "2 Bereiche × 2 Schichten an einem Tag"

    version = view["roster"]["version"]
    view = await bulk(flow, event, view, [anna, ben, carla], "Einlass", "Früh")
    assert view["roster"]["version"] == version + 1, "ein Schritt, eine Fassung"
    assert len(view["created"]) == 3
    rows = [shift for shift in view["shifts"] if shift["id"] in view["created"]]
    assert {(row["name"], row["start"], row["end"], row["shift_name"]) for row in rows} == {
        ("Anna Früh", "10:00", "14:00", "Früh"), ("Ben Früh", "10:00", "14:00", "Früh"), ("Carla Früh", "10:00", "14:00", "Früh")}
    cell = next(cell for cell in view["shift_cells"] if cell["area_id"] == area_id(view, "Einlass") and cell["shift_id"] == shift_id(view, "Früh"))
    assert (cell["count"], cell["min"], cell["want"], cell["state"]) == (3, 2, 3, "ok")
    assert sorted(cell["user_ids"]) == sorted([anna["id"], ben["id"], carla["id"]])
    # Halber Tag frei: nur Früh von Früh/Spät.
    assert {(row["name"], row["text"]) for row in view["day_free"]} == {("Anna Früh", "ab 14:00 frei"), ("Ben Früh", "ab 14:00 frei"),
                                                                       ("Carla Früh", "ab 14:00 frei")}

    # Anna hat schon Früh - in der Bar zur selben Zeit wäre eine Überschneidung: nichts wird angelegt, auch Dora nicht.
    version = view["roster"]["version"]
    clash = await bulk(flow, event, view, [dora, anna], "Bar", "Früh", status=409)
    assert "Anna Früh hat zu dieser Zeit schon einen Dienst" in clash["detail"] and "niemand eingeteilt" in clash["detail"]
    after = await ok(await flow.get(base(event)))
    assert after["roster"]["version"] == version and len(after["shifts"]) == 3
    assert await flow.db.duty_shifts.count_documents({"event_id": event["id"], "user_id": dora["id"]}) == 0
    # Dieselbe Person zweimal in einer Auswahl (Einlass und Bar zur selben Zeit) ebenso.
    blocks = [{"user_id": dora["id"], "area_id": area_id(view, area), "event_day": day_of(event), "shift_id": shift_id(view, "Spät")}
              for area in ("Einlass", "Bar")]
    assert (await flow.post(f"{base(event)}/shifts/bulk", json={"version": version, "blocks": blocks})).status_code == 409
    assert await flow.db.duty_shifts.count_documents({"event_id": event["id"]}) == 3
    # Veralteter Stand: 409, nichts angelegt.
    stale = await flow.post(f"{base(event)}/shifts/bulk", json={"version": version - 1, "blocks": blocks[:1]})
    assert stale.status_code == 409 and "jemand anderes" in stale.json()["detail"]

    # Nur die Leitung.
    flow.act_as(dora)
    assert (await flow.post(f"{base(event)}/shifts/bulk", json={"version": version, "blocks": blocks[:1]})).status_code == 403
    assert (await flow.put(f"{base(event)}/shift-defs", json={"version": version, "shifts": []})).status_code == 403


@pytest.mark.asyncio
async def test_einzelner_block_mit_schicht_und_freie_uhrzeit(flow):
    lead = await person(flow, "Lena Leitung", areas=["club"])
    anna = await person(flow, "Anna Helferin")
    event = await make_event(flow)
    view = await setup_plan(flow, event, lead)
    view = await ok(await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": anna["id"],
                                                                    "area_id": area_id(view, "Bar"), "event_day": day_of(event),
                                                                    "shift_id": shift_id(view, "Spät")}))
    block = view["shifts"][0]
    assert (block["start"], block["end"], block["shift_name"]) == ("14:00", "18:00", "Spät")
    # Uhrzeit von Hand: der Block wird zur freien Zeit.
    view = await ok(await flow.patch(f"{base(event)}/shifts/{block['id']}", json={"version": view["roster"]["version"], "start": "15:00", "end": "19:00"}))
    assert (view["shifts"][0]["start"], view["shifts"][0]["shift_id"]) == ("15:00", None)
    # Zurück in die Schicht.
    view = await ok(await flow.patch(f"{base(event)}/shifts/{block['id']}", json={"version": view["roster"]["version"], "shift_id": shift_id(view, "Spät")}))
    assert (view["shifts"][0]["start"], view["shifts"][0]["end"], view["shifts"][0]["shift_id"]) == ("14:00", "18:00", shift_id(view, "Spät"))
    # Gilt die Schicht im Bereich nicht, sagt der Server warum.
    bar = next(area for area in view["roster"]["areas"] if area["name"] == "Bar")
    view = await ok(await flow.patch(f"{base(event)}/areas/{area_id(view, 'Einlass')}", json={
        "version": view["roster"]["version"], "shift_overrides": [{"shift_id": shift_id(view, "Spät"), "off": True}]}))
    moved = await flow.patch(f"{base(event)}/shifts/{block['id']}", json={"version": view["roster"]["version"], "area_id": area_id(view, "Einlass")})
    assert moved.status_code == 400 and "„Spät“ gilt in Einlass" in moved.json()["detail"]
    assert bar["shift_overrides"] == []


@pytest.mark.asyncio
async def test_schicht_zeit_aendern_zieht_bloecke_und_pausen_mit_und_meldet_gesammelt(flow):
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Früh"), await person(flow, "Ben Früh")
    event = await make_event(flow)
    view = await setup_plan(flow, event, lead)
    view = await bulk(flow, event, view, [anna, ben], "Einlass", "Früh")
    view = await ok(await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": anna["id"],
                                                                    "area_id": area_id(view, "Einlass"), "kind": "break",
                                                                    "event_day": day_of(event), "start": "12:00", "end": "12:30"}))
    view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    assert not view["pending"]["has_changes"]
    early = shift_id(view, "Früh")

    # Früh eine Stunde früher: beide Dienste ziehen mit, die Pause um denselben Versatz.
    view = await ok(await flow.put(f"{base(event)}/shift-defs", json={"version": view["roster"]["version"], "shifts": [
        {"id": early, "name": "Früh", "start": "09:00", "end": "13:00"}, {"id": shift_id(view, "Spät"), "name": "Spät", "start": "13:00", "end": "18:00"}]}))
    assert view["retimed"] == {"moved": 2, "dropped": [], "staffing": 1}, "der Zeitraum der Frühschicht im Einlass zieht mit"
    assert sorted((row["name"], row["kind"], row["start"], row["end"]) for row in view["shifts"]) == [
        ("Anna Früh", "break", "11:00", "11:30"), ("Anna Früh", "duty", "09:00", "13:00"), ("Ben Früh", "duty", "09:00", "13:00")]
    moved = [hint for hint in view["hints"] if hint["code"] == "shift_moved"]
    assert len(moved) == 1 and "„Früh“ hat neue Zeiten: 2 Dienste ziehen mit" in moved[0]["text"]
    assert all(row["shift_moved"] for row in view["shifts"] if row["kind"] == "duty")
    assert view["pending"]["has_changes"] and view["pending"]["count"] == 2

    # Gesammelt gemeldet: je Person genau ihre Änderung mit altem Stand.
    lines = {row["name"]: row["lines"] for row in view["pending"]["people"]}
    assert any("Geändert:" in line and "Früh 09:00–13:00 · Einlass" in line and "vorher" in line and "Früh 10:00–14:00" in line
               for line in lines["Ben Früh"])
    view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    assert view["sent"]["recipients"] == 2
    assert not [hint for hint in view["hints"] if hint["code"] == "shift_moved"], "mit dem Veröffentlichen erledigt"
    note = await flow.db.notifications.find_one({"user_id": ben["id"], "kind": "duty_roster", "title": {"$regex": "geändert"}}, {"_id": 0})
    assert note and "Früh 09:00–13:00" in note["body"]

    # Mein Dienst: Schicht-Name beim Dienst, „halber Tag frei“.
    flow.act_as(anna)
    mine = await ok(await flow.get(f"/api/events/{event['slug']}/dienst"))
    duty = next(row for row in mine["mine"] if row["kind"] == "duty")
    assert (duty["shift_name"], duty["start"], duty["end"]) == ("Früh", "09:00", "13:00")
    assert mine["day_free"][day_of(event)]["text"] == "ab 13:00 frei"


@pytest.mark.asyncio
async def test_neue_schicht_ist_keine_aenderung_umbenennen_schon(flow):
    """Eine neue Schicht ohne Dienste ändert für die Eingeteilten nichts; heißt eine veröffentlichte Schicht anders, steht das
    mit „Änderungen veröffentlichen“ in „Mein Dienst“."""
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Früh")
    event = await make_event(flow)
    view = await setup_plan(flow, event, lead)
    view = await bulk(flow, event, view, [anna], "Einlass", "Früh")
    view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    early, late = shift_id(view, "Früh"), shift_id(view, "Spät")
    keep = [{"id": early, "name": "Früh", "start": "10:00", "end": "14:00"}, {"id": late, "name": "Spät", "start": "14:00", "end": "18:00"}]
    view = await ok(await flow.put(f"{base(event)}/shift-defs", json={"version": view["roster"]["version"], "shifts": [
        *keep, {"name": "Nacht", "start": "22:00", "end": "06:00"}]}))
    assert not view["pending"]["has_changes"], "eine neue Schicht allein ist keine Änderung"
    view = await ok(await flow.put(f"{base(event)}/shift-defs", json={"version": view["roster"]["version"], "shifts": [
        {**keep[0], "name": "Frühschicht"}, keep[1]]}))
    assert view["pending"]["has_changes"] and view["pending"]["count"] == 0
    flow.act_as(anna)
    assert (await ok(await flow.get(f"/api/events/{event['slug']}/dienst")))["mine"][0]["shift_name"] == "Früh", "bis zum Veröffentlichen"
    flow.act_as(lead)
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    flow.act_as(anna)
    assert (await ok(await flow.get(f"/api/events/{event['slug']}/dienst")))["mine"][0]["shift_name"] == "Frühschicht"


@pytest.mark.asyncio
async def test_neue_zeiten_mit_ueberschneidung_geloeschte_schicht_und_gilt_hier_nicht_sperren(flow):
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Doppel")
    event = await make_event(flow)
    view = await setup_plan(flow, event, lead)
    view = await bulk(flow, event, view, [anna], "Einlass", "Früh")
    view = await bulk(flow, event, view, [anna], "Bar", "Spät")
    early, late = shift_id(view, "Früh"), shift_id(view, "Spät")
    version = view["roster"]["version"]

    # Früh bis 15:00 überschnitte Annas Spät-Dienst: 409, nichts ändert sich.
    clash = await flow.put(f"{base(event)}/shift-defs", json={"version": version, "shifts": [
        {"id": early, "name": "Früh", "start": "10:00", "end": "15:00"}, {"id": late, "name": "Spät", "start": "14:00", "end": "18:00"}]})
    assert clash.status_code == 409 and "zwei Dienste gleichzeitig" in clash.json()["detail"]
    # Spät löschen, während dort jemand eingeteilt ist: 409 mit Zahl.
    gone = await flow.put(f"{base(event)}/shift-defs", json={"version": version, "shifts": [{"id": early, "name": "Früh", "start": "10:00", "end": "14:00"}]})
    assert gone.status_code == 409 and "„Spät“ in Bar: 1 Dienst" in gone.json()["detail"]
    # „Gilt hier nicht“ in der Bar ebenso.
    off = await flow.patch(f"{base(event)}/areas/{area_id(view, 'Bar')}", json={"version": version, "shift_overrides": [{"shift_id": late, "off": True}]})
    assert off.status_code == 409
    view = await ok(await flow.get(base(event)))
    assert view["roster"]["version"] == version
    assert sorted((row["start"], row["end"]) for row in view["shifts"]) == [("10:00", "14:00"), ("14:00", "18:00")]

    # Eigene Zeiten nur in der Bar: Spät dort bis 20:00 - der Dienst zieht mit, Einlass bleibt.
    view = await ok(await flow.patch(f"{base(event)}/areas/{area_id(view, 'Bar')}", json={"version": version, "shift_overrides": [
        {"shift_id": late, "start": "14:00", "end": "20:00"}]}))
    assert view["retimed"]["moved"] == 1
    bar_block = next(row for row in view["shifts"] if row["area_id"] == area_id(view, "Bar"))
    assert (bar_block["start"], bar_block["end"]) == ("14:00", "20:00")
    bar_cell = next(cell for cell in view["shift_cells"] if cell["area_id"] == area_id(view, "Bar") and cell["shift_id"] == late)
    assert (bar_cell["start"], bar_cell["end"], bar_cell["overridden"]) == ("14:00", "20:00", True)
    # Vor dem ersten Veröffentlichen ist das kein „Schicht geändert“ - es weiß noch niemand davon.
    assert not [hint for hint in view["hints"] if hint["code"] == "shift_moved"]


@pytest.mark.asyncio
async def test_nachtschicht_ueber_mitternacht_und_aufbau_tag(flow):
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Nacht"), await person(flow, "Ben Aufbau")
    event = await make_event(flow)
    flow.act_as(lead)
    view = await ok(await flow.put(f"{base(event)}/rules", json={"version": 0, "setup_days": 1}))
    setup = next(day for day in view["event"]["days"] if day["kind"] == "setup")["date"]
    view = await ok(await flow.post(f"{base(event)}/areas", json={"version": view["roster"]["version"], "name": "Halle"}))
    view = await ok(await flow.put(f"{base(event)}/shift-defs", json={"version": view["roster"]["version"], "shifts": [
        {"name": "Aufbau", "start": "08:00", "end": "16:00", "days": [setup]},
        {"name": "Nacht", "start": "22:00", "end": "06:00", "days": [day_of(event)]}]}))
    assert {(cell["shift_id"], cell["event_day"]) for cell in view["shift_cells"]} == {
        (shift_id(view, "Aufbau"), setup), (shift_id(view, "Nacht"), day_of(event))}
    view = await bulk(flow, event, view, [ben], "Halle", "Aufbau", day=setup)
    view = await bulk(flow, event, view, [anna], "Halle", "Nacht")
    night = next(row for row in view["shifts"] if row["name"] == "Anna Nacht")
    assert (night["start"], night["end"], night["event_day"], night["minutes"]) == ("22:00", "06:00", day_of(event), night["minutes"])
    assert night["minutes"] in (420, 480, 540), "8 Stunden, in der Nacht der Zeitumstellung 7 bzw. 9"
    assert night["end_at"][:10] > night["start_at"][:10]
    build = next(row for row in view["shifts"] if row["name"] == "Ben Aufbau")
    assert (build["event_day"], build["start"], build["end"]) == (setup, "08:00", "16:00")
    # Am Aufbau-Tag gibt es kein „außerhalb der Event-Zeiten“.
    assert not [hint for hint in view["hints"] if hint["code"] == "outside" and build["id"] in hint.get("shift_ids", [])]
    # Weniger Aufbau-Tage geht nicht, solange dort jemand eingeteilt ist.
    assert (await flow.put(f"{base(event)}/rules", json={"version": view["roster"]["version"], "setup_days": 0})).status_code == 409
    # Die Vorgaben speichern lässt die Schichten stehen.
    view = await ok(await flow.put(f"{base(event)}/rules", json={"version": view["roster"]["version"], "rest_minutes": 600}))
    assert sorted(row["name"] for row in view["roster"]["shift_defs"]) == ["Aufbau", "Nacht"]


@pytest.mark.asyncio
async def test_hoechstzahl_der_bloecke_zaehlt_einzeln_und_mehrfach_gleich(flow, monkeypatch):
    """Review #2718: Die Höchstzahl der Blöcke je Plan zählt beim Mehrfach-Einteilen wie beim einzelnen - auch entfernte, noch
    nicht gemeldete Blöcke zählen mit."""
    from services import duty_roster

    monkeypatch.setattr(duty_roster, "SHIFT_MAX", 3)
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna, ben, carla = [await person(flow, name) for name in ("Anna", "Ben", "Carla")]
    event = await make_event(flow)
    view = await setup_plan(flow, event, lead)
    view = await bulk(flow, event, view, [anna, ben], "Einlass", "Früh")
    view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    removed = next(row for row in view["shifts"] if row["name"] == "Ben")
    view = await ok(await flow.delete(f"{base(event)}/shifts/{removed['id']}", params={"version": view["roster"]["version"]}))
    # Zwei Blöcke im Plan (einer entfernt, noch nicht gemeldet): zwei auf einmal wären vier - zu viele.
    too_many = await bulk(flow, event, view, [ben, carla], "Bar", "Spät", status=400)
    assert "Höchstens 3 Blöcke" in too_many["detail"]
    view = await bulk(flow, event, view, [carla], "Bar", "Spät")
    single = await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": ben["id"], "area_id": area_id(view, "Bar"),
                                                            "event_day": day_of(event), "shift_id": shift_id(view, "Früh")})
    assert single.status_code == 400 and "Höchstens 3 Blöcke" in single.json()["detail"]


@pytest.mark.asyncio
async def test_besetzung_je_schicht_zieht_mit_den_schicht_zeiten_mit(flow):
    """Review #2718 (N1): Zeiträume der Besetzung, die genau einer Zelle entsprachen, ziehen mit - bei neuen Schicht-Zeiten und bei
    eigenen Zeiten des Bereichs. Andere Zeiträume bleiben, wie sie sind."""
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    event = await make_event(flow)
    view = await setup_plan(flow, event, lead)
    day = day_of(event)
    einlass = area_id(view, "Einlass")
    view = await ok(await flow.patch(f"{base(event)}/areas/{einlass}", json={"version": view["roster"]["version"], "staffing": [
        {"event_day": day, "start": "10:00", "end": "14:00", "min": 2, "want": 3},
        {"event_day": day, "start": "14:00", "end": "18:00", "min": 1, "want": 2},
        {"event_day": day, "start": "13:00", "end": "15:00", "min": 4, "want": 4}]}))
    view = await ok(await flow.put(f"{base(event)}/shift-defs", json={"version": view["roster"]["version"], "shifts": [
        {"id": shift_id(view, "Früh"), "name": "Früh", "start": "08:00", "end": "12:00"},
        {"id": shift_id(view, "Spät"), "name": "Spät", "start": "12:00", "end": "18:00"}]}))
    assert view["retimed"]["staffing"] == 2
    staffing = next(area for area in view["roster"]["areas"] if area["id"] == einlass)["staffing"]
    assert sorted((row["start"], row["end"], row["min"]) for row in staffing) == [("08:00", "12:00", 2), ("12:00", "18:00", 1), ("13:00", "15:00", 4)]
    cells = {cell["shift_id"]: cell for cell in view["shift_cells"] if cell["area_id"] == einlass}
    assert (cells[shift_id(view, "Früh")]["min"], cells[shift_id(view, "Früh")]["want"]) == (2, 3)
    # Eigene Zeit im Bereich: der Zeitraum der Spätschicht geht mit.
    view = await ok(await flow.patch(f"{base(event)}/areas/{einlass}", json={"version": view["roster"]["version"], "shift_overrides": [
        {"shift_id": shift_id(view, "Spät"), "start": "12:00", "end": "20:00"}]}))
    assert view["retimed"]["staffing"] == 1
    staffing = next(area for area in view["roster"]["areas"] if area["id"] == einlass)["staffing"]
    assert sorted((row["start"], row["end"]) for row in staffing) == [("08:00", "12:00"), ("12:00", "20:00"), ("13:00", "15:00")]
    late = next(cell for cell in view["shift_cells"] if cell["area_id"] == einlass and cell["shift_id"] == shift_id(view, "Spät"))
    assert (late["start"], late["end"], late["min"], late["want"]) == ("12:00", "20:00", 1, 2)


@pytest.mark.asyncio
async def test_dienst_auf_einem_tag_ausserhalb_des_plans_haelt_neue_schicht_zeiten_nicht_auf(flow):
    """Review #2718 (Niedrig): Liegt nach einer Verschiebung ein Dienst mit Schicht auf einem Tag, den der Plan nicht mehr hat,
    zieht er nicht mit und sperrt nicht - der Hinweis sagt, wie er auf einen Tag im Plan kommt."""
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Alt")
    event = await make_event(flow)
    view = await setup_plan(flow, event, lead)
    view = await bulk(flow, event, view, [anna], "Einlass", "Früh")
    block = view["shifts"][0]
    later = {field: (as_utc(event[field]) + timedelta(days=7)).isoformat() for field in ("start_date", "end_date")}
    await flow.db.events.update_one({"id": event["id"]}, {"$set": later})
    view = await ok(await flow.get(base(event)))
    view = await ok(await flow.put(f"{base(event)}/shift-defs", json={"version": view["roster"]["version"], "shifts": [
        {"id": shift_id(view, "Früh"), "name": "Früh", "start": "09:00", "end": "14:00"},
        {"id": shift_id(view, "Spät"), "name": "Spät", "start": "14:00", "end": "18:00"}]}))
    assert (view["shifts"][0]["start"], view["shifts"][0]["event_day"]) == ("10:00", block["event_day"]), "bleibt, wo er ist"
    outside = [hint["text"] for hint in view["hints"] if hint["code"] == "outside" and block["id"] in hint.get("shift_ids", [])]
    assert outside and "einen Tag im Plan wählen – die Schicht geht mit" in outside[0]


@pytest.mark.asyncio
async def test_schicht_zurueck_auf_alte_zeit_ist_keine_aenderung_mehr(flow):
    """Review #2718 (L1): Zieht eine Schicht hin und wieder zurück, steht der Plan wie veröffentlicht - kein „Schicht geändert“,
    nichts zu veröffentlichen."""
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Früh")
    event = await make_event(flow)
    view = await setup_plan(flow, event, lead)
    view = await bulk(flow, event, view, [anna], "Einlass", "Früh")
    view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    early, late = shift_id(view, "Früh"), shift_id(view, "Spät")
    spaet = {"id": late, "name": "Spät", "start": "14:00", "end": "18:00"}
    view = await ok(await flow.put(f"{base(event)}/shift-defs", json={"version": view["roster"]["version"], "shifts": [
        {"id": early, "name": "Früh", "start": "09:00", "end": "13:00"}, spaet]}))
    assert [hint["code"] for hint in view["hints"] if hint["code"] == "shift_moved"] == ["shift_moved"]
    view = await ok(await flow.put(f"{base(event)}/shift-defs", json={"version": view["roster"]["version"], "shifts": [
        {"id": early, "name": "Früh", "start": "10:00", "end": "14:00"}, spaet]}))
    assert not [hint for hint in view["hints"] if hint["code"] == "shift_moved"]
    assert [row["shift_moved"] for row in view["shifts"]] == [False]
    assert view["pending"]["has_changes"] is False


@pytest.mark.asyncio
async def test_event_verschoben_schichten_ziehen_mit_dienst_mit_schicht_auf_neuen_tag(flow):
    """Review #2718 (M2): Schicht-Tage sind relativ zum Event. Nach einer Verschiebung gelten sie an den neuen Tagen, ein Dienst
    lässt sich mit seiner Schicht auf den neuen Tag legen; fällt ein Event-Tag weg, sagt ein eigener Hinweis, welche Schicht
    keinen Tag mehr hat."""
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna = await person(flow, "Anna Verschoben")
    event = await make_event(flow)
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"end_date": (now_utc() + timedelta(days=11)).replace(
        hour=20, minute=0, second=0, microsecond=0).isoformat()}})
    event = await flow.db.events.find_one({"id": event["id"]}, {"_id": 0})
    first, second = [day["date"] for day in duty_time.event_days(event)]
    view = await setup_plan(flow, event, lead, shifts=[{"name": "Früh", "start": "10:00", "end": "14:00", "days": [second]},
                                                       {"name": "Spät", "start": "14:00", "end": "18:00"}])
    assert next(row for row in view["roster"]["shift_defs"] if row["name"] == "Früh")["days"] == ["event:2"]
    view = await bulk(flow, event, view, [anna], "Einlass", "Früh", day=second)
    block = view["shifts"][0]
    # Eine Woche später.
    later = {field: (as_utc(event[field]) + timedelta(days=7)).isoformat() for field in ("start_date", "end_date")}
    await flow.db.events.update_one({"id": event["id"]}, {"$set": later})
    view = await ok(await flow.get(base(event)))
    new_first, new_second = [day["date"] for day in view["event"]["days"]]
    assert {cell["event_day"] for cell in view["shift_cells"] if cell["shift_id"] == shift_id(view, "Früh")} == {new_second}
    # Den Dienst mit seiner Schicht auf den neuen Tag legen - ohne freie Uhrzeit.
    view = await ok(await flow.patch(f"{base(event)}/shifts/{block['id']}", json={"version": view["roster"]["version"], "event_day": new_second}))
    moved = view["shifts"][0]
    assert (moved["event_day"], moved["shift_id"], moved["start"], moved["end"]) == (new_second, shift_id(view, "Früh"), "10:00", "14:00")
    # Das Event wird eintägig: „Früh“ (nur Event-Tag 2) gilt an keinem Tag mehr.
    await flow.db.duty_shifts.delete_many({"event_id": event["id"]})
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"end_date": (as_utc(later["start_date"]) + timedelta(hours=12)).isoformat()}})
    view = await ok(await flow.get(base(event)))
    gone = [hint for hint in view["hints"] if hint["code"] == "shift_day_gone"]
    assert [hint["text"] for hint in gone] == ["Schicht „Früh“ gilt an keinem Tag mehr – Tage neu wählen."]
    assert new_first == view["event"]["days"][0]["date"]


@pytest.mark.asyncio
async def test_druck_mit_schicht_spalten_und_schicht_saetze(flow):
    lead = await person(flow, "Lena Leitung", areas=["club"])
    anna = await person(flow, "Anna Druck")
    event = await make_event(flow)
    view = await setup_plan(flow, event, lead)
    await bulk(flow, event, view, [anna], "Bar", "Spät")
    printed = await ok(await flow.get(f"{base(event)}/print"))
    assert sorted(row["name"] for row in printed["shift_defs"]) == ["Früh", "Spät"]
    assert len(printed["shift_cells"]) == 4
    assert [row["shift_id"] for row in printed["blocks"]] == [shift_id(view, "Spät")]

    saved = await ok(await flow.post("/api/admin/duty-shift-sets", json={"name": "Früh/Spät", "shifts": [
        {"name": "Früh", "start": "08:00", "end": "13:00"}, {"name": "Spät", "start": "13:00", "end": "18:00"}]}))
    assert saved["updated"] is False and [row["name"] for row in saved["sets"]] == ["Früh/Spät"]
    assert [(row["name"], row["start"], row["end"]) for row in saved["sets"][0]["shifts"]] == [("Früh", "08:00", "13:00"), ("Spät", "13:00", "18:00")]
    again = await ok(await flow.post("/api/admin/duty-shift-sets", json={"name": "früh/spät", "shifts": [{"name": "Nacht", "start": "22:00", "end": "06:00"}]}))
    assert again["updated"] is True and len(again["sets"]) == 1 and again["sets"][0]["shifts"][0]["name"] == "Nacht"
    assert (await flow.post("/api/admin/duty-shift-sets", json={"name": "Leer", "shifts": [{"name": "X", "start": "08:00", "end": "08:00"}]})).status_code == 400
    flow.act_as(anna)
    assert (await flow.get("/api/admin/duty-shift-sets")).status_code == 403
    flow.act_as(lead)
    removed = await ok(await flow.delete(f"/api/admin/duty-shift-sets/{again['id']}"))
    assert removed["sets"] == []
    twice = await flow.delete(f"/api/admin/duty-shift-sets/{again['id']}")
    assert twice.status_code == 404
