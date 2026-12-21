"""Shop-Produkte als Dolibarr-Produkte (#3035): je Shop-Produkt genau ein Produkt ``SHOP-<SLUG>``.

- Veröffentlicht (``active``): anlegen oder aktuell halten - Bezeichnung, Preis (brutto, ab dem günstigsten Variantenpreis),
  Steuerprofil, verkaufbar. Eine vorhandene Referenz wird übernommen, nie ein zweites Produkt angelegt.
- Archiviert oder wieder Entwurf, aber schon in Dolibarr: **deaktiviert** (nicht verkaufbar, nicht einkaufbar). Gelöscht wird nie.
- Fremde Referenzen (``MB-…``, ``SPO-…``, ``GET-…``) fasst der Abgleich nicht an; ``MB-TSHIRT`` wird nur gesucht.
- Geschrieben wird nur mit dem Schalter „Rechnungen schreiben“ im Modus „live“ (``write_capable``), und nur, wenn sich der
  Inhalt geändert hat (Hash am Shop-Produkt, ``dolibarr_sync``).
- Rückweg (Dolibarr → Website): höchstens einmal je ``CHECK_HOURS`` liest der Abgleich das Produkt zurück. Weicht es ab
  (in Dolibarr von Hand geändert, auch die Referenz), setzt er die Werte des Shops wieder (``repaired``); fehlt es (gelöscht),
  legt er es neu an. Der Shop ist die führende Quelle: aus Dolibarr fließt nichts in die Website zurück.
- Wiederholungsschutz: die Referenz bleibt, sobald das Produkt verknüpft ist - ein neuer Kurzname legt kein zweites an. Eine
  Referenz, die schon ein anderes Shop-Produkt hält (gekürzte Kurznamen), wird nie übernommen (``ref_conflict``) - Ausweg:
  den Kurznamen im Shop ändern, der nächste Lauf legt dann die neue Referenz an (docs/ABRECHNUNG.md).
- Fehler stehen am Shop-Produkt (``dolibarr_sync.error``) und, sobald sich die Art ändert, einmal im Admin-Protokoll.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime, timedelta

from models import now_utc
from services import dolibarr_client, shop_common
from services.dolibarr_client import DolibarrClient, DolibarrError

logger = logging.getLogger("tls.shop.dolibarr_products")

ACTOR = "system:dolibarr-products"   # der Abgleich läuft im Hintergrund; Wer = diese Kennung
PREFIX = "SHOP-"
SHIRT_REF = "MB-TSHIRT"
MAX_REF = 40
CHECK_HOURS = 24   # so oft liest der Abgleich ein unverändertes Produkt aus Dolibarr zurück
# Steuerprofil des Shop-Produkts → Satz in Dolibarr (Österreich: 20 % Normalsatz, 10 % ermäßigt).
TAX_RATE = {"none": 0, "standard": 20, "reduced": 10}


class RefConflict(Exception):
    """Die Referenz gehört schon einem anderen Shop-Produkt - nichts schreiben, Finanzverwaltung entscheidet."""
    kind = "ref_conflict"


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


def _checked_recently(state: dict) -> bool:
    try:
        checked = datetime.fromisoformat(str(state.get("checked_at") or ""))
    except ValueError:
        return False
    return now_utc() - checked < timedelta(hours=CHECK_HOURS)


def _number(value) -> float | None:
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


def _matches(remote: dict, ref: str, payload: dict) -> bool:
    """Stimmt das Produkt in Dolibarr mit dem Shop überein? Dolibarr liefert Zahlen als Text („24.90000000“)."""
    if str(remote.get("ref") or "") != ref or str(remote.get("label") or "") != payload["label"]:
        return False
    if _number(remote.get("status")) != payload["status"] or _number(remote.get("status_buy")) != payload["status_buy"]:
        return False
    if "price" in payload and _number(remote.get("price_ttc")) != _number(payload["price"]):
        return False
    return "tva_tx" not in payload or _number(remote.get("tva_tx")) == payload["tva_tx"]


async def _remote(db, client: DolibarrClient, product: dict, ref: str, state: dict) -> dict | None:
    """Das Dolibarr-Produkt: erst über die gespeicherte Nummer, sonst über die Referenz (übernehmen)."""
    if state.get("product_id"):
        try:
            return await client.product(int(state["product_id"]))
        except DolibarrError as exc:
            if exc.kind != "not_found" or exc.detail is None:
                raise   # 404 ohne Dolibarr-Fehlertext (Proxy, falsche Adresse) heißt nicht „gelöscht“
    found = await client.product_by_ref(ref)
    if found and await db.shop_products.find_one({"id": {"$ne": product["id"]}, "dolibarr_sync.product_id": int(found["id"])},
                                                 {"_id": 0, "id": 1}):
        raise RefConflict(ref)
    return found


async def sync_product(db, client: DolibarrClient, product: dict) -> str:
    """Ein Produkt abgleichen. Gibt zurück: ``created``, ``updated``, ``deactivated``, ``repaired``, ``unchanged`` oder
    ``skipped``."""
    state = product.get("dolibarr_sync") or {}
    ref = state.get("ref") if state.get("product_id") and state.get("ref") else ref_for(product)
    sellable = product.get("status") == "active"
    if not sellable and not state.get("product_id"):
        return "skipped"   # nie veröffentlicht: kein Produkt in Dolibarr
    payload = _payload(product, await _price_cents(db, product), sellable)
    digest = _digest(ref, payload)
    same = state.get("digest") == digest and bool(state.get("product_id"))
    if same and _checked_recently(state):
        return "unchanged"
    remote = await _remote(db, client, product, ref, state)
    if remote is None and not sellable:
        outcome, product_id = "skipped", None   # in Dolibarr gelöscht und im Shop archiviert: nichts mehr zu tun
    elif remote is None:
        product_id, outcome = await client.create_product({"ref": ref, **payload}), "created"
    elif same and _matches(remote, ref, payload):
        product_id, outcome = int(remote["id"]), "unchanged"
    else:
        product_id = int(remote["id"])
        outcome = "repaired" if same else "updated" if sellable else "deactivated"
        # Eine in Dolibarr von Hand geänderte Referenz (über die Nummer gefunden) wird mit zurückgesetzt.
        fix_ref = {"ref": ref} if str(remote.get("ref") or "") != ref else {}
        await client.update_product(product_id, {**fix_ref, **payload})
    now = now_utc().isoformat()
    await db.shop_products.update_one({"id": product["id"]}, {"$set": {"dolibarr_sync": {
        "product_id": product_id, "ref": ref, "digest": digest, "at": now, "checked_at": now, "error": None}}})
    if outcome in ("unchanged", "skipped"):
        return outcome
    # Ins Admin-Protokoll: was, wann (``created_at``), wer (Abgleich) - nur Referenz und Nummer, nichts Geheimes.
    await shop_common.record_admin_action(db, f"shop.dolibarr_product.{outcome}", actor_id=ACTOR, target_id=product["id"],
                                          reason=None, data={"ref": ref, "dolibarr_product_id": product_id})
    return outcome


async def _record_error(db, product: dict, kind: str) -> None:
    """Fehler am Shop-Produkt merken; ins Admin-Protokoll nur, wenn sich die Art ändert - kein Eintrag alle zehn Minuten."""
    state = product.get("dolibarr_sync") or {}
    before = state.get("error")
    ref = state.get("ref") if state.get("product_id") and state.get("ref") else ref_for(product)   # wie ``sync_product``
    await db.shop_products.update_one({"id": product["id"]}, {"$set": {"dolibarr_sync.error": kind,
                                                                       "dolibarr_sync.at": now_utc().isoformat()}})
    logger.warning("Dolibarr-Produkt %s: %s", ref, kind)
    if before != kind:
        await shop_common.record_admin_action(db, "shop.dolibarr_product.failed", actor_id=ACTOR, target_id=product["id"],
                                              reason=None, data={"ref": ref, "error": kind})


async def sync_all(db) -> dict:
    """Alle Shop-Produkte abgleichen; ein Fehler bei einem Produkt hält die anderen nicht auf."""
    settings = await dolibarr_client.load_settings(db)
    if not dolibarr_client.write_capable(settings):
        return {"skipped": "write_off"}
    client = DolibarrClient(settings)
    counts: dict = {"created": 0, "updated": 0, "deactivated": 0, "repaired": 0, "unchanged": 0, "skipped": 0, "errors": 0}
    async for product in db.shop_products.find({}, {"_id": 0}):
        try:
            counts[await sync_product(db, client, product)] += 1
        except (DolibarrError, RefConflict) as exc:
            counts["errors"] += 1
            await _record_error(db, product, exc.kind)
    return counts


async def shirt_product(client: DolibarrClient) -> dict | None:
    """Das Produkt des Vereins-T-Shirts (#2963) - nur suchen, nie anlegen."""
    return await client.product_by_ref(SHIRT_REF)
