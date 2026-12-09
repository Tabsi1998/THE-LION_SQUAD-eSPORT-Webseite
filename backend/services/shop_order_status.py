"""Bestellstatus als feste Statusmaschine (#1716).

Die einzige Quelle für Stände und erlaubte Übergänge einer Shop-Bestellung. Routen setzen ``status`` nie selbst; sie
rufen ``transition`` auf. Der Hauptweg:

    bestellt → wartet auf Zahlung → bezahlt → wartet auf Freigabe → bei Printful angelegt → bestätigt
    → in Produktion → versendet → zugestellt

Dazu die Zweige „Preis geändert“ (#2135), „Fehler“, „Retoure“, „storniert“ und „abgelaufen“. Endzustände haben keinen
Ausgang mehr (``TERMINAL``); „zugestellt“ kann noch zur Retoure werden.

Bestellstatus und Zahlungsstand der Rechnung sind getrennt: Dolibarr ist führend für offen, teilweise bezahlt,
überfällig und gutgeschrieben (#1717). Die Bestellung wechselt erst bei vollständiger Zahlung nach „bezahlt“;
„überfällig“ ist kein Bestellstatus und storniert nichts.

Regeln von ``transition``:

- **Idempotent:** Steht die Bestellung schon im Zielstand, ändert ein zweiter Aufruf nichts und schreibt kein
  Ereignis (``changed = False``). Mit ``tolerate_behind`` gilt das auch für eine verspätete Meldung, deren Ziel auf
  dem Hauptweg schon hinter dem aktuellen Stand liegt (etwa „bestätigt“ nach „versendet“).
- **Versionsprüfung:** Jede Änderung erhöht ``status_version``. Geschrieben wird nur, wenn Stand und Version noch
  gelten (``find_one_and_update``). Wer mit ``expected_version`` einen veralteten Stand ändern will oder ein
  Wettrennen verliert, bekommt ``ShopConflict`` - von zwei gleichzeitigen Übergängen gewinnt genau einer.
- **Verlauf:** Jeder Übergang hängt das Ereignis ``order.status`` an (von, nach, Quelle, Grund, Version; wer und wann
  trägt das Ereignis selbst). Der Schlüssel ``status:<version>`` macht es je Version einmalig. Nie eine Anschrift.
- Finanzen (``source = "finance"``) ändert den Stand nur mit Grund.
"""
from __future__ import annotations

import logging

from pymongo import ReturnDocument

from models import now_utc
from services.log_safe import log_safe
from services.shop_common import ShopConflict, ShopError
from services.shop_order_events import append_event

logger = logging.getLogger("tls-arena.shop-order-status")

PLACED = "placed"
AWAITING_PAYMENT = "awaiting_payment"
PAID = "paid"
AWAITING_RELEASE = "awaiting_release"
PRICE_CHANGED = "price_changed"  # = shop_pricing.STATUS_PRICE_CHANGED (#2135)
PRINTFUL_DRAFT = "printful_draft"
CONFIRMED = "confirmed"
IN_PRODUCTION = "in_production"
SHIPPED = "shipped"
DELIVERED = "delivered"
FAILED = "failed"
RETURNED = "returned"
CANCELLED = "cancelled"
EXPIRED = "expired"

LABELS = {
    PLACED: "bestellt",
    AWAITING_PAYMENT: "wartet auf Zahlung",
    PAID: "bezahlt",
    AWAITING_RELEASE: "wartet auf Freigabe",
    PRICE_CHANGED: "Preis geändert",
    PRINTFUL_DRAFT: "bei Printful angelegt",
    CONFIRMED: "bestätigt",
    IN_PRODUCTION: "in Produktion",
    SHIPPED: "versendet",
    DELIVERED: "zugestellt",
    FAILED: "Fehler",
    RETURNED: "Retoure",
    CANCELLED: "storniert",
    EXPIRED: "abgelaufen",
}

# Der Hauptweg in seiner Reihenfolge - für verspätete Meldungen (``tolerate_behind``).
MAIN_LINE = (PLACED, AWAITING_PAYMENT, PAID, AWAITING_RELEASE, PRINTFUL_DRAFT, CONFIRMED, IN_PRODUCTION, SHIPPED,
             DELIVERED)

TRANSITIONS: dict[str, frozenset[str]] = {
    PLACED: frozenset({AWAITING_PAYMENT, PRICE_CHANGED, CANCELLED, FAILED}),
    AWAITING_PAYMENT: frozenset({PAID, CANCELLED, EXPIRED, FAILED}),
    PAID: frozenset({AWAITING_RELEASE, PRICE_CHANGED, CANCELLED, FAILED}),
    AWAITING_RELEASE: frozenset({PRINTFUL_DRAFT, PRICE_CHANGED, CANCELLED, FAILED}),
    # Die Leitung entscheidet: zum neuen Preis freigeben oder stornieren. Unbezahlt geht es zurück zur Zahlung.
    PRICE_CHANGED: frozenset({AWAITING_PAYMENT, AWAITING_RELEASE, CANCELLED}),
    PRINTFUL_DRAFT: frozenset({CONFIRMED, CANCELLED, FAILED}),
    # Printful meldet „in Produktion“ nicht immer - „versendet“ darf direkt folgen.
    CONFIRMED: frozenset({IN_PRODUCTION, SHIPPED, CANCELLED, FAILED}),
    IN_PRODUCTION: frozenset({SHIPPED, FAILED}),
    SHIPPED: frozenset({DELIVERED, RETURNED, FAILED}),
    DELIVERED: frozenset({RETURNED}),
    # Nach einem Fehler (angehalten, abgelehnt) prüft Finanzen: erneut freigeben oder stornieren; unbezahlt zurück zur
    # Zahlung.
    FAILED: frozenset({AWAITING_PAYMENT, AWAITING_RELEASE, CANCELLED}),
    RETURNED: frozenset(),
    CANCELLED: frozenset(),
    EXPIRED: frozenset(),
}

# Zur Produktion nur bezahlt (QA #2795): Diese Stände setzen ``paid_at`` voraus, das der Übergang nach „bezahlt“
# setzt. So führt kein Umweg über „Fehler“ oder „Preis geändert“ eine unbezahlte Bestellung zu Printful.
REQUIRES_PAYMENT = frozenset({AWAITING_RELEASE, PRINTFUL_DRAFT})
NOT_PAID = "Die Bestellung ist noch nicht bezahlt - erst nach dem Zahlungseingang geht sie in die Freigabe."

TERMINAL = frozenset(state for state, targets in TRANSITIONS.items() if not targets)
# Abgeschlossen für Aufbewahrung und Dateien: kein Auftrag braucht die Bestellung mehr.
CLOSED = TERMINAL | {DELIVERED}
SOURCES = ("system", "finance", "printful", "dolibarr", "buyer")
REASON_MAX = 300

STALE = "Die Bestellung wurde inzwischen geändert - bitte neu laden und erneut versuchen."


def label(state: str | None) -> str:
    return LABELS.get(str(state or ""), str(state or "unbekannt"))


def allowed(current: str | None, target: str) -> bool:
    return target in TRANSITIONS.get(str(current or ""), frozenset())


def is_behind(current: str | None, target: str) -> bool:
    """Liegt ``target`` auf dem Hauptweg schon hinter ``current``? (verspätete Meldung)"""
    if current not in MAIN_LINE or target not in MAIN_LINE:
        return False
    return MAIN_LINE.index(target) < MAIN_LINE.index(current)


def version_of(order: dict) -> int:
    return int(order.get("status_version") or 0)


def version_filter(version: int) -> dict:
    """Bestellungen von vor #1716 haben noch keine Version - sie gelten als 0."""
    return {"status_version": version} if version else {"status_version": {"$in": [None, 0]}}


async def _load(db, order_id: str) -> dict | None:
    return await db.shop_orders.find_one({"id": order_id}, {"_id": 0})


async def transition(db, order_id: str, target: str, *, actor_id: str | None, source: str,
                     reason: str | None = None, expected_version: int | None = None,
                     tolerate_behind: bool = False) -> tuple[dict, bool]:
    """Die Bestellung nach ``target`` bringen. Liefert ``(bestellung, geändert)``.

    ``ShopError`` bei unbekanntem Stand, unbekannter Quelle, fehlendem Grund (Finanzen) oder verbotenem Übergang;
    ``ShopConflict``, wenn ``expected_version`` nicht mehr gilt oder ein gleichzeitiger Übergang schneller war."""
    if target not in LABELS:
        raise ShopError("Unbekannter Stand einer Bestellung.")
    if source not in SOURCES:
        raise ShopError("Unbekannte Quelle für einen Statuswechsel.")
    clean_reason = str(reason or "").strip()[:REASON_MAX] or None
    if source == "finance" and not clean_reason:
        raise ShopError("Bitte einen Grund für die Änderung angeben.")
    order = await _load(db, order_id)
    if not order:
        raise ShopError("Bestellung nicht gefunden.")
    current, version = order.get("status"), version_of(order)
    if current == target or (tolerate_behind and is_behind(current, target)):
        return order, False
    if expected_version is not None and int(expected_version) != version:
        raise ShopConflict(STALE)
    if not allowed(current, target):
        raise ShopError(f"Von „{label(current)}“ nach „{label(target)}“ geht es nicht.")
    if target in REQUIRES_PAYMENT and not order.get("paid_at"):
        raise ShopError(NOT_PAID)
    now = now_utc().isoformat()
    changes = {"status": target, "status_changed_at": now, "updated_at": now}
    if target == PAID:
        changes["paid_at"] = now
    updated = await db.shop_orders.find_one_and_update(
        {"id": order_id, "status": current, **version_filter(version)},
        {"$set": changes, "$inc": {"status_version": 1}},
        return_document=ReturnDocument.AFTER)
    if updated:
        updated.pop("_id", None)  # ohne Projektion: mongomock liefert mit ``{"_id": 0}`` und AFTER nichts
    else:
        fresh = await _load(db, order_id)
        if fresh and fresh.get("status") == target:
            return fresh, False  # dieselbe Meldung kam gleichzeitig zweimal
        logger.warning("[shop-order-status] transition lost the race: order=%s target=%s", log_safe(order_id),
                       log_safe(target))
        raise ShopConflict(STALE)
    await record(db, order_id, current, target, version + 1, actor_id=actor_id, source=source, reason=clean_reason)
    if target in ENDS_BILLING:
        await _end_billing(db, order_id, target, clean_reason)
    return updated, True


# Storniert oder abgelaufen (#1717): kein Beleg mehr anlegen. Gibt es ihn schon, bleibt er - die Finanzverwaltung bekommt
# den Prüffall „Storniert, Beleg existiert“ und, mit Schalter, einen Gutschrift-Entwurf (wie bei Events).
ENDS_BILLING = frozenset({CANCELLED, EXPIRED})


async def _end_billing(db, order_id: str, target: str, reason: str | None) -> None:
    from services import billing_orders

    await billing_orders.cancel_orders_for(db, kind="shop", registration_id=order_id,
                                           reason=reason or f"Bestellung {label(target)}")


async def record(db, order_id: str, current: str | None, target: str, version: int, *, actor_id: str | None,
                 source: str, reason: str | None) -> None:
    """Das Ereignis ``order.status`` zu einem Übergang - auch für Übergänge, die ein anderer Schritt atomar mit eigenen
    Feldern schreibt (``recheck_before_release`` → „Preis geändert“)."""
    await append_event(db, order_id, "order.status", actor_id=actor_id, event_key=f"status:{version}",
                       data={"from": current, "to": target, "source": source, "reason": reason, "version": version})
