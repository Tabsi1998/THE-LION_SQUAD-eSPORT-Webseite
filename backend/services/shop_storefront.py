"""Shop-Seiten für Käufer (#1712): Liste und Produktseite.

- **Wer was sieht:** Den Zugang zum Shop je Stufe prüft ``shop_access.require_shop_viewer`` (ohne Zugang 404). Welche
  Produkte jemand sieht, folgt derselben Regel wie Warenkorb und Bestellung (``shop_orders.VISIBLE_FOR``): Gäste und
  Konten ohne aktive Mitgliedschaft nur „öffentlich“, Mitglieder dazu „nur Mitglieder“, „nur intern“ nie. Ein Produkt,
  das jemand nicht sehen darf, ist 404 - wie eines, das es nicht gibt. Gezeigt wird nur, was veröffentlicht ist.
- **Preise vom Server:** je Variante ``shop_pricing.display_price`` mit der Art des Kaufs aus der Mitgliedschaft - derselbe
  Preis wie im Warenkorb. Mitglieder sehen den Mitgliederpreis (gekennzeichnet), alle anderen den öffentlichen Preis.
  Einkauf, Aufschlag, Printful-Kennungen und Optionen gehen nie hinaus.
- **Bestellbar** ist eine Variante, wenn sie die billigen Punkte der Vorprüfung besteht (aktiv, nicht gesperrt, bei
  Printful als lieferbar gemeldet, Pflichtoptionen gewählt, Preis nicht unter dem Mindestpreis). Den Rest (Gamertag,
  Vereinsnummer, Menge) prüft weiter der Warenkorb.
- **Bilder** (#1710): nur freigegebene, nicht ersetzte Bilder (``shop_mockups.buyer_images``) - Titelbild zuerst, je
  Bild ``src`` und ``srcset`` in mehreren Breiten. Die Bildadresse hängt am Produkt (``image_file``): wer das Produkt
  nicht sehen darf, bekommt auch seine Bilder nicht (404).
"""
from __future__ import annotations

from services import shop_catalog, shop_colors, shop_config, shop_mockups, shop_options, shop_pricing
from services.shop_access import _is_member
from services.shop_checkout import SHIPPING_NOTE
from services.shop_common import ShopError
from services.shop_orders import VISIBLE_FOR

MEMBER, PUBLIC = "member", "public"
TEASER_CHARS = 160
MEMBER_PRICE_LABEL = "Mitgliederpreis"
NOTES = {
    "delivery": "Gedruckt wird erst auf Bestellung, geliefert nur innerhalb Österreichs. " + SHIPPING_NOTE,
    "personalization": "Mit Gamertag oder Vereinsnummer wird der Artikel nur für dich gedruckt. Den gedruckten Text "
                       "bestätigst du an der Kasse.",
    "withdrawal": "Personalisierte Artikel sind vom Widerruf ausgenommen. Alles Weitere steht in den "
                  "Verkaufsbedingungen an der Kasse.",
    "account": "Bestellen geht nur mit Konto - bitte anmelden oder registrieren.",
}


async def buyer_kind(db, user: dict | None) -> str:
    """Mitglied oder nicht - aus der Mitgliedschaft (wie ``shop_cart.buyer_kind``), Gäste sind öffentlich."""
    return MEMBER if user and await _is_member(db, user) else PUBLIC


def _visible(product: dict, kind: str) -> bool:
    return product.get("status") == "active" and product.get("visibility") in VISIBLE_FOR.get(kind, ())


def _personalization(product: dict) -> dict:
    kind = product.get("personalization")
    return {"gamertag": shop_catalog.allows_gamertag(product), "number": kind in ("member_number", "both")}


def _orderable(product: dict, variant: dict, mapping: dict | None, config: dict, price: dict) -> bool:
    if not variant.get("active") or variant.get("blocked_reason"):
        return False
    if product.get("printful"):
        if not mapping or mapping.get("in_stock") is not True:
            return False
        try:
            shop_options.line_options(product)
        except ShopError:
            return False
    unit = variant["price_cents"] if variant.get("price_cents") is not None else product.get("base_price_cents")
    return isinstance(unit, int) and unit >= config["min_price_cents"] and isinstance(price.get("price_cents"), int)


async def _variants(db, product: dict, kind: str, config: dict) -> list[dict]:
    rows = [row for row in await shop_catalog.variants_of(db, product["id"]) if row.get("active")]
    mappings = await shop_catalog.printful_variants_for(db, [row["id"] for row in rows]) if rows else {}
    out = []
    for row in rows:
        mapping = mappings.get(row["id"])
        price = shop_pricing.display_price(config, product, row, mapping, buyer_kind=kind)
        orderable = _orderable(product, row, mapping, config, price)
        out.append({
            "id": row["id"], "label": row.get("label") or "", "size": row.get("size") or None,
            "size_label": shop_colors.size_label(row["size"]) if row.get("size") else None,
            "color": row.get("color") or None,
            "color_label": shop_colors.label(product, row["color"]) if row.get("color") else None,
            "color_code": row.get("color_code") or None, "orderable": orderable,
            "price_cents": price["price_cents"] if orderable else None, "price_note": price["note"],
        })
    return out


def _price_from(variants: list[dict]) -> int | None:
    prices = [row["price_cents"] for row in variants if row["orderable"]]
    return min(prices) if prices else None


def _unique(values) -> list:
    seen: list = []
    for value in values:
        if value and value not in seen:
            seen.append(value)
    return seen


def _teaser(text: str | None) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= TEASER_CHARS else text[:TEASER_CHARS - 1].rstrip() + "…"


def _common(kind: str, user: dict | None) -> dict:
    return {"buyer_kind": kind, "signed_in": bool(user and user.get("id")),
            "price_label": MEMBER_PRICE_LABEL if kind == MEMBER else None}


async def catalog(db, user: dict | None) -> dict:
    """Die Liste: alle veröffentlichten Produkte, die diese Person sehen darf - mit „ab“-Preis und Farben."""
    kind = await buyer_kind(db, user)
    config = await shop_config.load(db)
    products = []
    for product in await shop_catalog.list_products(db):
        if not _visible(product, kind) or not product.get("slug"):
            continue
        variants = await _variants(db, product, kind, config)
        colors = _unique((row["color_label"], row["color_code"]) for row in variants if row["color_label"])
        images = await shop_mockups.buyer_images(db, product)
        products.append({
            "slug": product["slug"], "title": product.get("title") or "", "teaser": _teaser(product.get("description")),
            "members_only": product.get("visibility") == "members", "personalization": _personalization(product),
            "price_from_cents": _price_from(variants), "orderable": any(row["orderable"] for row in variants),
            "colors": [{"label": label, "code": code} for label, code in colors],
            "sizes": _unique(row["size_label"] for row in variants),
            "image": images[0] if images else None,
        })
    return {**_common(kind, user), "products": products}


async def product_page(db, user: dict | None, slug: str) -> dict:
    """Die Produktseite. ``LookupError``, wenn es das Produkt für diese Person nicht gibt."""
    kind = await buyer_kind(db, user)
    product = await db.shop_products.find_one({"slug": slug}, {"_id": 0}) if slug else None
    if not product or not _visible(product, kind):
        raise LookupError(slug)
    config = await shop_config.load(db)
    variants = await _variants(db, product, kind, config)
    return {**_common(kind, user), "product": {
        "slug": product["slug"], "title": product.get("title") or "", "description": product.get("description") or "",
        "members_only": product.get("visibility") == "members", "personalization": _personalization(product),
        "price_from_cents": _price_from(variants), "orderable": any(row["orderable"] for row in variants),
    }, "variants": variants, "images": await shop_mockups.buyer_images(db, product), "notes": dict(NOTES),
        "max_quantity": config["cart_max_quantity"]}


async def image_file(db, user: dict | None, slug: str, image_id: str, name: str):
    """Die Datei eines Produktbilds - ``LookupError``, wenn es das Produkt für diese Person nicht gibt oder das Bild
    nicht freigegeben ist."""
    kind = await buyer_kind(db, user)
    product = await db.shop_products.find_one({"slug": slug}, {"_id": 0}) if slug else None
    if not product or not _visible(product, kind):
        raise LookupError(slug)
    path = await shop_mockups.buyer_file(db, product, image_id, name)
    if path is None:
        raise LookupError(image_id)
    return path
