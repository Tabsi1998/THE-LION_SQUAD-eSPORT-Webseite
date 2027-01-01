"""Statistik der Getränke-Strichliste für die Kasse (#2633, Stufe 2, Teil 2 - Entscheidung vom 30.11.).

**Nur die Kasse** (Bereich Finanzen, also Vorstand bzw. Kassier) - die Turnierleitung sieht sie nicht, Mitglieder sehen
weiter nur ihre eigene Summe am Handy. Keine öffentliche Rangliste.

Je Event:

- **je Person und Getränk** - wer wie viel wovon,
- **Verlauf über den Abend** - Striche je Stunde in Wiener Zeit, Lücken als 0,
- **Verbrauch je Getränk** - Grundlage für den Einkauf,

dazu der **Vergleich zwischen Events** (``compare``). Es zählen nur Striche, die nicht zurückgenommen sind; die
zurückgenommenen bleiben im Protokoll (``event_tally_marks``, CSV „Striche“) und stehen hier nur als Anzahl.

**Namen**: wie in der Liste der Kasse (mit Unterscheidung bei gleichen Namen). Ist ein Strich geschwärzt (Kontolöschung,
Frist bei Begleitungen und Tür-Gästen - ``anonymized_at``), bleibt die Person auch hier geschwärzt: es gilt der
überschriebene Name am Strich, nie der aus einer Anmeldung. Die CSV nennt keine Mail-Adresse und keine Konto-Kennung.

Neue Daten braucht es nicht - jeder Strich ist schon eine Zeile mit Getränk, Preis, Zeitpunkt und Zurücknehmen. Seit Teil 3
ist auch jede Zahlung eine Zeile: je Person bezahlt und Anzahl der Zahlungen, gesamt Zahlungen, Teilzahler und Stornos.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta

from services import event_tally
from services import event_tally_account as account
from services.csv_safe import safe_cell
from services.date_text import (
    VIENNA, as_utc, format_clock, format_date, format_official_date, format_official_moment,
)

# Mehr Stunden füllt der Verlauf nicht mit Nullen auf (vier Tage) - danach nur Stunden mit Strichen.
HOUR_FILL_MAX = 96
MARK_LIMIT = 50000
COMPARE_EVENT_LIMIT = 500
COMPARE_MARK_LIMIT = 200000
VIEWS = ("people", "hours", "drinks")


def _hour(value) -> datetime | None:
    """Der Beginn der Stunde eines Zeitpunkts in UTC. Wien liegt immer ganze Stunden neben UTC - die Wiener Stunde
    beginnt also zur selben Zeit. In UTC gezählt macht die Zeitumstellung keine Stunde doppelt und lässt keine aus."""
    moment = as_utc(value)
    return moment.replace(minute=0, second=0, microsecond=0) if moment else None


def _drink_key(mark: dict) -> str:
    return str(mark.get("drink_id") or f"name:{event_tally._normalized(mark.get('drink_name') or '')}")


def _drinks(marks: list[dict], doc: dict | None) -> list[dict]:
    """Verbrauch je Getränk - meistgetrunken zuerst. Der Name aus der Liste, sonst aus dem letzten Strich."""
    names = {drink["id"]: drink.get("name") or "" for drink in (doc or {}).get("drinks") or [] if drink.get("id")}
    out: dict[str, dict] = {}
    for mark in marks:
        key = _drink_key(mark)
        entry = out.setdefault(key, {"id": key, "name": "", "count": 0, "total_cents": 0})
        entry["name"] = names.get(key) or mark.get("drink_name") or entry["name"] or "Getränk"
        entry["count"] += 1
        entry["total_cents"] += int(mark.get("price_cents") or 0)
    total = len(marks)
    rows = sorted(out.values(), key=lambda row: (-row["count"], event_tally._normalized(row["name"]), row["id"]))
    for row in rows:
        row["share"] = round(row["count"] * 100 / total, 1) if total else 0.0
    return rows


def _hours(marks: list[dict], drink_ids: list[str]) -> list[dict]:
    """Striche je Wiener Stunde, von der ersten bis zur letzten Stunde mit Strichen - dazwischen auch Nullen."""
    buckets: dict[datetime, dict[str, int]] = {}
    for mark in marks:
        start = _hour(mark.get("created_at"))
        if start is None:
            continue
        counts = buckets.setdefault(start, {})
        key = _drink_key(mark)
        counts[key] = counts.get(key, 0) + 1
    if not buckets:
        return []
    starts = sorted(buckets)
    first, last = starts[0], starts[-1]
    span = int((last - first).total_seconds() // 3600) + 1
    if span <= HOUR_FILL_MAX:
        starts = [first + timedelta(hours=step) for step in range(span)]
    several_days = first.astimezone(VIENNA).date() != last.astimezone(VIENNA).date()
    rows = []
    for start in starts:
        counts = buckets.get(start, {})
        # Über Mitternacht oder mehrere Tage nennt jede Stunde ihren Tag („Fr 1. Jänner“) - das Web setzt ihn als Zwischenzeile.
        day = format_date(start, now=start, relative=False) if several_days else ""
        rows.append({"start": start.isoformat(), "label": format_clock(start), "day": day,
                     "count": sum(counts.values()),
                     "drinks": {drink_id: counts.get(drink_id, 0) for drink_id in drink_ids}})
    return rows


async def _payments(db, event_id: str) -> dict[str, list[dict]]:
    """Je Gast seine Zahlungen (Teil 3), auch die stornierten - nur bares Geld, kein Übertrag und keine Rechnung (#3328)."""
    return {row["guest_key"]: [entry for entry in event_tally.payment_entries(row) if account.is_cash(entry)]
            async for row in db.event_tally_payments.find({"event_id": event_id}, {"_id": 0})}


def _active(entries: list[dict]) -> list[dict]:
    return [entry for entry in entries if not entry.get("revoked_at")]


def _paid_in(entries: list[dict]) -> list[dict]:
    """Die gültigen Zahlungen ohne Auszahlungen von Guthaben - für „in wie vielen Teilen“."""
    return [entry for entry in _active(entries) if not event_tally.is_payout(entry)]


def _cents(entries: list[dict]) -> int:
    return sum(int(entry.get("cents") or 0) for entry in _active(entries))


async def _people(db, event: dict, marks: list[dict], drink_ids: list[str], payments: dict[str, list[dict]]) -> list[dict]:
    """Je Person die Striche je Getränk und die Summe - nach Namen. Geschwärzte bleiben geschwärzt."""
    registered = {guest["key"]: guest for guest in await event_tally.guests(db, event)}
    grouped: dict[str, list[dict]] = {}
    for mark in marks:
        grouped.setdefault(mark["guest_key"], []).append(mark)
    rows = []
    for key, own in grouped.items():
        hidden = next((mark for mark in own if mark.get("anonymized_at")), None)
        guest = registered.get(key) if hidden is None else None
        if hidden is not None:
            name, tag = hidden.get("guest_name") or "Teilnehmer", ""
        elif guest:
            name, tag = guest.get("name") or "Teilnehmer", guest.get("tag") or ""
        else:
            name, tag = own[-1].get("guest_name") or "Teilnehmer", ""
        kind = key.partition(":")[0]
        counts: dict[str, int] = {}
        for mark in own:
            counts[_drink_key(mark)] = counts.get(_drink_key(mark), 0) + 1
        rows.append({"key": key, "name": name, "tag": tag, "redacted": hidden is not None, "kind": kind,
                     "kind_label": event_tally.GUEST_KIND_LABELS.get(kind, ""), "count": len(own),
                     "total_cents": sum(int(mark.get("price_cents") or 0) for mark in own),
                     "paid_cents": _cents(payments.get(key, [])), "payments": len(_paid_in(payments.get(key, []))),
                     "drinks": {drink_id: counts.get(drink_id, 0) for drink_id in drink_ids}})
    rows.sort(key=lambda row: (row["redacted"], event_tally._normalized(row["name"]), row["tag"], row["key"]))
    return rows


def _peak_label(peak: dict | None) -> str:
    if not peak or not peak["count"]:
        return ""
    return f"{peak['day']} · {peak['label']}" if peak.get("day") else peak["label"]


async def event_stats(db, event: dict) -> dict:
    """Die Statistik eines Events für die Kasse."""
    doc = await event_tally.tally_doc(db, event["id"])
    rows = await db.event_tally_marks.find({"event_id": event["id"]}, {"_id": 0}).sort([("created_at", 1)]).to_list(MARK_LIMIT)
    marks = [row for row in rows if not row.get("revoked_at")]
    drinks = _drinks(marks, doc)
    drink_ids = [drink["id"] for drink in drinks]
    hours = _hours(marks, drink_ids)
    payments = await _payments(db, event["id"])
    people = await _people(db, event, marks, drink_ids, payments)
    entries = [entry for own in payments.values() for entry in own]
    peak = max(hours, key=lambda row: row["count"]) if hours else None
    return {
        "event": {"id": event["id"], "slug": event.get("slug"), "name": event.get("name") or "", "start_date": event.get("start_date")},
        "enabled": event_tally.is_enabled(doc), "closed": event_tally.is_closed(doc),
        "drinks": drinks, "hours": hours, "people": people,
        "totals": {"marks": len(marks), "revoked": len(rows) - len(marks), "total_cents": sum(row["total_cents"] for row in drinks),
                   "guests": len(people), "peak_label": _peak_label(peak),
                   "peak_count": peak["count"] if peak else 0,
                   # Zahlungszeilen (Teil 3): wer in mehreren Teilen bezahlt hat; Stornos nur als Anzahl.
                   "paid_cents": _cents(entries), "payments": len(_paid_in(entries)), "payments_revoked": len(entries) - len(_active(entries)),
                   "split_payers": len([own for own in payments.values() if len(_paid_in(own)) > 1])},
    }


async def compare(db) -> dict:
    """Alle Events mit Strichliste im Vergleich - neueste zuerst: Gäste mit Strichen, Striche, Summe, je Gast und Getränk.
    Getränke gleichen Namens zählen über die Events zusammen (die Kennung ist je Event eine andere)."""
    docs = await db.event_tallies.find({}, {"_id": 0, "event_id": 1, "enabled": 1}).to_list(COMPARE_EVENT_LIMIT)
    ids = [doc["event_id"] for doc in docs if doc.get("event_id")]
    if not ids:
        return {"events": [], "drinks": []}
    events = {row["id"]: row for row in await db.events.find(
        {"id": {"$in": ids}}, {"_id": 0, "id": 1, "name": 1, "slug": 1, "start_date": 1}).to_list(len(ids))}
    marks = await db.event_tally_marks.find(
        {"event_id": {"$in": ids}, "revoked_at": None},
        {"_id": 0, "event_id": 1, "guest_key": 1, "drink_name": 1, "price_cents": 1}).to_list(COMPARE_MARK_LIMIT)
    by_event: dict[str, list[dict]] = {}
    for mark in marks:
        by_event.setdefault(mark["event_id"], []).append(mark)
    names: dict[str, str] = {}
    totals: dict[str, int] = {}
    rows = []
    for doc in docs:
        event = events.get(doc.get("event_id"))
        own = by_event.get(doc.get("event_id"), [])
        if not event or not (own or doc.get("enabled")):
            continue
        counts: dict[str, int] = {}
        for mark in own:
            key = event_tally._normalized(mark.get("drink_name") or "") or "getränk"
            names.setdefault(key, mark.get("drink_name") or "Getränk")
            counts[key] = counts.get(key, 0) + 1
            totals[key] = totals.get(key, 0) + 1
        guests = len({mark["guest_key"] for mark in own})
        rows.append({"id": event["id"], "slug": event.get("slug"), "name": event.get("name") or "",
                     "start_date": event.get("start_date"), "marks": len(own), "guests": guests,
                     "total_cents": sum(int(mark.get("price_cents") or 0) for mark in own),
                     "per_guest": round(len(own) / guests, 1) if guests else 0.0, "drinks": counts})
    drinks = [{"id": key, "name": names[key], "count": totals[key]}
              for key in sorted(totals, key=lambda key: (-totals[key], key))]
    for row in rows:
        row["drinks"] = {drink["id"]: row["drinks"].get(drink["id"], 0) for drink in drinks}
    rows.sort(key=lambda row: str(row.get("start_date") or ""), reverse=True)
    return {"events": rows, "drinks": drinks}


# ---------------------------------------------------------------- CSV

def _writer() -> tuple[io.StringIO, csv.writer]:
    buffer = io.StringIO()
    return buffer, csv.writer(buffer, delimiter=";", lineterminator="\r\n")


def _row(writer, values) -> None:
    writer.writerow([safe_cell(value) for value in values])


def _share(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


async def export_csv(db, event: dict, me: dict, *, view: str = "people") -> str:
    """Die Statistik eines Events als CSV: ``people`` (je Person und Getränk), ``hours`` (je Stunde), ``drinks``
    (Verbrauch). Nur Namen - keine Mail-Adresse, keine Konto-Kennung. Jeder Abruf steht im Protokoll."""
    if view not in VIEWS:
        raise event_tally.TallyError(400, "Unbekannte Ansicht.")
    stats = await event_stats(db, event)
    drinks = stats["drinks"]
    buffer, writer = _writer()
    if view == "people":
        _row(writer, ["Name", "Art", *[drink["name"] for drink in drinks], "Striche", "Summe €", "Bezahlt €", "Zahlungen"])
        for row in stats["people"]:
            name = f"{row['name']} ({row['tag']})" if row["tag"] else row["name"]
            _row(writer, [name, row["kind_label"], *[row["drinks"].get(drink["id"], 0) for drink in drinks], row["count"],
                          event_tally._euro(row["total_cents"]), event_tally._euro(row["paid_cents"]), row["payments"]])
        count = len(stats["people"])
    elif view == "hours":
        _row(writer, ["Stunde ab", *[drink["name"] for drink in drinks], "Striche"])
        for row in stats["hours"]:
            _row(writer, [format_official_moment(row["start"]), *[row["drinks"].get(drink["id"], 0) for drink in drinks], row["count"]])
        count = len(stats["hours"])
    else:
        _row(writer, ["Getränk", "Striche", "Anteil %", "Summe €"])
        for row in drinks:
            _row(writer, [row["name"], row["count"], _share(row["share"]), event_tally._euro(row["total_cents"])])
        count = len(drinks)
    await event_tally._audit(db, "event.tally.stats_export", me["id"], event, {"view": view, "count": count})
    return buffer.getvalue()


async def export_compare_csv(db, me: dict) -> str:
    """Der Vergleich zwischen Events als CSV - ohne Personen."""
    data = await compare(db)
    buffer, writer = _writer()
    _row(writer, ["Event", "Datum", "Gäste mit Strichen", "Striche", "Striche je Gast", "Summe €", *[drink["name"] for drink in data["drinks"]]])
    for row in data["events"]:
        _row(writer, [row["name"], format_official_date(row.get("start_date")) if row.get("start_date") else "", row["guests"],
                      row["marks"], _share(row["per_guest"]), event_tally._euro(row["total_cents"]),
                      *[row["drinks"].get(drink["id"], 0) for drink in data["drinks"]]])
    await db.audit_logs.insert_one({"id": event_tally.new_id(), "action": "event.tally.compare_export", "actor_id": me["id"],
                                    "target_id": None, "data": {"count": len(data["events"])},
                                    "created_at": event_tally.now_utc().isoformat()})
    return buffer.getvalue()
