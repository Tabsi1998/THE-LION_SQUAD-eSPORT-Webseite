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
- **Größentabelle** (Rest von #1712): Maße in cm aus dem Admin (``shop_catalog.clean_size_chart``) - der
  Printful-Vertrag kennt keine Größen-API.
- **Gamertag-Vorgabe:** Mitglieder sehen bei Produkten mit Gamertag den Gamertag aus ihrem Vereinsprofil (vom
  Dolibarr-Abgleich gepflegt, ``club_member_profiles``) als änderbaren Vorschlag - nur für sie selbst.
- **Vorschau:** ``preview`` rendert die Fläche mit dem eigenen Gamertag und der eigenen Vereinsnummer genau wie die
  Bestelldatei (``shop_print_files.preview_png`` mit ``texts``), Wortfilter vorher. Nur für Mitglieder, nichts wird
  abgelegt, der Name steht nie im Log.
"""
from __future__ import annotations

import hashlib
import json
import time
from collections import OrderedDict

from services import (shop_catalog, shop_colors, shop_config, shop_gamertag, shop_mockups, shop_options,
                      shop_pricing, shop_print_files)
from services import shop_print_templates as templates
from services.shop_access import _is_member
from services.shop_common import SHIPPING_NOTE, ShopError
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


# Filter der Übersicht (#3100): die Art des Produkts aus dem Printful-Typ und -Namen, sonst aus dem Titel. Reihenfolge
# zählt - „Trikot“ vor „Shirt“, „Hoodie“ vor „Shirt“. Was nichts trifft, ist Zubehör.
CATEGORIES = (
    ("trikots", "Trikots", ("jersey", "trikot", "cut-sew", "cut & sew")),
    ("hoodies", "Hoodies", ("hoodie", "sweat", "zip", "pullover", "crewneck")),
    ("shirts", "Shirts", ("t-shirt", "shirt", "tee", "tank", "polo", "longsleeve", "long sleeve")),
)
ACCESSORIES = ("accessoires", "Accessoires")
BACK_VIEWS = ("back", "back_large")


def category(product: dict) -> dict:
    """Die Art für die Filter-Chips: ``{"key", "label"}``."""
    printful = product.get("printful") or {}
    text = " ".join(str(value or "") for value in (printful.get("type"), printful.get("name"),
                                                   product.get("title"))).casefold()
    for key, label, words in CATEGORIES:
        if any(word in text for word in words):
            return {"key": key, "label": label}
    return {"key": ACCESSORIES[0], "label": ACCESSORIES[1]}


def _hover_image(images: list[dict]) -> dict | None:
    """Das zweite Bild der Karte (Maus darauf): die Rückseite in der Farbe des Titelbilds, sonst das nächste Bild."""
    if len(images) < 2:
        return None
    cover = images[0]
    back = [row for row in images[1:] if row.get("view") in BACK_VIEWS]
    return next((row for row in back if row.get("color") == cover.get("color")), back[0] if back else images[1])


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
            "image": images[0] if images else None, "hover_image": _hover_image(images),
            "category": category(product),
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
        "category": category(product),
    }, "variants": variants, "images": await shop_mockups.buyer_images(db, product),
        "notes": dict(NOTES), "max_quantity": config["cart_max_quantity"],
        "size_chart": product.get("size_chart") or None, **await _personal(db, user, product, kind)}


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


TEXT_KINDS = ("gamertag", "member_number")
MEMBERS_ONLY = "Die Vorschau mit Gamertag und Vereinsnummer gibt es nur für Mitglieder."


async def profile_gamertag(db, user: dict | None) -> str | None:
    """Der Gamertag aus dem eigenen Vereinsprofil - das Profil, das der Dolibarr-Abgleich dem Konto zugeordnet hat."""
    if not user or not user.get("id"):
        return None
    profile = await db.club_member_profiles.find_one(
        {"user_id": user["id"], "dolibarr_member_id": {"$ne": None}}, {"_id": 0, "gamertag": 1})
    value = " ".join(str((profile or {}).get("gamertag") or "").split())
    return value[:shop_gamertag.MAX_LENGTH_LIMIT] or None


async def _text_areas(db, product: dict) -> list[dict]:
    """Die Flächen mit Gamertag oder Vereinsnummer - nur Kennung, Name und welche Texte; nie Maße oder Dateien."""
    if not product.get("printful"):
        return []
    rows = await shop_print_files.layout_rows(db, product)
    areas = []
    for row in rows:
        kinds = {layer.get("kind") for layer in row.get("layers") or []} & set(TEXT_KINDS)
        if kinds:
            areas.append({"key": row["key"], "label": templates.placement_label(row["key"]),
                          "gamertag": "gamertag" in kinds, "number": "member_number" in kinds})
    return areas


def preview_stamp(user: dict | None, product: dict, number: str | None) -> str:
    """Stempel für den Vorschau-Speicher im Browser (#3133): ändert sich mit Konto, Produktstand und gedruckter
    Vereinsnummer. Nur eine gekürzte Prüfsumme - Konto und Nummer stehen nicht im Klartext darin."""
    raw = json.dumps([(user or {}).get("id"), product.get("id"), product.get("version"),
                      str(product.get("updated_at") or ""), number])
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


async def _personal(db, user: dict | None, product: dict, kind: str) -> dict:
    if kind != MEMBER:
        return {"gamertag_default": None, "preview_areas": [], "preview_stamp": None}
    gamertag = await profile_gamertag(db, user) if shop_catalog.allows_gamertag(product) else None
    areas = await _text_areas(db, product)
    number = None
    if user and user.get("id") and any(area["number"] for area in areas):
        from services import jersey_numbers

        number = await jersey_numbers.print_number(db, user["id"])
    return {"gamertag_default": gamertag, "preview_areas": areas, "preview_stamp": preview_stamp(user, product, number)}


async def preview(db, user: dict, slug: str, *, placement: str, color: str, gamertag: str | None) -> bytes:
    """Die Fläche mit dem eigenen Gamertag (und der eigenen Vereinsnummer, wenn das Produkt sie druckt) - als PNG wie
    in der Kasse bestätigt. ``LookupError``: Produkt, Fläche oder Farbe gibt es für diese Person nicht."""
    if await buyer_kind(db, user) != MEMBER:
        raise PermissionError(MEMBERS_ONLY)
    product = await db.shop_products.find_one({"slug": slug}, {"_id": 0}) if slug else None
    if not product or not _visible(product, MEMBER):
        raise LookupError(slug)
    area = next((row for row in await _text_areas(db, product) if row["key"] == placement), None)
    if area is None:
        raise LookupError(placement)
    texts: dict[str, str | None] = {}
    if area["gamertag"] and gamertag and shop_catalog.allows_gamertag(product):
        rules = await shop_gamertag.load_rules(db)
        text = shop_gamertag.clean_text(gamertag, rules)
        await shop_gamertag.check_words(db, text, rules)
        texts["gamertag"] = text
    if area["number"]:
        from services import jersey_numbers

        texts["member_number"] = await jersey_numbers.print_number(db, user["id"])
    key = _preview_key(product, placement, color, texts)
    cached = _PREVIEWS.get(key)
    if cached is not None and time.monotonic() - cached[0] < PREVIEW_TTL_S:
        _PREVIEWS.move_to_end(key)
        return cached[1]
    png = await shop_print_files.preview_png(db, product, placement=placement, color=color, texts=texts)
    _PREVIEWS[key] = (time.monotonic(), png)
    while len(_PREVIEWS) > PREVIEW_CACHE_SIZE:
        _PREVIEWS.popitem(last=False)
    return png


# Schnelle Vorschau (#3100): dasselbe Druckbild für dieselben Eingaben nicht neu zeichnen - Farbe hin und zurück,
# derselbe Gamertag nach dem Neuladen. Schlüssel: Produkt samt Stand, Fläche, Farbe und die gedruckten Texte (also nur,
# was im Bild steht). Im Speicher dieses Prozesses, höchstens PREVIEW_CACHE_SIZE Bilder, je PREVIEW_TTL_S Sekunden.
PREVIEW_CACHE_SIZE = 64
PREVIEW_TTL_S = 300
_PREVIEWS: "OrderedDict[tuple, tuple[float, bytes]]" = OrderedDict()


def _preview_key(product: dict, placement: str, color: str, texts: dict) -> tuple:
    return (product.get("id"), product.get("version"), str(product.get("updated_at") or ""), placement, color,
            tuple(sorted((key, value) for key, value in texts.items() if value)))
