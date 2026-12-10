"""Dienstplan (#2635, Stufe 4, Teil 5): TV „Wer ist gerade wo“ - nur mit Schalter am Dienstplan und Anzeige-Schlüssel des Events,
nur der veröffentlichte Stand, nie Telefon, Aufgaben oder Konten. Namen sind erfunden.

Das Event liegt morgen; die Blöcke 12:00–16:00 Wiener Zeit. Was die Tafel zu einer Uhrzeit zeigt, prüft ``duty_tv.tv_view`` mit
fester Uhr; Schalter, Schlüssel und Antwort prüft der Weg ``/api/events/{event}/display/dienst``.
"""

import json
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402
from services import duty_time, duty_tv  # noqa: E402
from services.duty_time import VIENNA  # noqa: E402

PHONE = "+43 660 1234567"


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


async def make_event(flow, **fields) -> dict:
    start = (now_utc() + timedelta(days=1)).replace(
        hour=6, minute=0, second=0, microsecond=0
    )
    event = {
        "id": new_id(),
        "slug": f"herbstfest-{new_id()[:6]}",
        "name": "Herbstfest",
        "status": "scheduled",
        "visibility": "public",
        "start_date": start.isoformat(),
        "end_date": (start + timedelta(hours=16)).isoformat(),
        **fields,
    }
    await flow.db.events.insert_one(dict(event))
    return event


def base(event: dict) -> str:
    return f"/api/admin/events/{event['id']}/duty"


async def ok(response, status: int = 200) -> dict:
    assert response.status_code == status, response.text
    return response.json()


async def plan(
    flow, event: dict, lead: dict, contact: dict, anna: dict, ben: dict, cleo: dict
) -> dict:
    """Bar: Anna und Ben 12:00–16:00, Anna 14:00–14:30 Pause. Kassa: Cleo 15:00–18:00. Ansprechperson der Bar mit Telefon."""
    flow.act_as(lead)
    view = await ok(
        await flow.post(
            f"{base(event)}/areas",
            json={
                "version": 0,
                "name": "Bar",
                "place": "Foyer links",
                "tasks": ["Kühlschrank auffüllen"],
                "contact_user_id": contact["id"],
                "contact_phone": PHONE,
            },
        )
    )
    bar = view["roster"]["areas"][0]["id"]
    view = await ok(
        await flow.post(
            f"{base(event)}/areas",
            json={"version": view["roster"]["version"], "name": "Kassa"},
        )
    )
    kassa = view["roster"]["areas"][1]["id"]
    day = duty_time.event_days(event)[0]["date"]
    rows = [
        (anna, bar, "duty", "12:00", "16:00"),
        (ben, bar, "duty", "12:00", "16:00"),
        (anna, bar, "break", "14:00", "14:30"),
        (cleo, kassa, "duty", "15:00", "18:00"),
    ]
    for user, area_id, kind, start, end in rows:
        view = await ok(
            await flow.post(
                f"{base(event)}/shifts",
                json={
                    "version": view["roster"]["version"],
                    "user_id": user["id"],
                    "area_id": area_id,
                    "kind": kind,
                    "event_day": day,
                    "start": start,
                    "end": end,
                },
            )
        )
    return await ok(
        await flow.post(
            f"{base(event)}/publish", json={"version": view["roster"]["version"]}
        )
    )


def at(event: dict, clock: str) -> datetime:
    day = datetime.fromisoformat(duty_time.event_days(event)[0]["date"])
    hour, minute = map(int, clock.split(":"))
    return day.replace(hour=hour, minute=minute, tzinfo=VIENNA)


def area(view: dict, name: str) -> dict:
    return next(row for row in view["areas"] if row["name"] == name)


async def event_key(flow, event: dict) -> str:
    return (
        await ok(
            await flow.post(
                "/api/tv/keys", json={"event_id": event["id"], "label": "Beamer Foyer"}
            )
        )
    )["token"]


async def tafel(flow, event: dict, key: str | None):
    return await flow.get(
        f"/api/events/{event['slug']}/display/dienst",
        params={"key": key} if key is not None else None,
    )


@pytest.mark.asyncio
async def test_switch_only_after_publish_with_version_and_audit(flow):
    lead = await person(flow, "Leitung", areas=["club"])
    anna, ben, cleo, dora = [
        await person(flow, name)
        for name in ("Anna Beispiel", "Ben Muster", "Cleo Probe", "Dora Kontakt")
    ]
    event = await make_event(flow)
    flow.act_as(lead)
    await ok(
        await flow.post(f"{base(event)}/areas", json={"version": 0, "name": "Bar"})
    )
    early = await flow.put(f"{base(event)}/tv", json={"version": 1, "enabled": True})
    assert early.status_code == 409 and "veröffentlicht" in early.json()["detail"]

    await flow.db.duty_rosters.delete_many({"event_id": event["id"]})
    view = await plan(flow, event, lead, dora, anna, ben, cleo)
    assert view["roster"]["tv_enabled"] is False
    stale = await flow.put(
        f"{base(event)}/tv",
        json={"version": view["roster"]["version"] - 1, "enabled": True},
    )
    assert stale.status_code == 409
    view = await ok(
        await flow.put(
            f"{base(event)}/tv",
            json={"version": view["roster"]["version"], "enabled": True},
        )
    )
    assert view["roster"]["tv_enabled"] is True
    # Der Schalter ist keine Änderung am Plan: nichts geht an die Helfer hinaus.
    assert view["pending"]["has_changes"] is False and view["pending"]["count"] == 0
    audit = await flow.db.audit_logs.find_one({"action": "duty.tv.update"}, {"_id": 0})
    assert audit is not None

    # Nur Turnierleitung bzw. Vereinsverwaltung schaltet.
    flow.act_as(anna)
    denied = await flow.put(
        f"{base(event)}/tv",
        json={"version": view["roster"]["version"], "enabled": False},
    )
    assert denied.status_code in (401, 403)


@pytest.mark.asyncio
async def test_board_shows_now_break_and_next_from_the_published_plan_only(flow):
    lead = await person(flow, "Leitung", areas=["club"])
    anna, ben, cleo, dora = [
        await person(flow, name)
        for name in ("Anna Beispiel", "Ben Muster", "Cleo Probe", "Dora Kontakt")
    ]
    event = await make_event(flow)
    view = await plan(flow, event, lead, dora, anna, ben, cleo)
    view = await ok(
        await flow.put(
            f"{base(event)}/tv",
            json={"version": view["roster"]["version"], "enabled": True},
        )
    )

    # 13:00: Anna und Ben an der Bar, Cleo kommt um 15:00 (in zwei Stunden).
    board = await duty_tv.tv_view(flow.db, event, now=at(event, "13:00"))
    bar = area(board, "Bar")
    assert [row["name"] for row in bar["now"]] == [
        "Anna Beispiel",
        "Ben Muster",
    ] and bar["now"][0]["end"] == "16:00"
    assert (
        bar["breaks"] == []
        and bar["place"] == "Foyer links"
        and bar["contact_name"] == "Dora Kontakt"
    )
    assert area(board, "Kassa")["next"] == [{"name": "Cleo Probe", "start": "15:00"}]
    # Die nächste Änderung ist Annas Pause um 14:00 - der TV lädt dann sofort nach.
    assert (
        board["next_change_at"]
        == at(event, "14:00").astimezone(timezone.utc).isoformat()
    )

    # 14:10: Anna hat Pause bis 14:30 - sie steht dort und nicht im Dienst.
    board = await duty_tv.tv_view(flow.db, event, now=at(event, "14:10"))
    bar = area(board, "Bar")
    assert [row["name"] for row in bar["now"]] == ["Ben Muster"]
    assert bar["breaks"] == [{"name": "Anna Beispiel", "end": "14:30"}]

    # 11:00: noch niemand im Dienst; Cleo liegt mehr als drei Stunden voraus.
    board = await duty_tv.tv_view(flow.db, event, now=at(event, "11:00"))
    assert [row["name"] for row in area(board, "Bar")["next"]] == [
        "Anna Beispiel",
        "Ben Muster",
    ]
    assert area(board, "Kassa")["next"] == [] and area(board, "Bar")["now"] == []

    # Eine Änderung im Entwurf (Ben weg, neue Person) zeigt die Tafel erst nach dem Veröffentlichen.
    flow.act_as(lead)
    ben_block = next(s for s in view["shifts"] if s["user_id"] == ben["id"])
    view = await ok(
        await flow.delete(
            f"{base(event)}/shifts/{ben_block['id']}",
            params={"version": view["roster"]["version"]},
        )
    )
    board = await duty_tv.tv_view(flow.db, event, now=at(event, "13:00"))
    assert [row["name"] for row in area(board, "Bar")["now"]] == [
        "Anna Beispiel",
        "Ben Muster",
    ]
    await ok(
        await flow.post(
            f"{base(event)}/publish", json={"version": view["roster"]["version"]}
        )
    )
    board = await duty_tv.tv_view(flow.db, event, now=at(event, "13:00"))
    assert [row["name"] for row in area(board, "Bar")["now"]] == ["Anna Beispiel"]

    # Abgesagt: keine Namen mehr.
    await flow.db.events.update_one(
        {"id": event["id"]}, {"$set": {"status": "cancelled"}}
    )
    board = await duty_tv.tv_view(
        flow.db, {**event, "status": "cancelled"}, now=at(event, "13:00")
    )
    assert board["cancelled"] is True and all(
        not (row["now"] or row["breaks"] or row["next"]) for row in board["areas"]
    )


@pytest.mark.asyncio
async def test_display_needs_the_event_key_and_the_switch_and_never_shows_phone_or_accounts(
    flow,
):
    lead = await person(flow, "Leitung", areas=["club"])
    staff = await flow.add_user(role="tournament_admin", name="Turnierleitung")
    anna, ben, cleo, dora = [
        await person(flow, name)
        for name in ("Anna Beispiel", "Ben Muster", "Cleo Probe", "Dora Kontakt")
    ]
    event = await make_event(flow)
    other = await make_event(flow, name="Anderes Event")
    view = await plan(flow, event, lead, dora, anna, ben, cleo)
    flow.act_as(staff)
    key = await event_key(flow, event)
    other_key = await event_key(flow, other)

    flow.act_as(None)
    for wrong in (None, "", "falsch", other_key):
        response = await tafel(flow, event, wrong)
        assert response.status_code == 403, wrong
    # Schlüssel stimmt, Schalter aus: ein Satz für den Bildschirm.
    off = await tafel(flow, event, key)
    assert off.status_code == 404 and off.json()["detail"] == duty_tv.TV_OFF

    flow.act_as(lead)
    await ok(
        await flow.put(
            f"{base(event)}/tv",
            json={"version": view["roster"]["version"], "enabled": True},
        )
    )
    flow.act_as(None)
    board = await ok(await tafel(flow, event, key))
    assert board["event"]["name"] == "Herbstfest" and {
        row["name"] for row in board["areas"]
    } == {"Bar", "Kassa"}
    text = json.dumps(board, ensure_ascii=False)
    for secret in (
        PHONE,
        "Kühlschrank",
        anna["id"],
        ben["id"],
        dora["id"],
        "user_id",
        "contact_phone",
        "tasks",
        "done_state",
    ):
        assert secret not in text, secret

    # Ein vereinsinternes Event bekommt keinen TV - wie die anderen Tafeln.
    await flow.db.events.update_one(
        {"id": event["id"]}, {"$set": {"visibility": "internal"}}
    )
    assert (await tafel(flow, event, key)).status_code == 403


def _block(user_id: str, start: datetime, hours: int = 2) -> dict:
    return {
        "id": new_id(),
        "published": {
            "user_id": user_id,
            "area_id": "a-bar",
            "kind": "duty",
            "start_at": start.isoformat(),
            "end_at": (start + timedelta(hours=hours)).isoformat(),
        },
    }


def test_next_lists_everyone_in_the_window_so_the_board_can_count_the_rest():
    # TAB-353: Die Tafel zeigt höchstens vier Namen und den Rest als „+ N weitere“ - dafür braucht sie alle, sonst fehlen
    # Leute ohne Hinweis.
    now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
    rows = [_block(f"u{index}", now + timedelta(hours=1)) for index in range(8)]
    names = {f"u{index}": f"Helfer {index}" for index in range(8)}
    roster = {"published_areas": [{"id": "a-bar", "name": "Bar"}]}
    board = duty_tv.build({"id": "e-1"}, roster, rows, names, {}, now)
    assert len(board["areas"][0]["next"]) == 8


def test_cancelled_board_shows_no_contact_either():
    now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
    roster = {
        "published_areas": [{"id": "a-bar", "name": "Bar", "contact_user_id": "u1"}]
    }
    rows = [_block("u1", now - timedelta(hours=1))]
    names = {"u1": "Dora Kontakt"}
    live = duty_tv.build({"id": "e-1"}, roster, rows, names, {}, now)
    assert live["areas"][0]["contact_name"] == "Dora Kontakt"
    board = duty_tv.build(
        {"id": "e-1", "status": "cancelled"}, roster, rows, names, {}, now
    )
    assert board["areas"][0]["contact_name"] is None
    assert "Dora Kontakt" not in json.dumps(board, ensure_ascii=False)
