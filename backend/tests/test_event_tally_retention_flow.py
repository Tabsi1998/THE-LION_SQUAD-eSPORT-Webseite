"""Belegfrist der Getränke-Strichliste (#2633, Stufe 2, Teil 4): sieben volle Kalenderjahre in Wiener Zeit, dann weg.

- Gebucht oder nicht: Striche, Zahlungen, Lagerbuchungen und die Liste gehen am 1. Jänner des achten Jahres - vorher nichts.
- Das Event bleibt und lässt sich danach löschen; andere Events bleiben unberührt; ein zweiter Lauf findet nichts.
- Ein spätes Zurücknehmen oder Storno im neuen Wiener Jahr (in UTC noch Silvester) verlängert um ein Jahr.
- Der Probelauf meldet Event, Jahr und Zahl der Belege und löscht nichts; die echte Löschung schreibt je Event einen
  Eintrag ins Protokoll - nur Kennung, Jahr und Zahlen, keine Namen.
- Zeitpunkte als Text und als Datum gemischt: es zählt der wirklich späteste, nicht die Sortierung der Datenbank nach Typ.

Erfundene Namen, Dolibarr ist der Fake. Die Uhr steht auf Silvester 2026.
"""
import pathlib
import sys
from datetime import datetime, timezone

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from services import event_tally, event_tally_retention, event_tally_sale  # noqa: E402
from test_event_tally_flow import (  # noqa: E402,F401
    clock, fake, flow, key_of, own_mark, person,
)
from test_event_tally_sale_flow import book, close, pay, sale_setup  # noqa: E402

# Silvester 2033, 23:59:59 in Wien bzw. der 1. Jänner 2034 und 2035, 00:00 in Wien.
LAST_DAY_2033 = datetime(2033, 12, 31, 22, 59, 59, tzinfo=timezone.utc)
FIRST_DAY_2034 = datetime(2033, 12, 31, 23, 0, tzinfo=timezone.utc)
FIRST_DAY_2035 = datetime(2034, 12, 31, 23, 0, tzinfo=timezone.utc)


async def counts(db, event_id: str) -> dict:
    return {name: await getattr(db, name).count_documents({"event_id": event_id})
            for name in ("event_tally_marks", "event_tally_payments", "event_tally_stock_moves", "event_tallies")}


@pytest.fixture
def sale_clock(clock, monkeypatch):
    monkeypatch.setattr(event_tally_sale, "now_utc", clock)
    return clock


@pytest.mark.asyncio
async def test_a_booked_list_goes_on_the_first_of_january_of_the_eighth_year(flow, fake, sale_clock):
    leitung, event, people, kassier = await sale_setup(flow, fake)
    await pay(flow, kassier, event, people["paula"], 700)
    await close(flow, leitung, event)
    assert (await book(flow, kassier, event, 700)).status_code == 200
    before = await counts(flow.db, event["id"])
    assert all(before.values()), before
    await flow.db.events.insert_one({"id": "anderes-event", "name": "Ohne Strichliste", "start_date": "2010-01-01T18:00:00+00:00"})

    assert await event_tally_retention.purge_expired(flow.db, now=LAST_DAY_2033) == []
    assert await counts(flow.db, event["id"]) == before, "bis Silvester 2033 bleibt alles"
    assert await event_tally.delete_block_reason(flow.db, event) is not None

    assert len(await event_tally_retention.purge_expired(flow.db, now=FIRST_DAY_2034)) == 1
    assert await counts(flow.db, event["id"]) == dict.fromkeys(before, 0)
    assert await flow.db.events.count_documents({"id": event["id"]}) == 1, "das Event selbst bleibt"
    assert await event_tally.delete_block_reason(flow.db, event) is None, "danach lässt es sich löschen"
    assert await flow.db.events.count_documents({"id": "anderes-event"}) == 1
    assert await event_tally_retention.purge_expired(flow.db, now=FIRST_DAY_2034) == [], "ein zweiter Lauf findet nichts"


@pytest.mark.asyncio
async def test_an_unbooked_list_follows_the_same_period_and_other_events_stay(flow, fake, sale_clock):
    leitung, event, people, kassier = await sale_setup(flow, fake)
    await pay(flow, kassier, event, people["max"], 350)
    young = {"id": "junges-event", "start_date": "2031-06-01T18:00:00+00:00"}
    await flow.db.events.insert_one({**young, "name": "Sommerfest"})
    await flow.db.event_tally_marks.insert_one({"id": "strich-jung", "event_id": young["id"], "tap_id": "t1", "guest_key": "u:x",
                                                "created_at": "2031-06-01T19:00:00+00:00", "revoked_at": None})
    assert len(await event_tally_retention.purge_expired(flow.db, now=FIRST_DAY_2034)) == 1
    assert sum((await counts(flow.db, event["id"])).values()) == 0
    assert await flow.db.event_tally_marks.count_documents({"event_id": young["id"]}) == 1, "2031 bleibt bis Ende 2038"


@pytest.mark.asyncio
@pytest.mark.parametrize("late", ["revoke", "payment"])
async def test_late_activity_in_the_new_vienna_year_adds_a_year(flow, fake, sale_clock, late):
    leitung, event, people, kassier = await sale_setup(flow, fake)
    await pay(flow, kassier, event, people["paula"], 700)
    # 23:30 UTC am Silvester ist in Wien schon der 1. Jänner 2027.
    new_year = "2026-12-31T23:30:00+00:00"
    if late == "revoke":
        await flow.db.event_tally_marks.update_one({"event_id": event["id"]}, {"$set": {"revoked_at": new_year}})
    else:
        await flow.db.event_tally_payments.update_one({"event_id": event["id"]}, {"$set": {"updated_at": new_year}})
    assert await event_tally_retention.purge_expired(flow.db, now=FIRST_DAY_2034) == []
    assert len(await event_tally_retention.purge_expired(flow.db, now=FIRST_DAY_2035)) == 1
    assert sum((await counts(flow.db, event["id"])).values()) == 0


def test_the_year_counts_in_vienna_and_nothing_without_a_date():
    assert event_tally_retention.last_year(["2026-12-31T22:59:59+00:00"]) == 2026
    assert event_tally_retention.last_year(["2026-12-31T23:00:00+00:00", None, ""]) == 2027
    assert event_tally_retention.last_year([None, ""]) is None
    assert not event_tally_retention.expired(None, FIRST_DAY_2035)
    assert not event_tally_retention.expired(2026, LAST_DAY_2033)
    assert event_tally_retention.expired(2026, FIRST_DAY_2034)


@pytest.mark.asyncio
async def test_a_dry_run_reports_event_year_and_receipts_and_deletes_nothing(flow, fake, sale_clock):
    leitung, event, people, kassier = await sale_setup(flow, fake)
    await pay(flow, kassier, event, people["paula"], 700)
    before = await counts(flow.db, event["id"])
    receipts = before["event_tally_marks"] + before["event_tally_payments"] + before["event_tally_stock_moves"]

    assert await event_tally_retention.purge_expired(flow.db, now=LAST_DAY_2033, dry_run=True) == []
    report = await event_tally_retention.purge_expired(flow.db, now=FIRST_DAY_2034, dry_run=True)
    assert report == [{"event_id": event["id"], "year": 2026, "receipts": receipts, "marks": before["event_tally_marks"],
                       "payments": before["event_tally_payments"], "stock_moves": before["event_tally_stock_moves"]}]
    assert await counts(flow.db, event["id"]) == before, "der Probelauf löscht nichts"
    assert await flow.db.audit_logs.count_documents({"action": event_tally_retention.AUDIT_ACTION}) == 0, "und schreibt nichts"

    gone = await event_tally_retention.purge_expired(flow.db, now=FIRST_DAY_2034)
    assert gone == report, "die echte Löschung trifft genau, was der Probelauf gemeldet hat"


@pytest.mark.asyncio
async def test_the_real_purge_writes_one_audit_entry_per_event_without_personal_data(flow, fake, sale_clock):
    leitung, event, people, kassier = await sale_setup(flow, fake)
    await pay(flow, kassier, event, people["paula"], 700)
    before = await counts(flow.db, event["id"])
    [row] = await event_tally_retention.purge_expired(flow.db, now=FIRST_DAY_2034)

    entries = await flow.db.audit_logs.find({"action": event_tally_retention.AUDIT_ACTION}, {"_id": 0}).to_list(10)
    assert len(entries) == 1
    [entry] = entries
    assert entry["target_id"] == event["id"] and entry["actor_id"] is None and entry["created_at"]
    assert entry["data"] == {"year": 2026, "receipts": row["receipts"], "marks": before["event_tally_marks"],
                             "payments": before["event_tally_payments"], "stock_moves": before["event_tally_stock_moves"]}
    text = repr(entry)
    for person_ in people.values():
        for value in (person_.get("id"), person_.get("name"), person_.get("email")):
            assert not value or str(value) not in text, "keine Personendaten im Protokoll"


@pytest.mark.asyncio
@pytest.mark.parametrize("late_as", ["text", "datetime"])
async def test_mixed_text_and_datetime_stamps_count_the_truly_latest(flow, late_as):
    """In Mongo sortiert ``$max`` ein Datum immer über jeden Text - ein späterer Text-Zeitpunkt darf trotzdem nicht fehlen."""
    early = datetime(2026, 6, 1, 18, 0, tzinfo=timezone.utc)
    late = datetime(2027, 3, 1, 18, 0, tzinfo=timezone.utc)
    stamps = {"text": (early, late.isoformat()), "datetime": (early.isoformat(), late)}[late_as]
    await flow.db.events.insert_one({"id": "gemischt", "name": "Gemischt", "start_date": "2026-06-01T18:00:00+00:00"})
    await flow.db.event_tally_marks.insert_many([
        {"id": f"strich-{n}", "event_id": "gemischt", "tap_id": f"t{n}", "guest_key": "u:x", "created_at": stamp, "revoked_at": None}
        for n, stamp in enumerate(stamps)])

    assert await event_tally_retention.purge_expired(flow.db, now=FIRST_DAY_2034, dry_run=True) == [], "2027 bleibt bis Ende 2034"
    [row] = await event_tally_retention.purge_expired(flow.db, now=FIRST_DAY_2035, dry_run=True)
    assert row["year"] == 2027 and row["marks"] == 2
