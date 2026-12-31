"""Shop-Bestellungen als Rechnungsaufträge (#1717): jede Bestellung ergibt in Dolibarr genau eine Rechnung.

Die Bestellung (``shop_orders``, #1703) ist schon eingefroren - hier wird daraus der Preis-Snapshot eines Auftrags
(``billing_orders``, Art ``shop``), wie bei Events und Turnieren. Ab dort gilt derselbe Weg: Geschäftspartner,
Beleg mit ``ref_ext`` (nie doppelt), Stand und Zahlung zurücklesen, Prüffälle, Gutschrift-Entwurf bei Storno.

Zeilen der Rechnung nach dem Vertrag aus #2135 (``shop_pricing.invoice_lines``; Bruttobeträge wie eingefroren, die
Summe ist genau der Gesamtbetrag der Bestellung):

- je Position eine Zeile „Produkt - Farbe / Größe“ mit Menge und Einzelpreis; der Vereinsaufschlag öffentlicher Käufe
  steckt in dieser Zeile. Geht der Zeilenbetrag nicht in ganzen Cent durch die Menge auf (Anteil aus der Schätzung von
  Printful), steht die Menge im Text und die Zeile zählt einmal.
- „Versand“ und, wenn größer 0, „Zusatzkosten Printful“.
- Darunter „Shop-Bestellung LSW-… am TT.MM.JJJJ“. **Nie ein Gamertag und nie die Vereinsnummer** (Entscheidung Obmann,
  08.12.2026) - auch nicht in Produktoptionen.

Steuer: Die Positionen tragen das Steuerprofil ihres Produkts, Versand und Zusatzkosten das der Bestellung (aus den
Steuerregeln der Shop-Einstellungen, #1701). Der Pflichttext der Steuerregeln steht im öffentlichen Vermerk. Solange eines
fehlt (#1701 ist offen), ist der Snapshot ``tax_open`` - der Beleg bleibt dann immer Entwurf, die Steuer setzt die
Finanzverwaltung in Dolibarr. Waren sind Typ 0 und verweisen über ``fk_product`` auf ihr Produkt ``SHOP-…``, sobald der
Abgleich es angelegt hat (#3035, ``dolibarr_products``) - sonst bleiben sie freie Zeilen. Versand und Zusatzkosten sind
freie Leistungen (Typ 1) - Leistungsartikel im Vereinsmodul braucht es dafür nicht.

Nachgeholt wird im Rechnungs-Job (``billing_repair``) vor dem Einsortieren: jede offene Bestellung ohne Auftrag bekommt
genau einen - der eindeutige ``booking_key`` fängt auch zwei gleichzeitige Läufe ab.
"""
from __future__ import annotations

import hashlib
import json
import logging

from services import billing_orders, shop_order_status, shop_orders, shop_pricing
from models import now_utc
from services.billing_amounts import invoice_fields
from services.billing_facts import _club_date
from services.log_safe import log_safe
from services.shop_common import ShopError

logger = logging.getLogger("tls.billing.shop")

KIND = "shop"
# Alle Shop-Aufträge hängen an einer Quelle - die Finanzübersicht filtert damit „Shop“.
SOURCE_ID = "shop"
SOURCE_NAME = "Vereinsshop"
# Stände, in denen eine Bestellung noch eine Rechnung braucht. Spätere Stände haben ihren Auftrag schon.
BILLABLE = (shop_order_status.PLACED, shop_order_status.AWAITING_PAYMENT)
GOODS, SERVICE = 0, 1
BATCH = 200


def order_number(order: dict) -> str:
    """Die Bestellnummer für Käufer, Verwendungszweck und Rechnung: „LSW-“ und zehn Zeichen der Kennung."""
    return "LSW-" + str(order["id"]).replace("-", "")[:10].upper()


def _position(key: str, label: str, quantity: int, total_cents: int, tax_profile: str | None, product_type: int,
              dolibarr_product_id: int | None = None) -> dict:
    """Eine Zeile. Brutto in ganzen Cent; geht der Betrag nicht in der Menge auf, zählt die Zeile einmal."""
    quantity = max(1, int(quantity))
    if quantity > 1 and total_cents % quantity:
        label, quantity = f"{quantity} × {label}", 1
    row = {"key": key, "label": label, "quantity": quantity, "unit_cents": total_cents // quantity,
           "total_cents": total_cents, "basis": "per_order", "tax_profile": tax_profile, "product_type": product_type}
    if dolibarr_product_id:
        row["dolibarr_product_id"] = dolibarr_product_id   # Zeile verweist auf das Dolibarr-Produkt SHOP-… (#3035)
    return row


async def positions(db, order: dict, items: list[dict]) -> list[dict]:
    """Die Rechnungszeilen nach dem Vertrag aus #2135 (``shop_pricing.invoice_lines``, brutto ohne eigenen Steuerausweis,
    bis #1701 entschieden ist): Ware je Artikel samt Vereinsaufschlag, Versand, Zusatzkosten. ``ShopError``, wenn die
    Zeilen nicht genau den Gesamtbetrag ergeben. Ohne Gamertag, Vereinsnummer oder Optionen."""
    frozen = order.get("frozen") or {}
    shown = await shop_orders.items_view(db, items)   # „Schwarz / M“ statt „Black / M“
    ordered = sorted(shown, key=lambda row: int(row.get("position") or 0))
    lines = shop_pricing.invoice_lines(order, ordered, show_tax=False)
    linked = {row["id"]: int(row["dolibarr_sync"]["product_id"])
              async for row in db.shop_products.find({"id": {"$in": [i.get("product_id") for i in ordered]}},
                                                     {"_id": 0, "id": 1, "dolibarr_sync.product_id": 1})
              if (row.get("dolibarr_sync") or {}).get("product_id")}
    rows, item_index = [], 0
    for line in lines:
        if line["kind"] == "item":
            item = ordered[item_index]
            item_index += 1
            rows.append(_position(f"item:{item.get('position')}", line["label"], line["quantity"], line["total_cents"],
                                  item.get("tax_profile"), GOODS,
                                  linked.get(item.get("product_id"))))
        else:
            rows.append(_position(line["kind"], line["label"], 1, line["total_cents"], frozen.get("tax_profile"), SERVICE))
    return rows


async def snapshot(db, order: dict, items: list[dict], user: dict | None) -> dict:
    """Der eingefrorene Preis des Auftrags. Der Hash hängt nur an Bestellung und Zeilen - derselbe Aufruf ergibt
    denselben Schlüssel, nie einen zweiten Auftrag."""
    frozen = order.get("frozen") or {}
    rows = await positions(db, order, items)
    body = {
        "currency": frozen.get("currency") or "EUR",
        "positions": rows,
        "total_cents": int(frozen.get("total_cents") or 0),
        "recipient": {"user_id": order.get("user_id"), "display_name": (user or {}).get("display_name") or (user or {}).get("username"),
                      "email": (user or {}).get("email")},
        "source": {"kind": KIND, "id": SOURCE_ID, "registration_id": order["id"], "order_number": order_number(order),
                   "ordered_on": _club_date(order.get("created_at")), "buyer_kind": frozen.get("buyer_kind")},
        "accepted_at": order.get("created_at"),
        # Pflichttext der Steuerregeln (#1701), wie beim Bestellen eingefroren - steht im öffentlichen Vermerk.
        **({"tax_note": frozen["tax_note"]} if frozen.get("tax_note") else {}),
        # Ohne Steuerprofil (#1701) bleibt der Beleg Entwurf - die Finanzverwaltung setzt die Steuer in Dolibarr.
        "tax_open": any(not row.get("tax_profile") for row in rows),
    }
    stable = {"order_id": order["id"], "positions": rows, "total_cents": body["total_cents"], "currency": body["currency"]}
    return {**body, "hash": hashlib.sha256(json.dumps(stable, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()}


async def ensure_order(db, order: dict) -> dict | None:
    """Der Rechnungsauftrag einer Bestellung - vorhandenen nehmen, sonst genau einen anlegen. Ergeben die Zeilen nicht den
    Gesamtbetrag (darf nach #2135 nicht vorkommen), entsteht kein Auftrag: ``billing_error`` an der Bestellung, der Job
    lässt sie liegen, die Finanzverwaltung rechnet von Hand ab."""
    if int((order.get("frozen") or {}).get("total_cents") or 0) <= 0:
        return None
    if order.get("order_source") in shop_orders.UNBILLED_SOURCES:
        return None  # bezahlt über eine andere Rechnung (#2963, Vereins-T-Shirt) - nie ein zweiter Beleg
    items = await db.shop_order_items.find({"order_id": order["id"]}, {"_id": 0}).to_list(None)
    user = await db.users.find_one({"id": order.get("user_id")}, {"_id": 0, "display_name": 1, "username": 1, "email": 1})
    try:
        snap = await snapshot(db, order, items, user)
    except ShopError as exc:
        await db.shop_orders.update_one({"id": order["id"]}, {"$set": {"billing_error": str(exc)}})
        raise
    created = await billing_orders.create_order(db, kind=KIND, source_id=SOURCE_ID, registration_id=order["id"], user_id=order["user_id"],
                                                snapshot=snap, timing="on_confirm")
    if created:
        await db.shop_orders.update_one({"id": order["id"]}, {"$set": {"billing_order_id": created["id"]}})
    return created


async def repair_missing(db, counts: dict) -> None:
    """Für den Rechnungs-Job: jede offene Bestellung ohne Auftrag bekommt genau einen. Danach schließt er die Aufträge
    stornierter und abgelaufener Bestellungen und trägt Nummer und Zahlungsstand an die Bestellung (``sync_orders``) -
    hier und nicht in Statusmaschine oder Abgleich, damit kein Import-Kreis entsteht."""
    query = {"status": {"$in": list(BILLABLE)}, "billing_order_id": {"$exists": False}, "billing_error": {"$exists": False},
             "frozen.total_cents": {"$gt": 0}, "order_source": {"$nin": list(shop_orders.UNBILLED_SOURCES)}}
    async for order in db.shop_orders.find(query, {"_id": 0}).sort("created_at", 1).limit(BATCH):
        counts["looked"] += 1
        try:
            if await ensure_order(db, order):
                counts["repaired"] += 1
        except Exception:  # noqa: BLE001 - eine Bestellung hält die anderen nicht auf; der nächste Lauf versucht es wieder
            counts["errors"] += 1
            logger.warning("Rechnungsauftrag zur Bestellung %s nicht angelegt", log_safe(order.get("id")), exc_info=True)
    await close_ended(db)
    await sync_orders(db)


# Storniert oder abgelaufen: kein Beleg mehr anlegen. Gibt es ihn schon, bleibt er - die Finanzverwaltung bekommt den
# Prüffall „Storniert, Beleg existiert“ und, mit Schalter, einen Gutschrift-Entwurf (wie bei Events).
ENDED = (shop_order_status.CANCELLED, shop_order_status.EXPIRED)


async def close_ended(db) -> int:
    """Aufträge stornierter und abgelaufener Bestellungen schließen - je Bestellung einmal (``billing_closed_at``)."""
    closed = 0
    query = {"status": {"$in": list(ENDED)}, "billing_order_id": {"$exists": True}, "billing_closed_at": {"$exists": False}}
    async for order in db.shop_orders.find(query, {"_id": 0, "id": 1, "status": 1}).limit(BATCH):
        reason = f"Bestellung {shop_order_status.label(order['status'])}"
        closed += await billing_orders.cancel_orders_for(db, kind=KIND, registration_id=order["id"], reason=reason)
        await db.shop_orders.update_one({"id": order["id"]}, {"$set": {"billing_closed_at": now_utc().isoformat()}})
    return closed


async def sync_orders(db) -> None:
    """Den gelesenen Stand jedes Shop-Belegs an die Bestellung tragen, wo er noch fehlt oder sich geändert hat."""
    async for billing in db.billing_orders.find({"kind": KIND, "status": "invoiced"}, {"_id": 0, "snapshot": 0}).limit(BATCH * 5):
        fields = invoice_fields(billing)
        order = await db.shop_orders.find_one({"id": billing["registration_id"]}, {"_id": 0, "status": 1, **{key: 1 for key in fields}})
        if not order:
            continue
        mirrored = all(order.get(key) == value for key, value in fields.items())
        if mirrored and not _next_steps(order.get("status"), billing):
            continue
        await mirror(db, billing, fields, billing)


# ---------------------------------------------------------------- Stand der Rechnung an der Bestellung

PAID_STATES = ("paid", "paid_reduced", "overpaid")
INVOICE_SHOWN = ("validated", "paid")


def _wanted(state: dict) -> list[str]:
    """Wohin die Bestellung laut Beleg gehört: freigegeben → wartet auf Zahlung, voll bezahlt → bezahlt."""
    steps = []
    if state.get("invoice_status") in INVOICE_SHOWN:
        steps.append(shop_order_status.AWAITING_PAYMENT)
    if state.get("paid") or state.get("payment_state") in PAID_STATES:
        steps.append(shop_order_status.PAID)
    return steps


def _next_steps(current: str | None, state: dict) -> list[str]:
    return [target for target in _wanted(state) if shop_order_status.allowed(current, target)]


async def mirror(db, billing_order: dict, fields: dict, state: dict) -> None:
    """Nummer und Zahlungsstand der Rechnung an die Bestellung. Freigegeben → „wartet auf Zahlung“, voll bezahlt (auch mit
    Abzug, den der Kassier so abgeschlossen hat) → „bezahlt“. Dolibarr ist führend; ein Fehler im Bestellstand hält den
    Abgleich nicht auf."""
    order_id = billing_order["registration_id"]
    await db.shop_orders.update_one({"id": order_id}, {"$set": fields})
    for target in _wanted(state):
        order = await db.shop_orders.find_one({"id": order_id}, {"_id": 0, "status": 1})
        if not order or not (shop_order_status.allowed(order.get("status"), target) or order.get("status") == target):
            continue
        try:
            await shop_order_status.transition(db, order_id, target, actor_id=None, source="dolibarr", tolerate_behind=True,
                                               reason=f"Rechnung {state.get('invoice_ref') or ''}".strip())
        except Exception:  # noqa: BLE001
            logger.warning("Bestellung %s nicht nach %s gesetzt", log_safe(order_id), log_safe(target), exc_info=True)
