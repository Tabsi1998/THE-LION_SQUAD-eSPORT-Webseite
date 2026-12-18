"""Belegfrist der Getränke-Strichliste (#2633, Stufe 2, Teil 4).

Striche, Zahlungen, Lagerbuchungen und die Liste selbst sind Belege für die Kasse des Vereins. Sie bleiben sieben volle
Kalenderjahre nach dem Jahr, in dem am Event zuletzt etwas geschah - gezählt wie die Belegfrist der BAO ab dem Schluss des
Kalenderjahres, in Wiener Zeit. Danach löscht der tägliche Job ``ops_retention`` alles, was ``event_tally.forget_event``
auch beim Löschen des Events entfernt. Das Event selbst bleibt und lässt sich danach löschen.

„Zuletzt“ ist der späteste dieser Zeitpunkte: Beginn und Ende des Events, Abschluss der Liste, Buchung in Dolibarr, jeder
Strich, jedes Zurücknehmen und jede Änderung an „bezahlt“. Ein Storno im Jänner verlängert die Frist also um ein Jahr.
Gilt für jede Strichliste, ob in Dolibarr gebucht oder nicht: kassiert wurde auch ohne Buchung.

Ein Probelauf (``dry_run=True``) meldet je Event Kennung, Jahr und Zahl der Belege und ändert nichts. Die echte Löschung
schreibt je Event einen Eintrag ins Protokoll (``audit_logs``, Aktion ``event_tally.receipts_purged``) - nur Kennung, Jahr
und Zahlen, keine Personendaten.
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from models import new_id, now_utc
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


# Zeitfelder je Sammlung. Gelesen wird schlank (nur Kennung und Zeiten) und in Python verglichen: In Mongo sortiert ``$max``
# ein Datum immer über jeden Text, ein späterer Zeitpunkt als Text ginge sonst verloren - und die Frist liefe zu früh ab.
STAMP_FIELDS = (("event_tally_marks", ("created_at", "revoked_at")),
                ("event_tally_payments", ("updated_at", "paid_at")),
                ("event_tallies", ("closed_at", "sale.booked_at", "updated_at")))
RECEIPT_COLLECTIONS = (("marks", "event_tally_marks"), ("payments", "event_tally_payments"),
                       ("stock_moves", "event_tally_stock_moves"))
AUDIT_ACTION = "event_tally.receipts_purged"


def _field(doc: dict, path: str):
    for part in path.split("."):
        doc = doc.get(part) if isinstance(doc, dict) else None
    return doc


async def _last_years(db) -> dict[str, int | None]:
    years: dict[str, int | None] = {}

    def bump(event_id, values) -> None:
        found = [year for year in (years.get(event_id), last_year(values)) if year]
        years[event_id] = max(found) if found else None

    for name, fields in STAMP_FIELDS:
        async for doc in getattr(db, name).find({}, {"_id": 0, "event_id": 1, **dict.fromkeys(fields, 1)}):
            if doc.get("event_id"):
                bump(doc["event_id"], [_field(doc, field) for field in fields])
    if years:
        async for event in db.events.find({"id": {"$in": sorted(years)}}, {"_id": 0, "id": 1, "start_date": 1, "end_date": 1}):
            bump(event["id"], [event.get("start_date"), event.get("end_date")])
    return years


async def _receipts(db, event_id: str, year: int) -> dict:
    counted = {key: await getattr(db, name).count_documents({"event_id": event_id}) for key, name in RECEIPT_COLLECTIONS}
    return {"event_id": event_id, "year": year, "receipts": sum(counted.values()), **counted}


async def purge_expired(db, now: datetime | None = None, *, dry_run: bool = False) -> list[dict]:
    """Strichlisten nach der Belegfrist löschen. Gibt je betroffenem Event Kennung, Jahr der letzten Bewegung und die Zahl der
    Belege zurück (Striche, Zahlungen, Lagerbuchungen). ``dry_run`` meldet nur und ändert nichts; die echte Löschung schreibt
    je Event einen Eintrag ins Protokoll - nur Kennung, Jahr und Zahlen, keine Personendaten."""
    from services import event_tally

    current = now or now_utc()
    report = []
    for event_id, year in sorted((await _last_years(db)).items()):
        if not expired(year, current):
            continue
        row = await _receipts(db, event_id, year)
        report.append(row)
        if dry_run:
            continue
        await event_tally.forget_event(db, event_id)
        await db.audit_logs.insert_one({"id": new_id(), "action": AUDIT_ACTION, "actor_id": None, "target_id": event_id,
                                        "data": {key: value for key, value in row.items() if key != "event_id"},
                                        "created_at": now_utc().isoformat()})
    return report
