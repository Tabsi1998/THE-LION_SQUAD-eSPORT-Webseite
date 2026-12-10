"""Dienstplan (#2635, Stufe 4, Teil 1): „Geleistet“ bzw. „nicht erschienen“ mit Minuten - erst ab Beginn, nur Dienste eines
veröffentlichten Plans, alles oder nichts, keine neue Fassung, erfasste Dienste gesperrt, Rechte, Protokoll, Auskunft und
Kontolöschung. Namen sind erfunden.

Das Event lag gestern (alle Blöcke 12:00–16:00 Wiener Zeit sind vorbei); ein zweites liegt zehn Tage voraus. Listen aus der
Datenbank werden nie nach ihrer Reihenfolge verglichen."""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402
from services import duty_done, duty_roster, duty_time  # noqa: E402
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
    user["areas"] = list(areas)
    return user


async def make_event(flow, *, days_ahead: int) -> dict:
    start = (now_utc() + timedelta(days=days_ahead)).replace(hour=6, minute=0, second=0, microsecond=0)
    event = {"id": new_id(), "slug": f"herbstfest-{new_id()[:6]}", "name": "Herbstfest", "status": "scheduled", "visibility": "public",
             "start_date": start.isoformat(), "end_date": (start + timedelta(hours=16)).isoformat()}
    await flow.db.events.insert_one(dict(event))
    return event


def base(event: dict) -> str:
    return f"/api/admin/events/{event['id']}/duty"


async def ok(response, status: int = 200) -> dict:
    assert response.status_code == status, response.text
    return response.json()


async def plan(flow, event: dict, lead: dict, helpers: list[dict], *, publish: bool = True) -> dict:
    """Ein Bereich „Bar“, je Helfer ein Dienst 12:00–16:00; der erste Helfer hat 14:00–14:30 Pause."""
    flow.act_as(lead)
    view = await ok(await flow.post(f"{base(event)}/areas", json={"version": 0, "name": "Bar"}))
    area_id = view["roster"]["areas"][0]["id"]
    day = duty_time.event_days(event)[0]["date"]
    for helper in helpers:
        view = await ok(await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": helper["id"],
                                                                       "area_id": area_id, "event_day": day, "start": "12:00", "end": "16:00"}))
    view = await ok(await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": helpers[0]["id"],
                                                                   "area_id": area_id, "kind": "break", "event_day": day,
                                                                   "start": "14:00", "end": "14:30"}))
    if publish:
        view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    return view


def duty_of(view: dict, user: dict) -> dict:
    return next(shift for shift in view["shifts"] if shift["user_id"] == user["id"] and shift["kind"] == "duty")


@pytest.mark.asyncio
async def test_mark_done_and_no_show_with_planned_minutes_and_summary(flow):
    lead = await person(flow, "Leitung", areas=["club"])
    anna, ben = await person(flow, "Anna Beispiel"), await person(flow, "Ben Muster")
    event = await make_event(flow, days_ahead=-1)
    view = await plan(flow, event, lead, [anna, ben])
    anna_duty, ben_duty = duty_of(view, anna), duty_of(view, ben)
    # Vorgabe: Dauer ohne die eigene Pause.
    assert anna_duty["planned_minutes"] == 210 and ben_duty["planned_minutes"] == 240
    assert anna_duty["can_mark"] and anna_duty["done_state"] is None
    assert view["done"]["open"] == 2
    version = view["roster"]["version"]

    view = await ok(await flow.post(f"{base(event)}/done", json={"rows": [{"shift_id": anna_duty["id"], "state": "done"},
                                                                         {"shift_id": ben_duty["id"], "state": "no_show"}]}))
    assert view["marked"] == 2
    # Kein Umplanen: dieselbe Fassung, nichts zu veröffentlichen.
    assert view["roster"]["version"] == version
    assert not view["pending"]["has_changes"]
    assert duty_of(view, anna)["done_state"] == "done" and duty_of(view, anna)["done_minutes"] == 210
    assert duty_of(view, ben)["done_state"] == "no_show" and duty_of(view, ben)["done_minutes"] == 0
    done = view["done"]
    assert done["open"] == 0 and done["minutes"] == 210 and done["done"] == 1 and done["no_show"] == 1
    assert {row["name"]: (row["done"], row["no_show"], row["minutes"]) for row in done["people"]} == {
        "Anna Beispiel": (1, 0, 210), "Ben Muster": (0, 1, 0)}

    # Minuten anpassen, dann zurücksetzen.
    view = await ok(await flow.post(f"{base(event)}/done", json={"rows": [{"shift_id": anna_duty["id"], "state": "done", "minutes": 150}]}))
    assert duty_of(view, anna)["done_minutes"] == 150
    view = await ok(await flow.post(f"{base(event)}/done", json={"rows": [{"shift_id": anna_duty["id"], "state": None}]}))
    assert duty_of(view, anna)["done_state"] is None and duty_of(view, anna)["done_minutes"] is None
    stored = await flow.db.duty_shifts.find_one({"id": anna_duty["id"]}, {"_id": 0})
    assert stored["done_at"] is None and stored["done_by"] is None

    # Protokoll nur mit Kennungen.
    logs = await flow.db.audit_logs.find({"action": "duty.shift.done"}, {"_id": 0}).to_list(10)
    assert len(logs) == 3
    assert all(set(log["data"]) == {"shift_ids", "states", "as_contact"} and log["data"]["as_contact"] is False for log in logs)


@pytest.mark.asyncio
async def test_mark_done_refuses_future_breaks_drafts_and_is_all_or_nothing(flow):
    lead = await person(flow, "Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Beispiel"), await person(flow, "Ben Muster")
    past = await make_event(flow, days_ahead=-1)
    view = await plan(flow, past, lead, [anna, ben])
    pause = next(shift for shift in view["shifts"] if shift["kind"] == "break")
    assert "can_mark" not in pause
    await ok(await flow.post(f"{base(past)}/done", json={"rows": [{"shift_id": pause["id"], "state": "done"}]}), 409)
    # Einer ungültig - der andere bleibt auch offen.
    await ok(await flow.post(f"{base(past)}/done", json={"rows": [{"shift_id": duty_of(view, anna)["id"], "state": "done"},
                                                                  {"shift_id": "gibt-es-nicht", "state": "done"}]}), 404)
    assert (await flow.db.duty_shifts.find_one({"id": duty_of(view, anna)["id"]}, {"_id": 0})).get("done_state") is None
    await ok(await flow.post(f"{base(past)}/done", json={"rows": [{"shift_id": duty_of(view, anna)["id"], "state": "done"},
                                                                  {"shift_id": duty_of(view, anna)["id"], "state": "no_show"}]}), 400)
    await ok(await flow.post(f"{base(past)}/done", json={"rows": [{"shift_id": duty_of(view, anna)["id"], "state": "done",
                                                                   "minutes": 0}]}), 422)

    # Zukunft: noch nicht begonnen.
    future = await make_event(flow, days_ahead=10)
    view = await plan(flow, future, lead, [anna])
    assert duty_of(view, anna)["can_mark"] is False
    await ok(await flow.post(f"{base(future)}/done", json={"rows": [{"shift_id": duty_of(view, anna)["id"], "state": "done"}]}), 409)

    # Entwurf: nie veröffentlicht.
    draft = await make_event(flow, days_ahead=-1)
    view = await plan(flow, draft, lead, [ben], publish=False)
    assert duty_of(view, ben)["can_mark"] is False
    await ok(await flow.post(f"{base(draft)}/done", json={"rows": [{"shift_id": duty_of(view, ben)["id"], "state": "done"}]}), 409)


@pytest.mark.asyncio
async def test_marked_duty_is_locked_until_reset(flow):
    lead = await person(flow, "Leitung", areas=["club"])
    anna = await person(flow, "Anna Beispiel")
    event = await make_event(flow, days_ahead=-1)
    view = await plan(flow, event, lead, [anna])
    duty = duty_of(view, anna)
    view = await ok(await flow.post(f"{base(event)}/done", json={"rows": [{"shift_id": duty["id"], "state": "done"}]}))
    version = view["roster"]["version"]
    response = await flow.patch(f"{base(event)}/shifts/{duty['id']}", json={"version": version, "start": "13:00"})
    assert response.status_code == 409 and "zurücksetzen" in response.json()["detail"]
    await ok(await flow.delete(f"{base(event)}/shifts/{duty['id']}", params={"version": version}), 409)
    await ok(await flow.post(f"{base(event)}/done", json={"rows": [{"shift_id": duty["id"], "state": None}]}))
    await ok(await flow.patch(f"{base(event)}/shifts/{duty['id']}", json={"version": version, "start": "13:00"}))


@pytest.mark.asyncio
async def test_only_leads_may_mark(flow):
    lead = await person(flow, "Leitung", areas=["club"])
    anna = await person(flow, "Anna Beispiel")
    event = await make_event(flow, days_ahead=-1)
    view = await plan(flow, event, lead, [anna])
    duty = duty_of(view, anna)
    for other in (anna, await person(flow, "Redaktion", areas=["content"])):
        flow.act_as(other)
        response = await flow.post(f"{base(event)}/done", json={"rows": [{"shift_id": duty["id"], "state": "done"}]})
        assert response.status_code in (401, 403)
    assert (await flow.db.duty_shifts.find_one({"id": duty["id"]}, {"_id": 0})).get("done_state") is None


@pytest.mark.asyncio
async def test_export_and_account_deletion_keep_done_duty_without_gap(flow):
    lead = await person(flow, "Leitung", areas=["club"])
    anna = await person(flow, "Anna Beispiel")
    event = await make_event(flow, days_ahead=-1)
    view = await plan(flow, event, lead, [anna])
    duty = duty_of(view, anna)
    await ok(await flow.post(f"{base(event)}/done", json={"rows": [{"shift_id": duty["id"], "state": "done", "minutes": 200}]}))
    row = await flow.db.duty_shifts.find_one({"id": duty["id"]}, {"_id": 0})
    exported = duty_roster.export_shift(row)
    assert exported["done_state"] == "done" and exported["done_minutes"] == 200
    assert "done_by" not in exported

    assert row["done_by"] == lead["id"]
    await duty_roster.scrub_person(flow.db, lead["id"])
    row = await flow.db.duty_shifts.find_one({"id": duty["id"]}, {"_id": 0})
    assert row["done_by"] is None and row["done_state"] == "done"

    ben = await person(flow, "Ben Muster")
    await duty_roster.scrub_person(flow.db, anna["id"])
    row = await flow.db.duty_shifts.find_one({"id": duty["id"]}, {"_id": 0})
    # Erfasst und vorbei (QA #2843): bleibt ohne Kennung stehen - keine Lücke, keine unveröffentlichte Änderung.
    assert row["user_id"] is None and row.get("removed") is False and row["vacated"] is False
    assert row["published"]["user_id"] is None and row["done_state"] == "done" and row["done_minutes"] == 200
    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    assert not view["pending"]["has_changes"] and view["pending"]["count"] == 0
    assert view["done"]["minutes"] == 200
    assert [(r["name"], r["minutes"]) for r in view["done"]["people"]] == [("Gelöschtes Konto", 200)]
    assert next(s for s in view["shifts"] if s["id"] == duty["id"])["name"] == "Gelöschtes Konto"

    # Ein weiteres Veröffentlichen lässt den erfassten Block stehen.
    area_id = view["roster"]["areas"][0]["id"]
    view = await ok(await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": ben["id"], "area_id": area_id,
                                                                   "event_day": duty_time.event_days(event)[0]["date"],
                                                                   "start": "17:00", "end": "18:00"}))
    view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    row = await flow.db.duty_shifts.find_one({"id": duty["id"]}, {"_id": 0})
    assert row is not None and row["done_minutes"] == 200
    assert view["done"]["minutes"] == 200

    # Nur noch lesbar (QA #2843): im Reiter als erfasst, aber nicht mehr erfassbar - mit einer Meldung, die nichts Unmögliches verlangt.
    gone = next(s for s in view["shifts"] if s["id"] == duty["id"])
    assert gone["gone"] is True and gone["can_mark"] is False and gone["done_state"] == "done"
    for body in ({"state": None}, {"state": "no_show"}, {"state": "done", "minutes": 100}):
        response = await flow.post(f"{base(event)}/done", json={"rows": [{"shift_id": duty["id"], **body}]})
        assert response.status_code == 409 and "gelöschten Konto" in response.json()["detail"], response.text
    response = await flow.patch(f"{base(event)}/shifts/{duty['id']}", json={"version": view["roster"]["version"], "start": "13:00"})
    assert response.status_code == 409 and "gelöschten Konto" in response.json()["detail"]
    printed = await ok(await flow.get(f"{base(event)}/print"))
    assert next(b for b in printed["blocks"] if b["id"] == duty["id"])["name"] == "Gelöschtes Konto"
    # Erfasste Stunden halten das Löschen des Events auf.
    assert "archivieren" in (await duty_roster.delete_block_reason(flow.db, event) or "")

    # Entfernen geht - sofort, ohne Nachricht; die Stunden fallen weg.
    view = await ok(await flow.delete(f"{base(event)}/shifts/{duty['id']}", params={"version": view["roster"]["version"]}))
    assert await flow.db.duty_shifts.find_one({"id": duty["id"]}) is None
    assert view["done"]["minutes"] == 0 and not view["pending"]["has_changes"]


@pytest.mark.asyncio
async def test_mark_all_takes_more_than_300_duties_at_once(flow):
    lead = await person(flow, "Leitung", areas=["club"])
    helpers = [await person(flow, f"Helfer {index}") for index in range(4)]
    event = await make_event(flow, days_ahead=-1)
    view = await plan(flow, event, lead, helpers[:1])
    roster_id = view["roster"]["id"]
    area_id = view["roster"]["areas"][0]["id"]
    day = duty_time.event_days(event)[0]["date"]
    start = duty_time.event_days(event)[0]["start_at"]
    first = as_utc(start)
    docs = []
    # 4 Personen × 80 Blöcke à 10 Minuten hintereinander - ohne Überschneidung.
    for helper in helpers:
        for index in range(80):
            begin = first + timedelta(minutes=10 * index)
            values = {"user_id": helper["id"], "area_id": area_id, "kind": "duty", "event_day": day,
                      "start_at": begin.isoformat(), "end_at": (begin + timedelta(minutes=10)).isoformat(), "day_kind": "event"}
            if helper is helpers[0]:
                values["start_at"] = (begin + timedelta(days=-2)).isoformat()
                values["end_at"] = (begin + timedelta(days=-2, minutes=10)).isoformat()
            docs.append({"id": new_id(), "event_id": event["id"], "roster_id": roster_id, **values, "published": dict(values),
                         "published_at": "2026-01-01T00:00:00+00:00", "removed": False, "seen_at": None})
    await flow.db.duty_shifts.insert_many([dict(doc) for doc in docs])
    view = await ok(await flow.get(base(event)))
    open_ids = [s["id"] for s in view["shifts"] if s["kind"] == "duty" and s.get("can_mark") and not s["done_state"]]
    assert len(open_ids) > 300
    view = await ok(await flow.post(f"{base(event)}/done", json={"rows": [{"shift_id": i, "state": "done"} for i in open_ids]}))
    assert view["marked"] == len(open_ids) and view["done"]["open"] == 0


@pytest.mark.asyncio
async def test_new_shift_times_leave_marked_duties_and_requests_are_locked(flow):
    lead = await person(flow, "Leitung", areas=["club"])
    anna, ben = await person(flow, "Anna Beispiel"), await person(flow, "Ben Muster")
    event = await make_event(flow, days_ahead=-1)
    flow.act_as(lead)
    view = await ok(await flow.post(f"{base(event)}/areas", json={"version": 0, "name": "Bar"}))
    area_id = view["roster"]["areas"][0]["id"]
    day = duty_time.event_days(event)[0]
    # Schicht „Früh“ 08:00–12:00 an allen Tagen.
    response = await flow.put(f"{base(event)}/shift-defs", json={"version": view["roster"]["version"], "shifts": [
        {"name": "Früh", "start": "08:00", "end": "12:00"}]})
    view = await ok(response)
    shift_def = view["roster"]["shift_defs"][0]["id"]
    for helper in (anna, ben):
        view = await ok(await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": helper["id"],
                                                                       "area_id": area_id, "event_day": day["date"], "shift_id": shift_def}))
    view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    anna_duty, ben_duty = duty_of(view, anna), duty_of(view, ben)
    await ok(await flow.post(f"{base(event)}/done", json={"rows": [{"shift_id": anna_duty["id"], "state": "done"}]}))

    # Neue Schicht-Zeiten: Bens offener Dienst zieht mit, Annas erfasster bleibt (QA #2843).
    view = await ok(await flow.get(base(event)))
    view = await ok(await flow.put(f"{base(event)}/shift-defs", json={"version": view["roster"]["version"], "shifts": [
        {**view["roster"]["shift_defs"][0], "start": "09:00", "end": "13:00"}]}))
    assert duty_of(view, anna)["start"] == "08:00" and duty_of(view, ben)["start"] == "09:00"
    # Eigene Zeiten im Bereich ebenso.
    view = await ok(await flow.patch(f"{base(event)}/areas/{area_id}", json={"version": view["roster"]["version"], "shift_overrides": [
        {"shift_id": shift_def, "start": "10:00", "end": "14:00"}]}))
    assert duty_of(view, anna)["start"] == "08:00" and duty_of(view, ben)["start"] == "10:00"

    # Ein offener Wunsch zum erfassten Dienst lässt sich nicht eintragen.
    stored = await flow.db.duty_shifts.find_one({"id": anna_duty["id"]}, {"_id": 0})
    other_area = await ok(await flow.post(f"{base(event)}/areas", json={"version": view["roster"]["version"], "name": "Kassa"}))
    kassa = next(a["id"] for a in other_area["roster"]["areas"] if a["name"] == "Kassa")
    request_id = new_id()
    await flow.db.duty_requests.insert_one({
        "id": request_id, "event_id": event["id"], "roster_id": other_area["roster"]["id"], "shift_id": anna_duty["id"], "user_id": anna["id"],
        "kind": "area", "reason": "", "wish": {"area_id": kassa},
        "block": {key: stored.get(key) for key in ("area_id", "kind", "event_day", "start_at", "end_at")},
        "swap_user_id": None, "swap_block": None, "status": "open", "open": True, "answer": "", "applied": False,
        "created_at": "2026-01-01T00:00:00+00:00", "updated_at": "2026-01-01T00:00:00+00:00"})
    response = await flow.post(f"{base(event)}/requests/{request_id}/approve",
                               json={"answer": None, "apply": True, "version": other_area["roster"]["version"]})
    assert response.status_code == 409 and "zurücksetzen" in response.json()["detail"]
    assert (await flow.db.duty_shifts.find_one({"id": anna_duty["id"]}, {"_id": 0}))["area_id"] == area_id


def test_break_minutes_counts_only_own_overlap():
    duty = {"id": "d", "kind": "duty", "user_id": "a", "start_at": "2026-05-01T10:00:00+00:00", "end_at": "2026-05-01T14:00:00+00:00"}
    rows = [duty,
            {"id": "p1", "kind": "break", "user_id": "a", "start_at": "2026-05-01T09:45:00+00:00", "end_at": "2026-05-01T10:15:00+00:00"},
            {"id": "p2", "kind": "break", "user_id": "a", "start_at": "2026-05-01T12:00:00+00:00", "end_at": "2026-05-01T12:30:00+00:00"},
            {"id": "p3", "kind": "break", "user_id": "b", "start_at": "2026-05-01T12:00:00+00:00", "end_at": "2026-05-01T13:00:00+00:00"},
            {"id": "p4", "kind": "break", "user_id": "a", "removed": True, "start_at": "2026-05-01T13:00:00+00:00",
             "end_at": "2026-05-01T13:30:00+00:00"}]
    assert duty_done.break_minutes(duty, rows) == 45
    assert duty_done.planned_minutes(duty, rows) == 195


@pytest.mark.asyncio
async def test_my_duty_shows_own_done_state_only(flow):
    lead = await person(flow, "Leitung", areas=["club"])
    anna, ben = await person(flow, "Anna Beispiel"), await person(flow, "Ben Muster")
    event = await make_event(flow, days_ahead=-1)
    view = await plan(flow, event, lead, [anna, ben])
    await ok(await flow.post(f"{base(event)}/done", json={"rows": [{"shift_id": duty_of(view, anna)["id"], "state": "done", "minutes": 195},
                                                                  {"shift_id": duty_of(view, ben)["id"], "state": "no_show"}]}))
    flow.act_as(anna)
    mine = await ok(await flow.get(f"/api/events/{event['id']}/dienst"))
    own = next(row for row in mine["mine"] if row["kind"] == "duty")
    assert (own["done_state"], own["done_minutes"]) == ("done", 195)
    pause = next(row for row in mine["mine"] if row["kind"] == "break")
    assert "done_state" not in pause
    # Im ganzen Plan steht bei niemandem, ob er geleistet hat.
    blocks = [block for day in mine["plan"] for area in day["areas"] for block in area["blocks"]]
    assert blocks and all("done_state" not in block and "done_minutes" not in block for block in blocks)
    flow.act_as(ben)
    theirs = await ok(await flow.get(f"/api/events/{event['id']}/dienst"))
    assert next(row for row in theirs["mine"] if row["kind"] == "duty")["done_state"] == "no_show"


@pytest.mark.asyncio
async def test_my_duty_hides_the_state_after_reassignment(flow):
    """QA #2850: Annas Dienst zurückgesetzt, auf Ben umgeteilt (noch nicht veröffentlicht) und für Ben erfasst - Anna sieht an ihrem
    alten Block nicht Bens Stand."""
    lead = await person(flow, "Leitung", areas=["club"])
    anna, ben = await person(flow, "Anna Beispiel"), await person(flow, "Ben Muster")
    event = await make_event(flow, days_ahead=-1)
    view = await plan(flow, event, lead, [anna])
    duty = duty_of(view, anna)
    await ok(await flow.post(f"{base(event)}/done", json={"rows": [{"shift_id": duty["id"], "state": "done"}]}))
    view = await ok(await flow.post(f"{base(event)}/done", json={"rows": [{"shift_id": duty["id"], "state": None}]}))
    view = await ok(await flow.patch(f"{base(event)}/shifts/{duty['id']}", json={"version": view["roster"]["version"], "user_id": ben["id"]}))
    await ok(await flow.post(f"{base(event)}/done", json={"rows": [{"shift_id": duty["id"], "state": "done", "minutes": 240}]}))
    flow.act_as(anna)
    mine = await ok(await flow.get(f"/api/events/{event['id']}/dienst"))
    old = next(row for row in mine["mine"] if row["id"] == duty["id"])
    assert "done_state" not in old and "done_minutes" not in old
