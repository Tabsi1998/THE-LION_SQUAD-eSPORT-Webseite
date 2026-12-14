"""Benachrichtigungen zu Shop-Bestellungen (#1722): Käufer und Finanzen erfahren die wichtigen Schritte.

**Postausgang statt Haken in der Statusmaschine.** Jeder Schritt steht schon als Ereignis im Verlauf der Bestellung
(``order.placed``, ``order.status``, #1703/#1716). Der Job ``shop_notices`` liest neue Ereignisse der letzten
``WINDOW_HOURS`` Stunden und schickt je Ereignis genau einmal: Der Merker ``notice_at`` am Ereignis wird gesetzt,
bevor etwas rausgeht. So hält ein Fehler im Versand nie einen Statuswechsel auf, und ältere Ereignisse (vor dem Update)
bleiben still.

- **Käufer** (Thema „Shop-Bestellungen“): eingegangen, bezahlt, versendet, zugestellt, storniert, abgelaufen. Bestellung
  eingegangen und Storno kommen als Pflicht-Mail (``shop_order_notice``, nicht abbestellbar); bezahlt und versendet als
  abbestellbare Mail (``shop_order_update``); zugestellt nur in Glocke und Push.
- **Rückfrage** (``order.query``, ausgelöst von Finanzen in der Bestellansicht): fehlt etwas (Anschrift, Bestätigung des
  Gamertags, Angaben für Printful), bekommt der Käufer eine Pflicht-Mail und eine Meldung mit Link zur Bestellung. Je
  Anlass höchstens einmal (fester Schlüssel ``query:<Anlass>`` im Verlauf).
- **Finanzen** (alle mit dem Bereich ``finance``, nicht wer den Schritt selbst gemacht hat): wartet auf Freigabe, Preis
  geändert, Fehler (Printful hat abgelehnt oder angehalten), Retoure - in Glocke und Push, ohne Mail. Dazu die Prüffälle:
  Vorab-Prüfung mit Warnung oder Fehler (nur wenn sich das Ergebnis geändert hat), Preis nicht prüfbar und eine
  Markierung ``attention`` (``order.attention``), die nicht schon über den Stand „Fehler“ oder „Retoure“ gemeldet wird.
- **Zahlungserinnerung** (``send_payment_reminders``, Entscheidung Obmann 07.12.2026: nach 10 und 17 Tagen, Storno nur
  von Hand): die Tage stehen eingefroren an der Bestellung (``frozen.payment_rules.reminder_days``). Gezählt wird ab dem
  Rechnungstag: dem spätesten aus Zahlungsziel laut Dolibarr minus ``overdue_after_days``, Freigabe und Anlage des Belegs und
  Bestelltag - so kommt keine Erinnerung zu früh, wenn das Ziel in Dolibarr kürzer ist. Keine
  Erinnerung bei bezahlt, gutgeschrieben, aufgegeben, offenem Prüffall oder veraltetem Abgleich (Dolibarr nicht
  erreichbar). Je Bestellung und Stufe höchstens einmal (Ereignis ``order.payment_reminder`` mit festem Schlüssel);
  wurde eine Stufe verpasst, kommt nur die jüngste. Pflicht-Mail, dazu Glocke und Push.

**Datenschutz:** Push- und Glockentexte nennen nur die Bestellnummer (``LSW-…``) - nie Betrag, Anschrift oder Artikel.
Mails nennen ebenso nur die Nummer und verlinken ins Konto.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

from models import now_utc
from services import shop_order_status as status
from services.date_text import format_moment, vienna_day
from services.dolibarr_policy import club_today
from services.log_safe import log_safe
from services.shop_order_events import append_event

logger = logging.getLogger("tls.shop.notices")

TOPIC = "shop_orders"
KIND_BUYER = "shop_order"
KIND_FINANCE = "shop_finance"
KIND_REMINDER = "shop_payment_reminder"
MAIL_REQUIRED = "shop_order_notice"
MAIL_OPTIONAL = "shop_order_update"
ACTOR = "system:shop"
WINDOW_HOURS = 24
BATCH = 200
# Älter als das ist der gespiegelte Zahlungsstand nicht verlässlich - dann lieber keine Erinnerung (unbezahlte Belege liest
# der Abgleich alle 10 Minuten).
SYNC_MAX_AGE_HOURS = 6
OPEN_PAYMENT = ("open", "partial", "overdue")
DEFAULT_PAYMENT_DAYS = 14

# Stand → (Titel, Text, Mail-Vorlage oder None). ``{number}`` ist die Bestellnummer.
BUYER_TEXTS: dict[str, tuple[str, str, str | None]] = {
    status.PLACED: ("Bestellung eingegangen",
                    "Danke! Deine Bestellung {number} ist bei uns. Die Rechnung mit den Zahlungsangaben findest du bald in "
                    "deinem Konto.", MAIL_REQUIRED),
    status.PAID: ("Zahlung eingegangen",
                  "Danke! Die Bestellung {number} ist bezahlt und geht als Nächstes in den Druck.", MAIL_OPTIONAL),
    status.SHIPPED: ("Deine Bestellung ist unterwegs",
                     "Die Bestellung {number} ist versendet. Die Sendungsverfolgung findest du bei der Bestellung.",
                     MAIL_OPTIONAL),
    status.DELIVERED: ("Bestellung zugestellt",
                       "Die Bestellung {number} ist laut Versanddienst zugestellt. Viel Freude damit!", None),
    status.CANCELLED: ("Bestellung storniert",
                       "Die Bestellung {number} wurde storniert. Alles Weitere steht bei der Bestellung.", MAIL_REQUIRED),
    status.EXPIRED: ("Bestellung abgelaufen",
                     "Die Bestellung {number} ist abgelaufen und wird nicht gedruckt. Alles Weitere steht bei der "
                     "Bestellung.", MAIL_REQUIRED),
}

# Vereins-T-Shirt beim Erstbeitritt (#2963): bezahlt über den ersten Mitgliedsbeitrag - kein Hinweis auf eine
# Shop-Rechnung, und „bezahlt“ meldet sich nicht ein zweites Mal (``None`` = still).
CLUB_BUYER_TEXTS: dict[str, tuple[str, str, str | None] | None] = {
    status.PLACED: ("Dein Vereins-T-Shirt ist bestellt",
                    "Willkommen im Verein! Dein Vereins-T-Shirt ist bestellt (Bestellung {number}). Bezahlt ist es schon "
                    "mit deinem ersten Mitgliedsbeitrag.", MAIL_OPTIONAL),
    status.PAID: None,
}


def buyer_texts(order: dict, state: str) -> tuple[str, str, str | None] | None:
    if order.get("order_source") == "club" and state in CLUB_BUYER_TEXTS:
        return CLUB_BUYER_TEXTS[state]
    return BUYER_TEXTS.get(state)


FINANCE_TEXTS: dict[str, tuple[str, str]] = {
    status.AWAITING_RELEASE: ("Shop: Bestellung wartet auf Freigabe",
                              "Die Bestellung {number} ist bezahlt und wartet auf eure Freigabe."),
    status.PRICE_CHANGED: ("Shop: Preis geändert",
                           "Printful schätzt die Bestellung {number} teurer als erlaubt - bitte entscheiden."),
    status.FAILED: ("Shop: Bestellung angehalten",
                    "Die Bestellung {number} steht auf „Fehler“ - bitte im Admin prüfen."),
    status.RETURNED: ("Shop: Retoure",
                      "Die Bestellung {number} kommt als Retoure zurück - bitte prüfen."),
}

# Rückfrage an den Käufer (#1722): Anlass → (Bezeichnung, Text). Feste Texte, damit nie eine Anschrift oder ein Name in
# Push oder Mail landet.
QUERY_TITLE = "Rückfrage zu deiner Bestellung"
QUERY_TOPICS: dict[str, tuple[str, str]] = {
    "address": ("Anschrift unvollständig",
                "Für die Bestellung {number} ist die Lieferanschrift unvollständig. Bitte schau bei der Bestellung "
                "nach und melde dich beim Verein, damit wir sie ergänzen können."),
    "gamertag": ("Gamertag nicht bestätigt",
                 "Für die Bestellung {number} fehlt noch die Bestätigung des Gamertags, der gedruckt wird. Bitte schau "
                 "bei der Bestellung nach und melde dich beim Verein."),
    "printful_data": ("Angaben für den Druck fehlen",
                      "Für die Bestellung {number} fehlen der Druckerei noch Angaben. Bitte schau bei der Bestellung "
                      "nach und melde dich beim Verein."),
}

# Prüffälle an Finanzen (#1722): Anlass → (Titel, Text). Nur, was der Stand nicht schon meldet.
CASE_TEXTS: dict[str, tuple[str, str]] = {
    "precheck_failed": ("Shop: Vorab-Prüfung mit Fehler",
                        "Die Vorab-Prüfung der Bestellung {number} hat einen Fehler gefunden - bitte im Admin prüfen."),
    "precheck_warning": ("Shop: Vorab-Prüfung mit Warnung",
                         "Die Vorab-Prüfung der Bestellung {number} hat eine Warnung - bitte im Admin ansehen."),
    "price_blocked": ("Shop: Preis nicht prüfbar",
                      "Für die Bestellung {number} lässt sich der Preis bei Printful gerade nicht prüfen - bitte im "
                      "Admin nachsehen."),
    "attention": ("Shop: Prüffall",
                  "Die Bestellung {number} braucht eure Prüfung. {reason}"),
}
CASE_KINDS = ("order.precheck", "order.price_check_blocked", "order.attention")
EVENT_KINDS = ("order.placed", "order.status", "order.query", *CASE_KINDS)

USER_FIELDS = {"_id": 0, "id": 1, "email": 1, "display_name": 1, "username": 1, "notification_preferences": 1,
               "newsletter_consent": 1, "is_active": 1}


def order_number(order_id: str) -> str:
    """Wie ``shop_billing.order_number`` - hier ohne den Import der Abrechnung."""
    return "LSW-" + str(order_id).replace("-", "")[:10].upper()


def buyer_path(order_id: str) -> str:
    return f"/shop/bestellung/{order_id}"


FINANCE_PATH = "/admin/shop"


def _day(value) -> date | None:
    try:
        return date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None


def _day_text(value: date) -> str:
    """„Mo 21. Dezember“ - die Form für Meldungen und Mails (``services/date_text``), nie „heute“ oder „morgen“."""
    return format_moment(value.isoformat(), time=False)


# ---------------------------------------------------------------- Empfänger


async def finance_user_ids(db) -> set[str]:
    """Wer den Bereich Finanzen hat - aus Rolle, Freigabe oder Dolibarr-Funktion (wie der Wächter)."""
    from services.permissions import ROLE_AREAS, areas_for

    roles = [role for role, areas in ROLE_AREAS.items() if "finance" in areas]
    active = {"is_active": True, "is_banned": {"$ne": True}}
    ids: set[str] = set()
    async for user in db.users.find({**active, "$or": [{"role": {"$in": roles}}, {"areas": "finance"}]},
                                    {"_id": 0, "id": 1}):
        ids.add(user["id"])
    holders = set()
    async for membership in db.memberships.find({"source": "dolibarr", "dolibarr.functions.0": {"$exists": True}},
                                                {"_id": 0, "user_id": 1}):
        if membership.get("user_id") and membership["user_id"] not in ids:
            holders.add(membership["user_id"])
    for user_id in holders:
        user = await db.users.find_one({"id": user_id, **active}, {"_id": 0, "id": 1, "role": 1, "areas": 1})
        if user and "finance" in await areas_for(user, db):
            ids.add(user_id)
    return ids


# ---------------------------------------------------------------- Versand


async def _tell_buyer(db, order: dict, state: str, event_id: str) -> bool:
    texts = buyer_texts(order, state)
    if texts is None:
        return False
    title, text, template = texts
    return await _send_buyer(db, order, title, text, template, state=state, event_id=event_id)


async def _send_buyer(db, order: dict, title: str, text: str, template: str | None, *, state: str,
                      event_id: str) -> bool:
    from services.notification_preferences import send_user_template
    from services.user_notifications import build_public_url, create_user_notification

    user = await db.users.find_one({"id": order.get("user_id")}, USER_FIELDS)
    if not user or user.get("is_active") is False:
        return False
    number = order_number(order["id"])
    body = text.format(number=number)
    path = buyer_path(order["id"])
    await create_user_notification(user["id"], title, body, path, kind=KIND_BUYER,
                                   meta={"category": TOPIC, "dedupe_key": f"shop:{order['id']}:{state}:{event_id}",
                                         "order_id": order["id"]})
    if template:
        await _mail(send_user_template, user, template, dedupe_key=f"{template}:{order['id']}:{state}:{event_id}",
                    order_id=order["id"], headline=title, message=body, order_number=number,
                    url=await build_public_url(path))
    return True


async def _mail(send_user_template, user: dict, template: str, *, dedupe_key: str, order_id: str, **values) -> None:
    from services.user_notifications import build_public_url

    try:
        await send_user_template(
            user, template, category=TOPIC, dedupe_key=dedupe_key,
            mail_meta={"kind": template, "user_id": user["id"], "order_id": order_id},
            display_name=user.get("display_name") or user.get("username") or "",
            preferences_url=await build_public_url("/mein-bereich/benachrichtigungen"), **values)
    except Exception as exc:  # noqa: BLE001 - die Meldung in der Glocke steht schon
        logger.warning("[shop] Mail zu Bestellung %s nicht eingereiht: %s", log_safe(order_id), log_safe(exc))


async def _tell_finance(db, order: dict, state: str, event_id: str, *, actor_id: str | None,
                        texts: tuple[str, str] | None = None, reason: str = "") -> int:
    from services.user_notifications import create_user_notification

    title, text = texts or FINANCE_TEXTS[state]
    body = text.format(number=order_number(order["id"]), reason=reason).strip()
    sent = 0
    for user_id in sorted(await finance_user_ids(db) - {actor_id}):
        if await create_user_notification(user_id, title, body, FINANCE_PATH, kind=KIND_FINANCE,
                                          meta={"category": TOPIC, "dedupe_key": f"shop:{order['id']}:{state}:{event_id}",
                                                "order_id": order["id"]}):
            sent += 1
    return sent


def _target(event: dict) -> str | None:
    if event.get("kind") == "order.placed":
        return status.PLACED
    return (event.get("data") or {}).get("to")


def _precheck_key(event: dict) -> tuple:
    data = event.get("data") or {}
    return data.get("result"), tuple(data.get("failed") or []), (data.get("counts") or {}).get("warn")


async def _case(db, event: dict) -> tuple[str, str] | None:
    """Ein Prüffall für Finanzen: (Anlass aus ``CASE_TEXTS``, Grund) - oder ``None``, wenn nichts zu melden ist."""
    data = event.get("data") or {}
    kind = event.get("kind")
    if kind == "order.price_check_blocked":
        return "price_blocked", ""
    if kind == "order.attention":
        # Was den Stand auf „Fehler“ oder „Retoure“ setzt, meldet schon der Statuswechsel.
        return None if data.get("covered") else ("attention", str(data.get("reason") or "")[:200])
    if kind == "order.precheck" and data.get("result") in ("failed", "warning"):
        # Eine wiederholte Prüfung mit demselben Ergebnis meldet sich nicht noch einmal.
        earlier = await db.shop_order_events.find(
            {"order_id": event["order_id"], "kind": "order.precheck", "at": {"$lte": event["at"]},
             "id": {"$ne": event["id"]}}, {"_id": 0}).sort("at", -1).limit(1).to_list(1)
        if earlier and _precheck_key(earlier[0]) == _precheck_key(event):
            return None
        return f"precheck_{data['result']}", ""
    return None


async def _notify(db, event: dict, order: dict, counts: dict) -> None:
    kind = event.get("kind")
    if kind == "order.query":
        topic = (event.get("data") or {}).get("topic")
        if topic not in QUERY_TOPICS:
            counts["skipped"] += 1
        elif await _send_buyer(db, order, QUERY_TITLE, QUERY_TOPICS[topic][1], MAIL_REQUIRED, state=f"query:{topic}",
                               event_id=event["id"]):
            counts["buyer"] += 1
        return
    if kind in CASE_KINDS:
        case = await _case(db, event)
        if not case:
            counts["skipped"] += 1
            return
        key, reason = case
        counts["finance"] += await _tell_finance(db, order, key, event["id"], actor_id=event.get("actor_id"),
                                                 texts=CASE_TEXTS[key], reason=reason)
        return
    target = _target(event)
    if target not in BUYER_TEXTS and target not in FINANCE_TEXTS:
        counts["skipped"] += 1
        return
    if target in BUYER_TEXTS and await _tell_buyer(db, order, target, event["id"]):
        counts["buyer"] += 1
    if target in FINANCE_TEXTS:
        counts["finance"] += await _tell_finance(db, order, target, event["id"], actor_id=event.get("actor_id"))


async def send_pending(db) -> dict:
    """Neue Ereignisse der letzten ``WINDOW_HOURS`` Stunden melden - je Ereignis einmal."""
    counts = {"buyer": 0, "finance": 0, "skipped": 0}
    since = (now_utc() - timedelta(hours=WINDOW_HOURS)).isoformat()
    query = {"kind": {"$in": list(EVENT_KINDS)}, "at": {"$gte": since}, "notice_at": {"$exists": False}}
    rows = await db.shop_order_events.find(query, {"_id": 0}).sort("at", 1).to_list(BATCH)
    for event in rows:
        claimed = await db.shop_order_events.update_one({"id": event["id"], "notice_at": {"$exists": False}},
                                                        {"$set": {"notice_at": now_utc().isoformat()}})
        if claimed.modified_count != 1:
            continue
        order = await db.shop_orders.find_one({"id": event["order_id"]}, {"_id": 0, "id": 1, "user_id": 1, "status": 1,
                                                                       "order_source": 1})
        if not order:
            counts["skipped"] += 1
            continue
        try:
            await _notify(db, event, order, counts)
        except Exception:  # noqa: BLE001 - ein Ereignis hält die anderen nicht auf
            logger.warning("[shop] Meldung zu Bestellung %s fehlgeschlagen", log_safe(order["id"]), exc_info=True)
    return counts


# ---------------------------------------------------------------- Zahlungserinnerung


def reminder_days(order: dict) -> list[int]:
    rules = ((order.get("frozen") or {}).get("payment_rules") or {})
    days = []
    for value in rules.get("reminder_days") or []:
        try:
            day = int(value)
        except (TypeError, ValueError):
            continue
        if day > 0:
            days.append(day)
    return sorted(set(days))


def issued_day(order: dict, billing: dict, payment_days: int) -> date | None:
    """Ab wann gezählt wird: der späteste bekannte Tag aus Zahlungsziel minus Frist, Freigabe des Belegs (die Website merkt
    sie sich für „Deine Rechnung ist da“), Anlage des Belegs und Bestellung. Ein Beleg, der später von Hand und mit
    kürzerem Ziel freigegeben wurde, erinnert so nie vor Freigabe + Stufe (QA #2837)."""
    due_on = _day(billing.get("due_on"))
    if not due_on:
        return None
    candidates = [due_on - timedelta(days=payment_days)]
    for value in (billing.get("invoice_notice_due_at"), billing.get("invoiced_at"), order.get("created_at")):
        day = vienna_day(value) if value else None
        if day:
            candidates.append(day)
    return max(candidates)


def due_stage(order: dict, billing: dict, today: date) -> int | None:
    """Die jüngste fällige Stufe - oder ``None``. Gezählt ab dem Rechnungstag (``issued_day``)."""
    days = reminder_days(order)
    due_on = _day(billing.get("due_on"))
    if not days or not due_on:
        return None
    rules = (order.get("frozen") or {}).get("payment_rules") or {}
    try:
        payment_days = int(rules.get("overdue_after_days") or DEFAULT_PAYMENT_DAYS)
    except (TypeError, ValueError):
        payment_days = DEFAULT_PAYMENT_DAYS
    issued = issued_day(order, billing, payment_days)
    if not issued:
        return None
    reached = [day for day in days if issued + timedelta(days=day) <= today]
    return reached[-1] if reached else None


def reminder_text(order_id: str, billing: dict, today: date) -> tuple[str, str]:
    number = order_number(order_id)
    due_on = _day(billing.get("due_on"))
    rest = " Ein Teil ist schon da, danke - der Rest ist noch offen." if billing.get("payment_state") == "partial" else ""
    if due_on and today <= due_on:
        body = f"Die Rechnung zur Bestellung {number} ist bis {_day_text(due_on)} fällig.{rest}"
    else:
        when = f" am {_day_text(due_on)}" if due_on else ""
        body = (f"Die Rechnung zur Bestellung {number} war{when} fällig und ist noch offen.{rest} "
                "Schon überwiesen? Dann passt alles.")
    return "Erinnerung: Zahlung offen", body


async def _billing_for(db, order_id: str) -> dict | None:
    return await db.billing_orders.find_one({"kind": "shop", "registration_id": order_id, "status": "invoiced"},
                                            {"_id": 0, "snapshot": 0})


async def _why_not(db, billing: dict | None) -> str | None:
    if not billing:
        return "no_invoice"
    if billing.get("invoice_status") != "validated" or billing.get("payment_state") not in OPEN_PAYMENT:
        return "settled"
    synced = str(billing.get("synced_at") or "")
    if not synced or synced < (now_utc() - timedelta(hours=SYNC_MAX_AGE_HOURS)).isoformat():
        return "stale"
    if await db.billing_cases.find_one({"order_id": billing["id"], "status": "open"}, {"_id": 1}):
        return "review"
    return None


async def send_payment_reminders(db, *, today: date | None = None) -> dict:
    """Offene Shop-Rechnungen erinnern - je Bestellung und Stufe einmal, nie ein Storno."""
    from services.notification_preferences import send_user_template
    from services.user_notifications import build_public_url, create_user_notification

    today = today or date.fromisoformat(club_today())
    counts = {"sent": 0, "skipped": 0}
    fields = {"_id": 0, "id": 1, "user_id": 1, "created_at": 1, "frozen.payment_rules": 1}
    async for order in db.shop_orders.find({"status": status.AWAITING_PAYMENT}, fields).limit(BATCH * 5):
        if not reminder_days(order):
            continue
        billing = await _billing_for(db, order["id"])
        if await _why_not(db, billing):
            counts["skipped"] += 1
            continue
        stage = due_stage(order, billing, today)
        if stage is None:
            continue
        _event, created = await append_event(db, order["id"], "order.payment_reminder", actor_id=ACTOR,
                                             event_key=f"payment_reminder:{stage}",
                                             data={"day": stage, "payment_state": billing.get("payment_state")})
        if not created:
            continue
        user = await db.users.find_one({"id": order.get("user_id")}, USER_FIELDS)
        if not user or user.get("is_active") is False:
            continue
        title, body = reminder_text(order["id"], billing, today)
        path = buyer_path(order["id"])
        await create_user_notification(user["id"], title, body, path, kind=KIND_REMINDER,
                                       meta={"category": TOPIC, "dedupe_key": f"shop:{order['id']}:reminder:{stage}",
                                             "order_id": order["id"]})
        await _mail(send_user_template, user, MAIL_REQUIRED, dedupe_key=f"{KIND_REMINDER}:{order['id']}:{stage}",
                    order_id=order["id"], headline=title, message=body, order_number=order_number(order["id"]),
                    url=await build_public_url(path))
        counts["sent"] += 1
    return counts
