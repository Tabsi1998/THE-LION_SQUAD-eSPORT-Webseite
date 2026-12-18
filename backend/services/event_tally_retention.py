"""Belegfrist der Getränke-Strichliste (#2633, Stufe 2, Teil 4).

Striche, Zahlungen, Lagerbuchungen und die Liste selbst sind Belege für die Kasse des Vereins. Sie bleiben sieben volle
Kalenderjahre nach dem Jahr, in dem am Event zuletzt etwas geschah - gezählt wie die Belegfrist der BAO ab dem Schluss des
Kalenderjahres, in Wiener Zeit. Danach löscht der tägliche Job ``ops_retention`` alles, was ``event_tally.forget_event``
auch beim Löschen des Events entfernt. Das Event selbst bleibt und lässt sich danach löschen.

„Zuletzt“ ist der späteste dieser Zeitpunkte: Beginn und Ende des Events, Abschluss der Liste, Buchung in Dolibarr, jeder
Strich, jedes Zurücknehmen und jede Änderung an „bezahlt“. Ein Storno im Jänner verlängert die Frist also um ein Jahr.
Gilt für jede Strichliste, ob in Dolibarr gebucht oder nicht: kassiert wurde auch ohne Buchung.
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from models import now_utc
from services.date_text import as_utc

KEEP_YEARS = 7
VIENNA = ZoneInfo("Europe/Vienna")


def _vienna_year(value) -> int | None:
    moment = as_utc(value) if value else None
    return moment.astimezone(VIENNA).year if moment else None


def last_year(stamps) -> int | None:
    """Wiener Kalenderjahr des spätesten Zeitpunkts - ``None`` ohne einen einzigen."""
    years = [year for year in (_vienna_year(stamp) for stamp in stamps) if year]
    return max(years) if years else None


def expired(year: int | None, now: datetime) -> bool:
    """Ab dem 1. Jänner des achten Jahres danach: 2026 bleibt bis Ende 2033, gelöscht wird ab dem 1. Jänner 2034."""
    return year is not None and now.astimezone(VIENNA).year > year + KEEP_YEARS


async def _latest(db, collection, fields: tuple[str, ...]) -> dict[str, list]:
    group = {"_id": "$event_id", **{field: {"$max": f"${field}"} for field in fields}}
    out: dict[str, list] = {}
    async for row in collection.aggregate([{"$group": group}]):
        if row.get("_id"):
            out.setdefault(row["_id"], []).extend(row.get(field) for field in fields)
    return out


async def purge_expired(db, now: datetime | None = None) -> int:
    """Strichlisten nach der Belegfrist löschen; gibt die Zahl der betroffenen Events zurück."""
    from services import event_tally

    current = now or now_utc()
    stamps: dict[str, list] = {}
    for collection, fields in ((db.event_tally_marks, ("created_at", "revoked_at")),
                               (db.event_tally_payments, ("updated_at", "paid_at"))):
        for event_id, values in (await _latest(db, collection, fields)).items():
            stamps.setdefault(event_id, []).extend(values)
    async for doc in db.event_tallies.find({}, {"_id": 0, "event_id": 1, "closed_at": 1, "sale.booked_at": 1, "updated_at": 1}):
        if doc.get("event_id"):
            stamps.setdefault(doc["event_id"], []).extend(
                [doc.get("closed_at"), (doc.get("sale") or {}).get("booked_at"), doc.get("updated_at")])
    if not stamps:
        return 0
    async for event in db.events.find({"id": {"$in": sorted(stamps)}}, {"_id": 0, "id": 1, "start_date": 1, "end_date": 1}):
        stamps[event["id"]].extend([event.get("start_date"), event.get("end_date")])
    gone = 0
    for event_id, values in sorted(stamps.items()):
        if expired(last_year(values), current):
            await event_tally.forget_event(db, event_id)
            gone += 1
    return gone
