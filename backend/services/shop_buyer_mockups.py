"""Gamertag-Mockup in der Kasse (#1710, #1711): das Produkt mit dem eigenen Namen, bevor jemand bestellt.

Die Standard-Mockups (``shop_mockups``) zeigen den Beispielnamen. In der Kasse sieht der Käufer je Position mit Gamertag
ein Mockup von Printful mit **seinem** Namen, in genau der Variante (Farbe, Größe) aus dem Warenkorb.

- **Anfordern** (``request``): je Position mit Gamertag ein Auftrag in ``shop_buyer_mockups``. Er läuft über dieselbe
  gedrosselte Warteschlange wie die Produkt-Mockups (``shop_mockups._budget``) - Käufer zuerst, weil jemand wartet.
  Je Käufer höchstens ``OPEN_PER_BUYER`` offene Aufträge; die Route drosselt dazu die Anfragen je Konto.
- **Schlüssel** (``line_key``): Variante, Gamertag und Fingerabdruck des Aufbaus der Farbe. Ändert sich eines davon,
  passt das Mockup nicht mehr und die Kasse braucht ein neues.
- **Bestellen** (``missing_for_order``): eine Position mit Gamertag ohne fertiges, aktuelles Mockup sperrt die
  Bestellung - mit einem Satz, was fehlt. Ist keine Vorschau möglich (Printful scheitert, das Produkt hat keine
  Druckflächen), wird nicht bestellt: der Käufer soll nie etwas bezahlen, das er nicht gesehen hat.
- **Personendaten:** das Bild zeigt den Gamertag. Der Text steht nur, solange der Auftrag läuft, danach bleibt nur der
  Schlüssel. Die Druckdateien des Auftrags sind danach wieder weg. Mockups ohne Bestellung löscht ``purge`` nach
  ``KEEP_UNORDERED``; bestellte gehen mit den Druckdateien der Bestellung (90 Tage nach dem Abschluss,
  ``shop_retention``). Die Kontolöschung löscht alles (``erase_for_user``). Ausgeliefert wird ein Bild nur dem Konto,
  dem es gehört.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from datetime import datetime, timedelta
from pathlib import Path
import httpx

from models import new_id, now_utc
from services import shop_catalog, shop_mockups, shop_order_status, shop_print_files
from services.date_text import as_utc
from services.log_safe import log_safe, mask_addresses
from services.shop_common import ShopError
from services.shop_fulfillment import (
    CatalogProductId, CatalogVariantId, FulfillmentError, FulfillmentProvider, FulfillmentTransient, Placement)

logger = logging.getLogger("tls-arena.shop-buyer-mockups")

COLLECTION = "shop_buyer_mockups"
VERSION = 1
OPEN_PER_BUYER = 6
KEEP_UNORDERED = timedelta(days=2)
ORDER_RETENTION_DAYS = 90  # wie die Druckdateien der Bestellung (``shop_retention.PRINT_FILE_RETENTION_DAYS``)
FILES_PREFIX = "buyer-mockup-"
ACTIVE = ("queued", "submitted")

ASK = "Bitte zuerst die Vorschau mit deinem Gamertag anfordern."
WAIT = "Die Vorschau mit deinem Gamertag wird noch erzeugt - bitte kurz warten."
FAILED = ("Für „{title}“ ließ sich keine Vorschau mit deinem Gamertag erzeugen - ohne Vorschau bestellt der Shop "
          "nicht. Bitte die Vorschau noch einmal anfordern oder später wiederkommen.")
UNAVAILABLE = ("Für „{title}“ ist gerade keine Vorschau mit Gamertag möglich - darum lässt es sich gerade nicht "
               "bestellen.")
TOO_MANY = "Es laufen schon genug Vorschauen für dich - bitte warte, bis sie fertig sind."
CHANGED = "Das Produkt hat sich inzwischen geändert - bitte die Vorschau neu anfordern."
STATE_LABELS = {"queued": "wartet", "submitted": "wird erzeugt", "done": "fertig", "failed": "fehlgeschlagen",
                "missing": "noch nicht angefordert", "unavailable": "nicht möglich"}


def line_key(variant_id: str, gamertag: str, fingerprint: str) -> str:
    raw = json.dumps([VERSION, variant_id, gamertag, fingerprint], ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _now() -> datetime:
    return now_utc()


# ================================================================ Was je Position gilt

async def _target(db, row: dict) -> dict:
    """Für eine Warenkorbzeile mit Gamertag: Produkt, Variante, Printful-Variante und Schlüssel - oder ``problem``."""
    title = row.get("product_title") or "Produkt"
    product_id, variant_id = str(row.get("product_id") or ""), str(row.get("variant_id") or "")
    product = await shop_catalog.get_product(db, product_id) if product_id else None
    variant = await shop_catalog.get_variant(db, variant_id) if variant_id else None
    if not product or not variant or not product.get("printful"):
        return {"problem": UNAVAILABLE.format(title=title), "title": title}
    target = (await shop_mockups.targets(db, product)).get(str(variant.get("color") or "")) or {}
    mapping = (await shop_catalog.printful_variants_for(db, [variant["id"]])).get(variant["id"]) or {}
    if target.get("problem") or not target.get("fingerprint") or not isinstance(mapping.get("printful_variant_id"), int):
        return {"problem": UNAVAILABLE.format(title=title), "title": title}
    return {"product": product, "variant": variant, "printful_variant_id": mapping["printful_variant_id"],
            "fingerprint": target["fingerprint"], "title": title,
            "key": line_key(variant["id"], row["gamertag"], target["fingerprint"])}


def _lines(items: list[dict]) -> list[dict]:
    return [row for row in items or [] if row.get("orderable") and row.get("gamertag")]


async def _latest(db, user_id: str, key: str) -> dict | None:
    rows = await db[COLLECTION].find({"user_id": user_id, "key": key}, {"_id": 0}).sort(
        "created_at", -1).to_list(1)
    return rows[0] if rows else None


def _ready(doc: dict | None) -> bool:
    if not doc or doc.get("state") != "done" or not doc.get("views"):
        return False
    return all(shop_mockups.files_exist({"files": view.get("files")}) for view in doc["views"])


# ================================================================ Käufer: anfordern, Stand, Datei

async def request(db, user: dict, items: list[dict]) -> dict:
    """Für jede Position mit Gamertag ein Mockup anfordern, wo keines fertig ist oder läuft. Ein gescheitertes wird neu
    angefordert. Liefert den Stand (``status``)."""
    open_count = await db[COLLECTION].count_documents({"user_id": user["id"], "state": {"$in": list(ACTIVE)}})
    now = _now().isoformat()
    for row in _lines(items):
        target = await _target(db, row)
        if target.get("problem"):
            continue
        doc = await _latest(db, user["id"], target["key"])
        if doc and (doc["state"] in ACTIVE or _ready(doc)):
            continue
        if open_count >= OPEN_PER_BUYER:
            raise ShopError(TOO_MANY)
        await db[COLLECTION].insert_one({
            "id": new_id(), "user_id": user["id"], "key": target["key"], "product_id": target["product"]["id"],
            "variant_id": target["variant"]["id"], "color": target["variant"].get("color"),
            "gamertag": row["gamertag"], "fingerprint": target["fingerprint"],
            "printful_variant_id": target["printful_variant_id"], "state": "queued", "attempts": 0,
            "next_attempt_at": now, "created_at": now, "updated_at": now, "order_id": None})
        open_count += 1
    return await status(db, user, items)


def _image_view(doc: dict, view: dict, base: str | None = None) -> dict:
    widths = sorted(int(width) for width in view.get("files") or {})
    default = next((width for width in widths if width >= 960), widths[-1]) if widths else None
    url = f"{base or '/api/shop/checkout/mockups'}/{doc['id']}/{view['view']}"
    return {"view": view["view"], "view_label": shop_mockups.view_label(view["view"]),
            "width": view.get("width"), "height": view.get("height"),
            "src": f"{url}/{default}.webp" if default else None,
            "srcset": ", ".join(f"{url}/{width}.webp {width}w" for width in widths)}


async def status(db, user: dict, items: list[dict]) -> dict:
    """Je Position mit Gamertag: Stand des Mockups und, wenn fertig, die Bilder. ``ready``: alle fertig."""
    out = []
    for row in _lines(items):
        target = await _target(db, row)
        base = {"position": row["position"], "product_title": target["title"],
                "variant_label": row.get("variant_display") or row.get("variant_label")}
        if target.get("problem"):
            out.append({**base, "state": "unavailable", "detail": target["problem"], "images": []})
            continue
        doc = await _latest(db, user["id"], target["key"])
        state = "missing" if not doc else "done" if _ready(doc) else doc["state"]
        if state == "done" and not _ready(doc):
            state = "failed"
        detail = {"missing": ASK, "queued": WAIT, "submitted": WAIT, "done": None,
                  "failed": FAILED.format(title=target["title"])}.get(state, WAIT)
        images = []
        if state == "done" and doc is not None:
            title = target["title"]
            images = [{**_image_view(doc, view), "alt": f"{title} mit deinem Gamertag, Ansicht "
                                                        f"{shop_mockups.view_label(view['view'])}"}
                      for view in sorted(doc["views"], key=lambda item: shop_mockups.VIEW_ORDER.index(item["view"])
                                         if item["view"] in shop_mockups.VIEW_ORDER else 9)]
        out.append({**base, "state": state, "state_label": STATE_LABELS.get(state, state), "detail": detail,
                    "images": images})
    return {"items": out, "ready": all(item["state"] == "done" for item in out),
            "pending": any(item["state"] in ACTIVE for item in out)}


async def file_for(db, user: dict, mockup_id: str, view: str, name: str) -> Path | None:
    """Die Bilddatei eines eigenen Mockups - fremde, unbekannte und nicht abgelegte Breiten: ``None``."""
    match = re.fullmatch(r"(\d{2,4})\.webp", str(name or ""))
    if not match or not re.fullmatch(r"[A-Za-z0-9-]{1,64}", str(mockup_id or "")):
        return None
    doc = await db[COLLECTION].find_one({"id": mockup_id, "user_id": user["id"], "state": "done"}, {"_id": 0})
    for item in (doc or {}).get("views") or []:
        if item.get("view") == view:
            path = shop_mockups.path_of((item.get("files") or {}).get(match.group(1)))
            return path if path is not None and path.is_file() else None
    return None


# ================================================================ Finanzen: Mockup zur Bestellung (#1723)

async def for_order(db, order_id: str, items: list[dict]) -> dict[str, list[dict]]:
    """Je Position mit Gamertag die Ansichten ihres Mockups - genau das Bild, das der Käufer vor dem Bestellen gesehen
    hat (Schlüssel aus Variante, Gamertag und Aufbau). Nach der Aufbewahrung (90 Tage nach dem Abschluss) fehlt es."""
    lines = [item for item in items if item.get("gamertag") and item.get("variant_id")]
    if not lines:
        return {}
    docs = await db[COLLECTION].find({"order_id": order_id, "state": "done"}, {"_id": 0}).to_list(100)
    base = f"/api/admin/shop/orders/{order_id}/mockups"
    out: dict[str, list[dict]] = {}
    for item in lines:
        doc = next((row for row in docs if row.get("variant_id") == item["variant_id"] and row.get("key")
                    == line_key(item["variant_id"], item["gamertag"], str(row.get("fingerprint") or ""))), None)
        if doc and _ready(doc):
            out[item["id"]] = [_image_view(doc, view, base) for view in doc["views"]]
    return out


async def order_file(db, order_id: str, mockup_id: str, view: str, name: str) -> Path | None:
    """Die Bilddatei eines Mockups, das zu dieser Bestellung gehört - sonst ``None``."""
    match = re.fullmatch(r"(\d{2,4})\.webp", str(name or ""))
    if not match or not re.fullmatch(r"[A-Za-z0-9-]{1,64}", str(mockup_id or "")):
        return None
    doc = await db[COLLECTION].find_one({"id": mockup_id, "order_id": order_id, "state": "done"}, {"_id": 0})
    for item in (doc or {}).get("views") or []:
        if item.get("view") == view:
            path = shop_mockups.path_of((item.get("files") or {}).get(match.group(1)))
            return path if path is not None and path.is_file() else None
    return None


# ================================================================ Bestellen

async def missing_for_order(db, user: dict, items: list[dict]) -> str | None:
    """Ein Satz, warum noch nicht bestellt werden kann - oder ``None``, wenn jede Position mit Gamertag ein fertiges,
    aktuelles Mockup hat."""
    for row in _lines(items):
        target = await _target(db, row)
        if target.get("problem"):
            return target["problem"]
        doc = await _latest(db, user["id"], target["key"])
        if _ready(doc):
            continue
        if not doc:
            return ASK
        if doc["state"] in ACTIVE:
            return WAIT
        return FAILED.format(title=target["title"])
    return None


async def mark_ordered(db, user_id: str, items: list[dict], order_id: str) -> int:
    """Die Mockups der bestellten Positionen gehören jetzt zur Bestellung - sie bleiben so lange wie deren Druckdateien."""
    marked = 0
    for row in _lines(items):
        target = await _target(db, row)
        doc = await _latest(db, user_id, target["key"]) if target.get("key") else None
        if doc is not None and _ready(doc):
            await db[COLLECTION].update_one({"id": doc["id"]}, {"$set": {"order_id": order_id}})
            marked += 1
    return marked


# ================================================================ Warteschlange

async def has_work(db) -> bool:
    return bool(await db[COLLECTION].find_one({"state": {"$in": list(ACTIVE)}}, {"_id": 0, "id": 1}))


async def _finish(db, doc: dict, state: str, *, error: str | None = None, extra: dict | None = None) -> None:
    """Abschließen: Druckdateien des Auftrags weg und der Gamertag-Text mit - es bleibt der Schlüssel."""
    if doc.get("files_order_id"):
        await shop_print_files.discard_order_files(db, doc["files_order_id"])
    now = _now().isoformat()
    await db[COLLECTION].update_one({"id": doc["id"]}, {
        "$set": {"state": state, "error": error, "finished_at": now, "updated_at": now, "files_order_id": None,
                 **(extra or {})},
        "$unset": {"gamertag": ""}})


async def _retry_or_fail(db, doc: dict, exc: BaseException, now: datetime) -> str:
    attempts = int(doc.get("attempts") or 0) + 1
    text = shop_mockups._error_text(exc)
    if doc.get("files_order_id"):
        await shop_print_files.discard_order_files(db, doc["files_order_id"])
    if attempts >= shop_mockups.MAX_ATTEMPTS:
        await _finish(db, {**doc, "files_order_id": None}, "failed", error=text, extra={"attempts": attempts})
        return "failed"
    wait = shop_mockups._backoff(attempts)
    retry_after = getattr(exc, "retry_after", None)
    if isinstance(retry_after, (int, float)) and retry_after > 0:
        wait = max(wait, int(retry_after))
    if getattr(exc, "status", None) == 429:
        await shop_mockups._pause(db, now + timedelta(seconds=max(int(retry_after or 0), 60)))
    await db[COLLECTION].update_one({"id": doc["id"]}, {"$set": {
        "state": "queued", "attempts": attempts, "error": text, "task_id": None, "files_order_id": None,
        "next_attempt_at": (now + timedelta(seconds=wait)).isoformat(), "updated_at": now.isoformat()}})
    return "retry"


async def _submit(db, doc: dict, provider: FulfillmentProvider, now: datetime) -> str:
    product = await shop_catalog.get_product(db, doc["product_id"])
    variant = await shop_catalog.get_variant(db, doc["variant_id"])
    if not product or not variant or not product.get("printful") or not doc.get("gamertag"):
        await _finish(db, doc, "failed", error=shop_mockups.GONE)
        return "failed"
    target = (await shop_mockups.targets(db, product)).get(str(variant.get("color") or "")) or {}
    if target.get("fingerprint") != doc.get("fingerprint"):
        await _finish(db, doc, "failed", error=CHANGED)
        return "failed"
    product_id = CatalogProductId(int(product["printful"]["product_id"]))
    try:
        styles = await provider.mockup_styles(product_id)
    except FulfillmentTransient as exc:
        return await _retry_or_fail(db, doc, exc, now)
    except FulfillmentError as exc:
        logger.warning("[shop-buyer-mockups] no mockup styles: product=%s reason=%s", log_safe(product["id"]),
                       shop_mockups._error_text(exc))
        styles = ()
    files_order_id = f"{FILES_PREFIX}{doc['id']}-{int(doc.get('attempts') or 0) + 1}"
    try:
        files, _sources = await shop_print_files.freeze_line(
            db, product, variant, gamertag=doc["gamertag"], position=1, user_id=doc["user_id"],
            order_id=files_order_id, item_id=files_order_id, printful_variant_id=doc["printful_variant_id"],
            number=await shop_print_files.sample_number(db))
        placements = []
        for item in files:
            row = await db.shop_print_files.find_one({"id": item["file_id"]}, {"_id": 0})
            url = shop_print_files.public_url(row) if row and not row.get("public_disabled_at") else None
            if not url or not url.startswith("https://"):
                raise ShopError(shop_mockups.NO_PUBLIC_URL)
            placements.append(Placement(placement=item["printful_placement"], technique=item["technique"],
                                        file_url=url))
        if not placements:
            raise ShopError("Dieses Produkt hat keine Druckdatei.")
        chosen = shop_mockups.pick_styles(styles, placements, doc["printful_variant_id"])
    except (ShopError, ValueError) as exc:
        await shop_print_files.discard_order_files(db, files_order_id)
        text = str(exc) if isinstance(exc, ShopError) else shop_mockups.NO_PUBLIC_URL
        await _finish(db, doc, "failed", error=log_safe(text, 300))
        return "failed"
    except BaseException:
        await shop_print_files.discard_order_files(db, files_order_id)
        raise
    doc = {**doc, "files_order_id": files_order_id}
    try:
        await shop_mockups._note_sent(db, now)
        task = await provider.create_mockup_task(product_id, (CatalogVariantId(doc["printful_variant_id"]),),
                                                 tuple(placements), style_ids=tuple(chosen.values()))
    except FulfillmentTransient as exc:
        return await _retry_or_fail(db, doc, exc, now)
    except FulfillmentError as exc:
        await _finish(db, doc, "failed", error=shop_mockups._error_text(exc))
        return "failed"
    await db[COLLECTION].update_one({"id": doc["id"]}, {"$set": {
        "state": "submitted", "task_id": task.id, "submitted_at": now.isoformat(), "updated_at": now.isoformat(),
        "files_order_id": files_order_id, "styles": chosen, "attempts": int(doc.get("attempts") or 0) + 1}})
    if task.status == "completed":
        return await _collect(db, await db[COLLECTION].find_one({"id": doc["id"]}, {"_id": 0}), task)
    return "submitted"


async def _collect(db, doc: dict, task) -> str:
    chosen = shop_mockups.choose_images(task, doc.get("printful_variant_id"), doc.get("styles") or {})
    if not chosen:
        await _finish(db, doc, "failed", error=shop_mockups.NO_IMAGES)
        return "failed"
    views: list[dict] = []
    try:
        for view, url in chosen.items():
            data = await shop_mockups._download(url)
            sizes, width, height = await asyncio.to_thread(shop_mockups.render_sizes, data)
            refs = await asyncio.to_thread(shop_mockups.store_sizes, sizes)
            views.append({"view": view, "files": refs, "width": width, "height": height})
    except (shop_mockups.MockupImageUnavailable, httpx.HTTPError) as exc:
        for item in views:
            shop_mockups.remove_files(item["files"])
        text = str(exc) if isinstance(exc, shop_mockups.MockupImageUnavailable) else \
            "Printful liefert das Bild gerade nicht."
        return await _retry_or_fail(db, doc, shop_mockups.MockupImageUnavailable(text), _now())
    await _finish(db, doc, "done", extra={"views": views})
    return "done"


async def _poll(db, doc: dict, provider: FulfillmentProvider, now: datetime) -> str:
    try:
        task = await provider.get_mockup_task(int(doc["task_id"]))
    except FulfillmentTransient:
        return "waiting"
    except FulfillmentError as exc:
        return await _retry_or_fail(db, doc, exc, now)
    if task.status == "completed":
        return await _collect(db, doc, task)
    if task.status == "failed":
        text = "; ".join(task.failures)[:300] or "Printful konnte das Mockup nicht erzeugen."
        await _finish(db, doc, "failed", error=log_safe(mask_addresses(text), 300))
        return "failed"
    submitted = as_utc(doc.get("submitted_at"))
    if submitted is None or now - submitted > shop_mockups.POLL_TIMEOUT:
        return await _retry_or_fail(db, doc, shop_mockups.MockupImageUnavailable(shop_mockups.TIMED_OUT), now)
    return "waiting"


async def process(db, provider: FulfillmentProvider, *, now: datetime | None = None) -> dict:
    """Ein Lauf für die Käufer: offene Aufgaben abholen, dann neue im gemeinsamen Fenster schicken - vor den
    Produkt-Mockups (``shop_mockups.process`` danach nimmt, was übrig ist)."""
    now = now or _now()
    counts: dict[str, int] = {}
    submitted = await db[COLLECTION].find({"state": "submitted"}, {"_id": 0}).sort("submitted_at", 1).to_list(
        shop_mockups.POLL_BATCH)
    for doc in submitted:
        outcome = await _poll(db, doc, provider, now)
        counts[outcome] = counts.get(outcome, 0) + 1
    budget = await shop_mockups._budget(db, now)
    if budget:
        queued = await db[COLLECTION].find({"state": "queued", "next_attempt_at": {"$lte": now.isoformat()}},
                                           {"_id": 0}).sort("next_attempt_at", 1).to_list(budget)
        for doc in queued:
            if not await shop_mockups._budget(db, now):
                break
            outcome = await _submit(db, doc, provider, now)
            counts[outcome] = counts.get(outcome, 0) + 1
    return counts


# ================================================================ Aufräumen und Kontolöschung

async def _drop(db, doc: dict) -> None:
    for item in doc.get("views") or []:
        shop_mockups.remove_files(item.get("files"))
    if doc.get("files_order_id"):
        await shop_print_files.discard_order_files(db, doc["files_order_id"])
    await db[COLLECTION].delete_one({"id": doc["id"]})


async def purge(db, *, now: datetime | None = None) -> dict:
    """Täglich (``ops_retention``): Mockups ohne Bestellung nach ``KEEP_UNORDERED``, bestellte ``ORDER_RETENTION_DAYS``
    nach dem Abschluss der Bestellung - Bild und Zeile. Dazu liegengebliebene Druckdateien abgebrochener Aufträge."""
    now = now or _now()
    totals = {"unordered": 0, "ordered": 0, "files": 0}
    cutoff = (now - KEEP_UNORDERED).isoformat()
    async for doc in db[COLLECTION].find({"order_id": None, "created_at": {"$lt": cutoff},
                                          "state": {"$nin": ["submitted"]}}, {"_id": 0}):
        await _drop(db, doc)
        totals["unordered"] += 1
    closed_cutoff = now - timedelta(days=ORDER_RETENTION_DAYS)
    order_ids = await db[COLLECTION].distinct("order_id", {"order_id": {"$ne": None}})
    for order_id in order_ids:
        order = await db.shop_orders.find_one({"id": order_id}, {"_id": 0, "status": 1, "status_changed_at": 1})
        closed_at = as_utc((order or {}).get("status_changed_at"))
        if order and (order.get("status") not in shop_order_status.CLOSED or closed_at is None
                      or closed_at > closed_cutoff):
            continue
        async for doc in db[COLLECTION].find({"order_id": order_id}, {"_id": 0}):
            await _drop(db, doc)
            totals["ordered"] += 1
    running = {doc.get("files_order_id") async for doc in db[COLLECTION].find({"state": "submitted"},
                                                                             {"_id": 0, "files_order_id": 1})}
    stale = await db.shop_print_files.distinct("order_id", {"purpose": "order",
                                                            "order_id": {"$regex": f"^{FILES_PREFIX}"}})
    for order_id in stale:
        if order_id and order_id not in running:
            totals["files"] += await shop_print_files.discard_order_files(db, order_id)
    if any(totals.values()):
        logger.info("[shop-buyer-mockups] purged: unordered=%s ordered=%s files=%s", totals["unordered"],
                    totals["ordered"], totals["files"])
    return totals


async def erase_for_user(db, user_id: str) -> int:
    """Kontolöschung: alle Gamertag-Mockups des Kontos - Bilder, Druckdateien laufender Aufträge und Zeilen."""
    removed = 0
    async for doc in db[COLLECTION].find({"user_id": user_id}, {"_id": 0}):
        await _drop(db, doc)
        removed += 1
    return removed

