"""Statusmeldungen von Printful (#1720): Webhooks und täglicher Reserveabgleich.

Printful meldet Änderungen an Aufträgen per Webhook (v2, signiert mit ``x-pf-webhook-signature``). Dieses Modul prüft die
Signatur, ordnet die Meldung der Bestellung zu (``external_id`` = ``shop_orders.printful_external_id``) und führt den
Stand über die Statusmaschine nach (``shop_order_status.transition``, Quelle ``printful``):

- **Signatur:** ohne gültige Signatur passiert nichts (``rejected``); das Log nennt nur den Grund, nie den Rumpf.
- **Wiederholungen:** Printful schickt eine Meldung bei Fehlern erneut (mit höherem ``retries``). Jede Meldung steht als
  Ereignis ``printful.<typ>`` mit festem Schlüssel aus Typ, Auftrag und Zeitpunkt im Verlauf - eine zweite Zustellung
  ändert nichts (``duplicate``).
- **Vertauschte Reihenfolge:** Eine verspätete Meldung, deren Stand hinter dem aktuellen liegt, ändert nichts
  (``tolerate_behind``). Ein Übergang, den die Statusmaschine nicht erlaubt, wird nur vermerkt (``skipped``) und
  bekommt eine Markierung für Finanzen.
- **Angehalten und Fehler:** setzen den Stand „Fehler“ und die Markierung ``attention`` an der Bestellung - die
  Bestellübersicht (#1723) zeigt sie Finanzen als Aufgabe.
- **Sendung:** Tracking-Link, Sendungsnummer, Versanddienst und voraussichtliche Zustellung stehen an der Bestellung
  (``shipments``) - ohne Anschrift.
- **Unbekannte oder nicht bestellbezogene Meldungen** (Katalog, Mockups) werden nur gezählt (``ignored``).

``reconcile`` fragt täglich alle offenen Bestellungen mit Printful-Auftrag bei Printful ab und holt verpasste
Meldungen nach (Reserveabgleich).
"""
from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from models import now_utc
from services import shop_order_status as status_machine
from services.log_safe import log_safe
from services.printful_client import verify_webhook_signature
from services.shop_common import ShopError
from services.shop_fulfillment import FulfillmentError, FulfillmentProvider, PrintfulOrderId
from services.shop_order_events import append_event

logger = logging.getLogger("tls-arena.shop-printful-webhooks")

MAX_BODY_BYTES = 64 * 1024
ACTOR = "system:printful"

# Webhook-Typ → Stand der Bestellung (None: nur vermerken).
EVENT_TARGETS: dict[str, str | None] = {
    "order_created": None,  # den Entwurf legt die Website selbst an (#1718) und setzt den Stand dabei
    "order_updated": None,  # der Stand kommt aus ``data.order.status`` (PRINTFUL_STATES)
    "order_failed": status_machine.FAILED,
    "order_canceled": status_machine.CANCELLED,
    "order_put_hold": status_machine.FAILED,
    "order_put_hold_approval": status_machine.FAILED,
    "order_remove_hold": None,  # Finanzen entscheidet, wie es weitergeht
    "order_refunded": None,
    "shipment_sent": status_machine.SHIPPED,
    "shipment_delivered": status_machine.DELIVERED,
    "shipment_returned": status_machine.RETURNED,
    "shipment_out_of_stock": None,
    "shipment_canceled": None,
    "shipment_put_hold": None,
    "shipment_put_hold_approval": None,
    "shipment_remove_hold": None,
}
ATTENTION = {"order_failed": "Printful meldet einen Fehler.",
             "order_put_hold": "Printful hat den Auftrag angehalten.",
             "order_put_hold_approval": "Printful wartet auf eine Freigabe.",
             "order_refunded": "Printful hat erstattet.",
             "shipment_out_of_stock": "Printful meldet: nicht auf Lager.",
             "shipment_returned": "Die Sendung ist zurückgekommen.",
             "shipment_put_hold": "Printful hat die Sendung angehalten.",
             "shipment_put_hold_approval": "Printful wartet bei der Sendung auf eine Freigabe."}
# Stand eines Auftrags bei Printful (``data.order.status`` bzw. Reserveabgleich) → Stand der Bestellung.
PRINTFUL_STATES = {"draft": status_machine.PRINTFUL_DRAFT, "pending": status_machine.CONFIRMED,
                   "inprocess": status_machine.IN_PRODUCTION, "partial": status_machine.IN_PRODUCTION,
                   "fulfilled": status_machine.SHIPPED, "canceled": status_machine.CANCELLED,
                   "cancelled": status_machine.CANCELLED, "failed": status_machine.FAILED,
                   "onhold": status_machine.FAILED}
SHIPMENT_FIELDS = ("id", "carrier", "service", "tracking_number", "tracking_url", "estimated_delivery", "shipped_at",
                   "delivered_at", "status")


def _parse(body: bytes) -> dict | None:
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("type"), str) \
            or not isinstance(payload.get("data"), dict):
        return None
    return payload


def _external_id(data: dict) -> str | None:
    order = data.get("order") if isinstance(data.get("order"), dict) else {}
    value = order.get("external_id") or data.get("external_id")
    return str(value)[:64] if value else None


def _event_key(kind: str, external_id: str, occurred_at: Any) -> str:
    digest = hashlib.sha256(f"{kind}|{external_id}|{occurred_at}".encode()).hexdigest()[:32]
    return f"printful:{digest}"


def _shipment(data: dict) -> dict | None:
    raw = data.get("shipment")
    if not isinstance(raw, dict):
        return None
    out = {key: raw.get(key) for key in SHIPMENT_FIELDS if raw.get(key) not in (None, "")}
    url = str(out.get("tracking_url") or "")
    if url and not url.startswith("https://"):
        out.pop("tracking_url")  # nur sichere Links ins Konto
    return {key: (str(value)[:300] if not isinstance(value, (int, float)) else value) for key, value in out.items()}


async def _store_shipment(db, order_id: str, shipment: dict) -> None:
    order = await db.shop_orders.find_one({"id": order_id}, {"_id": 0, "shipments": 1}) or {}
    rows = [row for row in order.get("shipments") or [] if row.get("id") != shipment.get("id")]
    rows.append({**shipment, "updated_at": now_utc().isoformat()})
    await db.shop_orders.update_one({"id": order_id}, {"$set": {"shipments": rows[-10:]}})


async def _flag(db, order_id: str, reason: str, kind: str) -> None:
    await db.shop_orders.update_one({"id": order_id}, {"$set": {"attention": {
        "reason": reason, "source": f"printful:{kind}", "at": now_utc().isoformat()}}})


async def _move(db, order: dict, target: str | None, *, reason: str) -> str:
    """Den Stand nachführen; liefert ``changed``, ``unchanged`` oder ``skipped``."""
    if target is None:
        return "unchanged"
    try:
        _updated, changed = await status_machine.transition(db, order["id"], target, actor_id=ACTOR, source="printful",
                                                            reason=reason, tolerate_behind=True)
    except ShopError as exc:
        logger.warning("[printful-webhook] transition skipped: order=%s target=%s reason=%s", log_safe(order["id"]),
                       log_safe(target), log_safe(str(exc)))
        await _flag(db, order["id"], f"Printful meldet „{status_machine.label(target)}“, das passt nicht zum Stand "
                                     f"„{status_machine.label(order.get('status'))}“.", "state")
        return "skipped"
    return "changed" if changed else "unchanged"


async def apply(db, payload: dict) -> dict:
    """Eine geprüfte Meldung anwenden. Liefert ``{"result": …}`` mit ``applied``, ``duplicate`` oder ``ignored``."""
    kind, data = payload["type"], payload["data"]
    external_id = _external_id(data)
    if kind not in EVENT_TARGETS or not external_id:
        logger.info("[printful-webhook] ignored: type=%s", log_safe(kind[:60]))
        return {"result": "ignored", "type": kind[:60]}
    order = await db.shop_orders.find_one({"printful_external_id": external_id}, {"_id": 0})
    if not order:
        logger.warning("[printful-webhook] unknown order: type=%s", log_safe(kind))
        return {"result": "ignored", "type": kind, "reason": "unknown_order"}
    target = EVENT_TARGETS[kind]
    if kind == "order_updated":
        printful_state = str(((data.get("order") or {}) if isinstance(data.get("order"), dict) else {}).get("status")
                             or "")
        target = PRINTFUL_STATES.get(printful_state)
    _event, created = await append_event(
        db, order["id"], f"printful.{kind}", actor_id=ACTOR,
        event_key=_event_key(kind, external_id, payload.get("occurred_at")),
        data={"type": kind, "occurred_at": str(payload.get("occurred_at") or "")[:40],
              "retries": payload.get("retries") if isinstance(payload.get("retries"), int) else None})
    if not created:
        return {"result": "duplicate", "type": kind}
    shipment = _shipment(data)
    if shipment:
        await _store_shipment(db, order["id"], shipment)
    if kind in ATTENTION:
        await _flag(db, order["id"], ATTENTION[kind], kind)
    moved = await _move(db, order, target, reason=f"Printful: {kind}")
    return {"result": "applied", "type": kind, "status": moved}


async def handle(db, body: bytes, signature: str | None, secret_hex: str | None) -> dict:
    """Der ganze Weg einer Zustellung: Größe, Signatur, Form, Anwenden. Wirft nie - die Route antwortet passend."""
    if len(body) > MAX_BODY_BYTES:
        return {"result": "rejected", "reason": "too_large"}
    if not secret_hex:
        logger.warning("[printful-webhook] rejected: no secret configured")
        return {"result": "rejected", "reason": "not_configured"}
    if not verify_webhook_signature(body, signature, secret_hex):
        logger.warning("[printful-webhook] rejected: bad signature")
        return {"result": "rejected", "reason": "signature"}
    payload = _parse(body)
    if payload is None:
        return {"result": "rejected", "reason": "malformed"}
    return await apply(db, payload)


async def reconcile(db, provider: FulfillmentProvider, *, limit: int = 200) -> dict:
    """Reserveabgleich: offene Bestellungen mit Printful-Auftrag bei Printful abfragen und den Stand nachführen."""
    counts = {"checked": 0, "changed": 0, "skipped": 0, "failed": 0}
    query = {"printful_order_id": {"$nin": [None, ""]}, "status": {"$nin": sorted(status_machine.CLOSED)}}
    orders = await db.shop_orders.find(query, {"_id": 0}).to_list(limit)
    for order in orders:
        counts["checked"] += 1
        try:
            remote = await provider.get_order(PrintfulOrderId(int(order["printful_order_id"])))
        except (FulfillmentError, TypeError, ValueError) as exc:
            counts["failed"] += 1
            logger.warning("[printful-reconcile] lookup failed: order=%s error=%s", log_safe(order["id"]),
                           log_safe(type(exc).__name__))
            continue
        target = PRINTFUL_STATES.get(remote.status)
        result = await _move(db, order, target, reason=f"Reserveabgleich: Printful „{remote.status}“")
        if result == "changed":
            counts["changed"] += 1
        elif result == "skipped":
            counts["skipped"] += 1
    if counts["checked"]:
        logger.info("[printful-reconcile] %s", counts)
    return counts
