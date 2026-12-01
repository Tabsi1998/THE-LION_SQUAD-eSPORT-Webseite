"""Auslöser am Server für Erfolge, die bisher nur ein Client-Signal kannten - und das schickte niemand.

- **App-Nutzer** (``app_open``): ein Tag mit der LionsAPP zählt, sobald die App sich anmeldet, ihre Sitzung erneuert oder
  ``/auth/me`` fragt (beim Start und beim Zurückkehren in den Vordergrund). Bei ``/auth/me`` zählt nur eine Anfrage, die
  über eine Sitzung der App angemeldet ist (``is_app_session``) - Kopfzeilen allein reichen nicht. Rückwirkend zählen die
  Tage, an denen die App ihre Sitzung erneuert hat (``refresh_tokens`` und ``auth_sessions`` mit ``client: mobile``) - beim
  ersten App-Tag werden sie in das Signal übernommen (Tage und Zahl stimmig), damit sie nach dem Ablauf der Sitzungsdaten
  nicht verloren gehen.
- **Mitgliedskarte** (``member_card_added``): die eigene, gültige Karte abgerufen - in der App („Verein → Karte“) oder auf
  der Website („Meine Mitgliedschaft“). Einmal reicht.
- **Kalender im Griff** und **Kalender-Stammgast** (``calendar_used``, #2691): jeder Tag (Wien), an dem ein Kalender den
  persönlichen Abo-Link abruft - gespeichert wird nur der Tag, keine Adresse und kein Programm. Der erste Tag reicht für
  „Kalender im Griff“, die Zahl der Tage zählt für „Kalender-Stammgast“. Je Prozess und Tag höchstens ein Blick in die
  Datenbank, auch wenn eine Kalender-App stündlich fragt.
- **Rückblick** (``year_review_opened``, #2691): der eigene Jahresrückblick wurde im Zeitraum geöffnet.

Die Signale setzt nur der Server (``SIGNAL_RULES[...]["server"]``) - ein Client kann sie nicht mehr melden. Ein Fehler hier
hält weder Anmeldung noch Karte, Kalender oder Rückblick auf.
"""
from __future__ import annotations

import logging

from database import get_db
from models import now_utc
from services.achievement_core import SIGNALS, VIENNA
from services.app_sessions import APP_CLIENT, app_session_days  # noqa: F401 - hier weiter erreichbar
from services.log_safe import log_safe

logger = logging.getLogger("tls.achievements.triggers")

APP_SIGNAL = "app_open"
MEMBER_CARD_SIGNAL = "member_card_added"
CALENDAR_SIGNAL = "calendar_used"
YEAR_REVIEW_SIGNAL = "year_review_opened"

# Je Prozess und Tag höchstens ein Blick in die Datenbank für den App-Tag (wie der Tagesbonus in services/xp.py).
_app_seen: dict[str, str] = {}
_APP_SEEN_MAX = 20000
# Dasselbe für den Abruf des Kalender-Links (#2691): Kalender-Apps fragen oft mehrmals am Tag.
_calendar_seen: dict[str, str] = {}
# Je Prozess und Sitzung höchstens ein Blick, ob sie aus der App kommt - eine Sitzung wechselt ihre Herkunft nie. So
# kostet /auth/me aus dem Web nach dem ersten Aufruf keine zusätzliche Abfrage mehr.
_session_from_app: dict[tuple[str, str], bool] = {}
_SESSION_MEMO_MAX = 20000


def reset_memo() -> None:
    """Für Tests: die Merker leeren."""
    _app_seen.clear()
    _session_from_app.clear()
    _calendar_seen.clear()


def _today() -> str:
    return now_utc().astimezone(VIENNA).date().isoformat()


async def is_app_session(request, user_id: str | None) -> bool:
    """Zählt diese Anfrage als App-Tag - kommt sie aus der LionsAPP? Entscheidend ist das Zugangs-Token, mit dem die Anfrage
    tatsächlich angemeldet ist (Cookie vor Kopfzeile, wie ``auth.get_current_user``): Es muss gültig sein, dieser Person
    gehören und zu einer Sitzung, die die App angelegt hat (``auth_sessions.client == "mobile"`` über die Sitzungsfamilie,
    bei alten Tokens ``refresh_tokens`` über die Kennung). Kopfzeilen allein - ein beliebiges ``Bearer``, kein Kanal -
    zählen nicht.

    Ohne Datenbank geht es, wenn der Tag heute schon gezählt ist (dann False: nichts mehr zu tun) oder die Sitzung in diesem
    Prozess schon geprüft wurde."""
    if not user_id or _app_seen.get(user_id) == _today():
        return False
    from fastapi import HTTPException

    from auth import _decode, _extract_token

    # Wie alles hier: Ein Fehler (ungewöhnliche Anfrage, Datenbank) hält die Anmeldung nie auf - dann zählt der Tag nicht.
    try:
        token = _extract_token(request)
        if not token:
            return False
        try:
            payload = _decode(token)
        except HTTPException:
            return False
        if payload.get("type") != "access" or payload.get("sub") != user_id:
            return False
        family = payload.get("fam")
        key = (user_id, f"fam:{family}" if family else f"sid:{payload.get('sid')}")
        if key in _session_from_app:
            return _session_from_app[key]
        db = get_db()
        if family:
            row = await db.auth_sessions.find_one({"family_id": family, "user_id": user_id}, {"_id": 0, "client": 1})
        else:
            row = await db.refresh_tokens.find_one({"jti": payload.get("sid"), "user_id": user_id}, {"_id": 0, "client": 1})
        from_app = (row or {}).get("client") == APP_CLIENT
        if len(_session_from_app) > _SESSION_MEMO_MAX:
            _session_from_app.clear()
        _session_from_app[key] = from_app
        return from_app
    except Exception:  # noqa: BLE001 - der App-Tag darf /auth/me nie aufhalten
        logger.warning("[achievements] app session not checked for %s", log_safe(user_id), exc_info=True)
        return False


async def _queue(user_id: str, reason: str, sources: set[str]) -> None:
    from services.achievement_queue import request_evaluation

    await request_evaluation([user_id], reason, sources=sources)


async def _take_over_history(db, user_id: str) -> None:
    """Die App-Tage aus den Sitzungen in das Signal übernehmen: fehlende Tage kommen mit 1 dazu, gezählte bleiben, und die
    Zahl (``count``) ist danach die Summe der Tage - so stimmen Tage und Zahl auch in der Datenauskunft überein."""
    history = await app_session_days(db, user_id)
    doc = await db[SIGNALS].find_one({"user_id": user_id, "name": APP_SIGNAL}, {"_id": 0, "days": 1}) or {}
    days = dict(doc.get("days") or {})
    missing = sorted(day for day in history if day not in days)
    if not missing:
        return
    days.update({day: 1 for day in missing})
    await db[SIGNALS].update_one({"user_id": user_id, "name": APP_SIGNAL},
                                 {"$set": {"days": days, "count": sum(int(value or 0) for value in days.values())}})


async def note_app_day(user_id: str | None) -> bool:
    """Heute die App genutzt: den Tag zählen, die bisherigen App-Tage aus den Sitzungen übernehmen und auswerten lassen.
    Liefert True, wenn der Tag neu gezählt wurde."""
    if not user_id:
        return False
    today = _today()
    if _app_seen.get(user_id) == today:
        return False
    if len(_app_seen) > _APP_SEEN_MAX:
        _app_seen.clear()
    _app_seen[user_id] = today
    try:
        from services import achievement_counters as counters

        db = get_db()
        result = await counters.record_signal(user_id, APP_SIGNAL, 1, trusted=True)
        await _take_over_history(db, user_id)
        if result.get("accepted"):
            await _queue(user_id, "app_open", {"signal"})
        return bool(result.get("accepted"))
    except Exception:  # noqa: BLE001 - der App-Tag darf Anmeldung und Start nie aufhalten
        _app_seen.pop(user_id, None)
        logger.warning("[achievements] app day not noted for %s", log_safe(user_id), exc_info=True)
        return False


async def _counted(db, user_id: str, name: str) -> bool:
    return bool(await db[SIGNALS].find_one({"user_id": user_id, "name": name, "count": {"$gt": 0}}, {"_id": 0, "name": 1}))


async def note_member_card(user_id: str | None) -> bool:
    """Die eigene, gültige Mitgliedskarte wurde abgerufen (App oder Website). Einmal reicht."""
    if not user_id:
        return False
    try:
        from services import achievement_counters as counters

        if await _counted(get_db(), user_id, MEMBER_CARD_SIGNAL):
            return False
        result = await counters.record_signal(user_id, MEMBER_CARD_SIGNAL, 1, trusted=True)
        if result.get("accepted"):
            await _queue(user_id, "member_card", {"club"})
        return bool(result.get("accepted"))
    except Exception:  # noqa: BLE001 - die Karte geht auch ohne Erfolg
        logger.warning("[achievements] member card not noted for %s", log_safe(user_id), exc_info=True)
        return False


async def note_calendar_day(user_id: str | None) -> bool:
    """Ein Kalender hat den persönlichen Abo-Link abgerufen: den Tag zählen (Kalender im Griff, Kalender-Stammgast).
    Liefert True, wenn der Tag neu gezählt wurde - ein zweiter Abruf am selben Tag zählt nicht."""
    if not user_id:
        return False
    today = _today()
    if _calendar_seen.get(user_id) == today:
        return False
    if len(_calendar_seen) > _APP_SEEN_MAX:
        _calendar_seen.clear()
    _calendar_seen[user_id] = today
    try:
        from services import achievement_counters as counters

        result = await counters.record_signal(user_id, CALENDAR_SIGNAL, 1, trusted=True)
        if result.get("accepted"):
            await _queue(user_id, "calendar_feed", {"signal"})
        return bool(result.get("accepted"))
    except Exception:  # noqa: BLE001 - der Kalender geht auch ohne Erfolg
        _calendar_seen.pop(user_id, None)
        logger.warning("[achievements] calendar not noted for %s", log_safe(user_id), exc_info=True)
        return False


async def note_year_review(user_id: str | None) -> bool:
    """Der eigene Jahresrückblick wurde im Zeitraum geöffnet (Rückblick). Je Tag einmal; das Jahr steckt im Tag."""
    if not user_id:
        return False
    try:
        from services import achievement_counters as counters

        result = await counters.record_signal(user_id, YEAR_REVIEW_SIGNAL, 1, trusted=True)
        if result.get("accepted"):
            await _queue(user_id, "year_review", {"signal"})
        return bool(result.get("accepted"))
    except Exception:  # noqa: BLE001 - der Rückblick geht auch ohne Erfolg
        logger.warning("[achievements] year review not noted for %s", log_safe(user_id), exc_info=True)
        return False
