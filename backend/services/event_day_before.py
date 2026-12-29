"""Erinnerung am Tag vorher (#1676): Wer bei einem Event angemeldet ist, bekommt am Vortag eine kurze Nachricht mit Beginn,
Packliste und Anfahrt.

- **Wann**: Job ``event_day_before`` täglich um ``SEND_HOUR`` Uhr Wiener Zeit - für jedes Event, das am nächsten Wiener
  Kalendertag beginnt (auch in den Nächten der Zeitumstellung, wie ``duty_reminders``). Nur Events, bei denen die Verwaltung
  die Erinnerung eingeschaltet hat (``day_before.enabled``), nie abgesagte, archivierte oder Entwürfe.
- **An wen**: jede Anmeldung mit Konto, die dabei ist (``registered``, ``checked_in``), und alle, die bei einem Turnier des
  Events spielen - selbst oder im Team (mit Aufstellung die Aufgestellten), auch wenn sie beim Event selbst auf der
  Warteliste stehen. Wer nur auf der Warteliste steht und kein Turnier spielt, bekommt nichts - ebenso an der Tür eingetragene
  Personen ohne Konto und gesperrte oder gelöschte Konten.
- **Was**: der Gruß der Verwaltung, die Packliste (``bring_along`` des Events und die Zeilen der Spiele, für die die Person -
  selbst oder mit ihrem Team - bei einem Turnier des Events angemeldet ist), der Ort und „Anfahrt und Parken“.
- **Wie**: Glocke, Push und Mail über das Thema „Turnier-Updates“ - die Person stellt es im Benachrichtigungs-Zentrum ein.
  Wichtig wie die Dienst-Erinnerung, eigene Mail-Vorlage ``event_day_before``. Die Mail wird nie gesammelt: Eine Sammel-Mail
  käme nach dem Event. Abgesagte, archivierte und Entwurfs-Turniere zählen nicht.
- **Genau einmal**: Je Person und Termin ein Vermerk in ``event_day_before_sent``, dessen Kennung aus Event, Beginn und Person
  besteht; angelegt wird er, bevor etwas hinausgeht, und 14 Tage nach Beginn von der Datenbank gelöscht (``expires_at``).
  Zwei Läufe (oder zwei Server) schicken nie doppelt, wer bei Event und Turnier angemeldet ist, bekommt eine Nachricht,
  ein verschobenes Event wird neu erinnert. Scheitert danach das Senden, gibt
  es keinen zweiten Versuch - lieber eine zu wenig als eine doppelt.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from pymongo.errors import DuplicateKeyError

from models import now_utc
from services.date_text import as_utc, format_clock
from services.duty_reminders import vienna_day_window
from services.duty_time import VIENNA
from services.event_locations import address_line
from services.log_safe import log_safe

logger = logging.getLogger("tls.events.day_before")

KIND = "event_day_before"
TEMPLATE = "event_day_before"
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
# Je Person und Termin ein Vermerk mit eindeutiger Kennung - auch für alle, die nur bei einem Turnier des Events angemeldet sind.
CLAIMS = "event_day_before_sent"
CLAIM_DAYS = 14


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


def claim_expiry(event: dict) -> datetime:
    """Bis wann der Merker bleibt: 14 Tage nach Beginn - lange genug gegen Doppelversand, danach löscht ihn die Datenbank."""
    return (as_utc(event.get("start_date")) or now_utc()) + timedelta(days=CLAIM_DAYS)


async def _events_tomorrow(db, start: datetime, end: datetime) -> list[dict]:
    # Gröber suchen (Schreibweisen der Zeit), dann nach dem Moment vergleichen.
    rows = await db.events.find(
        {"day_before.enabled": True, "status": {"$nin": list(SKIPPED_EVENT_STATUS)},
         "start_date": {"$gte": (start - timedelta(days=1)).isoformat(), "$lt": (end + timedelta(days=1)).isoformat()}},
        {"_id": 0},
    ).to_list(500)
    return [row for row in rows if (moment := as_utc(row.get("start_date"))) and start <= moment < end]


async def _audience(db, event: dict, key: str) -> dict[str, set[str]]:
    """Wer morgen dabei ist, mit den eigenen Spielen: die Anmeldungen des Events und die Spieler der Turniere des Events
    (selbst oder im Team, mit Aufstellung die Aufgestellten). Wer schon erinnert ist, fällt weg."""
    from services.match_audience import playing_ids, teams_by_id

    people: dict[str, set[str]] = {}
    async for row in db.event_registrations.find(
            {"event_id": event["id"], "status": {"$in": list(ACTIVE)}, "user_id": {"$nin": [None, ""]}, "walk_in": {"$ne": True}},
            {"_id": 0, "user_id": 1}):
        people.setdefault(row["user_id"], set())
    from services.tournament_notices import SKIPPED_TOURNAMENT_STATUSES

    # Abgesagte, archivierte und Entwurfs-Turniere zählen nicht - wie bei den Turnier-Hinweisen.
    tournaments = await db.tournaments.find({"event_id": event["id"], "status": {"$nin": list(SKIPPED_TOURNAMENT_STATUSES)}},
                                            {"_id": 0, "id": 1, "game_id": 1}).to_list(200)
    games = {row["id"]: row.get("game_id") or "" for row in tournaments if row.get("id")}
    if games:
        registrations = await db.tournament_registrations.find(
            {"tournament_id": {"$in": sorted(games)}, "status": {"$in": list(ACTIVE_TOURNAMENT_STATES)}}, {"_id": 0},
        ).to_list(ROWS_MAX)
        teams = await teams_by_id(db, registrations)
        for registration in registrations:
            game_id = games.get(registration.get("tournament_id"))
            for user_id in playing_ids(registration, teams.get(registration.get("team_id") or "")):
                bucket = people.setdefault(user_id, set())
                if game_id:
                    bucket.add(game_id)
    if not people:
        return {}
    done = {row["user_id"] async for row in db[CLAIMS].find({"key": key, "user_id": {"$in": sorted(people)}}, {"_id": 0, "user_id": 1})}
    return {user_id: own for user_id, own in people.items() if user_id not in done}


async def _remind(db, event: dict, user: dict, game_ids, key: str) -> bool:
    from services.notification_preferences import send_user_template
    from services.user_notifications import build_public_url, create_user_notification

    # Erst den Vermerk anlegen, dann senden: Die Kennung ist eindeutig, ein zweiter Lauf (oder Server) scheitert daran.
    try:
        await db[CLAIMS].insert_one({"_id": f"{key}:{user['id']}", "key": key, "event_id": event["id"], "user_id": user["id"],
                                     "sent_at": now_utc().isoformat(), "expires_at": claim_expiry(event)})
    except DuplicateKeyError:
        return False
    title, body = reminder_text(event, packing_list(event, game_ids))
    name = event.get("name") or "Event"
    path = f"/events/{event.get('slug') or event['id']}"
    meta = {"category": CATEGORY, "dedupe_key": f"{key}:{user['id']}", "unique_dedupe": True, "event_id": event["id"]}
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
    from services.event_changes import _recipients

    sent = due = 0
    for event in sorted(events, key=lambda row: row["id"]):
        key = sent_key(event)
        audience = await _audience(db, event, key)
        for user in await _recipients(db, list(audience)):
            due += 1
            try:
                sent += 1 if await _remind(db, event, user, audience[user["id"]], key) else 0
            except Exception:  # noqa: BLE001 - eine Person hält nie die übrigen auf
                logger.warning("Event %s: Erinnerung am Vortag nicht verschickt", log_safe(event.get("id")), exc_info=True)
    return {"day": tomorrow.isoformat(), "events": len(events), "due": due, "sent": sent}
