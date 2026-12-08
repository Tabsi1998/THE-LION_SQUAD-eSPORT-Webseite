"""Kasse des Shops (#1714): Anschriften, Vorschau, Bedingungen, Bestellen und die Zusammenfassung mit Überweisung.

Baut auf dem Warenkorb (``shop_cart``, #1713) und der Bestellung (``shop_orders.place_order``) auf:

- **Positionen nur aus dem eigenen Warenkorb.** Die Anfrage bringt Anschriften, den Bestellschlüssel, die Fassung der
  akzeptierten Bedingungen, die bestätigte Vorschau und je Position den Haken für die Vereinsnummer - nie eine Variante,
  einen Preis, die Art des Kaufs oder einen Gamertag. Die Art des Kaufs kommt aus der Mitgliedschaft.
- **Anschriften:** Rechnung und Lieferung getrennt, Empfänger darf abweichen, Land nur Österreich. Sie stehen nur in der
  Bestellung - nie in Ereignissen, Protokoll oder Log.
- **Vorschau:** Trägt eine Position einen Gamertag oder druckt die Vereinsnummer, muss der Käufer den gedruckten Text
  bestätigen (``preview_confirmed``).
- **Bedingungen** (#1702): die Fassung muss genau die aktuelle sein (``TERMS``). Solange die Rechtstexte Entwürfe sind,
  steht hier ein Platzhalter mit ``draft = True``.
- **Idempotenz:** Doppelklick und Reload schicken denselben Schlüssel - ``place_order`` liefert dann die erste
  Bestellung. Danach ist der Warenkorb leer (auch beim zweiten Aufruf).
- **Zahlung per Überweisung**, Zahlungsziel 14 Tage, Erinnerung nach 10 und 17 Tagen, Storno nur von Hand (Entscheidung
  des Betreibers vom 07.12.2026). Die Bankdaten liest die Zusammenfassung wie der Zahlungs-QR (#1244) aus Dolibarr -
  sie liegen nie in der Datenbank. Der Versand beginnt erst nach Zahlungseingang.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any
from zoneinfo import ZoneInfo

from services import payment_qr, shop_cart, shop_catalog, shop_orders, shop_print_files
from services.date_text import as_utc
from services.shop_common import ShopError
from services.shop_fulfillment import FulfillmentProvider

LOCAL_TZ = ZoneInfo("Europe/Vienna")
COUNTRIES = ("AT",)
PAYMENT_DAYS = 14
PAYMENT_RULES = {"reminder_days": [10, 17], "overdue_after_days": PAYMENT_DAYS, "cancel_procedure": "manual"}
# Platzhalter, bis die Rechtstexte aus #1702 geprüft sind - dann Fassung, Titel und Adresse hier eintragen. Eine neue
# Fassung verlangt einen neuen Haken; alte Bestellungen behalten ihre.
TERMS = {"version": "entwurf-1702", "draft": True, "title": "Verkaufsbedingungen des Vereinsshops",
         "url": None,
         "text": "Die Verkaufsbedingungen, das Widerrufsrecht (bei personalisierten Artikeln ausgeschlossen) und die "
                 "Datenschutzhinweise des Shops werden gerade ausgearbeitet und vor dem ersten Verkauf geprüft. "
                 "Bis dahin gilt dieser Entwurf als Platzhalter."}
SHIPPING_NOTE = "Der Versand beginnt erst, wenn deine Zahlung eingegangen ist."
EMPTY = "Dein Warenkorb ist leer."
NOT_ALL_ORDERABLE = "Im Warenkorb ist etwas nicht mehr bestellbar - bitte den Warenkorb prüfen."
TERMS_MISSING = "Bitte die aktuellen Bedingungen lesen und akzeptieren."
PREVIEW_MISSING = "Bitte den gedruckten Text in der Vorschau prüfen und bestätigen."
NO_ACCOUNT = "Die Bankdaten stehen auf deiner Rechnung, die du per Mail bekommst."
_BILLING_KEYS = ("name", "company", "street", "street2", "zip", "city", "country")
_SHIPPING_KEYS = ("recipient", "company", "street", "street2", "zip", "city", "country")


def _address(raw: Any, keys: tuple[str, ...], label: str) -> dict:
    """Die Anschrift aus der Kasse: nur die bekannten Felder, Quelle ``checkout``, Land nur Österreich. Die genaue
    Prüfung (Pflichtfelder, Längen) macht ``shop_common`` in ``place_order``."""
    if not isinstance(raw, dict):
        raise ShopError(f"{label}: fehlt.")
    unknown = sorted(set(raw) - set(keys))
    if unknown:
        raise ShopError(f"{label}: unbekannte Felder ({', '.join(unknown)}).")
    country = str(raw.get("country") or "AT").strip().upper()
    if country not in COUNTRIES:
        raise ShopError(f"{label}: wir liefern und verrechnen nur in Österreich.")
    return {**{key: raw.get(key) for key in keys}, "country": country, "source": "checkout"}


async def _personalized(db, items: list[dict]) -> tuple[list[int], list[int]]:
    """Positionen mit Vorschau (Gamertag oder Vereinsnummer) und Positionen mit Vereinsnummer."""
    preview, number = [], []
    for row in items:
        if not row.get("orderable"):
            continue
        product = await shop_catalog.get_product(db, row.get("product_id")) if row.get("product_id") else None
        prints_number = bool(product) and await shop_print_files.prints_number(db, product)
        if prints_number:
            number.append(row["position"])
        if prints_number or row.get("gamertag"):
            preview.append(row["position"])
    return preview, number


async def overview(db, user: dict) -> dict:
    """Was die Kasse anzeigt: der Warenkorb mit Preisen, welche Positionen eine Vorschau brauchen, der Haken für die
    Vereinsnummer, die Bedingungen und die Zahlungsart."""
    cart = await shop_cart.view(db, user)
    preview, number = await _personalized(db, cart["items"])
    return {"cart": cart, "preview_positions": preview, "number_positions": number,
            "number_consent": shop_orders.number_consent_terms(), "terms": dict(TERMS), "countries": list(COUNTRIES),
            "payment": {"method": "transfer", "due_days": PAYMENT_DAYS, "note": SHIPPING_NOTE}}


def _lines(cart: dict, number_consent: Any) -> list[dict]:
    if not isinstance(number_consent, list) or not all(isinstance(value, int) and not isinstance(value, bool)
                                                       for value in number_consent):
        raise ShopError("Einwilligung: die Positionen als Zahlen.")
    agreed = set(number_consent)
    return [{"variant_id": row["variant_id"], "quantity": row["quantity"], "gamertag": row.get("gamertag"),
             **({"number_consent": True} if row["position"] in agreed else {})} for row in cart["items"]]


async def _cart_for_order(db, user: dict) -> dict:
    cart = await shop_cart.view(db, user)
    if not cart["items"]:
        raise ShopError(EMPTY)
    if not cart["all_orderable"]:
        raise ShopError(NOT_ALL_ORDERABLE)
    return cart


async def quote(db, user: dict, *, shipping_address: Any, number_consent: Any = (),
                provider: FulfillmentProvider | None = None) -> dict:
    """Der Betrag mit Versand für die Lieferanschrift - dieselbe Prüfung und Grundlage wie die Bestellung. Es entsteht
    keine Datei und nichts wird gespeichert."""
    shipping = _address(shipping_address, _SHIPPING_KEYS, "Lieferanschrift")
    if not str(shipping.get("zip") or "").strip():
        raise ShopError("Lieferanschrift: zip fehlt.")
    cart = await _cart_for_order(db, user)
    kind = await shop_cart.buyer_kind(db, user)
    return await shop_orders.quote_cart(db, _lines(cart, list(number_consent or [])), provider=provider,
                                        country=shipping["country"], zip_code=str(shipping["zip"]).strip(),
                                        buyer_kind=kind, user_id=user["id"])


async def place(db, user: dict, *, idempotency_key: str, billing_address: Any, shipping_address: Any,
                terms_version: Any, preview_confirmed: bool = False, number_consent: Any = (),
                provider: FulfillmentProvider | None = None) -> tuple[dict, bool]:
    """Bestellen aus dem eigenen Warenkorb. Liefert (Zusammenfassung, neu angelegt).

    Derselbe Schlüssel noch einmal (Doppelklick, Reload) liefert die erste Bestellung - auch wenn der Warenkorb
    inzwischen leer ist. Nach dem Bestellen ist der Warenkorb leer."""
    if not user or not user.get("id"):
        raise ShopError("Ohne Konto keine Bestellung.")
    if not shop_orders.KEY.match(str(idempotency_key or "")):
        raise ShopError("Bestellschlüssel: 8 bis 128 Zeichen aus Buchstaben, Ziffern und _.:-")
    key = f"{user['id']}:{idempotency_key}"
    existing = await db.shop_orders.find_one({"idempotency_key": key}, {"_id": 0})
    if existing:
        await shop_cart.clear(db, user["id"])
        return await summary(db, existing), False
    billing = _address(billing_address, _BILLING_KEYS, "Rechnungsanschrift")
    shipping = _address(shipping_address, _SHIPPING_KEYS, "Lieferanschrift")
    if terms_version != TERMS["version"]:
        raise ShopError(TERMS_MISSING)
    try:
        cart = await _cart_for_order(db, user)
    except ShopError:
        # Doppelklick: die erste Anfrage hat gerade bestellt und den Warenkorb geleert - dann ihre Bestellung.
        winner = await db.shop_orders.find_one({"idempotency_key": key}, {"_id": 0})
        if winner:
            return await summary(db, winner), False
        raise
    preview, _number = await _personalized(db, cart["items"])
    if preview and preview_confirmed is not True:
        raise ShopError(PREVIEW_MISSING)
    lines = _lines(cart, list(number_consent or []))
    kind = await shop_cart.buyer_kind(db, user)
    checkout = {"terms_version": TERMS["version"], "terms_draft": TERMS["draft"], "preview_confirmed": bool(preview),
                "payment_method": "transfer", "payment_due_days": PAYMENT_DAYS}
    order, created = await shop_orders.place_order(
        db, user_id=user["id"], idempotency_key=idempotency_key, buyer_kind=kind, lines=lines,
        shipping_estimate_cents=None, billing_address=billing, shipping_address=shipping, actor_id=user["id"],
        payment_rules=dict(PAYMENT_RULES), provider=provider, checkout=checkout)
    await shop_cart.clear(db, user["id"])
    return await summary(db, order), created


def payment_reference(order: dict) -> str:
    """Verwendungszweck bis zur Rechnung aus Dolibarr (#1717): kurz und eindeutig genug zum Zuordnen."""
    return "LSW-" + str(order["id"]).replace("-", "")[:10].upper()


def due_date(order: dict) -> str | None:
    """Zahlungsziel: 14 Wiener Kalendertage nach dem Bestellen."""
    created = as_utc(order.get("created_at"))
    if created is None:
        return None
    days = (order.get("checkout") or {}).get("payment_due_days") or PAYMENT_DAYS
    return (created.astimezone(LOCAL_TZ).date() + timedelta(days=int(days))).isoformat()


async def _bank(db) -> dict | None:
    from services.dolibarr_client import load_settings

    try:
        account = await payment_qr.club_account(await load_settings(db))
    except Exception:  # noqa: BLE001 - ohne Konto bleibt der Hinweis auf die Rechnung
        return None
    if not account.get("ok"):
        return None
    return {"name": account["name"], "iban": account["iban"], "bic": account.get("bic") or None}


async def summary(db, order: dict) -> dict:
    """Die Zusammenfassung für den Käufer: Positionen, Beträge, Anschriften und die Überweisung. Ohne interne
    Schlüssel; die Bankdaten nur in der Antwort, nie gespeichert."""
    frozen = order.get("frozen") or {}
    items = await shop_orders.items_view(db, await shop_orders.items_for(db, order["id"]))
    lines = [{key: item.get(key) for key in ("position", "product_title", "variant_label", "variant_display",
                                              "quantity", "line_total_cents", "gamertag")} for item in items]
    bank = await _bank(db)
    amount = frozen.get("total_cents")
    # Wie beim Zahlungs-QR (#1244): Empfänger, IBAN, BIC, Betrag in Euro und Verwendungszweck - den Code baut der Browser.
    transfer = ({**bank, "amount": round(amount / 100, 2), "currency": "EUR", "reference": payment_reference(order)}
                if bank and isinstance(amount, int) and amount > 0 else None)
    return {
        "id": order["id"], "status": order.get("status"),
        "status_label": shop_orders.STATUS_LABELS.get(order.get("status"), order.get("status")),
        "created_at": order.get("created_at"), "items": lines,
        "amounts": {key: frozen.get(key) for key in ("items_cents", "markup_cents", "shipping_cents", "fees_cents",
                                                     "total_cents", "currency")},
        "billing_address": _public_address(order.get("billing_address")),
        "shipping_address": _public_address(order.get("shipping_address")),
        "payment": {"method": "transfer", "amount_cents": amount, "currency": frozen.get("currency") or "EUR",
                    "reference": payment_reference(order), "due_date": due_date(order),
                    "due_days": (order.get("checkout") or {}).get("payment_due_days") or PAYMENT_DAYS,
                    "bank": bank, "transfer": transfer, "bank_note": None if bank else NO_ACCOUNT,
                    "note": SHIPPING_NOTE},
        "terms": {"version": (order.get("checkout") or {}).get("terms_version"),
                  "draft": (order.get("checkout") or {}).get("terms_draft")},
    }


def _public_address(address: dict | None) -> dict | None:
    if not address:
        return None
    return {key: value for key, value in address.items() if key not in ("source", "dolibarr_thirdparty_id")}


async def own_order(db, user: dict, order_id: str) -> dict:
    """Die eigene Bestellung - eine fremde gibt es nicht (``LookupError``)."""
    order = await shop_orders.get_order(db, str(order_id or ""))
    if not order or order.get("user_id") != user.get("id"):
        raise LookupError("Bestellung nicht gefunden.")
    return await summary(db, order)
