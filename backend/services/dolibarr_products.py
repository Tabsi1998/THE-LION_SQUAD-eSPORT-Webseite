"""Shop-Produkte als Dolibarr-Produkte (#3035): je Shop-Produkt genau ein Produkt ``SHOP-<SLUG>``.

- Veröffentlicht (``active``): anlegen oder aktuell halten - Bezeichnung, Preis (brutto, ab dem günstigsten Variantenpreis),
  Steuerprofil, verkaufbar. Eine vorhandene Referenz wird übernommen, nie ein zweites Produkt angelegt.
- Archiviert oder wieder Entwurf, aber schon in Dolibarr: **deaktiviert** (nicht verkaufbar, nicht einkaufbar). Gelöscht wird nie.
- Fremde Referenzen (``MB-…``, ``SPO-…``, ``GET-…``) fasst der Abgleich nicht an; ``MB-TSHIRT`` wird nur gesucht.
- Geschrieben wird nur mit dem Schalter „Rechnungen schreiben“ im Modus „live“ (``write_capable``), und nur, wenn sich der
  Inhalt geändert hat (Hash am Shop-Produkt, ``dolibarr_sync``).
"""
from __future__ import annotations

import hashlib
import json
import logging
import re

from models import now_utc
from services import dolibarr_client, shop_common
from services.dolibarr_client import DolibarrClient, DolibarrError

logger = logging.getLogger("tls.shop.dolibarr_products")

ACTOR = "system:dolibarr-products"   # der Abgleich läuft im Hintergrund; Wer = diese Kennung
PREFIX = "SHOP-"
SHIRT_REF = "MB-TSHIRT"
MAX_REF = 40
# Steuerprofil des Shop-Produkts → Satz in Dolibarr (Österreich: 20 % Normalsatz, 10 % ermäßigt).
TAX_RATE = {"none": 0, "standard": 20, "reduced": 10}


def ref_for(product: dict) -> str:
    slug = re.sub(r"[^A-Z0-9]+", "-", str(product.get("slug") or product["id"]).upper()).strip("-")
    return (PREFIX + slug)[:MAX_REF].rstrip("-")


async def _price_cents(db, product: dict) -> int | None:
    prices = [v["price_cents"] async for v in db.shop_variants.find({"product_id": product["id"], "active": {"$ne": False}},
                                                                            {"_id": 0, "price_cents": 1})
              if isinstance(v.get("price_cents"), int)]
    if prices:
        return min(prices)
    return product.get("base_price_cents") if isinstance(product.get("base_price_cents"), int) else None


def _payload(product: dict, price_cents: int | None, sellable: bool) -> dict:
    payload = {"label": str(product.get("title") or product["slug"])[:255], "type": 0,
               "status": 1 if sellable else 0, "status_buy": 0}
    if price_cents is not None:
        payload.update({"price": f"{price_cents / 100:.2f}", "price_base_type": "TTC"})
    rate = TAX_RATE.get(product.get("tax_profile") or "")
    if rate is not None:
        payload["tva_tx"] = rate
    return payload


def _digest(ref: str, payload: dict) -> str:
    return hashlib.sha256(json.dumps([ref, payload], sort_keys=True).encode("utf-8")).hexdigest()


async def sync_product(db, client: DolibarrClient, product: dict) -> str:
    """Ein Produkt abgleichen. Gibt zurück: ``created``, ``updated``, ``deactivated``, ``unchanged`` oder ``skipped``."""
    ref = ref_for(product)
    sellable = product.get("status") == "active"
    state = product.get("dolibarr_sync") or {}
    if not sellable and not state.get("product_id"):
        return "skipped"   # nie veröffentlicht: kein Produkt in Dolibarr
    payload = _payload(product, await _price_cents(db, product), sellable)
    digest = _digest(ref, payload)
    if state.get("digest") == digest and state.get("product_id"):
        return "unchanged"
    existing = await client.product_by_ref(ref)
    if existing:
        product_id, outcome = int(existing["id"]), "updated" if sellable else "deactivated"
        await client.update_product(product_id, payload)
    else:
        product_id, outcome = await client.create_product({"ref": ref, **payload}), "created"
    await db.shop_products.update_one({"id": product["id"]}, {"$set": {"dolibarr_sync": {
        "product_id": product_id, "ref": ref, "digest": digest, "at": now_utc().isoformat(), "error": None}}})
    # Ins Admin-Protokoll: was, wann (``created_at``), wer (Abgleich) - nur Referenz und Nummer, nichts Geheimes.
    await shop_common.record_admin_action(db, f"shop.dolibarr_product.{outcome}", actor_id=ACTOR, target_id=product["id"],
                                          reason=None, data={"ref": ref, "dolibarr_product_id": product_id})
    return outcome


async def sync_all(db) -> dict:
    """Alle Shop-Produkte abgleichen; ein Fehler bei einem Produkt hält die anderen nicht auf."""
    settings = await dolibarr_client.load_settings(db)
    if not dolibarr_client.write_capable(settings):
        return {"skipped": "write_off"}
    client = DolibarrClient(settings)
    counts: dict = {"created": 0, "updated": 0, "deactivated": 0, "unchanged": 0, "skipped": 0, "errors": 0}
    async for product in db.shop_products.find({}, {"_id": 0}):
        try:
            counts[await sync_product(db, client, product)] += 1
        except DolibarrError as exc:
            counts["errors"] += 1
            await db.shop_products.update_one({"id": product["id"]}, {"$set": {"dolibarr_sync.error": exc.kind,
                                                                               "dolibarr_sync.at": now_utc().isoformat()}})
            logger.warning("Dolibarr-Produkt %s: %s", ref_for(product), exc.kind)
    return counts


async def shirt_product(client: DolibarrClient) -> dict | None:
    """Das Produkt des Vereins-T-Shirts (#2963) - nur suchen, nie anlegen."""
    return await client.product_by_ref(SHIRT_REF)
