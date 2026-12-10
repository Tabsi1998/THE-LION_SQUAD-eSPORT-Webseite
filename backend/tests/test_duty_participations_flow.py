"""Dienstplan (#2635, Stufe 4, Teil 2): Geleistete Dienste gehen als Helferdienst (``shift``) mit Stunden in die Mitgliederakte -
eine Meldung je Mitglied, Event und Tag, erst nach dem Tag, nur mit bestätigter Zuordnung. Geänderte Minuten ersetzen die Meldung,
zurückgesetzt oder „nicht erschienen“ nimmt sie zurück, ein gelöschtes Konto nimmt nichts aus der Akte. Namen sind erfunden; die Uhr
steht fest (heute ist der 25.09.2026)."""
import pathlib
import sys
from datetime import date

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dolibarr_fake import API_KEY, BASE_URL, FakeDolibarr, member  # noqa: E402
from flow_harness import make_flow, new_id  # noqa: E402
from services import dolibarr_client, dolibarr_identity, dolibarr_participations, duty_roster  # noqa: E402
from services.secret_store import encrypt_secret  # noqa: E402

TODAY = date(2026, 9, 25)


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


@pytest.fixture
def fake(monkeypatch):
    instance = FakeDolibarr()
    monkeypatch.setattr(dolibarr_client, "_transport", instance.transport())
    monkeypatch.setattr(dolibarr_client, "RETRY_PAUSES", (0, 0))
    monkeypatch.setattr(dolibarr_participations, "current_day", lambda: TODAY)
    dolibarr_identity.reset_cache()
    return instance


async def connect(flow):
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {
        "id": "dolibarr", "mode": "live", "environment": "production", "base_url": BASE_URL, "api_key": encrypt_secret(API_KEY),
        "instance": "verein", "entity": 1, "participations_enabled": True, "participations_since": "2026-09-01",
    }}, upsert=True)
    await flow.db.settings.update_one({"id": "dolibarr_sync_state"}, {"$set": {"id": "dolibarr_sync_state", "module_version": "1.9.0"}},
                                      upsert=True)


async def person(flow, name: str, member_id: int | None) -> dict:
    user = await flow.add_user(role="player", name=name)
    if member_id:
        await flow.db.dolibarr_links.insert_one({"id": f"l-{name}", "user_id": user["id"], "instance": "verein:1",
                                                 "member_key": f"verein:1:{member_id}", "member_id": member_id,
                                                 "member_ref": str(member_id), "status": "verified"})
    return user


async def block(flow, user: dict, day: str, start: str, end: str, *, state: str | None = "done", minutes: int | None = None,
                kind: str = "duty", event_id: str = "ev-messe") -> str:
    """Ein veröffentlichter Block (UTC-Zeiten); ``minutes`` ohne Angabe: die Dauer."""
    start_at, end_at = f"{day}T{start}:00+00:00", f"{day}T{end}:00+00:00"
    length = (int(end[:2]) * 60 + int(end[3:])) - (int(start[:2]) * 60 + int(start[3:]))
    values = {"user_id": user["id"], "area_id": "a-bar", "kind": kind, "event_day": day, "start_at": start_at, "end_at": end_at}
    doc = {"id": new_id(), "event_id": event_id, "roster_id": f"r-{event_id}", **values, "published": dict(values), "removed": False,
           "done_state": state if kind == "duty" else None,
           "done_minutes": (0 if state == "no_show" else (length if minutes is None else minutes)) if state and kind == "duty" else None}
    await flow.db.duty_shifts.insert_one(dict(doc))
    return doc["id"]


async def scene(flow, fake) -> dict:
    """Frühjahrsmesse am 23. und 24.09. (heute ist der 25.): Paula zwei Dienste am 23. (4 Std. + 2 Std. 30 Min.), einer am 24.;
    Carl am 23. nicht erschienen; Bob ohne Zuordnung; am 25. (heute) läuft noch ein Dienst von Paula."""
    await connect(flow)
    fake.add(member(12, firstname="Paula"))
    fake.add(member(13, firstname="Carl"))
    paula, carl, bob = await person(flow, "paula", 12), await person(flow, "carl", 13), await person(flow, "bob", None)
    await flow.db.events.insert_one({"id": "ev-messe", "slug": "messe", "name": "Frühjahrsmesse", "status": "completed",
                                     "start_date": "2026-09-23T07:00:00+00:00", "end_date": "2026-09-25T18:00:00+00:00"})
    ids = {
        "p23a": await block(flow, paula, "2026-09-23", "08:00", "12:00"),
        "p23b": await block(flow, paula, "2026-09-23", "13:00", "15:30"),
        "p23pause": await block(flow, paula, "2026-09-23", "10:00", "10:30", kind="break"),
        "p24": await block(flow, paula, "2026-09-24", "08:00", "11:00", minutes=150),
        "p25": await block(flow, paula, "2026-09-25", "08:00", "11:00"),
        "c23": await block(flow, carl, "2026-09-23", "08:00", "12:00", state="no_show"),
        "b23": await block(flow, bob, "2026-09-23", "08:00", "12:00"),
    }
    return {"paula": paula, "carl": carl, "bob": bob, "ids": ids}


def filed(fake, member_id: int) -> dict:
    return {row["external_id"]: row for row in fake.participations.get(member_id, [])}


@pytest.mark.asyncio
async def test_done_duties_land_once_per_member_event_and_day_after_the_day(flow, fake):
    await scene(flow, fake)
    result = await dolibarr_participations.run(flow.db, today=TODAY)
    assert result["ok"] is True and (result["sent"], result["failed"]) == (2, 0), result
    assert filed(fake, 12) == {
        "ds.ev-messe.2026-09-23.12": {"kind": "shift", "kind_label": "Helferdienst", "title": "Helferdienst · Frühjahrsmesse",
                                      "day": "2026-09-23", "hours": 6.5, "source": "api", "external_id": "ds.ev-messe.2026-09-23.12"},
        "ds.ev-messe.2026-09-24.12": {"kind": "shift", "kind_label": "Helferdienst", "title": "Helferdienst · Frühjahrsmesse",
                                      "day": "2026-09-24", "hours": 2.5, "source": "api", "external_id": "ds.ev-messe.2026-09-24.12"},
    }
    # „Nicht erschienen“ meldet nichts, Bob ohne Zuordnung ebenso; der Dienst von heute erst morgen.
    assert not fake.participations.get(13)
    again = await dolibarr_participations.run(flow.db, today=TODAY)
    assert (again["sent"], again["replaced"], again["retracted"]) == (0, 0, 0)

    tomorrow = await dolibarr_participations.run(flow.db, today=date(2026, 9, 26))
    assert tomorrow["sent"] == 1 and filed(fake, 12)["ds.ev-messe.2026-09-25.12"]["hours"] == 3.0


@pytest.mark.asyncio
async def test_changed_minutes_replace_and_reset_withdraws(flow, fake):
    people = await scene(flow, fake)
    await dolibarr_participations.run(flow.db, today=TODAY)
    ids = people["ids"]

    # Zeit geändert: die Meldung wird ersetzt (eine, nicht zwei).
    await flow.db.duty_shifts.update_one({"id": ids["p23b"]}, {"$set": {"done_minutes": 120}})
    result = await dolibarr_participations.run(flow.db, today=TODAY)
    assert result["replaced"] == 1
    assert filed(fake, 12)["ds.ev-messe.2026-09-23.12"]["hours"] == 6.0
    assert len(fake.participations[12]) == 2

    # Am 24. zurückgesetzt: die Meldung geht zurück.
    await flow.db.duty_shifts.update_one({"id": ids["p24"]}, {"$set": {"done_state": None, "done_minutes": None}})
    result = await dolibarr_participations.run(flow.db, today=TODAY)
    assert result["retracted"] == 1
    assert list(filed(fake, 12)) == ["ds.ev-messe.2026-09-23.12"]

    # Am 23. nur noch einer von zwei Diensten geleistet: ersetzt, nicht zurückgenommen.
    await flow.db.duty_shifts.update_one({"id": ids["p23a"]}, {"$set": {"done_state": "no_show", "done_minutes": 0}})
    result = await dolibarr_participations.run(flow.db, today=TODAY)
    assert (result["replaced"], result["retracted"]) == (1, 0)
    assert filed(fake, 12)["ds.ev-messe.2026-09-23.12"]["hours"] == 2.0


@pytest.mark.asyncio
async def test_deleted_account_keeps_the_entry_in_the_file(flow, fake):
    people = await scene(flow, fake)
    await dolibarr_participations.run(flow.db, today=TODAY)
    await duty_roster.scrub_person(flow.db, people["paula"]["id"])
    await flow.db.dolibarr_links.delete_many({"user_id": people["paula"]["id"]})
    # Wie die Kontolöschung (``account_erasure``): das Konto bleibt anonymisiert stehen.
    await flow.db.users.update_one({"id": people["paula"]["id"]}, {"$set": {"anonymized_at": "2026-09-25T10:00:00+00:00"}})
    result = await dolibarr_participations.run(flow.db, today=TODAY)
    assert result["retracted"] == 0
    assert set(filed(fake, 12)) == {"ds.ev-messe.2026-09-23.12", "ds.ev-messe.2026-09-24.12"}


@pytest.mark.asyncio
async def test_hours_are_rounded_to_two_places():
    assert dolibarr_participations.hours_of(50) == 0.83
    assert dolibarr_participations.hours_of(0) == 0.0
    assert dolibarr_participations.hours_of(1440) == 24.0


@pytest.mark.asyncio
async def test_reassigned_duty_moves_the_entry_to_the_new_person(flow, fake):
    """QA #2850: Paula erfasst und gemeldet, dann zurückgesetzt und auf Carl umgeteilt und für ihn erfasst - ohne Abgleich
    dazwischen. Paulas Meldung geht zurück, Carls kommt."""
    people = await scene(flow, fake)
    await dolibarr_participations.run(flow.db, today=TODAY)
    ids = people["ids"]
    await flow.db.duty_shifts.update_one({"id": ids["p24"]}, {"$set": {"user_id": people["carl"]["id"], "done_state": "done",
                                                                       "done_minutes": 150}})
    result = await dolibarr_participations.run(flow.db, today=TODAY)
    assert (result["sent"], result["retracted"]) == (1, 1), result
    assert "ds.ev-messe.2026-09-24.12" not in filed(fake, 12)
    assert filed(fake, 13)["ds.ev-messe.2026-09-24.13"]["hours"] == 2.5


@pytest.mark.asyncio
async def test_removed_duty_withdraws_the_entry(flow, fake):
    """QA #2850: zurückgesetzt und entfernt (gelöscht oder als entfernt markiert) - die Meldung geht zurück."""
    people = await scene(flow, fake)
    await dolibarr_participations.run(flow.db, today=TODAY)
    ids = people["ids"]
    await flow.db.duty_shifts.delete_one({"id": ids["p24"]})
    await flow.db.duty_shifts.update_many({"id": {"$in": [ids["p23a"], ids["p23b"]]}}, {"$set": {"removed": True}})
    result = await dolibarr_participations.run(flow.db, today=TODAY)
    assert result["retracted"] == 2, result
    assert not filed(fake, 12)


@pytest.mark.asyncio
async def test_deleted_event_keeps_the_entry(flow, fake):
    people = await scene(flow, fake)
    await dolibarr_participations.run(flow.db, today=TODAY)
    await flow.db.events.delete_one({"id": "ev-messe"})
    await flow.db.duty_shifts.delete_many({"event_id": "ev-messe"})
    result = await dolibarr_participations.run(flow.db, today=TODAY)
    assert result["retracted"] == 0
    assert len(filed(fake, 12)) == 2
    assert people
