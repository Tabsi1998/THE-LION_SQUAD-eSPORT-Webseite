"""Erinnerungen an den eigenen Dienst (#2635, Stufe 2) - Glocke und Push nach den Einstellungen (Thema „Dienstplan“), keine Mail.

- **Am Vortag** (Job ``duty_reminders_day``, täglich um ``DAY_BEFORE_HOUR`` Uhr Wiener Zeit): je Person und Event eine Nachricht mit
  allen Diensten des nächsten Wiener Kalendertags - auch in den Nächten der Zeitumstellung (der Tag hat 23 bzw. 25 Stunden).
- **Kurz vor Beginn** (Job ``duty_reminders_soon``, alle fünf Minuten): je Dienst eine Nachricht, wenn er in den nächsten
  ``SOON_MINUTES`` Minuten beginnt. Hat die Person direkt davor schon Dienst (Ende höchstens ``SOON_MINUTES`` Minuten vorher), kommt
  keine - sie ist ja schon da. Zeitkritisch (``meta.timely`` mit ``starts_at``): In der Ruhezeit kommt sie sofort, wenn der Dienst
  bis 2 Stunden nach dem Ende der Ruhezeit beginnt (``services/quiet_hours.py``) - sonst nach der Ruhezeit.

Erinnert wird an das, was die Person kennt: den veröffentlichten Stand (``published``) - einheitlich wie „Mein Dienst“ und der
Kalender (Review #2635). Wer veröffentlicht eingeteilt ist, wird erinnert, auch wenn die Leitung den Block danach entfernt oder
umgeteilt, aber noch nicht neu veröffentlicht hat; erst mit dem Veröffentlichen entfällt er. Nicht an Pausen, nicht bei abgesagten,
archivierten oder als Entwurf geführten Events. Je Erinnerung ein fester Schlüssel (``dedupe_key``): Plan, Person und Tag bzw. Block und sein Beginn -
zwei Läufe schicken nie doppelt, ein verschobener Dienst wird neu erinnert.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta, timezone

from models import now_utc
from services import duty_roster
from services.date_text import as_utc, format_clock
from services.duty_time import VIENNA
from services.log_safe import log_safe

logger = logging.getLogger("tls.duty_reminders")

KIND = "duty_reminder"
DAY_BEFORE_HOUR = 17
SOON_MINUTES = 60
SKIPPED_EVENT_STATUS = ("cancelled", "archived", "draft")
ROWS_MAX = 5000


def vienna_day_window(day: date) -> tuple[datetime, datetime]:
    """Ein Wiener Kalendertag als Zeitraum in UTC - 23 Stunden im März, 25 im Oktober."""
    start = datetime.combine(day, time(0, 0), tzinfo=VIENNA).astimezone(timezone.utc)
    end = datetime.combine(day + timedelta(days=1), time(0, 0), tzinfo=VIENNA).astimezone(timezone.utc)
    return start, end


async def _blocks(db, start: datetime, end: datetime) -> list[dict]:
    """Veröffentlichte Dienste mit Beginn in [start, end) - der veröffentlichte Stand samt Kennung des Blocks."""
    rows = await db.duty_shifts.find(
        {"published.user_id": {"$ne": None}, "published.start_at": {"$gte": start.isoformat(), "$lt": end.isoformat()}},
        {"_id": 0, "id": 1, "roster_id": 1, "event_id": 1, "published": 1},
    ).to_list(ROWS_MAX)
    out = []
    for row in rows:
        block = row.get("published") or {}
        moment = as_utc(block.get("start_at"))
        # Vergleich nach dem Moment, nicht nach dem Text - eine andere Schreibweise derselben Zeit zählt gleich.
        if block.get("kind", "duty") == "duty" and moment and start <= moment < end:
            out.append({**block, "id": row["id"], "roster_id": row["roster_id"], "event_id": row["event_id"]})
    return out


async def _context(db, blocks: list[dict]) -> tuple[dict[str, dict], dict[str, dict]]:
    """Events (nur geplante) und veröffentlichte Pläne zu den Blöcken."""
    event_ids = sorted({block["event_id"] for block in blocks})
    roster_ids = sorted({block["roster_id"] for block in blocks})
    events = {row["id"]: row for row in await db.events.find(
        {"id": {"$in": event_ids}, "status": {"$nin": list(SKIPPED_EVENT_STATUS)}},
        {"_id": 0, "id": 1, "name": 1, "slug": 1, "status": 1, "locations": 1}).to_list(len(event_ids) + 1)} if event_ids else {}
    rosters = {row["id"]: row for row in await db.duty_rosters.find(
        {"id": {"$in": roster_ids}, "published_version": {"$ne": None}},
        {"_id": 0, "id": 1, "published_areas": 1}).to_list(len(roster_ids) + 1)} if roster_ids else {}
    return events, rosters


def _where(block: dict, roster: dict, event: dict) -> str:
    """„Einlass (Haupteingang)“ - Bereich und Ort, nie Telefon oder Namen."""
    area = next((row for row in roster.get("published_areas") or [] if row.get("id") == block.get("area_id")), {}) or {}
    places = {str(place.get("key")): place.get("name") or place.get("city") or "" for place in event.get("locations") or []
              if isinstance(place, dict) and place.get("key")}
    spot = " · ".join(part for part in (places.get(area.get("location_key") or ""), area.get("place")) if part)
    name = area.get("name") or "Bereich"
    return f"{name} ({spot})" if spot else name


async def _send(db, user_id: str, event: dict, title: str, body: str, key: str, starts_at: str | None) -> bool:
    from services.user_notifications import create_user_notification

    meta = {"category": duty_roster.CATEGORY, "event_id": event["id"], "dedupe_key": key, "unique_dedupe": True, "importance": "important"}
    if starts_at:
        meta.update({"timely": True, "starts_at": starts_at})
    try:
        doc = await create_user_notification(user_id, f"{event.get('name') or 'Event'}: {title}", body[:900], duty_roster.notice_path(event),
                                             kind=KIND, meta=meta)
        return bool(doc)
    except Exception:
        logger.warning("Dienst-Erinnerung an %s nicht angelegt", log_safe(user_id), exc_info=True)
        return False


async def send_day_before(db, now: datetime | None = None) -> dict:
    """Am Vortag: je Person und Event eine Nachricht mit den Diensten des nächsten Wiener Tages."""
    current = (now or now_utc()).astimezone(timezone.utc)
    tomorrow = current.astimezone(VIENNA).date() + timedelta(days=1)
    start, end = vienna_day_window(tomorrow)
    blocks = await _blocks(db, start, end)
    events, rosters = await _context(db, blocks)
    grouped: dict[tuple[str, str], list[dict]] = {}
    for block in blocks:
        if block["event_id"] in events and block["roster_id"] in rosters:
            grouped.setdefault((block["roster_id"], block["user_id"]), []).append(block)
    active = {user["id"] for user in await duty_roster._recipients(db, {user_id for _roster, user_id in grouped})}
    sent = 0
    for (roster_id, user_id), own in sorted(grouped.items()):
        if user_id not in active:
            continue
        own.sort(key=lambda block: as_utc(block["start_at"]))
        event = events[own[0]["event_id"]]
        roster = rosters[roster_id]
        title, lines = day_before_text(own, roster, event)
        key = f"duty-remind-day:{roster_id}:{user_id}:{tomorrow.isoformat()}"
        sent += 1 if await _send(db, user_id, event, title, "; ".join(lines) + ". Alles weitere unter „Mein Dienst“.", key, None) else 0
    return {"day": tomorrow.isoformat(), "people": len(grouped), "sent": sent}


# Ein Dienst, der vor dieser Stunde beginnt, liegt am Vorabend „heute Nacht“, nicht „morgen“ (Review #2635).
NIGHT_UNTIL_HOUR = 6


def day_before_text(own: list[dict], roster: dict, event: dict) -> tuple[str, list[str]]:
    """Titel und Zeilen der Erinnerung am Vortag: „Morgen hast du Dienst“, „Heute Nacht um 00:30 hast du Dienst“ oder - gemischt -
    „Heute Nacht und morgen hast du 2 Dienste“ mit „heute Nacht“/„morgen“ vor jeder Zeile."""
    night = [as_utc(block["start_at"]).astimezone(VIENNA).hour < NIGHT_UNTIL_HOUR for block in own]
    plain = [f"{format_clock(block['start_at'])}–{format_clock(block['end_at'])} {_where(block, roster, event)}" for block in own]
    count = len(own)
    if all(night):
        title = f"Heute Nacht um {format_clock(own[0]['start_at'])} hast du Dienst" if count == 1 else f"Heute Nacht hast du {count} Dienste"
        return title, plain
    if not any(night):
        return ("Morgen hast du Dienst" if count == 1 else f"Morgen hast du {count} Dienste"), plain
    lines = [f"{'heute Nacht' if is_night else 'morgen'} {line}" for is_night, line in zip(night, plain)]
    return f"Heute Nacht und morgen hast du {count} Dienste", lines


async def send_soon(db, now: datetime | None = None) -> dict:
    """Kurz vor Beginn: je Dienst, der in den nächsten ``SOON_MINUTES`` Minuten beginnt, eine Nachricht - außer die Person hat
    direkt davor schon Dienst."""
    current = (now or now_utc()).astimezone(timezone.utc).replace(microsecond=0)
    lead = timedelta(minutes=SOON_MINUTES)
    # Ab „jetzt“ (eine Minute Spielraum für den Lauf selbst) bis eine Stunde voraus.
    blocks = await _blocks(db, current - timedelta(minutes=1), current + lead + timedelta(seconds=1))
    blocks = [block for block in blocks if current - timedelta(minutes=1) <= as_utc(block["start_at"]) <= current + lead]
    if not blocks:
        return {"due": 0, "sent": 0}
    events, rosters = await _context(db, blocks)
    users = sorted({block["user_id"] for block in blocks})
    # Was die Person direkt davor hat: veröffentlichte Dienste, die bis zu einer Stunde vor dem Beginn enden oder noch laufen.
    earlier = await db.duty_shifts.find(
        {"published.user_id": {"$in": users}, "published.end_at": {"$gte": (current - lead).isoformat()}},
        {"_id": 0, "id": 1, "published": 1}).to_list(ROWS_MAX)
    active = {user["id"] for user in await duty_roster._recipients(db, users)}
    sent = due = 0
    for block in sorted(blocks, key=lambda row: (as_utc(row["start_at"]), row["id"])):
        event, roster = events.get(block["event_id"]), rosters.get(block["roster_id"])
        if not event or not roster or block["user_id"] not in active:
            continue
        begins = as_utc(block["start_at"])
        if any(_on_duty_before(row, block, begins, lead) for row in earlier):
            continue
        due += 1
        title = f"Dein Dienst beginnt um {format_clock(begins)}"
        body = f"{format_clock(begins)}–{format_clock(block['end_at'])} {_where(block, roster, event)}. Alles weitere unter „Mein Dienst“."
        key = f"duty-remind-soon:{block['id']}:{begins.isoformat()}"
        sent += 1 if await _send(db, block["user_id"], event, title, body, key, begins.isoformat()) else 0
    return {"due": due, "sent": sent}


def _on_duty_before(row: dict, block: dict, begins: datetime, lead: timedelta) -> bool:
    other = row.get("published") or {}
    if row.get("id") == block["id"] or other.get("user_id") != block["user_id"] or other.get("kind", "duty") != "duty":
        return False
    start, end = as_utc(other.get("start_at")), as_utc(other.get("end_at"))
    return bool(start and end and start < begins and end >= begins - lead)
