"""Mockups der Shop-Produkte (#1710): bei Printful anfordern, selbst speichern, selbst ausliefern.

Ein Mockup ist das Foto-ähnliche Bild, das Printful aus Produkt, Variante und Druckdateien erzeugt. Der Shop fragt
Printful **nie beim Aufruf einer Seite**, sondern legt die Bilder einmal ab und liefert sie selbst aus.

- **Je Farbe ein Auftrag:** eine angebotene Variante der Farbe, alle Flächen mit genau den Dateien, die auch eine
  Bestellung schicken würde (``shop_print_files.freeze_line``) - mit Beispiel-Gamertag und Beispielnummer, wo der Aufbau
  sie vorsieht. Printful liefert je Fläche ein Bild; daraus werden die Ansichten (vorne, hinten …). Die Beispieldateien
  sind nach dem Auftrag wieder weg.
- **Ansicht je Fläche (#3010):** Printful macht ein Bild je Variante, **Stil** und Platzierung; zeigt ein Stil eine
  Fläche nicht, kommt dasselbe Bild unter mehreren Platzierungen. Der Auftrag nennt daher je Fläche einen passenden Stil
  (``pick_styles``: Ansicht wie die Fläche, „Back“ für hinten), die Antwort wird über den Stil zugeordnet - und nie
  liegt dasselbe Bild unter zwei Ansichten.
- **Warteschlange** (``shop_mockup_jobs``): „Mockups erzeugen“ legt je Farbe einen Auftrag an, der Job ``shop_mockups``
  schickt sie nacheinander. Printful erlaubt nur wenige Mockup-Aufgaben je Minute (laut Doku 2 bis 10); der Shop schickt
  höchstens ``SHOP_MOCKUP_TASKS_PER_MINUTE`` (Vorgabe 2) im gleitenden Fenster. 429 (mit ``Retry-After``) hält die ganze
  Warteschlange an, 429/5xx/Zeitüberschreitung wiederholt mit wachsender Pause, höchstens ``MAX_ATTEMPTS`` Mal.
- **Abholen:** Printful v2 beschreibt für Mockups keinen Webhook im Vertrag - der Job fragt den Stand ab
  (``get_mockup_task``). Bleibt eine Aufgabe länger als ``POLL_TIMEOUT`` offen, wird sie neu geschickt.
- **Ablage:** Bilder nur von den Printful-Adressen (``shop_print_templates.IMAGE_HOSTS``), nur PNG/JPG, neu kodiert als
  WebP in mehreren Breiten (``WIDTHS``, für ``srcset``) unter ``UPLOAD_DIR/shop-images`` - nie die Originaldatei.
- **Veraltet:** Jedes Bild trägt den Fingerabdruck des Aufbaus seiner Farbe (Aufbau, Vorlage und Druckdatei je Fläche).
  Ändert sich etwas, passt das Bild nicht mehr - die Mockup-Prüfung meldet die Farbe, „Mockups erzeugen“ macht sie neu.
  Ein neues Bild ersetzt das alte derselben Farbe und Ansicht; das alte wird gelöscht (Datei weg, Zeile mit Datum).
- **Mockup-Prüfung** (``check``): je angebotener Farbe ein aktuelles Mockup - sonst sagt sie, welche Farbe was braucht.
  Sie sperrt das Veröffentlichen (``shop_products.run_check``).
- **Für Käufer** (``buyer_images``): nur freigegebene, nicht ersetzte Bilder - über die Route des Produkts, also mit
  denselben Sichtbarkeitsregeln (Mitgliederprodukte nur für Mitglieder).

Keine Personendaten: Standard-Mockups zeigen nur Beispieltext. Die Gamertag-Vorschau in der Kasse (#1711) ist ein
eigener Schritt.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import uuid
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, UnidentifiedImageError
from pymongo.errors import DuplicateKeyError

import storage
from models import new_id, now_utc
from services import shop_catalog, shop_colors, shop_print_files
from services import shop_print_templates as templates
from services.date_text import as_utc
from services.log_safe import log_safe, mask_addresses
from services.shop_common import ShopError, clean_reason, record_admin_action
from services.shop_fulfillment import (
    CatalogProductId, CatalogVariantId, FulfillmentError, FulfillmentProvider, FulfillmentTransient, MockupStyle,
    Placement)

logger = logging.getLogger("tls-arena.shop-mockups")

JOBS = "shop_mockup_jobs"
IMAGES = "shop_product_images"
THROTTLE_ID = "shop_mockup_queue"  # Zeile in ``settings``: Sendezeiten im Fenster und Pause nach 429
# Ändert sich, wenn der Auftrag an Printful anders gebaut wird - dann gelten Bilder als veraltet.
# 2: Stil je Fläche (#3010).
MOCKUP_VERSION = 2
WIDTHS = (480, 960, 1600)
WEBP_QUALITY = 82
MAX_ATTEMPTS = 5
BACKOFF_SECONDS = (30, 120, 300, 900)
POLL_TIMEOUT = timedelta(minutes=15)
POLL_BATCH = 20
IMAGE_MAX_BYTES = 12 * 1024 * 1024
IMAGE_MAX_PIXELS = 40_000_000
IMAGE_TIMEOUT = 20.0
IMAGE_TRANSPORT: httpx.AsyncBaseTransport | None = None  # nur Tests
IMAGE_FOLDER = "shop-images"
IMAGE_REF = re.compile(r"^shop-images/([0-9a-f]{32})-(\d{2,4})\.webp$")
SAMPLE_ACTOR = "system:shop-mockups"
VIEW_ORDER = ("front", "back")
ACTIVE = ("queued", "submitted")
STATE_LABELS = {"queued": "wartet", "submitted": "bei Printful", "done": "fertig", "failed": "fehlgeschlagen"}

NO_PUBLIC_URL = ("Printful kann die Druckdateien nicht abholen: die Website braucht eine öffentliche https-Adresse "
                 "(PUBLIC_BACKEND_URL).")
GONE = "Das Produkt gibt es nicht mehr oder es hat kein Printful-Produkt."
TIMED_OUT = "Printful hat das Mockup nicht rechtzeitig fertig gemacht - neuer Versuch."
NO_IMAGES = "Printful hat keine Bilder geliefert."


class MockupImageUnavailable(Exception):
    """Ein Bild von Printful ist nicht zu haben (falsche Adresse, kein Bild, zu groß) - der Auftrag scheitert."""


def tasks_per_minute() -> int:
    """Mockup-Aufgaben je Minute an Printful: ``SHOP_MOCKUP_TASKS_PER_MINUTE``, 1 bis 10, Vorgabe 2 - die untere
    Grenze aus der Doku von Printful, damit ein kleiner Store nie in 429 läuft."""
    try:
        value = int(os.getenv("SHOP_MOCKUP_TASKS_PER_MINUTE", "2"))
    except ValueError:
        value = 2
    return max(1, min(10, value))


def _now() -> datetime:
    return now_utc()


def image_dir() -> Path:
    return storage.UPLOAD_DIR / IMAGE_FOLDER


def path_of(file_ref: Any) -> Path | None:
    match = IMAGE_REF.fullmatch(str(file_ref or ""))
    return image_dir() / f"{match.group(1)}-{match.group(2)}.webp" if match else None


def color_key(color: str) -> str:
    return shop_print_files._color_key(color)


def view_label(view: str) -> str:
    return templates.placement_label(view)


# ================================================================ Was je Farbe gilt

async def _variant_for(db, product: dict, color: str) -> tuple[dict, int] | None:
    """Die Variante der Farbe, mit der Printful das Mockup macht: die erste angebotene Größe mit Printful-Zuordnung."""
    sizes = list((product.get("offer") or {}).get("sizes") or [])
    rows = [row for row in await shop_catalog.variants_of(db, product["id"])
            if row.get("active") and row.get("color") == color]
    mappings = await shop_catalog.printful_variants_for(db, [row["id"] for row in rows]) if rows else {}
    rows.sort(key=lambda row: sizes.index(row.get("size")) if row.get("size") in sizes else len(sizes))
    for row in rows:
        mapping = mappings.get(row["id"])
        if mapping and isinstance(mapping.get("printful_variant_id"), int):
            return row, mapping["printful_variant_id"]
    return None


async def targets(db, product: dict) -> dict[str, dict]:
    """Je angebotener Farbe: Fingerabdruck des Aufbaus (``fingerprint``) oder, warum es noch kein Mockup geben kann
    (``problem``). Der Fingerabdruck deckt je Fläche Aufbau, Vorlage, Art und die geltende Grunddatei ab."""
    out: dict[str, dict] = {}
    if not product.get("printful") or not product.get("placements"):
        for color in (product.get("offer") or {}).get("colors") or []:
            out[color] = {"fingerprint": None, "problem": "Erst Druckflächen anlegen (Schritt 3)."}
        return out
    states = await shop_print_files.states(db, product)
    plans, _context = await shop_print_files.plans_for(db, product)
    by_color: dict[str, list] = {}
    for _row, plan, color, _ids in plans:
        by_color.setdefault(color, []).append(plan)
    for color in (product.get("offer") or {}).get("colors") or []:
        bad = [row for row in states if row["color"] == color and row["state"] not in ("ok", "not_needed")]
        if bad:
            out[color] = {"fingerprint": None, "problem": "Erst die Druckdateien dieser Farbe erzeugen (Schritt 3)."}
            continue
        parts = []
        for plan in by_color.get(color) or []:
            if plan is None:
                continue
            base = await shop_print_files.current_base(db, product["id"], plan) if plan.needs_base else None
            parts.append([plan.entry["placement"], plan.entry["group"], plan.mode, plan.layout_hash,
                          plan.template_hash, (base or {}).get("sha256")])
        if not parts:
            out[color] = {"fingerprint": None, "problem": "Keine Druckfläche für diese Farbe."}
            continue
        raw = json.dumps([MOCKUP_VERSION, sorted(parts)], sort_keys=True)
        out[color] = {"fingerprint": hashlib.sha256(raw.encode()).hexdigest()[:32], "problem": None}
    return out


# ================================================================ Ansicht je Fläche (#3010)

def _words(text: str) -> set[str]:
    return {word for word in re.split(r"[^a-z0-9]+", str(text or "").lower()) if word}


def pick_styles(styles: tuple[MockupStyle, ...], placements: list[Placement], variant_id: int) -> dict[str, int]:
    """Je Fläche der Stil, dessen Ansicht sie zeigt: Stile derselben Platzierung und Technik (und Variante); die
    Ansicht mit den meisten Wörtern der Fläche gewinnt („Back“ für ``back``, „Left“ für ``sleeve_left``), sonst der
    erste. Zwei Flächen bekommen nie denselben Stil, solange es einen anderen gibt. Eine Fläche ohne passenden Stil
    fehlt im Ergebnis."""
    out: dict[str, int] = {}
    for place in placements:
        words = _words(place.placement)
        candidates = [style for style in styles if style.placement == place.placement
                      and style.technique == place.technique
                      and (style.variant_ids is None or variant_id in style.variant_ids)]
        candidates.sort(key=lambda style: (style.id in out.values(), -len(_words(style.view_name) & words)))
        if candidates:
            out[place.placement] = candidates[0].id
    return out


def choose_images(task, variant_id: int | None, styles: dict[str, int]) -> dict[str, str]:
    """Je Ansicht die Bildadresse aus der Antwort. Mit Stilen nur das Bild des Stils der Fläche (am liebsten mit
    derselben Platzierung); ohne (alter Auftrag, Printful ohne Stile) nach Platzierung, wobei ein Bild unter mehreren
    Platzierungen nicht zählt - welche Seite es zeigt, ist dann offen. Dieselbe Adresse nie zweimal, sonst stünde
    dasselbe Bild unter „vorne“ und „hinten“."""
    by_style = {style_id: view for view, style_id in styles.items()}
    images = [image for image in task.mockups if image.variant_id.value == variant_id]
    if not styles:
        places: dict[str, set[str]] = {}
        for image in images:
            places.setdefault(image.url, set()).add(image.placement)
        images = [image for image in images if len(places[image.url]) == 1]
    chosen: dict[str, str] = {}
    for exact in (True, False):
        for image in images:
            view = by_style.get(image.style_id) if styles else image.placement
            if view is None or view in chosen or image.url in chosen.values():
                continue
            if exact and image.placement != view:
                continue
            chosen[view] = image.url
    return chosen


# ================================================================ Warteschlange

def _active_key(product_id: str, color: str) -> str:
    return f"{product_id}:{color_key(color)}"


async def enqueue(db, product_id: str, *, actor_id: str, colors: Any = None, force: bool = False,
                  reason: Any = None) -> dict:
    """Mockups für die angebotenen Farben anfordern (alle oder ``colors``). Ohne ``force`` nur, wo keines aktuell ist.
    Je Produkt und Farbe gibt es höchstens einen offenen Auftrag; läuft schon einer, wird er danach wiederholt, wenn
    sich der Aufbau seither geändert hat. Liefert je Farbe, was passiert ist."""
    reason = clean_reason(reason, required=False)
    product = await shop_catalog.get_product(db, product_id)
    if not product:
        raise LookupError(product_id)
    if not product.get("printful"):
        raise ShopError("Erst ein Printful-Produkt laden (Schritt 1).")
    if product.get("status") == "archived":
        raise ShopError("Archivierte Produkte bekommen keine neuen Mockups.")
    offered = list((product.get("offer") or {}).get("colors") or [])
    if colors is not None:
        if not isinstance(colors, list) or not all(isinstance(item, str) for item in colors):
            raise ShopError("Farben als Liste.")
        unknown = [item for item in colors if item not in offered]
        if unknown:
            raise ShopError("Diese Farbe wird nicht angeboten: " + ", ".join(shop_colors.label(product, item)
                                                                             for item in unknown[:3]))
        offered = [item for item in offered if item in colors]
    if not offered:
        raise ShopError("Erst Farben wählen (Schritt 2).")
    wanted = await targets(db, product)
    result: dict[str, str] = {}
    now = _now().isoformat()
    for color in offered:
        target = wanted.get(color) or {}
        if target.get("problem"):
            result[color] = "blocked"
            continue
        if not force and await _current_images(db, product_id, color, target["fingerprint"]):
            result[color] = "current"
            continue
        job = {"id": new_id(), "product_id": product_id, "color": color, "color_key": color_key(color),
               "state": "queued", "active_key": _active_key(product_id, color), "attempts": 0,
               "next_attempt_at": now, "created_at": now, "updated_at": now, "created_by": actor_id}
        try:
            await db[JOBS].insert_one(dict(job))
            result[color] = "queued"
        except DuplicateKeyError:
            # Schon ein offener Auftrag: wartet er noch, nimmt er beim Senden ohnehin den neuen Stand; ist er schon bei
            # Printful, kommt danach ein neuer.
            await db[JOBS].update_one({"active_key": _active_key(product_id, color), "state": "submitted"},
                                      {"$set": {"again": True, "updated_at": now}})
            result[color] = "running"
    if any(value == "queued" for value in result.values()):
        await record_admin_action(db, "shop.product.mockups", actor_id=actor_id, target_id=product_id, reason=reason,
                                  data={"colors": [color for color, value in result.items() if value == "queued"],
                                        "force": bool(force)})
    return {"colors": [{"color": color, "label": shop_colors.label(product, color), "result": value}
                       for color, value in result.items()]}


async def _throttle(db) -> dict:
    return await db.settings.find_one({"id": THROTTLE_ID}, {"_id": 0}) or {"id": THROTTLE_ID, "sent": []}


async def _budget(db, now: datetime) -> int:
    """Wie viele Aufgaben jetzt noch gehen: Fenster von 60 Sekunden, angehalten bis ``paused_until`` nach 429."""
    doc = await _throttle(db)
    paused = as_utc(doc.get("paused_until"))
    if paused is not None and paused > now:
        return 0
    cutoff = now - timedelta(seconds=60)
    recent = [stamp for stamp in doc.get("sent") or [] if (as_utc(stamp) or cutoff) > cutoff]
    return max(0, tasks_per_minute() - len(recent))


async def _note_sent(db, now: datetime) -> None:
    cutoff = now - timedelta(seconds=60)
    doc = await _throttle(db)
    recent = [stamp for stamp in doc.get("sent") or [] if (as_utc(stamp) or cutoff) > cutoff]
    await db.settings.update_one({"id": THROTTLE_ID}, {"$set": {"id": THROTTLE_ID, "sent": [*recent, now.isoformat()]}},
                                 upsert=True)


async def _pause(db, until: datetime) -> None:
    await db.settings.update_one({"id": THROTTLE_ID}, {"$set": {"id": THROTTLE_ID, "paused_until": until.isoformat()}},
                                 upsert=True)


def _backoff(attempts: int) -> int:
    return BACKOFF_SECONDS[min(max(attempts, 1), len(BACKOFF_SECONDS)) - 1]


def _error_text(exc: BaseException) -> str:
    if isinstance(exc, FulfillmentError):
        detail = f" ({exc.provider_detail})" if getattr(exc, "provider_detail", None) else ""
        return log_safe(mask_addresses(f"{exc}{detail}"), 300)
    return log_safe(mask_addresses(str(exc)), 300)


async def _finish(db, job: dict, state: str, *, error: str | None = None, extra: dict | None = None) -> None:
    """Auftrag abschließen: Beispieldateien weg, Platz für den nächsten Auftrag der Farbe frei - und, wenn sich der
    Aufbau während des Auftrags geändert hat, gleich einen neuen anlegen."""
    now = _now().isoformat()
    if job.get("files_order_id"):
        await shop_print_files.discard_order_files(db, job["files_order_id"])
    values = {"state": state, "error": error, "finished_at": now, "updated_at": now, **(extra or {})}
    await db[JOBS].update_one({"id": job["id"]}, {"$set": values, "$unset": {"active_key": ""}})
    if job.get("again") or (await db[JOBS].find_one({"id": job["id"]}, {"_id": 0, "again": 1}) or {}).get("again"):
        try:
            await enqueue(db, job["product_id"], actor_id=job.get("created_by") or SAMPLE_ACTOR,
                          colors=[job["color"]], reason="Aufbau während des Auftrags geändert")
        except (ShopError, LookupError) as exc:  # archiviert, Farbe nicht mehr angeboten, Produkt weg
            logger.info("[shop-mockups] no follow-up: product=%s reason=%s", log_safe(job["product_id"]),
                        log_safe(str(exc), 200))


async def _retry_or_fail(db, job: dict, exc: BaseException, now: datetime) -> str:
    attempts = int(job.get("attempts") or 0) + 1
    text = _error_text(exc)
    if job.get("files_order_id"):
        await shop_print_files.discard_order_files(db, job["files_order_id"])
    if attempts >= MAX_ATTEMPTS:
        await _finish(db, {**job, "files_order_id": None}, "failed", error=text, extra={"attempts": attempts})
        return "failed"
    wait = _backoff(attempts)
    retry_after = getattr(exc, "retry_after", None)
    if isinstance(retry_after, (int, float)) and retry_after > 0:
        wait = max(wait, int(retry_after))
    if getattr(exc, "status", None) == 429:
        await _pause(db, now + timedelta(seconds=max(int(retry_after or 0), 60)))
    await db[JOBS].update_one({"id": job["id"]}, {
        "$set": {"state": "queued", "attempts": attempts, "error": text, "task_id": None, "files_order_id": None,
                 "next_attempt_at": (now + timedelta(seconds=wait)).isoformat(), "updated_at": now.isoformat()}})
    return "retry"


async def _submit(db, job: dict, provider: FulfillmentProvider, now: datetime) -> str:
    product = await shop_catalog.get_product(db, job["product_id"])
    if not product or not product.get("printful") or product.get("status") == "archived":
        await _finish(db, job, "failed", error=GONE)
        return "failed"
    target = (await targets(db, product)).get(job["color"])
    if not target or target.get("problem"):
        problem = (target or {}).get("problem") or "Diese Farbe wird nicht mehr angeboten."
        await _finish(db, job, "failed", error=problem)
        return "failed"
    picked = await _variant_for(db, product, job["color"])
    if picked is None:
        await _finish(db, job, "failed", error="Für diese Farbe gibt es keine Variante mit Printful-Zuordnung.")
        return "failed"
    variant, printful_variant_id = picked
    try:
        styles = await provider.mockup_styles(CatalogProductId(int(product["printful"]["product_id"])))
    except FulfillmentTransient as exc:
        return await _retry_or_fail(db, job, exc, now)
    except FulfillmentError as exc:
        # Ohne Stile wählt Printful selbst; die Zuordnung verhindert dann wenigstens doppelte Bilder.
        logger.warning("[shop-mockups] no mockup styles: product=%s reason=%s", log_safe(product["id"]),
                       _error_text(exc))
        styles = ()
    files_order_id = f"mockup-{job['id']}-{int(job.get('attempts') or 0) + 1}"
    try:
        files, _sources = await shop_print_files.freeze_line(
            db, product, variant, gamertag=shop_print_files.SAMPLE_NAME, position=1, user_id=SAMPLE_ACTOR,
            order_id=files_order_id, item_id=files_order_id, printful_variant_id=printful_variant_id,
            number=await shop_print_files.sample_number(db))
        placements = []
        for item in files:
            row = await db.shop_print_files.find_one({"id": item["file_id"]}, {"_id": 0})
            url = shop_print_files.public_url(row) if row and not row.get("public_disabled_at") else None
            if not url or not url.startswith("https://"):
                raise ShopError(NO_PUBLIC_URL)
            placements.append(Placement(placement=item["printful_placement"], technique=item["technique"],
                                        file_url=url))
        if not placements:
            raise ShopError("Dieses Produkt hat keine Druckdatei.")
        chosen_styles = pick_styles(styles, placements, printful_variant_id)
    except (ShopError, ValueError) as exc:
        await shop_print_files.discard_order_files(db, files_order_id)
        text = str(exc) if isinstance(exc, ShopError) else NO_PUBLIC_URL
        await _finish(db, job, "failed", error=log_safe(text, 300))
        return "failed"
    except BaseException:
        await shop_print_files.discard_order_files(db, files_order_id)
        raise
    job = {**job, "files_order_id": files_order_id}
    try:
        await _note_sent(db, now)
        task = await provider.create_mockup_task(CatalogProductId(int(product["printful"]["product_id"])),
                                                 (CatalogVariantId(printful_variant_id),), tuple(placements),
                                                 style_ids=tuple(chosen_styles.values()))
    except FulfillmentTransient as exc:
        return await _retry_or_fail(db, job, exc, now)
    except FulfillmentError as exc:
        await _finish(db, job, "failed", error=_error_text(exc))
        return "failed"
    await db[JOBS].update_one({"id": job["id"]}, {"$set": {
        "state": "submitted", "task_id": task.id, "submitted_at": now.isoformat(), "updated_at": now.isoformat(),
        "fingerprint": target["fingerprint"], "files_order_id": files_order_id,
        "printful_variant_id": printful_variant_id, "styles": chosen_styles,
        "attempts": int(job.get("attempts") or 0) + 1}})
    if task.status == "completed":
        fresh = await db[JOBS].find_one({"id": job["id"]}, {"_id": 0})
        return await _collect(db, fresh, task)
    return "submitted"


# ================================================================ Abholen und ablegen

def _allowed_url(url: Any) -> bool:
    return templates.allowed_image_url(url)


async def _download(url: str) -> bytes:
    if not _allowed_url(url):
        raise MockupImageUnavailable("Bildadresse nicht von Printful.")
    async with httpx.AsyncClient(timeout=IMAGE_TIMEOUT, follow_redirects=False, transport=IMAGE_TRANSPORT) as client:
        async with client.stream("GET", url, headers={"Accept": "image/png, image/jpeg"}) as response:
            if response.status_code != 200:
                raise MockupImageUnavailable(f"Printful liefert das Bild gerade nicht ({response.status_code}).")
            kind = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
            if kind not in ("image/png", "image/jpeg"):
                raise MockupImageUnavailable("Das Bild ist kein PNG oder JPG.")
            declared = response.headers.get("content-length")
            if declared and declared.isdigit() and int(declared) > IMAGE_MAX_BYTES:
                raise MockupImageUnavailable("Das Bild ist zu groß.")
            chunks, size = [], 0
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > IMAGE_MAX_BYTES:
                    raise MockupImageUnavailable("Das Bild ist zu groß.")
                chunks.append(chunk)
    return b"".join(chunks)


def render_sizes(data: bytes) -> tuple[dict[int, bytes], int, int]:
    """Nur Pixel: PNG oder JPG lesen, als WebP in den Breiten aus ``WIDTHS`` (nie größer als das Original) neu
    kodieren - ohne Metadaten. Liefert (Breite → Datei, Breite, Höhe) des Originals."""
    try:
        with Image.open(BytesIO(data)) as probe:
            if (probe.format or "").upper() not in ("PNG", "JPEG"):
                raise MockupImageUnavailable("Das Bild ist kein PNG oder JPG.")
            if probe.width * probe.height > IMAGE_MAX_PIXELS:
                raise MockupImageUnavailable("Das Bild hat zu viele Pixel.")
            probe.load()
            pixels = probe.convert("RGBA" if "A" in probe.getbands() or probe.mode == "P" else "RGB")
    except MockupImageUnavailable:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError) as exc:
        raise MockupImageUnavailable("Das Bild ließ sich nicht lesen.") from exc
    clean = Image.new(pixels.mode, pixels.size)
    clean.paste(pixels)
    return render_image(clean)


def render_image(clean: Image.Image) -> tuple[dict[int, bytes], int, int]:
    """Ein schon geprüftes Bild (nur Pixel, RGB oder RGBA) als WebP in den Breiten aus ``WIDTHS``."""
    width, height = clean.size
    out: dict[int, bytes] = {}
    for target in sorted({min(item, width) for item in WIDTHS}):
        scaled = clean if target == width else clean.resize((target, max(1, round(height * target / width))),
                                                            Image.LANCZOS)
        buffer = BytesIO()
        scaled.save(buffer, format="WEBP", quality=WEBP_QUALITY, method=4)
        out[target] = buffer.getvalue()
    return out, width, height


def store_sizes(sizes: dict[int, bytes]) -> dict[str, str]:
    """Die Breiten unter einem neuen Namen ablegen - ``xb`` scheitert, statt je etwas zu überschreiben."""
    storage.ensure_directory(image_dir())
    name = uuid.uuid4().hex
    refs: dict[str, str] = {}
    try:
        for width, payload in sizes.items():
            path = image_dir() / f"{name}-{width}.webp"
            with path.open("xb") as handle:
                handle.write(payload)
            refs[str(width)] = f"{IMAGE_FOLDER}/{name}-{width}.webp"
    except BaseException:
        remove_files(refs)
        raise
    return refs


def remove_files(refs: dict | None) -> None:
    for ref in (refs or {}).values():
        path = path_of(ref)
        if path is not None:
            path.unlink(missing_ok=True)


def files_exist(row: dict) -> bool:
    refs = row.get("files") or {}
    return bool(refs) and all((path := path_of(ref)) is not None and path.is_file() for ref in refs.values())


def _alt(product: dict, color: str, view: str) -> str:
    return f"{product.get('title') or 'Produkt'} in {shop_colors.label(product, color)}, Ansicht {view_label(view)}"


def _position(product: dict, color: str, view: str) -> int:
    colors = list((product.get("offer") or {}).get("colors") or [])
    index = colors.index(color) if color in colors else len(colors)
    order = VIEW_ORDER.index(view) if view in VIEW_ORDER else len(VIEW_ORDER)
    return index * 10 + order


async def _collect(db, job: dict, task) -> str:
    """Eine fertige Aufgabe: je Fläche das erste Bild holen, ablegen und das alte derselben Farbe und Ansicht
    ersetzen. Scheitert ein Bild, scheitert der ganze Auftrag und nichts Altes geht verloren."""
    product = await shop_catalog.get_product(db, job["product_id"])
    if not product:
        await _finish(db, job, "failed", error=GONE)
        return "failed"
    chosen = choose_images(task, job.get("printful_variant_id"), job.get("styles") or {})
    if not chosen:
        await _finish(db, job, "failed", error=NO_IMAGES)
        return "failed"
    stored: list[dict] = []
    try:
        for view, url in chosen.items():
            data = await _download(url)
            sizes, width, height = await asyncio.to_thread(render_sizes, data)
            refs = await asyncio.to_thread(store_sizes, sizes)
            stored.append({"view": view, "files": refs, "width": width, "height": height,
                           "sha256": hashlib.sha256(data).hexdigest()})
    except (MockupImageUnavailable, httpx.HTTPError) as exc:
        for item in stored:
            remove_files(item["files"])
        text = str(exc) if isinstance(exc, MockupImageUnavailable) else "Printful liefert das Bild gerade nicht."
        return await _retry_or_fail(db, job, MockupImageUnavailable(text), _now())
    now = _now().isoformat()
    for item in stored:
        old = await db[IMAGES].find_one({"product_id": product["id"], "source": "mockup", "color": job["color"],
                                         "view": item["view"], "superseded_at": None}, {"_id": 0})
        row = {"id": new_id(), "product_id": product["id"], "source": "mockup", "color": job["color"],
               "color_key": color_key(job["color"]), "view": item["view"],
               "alt": ((old or {}).get("alt") if (old or {}).get("alt_custom")
                       else _alt(product, job["color"], item["view"])),
               "alt_custom": bool((old or {}).get("alt_custom")),
               "position": (old or {}).get("position", _position(product, job["color"], item["view"])),
               "cover": bool((old or {}).get("cover")), "published": (old or {}).get("published", True),
               "fingerprint": job.get("fingerprint"), "job_id": job["id"], "files": item["files"],
               "width": item["width"], "height": item["height"], "sha256": item["sha256"], "created_at": now,
               "created_by": job.get("created_by") or SAMPLE_ACTOR, "superseded_at": None}
        await db[IMAGES].insert_one(dict(row))
        if old:
            remove_files(old.get("files"))
            await db[IMAGES].update_one({"id": old["id"]}, {"$set": {"superseded_at": now, "cover": False,
                                                                     "files_deleted_at": now}})
    await _finish(db, job, "done", extra={"views": sorted(chosen)})
    logger.info("[shop-mockups] stored: product=%s views=%s", log_safe(product["id"]), len(stored))
    return "done"


async def _poll(db, job: dict, provider: FulfillmentProvider, now: datetime) -> str:
    try:
        task = await provider.get_mockup_task(int(job["task_id"]))
    except FulfillmentTransient:
        return "waiting"
    except FulfillmentError as exc:
        return await _retry_or_fail(db, job, exc, now)
    if task.status == "completed":
        return await _collect(db, job, task)
    if task.status == "failed":
        text = "; ".join(task.failures)[:300] or "Printful konnte das Mockup nicht erzeugen."
        await _finish(db, job, "failed", error=log_safe(mask_addresses(text), 300))
        return "failed"
    submitted = as_utc(job.get("submitted_at"))
    if submitted is None or now - submitted > POLL_TIMEOUT:
        return await _retry_or_fail(db, job, MockupImageUnavailable(TIMED_OUT), now)
    return "waiting"


async def process(db, provider: FulfillmentProvider, *, now: datetime | None = None) -> dict:
    """Ein Lauf der Warteschlange: erst offene Aufgaben abholen, dann so viele neue schicken, wie das Fenster erlaubt.
    Liefert die Anzahlen je Ergebnis."""
    now = now or _now()
    counts: dict[str, int] = {}
    submitted = await db[JOBS].find({"state": "submitted"}, {"_id": 0}).sort("submitted_at", 1).to_list(POLL_BATCH)
    for job in submitted:
        outcome = await _poll(db, job, provider, now)
        counts[outcome] = counts.get(outcome, 0) + 1
    budget = await _budget(db, now)
    if budget:
        queued = await db[JOBS].find({"state": "queued", "next_attempt_at": {"$lte": now.isoformat()}},
                                     {"_id": 0}).sort("next_attempt_at", 1).to_list(budget)
        for job in queued:
            if not await _budget(db, now):
                break
            outcome = await _submit(db, job, provider, now)
            counts[outcome] = counts.get(outcome, 0) + 1
    return counts


async def has_work(db) -> bool:
    return bool(await db[JOBS].find_one({"state": {"$in": list(ACTIVE)}}, {"_id": 0, "id": 1}))


# ================================================================ Prüfung und Ansichten

async def _current_images(db, product_id: str, color: str, fingerprint: str | None) -> list[dict]:
    if not fingerprint:
        return []
    rows = await db[IMAGES].find({"product_id": product_id, "source": "mockup", "color": color,
                                  "fingerprint": fingerprint, "superseded_at": None}, {"_id": 0}).to_list(20)
    return [row for row in rows if files_exist(row)]


async def color_states(db, product: dict) -> list[dict]:
    """Je angebotener Farbe der Stand der Mockups: ``ok``, ``queued``/``submitted`` (läuft), ``failed``, ``outdated``,
    ``missing`` oder ``blocked`` (Druckdateien fehlen) - mit einem Satz dazu."""
    wanted = await targets(db, product)
    out = []
    for color in (product.get("offer") or {}).get("colors") or []:
        target = wanted.get(color) or {"fingerprint": None, "problem": "Unbekannte Farbe."}
        base = {"color": color, "label": shop_colors.label(product, color)}
        if target.get("problem"):
            out.append({**base, "state": "blocked", "detail": target["problem"]})
            continue
        if await _current_images(db, product["id"], color, target["fingerprint"]):
            out.append({**base, "state": "ok", "detail": "Aktuell."})
            continue
        jobs = await db[JOBS].find({"product_id": product["id"], "color": color}, {"_id": 0}).sort(
            "created_at", -1).to_list(1)
        job = jobs[0] if jobs else None
        if job and job["state"] in ACTIVE:
            detail = "Wartet auf Printful." if job["state"] == "queued" else "Printful erzeugt das Mockup."
            if job.get("error") and job["state"] == "queued":
                detail = f"Neuer Versuch folgt ({job['error']})."
            out.append({**base, "state": job["state"], "detail": detail})
        elif job and job["state"] == "failed":
            out.append({**base, "state": "failed", "detail": f"Fehlgeschlagen: {job.get('error') or 'unbekannt'}"})
        elif await db[IMAGES].find_one({"product_id": product["id"], "source": "mockup", "color": color,
                                        "superseded_at": None}, {"_id": 1}):
            out.append({**base, "state": "outdated", "detail": "Aufbau geändert - Mockup neu erzeugen."})
        else:
            out.append({**base, "state": "missing", "detail": "Noch kein Mockup."})
    return out


async def check(db, product: dict) -> dict:
    """Die Mockup-Prüfung für ``run_check``: je angebotener Farbe ein aktuelles Mockup."""
    rows = await color_states(db, product)
    if not rows:
        return {"ok": False, "state": "open", "detail": "Erst Farben wählen (Schritt 2)."}
    missing = [row for row in rows if row["state"] != "ok"]
    if not missing:
        return {"ok": True, "state": "ok", "detail": f"Aktuelle Mockups für {len(rows)} "
                                                     f"{'Farbe' if len(rows) == 1 else 'Farben'}."}
    running = any(row["state"] in ACTIVE for row in missing)
    failed = any(row["state"] == "failed" for row in missing)
    text = " · ".join(f"{row['label']}: {row['detail']}" for row in missing[:6])
    if len(missing) > 6:
        text += f" · und {len(missing) - 6} weitere"
    return {"ok": False, "state": "failed" if failed else "pending" if running else "open", "detail": text}


def _view(row: dict, product: dict, url_of) -> dict:
    widths = sorted(int(width) for width in (row.get("files") or {}))
    default = next((width for width in widths if width >= 960), widths[-1]) if widths else None
    return {"id": row["id"], "source": row.get("source"), "color": row.get("color"),
            "color_label": shop_colors.label(product, row["color"]) if row.get("color") else None,
            "view": row.get("view"), "view_label": view_label(row["view"]) if row.get("view") else None,
            "alt": row.get("alt") or "", "cover": bool(row.get("cover")), "width": row.get("width"),
            "height": row.get("height"), "src": url_of(row, default) if default else None,
            "srcset": ", ".join(f"{url_of(row, width)} {width}w" for width in widths)}


def _ordered(rows: list[dict]) -> list[dict]:
    rows = sorted(rows, key=lambda row: (int(row.get("position") or 0), str(row.get("created_at") or "")))
    if rows and not any(row.get("cover") for row in rows):
        rows[0] = {**rows[0], "cover": True}
    return sorted(rows, key=lambda row: (not row.get("cover"),))


async def buyer_images(db, product: dict) -> list[dict]:
    """Die freigegebenen Bilder eines Produkts für die Shop-Seiten - Titelbild zuerst, dann nach Reihenfolge. Die
    Sichtbarkeit des Produkts prüft der Aufrufer."""
    rows = await db[IMAGES].find({"product_id": product["id"], "published": True, "superseded_at": None},
                                 {"_id": 0}).to_list(100)
    rows = [row for row in rows if files_exist(row)]
    slug = product.get("slug")
    return [_view(row, product, lambda item, width: f"/api/shop/products/{slug}/images/{item['id']}/{width}.webp")
            for row in _ordered(rows)]


async def color_images(db, product_id: str, color: str | None) -> list[dict]:
    """Finanzen (#1723): die aktuellen Bilder des Produkts in einer Farbe (auch nicht freigegebene) mit den Adressen
    des Admins - für Positionen ohne eigenes Mockup. Es ist der Stand von heute, nicht der beim Bestellen."""
    product = await shop_catalog.get_product(db, product_id) if product_id else None
    if not product or not color:
        return []
    rows = await db[IMAGES].find({"product_id": product_id, "color": color, "superseded_at": None},
                                 {"_id": 0}).to_list(100)
    url_of = lambda item, width: f"/api/admin/shop/products/{product_id}/images/{item['id']}/{width}.webp"  # noqa: E731
    return [_view(row, product, url_of) for row in _ordered([row for row in rows if files_exist(row)])]


async def buyer_file(db, product: dict, image_id: str, name: str) -> Path | None:
    """Die Datei hinter der Bildadresse eines Produkts - nur freigegeben, nicht ersetzt, nur die abgelegten Breiten."""
    match = re.fullmatch(r"(\d{2,4})\.webp", str(name or ""))
    if not match or not re.fullmatch(r"[A-Za-z0-9-]{1,64}", str(image_id or "")):
        return None
    row = await db[IMAGES].find_one({"id": image_id, "product_id": product["id"], "published": True,
                                     "superseded_at": None}, {"_id": 0})
    path = path_of((row or {}).get("files", {}).get(match.group(1)))
    return path if path is not None and path.is_file() else None


async def admin_file(db, product_id: str, image_id: str, name: str) -> Path | None:
    match = re.fullmatch(r"(\d{2,4})\.webp", str(name or ""))
    if not match:
        return None
    row = await db[IMAGES].find_one({"id": str(image_id or "")[:64], "product_id": product_id, "superseded_at": None},
                                    {"_id": 0})
    path = path_of((row or {}).get("files", {}).get(match.group(1)))
    return path if path is not None and path.is_file() else None


def _job_view(job: dict) -> dict:
    return {"id": job["id"], "color": job.get("color"), "state": job.get("state"),
            "state_label": STATE_LABELS.get(job.get("state"), job.get("state")), "attempts": job.get("attempts", 0),
            "error": job.get("error"), "created_at": job.get("created_at"), "finished_at": job.get("finished_at")}


async def overview(db, product_id: str) -> dict:
    """Admin: Stand je Farbe, die letzten Aufträge und alle aktuellen Bilder (auch nicht freigegebene)."""
    product = await shop_catalog.get_product(db, product_id)
    if not product:
        raise LookupError(product_id)
    rows = await db[IMAGES].find({"product_id": product_id, "superseded_at": None}, {"_id": 0}).to_list(200)
    jobs = await db[JOBS].find({"product_id": product_id}, {"_id": 0}).sort("created_at", -1).to_list(20)
    url_of = lambda item, width: f"/api/admin/shop/products/{product_id}/images/{item['id']}/{width}.webp"  # noqa: E731
    images = []
    for row in _ordered(rows):
        images.append({**_view(row, product, url_of), "published": bool(row.get("published")),
                       "position": row.get("position"), "exists": files_exist(row)})
    return {"colors": await color_states(db, product), "check": await check(db, product),
            "jobs": [_job_view(job) for job in jobs], "images": images,
            "tasks_per_minute": tasks_per_minute()}


# ================================================================ Aufräumen

async def purge(db, *, now: datetime | None = None, keep_days: int = 30) -> dict:
    """Täglich (``ops_retention``): abgeschlossene Aufträge nach ``keep_days`` Tagen löschen und liegengebliebene
    Beispieldateien abgebrochener Aufträge entfernen. Ersetzte Bilder haben ihre Dateien schon beim Ersetzen verloren;
    ihre Zeilen gehen mit."""
    now = now or _now()
    cutoff = (now - timedelta(days=keep_days)).isoformat()
    totals = {"jobs": 0, "images": 0, "sample_files": 0}
    async for job in db[JOBS].find({"state": {"$in": ["done", "failed"]}, "finished_at": {"$lt": cutoff}},
                                   {"_id": 0, "id": 1}):
        await db[JOBS].delete_one({"id": job["id"]})
        totals["jobs"] += 1
    removed = await db[IMAGES].delete_many({"superseded_at": {"$ne": None, "$lt": cutoff}})
    totals["images"] = removed.deleted_count
    # Beispieldateien gehören nur einem laufenden Auftrag - alles andere unter „mockup-…“ ist ein Rest.
    running = {job.get("files_order_id") async for job in db[JOBS].find({"state": "submitted"},
                                                                        {"_id": 0, "files_order_id": 1})}
    stale = await db.shop_print_files.distinct("order_id", {"purpose": "order", "user_id": SAMPLE_ACTOR})
    for order_id in stale:
        if order_id and order_id not in running:
            totals["sample_files"] += await shop_print_files.discard_order_files(db, order_id)
    if any(totals.values()):
        logger.info("[shop-mockups] purged: jobs=%s images=%s sample_files=%s", totals["jobs"], totals["images"],
                    totals["sample_files"])
    return totals
