"""Statusmeldungen von Printful (#1720): Webhooks und täglicher Reserveabgleich.

Printful meldet Änderungen an Aufträgen per Webhook (v2, signiert mit ``x-pf-webhook-signature``). Dieses Modul prüft die
Signatur, ordnet die Meldung der Bestellung zu (``external_id`` = ``shop_orders.printful_external_id``) und führt den
Stand über die Statusmaschine nach (``shop_order_status.transition``, Quelle ``printful``):

- **Signatur:** ohne gültige Signatur passiert nichts (``rejected``); das Log nennt nur den Grund, nie den Rumpf.
- **Wiederholungen:** Printful schickt eine Meldung bei Fehlern erneut (mit höherem ``retries``). Jede Meldung steht als
  Ereignis ``printful.<typ>`` mit festem Schlüssel aus Typ, Auftrag, Sendung und Zeitpunkt im Verlauf - eine zweite
  Zustellung ändert nichts (``duplicate``). Das Ereignis wird erst **nach** Sendung, Markierung und Statuswechsel
  geschrieben (alle drei wiederholbar): bricht etwas ab (500), wirkt Printfuls Wiederholung noch.
- **Gleichzeitige Meldungen:** Verliert ein Statuswechsel das Wettrennen (``ShopConflict``), wird er mit dem neuen Stand
  wiederholt - nicht als verbotener Übergang verworfen.
- **Vertauschte Reihenfolge:** Eine verspätete Meldung, deren Stand hinter dem aktuellen liegt, ändert nichts
  (``tolerate_behind``). Liegt das Ziel auf dem Hauptweg voraus, aber nicht direkt erreichbar (etwa „zugestellt“ vor
  „versendet“), geht es über die Zwischenstände. Ein Übergang, den die Statusmaschine nicht erlaubt, wird nur vermerkt
  (``skipped``) und bekommt eine Markierung für Finanzen.
- **Mehrere Pakete:** Jede Sendung steht einzeln an der Bestellung. „Zugestellt“ gilt für die Bestellung erst, wenn
  jede bekannte Sendung zugestellt ist und Printful den Auftrag nicht als „teilweise“ meldet. Kommt ein weiteres Paket
  erst nach der Zustellung des ersten, steht die Bestellung schon auf „zugestellt“ - bewusst so, Printful nennt die
  Zahl der Pakete vorab nicht.
  Eine stornierte Sendung (``shipment_canceled``) bleibt mit ``canceled`` stehen, zählt dafür aber nicht mehr - die
  Ersatzsendung entscheidet.
- **Angehalten und Fehler:** setzen den Stand „Fehler“ und die Markierung ``attention`` an der Bestellung - die
  Bestellübersicht (#1723) zeigt sie Finanzen als Aufgabe. Jede Markierung steht als Ereignis ``order.attention`` im
  Verlauf (je Meldung einmal); ``covered`` sagt, ob der Statuswechsel sie Finanzen schon meldet („Fehler“, „Retoure“) -
  sonst meldet sie der Postausgang als Prüffall (#1722).
- **Sendung:** Tracking-Link, Sendungsnummer, Versanddienst und voraussichtliche Zustellung stehen an der Bestellung
  (``shipments``) - ohne Anschrift. Nach der Kontolöschung kommen Sendungsnummer und Tracking-Link nicht mehr dazu.
- **Unbekannte oder nicht bestellbezogene Meldungen** (Katalog, Mockups) werden nur protokolliert (``ignored``).

``reconcile`` fragt täglich offene Bestellungen mit Printful-Auftrag bei Printful ab - die am längsten nicht geprüften
zuerst (``printful_checked_at``) - und holt verpasste Meldungen nach (Reserveabgleich). „Zugestellt“ kennt Printful
nur je Sendung: Sind alle gespeicherten Sendungen zugestellt, holt der Abgleich den Stand nach.
"""
from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from models import now_utc
from services import shop_operations
from services import shop_order_status as status_machine
from services.log_safe import log_safe
from services.printful_client import verify_webhook_signature
from services.shop_common import SHIPMENT_PERSONAL, ShopConflict, ShopError, scrub_erased_shipments
from services.shop_fulfillment import FulfillmentError, FulfillmentPermanent, FulfillmentProvider, PrintfulOrderId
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
# Wie oft ein verlorenes Wettrennen wiederholt wird; danach 500, Printful wiederholt die Meldung.
CONFLICT_RETRIES = 5
# Kennung einer Sendung, wenn Printful keine mitschickt - sonst scheitert der Positionsoperator (500 ohne Ende).
NO_SHIPMENT_ID = "ohne-kennung"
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


def _event_key(kind: str, external_id: str, occurred_at: Any, shipment_id: Any = None) -> str:
    digest = hashlib.sha256(f"{kind}|{external_id}|{shipment_id or ''}|{occurred_at}".encode()).hexdigest()[:32]
    return f"printful:{digest}"


def _shipment(data: dict) -> dict | None:
    raw = data.get("shipment")
    if not isinstance(raw, dict):
        return None
    out = {key: raw.get(key) for key in SHIPMENT_FIELDS if raw.get(key) not in (None, "")}
    url = str(out.get("tracking_url") or "")
    if url and not url.startswith("https://"):
        out.pop("tracking_url")  # nur sichere Links ins Konto
    out.setdefault("id", NO_SHIPMENT_ID)
    return {key: (str(value)[:300] if not isinstance(value, (int, float)) else value) for key, value in out.items()}


async def _store_shipment(db, order_id: str, shipment: dict, *, delivered: bool = False, canceled: bool = False,
                          erased: bool = False) -> list[dict]:
    """Die Sendung ergänzen (gleiche Kennung: zusammenführen, neue Werte gewinnen) - je Feld atomar, damit zwei
    gleichzeitige Pakete sich nicht überschreiben. Nach der Kontolöschung (``erased``) ohne Sendungsnummer und
    Tracking-Link. Liefert alle Sendungen."""
    if erased:
        shipment = {key: value for key, value in shipment.items() if key not in SHIPMENT_PERSONAL}
    row = {**shipment, "updated_at": now_utc().isoformat(), **({"delivered": True} if delivered else {}),
           **({"canceled": True} if canceled else {})}
    shipment_id = shipment.get("id")
    for _attempt in range(CONFLICT_RETRIES):
        known = await db.shop_orders.update_one(
            {"id": order_id, "shipments.id": shipment_id},
            {"$set": {f"shipments.$.{key}": value for key, value in row.items()}})
        if known.matched_count:
            break
        added = await db.shop_orders.update_one(
            {"id": order_id, "shipments.id": {"$ne": shipment_id}},
            {"$push": {"shipments": {"$each": [row], "$slice": -10}}})
        if added.matched_count:
            break
    # Lief die Kontolöschung gerade zwischen Lesen und Speichern: Sendungsnummer und Link gleich wieder entfernen.
    return await scrub_erased_shipments(db, order_id, retries=CONFLICT_RETRIES)


def all_delivered(shipments: list[dict] | None) -> bool:
    """Jede nicht stornierte Sendung ist zugestellt - eine stornierte (und ersetzte) zählt nicht mehr als offen."""
    rows = [row for row in shipments or [] if not row.get("canceled")]
    return bool(rows) and all(row.get("delivered") for row in rows)


# Diese Stände meldet der Postausgang (#1722) schon an Finanzen - eine Markierung dazu wäre eine Doppelmeldung.
COVERED_TARGETS = (status_machine.FAILED, status_machine.RETURNED)


async def _flag(db, order_id: str, reason: str, kind: str, *, key: str, covered: bool = False) -> None:
    await db.shop_orders.update_one({"id": order_id}, {"$set": {"attention": {
        "reason": reason, "source": f"printful:{kind}", "at": now_utc().isoformat()}}})
    await append_event(db, order_id, "order.attention", actor_id=ACTOR, event_key=f"attention:{key}",
                       data={"reason": reason, "source": f"printful:{kind}", "covered": covered})


def _steps(current: str | None, target: str) -> list[str]:
    """Der Weg zu ``target``: direkt, oder - liegt es auf dem Hauptweg ab „bei Printful angelegt“ voraus - über die
    Zwischenstände, jeweils so weit wie erlaubt (etwa „in Produktion“ → „versendet“ → „zugestellt“)."""
    line = status_machine.MAIN_LINE
    start = line.index(status_machine.PRINTFUL_DRAFT)
    if status_machine.allowed(current, target) or current not in line[start:] or target not in line \
            or line.index(target) <= line.index(current):
        return [target]
    steps, here = [], current
    while here != target:
        ahead = [state for state in line[line.index(here) + 1:line.index(target) + 1]
                 if status_machine.allowed(here, state)]
        if not ahead:
            return [target]  # kein Weg - der Übergang scheitert und wird vermerkt
        here = ahead[-1]
        steps.append(here)
    return steps


async def _transition(db, order_id: str, target: str, *, reason: str) -> bool:
    """Ein Statuswechsel; ein verlorenes Wettrennen wird mit dem neuen Stand wiederholt."""
    for attempt in range(1, CONFLICT_RETRIES + 1):
        try:
            _updated, changed = await status_machine.transition(db, order_id, target, actor_id=ACTOR,
                                                                source="printful", reason=reason, tolerate_behind=True)
            return changed
        except ShopConflict:
            if attempt == CONFLICT_RETRIES:
                raise
    raise AssertionError("unreachable")


async def _move(db, order: dict, target: str | None, *, reason: str, key: str) -> str:
    """Den Stand nachführen; liefert ``changed``, ``unchanged`` oder ``skipped``. ``ShopConflict`` nach mehreren
    verlorenen Wettrennen geht weiter (500, Printful wiederholt)."""
    if target is None:
        return "unchanged"
    changed = False
    try:
        fresh = await db.shop_orders.find_one({"id": order["id"]}, {"_id": 0, "status": 1}) or order
        for step in _steps(fresh.get("status"), target):
            changed = await _transition(db, order["id"], step, reason=reason) or changed
    except ShopConflict:
        raise
    except ShopError as exc:
        current = (await db.shop_orders.find_one({"id": order["id"]}, {"_id": 0, "status": 1}) or order).get("status")
        logger.warning("[printful-webhook] transition skipped: order=%s target=%s reason=%s", log_safe(order["id"]),
                       log_safe(target), log_safe(str(exc)))
        await _flag(db, order["id"], f"Printful meldet „{status_machine.label(target)}“, das passt nicht zum Stand "
                                     f"„{status_machine.label(current)}“.", "state", key=f"{key}:state")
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
    printful_state = str(((data.get("order") or {}) if isinstance(data.get("order"), dict) else {}).get("status")
                         or "")
    if kind == "order_updated":
        target = PRINTFUL_STATES.get(printful_state)
    shipment = _shipment(data)
    event_key = _event_key(kind, external_id, payload.get("occurred_at"), (shipment or {}).get("id"))
    if await db.shop_order_events.find_one({"order_id": order["id"], "event_key": event_key}, {"_id": 1}):
        return {"result": "duplicate", "type": kind}
    # Erst alle (wiederholbaren) Schritte, dann das Ereignis: bricht etwas ab, wirkt Printfuls Wiederholung noch.
    if shipment:
        shipments = await _store_shipment(db, order["id"], shipment, delivered=kind == "shipment_delivered",
                                          canceled=kind == "shipment_canceled", erased=bool(order.get("anonymized_at")))
        if kind == "shipment_delivered" and (not all_delivered(shipments) or printful_state == "partial"):
            target = None  # ein anderes Paket ist noch unterwegs
    if kind in ATTENTION:
        await _flag(db, order["id"], ATTENTION[kind], kind, key=event_key,
                    covered=EVENT_TARGETS.get(kind) in COVERED_TARGETS)
    moved = await _move(db, order, target, reason=f"Printful: {kind}", key=event_key)
    _event, created = await append_event(
        db, order["id"], f"printful.{kind}", actor_id=ACTOR, event_key=event_key,
        data={"type": kind, "occurred_at": str(payload.get("occurred_at") or "")[:40],
              "retries": payload.get("retries") if isinstance(payload.get("retries"), int) else None})
    if not created:
        return {"result": "duplicate", "type": kind}  # dieselbe Meldung kam gleichzeitig zweimal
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
    await shop_operations.record_webhook(db, payload["type"])  # Betrieb → Checks (#1730): Printful stellt noch zu
    return await apply(db, payload)


MISSING_AT_PRINTFUL = "Printful kennt den Auftrag nicht mehr – Stand und Zahlung prüfen."


async def reconcile(db, provider: FulfillmentProvider, *, limit: int = 200, record: bool = True,
                    missing_ok: bool = False) -> dict:
    """Reserveabgleich: offene Bestellungen mit Printful-Auftrag bei Printful abfragen und den Stand nachführen.
    ``record``: Zeit und Zähler für Betrieb → Checks merken (#1730); der Abgleich nach einer Wiederherstellung merkt
    selbst. ``missing_ok`` (nur nach einer Wiederherstellung): ein Auftrag, den Printful nicht mehr kennt (etwa ein nach
    dem Backup gelöschter Entwurf), wird markiert und als ``missing`` gezählt statt als Fehler - sonst fiele die Sperre
    nie von selbst."""
    counts = {"checked": 0, "changed": 0, "skipped": 0, "failed": 0}
    if missing_ok:
        counts["missing"] = 0
    query = {"printful_order_id": {"$nin": [None, ""]}, "status": {"$nin": sorted(status_machine.CLOSED)}}
    # Am längsten nicht geprüfte zuerst (nie geprüfte vorne) - sonst kämen hinter ``limit`` hängenden nie andere dran.
    orders = await db.shop_orders.find(query, {"_id": 0}).sort([("printful_checked_at", 1), ("created_at", 1)]) \
        .to_list(limit)
    for order in orders:
        counts["checked"] += 1
        await db.shop_orders.update_one({"id": order["id"]}, {"$set": {"printful_checked_at": now_utc().isoformat()}})
        try:
            remote = await provider.get_order(PrintfulOrderId(int(order["printful_order_id"])))
        except (FulfillmentError, TypeError, ValueError) as exc:
            if missing_ok and isinstance(exc, FulfillmentPermanent) and exc.reason == "not_found":
                counts["missing"] += 1
                await _flag(db, order["id"], MISSING_AT_PRINTFUL, "reconcile",
                            key=f"reconcile:not_found:{status_machine.version_of(order)}")
                continue
            counts["failed"] += 1
            logger.warning("[printful-reconcile] lookup failed: order=%s error=%s", log_safe(order["id"]),
                           log_safe(type(exc).__name__))
            continue
        target = PRINTFUL_STATES.get(remote.status)
        if target == status_machine.SHIPPED and all_delivered(order.get("shipments")):
            target = status_machine.DELIVERED  # die Zustellmeldung ging verloren, die Sendungen sagen es
        # Je Stand der Bestellung und Meldung von Printful einmal - nicht jeden Tag eine neue Markierung.
        result = await _move(db, order, target, reason=f"Reserveabgleich: Printful „{remote.status}“",
                             key=f"reconcile:{remote.status}:{status_machine.version_of(order)}")
        if result == "changed":
            counts["changed"] += 1
        elif result == "skipped":
            counts["skipped"] += 1
    if counts["checked"]:
        logger.info("[printful-reconcile] %s", counts)
    if record:
        await shop_operations.record_reconcile(db, counts)
    return counts


# Öffentliche Namen für den Abgleich nach einer Wiederherstellung (``shop_restore``, #1730).
flag = _flag
steps = _steps
transition = _transition
