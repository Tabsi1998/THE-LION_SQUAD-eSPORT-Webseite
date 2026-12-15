"""Helfer-Aufruf aus den Lücken im Dienstplan (#2635, Stufe 4): Für Events der Website mit Plan bietet der Aufruf die Zeiten unter
der Mindestbesetzung an - nicht „Unter Wunsch“, nichts Vorbeies, keine Entwürfe. Er erreicht alle aktiven Konten, die das Event
sehen (bei „Nur Mitglieder“ nur Mitglieder), nie gesperrte; das Thema „Helferdienste“ lässt sich abschalten; einmal je Event und
Tag. Ohne Vereinsmodul stehen die Pläne trotzdem da, mit ihm stehen beide nebeneinander. Namen sind erfunden; das Event liegt
morgen, die Zeiten in Wiener Uhr."""
import pathlib
import sys
from datetime import datetime, timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dolibarr_fake import FakeDolibarr  # noqa: E402
from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402
from services import dolibarr_client, dolibarr_identity, duty_time, helper_calls  # noqa: E402
from services.duty_time import VIENNA  # noqa: E402

import test_helper_calls_flow as club  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def ok(response, status: int = 200) -> dict:
    assert response.status_code == status, response.text
    return response.json()


async def make_event(flow, **fields) -> dict:
    start = (now_utc() + timedelta(days=1)).replace(hour=6, minute=0, second=0, microsecond=0)
    event = {"id": new_id(), "slug": f"fruehlingsfest-{new_id()[:6]}", "name": "Frühlingsfest", "status": "scheduled",
             "visibility": "public", "start_date": start.isoformat(), "end_date": (start + timedelta(hours=16)).isoformat(), **fields}
    await flow.db.events.insert_one(dict(event))
    return event


async def plan(flow, event: dict, lead: dict, anna: dict, ben: dict) -> str:
    """Einlass mindestens 2 von 10 bis 14 (nur Anna), Bar mindestens 1 von 12 bis 16 (Ben), Kassa mindestens 1 von 12 bis 13 (niemand),
    Garderobe nur Wunsch 2 von 10 bis 12 (niemand - „Unter Wunsch“ ist keine Lücke). Gibt den Tag zurück."""
    base = f"/api/admin/events/{event['id']}/duty"
    day = duty_time.event_days(event)[0]["date"]
    flow.act_as(lead)
    version = 0
    areas = {}
    for name, start, end, need, want in (("Einlass", "10:00", "14:00", 2, 2), ("Bar", "12:00", "16:00", 1, 1),
                                         ("Kassa", "12:00", "13:00", 1, 1), ("Garderobe", "10:00", "12:00", 0, 2)):
        view = await ok(await flow.post(f"{base}/areas", json={
            "version": version, "name": name, "staffing": [{"event_day": day, "start": start, "end": end, "min": need, "want": want}]}))
        version = view["roster"]["version"]
        areas[name] = view["roster"]["areas"][-1]["id"]
    for user, name, start, end in ((anna, "Einlass", "10:00", "14:00"), (ben, "Bar", "12:00", "16:00")):
        view = await ok(await flow.post(f"{base}/shifts", json={"version": version, "user_id": user["id"], "area_id": areas[name],
                                                               "kind": "duty", "event_day": day, "start": start, "end": end}))
        version = view["roster"]["version"]
    return day


async def people(flow):
    board = await flow.add_user(role="club_admin", name="vorstand")
    anna = await flow.add_user(role="player", name="anna")
    ben = await flow.add_user(role="player", name="ben")
    return board, anna, ben


@pytest.mark.asyncio
async def test_gaps_in_the_plan_reach_every_account_once_a_day(flow):
    board, anna, ben = await people(flow)
    cleo = await flow.add_user(role="player", name="cleo")      # Community, nicht eingeteilt
    leise = await flow.add_user(role="player", name="leise")
    await flow.db.users.update_one({"id": leise["id"]}, {"$set": {"notification_preferences": {
        "in_app:helper_shifts": False, "push:helper_shifts": False, "discord:helper_shifts": False}}})
    banned = await flow.add_user(role="player", name="gesperrt")
    await flow.db.users.update_one({"id": banned["id"]}, {"$set": {"is_banned": True}})
    event = await make_event(flow)
    day = await plan(flow, event, board, anna, ben)
    await make_event(flow, name="Entwurf-Fest", status="draft")

    flow.act_as(anna)
    assert (await flow.get("/api/membership/helper-calls")).status_code == 403, "nur der Vorstand ruft"

    flow.act_as(board)
    view = await ok(await flow.get("/api/membership/helper-calls"))
    assert view["available"] is True, "ohne Vereinsmodul stehen die Pläne trotzdem da"
    assert [row["label"] for row in view["events"]] == ["Frühlingsfest"], "kein Entwurf"
    row = view["events"][0]
    assert row["id"] == event["id"] and row["source"] == "plan" and row["url"] == f"/events/{event['slug']}"
    assert [(s["label"], s["start"], s["end"], s["free"]) for s in row["open_shifts"]] == [
        ("Einlass", "10:00", "14:00", 1), ("Kassa", "12:00", "13:00", 1)], "nur unter der Mindestbesetzung, nicht „Unter Wunsch“"
    assert row["open_places"] == 2 and row["can_call"] is True
    weekday = helper_calls.shift_line({"day": day})
    assert row["text"] == f"Es fehlen noch 2 Helfer: {weekday} 10–14 Uhr Einlass, {weekday} 12–13 Uhr Kassa."

    sent = await ok(await flow.post(f"/api/membership/helper-calls/{event['id']}"))
    assert sent["recipients"] == 4, "Anna, Ben, Cleo und die Leise - nie der Vorstand selbst, nie Gesperrte"
    notes = await flow.db.notifications.find({"kind": "helper_call"}, {"_id": 0}).to_list(20)
    assert sorted(n["user_id"] for n in notes) == sorted([anna["id"], ben["id"], cleo["id"]]), "wer das Thema ausschaltet, bekommt nichts"
    assert {n["url"] for n in notes} == {f"/events/{event['slug']}"}
    assert notes[0]["title"] == "Helfer gesucht: Frühlingsfest" and "Melde dich bei der Leitung." in notes[0]["body"]
    stored = await flow.db.helper_calls.find_one({"event_id": event["id"]}, {"_id": 0})
    assert stored["source"] == "plan" and stored["recipients"] == 4 and stored["open_places"] == 2

    again = await flow.post(f"/api/membership/helper-calls/{event['id']}")
    assert again.status_code == 429 and "heute schon" in again.json()["detail"]
    assert (await ok(await flow.get("/api/membership/helper-calls")))["events"][0]["called_today"] is True
    assert (await flow.post("/api/membership/helper-calls/gibt-es-nicht")).status_code == 404
    assert (await flow.post("/api/membership/helper-calls/42")).status_code == 409, "eine Zahl fragt das Vereinsmodul - hier nicht verbunden"


@pytest.mark.asyncio
async def test_members_only_event_calls_only_members_and_a_full_plan_needs_no_call(flow):
    board, anna, ben = await people(flow)
    await flow.db.memberships.insert_one({"user_id": anna["id"], "member_status": "active"})
    event = await make_event(flow, visibility="members")
    await plan(flow, event, board, anna, ben)
    flow.act_as(board)
    sent = await ok(await flow.post(f"/api/membership/helper-calls/{event['id']}"))
    assert sent["recipients"] == 1, "nur, wer das Event sehen darf"
    assert [n["user_id"] for n in await flow.db.notifications.find({"kind": "helper_call"}, {"_id": 0}).to_list(10)] == [anna["id"]]

    full = await make_event(flow, name="Voll-Fest")
    base = f"/api/admin/events/{full['id']}/duty"
    day = duty_time.event_days(full)[0]["date"]
    view = await ok(await flow.post(f"{base}/areas", json={"version": 0, "name": "Technik",
                                                          "staffing": [{"event_day": day, "start": "10:00", "end": "12:00", "min": 1}]}))
    await ok(await flow.post(f"{base}/shifts", json={"version": view["roster"]["version"], "user_id": ben["id"],
                                                    "area_id": view["roster"]["areas"][0]["id"], "kind": "duty", "event_day": day,
                                                    "start": "10:00", "end": "12:00"}))
    row = next(r for r in (await ok(await flow.get("/api/membership/helper-calls")))["events"] if r["id"] == full["id"])
    assert row["open_shifts"] == [] and row["can_call"] is False
    nope = await flow.post(f"/api/membership/helper-calls/{full['id']}")
    assert nope.status_code == 409 and "besetzt" in nope.json()["detail"]


@pytest.mark.asyncio
async def test_cancelled_events_and_gaps_in_the_past_are_not_offered(flow):
    board, anna, ben = await people(flow)
    event = await make_event(flow)
    await plan(flow, event, board, anna, ben)
    roster = await flow.db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0})
    shifts = await flow.db.duty_shifts.find({"roster_id": roster["id"]}, {"_id": 0}).to_list(20)
    day = datetime.fromisoformat(duty_time.event_days(event)[0]["date"])
    # 13:30 in Wien: die Lücke der Kassa (12–13) ist vorbei, die am Einlass (10–14) noch offen.
    gaps = helper_calls.plan_gaps(event, roster, shifts, day.replace(hour=13, minute=30, tzinfo=VIENNA))
    assert [(gap["label"], gap["free"]) for gap in gaps] == [("Einlass", 1)]
    assert helper_calls.plan_gaps(event, roster, shifts, day.replace(hour=14, minute=0, tzinfo=VIENNA)) == [], "um 14 ist alles vorbei"

    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"status": "cancelled"}})
    flow.act_as(board)
    view = await ok(await flow.get("/api/membership/helper-calls"))
    assert view["available"] is False and view["events"] == [], "abgesagt ruft nie - und ohne Vereinsmodul bleibt nichts"


@pytest.mark.asyncio
async def test_club_shifts_and_plans_stand_side_by_side(flow, monkeypatch):
    fake = FakeDolibarr()
    monkeypatch.setattr(dolibarr_client, "_transport", fake.transport())
    monkeypatch.setattr(dolibarr_client, "RETRY_PAUSES", (0, 0))
    dolibarr_identity.reset_cache()
    await club.connect(flow)
    fake.add_event(5, label="Herbst-LAN", day=(now_utc() + timedelta(days=3)).date().isoformat(), shifts=[
        {"id": 51, "label": "Einlass", "day": (now_utc() + timedelta(days=3)).date().isoformat(), "start": "09:00", "end": "13:00", "capacity": 1}])
    board = await club.bound_member(flow, fake, "vorstand", 10, role="club_admin")
    anna = await flow.add_user(role="player", name="anna")
    ben = await flow.add_user(role="player", name="ben")
    event = await make_event(flow)
    await plan(flow, event, board, anna, ben)
    flow.act_as(board)
    view = await ok(await flow.get("/api/membership/helper-calls"))
    assert [(row["id"], row.get("source")) for row in view["events"]] == [(5, None), (event["id"], "plan")]
    sent = await ok(await flow.post("/api/membership/helper-calls/5"))
    assert sent["recipients"] == 0, "das Vereinsmodul ruft weiter nur Mitglieder - hier gibt es außer dem Vorstand keine"
    assert (await flow.db.helper_calls.find_one({"event_id": 5}, {"_id": 0}))["source"] == "club"
