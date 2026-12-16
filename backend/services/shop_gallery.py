"""Galerie je Produkt (#1710) - Verwaltung → Finanzen → Shop → Produkte, Schritt „Prüfen und veröffentlichen“.

Neben den Mockups von Printful (``shop_mockups``) eigene Fotos. Beide stehen in ``shop_product_images`` und werden
gleich verwaltet:

- **Eigene Fotos hochladen:** dieselbe Bildprüfung wie bei den Motiven (``shop_designs.prepare``: nur PNG/JPG, kein
  SVG, Pixelgrenze, nur Pixel - keine Metadaten), dann neu kodiert als WebP in den Breiten der Mockups. Höchstens
  ``MAX_PHOTO_MB`` MB, ``MAX_IMAGES`` Bilder je Produkt.
- **Alt-Text Pflicht:** ohne Alt-Text (mindestens ``ALT_MIN`` Zeichen) kein Upload und kein Speichern. Ein von Hand
  gesetzter Alt-Text eines Mockups bleibt beim Neu-Erzeugen.
- **Zuordnung:** Farbe (eine angebotene oder keine) und Ansicht (eine Fläche des Produkts, ``front``/``back`` oder
  keine). Bei Mockups legt Printful beides fest.
- **Reihenfolge, Titelbild, Freigabe:** nur freigegebene Bilder sehen Käufer; das Titelbild steht vorne und in der
  Liste.
- **Löschen:** Zeile und Dateien weg. Ein gelöschtes Mockup fehlt danach der Mockup-Prüfung, bis es neu erzeugt ist.

Jede Änderung steht im Protokoll (``shop.product.images``), nacheinander je Produkt (``shop_catalog.product_lock``).
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import re
from typing import Any

from models import new_id, now_utc
from services import shop_catalog, shop_colors, shop_designs, shop_mockups
from services.log_safe import mask_addresses
from services.shop_common import ShopError, clean_reason, record_admin_action

ALT_MIN = 3
ALT_MAX = 200
MAX_IMAGES = 40
MIN_WIDTH = 480
VIEW_RE = re.compile(r"^[a-z0-9_]{1,64}$")
ALT_MISSING = "Bitte einen Alt-Text angeben - er beschreibt das Bild für alle, die es nicht sehen."


def _mb_from_env(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        value = default
    return max(1, min(50, value))


MAX_PHOTO_MB = _mb_from_env("SHOP_PHOTO_MAX_MB", 20)
MAX_PHOTO_BYTES = MAX_PHOTO_MB * 1024 * 1024
FORM_OVERHEAD_BYTES = 64 * 1024


def upload_body_limit() -> tuple[int, str]:
    """Für ``services/body_limits.BodySizeLimit``: so viel nimmt die Upload-Route am Eingang an."""
    return MAX_PHOTO_BYTES + FORM_OVERHEAD_BYTES, f"Foto zu groß (höchstens {MAX_PHOTO_MB} MB)."


def clean_alt(value: Any) -> str:
    text = mask_addresses(" ".join(str(value or "").split()))
    if len(text) < ALT_MIN:
        raise ShopError(ALT_MISSING)
    if len(text) > ALT_MAX:
        raise ShopError(f"Der Alt-Text ist zu lang (höchstens {ALT_MAX} Zeichen).")
    return text


def _views(product: dict) -> set[str]:
    return {"front", "back"} | {str(row.get("key")) for row in product.get("placements") or [] if row.get("key")}


def _color(product: dict, value: Any) -> str | None:
    text = " ".join(str(value or "").split())
    if not text:
        return None
    offered = (product.get("offer") or {}).get("colors") or []
    if text not in offered:
        raise ShopError("Diese Farbe wird nicht angeboten.")
    return text


def _view(product: dict, value: Any) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    if not VIEW_RE.fullmatch(text) or text not in _views(product):
        raise ShopError("Diese Ansicht gibt es bei diesem Produkt nicht.")
    return text


async def _product(db, product_id: str) -> dict:
    product = await shop_catalog.get_product(db, product_id)
    if not product:
        raise LookupError(product_id)
    if product.get("status") == "archived":
        raise ShopError("Archivierte Produkte bleiben, wie sie sind - erst wieder als Entwurf öffnen.")
    return product


async def _image(db, product_id: str, image_id: Any) -> dict:
    row = await db[shop_mockups.IMAGES].find_one({"id": str(image_id or "")[:64], "product_id": product_id,
                                                  "superseded_at": None}, {"_id": 0})
    if not row:
        raise LookupError(image_id)
    return row


async def _current(db, product_id: str) -> list[dict]:
    return await db[shop_mockups.IMAGES].find({"product_id": product_id, "superseded_at": None},
                                              {"_id": 0}).to_list(200)


async def _log(db, product_id: str, kind: str, *, actor_id: str, reason: Any, **data) -> None:
    await record_admin_action(db, "shop.product.images", actor_id=actor_id, target_id=product_id, reason=reason,
                              data={"kind": kind, **data})


async def upload_photo(db, product_id: str, *, data: bytes, filename: str, content_type: str, alt: Any,
                       color: Any = None, view: Any = None, actor_id: str, reason: Any = None) -> dict:
    """Ein eigenes Foto: geprüft, neu kodiert, mit Alt-Text, Farbe und Ansicht - freigegeben, ans Ende gestellt."""
    reason = clean_reason(reason, required=False)
    alt_text = clean_alt(alt)
    if len(data) > MAX_PHOTO_BYTES:
        raise ShopError(f"Foto zu groß (höchstens {MAX_PHOTO_MB} MB).")
    async with shop_catalog.product_lock(db, product_id):
        product = await _product(db, product_id)
        color_name, view_name = _color(product, color), _view(product, view)
        rows = await _current(db, product_id)
        if len(rows) >= MAX_IMAGES:
            raise ShopError(f"Höchstens {MAX_IMAGES} Bilder je Produkt - erst eines löschen.")
        img, _format = await asyncio.to_thread(shop_designs.prepare, data, filename, content_type)
        if img.width < MIN_WIDTH:
            raise ShopError(f"Das Foto ist zu klein - mindestens {MIN_WIDTH} Pixel breit.")
        sizes, width, height = await asyncio.to_thread(shop_mockups.render_image, img)
        refs = await asyncio.to_thread(shop_mockups.store_sizes, sizes)
        row = {"id": new_id(), "product_id": product_id, "source": "photo", "color": color_name,
               "color_key": shop_mockups.color_key(color_name) if color_name else None, "view": view_name,
               "alt": alt_text, "alt_custom": True,
               "position": max([int(item.get("position") or 0) for item in rows] or [-1]) + 1, "cover": False,
               "published": True, "fingerprint": None, "files": refs, "width": width, "height": height,
               "sha256": hashlib.sha256(data).hexdigest(), "created_at": now_utc().isoformat(),
               "created_by": actor_id, "superseded_at": None}
        try:
            await db[shop_mockups.IMAGES].insert_one(dict(row))
        except BaseException:
            shop_mockups.remove_files(refs)
            raise
        await _log(db, product_id, "upload", actor_id=actor_id, reason=reason, image_id=row["id"],
                   color=color_name, view=view_name, width=width, height=height)
    return row


async def update_image(db, product_id: str, image_id: Any, fields: dict, *, actor_id: str, reason: Any = None) -> dict:
    """Alt-Text, Farbe, Ansicht und Freigabe ändern. Bei Mockups legt Printful Farbe und Ansicht fest."""
    reason = clean_reason(reason, required=False)
    async with shop_catalog.product_lock(db, product_id):
        product = await _product(db, product_id)
        row = await _image(db, product_id, image_id)
        changes: dict[str, Any] = {}
        if "alt" in fields:
            changes["alt"] = clean_alt(fields["alt"])
            changes["alt_custom"] = True
        for key, read in (("color", _color), ("view", _view)):
            if key in fields:
                value = read(product, fields[key])
                if row.get("source") == "mockup" and value != row.get(key):
                    raise ShopError("Farbe und Ansicht eines Mockups legt Printful fest.")
                changes[key] = value
                if key == "color":
                    changes["color_key"] = shop_mockups.color_key(value) if value else None
        if "published" in fields:
            if not isinstance(fields["published"], bool):
                raise ShopError("Freigabe als ja oder nein.")
            changes["published"] = fields["published"]
        changed = sorted(key for key, value in changes.items() if row.get(key) != value and key != "alt_custom")
        if changed:
            await db[shop_mockups.IMAGES].update_one({"id": row["id"]}, {"$set": changes})
            await _log(db, product_id, "update", actor_id=actor_id, reason=reason, image_id=row["id"],
                       fields=changed)
    return {**row, **changes}


async def reorder(db, product_id: str, ids: Any, *, actor_id: str, reason: Any = None) -> None:
    """Neue Reihenfolge - ``ids`` muss genau die aktuellen Bilder enthalten."""
    reason = clean_reason(reason, required=False)
    if not isinstance(ids, list) or not all(isinstance(item, str) for item in ids):
        raise ShopError("Reihenfolge als Liste von Bildern.")
    async with shop_catalog.product_lock(db, product_id):
        await _product(db, product_id)
        rows = await _current(db, product_id)
        if sorted(ids) != sorted(row["id"] for row in rows):
            raise ShopError("Die Liste passt nicht zu den Bildern - bitte neu laden.")
        for position, image_id in enumerate(ids):
            await db[shop_mockups.IMAGES].update_one({"id": image_id}, {"$set": {"position": position}})
        await _log(db, product_id, "order", actor_id=actor_id, reason=reason, count=len(ids))


async def set_cover(db, product_id: str, image_id: Any, *, actor_id: str, reason: Any = None) -> None:
    """Titelbild: steht in der Liste und vorne auf der Produktseite. Nur ein freigegebenes Bild."""
    reason = clean_reason(reason, required=False)
    async with shop_catalog.product_lock(db, product_id):
        await _product(db, product_id)
        row = await _image(db, product_id, image_id)
        if not row.get("published"):
            raise ShopError("Erst das Bild freigeben - ein Titelbild sehen alle.")
        await db[shop_mockups.IMAGES].update_many({"product_id": product_id, "cover": True},
                                                  {"$set": {"cover": False}})
        await db[shop_mockups.IMAGES].update_one({"id": row["id"]}, {"$set": {"cover": True}})
        await _log(db, product_id, "cover", actor_id=actor_id, reason=reason, image_id=row["id"])


async def delete_image(db, product_id: str, image_id: Any, *, actor_id: str, reason: Any = None) -> None:
    reason = clean_reason(reason, required=False)
    async with shop_catalog.product_lock(db, product_id):
        await _product(db, product_id)
        row = await _image(db, product_id, image_id)
        await db[shop_mockups.IMAGES].delete_one({"id": row["id"]})
        shop_mockups.remove_files(row.get("files"))
        await _log(db, product_id, "delete", actor_id=actor_id, reason=reason, image_id=row["id"],
                   source=row.get("source"), color=row.get("color"), view=row.get("view"))


def choices(product: dict) -> dict:
    """Was die Galerie zur Auswahl anbietet: angebotene Farben (mit Bezeichnung) und Ansichten."""
    colors = (product.get("offer") or {}).get("colors") or []
    views = ["front", "back", *sorted(_views(product) - {"front", "back"})]
    return {"colors": [{"value": color, "label": shop_colors.label(product, color)} for color in colors],
            "views": [{"value": view, "label": shop_mockups.view_label(view)} for view in views],
            "alt_min": ALT_MIN, "alt_max": ALT_MAX, "max_images": MAX_IMAGES, "max_photo_mb": MAX_PHOTO_MB}
