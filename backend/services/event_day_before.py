"""Erinnerung am Tag vorher (#1676): Wer bei einem Event angemeldet ist, bekommt am Vortag eine kurze Nachricht mit Beginn,
Packliste und Anfahrt.

- **Wann**: Job ``event_day_before`` täglich um ``SEND_HOUR`` Uhr Wiener Zeit - für jedes Event, das am nächsten Wiener
  Kalendertag beginnt (auch in den Nächten der Zeitumstellung, wie ``duty_reminders``). Nur Events, bei denen die Verwaltung
  die Erinnerung eingeschaltet hat (``day_before.enabled``), nie abgesagte, archivierte oder Entwürfe.
- **An wen**: jede Anmeldung mit Konto, die dabei ist (``registered``, ``checked_in``) - nicht Warteliste, nicht an der Tür
  eingetragene Personen ohne Konto.
- **Was**: der Gruß der Verwaltung, die Packliste (``bring_along`` des Events und die Zeilen der Spiele, für die die Person -
  selbst oder mit ihrem Team - bei einem Turnier des Events angemeldet ist), der Ort und „Anfahrt und Parken“.
- **Wie**: Glocke, Push und Mail über das Thema „Turnier-Updates“ - die Person stellt es im Benachrichtigungs-Zentrum ein.
  Die Mail wird nie gesammelt: Eine Sammel-Mail käme nach dem Event.
- **Genau einmal**: Je Anmeldung hält ``day_before_sent`` den Schlüssel aus Event und Beginn; geschrieben wird bedingt, bevor
  etwas hinausgeht. Zwei Läufe (oder zwei Server) schicken nie doppelt, ein verschobenes Event wird neu erinnert.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from models import now_utc
from services.date_text import as_utc, format_clock
from services.duty_reminders import vienna_day_window
from services.duty_time import VIENNA
from services.event_locations import address_line
from services.log_safe import log_safe

logger = logging.getLogger("tls.events.day_before")

KIND = "event_day_before"
TEMPLATE = "event_registration"
CATEGORY = "tournament_updates"
SEND_HOUR = 17
ACTIVE = ("registered", "checked_in")
SKIPPED_EVENT_STATUS = ("draft", "cancelled", "archived")
ACTIVE_TOURNAMENT_STATES = ("pending", "approved", "checked_in")
TEXT_MAX = 500
GAMES_MAX = 12
ITEMS_MAX = 8
ITEM_LENGTH = 80
ROWS_MAX = 5000


class DayBeforeError(ValueError):
    pass


def _clean(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def normalize(raw) -> dict | None:
    """Die Einstellung aus der Maske: Texte gekürzt geprüft, je Spiel höchstens eine Liste, leere Zeilen fallen weg."""
    if raw is None:
        return None
    if hasattr(raw, "model_dump"):
        raw = raw.model_dump()
    if not isinstance(raw, dict):
        raise DayBeforeError("Die Erinnerung am Tag vorher kommt als Objekt.")
    out: dict = {"enabled": bool(raw.get("enabled"))}
    for field, label in (("message", "Der Gruß"), ("arrival", "„Anfahrt und Parken“")):
        text = str(raw.get(field) or "").strip()
        if len(text) > TEXT_MAX:
            raise DayBeforeError(f"{label} hat höchstens {TEXT_MAX} Zeichen.")
        out[field] = text
    packing: list[dict] = []
    seen: set[str] = set()
    for entry in raw.get("packing") or []:
        if hasattr(entry, "model_dump"):
            entry = entry.model_dump()
        game_id = _clean((entry or {}).get("game_id"))
        items = [_clean(item) for item in (entry or {}).get("items") or [] if _clean(item)]
        if not game_id or not items:
            continue
        if game_id in seen:
            raise DayBeforeError("Je Spiel gibt es eine Packliste.")
        if len(items) > ITEMS_MAX:
            raise DayBeforeError(f"Eine Packliste hat höchstens {ITEMS_MAX} Zeilen.")
        if any(len(item) > ITEM_LENGTH for item in items):
            raise DayBeforeError(f"Eine Zeile der Packliste hat höchstens {ITEM_LENGTH} Zeichen.")
        seen.add(game_id)
        packing.append({"game_id": game_id, "items": items})
    if len(packing) > GAMES_MAX:
        raise DayBeforeError(f"Packlisten gibt es für höchstens {GAMES_MAX} Spiele.")
    out["packing"] = packing
    return out


def packing_list(event: dict, game_ids) -> list[str]:
    """„Mitbringen“ des Events, dann die Zeilen der eigenen Spiele - jede Sache nur einmal (ohne Groß und klein)."""
    wanted = set(game_ids or ())
    lines = list(event.get("bring_along") or [])
    for entry in (event.get("day_before") or {}).get("packing") or []:
        if entry.get("game_id") in wanted:
            lines.extend(entry.get("items") or [])
    out, seen = [], set()
    for line in lines:
        text = _clean(line)
        if text and text.casefold() not in seen:
            seen.add(text.casefold())
            out.append(text)
    return out


def reminder_text(event: dict, packing: list[str]) -> tuple[str, str]:
    """Titel und Text: „Morgen ist es so weit“ mit Beginn, Gruß, Packliste, Ort und Anfahrt - kurz und freundlich."""
    settings = event.get("day_before") or {}
    clock = format_clock(event.get("door_time") or event.get("start_date"))
    door = bool(event.get("door_time"))
    parts = [f"Morgen ist es so weit{f' – Einlass ab {clock}' if door and clock else f' – los geht es um {clock}' if clock else ''}."]
    if settings.get("message"):
        parts.append(settings["message"])
    if packing:
        parts.append(f"Pack ein: {', '.join(packing)}.")
    # Online gibt es weder Ort noch Anfahrt - auch wenn das Feld noch von früher gefüllt ist.
    if not event.get("is_online"):
        place = ", ".join(part for part in (_clean(event.get("location")), address_line(event)) if part)
        if place:
            parts.append(f"Ort: {place}.")
        if settings.get("arrival"):
            parts.append(f"Anfahrt und Parken: {settings['arrival']}")
    parts.append("Wir freuen uns auf dich!")
    return "Morgen ist es so weit", " ".join(parts)


def sent_key(event: dict) -> str:
    begins = as_utc(event.get("start_date"))
    return f"event-day-before:{event['id']}:{begins.isoformat() if begins else ''}"


async def _events_tomorrow(db, start: datetime, end: datetime) -> list[dict]:
    # Gröber suchen (Schreibweisen der Zeit), dann nach dem Moment vergleichen.
    rows = await db.events.find(
        {"day_before.enabled": True, "status": {"$nin": list(SKIPPED_EVENT_STATUS)},
         "start_date": {"$gte": (start - timedelta(days=1)).isoformat(), "$lt": (end + timedelta(days=1)).isoformat()}},
        {"_id": 0},
    ).to_list(500)
    return [row for row in rows if (moment := as_utc(row.get("start_date"))) and start <= moment < end]


async def _game_ids(db, event: dict, user_id: str) -> list[str]:
    """Die Spiele der Turniere des Events, für die die Person selbst oder mit einem ihrer Teams angemeldet ist."""
    from services.event_facts import team_ids

    tournaments = await db.tournaments.find({"event_id": event["id"]}, {"_id": 0, "id": 1, "game_id": 1}).to_list(200)
    by_id = {row["id"]: row.get("game_id") for row in tournaments if row.get("game_id")}
    if not by_id:
        return []
    teams = await team_ids(db, user_id)
    query = {"tournament_id": {"$in": sorted(by_id)}, "status": {"$in": list(ACTIVE_TOURNAMENT_STATES)},
             "$or": [{"user_id": user_id}] + ([{"team_id": {"$in": teams}}] if teams else [])}
    own = {row["tournament_id"] async for row in db.tournament_registrations.find(query, {"_id": 0, "tournament_id": 1})}
    return sorted({by_id[tournament_id] for tournament_id in own})


async def _remind(db, event: dict, registration: dict, key: str) -> bool:
    from services.notification_preferences import send_user_template
    from services.user_notifications import build_public_url, create_user_notification

    user = await db.users.find_one(
        {"id": registration["user_id"], "is_active": {"$ne": False}, "is_banned": {"$ne": True}, "anonymized_at": None},
        {"_id": 0, "id": 1, "email": 1, "display_name": 1, "username": 1, "notification_preferences": 1, "newsletter_consent": 1},
    )
    if not user:
        return False
    # Erst den Schlüssel setzen, dann senden: Ein zweiter Lauf findet ihn und schickt nichts.
    claimed = await db.event_registrations.update_one(
        {"id": registration["id"], "day_before_sent": {"$ne": key}}, {"$set": {"day_before_sent": key, "day_before_sent_at": now_utc().isoformat()}})
    if not claimed.modified_count:
        return False
    packing = packing_list(event, await _game_ids(db, event, user["id"]))
    title, body = reminder_text(event, packing)
    name = event.get("name") or "Event"
    path = f"/events/{event.get('slug') or event['id']}"
    meta = {"category": CATEGORY, "dedupe_key": f"{key}:{user['id']}", "unique_dedupe": True, "event_id": event["id"],
            "registration_id": registration["id"]}
    sent = await create_user_notification(user["id"], f"{title}: {name}", body[:900], url=path, kind=KIND, meta=meta)
    await send_user_template(
        user, TEMPLATE, CATEGORY, never_collect=True, dedupe_key=f"{key}:{user['id']}:mail",
        display_name=user.get("display_name") or user.get("username") or "", event_name=name,
        headline=title, detail=body, url=await build_public_url(path),
    )
    return bool(sent)


async def send_day_before(db, now: datetime | None = None) -> dict:
    """Am Vortag: je Anmeldung eines Events, das morgen (Wiener Tag) beginnt, genau eine Erinnerung."""
    current = (now or now_utc()).astimezone(timezone.utc)
    tomorrow = current.astimezone(VIENNA).date() + timedelta(days=1)
    start, end = vienna_day_window(tomorrow)
    events = await _events_tomorrow(db, start, end)
    sent = due = 0
    for event in sorted(events, key=lambda row: row["id"]):
        key = sent_key(event)
        registrations = await db.event_registrations.find(
            {"event_id": event["id"], "status": {"$in": list(ACTIVE)}, "user_id": {"$nin": [None, ""]}, "walk_in": {"$ne": True},
             "day_before_sent": {"$ne": key}},
            {"_id": 0, "id": 1, "user_id": 1},
        ).to_list(ROWS_MAX)
        for registration in registrations:
            due += 1
            try:
                sent += 1 if await _remind(db, event, registration, key) else 0
            except Exception:  # noqa: BLE001 - eine Person hält nie die übrigen auf
                logger.warning("Event %s: Erinnerung am Vortag nicht verschickt", log_safe(event.get("id")), exc_info=True)
    return {"day": tomorrow.isoformat(), "events": len(events), "due": due, "sent": sent}
