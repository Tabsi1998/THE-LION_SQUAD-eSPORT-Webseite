"""Expo push notification delivery for the native mobile app."""
from __future__ import annotations

import hashlib
import logging
from datetime import timedelta
from typing import Any

import httpx

from database import get_db
from models import now_utc

logger = logging.getLogger("tls.push_notifications")

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"
EXPO_RECEIPTS_URL = "https://exp.host/--/api/v2/push/getReceipts"
RECEIPT_RECHECK_AFTER_MINUTES = 10


def _is_expo_token(token: str | None) -> bool:
    value = str(token or "")
    return value.startswith("ExponentPushToken[") or value.startswith("ExpoPushToken[")


# Android-Kanäle (#1138): jede Benachrichtigungsart in genau einem Kanal - die Liste steht hier und nur hier. Die App
# legt dieselben Kanäle an (mobile/src/notifications/channels.ts). Aufteilung des Betreibers vom 07.10.2026:
# lion_calls „Aufrufe & Spielstart“ (wichtig, mit Gong), lion_tournaments „Turniere & Events“, lion_chats „Chats“,
# lion_club „Verein“, lion_achievements „Erfolge“.
FALLBACK_CHANNEL = "lion_club"
PUSH_CHANNELS = {
    # Aufruf, „Match startet jetzt“, Erinnerung vor dem Spiel; für die Turnierleitung „Braucht Aufmerksamkeit“.
    "match_call": "lion_calls",
    "match_station": "lion_calls",
    "match_reminder": "lion_calls",
    "match_attention": "lion_calls",
    # Antwortfrist eines Terminvorschlags abgelaufen (#1552): Turnierleitung legt den Termin fest.
    "schedule_escalation": "lion_tournaments",
    # Terminvorschlag, Antwort oder Zurückziehen der anderen Seite (#2110) - wie „Ergebnis gemeldet“.
    "match_schedule": "lion_tournaments",
    # Team am Spieltag (#1192): „Bist du schon da?“ von der Teamleitung - ein Ruf zum Antreten.
    "team_presence_nudge": "lion_calls",
    # Check-in, Ergebnisse, Turnier-Updates, Gewinne, Event-Hinweise, „Wie war …?“ nach Turnier oder Event.
    "tournament_checkin": "lion_tournaments",
    "tournament_registration": "lion_tournaments",
    "tournament_finished": "lion_tournaments",
    "tournament_cancelled": "lion_tournaments",
    "tournament_staff": "lion_tournaments",
    # Rundnachricht der Liga-Leitung (E.4, Nr. 153).
    "league_broadcast": "lion_tournaments",
    # Belohnungen der Liga (F.4, #2214): neu bekommen oder verloren - wie Erfolge.
    "league_reward": "lion_achievements",
    # Hinweis der Turnierleitung (#1166).
    "tournament_notice": "lion_tournaments",
    # Weiter, ausgeschieden, Turnierbaum da, Pause (#1209).
    "tournament_progress": "lion_tournaments",
    "tournament_bracket": "lion_tournaments",
    "tournament_pause": "lion_tournaments",
    # Anmeldung offen für ein gewähltes Spiel (#3298).
    "tournament_opening": "lion_tournaments",
    # Lauf unvollständig (#2044) an die Turnierleitung - bisher ohne Thema im Rückfall-Kanal „Verein“.
    "tournament_heat_rebuild": "lion_tournaments",
    "match_result": "lion_tournaments",
    "match_report": "lion_tournaments",
    "match_dispute": "lion_tournaments",
    "prize_pending": "lion_tournaments",
    # Gewinn bereit, abgeholt, verfallen (#2123, ER3) - bisher nur per Mail.
    "prize_status": "lion_tournaments",
    "f1_prize": "lion_tournaments",
    "f1_prize_reminder": "lion_tournaments",
    "event_member": "lion_tournaments",
    "event_board": "lion_tournaments",
    "event_message": "lion_tournaments",
    "event_registration": "lion_tournaments",
    # Abstimmung am Event endet bald (#2618).
    "event_poll_reminder": "lion_tournaments",
    # Erinnerung am Tag vorher (#1676): Beginn, Packliste und Anfahrt.
    "event_day_before": "lion_tournaments",
    # Fotos vom Event (#1185) und Bescheid zu eingesandten Fotos (#1186).
    "gallery_event": "lion_tournaments",
    "gallery_member": "lion_tournaments",
    "gallery_submission": "lion_club",
    "access_link_invite": "lion_tournaments",
    "feedback_request": "lion_tournaments",
    # Direkt-, Team-, Turnier- und Match-Chat, Erwähnungen, Freundschafts- und Team-Einladungen.
    "direct_message": "lion_chats",
    "team_chat_message": "lion_chats",
    "team_chat_mention": "lion_chats",
    "tournament_chat_message": "lion_chats",
    "tournament_chat_mention": "lion_chats",
    "match_chat_message": "lion_chats",
    "match_chat_mention": "lion_chats",
    "news_mention": "lion_chats",
    "friend_request": "lion_chats",
    "friend_accept": "lion_chats",
    "team_invite": "lion_chats",
    "team_invite_accepted": "lion_chats",
    "team_invite_declined": "lion_chats",
    "team_role_changed": "lion_chats",
    "team_leader_transferred": "lion_chats",
    "team_member_removed": "lion_chats",
    "team_member_left": "lion_chats",
    "team_dissolved": "lion_chats",
    "team_restored": "lion_chats",
    "team_join_code_renewed": "lion_chats",
    # Vereinsintern, News, Mitgliedschaft, Rechnungen, Helferdienste.
    "news_member": "lion_club",
    "news_board": "lion_club",
    "news_app": "lion_club",   # Öffentliche News nur für die App (#1532)
    "ballot_open": "lion_club",
    "membership_update": "lion_club",
    "membership_invited": "lion_club",
    "membership_decision": "lion_club",   # Entscheidung oder neuer Status der Mitgliedschaft (#2125)
    "jersey_number": "lion_club",   # Wunschnummer (#2034): Entscheidung des Vorstands
    "invoice_ready": "lion_club",
    "tally_summary": "lion_club",   # Aufstellung zur Strichliste (#3328)
    # Vereinsshop (#1722): eigene Bestellung, Zahlungserinnerung, Fälle für Finanzen.
    "shop_order": "lion_club",
    "shop_payment_reminder": "lion_club",
    "shop_finance": "lion_club",
    "moderation": "lion_club",
    "rights_change": "lion_club",   # Rolle, Freigabe oder Vorstandsposten geändert (#2125)
    "admin_push_test": "lion_club",
    # Sammelmeldung nach der Ruhezeit (#1206): „In der Nacht: 4 Meldungen“.
    "quiet_digest": "lion_club",
    "helper_call": "lion_club",
    "helper_reminder": "lion_club",
    # Dienstplan (#2635): für alle Eingeteilten, auch Community - gehört zum Event, also „Turniere & Events“.
    "duty_roster": "lion_tournaments",
    "duty_request": "lion_tournaments",
    "duty_reminder": "lion_tournaments",
    # Erfolge, Level, Kronen, Jahresrückblick.
    "achievement": "lion_achievements",
    "achievement_revoked": "lion_achievements",
    "achievement_recount": "lion_achievements",
    "prestige": "lion_achievements",
    "level": "lion_achievements",
    "crown_gained": "lion_achievements",
    "crown_lost": "lion_achievements",
    "crown_changed": "lion_achievements",
    "crown_onyx": "lion_achievements",
    "year_review": "lion_achievements",
}
# Ab diesem Stand legt die App die Kanäle oben an (sie meldet ihn beim Registrieren des Geräts mit).
PUSH_CHANNEL_SET = 2


def _channel_for_kind(kind: str | None) -> str:
    """Der Kanal einer Benachrichtigungsart. Eine unbekannte Art landet bei „Verein“ - ein Test hält die Liste voll."""
    return PUSH_CHANNELS.get(str(kind or "").lower(), FALLBACK_CHANNEL)


def _legacy_channel_for_kind(kind: str | None) -> str:
    """Die zwei Kanäle der App bis Version 1.4 - für Geräte, die noch nicht aktualisiert sind."""
    value = str(kind or "").lower()
    if value.startswith(("tournament", "match", "station", "f1", "prize")):
        return "tournaments"
    return "default"


# Aufruf-Ton „Normaler Ton“ (#1164): Android ändert den Ton eines Kanals nach dem Anlegen nie mehr. Wer am Gerät statt
# des Gongs den normalen Ton wählt, bekommt die Aufrufe deshalb über einen zweiten Kanal. Die App meldet die Wahl beim
# Registrieren des Geräts mit (``call_sound``). Eine ältere App meldet nichts und behält den Gong.
CALL_CHANNEL = "lion_calls"
CALL_CHANNEL_PLAIN = "lion_calls_plain"


def channel_for_device(kind: str | None, channel_set: int | None, call_sound: str | None = None) -> str:
    if int(channel_set or 0) < PUSH_CHANNEL_SET:
        return _legacy_channel_for_kind(kind)
    channel = _channel_for_kind(kind)
    return CALL_CHANNEL_PLAIN if channel == CALL_CHANNEL and call_sound == "plain" else channel


# Kategorie der Check-in-Meldung mit Knopf (#1165) - derselbe Name steht in mobile/src/notifications/checkinAction.ts.
CHECKIN_CATEGORY = "tournament_checkin"

# App-Sperre am Gerät (#1052): der Push sagt nur, dass etwas da ist. Den Inhalt lädt die App nach dem Entsperren.
PRIVATE_PUSH_TITLE = "LionsAPP"
PRIVATE_PUSH_BODY = "Neue Benachrichtigung"


def push_account_tag(user_id: Any) -> str:
    """Konto-Kennung am Push (#1053): kurz und nicht umkehrbar. Die App rechnet dieselbe (PushService.pushAccountTag) und
    verwirft Pushes, die nicht zum angemeldeten Konto gehören."""
    return hashlib.sha256(f"lsw-push-account:{user_id}".encode("utf-8")).hexdigest()[:16]


def _push_payload(notification: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    kind = notification.get("kind")
    account = push_account_tag(notification.get("user_id"))
    payload: dict[str, Any] = {
        "to": row.get("token"),
        "sound": "default",
        # Je Gerät der passende Kanal (#1138): neue App - neue Kanäle, alte App - die zwei alten.
        "channelId": channel_for_device(kind, row.get("channel_set"), row.get("call_sound")),
        "priority": "high",
    }
    if row.get("private_content"):
        payload.update(
            # Auch der Kanal verrät nichts (#1052): der Standardkanal statt des Kanals der Art.
            channelId=channel_for_device(None, row.get("channel_set")),
            title=PRIVATE_PUSH_TITLE,
            body=PRIVATE_PUSH_BODY,
            data={"notification_id": notification.get("id"), "private": True, "account": account},
        )
        return payload
    if kind == "tournament_checkin" and (notification.get("meta") or {}).get("checkin_action"):
        # Knopf „Jetzt einchecken“ (#1165): die App legt die Kategorie an (PushService.CHECKIN_CATEGORY). Eine ältere App
        # kennt sie nicht und zeigt die Meldung ohne Knopf.
        payload["categoryId"] = CHECKIN_CATEGORY
    payload.update(
        title=str(notification.get("title") or "LionsAPP")[:120],
        # Ein eigener Text für den Sperrbildschirm, wenn die Meldung mehr trägt, als dort stehen soll (#2125).
        body=str((notification.get("meta") or {}).get("push_body") or notification.get("body") or "")[:180],
        data={
            "notification_id": notification.get("id"),
            "kind": kind,
            "url": notification.get("url"),
            "meta": notification.get("meta") or {},
            "account": account,
        },
    )
    return payload


def _log_safe(value: Any, limit: int = 240) -> str:
    return str(value or "").replace("\r", " ").replace("\n", " ")[:limit]


# Expo nimmt bis zu 100 Nachrichten je Anfrage (#2553): ein App-Push an viele geht in Stücken statt je Person einzeln.
EXPO_BATCH_SIZE = 100
TOKENS_PER_USER = 20


async def _deliver(db, items: list[tuple[str, str, dict[str, Any]]]) -> tuple[dict[str, int], set[str]]:
    """``items``: je Gerät (Kennung der Meldung, Token, Nachricht). Je bis zu ``EXPO_BATCH_SIZE`` eine Anfrage; ein
    Stück, das scheitert, lässt die anderen nicht ausfallen. Rückgabe: je Meldung die Zahl der Geräte, die Expo
    angenommen hat (wie bisher: angenommen heißt, die Anfrage ging durch - Fehler je Gerät stehen am Token), und die
    Meldungen, deren Anfrage gescheitert ist (#2553 F1: die holt die Nachhol-Stufe später nach)."""
    counts: dict[str, int] = {}
    failed: set[str] = set()
    if not items:
        return counts, failed
    async with httpx.AsyncClient(timeout=8) as client:
        for begin in range(0, len(items), EXPO_BATCH_SIZE):
            chunk = items[begin:begin + EXPO_BATCH_SIZE]
            try:
                response = await client.post(EXPO_PUSH_URL, json=[payload for _nid, _token, payload in chunk])
                response.raise_for_status()
                result = response.json()
            except Exception:
                logger.warning("Expo push delivery failed for notification %s (%s Geräte)", _log_safe(chunk[0][0], 80), len(chunk),
                               exc_info=True)
                failed.update(notification_id for notification_id, _token, _payload in chunk)
                continue
            try:
                await _record_tickets(db, chunk, result)
            except Exception:
                logger.warning("Expo push tickets not stored for notification %s", _log_safe(chunk[0][0], 80), exc_info=True)
            for notification_id, _token, _payload in chunk:
                counts[notification_id] = counts.get(notification_id, 0) + 1
    return counts, failed


async def _record_tickets(db, chunk: list[tuple[str, str, dict[str, Any]]], result: Any) -> None:
    rows = result.get("data") if isinstance(result, dict) else None
    if isinstance(rows, dict):
        rows = [rows]
    failed_tokens = []
    ticket_updates = []
    if isinstance(rows, list):
        for (notification_id, token, _payload), row in zip(chunk, rows):
            if not isinstance(row, dict):
                continue
            if row.get("status") == "ok":
                ticket_updates.append({"token": token, "ticket_id": row.get("id"), "status": "ok", "message": "", "error": ""})
                continue
            if row.get("status") != "error":
                continue
            details = row.get("details") or {}
            logger.warning(
                "Expo push token failed for notification %s: %s",
                _log_safe(notification_id, 80),
                _log_safe(row.get("message") or details),
            )
            ticket_updates.append({
                "token": token,
                "ticket_id": row.get("id"),
                "status": "error",
                "message": row.get("message") or "",
                "error": details.get("error") or "",
            })
            if details.get("error") == "DeviceNotRegistered":
                failed_tokens.append(token)
    now = now_utc().isoformat()
    for update in ticket_updates:
        await db.mobile_push_tokens.update_one(
            {"token": update["token"]},
            {"$set": {
                "last_ticket_id": update.get("ticket_id"),
                "last_ticket_status": update.get("status"),
                "last_ticket_message": update.get("message"),
                "last_ticket_error": update.get("error"),
                "last_ticket_at": now,
            }},
        )
    if failed_tokens:
        await db.mobile_push_tokens.update_many(
            {"token": {"$in": failed_tokens}},
            {"$set": {"enabled": False, "disabled_at": now}},
        )
    await db.mobile_push_tokens.update_many(
        {"token": {"$in": [token for _nid, token, _payload in chunk]}},
        {"$set": {"last_sent_at": now}},
    )


async def send_mobile_push_for_notification(notification: dict[str, Any]) -> int:
    user_id = notification.get("user_id")
    if not user_id:
        return 0
    from services.outbound_guard import outbound_disabled

    if outbound_disabled():
        # Abnahme-Stand (#1609): die Benachrichtigung bleibt in der App, nichts geht an Expo.
        return 0

    db = get_db()
    tokens = await db.mobile_push_tokens.find(
        {"user_id": user_id, "enabled": {"$ne": False}},
        {"_id": 0, "token": 1, "channel_set": 1, "call_sound": 1, "private_content": 1},
    ).to_list(TOKENS_PER_USER)
    valid = [row for row in tokens if _is_expo_token(row.get("token"))]
    if not valid:
        return 0
    items = [(notification.get("id"), row.get("token"), _push_payload(notification, row)) for row in valid]
    try:
        counts, _failed = await _deliver(db, items)
    except Exception:
        logger.warning("Expo push delivery failed for notification %s", _log_safe(notification.get("id"), 80), exc_info=True)
        return 0
    return counts.get(notification.get("id"), 0)


async def send_mobile_push_batch(notifications: list[dict[str, Any]]) -> dict[str, int | None]:
    """Viele Meldungen auf einmal (#2553): ein Abruf der Tokens für alle, dann Anfragen zu je bis zu 100 Nachrichten.
    Rückgabe: je Kennung der Meldung die Zahl der Geräte - wie ``send_mobile_push_for_notification`` je Meldung. ``None``:
    die Anfrage an Expo ist gescheitert und kein Gerät hat den Push (F1: später noch einmal). Fehlt eine Kennung, gab es
    nichts zu schicken (kein gültiges Gerät, Abnahme-Sperre) - das ist erledigt, nicht gescheitert."""
    from services.outbound_guard import outbound_disabled

    wanted = [doc for doc in notifications if doc.get("user_id") and doc.get("id")]
    if not wanted or outbound_disabled():
        return {}
    db = get_db()
    user_ids = sorted({doc["user_id"] for doc in wanted})
    by_user: dict[str, list[dict[str, Any]]] = {}
    async for row in db.mobile_push_tokens.find(
        {"user_id": {"$in": user_ids}, "enabled": {"$ne": False}},
        {"_id": 0, "user_id": 1, "token": 1, "channel_set": 1, "call_sound": 1, "private_content": 1},
    ):
        rows = by_user.setdefault(row.get("user_id"), [])
        if len(rows) < TOKENS_PER_USER and _is_expo_token(row.get("token")):
            rows.append(row)
    items = [(doc["id"], row.get("token"), _push_payload(doc, row)) for doc in wanted for row in by_user.get(doc["user_id"], [])]
    try:
        counts, failed = await _deliver(db, items)
    except Exception:
        logger.warning("Expo push batch failed (%s Meldungen)", len(wanted), exc_info=True)
        return {notification_id: None for notification_id, _token, _payload in items}
    # Ging für eine Meldung mindestens ein Gerät durch, gilt sie als zugestellt - ein zweiter Versuch träfe die Geräte doppelt.
    return {**{notification_id: None for notification_id in failed if notification_id not in counts}, **counts}


async def _check_receipts_for_tokens(tokens: list[dict[str, Any]]) -> dict[str, Any]:
    ticket_ids = [row.get("last_ticket_id") for row in tokens if row.get("last_ticket_id")]
    if not ticket_ids:
        return {"checked": 0, "receipts": [], "disabled": 0, "errors": 0}

    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.post(EXPO_RECEIPTS_URL, json={"ids": ticket_ids})
            response.raise_for_status()
        result = response.json()
    except Exception:
        logger.warning("Expo push receipt check failed", exc_info=True)
        return {"checked": 0, "receipts": [], "disabled": 0, "errors": 0, "error": "Receipt-Prüfung fehlgeschlagen."}

    data = result.get("data") if isinstance(result, dict) else {}
    if not isinstance(data, dict):
        data = {}

    db = get_db()
    now = now_utc().isoformat()
    receipts = []
    token_by_ticket = {row.get("last_ticket_id"): row.get("token") for row in tokens}
    failed_tokens = []
    errors = 0

    for ticket_id, receipt in data.items():
        if not isinstance(receipt, dict):
            continue
        details = receipt.get("details") or {}
        token = token_by_ticket.get(ticket_id)
        error_code = details.get("error") or ""
        payload = {
            "last_receipt_status": receipt.get("status"),
            "last_receipt_message": receipt.get("message") or "",
            "last_receipt_error": error_code,
            "last_receipt_checked_at": now,
        }
        if receipt.get("status") == "error" or error_code:
            errors += 1
        if token:
            await db.mobile_push_tokens.update_one({"token": token}, {"$set": payload})
            if error_code == "DeviceNotRegistered":
                failed_tokens.append(token)
        receipts.append({"ticket_id": ticket_id, **payload})

    if failed_tokens:
        await db.mobile_push_tokens.update_many(
            {"token": {"$in": failed_tokens}},
            {"$set": {"enabled": False, "disabled_at": now, "updated_at": now}},
        )

    return {"checked": len(receipts), "receipts": receipts, "disabled": len(failed_tokens), "errors": errors}


async def check_mobile_push_receipts_for_user(user_id: str) -> dict[str, Any]:
    """Fetch latest Expo push receipts for a user's active device tokens."""
    if not user_id:
        return {"checked": 0, "receipts": []}
    db = get_db()
    tokens = await db.mobile_push_tokens.find(
        {
            "user_id": user_id,
            "enabled": {"$ne": False},
            "last_ticket_id": {"$nin": [None, ""]},
        },
        {"_id": 0, "token": 1, "last_ticket_id": 1},
    ).to_list(20)
    ticket_ids = [row.get("last_ticket_id") for row in tokens if row.get("last_ticket_id")]
    if not ticket_ids:
        return {"checked": 0, "receipts": []}

    return await _check_receipts_for_tokens(tokens)


async def check_recent_mobile_push_receipts(limit: int = 100) -> dict[str, Any]:
    """Background receipt sweep for recent Expo tickets.

    Expo tickets only tell us that Expo accepted the push. Receipts tell us later
    whether Android/FCM rejected it, for example because a device token expired.
    """
    db = get_db()
    safe_limit = max(1, min(int(limit or 100), 500))
    cutoff = (now_utc() - timedelta(minutes=RECEIPT_RECHECK_AFTER_MINUTES)).isoformat()
    tokens = await db.mobile_push_tokens.find(
        {
            "enabled": {"$ne": False},
            "last_ticket_id": {"$nin": [None, ""]},
            "last_ticket_status": "ok",
            "$or": [
                {"last_receipt_checked_at": {"$exists": False}},
                {"last_receipt_checked_at": {"$in": [None, ""]}},
                {"last_receipt_checked_at": {"$lt": cutoff}},
            ],
        },
        {"_id": 0, "token": 1, "last_ticket_id": 1},
    ).sort("last_ticket_at", -1).to_list(safe_limit)
    return await _check_receipts_for_tokens(tokens)


async def mobile_push_health_summary() -> dict[str, Any]:
    db = get_db()
    active_filter = {"enabled": {"$ne": False}}
    active_tokens = await db.mobile_push_tokens.count_documents(active_filter)
    disabled_tokens = await db.mobile_push_tokens.count_documents({"enabled": False})
    users_with_tokens = len(await db.mobile_push_tokens.distinct("user_id", active_filter))
    # Fehler zählen nur an aktiven Geräten (#2467): ein abgemeldetes altes Handy färbt die Kachel nicht rot.
    ticket_errors = await db.mobile_push_tokens.count_documents(
        {**active_filter, "last_ticket_error": {"$nin": [None, ""]}},
    )
    receipt_errors = await db.mobile_push_tokens.count_documents(
        {**active_filter, "last_receipt_error": {"$nin": [None, ""]}},
    )
    latest_problem = await db.mobile_push_tokens.find_one(
        {
            **active_filter,
            "$or": [
                {"last_ticket_error": {"$nin": [None, ""]}},
                {"last_receipt_error": {"$nin": [None, ""]}},
            ],
        },
        {
            "_id": 0,
            "user_id": 1,
            "platform": 1,
            "last_ticket_error": 1,
            "last_ticket_message": 1,
            "last_ticket_at": 1,
            "last_receipt_error": 1,
            "last_receipt_message": 1,
            "last_receipt_checked_at": 1,
        },
        sort=[("last_receipt_checked_at", -1), ("last_ticket_at", -1)],
    )
    latest_receipt_check = await db.mobile_push_tokens.find_one(
        {"last_receipt_checked_at": {"$nin": [None, ""]}},
        {"_id": 0, "last_receipt_checked_at": 1},
        sort=[("last_receipt_checked_at", -1)],
    )
    return {
        "active_tokens": active_tokens,
        "disabled_tokens": disabled_tokens,
        "users_with_tokens": users_with_tokens,
        "ticket_errors": ticket_errors,
        "receipt_errors": receipt_errors,
        "latest_problem": latest_problem,
        "latest_receipt_checked_at": (latest_receipt_check or {}).get("last_receipt_checked_at"),
    }
