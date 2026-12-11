"""Bildzeit der Sponsoren am TV und Beamer (#1955, TAB-527): wie lange ein Logo auf der TV-Ansicht zu sehen war.

Die TV-Seiten eines Turniers bzw. Events melden alle 30 Sekunden, welche Sponsoren seit der letzten Meldung wie viele
Sekunden im Bild waren - als Sponsor-Moment („Unser Partner“) oder als „Runde 2 präsentiert von“. Gespeichert wird nur
eine Summe je Sponsor, Wiener Tag, Turnier, Event und Art (``sponsor_airtime_daily``) - kein Gerät, keine IP, kein
Cookie. Laufen zwei Bildschirme gleichzeitig, zählen beide: die Zahl heißt deshalb „zusammengerechnet über alle
Bildschirme“.

Weil die Meldung ohne Anmeldung kommt (der TV ist ein öffentlicher Bildschirm), prüft der Server, was er kann, statt zu
schätzen: das Turnier bzw. Event gibt es, es ist nicht abgesagt und liegt nah am heutigen Tag; der Sponsor ist aktiv und
für den TV freigegeben; je Meldung höchstens 60 Sekunden; je Sponsor, Turnier/Event, Art und Tag höchstens 18 Stunden.
Das Event eines Turniers nimmt der Server aus dem Turnier, nie aus der Meldung.
"""
from __future__ import annotations

from datetime import timedelta

from services import sponsor_utils
from services.date_text import vienna_day
from services.dolibarr_policy import club_today

COLLECTION = "sponsor_airtime_daily"
KINDS = ("moment", "presented")
KIND_LABELS = {"moment": "Sponsor-Moment am TV", "presented": "„präsentiert von“ am TV"}
BEAT_SECONDS_MAX = 60
DAY_SECONDS_MAX = 18 * 3600
ITEMS_MAX = 10
# Wie weit der Tag eines Turniers/Events vom heutigen weg sein darf: Aufbau am Vortag, Siegerehrung am Tag danach.
DAY_SLACK = timedelta(days=1)
CLOSED_STATUSES = frozenset({"draft", "archived", "cancelled"})


def _near_today(doc: dict, today) -> bool:
    start = vienna_day(doc.get("start_date"))
    end = vienna_day(doc.get("end_date")) or start
    if start is None:
        return False
    return start - DAY_SLACK <= today <= max(start, end) + DAY_SLACK


async def scope_for(db, *, tournament_id: str | None, event_id: str | None, today) -> dict | None:
    """Turnier und Event, auf die eine Meldung zählt - oder ``None``, wenn die Meldung nicht glaubhaft ist."""
    if bool(tournament_id) == bool(event_id):
        return None
    if tournament_id:
        doc = await db.tournaments.find_one({"id": tournament_id}, {"_id": 0, "id": 1, "status": 1, "start_date": 1, "end_date": 1, "event_id": 1})
        if not doc or doc.get("status") in CLOSED_STATUSES or not _near_today(doc, today):
            return None
        return {"tournament_id": doc["id"], "event_id": doc.get("event_id") or None}
    doc = await db.events.find_one({"id": event_id}, {"_id": 0, "id": 1, "status": 1, "start_date": 1, "end_date": 1})
    if not doc or doc.get("status") in CLOSED_STATUSES or not _near_today(doc, today):
        return None
    return {"tournament_id": None, "event_id": doc["id"]}


async def tv_sponsor_ids(db, ids: list[str]) -> set[str]:
    """Welche der gemeldeten Sponsoren wirklich am TV laufen dürfen: aktiv und mit Haken „TV / Anzeige“."""
    rows = await db.sponsors.find({"id": {"$in": list(ids)}, "is_active": {"$ne": False}}, {"_id": 0}).to_list(len(ids) or 1)
    return {row["id"] for row in rows if sponsor_utils.shows(row, "show_on_tv")}


async def record(db, scope: dict, items: list[dict]) -> int:
    """Sekunden je Sponsor und Art aufaddieren - gedeckelt je Meldung und je Tag. Gibt die gezählten Sekunden zurück."""
    merged: dict[tuple[str, str], int] = {}
    for item in items[:ITEMS_MAX]:
        sponsor_id, kind = str(item.get("sponsor_id") or ""), str(item.get("kind") or "")
        seconds = int(item.get("seconds") or 0)
        if not sponsor_id or kind not in KINDS or seconds <= 0:
            continue
        merged[(sponsor_id, kind)] = min(BEAT_SECONDS_MAX, merged.get((sponsor_id, kind), 0) + seconds)
    if not merged:
        return 0
    allowed = await tv_sponsor_ids(db, sorted({sponsor_id for sponsor_id, _ in merged}))
    day = club_today()
    counted = 0
    for (sponsor_id, kind), seconds in merged.items():
        if sponsor_id not in allowed:
            continue
        key = {"sponsor_id": sponsor_id, "day": day, "tournament_id": scope["tournament_id"], "event_id": scope["event_id"], "kind": kind}
        current = await db[COLLECTION].find_one(key, {"_id": 0, "seconds": 1})
        room = DAY_SECONDS_MAX - int((current or {}).get("seconds") or 0)
        add = min(seconds, room)
        if add <= 0:
            continue
        await db[COLLECTION].update_one(key, {"$inc": {"seconds": add}}, upsert=True)
        counted += add
    return counted


async def totals(db, sponsor_id: str, *, start: str | None = None, end: str | None = None) -> dict:
    """Bildzeit eines Sponsors im Zeitraum: gesamt, je Art, je Turnier und je Event (Sekunden)."""
    query: dict = {"sponsor_id": sponsor_id}
    day: dict = {}
    if start:
        day["$gte"] = start
    if end:
        day["$lte"] = end
    if day:
        query["day"] = day
    rows = await db[COLLECTION].find(query, {"_id": 0}).to_list(20000)
    by_kind: dict[str, int] = {}
    by_tournament: dict[str, int] = {}
    by_event: dict[str, int] = {}
    for row in rows:
        seconds = int(row.get("seconds") or 0)
        by_kind[row.get("kind")] = by_kind.get(row.get("kind"), 0) + seconds
        if row.get("tournament_id"):
            by_tournament[row["tournament_id"]] = by_tournament.get(row["tournament_id"], 0) + seconds
        if row.get("event_id"):
            by_event[row["event_id"]] = by_event.get(row["event_id"], 0) + seconds
    first_day = min((str(row.get("day") or "") for row in rows), default=None)
    return {"seconds": sum(by_kind.values()), "by_kind": by_kind, "by_tournament": by_tournament, "by_event": by_event, "first_day": first_day}


def duration_text(seconds: int) -> str:
    """Leicht lesbar für Sponsoren, in der Form der Website (``formatDuration``, #1304): „2 Std. 15 Min.“, „12 Min.“,
    „unter 1 Min.“ - höchstens zwei Einheiten, nie „2 h“."""
    total = max(0, int(seconds))
    minutes = total // 60
    if minutes <= 0:
        return "unter 1 Min." if total > 0 else "0 Min."
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{rest} Min."
    return f"{hours} Std. {rest} Min." if rest else f"{hours} Std."
