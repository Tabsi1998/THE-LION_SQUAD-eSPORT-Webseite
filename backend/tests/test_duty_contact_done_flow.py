"""Dienstplan (#2635, Stufe 4, Teil 3): Die Ansprechperson eines Bereichs sieht und erfasst „geleistet“ für die begonnenen Dienste dort -
nie in fremden Bereichen, nie die eigenen; alle anderen bekommen 404. „Mein Dienst“ verlinkt die Seite. Namen sind erfunden.

Das Event lag gestern; alle Blöcke 12:00–16:00 Wiener Zeit sind vorbei."""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402
from services import duty_time  # noqa: E402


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
    user["areas"] = list(areas)
    return user


async def make_event(flow, *, days_ahead: int = -1) -> dict:
    start = (now_utc() + timedelta(days=days_ahead)).replace(hour=6, minute=0, second=0, microsecond=0)
    event = {"id": new_id(), "slug": f"herbstfest-{new_id()[:6]}", "name": "Herbstfest", "status": "scheduled", "visibility": "public",
             "start_date": start.isoformat(), "end_date": (start + timedelta(hours=16)).isoformat()}
    await flow.db.events.insert_one(dict(event))
    return event


def base(event: dict) -> str:
    return f"/api/admin/events/{event['id']}/duty"


def contact_url(event: dict) -> str:
    return f"/api/events/{event['id']}/dienst/geleistet"


async def ok(response, status: int = 200) -> dict:
    assert response.status_code == status, response.text
    return response.json()


async def scene(flow, *, publish: bool = True) -> dict:
    """Bar mit Cleo als Ansprechperson (Anna und Cleo selbst eingeteilt), Kassa ohne (Ben)."""
    lead = await person(flow, "Leitung", areas=["club"])
    anna, ben, cleo = await person(flow, "Anna Beispiel"), await person(flow, "Ben Muster"), await person(flow, "Cleo Rot")
    event = await make_event(flow)
    flow.act_as(lead)
    view = await ok(await flow.post(f"{base(event)}/areas", json={"version": 0, "name": "Bar", "contact_user_id": cleo["id"]}))
    view = await ok(await flow.post(f"{base(event)}/areas", json={"version": view["roster"]["version"], "name": "Kassa"}))
    bar, kassa = (next(a["id"] for a in view["roster"]["areas"] if a["name"] == name) for name in ("Bar", "Kassa"))
    day = duty_time.event_days(event)[0]["date"]
    for helper, area in ((anna, bar), (cleo, bar), (ben, kassa)):
        view = await ok(await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": helper["id"],
                                                                       "area_id": area, "event_day": day, "start": "12:00", "end": "16:00"}))
    if publish:
        view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    ids = {shift["user_id"]: shift["id"] for shift in view["shifts"]}
    return {"lead": lead, "anna": anna, "ben": ben, "cleo": cleo, "event": event, "ids": ids, "bar": bar}


@pytest.mark.asyncio
async def test_contact_sees_and_marks_only_others_in_own_area(flow):
    s = await scene(flow)
    event, cleo = s["event"], s["cleo"]
    flow.act_as(cleo)
    view = await ok(await flow.get(contact_url(event)))
    assert [row["name"] for row in view["shifts"]] == ["Anna Beispiel"]
    assert view["shifts"][0]["can_mark"] is True and view["shifts"][0]["planned_minutes"] == 240
    assert [area["name"] for area in view["roster"]["areas"]] == ["Bar"]
    assert "contact_phone" not in str(view) and view["done"]["open"] == 1

    view = await ok(await flow.post(contact_url(event), json={"rows": [{"shift_id": s["ids"][s["anna"]["id"]], "state": "done",
                                                                       "minutes": 210}]}))
    assert view["marked"] == 1 and view["shifts"][0]["done_state"] == "done" and view["done"]["minutes"] == 210
    stored = await flow.db.duty_shifts.find_one({"id": s["ids"][s["anna"]["id"]]}, {"_id": 0})
    assert stored["done_by"] == cleo["id"]
    log = await flow.db.audit_logs.find_one({"action": "duty.shift.done"}, {"_id": 0})
    assert log["data"]["as_contact"] is True and set(log["data"]) == {"shift_ids", "states", "as_contact"}

    # Fremder Bereich wie unbekannt, der eigene Dienst bleibt bei der Leitung - und nichts wird halb gespeichert.
    response = await flow.post(contact_url(event), json={"rows": [{"shift_id": s["ids"][s["ben"]["id"]], "state": "done"}]})
    assert response.status_code == 404
    response = await flow.post(contact_url(event), json={"rows": [{"shift_id": s["ids"][s["anna"]["id"]], "state": None},
                                                                  {"shift_id": s["ids"][cleo["id"]], "state": "done"}]})
    assert response.status_code == 403 and "Leitung" in response.json()["detail"]
    assert (await flow.db.duty_shifts.find_one({"id": s["ids"][s["anna"]["id"]]}, {"_id": 0}))["done_state"] == "done"
    assert (await flow.db.duty_shifts.find_one({"id": s["ids"][cleo["id"]]}, {"_id": 0})).get("done_state") is None


@pytest.mark.asyncio
async def test_others_get_404_and_my_duty_links_only_the_contact(flow):
    s = await scene(flow)
    event = s["event"]
    for who in (s["anna"], s["ben"]):
        flow.act_as(who)
        await ok(await flow.get(contact_url(event)), 404)
        await ok(await flow.post(contact_url(event), json={"rows": [{"shift_id": s["ids"][s["anna"]["id"]], "state": "done"}]}), 404)
        assert (await ok(await flow.get(f"/api/events/{event['id']}/dienst")))["contact_done_url"] is None
    flow.act_as(None)
    assert (await flow.get(contact_url(event))).status_code == 404
    assert (await flow.post(contact_url(event), json={"rows": [{"shift_id": "x", "state": "done"}]})).status_code in (401, 403)
    flow.act_as(s["cleo"])
    mine = await ok(await flow.get(f"/api/events/{event['id']}/dienst"))
    assert mine["contact_done_url"] == f"/events/{event['slug']}/dienst/geleistet"


@pytest.mark.asyncio
async def test_unpublished_plan_or_removed_contact_is_404(flow):
    s = await scene(flow, publish=False)
    flow.act_as(s["cleo"])
    await ok(await flow.get(contact_url(s["event"])), 404)

    t = await scene(flow)
    flow.act_as(t["lead"])
    view = await ok(await flow.get(base(t["event"])))
    await ok(await flow.patch(f"{base(t['event'])}/areas/{t['bar']}", json={"version": view["roster"]["version"], "contact_user_id": None}))
    flow.act_as(t["cleo"])
    await ok(await flow.get(contact_url(t["event"])), 404)
    await ok(await flow.post(contact_url(t["event"]), json={"rows": [{"shift_id": t["ids"][t["anna"]["id"]], "state": "done"}]}), 404)


# ---------------------------------------------------------------- Nur der veröffentlichte Stand (QA TAB-314)

async def add_shift(flow, s: dict, helper: dict, start: str = "12:00", end: str = "16:00") -> str:
    flow.act_as(s["lead"])
    view = await ok(await flow.get(base(s["event"])))
    day = duty_time.event_days(s["event"])[0]["date"]
    view = await ok(await flow.post(f"{base(s['event'])}/shifts", json={"version": view["roster"]["version"], "user_id": helper["id"],
                                                                       "area_id": s["bar"], "event_day": day, "start": start, "end": end}))
    return next(shift["id"] for shift in view["shifts"] if shift["user_id"] == helper["id"])


@pytest.mark.asyncio
async def test_unpublished_new_shift_is_neither_shown_nor_markable(flow):
    s = await scene(flow)
    dora = await person(flow, "Dora Neu")
    new = await add_shift(flow, s, dora)
    flow.act_as(s["cleo"])
    view = await ok(await flow.get(contact_url(s["event"])))
    assert [row["name"] for row in view["shifts"]] == ["Anna Beispiel"] and "Dora" not in str(view)
    await ok(await flow.post(contact_url(s["event"]), json={"rows": [{"shift_id": new, "state": "done"}]}), 404)
    assert (await flow.db.duty_shifts.find_one({"id": new}, {"_id": 0})).get("done_state") is None


@pytest.mark.asyncio
async def test_pending_change_hides_the_shift_until_published(flow):
    s = await scene(flow)
    dora = await person(flow, "Dora Neu")
    anna_shift = s["ids"][s["anna"]["id"]]
    flow.act_as(s["lead"])
    view = await ok(await flow.get(base(s["event"])))
    await ok(await flow.patch(f"{base(s['event'])}/shifts/{anna_shift}", json={"version": view["roster"]["version"], "user_id": dora["id"],
                                                                              "start": "13:00", "end": "15:00"}))
    flow.act_as(s["cleo"])
    view = await ok(await flow.get(contact_url(s["event"])))
    assert view["shifts"] == [] and "Dora" not in str(view) and view["done"]["open"] == 0
    await ok(await flow.post(contact_url(s["event"]), json={"rows": [{"shift_id": anna_shift, "state": "done"}]}), 404)

    # Nach dem Veröffentlichen gilt der neue Stand.
    flow.act_as(s["lead"])
    view = await ok(await flow.get(base(s["event"])))
    await ok(await flow.post(f"{base(s['event'])}/publish", json={"version": view["roster"]["version"]}))
    flow.act_as(s["cleo"])
    view = await ok(await flow.get(contact_url(s["event"])))
    assert [(row["name"], row["minutes"]) for row in view["shifts"]] == [("Dora Neu", 120)]


@pytest.mark.asyncio
async def test_contact_changed_in_draft_needs_publishing(flow):
    s = await scene(flow)
    dora = await person(flow, "Dora Neu")
    flow.act_as(s["lead"])
    view = await ok(await flow.get(base(s["event"])))
    await ok(await flow.patch(f"{base(s['event'])}/areas/{s['bar']}", json={"version": view["roster"]["version"], "contact_user_id": dora["id"]}))
    # Die neue erst nach dem Veröffentlichen, die bisherige ist sofort ausgetragen.
    for who in (dora, s["cleo"]):
        flow.act_as(who)
        await ok(await flow.get(contact_url(s["event"])), 404)
        await ok(await flow.post(contact_url(s["event"]), json={"rows": [{"shift_id": s["ids"][s["anna"]["id"]], "state": "done"}]}), 404)
    flow.act_as(s["lead"])
    view = await ok(await flow.get(base(s["event"])))
    await ok(await flow.post(f"{base(s['event'])}/publish", json={"version": view["roster"]["version"]}))
    flow.act_as(dora)
    view = await ok(await flow.get(contact_url(s["event"])))
    assert sorted(row["name"] for row in view["shifts"]) == ["Anna Beispiel", "Cleo Rot"]


@pytest.mark.asyncio
async def test_contact_without_own_duty_finds_the_page(flow):
    s = await scene(flow)
    dora = await person(flow, "Dora Neu")
    flow.act_as(s["lead"])
    view = await ok(await flow.get(base(s["event"])))
    view = await ok(await flow.patch(f"{base(s['event'])}/areas/{s['bar']}", json={"version": view["roster"]["version"],
                                                                                  "contact_user_id": dora["id"]}))
    await ok(await flow.post(f"{base(s['event'])}/publish", json={"version": view["roster"]["version"]}))
    flow.act_as(dora)
    view = await ok(await flow.get(contact_url(s["event"])))
    assert view["own_duty"] is False
    me = await ok(await flow.get("/api/auth/me"))
    assert me["has_duty_roster"] is True
    duty = await ok(await flow.get("/api/users/me/duty"))
    assert duty["rosters"] == []
    assert [(row["title"], row["url"]) for row in duty["contact_rosters"]] == [("Herbstfest", f"/events/{s['event']['slug']}/dienst/geleistet")]

    # Wer selbst Dienst hat, findet „Mein Dienst“ auf der Seite; ausgetragen verschwindet die Zeile.
    flow.act_as(s["anna"])
    assert (await ok(await flow.get("/api/users/me/duty")))["contact_rosters"] == []
    flow.act_as(s["lead"])
    view = await ok(await flow.get(base(s["event"])))
    await ok(await flow.patch(f"{base(s['event'])}/areas/{s['bar']}", json={"version": view["roster"]["version"], "contact_user_id": s["cleo"]["id"]}))
    view = await ok(await flow.get(base(s["event"])))
    await ok(await flow.post(f"{base(s['event'])}/publish", json={"version": view["roster"]["version"]}))
    flow.act_as(s["cleo"])
    assert (await ok(await flow.get(contact_url(s["event"]))))["own_duty"] is True
    flow.act_as(dora)
    assert (await ok(await flow.get("/api/users/me/duty")))["contact_rosters"] == []
    assert (await ok(await flow.get("/api/auth/me")))["has_duty_roster"] is False


@pytest.mark.asyncio
async def test_contact_row_stays_while_something_is_open(flow):
    from services import duty_roster

    s = await scene(flow)
    cleo, now = s["cleo"], now_utc()
    rows = await duty_roster.my_contact_rows(flow.db, cleo, now)
    assert [(row["open"], row["areas"]) for row in rows] == [(1, ["Bar"])]
    assert await duty_roster.my_contact_rows(flow.db, cleo, now + timedelta(days=duty_roster.CONTACT_OPEN_DAYS + 1)) == []
    flow.act_as(cleo)
    await ok(await flow.post(contact_url(s["event"]), json={"rows": [{"shift_id": s["ids"][s["anna"]["id"]], "state": "done"}]}))
    # Alles erfasst: nur noch bis kurz nach dem letzten Dienst.
    assert await duty_roster.my_contact_rows(flow.db, cleo, now + timedelta(days=1)) == []
