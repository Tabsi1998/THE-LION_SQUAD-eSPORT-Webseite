"""Auslöser am Server für Erfolge, die bisher nur ein Client-Signal kannten - und das schickte niemand.

- **App-Nutzer** (``app_open``): ein Tag mit der LionsAPP zählt, sobald die App sich anmeldet, ihre Sitzung erneuert oder
  ``/auth/me`` fragt (beim Start und beim Zurückkehren in den Vordergrund). Erkannt wird die App am Zugang per
  ``Authorization: Bearer`` ohne die Kanal-Kopfzeile der Website. Rückwirkend zählen die Tage, an denen die App ihre
  Sitzung erneuert hat (``refresh_tokens`` und ``auth_sessions`` mit ``client: mobile``) - beim ersten App-Tag werden sie
  in das Signal übernommen, damit sie nach dem Ablauf der Sitzungsdaten nicht verloren gehen.
- **Mitgliedskarte** (``member_card_added``): die eigene, gültige Karte abgerufen - in der App („Verein → Karte“) oder auf
  der Website („Meine Mitgliedschaft“). Einmal reicht.
- **Kalender im Griff** (``calendar_used``): ein Kalender hat den persönlichen Abo-Link zum ersten Mal abgerufen.

Die Signale setzt nur der Server (``SIGNAL_RULES[...]["server"]``) - ein Client kann sie nicht mehr melden. Ein Fehler hier
hält weder Anmeldung noch Karte noch Kalender auf.
"""
from __future__ import annotations

import logging

from database import get_db
from models import now_utc
from services.achievement_core import SIGNALS, VIENNA
from services.log_safe import log_safe

logger = logging.getLogger("tls.achievements.triggers")

APP_CLIENT = "mobile"
APP_SIGNAL = "app_open"
MEMBER_CARD_SIGNAL = "member_card_added"
CALENDAR_SIGNAL = "calendar_used"

# Je Prozess und Tag höchstens ein Blick in die Datenbank für den App-Tag (wie der Tagesbonus in services/xp.py).
_app_seen: dict[str, str] = {}
_APP_SEEN_MAX = 20000


def reset_memo() -> None:
    """Für Tests: den Tagesmerker leeren."""
    _app_seen.clear()


def is_app_request(request) -> bool:
    """Kommt die Anfrage aus der LionsAPP? Die Website schickt immer ``X-LSW-Channel: web`` und meldet sich per Cookie an;
    die App schickt keinen Kanal und ihr Zugangs-Token im Kopf."""
    from services.news_channels import request_channel

    headers = getattr(request, "headers", None) or {}
    auth = str(headers.get("Authorization") or headers.get("authorization") or "")
    return request_channel(request) == "app" and auth.startswith("Bearer ")


def vienna_day(value) -> str | None:
    """Der Tag (Wien) eines gespeicherten Zeitpunkts - ``None`` ohne gültigen Wert."""
    from services.date_text import as_utc

    moment = as_utc(value)
    return moment.astimezone(VIENNA).date().isoformat() if moment else None


async def app_session_days(db, user_id: str) -> set[str]:
    """Die Tage (Wien), an denen die App eine Sitzung begonnen, erneuert oder benutzt hat - aus den Sitzungsdaten der App.
    Erneuerte Zugänge stehen bis zu ihrem Ablauf in ``refresh_tokens`` (je Erneuerung eine Zeile), ``auth_sessions`` kennt
    je Gerät Beginn und letzte Aktivität."""
    days: set[str] = set()
    async for row in db.refresh_tokens.find({"user_id": user_id, "client": APP_CLIENT}, {"_id": 0, "created_at": 1}):
        day = vienna_day(row.get("created_at"))
        if day:
            days.add(day)
    async for row in db.auth_sessions.find({"user_id": user_id, "client": APP_CLIENT}, {"_id": 0, "created_at": 1, "last_active": 1}):
        for field in ("created_at", "last_active"):
            day = vienna_day(row.get(field))
            if day:
                days.add(day)
    return days


async def _queue(user_id: str, reason: str, sources: set[str]) -> None:
    from services.achievement_queue import request_evaluation

    await request_evaluation([user_id], reason, sources=sources)


async def note_app_day(user_id: str | None) -> bool:
    """Heute die App genutzt: den Tag zählen, die bisherigen App-Tage aus den Sitzungen übernehmen und auswerten lassen.
    Liefert True, wenn der Tag neu gezählt wurde."""
    if not user_id:
        return False
    today = now_utc().astimezone(VIENNA).date().isoformat()
    if _app_seen.get(user_id) == today:
        return False
    if len(_app_seen) > _APP_SEEN_MAX:
        _app_seen.clear()
    _app_seen[user_id] = today
    try:
        from services import achievement_counters as counters

        db = get_db()
        result = await counters.record_signal(user_id, APP_SIGNAL, 1, trusted=True)
        history = await app_session_days(db, user_id)
        if history:
            # $max: ein schon gezählter Tag bleibt, wie er ist - nichts zählt doppelt.
            await db[SIGNALS].update_one({"user_id": user_id, "name": APP_SIGNAL}, {"$max": {f"days.{day}": 1 for day in sorted(history)}})
        if result.get("accepted"):
            await _queue(user_id, "app_open", {"signal"})
        return bool(result.get("accepted"))
    except Exception:  # noqa: BLE001 - der App-Tag darf Anmeldung und Start nie aufhalten
        _app_seen.pop(user_id, None)
        logger.warning("[achievements] app day not noted for %s", log_safe(user_id), exc_info=True)
        return False


async def _note_once(user_id: str | None, name: str, reason: str, sources: set[str]) -> bool:
    """Ein Signal, das einmal reicht: nur, wenn es noch nicht gezählt ist."""
    if not user_id:
        return False
    try:
        from services import achievement_counters as counters

        db = get_db()
        if await db[SIGNALS].find_one({"user_id": user_id, "name": name, "count": {"$gt": 0}}, {"_id": 0, "name": 1}):
            return False
        result = await counters.record_signal(user_id, name, 1, trusted=True)
        if result.get("accepted"):
            await _queue(user_id, reason, sources)
        return bool(result.get("accepted"))
    except Exception:  # noqa: BLE001 - Karte und Kalender gehen auch ohne Erfolg
        logger.warning("[achievements] %s not noted for %s", name, log_safe(user_id), exc_info=True)
        return False


async def note_member_card(user_id: str | None) -> bool:
    """Die eigene, gültige Mitgliedskarte wurde abgerufen (App oder Website)."""
    return await _note_once(user_id, MEMBER_CARD_SIGNAL, "member_card", {"club"})


async def note_calendar_subscribed(user_id: str | None) -> bool:
    """Ein Kalender hat den persönlichen Abo-Link zum ersten Mal abgerufen."""
    return await _note_once(user_id, CALENDAR_SIGNAL, "calendar_feed", {"signal"})
