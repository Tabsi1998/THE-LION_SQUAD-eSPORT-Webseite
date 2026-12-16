"""Warenkorb und serverseitige Preisberechnung (#1713).

Ein Warenkorb je Konto (kein Gastwarenkorb). Er hält nur, was der Browser wählen darf: Variante, Menge, Gamertag.
Preise, Mitgliederstatus und Personalisierung bestimmt immer der Server:

- ``save`` prüft **bei jeder Änderung** jede Position mit derselben Vorprüfung wie Kasse und Bestellung
  (``shop_orders._checked_line``: veröffentlicht, lieferbar, Gamertag nur für Mitglieder bei Produkten mit Gamertag,
  Menge in der einstellbaren Grenze ``cart_max_quantity``). Ein Fehler lehnt die ganze Änderung ab.
- ``view`` liefert den Warenkorb mit Preisen je Stück und Zeile in ganzen Cent (``shop_pricing.display_price`` -
  derselbe Preis wie auf der Produktseite, Aufschlag nur öffentlich). Was inzwischen nicht mehr bestellbar ist, steht
  mit Grund an der Position und zählt nicht zur Summe.
- **Mitgliederstatus:** Die Art des Kaufs (``member``/``public``) kommt aus der Mitgliedschaft
  (``shop_access``). Weicht sie vom letzten Speichern ab, rechnet ``view`` neu und sagt es (``buyer_kind_changed``);
  ein Gamertag, den es für Nicht-Mitglieder nicht gibt, fällt dabei weg.
- **Verfall:** Ein Warenkorb ohne Änderung seit ``cart_expiry_days`` Tagen (einstellbar) ist leer (``expired``).

Den genauen Betrag mit Versand für eine Anschrift rechnet erst die Kasse (``shop_orders.quote_cart``, #1714); die
Bestellung friert ihn ein (``place_order``). Shop-Routen für Käufer kommen mit den Shop-Seiten (#1712).
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from models import now_utc
from services import shop_access, shop_colors, shop_config, shop_mockups, shop_pricing
from services.date_text import as_utc
from services.shop_common import ShopError
from services.shop_orders import _checked_line, _lines, check_variant_totals

MEMBER, PUBLIC = "member", "public"
CHANGED_TO = {MEMBER: "Du bist jetzt als Mitglied angemeldet - die Preise sind neu berechnet.",
              PUBLIC: "Deine Mitgliedschaft ist nicht mehr aktiv - die Preise sind neu berechnet."}
GAMERTAG_DROPPED = "Den Gamertag gibt es nur für Mitglieder - er ist entfernt."
EXPIRED = "Dein Warenkorb war länger nicht in Gebrauch und ist jetzt leer."
# Wer welches Produkt in den Warenkorb legen darf, prüft seit #1714 die gemeinsame Vorprüfung selbst
# (``shop_orders.VISIBLE_FOR``) - Warenkorb, Kasse und Bestellung gleich; „intern“ nie.


async def buyer_kind(db, user: dict) -> str:
    """Mitglied oder nicht - aus der Mitgliedschaft, nie aus der Anfrage."""
    return MEMBER if await shop_access._is_member(db, user) else PUBLIC


async def _checked(db, line: dict, position: int, kind: str, config: dict, user_id: str) -> dict:
    """Die Vorprüfung von Kasse und Bestellung samt Sichtbarkeit je Konto."""
    # Die Einwilligung für die Vereinsnummer gibt es erst an der Kasse (#2150) - hier nur Berechtigung und Nummer.
    return await _checked_line(db, line, position, kind, config, user_id=user_id, require_consent=False)


def _expired(cart: dict, config: dict, now) -> bool:
    stamp = as_utc(cart.get("updated_at"))
    return stamp is None or now - stamp > timedelta(days=config["cart_expiry_days"])


async def _load(db, user_id: str) -> dict | None:
    return await db.shop_carts.find_one({"user_id": user_id}, {"_id": 0})


async def save(db, user: dict, items: Any) -> dict:
    """Den Warenkorb ersetzen - nur nach bestandener Prüfung jeder Position. Liefert ``view``."""
    if not user or not user.get("id"):
        raise ShopError("Ohne Konto kein Warenkorb.")
    clean = _lines(items, consent=False) if items else []  # die Einwilligung (#2150) gibt es nur an der Kasse
    config = await shop_config.load(db)
    kind = await buyer_kind(db, user)
    check_variant_totals(clean, config)
    for position, line in enumerate(clean, start=1):
        await _checked(db, line, position, kind, config, user["id"])
    before = await _load(db, user["id"]) or {}
    cart = {"user_id": user["id"], "items": clean, "buyer_kind": kind, "updated_at": now_utc().isoformat()}
    await db.shop_carts.update_one({"user_id": user["id"]}, {"$set": cart}, upsert=True)
    result = await view(db, user)
    if before.get("items") and before.get("buyer_kind") not in (None, kind):
        # Der Status hat sich seit dem letzten Speichern geändert, ohne dass der Warenkorb angezeigt wurde - auch dann
        # erfährt es der Käufer (QA #2802).
        result["buyer_kind_changed"] = True
        result["notices"] = [CHANGED_TO[kind], *result["notices"]]
    return result


async def clear(db, user_id: str) -> None:
    await db.shop_carts.delete_one({"user_id": user_id})


async def view(db, user: dict) -> dict:
    """Der Warenkorb mit Preisen des Servers. Ändert nur, was sich von selbst ergibt: Verfall, Gamertag nach Verlust
    der Mitgliedschaft und die gespeicherte Art des Kaufs."""
    config = await shop_config.load(db)
    kind = await buyer_kind(db, user)
    cart = await _load(db, user["id"])
    notices: list[str] = []
    if cart and cart.get("items") and _expired(cart, config, now_utc()):
        await clear(db, user["id"])
        return _empty(kind, config, [EXPIRED], expired=True)
    if not cart or not cart.get("items"):
        return _empty(kind, config, notices)
    items = [dict(line) for line in cart["items"]]
    changed = cart.get("buyer_kind") not in (None, kind)
    if changed:
        notices.append(CHANGED_TO[kind])
        if kind == PUBLIC and any(line.get("gamertag") for line in items):
            for line in items:
                line["gamertag"] = None
            notices.append(GAMERTAG_DROPPED)
    if changed or cart.get("buyer_kind") is None:
        # Nur die Art des Kaufs und ein weggefallener Gamertag - ``updated_at`` bleibt, der Verfall zählt weiter.
        await db.shop_carts.update_one({"user_id": user["id"]}, {"$set": {"items": items, "buyer_kind": kind}})
    lines, total, count = [], 0, 0
    for position, line in enumerate(items, start=1):
        row = {**line, "position": position}
        try:
            checked = await _checked(db, line, position, kind, config, user["id"])
        except ShopError as exc:
            row.update(orderable=False, problem=str(exc), price=None, line_total_cents=None)
            lines.append(row)
            continue
        price = shop_pricing.display_price(config, checked["product"], checked["variant"], checked["mapping"],
                                           buyer_kind=kind)
        unit = price["price_cents"]
        line_total = unit * line["quantity"] if isinstance(unit, int) else None
        row.update(orderable=line_total is not None, problem=None if line_total is not None else
                   "Für diese Position gibt es gerade keinen Preis.", price=price, line_total_cents=line_total,
                   product_id=checked["product"]["id"], product_title=checked["product"].get("title"),
                   variant_label=checked["variant"].get("label"),
                   **await _line_extras(db, checked["product"], checked["variant"], kind, config))
        if line_total is not None:
            total += line_total
            count += line["quantity"]
        lines.append(row)
    return {"buyer_kind": kind, "buyer_kind_changed": changed, "items": lines, "item_count": count,
            "items_total_cents": total, "all_orderable": all(row["orderable"] for row in lines),
            "note": shop_pricing.PRICE_NOTE, "notices": notices, "expired": False,
            "limits": _limits(config)}


async def _line_extras(db, product: dict, variant: dict, kind: str, config: dict) -> dict:
    """Was die Warenkorb-Seitenleiste braucht (#3100): Farbe und Größe deutsch („Schwarz / M“), Link und Titelbild des
    Produkts und die Größen derselben Farbe zum Wechseln. Der gespeicherte ``variant_label`` bleibt Schlüssel."""
    from services.shop_storefront import _variants  # hier, sonst Kreis: Storefront → Kasse → Warenkorb

    color = variant.get("color") or None
    sizes = [{"variant_id": row["id"], "size": row["size"], "label": row["size_label"], "orderable": row["orderable"]}
             for row in await _variants(db, product, kind, config) if row["size"] and row["color"] == color]
    images = await shop_mockups.buyer_images(db, product)
    cover = next((row for row in images if color and row.get("color") == color), images[0] if images else None)
    return {"variant_display": shop_colors.variant_label(product, variant), "product_slug": product.get("slug"),
            "color": color, "size": variant.get("size") or None,
            "image": {key: cover.get(key) for key in ("src", "srcset", "alt", "width", "height")} if cover else None,
            "size_choices": sizes}


def _limits(config: dict) -> dict:
    return {"max_quantity": config["cart_max_quantity"], "expiry_days": config["cart_expiry_days"]}


def _empty(kind: str, config: dict, notices: list[str], *, expired: bool = False) -> dict:
    return {"buyer_kind": kind, "buyer_kind_changed": False, "items": [], "item_count": 0, "items_total_cents": 0,
            "all_orderable": True, "note": shop_pricing.PRICE_NOTE, "notices": notices, "expired": expired,
            "limits": _limits(config)}

