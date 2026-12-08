"""Druckvorlagen je Produkt direkt von Printful (#2069): exakte Druckdatei-Größen, Vorlagenbilder, Positions-Vorgaben.

Eine Printful-Druckdatei ist **immer die ganze Fläche einer Platzierung** in exakter Pixelgröße - das Motiv liegt darin,
der Rest ist transparent. Dieses Modul liefert die Maße dafür und rechnet Positionen auf jede Fläche um; die Datei selbst
baut ``services/shop_print_files.py``.

1. **Vorlagen aus der API** (``refresh``): je Printful-Produkt die Druckvorgaben aus
   ``GET /v2/catalog-products/{id}/mockup-styles`` (Druckbereich in Zoll und DPI je Platzierung und Technik - daraus
   ``round(Zoll × DPI)`` Pixel) und die Vorlagenbilder aus ``GET /v2/catalog-products/{id}/mockup-templates`` (Bild mit
   Sicherheitslinien, Lage des Druckbereichs darin). Gilt eine Vorgabe nur für bestimmte Varianten (Tassen- oder
   Tuchgröße), entsteht eine eigene Gruppe mit eigener Dateigröße. Gespeichert in ``shop_print_templates``; jeder
   Abgleich (Schritt 1 und ``shop_catalog_sync``) holt sie neu und meldet Abweichungen (``changes``, Protokoll
   ``shop.print_template.change``). Die Prüfsumme (``hash``) deckt nur die Maße ab - an ihr hängen die erzeugten Dateien.
2. **Vorlagenbilder über die Website** (``template_image``): nur für Adressen aus der gespeicherten Vorlage, nur feste
   Printful-Hosts (``IMAGE_HOSTS``), keine Weiterleitung, Größenlimit, neu kodiert und zwischengespeichert. Eine Adresse
   aus einer Anfrage wird nie geholt - es gibt keine offene Weiterleitung.
3. **Positions-Vorgaben** (``load_presets``/``save_presets``, Dokument ``settings`` mit ``id = "shop_print_presets"``):
   eine einstellbare Liste wie „Brust links“, „Rücken groß“, „Tasse umlaufend“ - relativ zur Fläche (waagrechte Mitte
   als Anteil der Breite, Anker oben/mittig/unten, Abstand oben in cm, Standardbreite in cm). ``place_motif`` und
   ``place_text`` rechnen sie für jede Fläche in Pixel der Druckdatei um.

Maße im Admin immer in cm und Zoll; Pixel gelten bei der DPI der Vorlage.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import re
import uuid
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, Iterable, Sequence

import httpx
from PIL import Image, UnidentifiedImageError

import storage
from models import now_utc
from services import shop_colors
from services.shop_common import ShopError, clean_reason, record_admin_action
from services.shop_fulfillment import (
    CatalogProductId, FulfillmentError, FulfillmentProvider, FulfillmentTransient, MockupTemplate, PrintArea)

logger = logging.getLogger("tls-arena.shop-print-templates")

CM_PER_INCH = 2.54
SETTINGS_ID = "shop_print_presets"

# ---------------------------------------------------------------- Namen und Familien der Printful-Platzierungen

PLACEMENT_LABELS = {
    "front": "Vorderseite", "back": "Rückseite", "sleeve_left": "Ärmel links", "sleeve_right": "Ärmel rechts",
    "label_inside": "Innenetikett", "label_outside": "Außenetikett", "default": "Druckfläche",
    "front_large": "Vorderseite groß", "back_large": "Rückseite groß", "embroidery_front": "Stickerei vorne",
    "embroidery_chest_left": "Stickerei Brust links", "embroidery_chest_right": "Stickerei Brust rechts",
}
FAMILIES = {"front": "Vorderseite", "back": "Rückseite", "sleeve": "Ärmel", "label": "Etikett",
            "other": "Sonstige Fläche (Tasse, Tuch …)"}


# Wortweise Übersetzung der Printful-Kennungen und Anzeigenamen (#2105): „sleeve_left_short_dtf“ und „Short left sleeve“
# werden zu „Ärmel links (kurz)“. Die Technik steht schon daneben, Füllwörter wie „print“ fallen weg.
PLACEMENT_NOUNS = (  # Vorrang: das erste gefundene Wort ist das Hauptwort
    ("label", "Etikett"), ("sleeve", "Ärmel"), ("pocket", "Tasche"), ("hood", "Kapuze"), ("wrist", "Handgelenk"),
    ("neck", "Nacken"), ("collar", "Kragen"), ("leg", "Bein"), ("chest", "Brust"), ("front", "Vorderseite"),
    ("back", "Rückseite"), ("side", "Seite"), ("wrap", "Rundum"), ("default", "Druckfläche"),
)
PLACEMENT_SIDES = {"left": "links", "right": "rechts", "center": "mittig", "centre": "mittig", "middle": "mittig"}
PLACEMENT_HEIGHTS = {"top": "oben", "bottom": "unten", "upper": "oben", "lower": "unten"}
PLACEMENT_SIZES = {"large": "groß", "big": "groß", "small": "klein", "mini": "klein"}
PLACEMENT_LENGTHS = {"short": "kurz", "long": "lang"}
PLACEMENT_FILLERS = {"print", "printing", "area", "placement", "dtf", "dtg", "dtfilm", "embroidered", "side", "around",
                     "hat", "panel", "the", "of"}
SYNONYMS = {"sleeves": "sleeve", "labels": "label", "hoodie": "hood", "pockets": "pocket", "legs": "leg",
            "centered": "center", "inner": "inside", "outer": "outside", "rear": "back"}


def _translate_words(text: str | None) -> str | None:
    words = [SYNONYMS.get(word, word) for word in re.split(r"[^a-z0-9]+", str(text or "").lower()) if word]
    if not words:
        return None
    known = ({noun for noun, _ in PLACEMENT_NOUNS} | set(PLACEMENT_SIDES) | set(PLACEMENT_HEIGHTS)
             | set(PLACEMENT_SIZES) | set(PLACEMENT_LENGTHS) | PLACEMENT_FILLERS | {"inside", "outside", "embroidery"})
    if any(word not in known for word in words):
        return None
    present = set(words)
    noun = next(((key, german) for key, german in PLACEMENT_NOUNS if key in present), None)
    if noun is None:
        if not present & (set(PLACEMENT_SIDES) | set(PLACEMENT_HEIGHTS) | set(PLACEMENT_SIZES)):
            return None
        noun = ("default", "Druckfläche")
    key, text = noun
    if key == "label":
        text = "Innenetikett" if "inside" in present else "Außenetikett" if "outside" in present else text
    if key == "neck" and "back" in present:
        present.discard("back")
    parts = [text]
    if key not in ("front", "back"):
        parts += (["vorne"] if "front" in present else []) + (["hinten"] if "back" in present else [])
    parts += [PLACEMENT_SIDES[word] for word in words if word in PLACEMENT_SIDES]
    parts += [PLACEMENT_HEIGHTS[word] for word in words if word in PLACEMENT_HEIGHTS]
    parts += [PLACEMENT_SIZES[word] for word in words if word in PLACEMENT_SIZES]
    out = " ".join(dict.fromkeys(parts))
    lengths = [PLACEMENT_LENGTHS[word] for word in words if word in PLACEMENT_LENGTHS]
    if lengths:
        out += f" ({lengths[0]})"
    return f"Stickerei {out}" if "embroidery" in present else out


def _german_placement(placement: str, display_name: str | None) -> str | None:
    return PLACEMENT_LABELS.get(placement) or _translate_words(placement) or _translate_words(display_name)


def placement_label(placement: str, display_name: str | None = None) -> str:
    """Deutscher Name einer Printful-Fläche: bekannte Kennung, sonst wortweise aus Kennung bzw. Anzeigename - englisch
    nur als letzter Rückfall (``placement_translated`` sagt dann ``False``, der Admin zeigt einen Hinweis)."""
    return (_german_placement(placement, display_name)
            or (display_name or str(placement or "").replace("_", " ").capitalize()))


def placement_translated(placement: str, display_name: str | None = None) -> bool:
    return _german_placement(placement, display_name) is not None


def family(placement: str) -> str:
    """Zu welcher Art Fläche eine Printful-Platzierung gehört - danach richten sich die passenden Vorgaben."""
    key = str(placement or "").lower()
    if "sleeve" in key:
        return "sleeve"
    if "label" in key:
        return "label"
    if key.startswith("back") or "_back" in key:
        return "back"
    if "front" in key or "chest" in key:
        return "front"
    return "other"


def _number(value: float, digits: int) -> str:
    return f"{value:.{digits}f}".rstrip("0").rstrip(".").replace(".", ",")


def cm(value_cm: float) -> str:
    """„20 cm (7,87 Zoll)“ - im Admin immer beides."""
    return f"{_number(value_cm, 1)} cm ({_number(value_cm / CM_PER_INCH, 2)} Zoll)"


def px_to_cm(px: float, dpi: int) -> float:
    return px / dpi * CM_PER_INCH


def cm_to_px(value_cm: float, dpi: int) -> float:
    return value_cm / CM_PER_INCH * dpi


def measure(px: float, dpi: int) -> str:
    """„1800 px = 30,5 cm (12 Zoll)“."""
    return f"{int(round(px))} px = {cm(px_to_cm(px, dpi))}"


# ---------------------------------------------------------------- Vorlagen aus den Printful-Daten bauen

GROUP_ALL = "all"
ASPECT_TOLERANCE = 0.02
# Größte Druckdatei, die die Website erzeugt: 80 Millionen Pixel (Badetuch 11100 × 5700 passt, RGBA gut 250 MB). Eine
# Vorgabe darüber (Zoll × DPI) wird beim Einlesen nicht übernommen, sondern gemeldet - nie still ein Riesenbild.
MAX_FILE_PIXELS = 80_000_000


def group_key(variant_ids: Iterable[int] | None) -> str:
    """Kennung einer Varianten-Gruppe mit eigener Fläche - ``all`` für „gilt für alle“."""
    ids = sorted(set(variant_ids or ()))
    if not ids:
        return GROUP_ALL
    return "v" + hashlib.sha256(",".join(map(str, ids)).encode()).hexdigest()[:12]


def _preview(index: int, row: MockupTemplate) -> dict:
    return {"index": index, "variant_ids": list(row.variant_ids), "placement": row.placement,
            "technique": row.technique, "image_url": row.image_url, "background_url": row.background_url,
            "background_color": row.background_color, "template_width": row.template_width,
            "template_height": row.template_height,
            "area": {"left": row.area_left, "top": row.area_top, "width": row.area_width, "height": row.area_height},
            "positioning": row.positioning, "orientation": row.orientation, "role": row.role}


# Für die Vorschau zuerst die eigentliche Vorlage (#2091) - ``template``/``primary`` vor ``unknown``.
ROLE_RANK = {"template": 0, "primary": 1}


def _role_rank(item: dict) -> int:
    return ROLE_RANK.get(item.get("role") or "", 2)


def build(areas: Sequence[PrintArea], templates: Sequence[MockupTemplate]) -> tuple[list[dict], list[dict], list[str]]:
    """Aus den Printful-Daten: Einträge je Platzierung, Technik und Varianten-Gruppe mit exakter Dateigröße, die
    Vorlagenbilder (flache Liste, Einträge zeigen über ``preview_indexes`` darauf) und was zu groß war
    (``MAX_FILE_PIXELS``) - als Sätze."""
    previews = [_preview(index, row) for index, row in enumerate(templates)]
    entries, skipped = [], []
    for area in areas:
        if area.width_px * area.height_px > MAX_FILE_PIXELS:
            skipped.append(f"{placement_label(area.placement, area.display_name)} ({technique_label(area.technique)}): "
                           f"{area.width_px} × {area.height_px} px bei {area.dpi} DPI - mehr als "
                           f"{MAX_FILE_PIXELS // 1_000_000} Millionen Pixel, nicht übernommen.")
            continue
        variant_ids = sorted(area.variant_ids) if area.variant_ids else None
        entries.append(link_previews({
            "placement": area.placement, "technique": area.technique, "family": family(area.placement),
            "label": placement_label(area.placement, area.display_name), "display_name": area.display_name,
            "width_in": round(area.width_in, 4), "height_in": round(area.height_in, 4), "dpi": area.dpi,
            "width_px": area.width_px, "height_px": area.height_px,
            "width_cm": round(area.width_in * CM_PER_INCH, 2), "height_cm": round(area.height_in * CM_PER_INCH, 2),
            "area_type": area.area_type, "variant_ids": variant_ids, "group": group_key(variant_ids),
        }, previews))
    entries.sort(key=lambda row: (row["technique"], row["placement"], row["group"]))
    return entries, previews, skipped


def link_previews(entry: dict, previews: Sequence[dict]) -> dict:
    """Welche Vorlagenbilder zu einem Eintrag gehören (``preview_indexes``, die eigentliche Vorlage zuerst) und ob ihr
    Seitenverhältnis zur Druckfläche passt (``aspect_ok``). Auch für Einträge aus einem älteren Stand (#2091)."""
    variant_ids = entry.get("variant_ids")
    mine = sorted((item for item in previews if item["placement"] == entry["placement"]
                   and item["technique"] == entry["technique"]
                   and (variant_ids is None or set(item["variant_ids"]) & set(variant_ids))),
                  key=lambda item: (_role_rank(item), item["index"]))
    ratio = entry["height_px"] / entry["width_px"]
    aspect_ok = all(abs(item["area"]["height"] / item["area"]["width"] - ratio) <= ratio * ASPECT_TOLERANCE
                    for item in mine)
    return {**entry, "preview_indexes": [item["index"] for item in mine], "aspect_ok": aspect_ok}


# Deutsche Namen der Drucktechniken für Meldungen (#2105) - wie ``frontend/src/lib/shopTechniques.js`` (TECHNIQUES).
TECHNIQUE_LABELS = {
    "dtg": "DTG-Direktdruck", "dtfilm": "DTF-Transfer (DTFlex)", "dtf": "DTF-Transfer", "embroidery": "Stickerei",
    "sublimation": "Sublimationsdruck", "cut-sew": "Rundumdruck (Zuschnitt und Naht)", "uv": "UV-Druck",
    "digital": "Digitaldruck", "knitting": "Strickmuster",
}


def technique_label(technique: str | None) -> str:
    return TECHNIQUE_LABELS.get(str(technique or ""), str(technique or ""))


def _pair_label(pair: tuple[str, str]) -> str:
    return f"{placement_label(pair[0])} ({technique_label(pair[1])})"


def carried_pairs(entries: Sequence[dict], incomplete: set[tuple[str, str]]) -> set[tuple[str, str]]:
    """Welche unvollständigen Paare aus dem alten Stand übernommen sind (für ``carried``)."""
    return {(row["placement"], row["technique"]) for row in entries} & set(incomplete)


def carried_state(pairs: set[tuple[str, str]], before: Sequence[dict] | None, now: str) -> list[dict]:
    """Je übernommenem Paar seit wann (#2091, Review) - das erste Datum bleibt, solange das Paar übernommen ist. Eine
    vollständige Antwort leert die Liste. Daran hängen die Warnung und nach ``TEMPLATE_MAX_AGE_DAYS`` die rote Prüfung."""
    since = {(row.get("placement"), row.get("technique")): row.get("carried_since") for row in before or []
             if isinstance(row, dict)}
    return [{"placement": placement, "technique": technique, "label": _pair_label((placement, technique)),
             "carried_since": since.get((placement, technique)) or now} for placement, technique in sorted(pairs)]


def carried_warning(carried: Sequence[dict]) -> str | None:
    if not carried:
        return None
    first = min(str(row.get("carried_since") or "") for row in carried)[:10]
    return ("Printful liefert unvollständig, es gilt weiter der letzte vollständige Stand (seit " + first + "): "
            + ", ".join(row["label"] for row in carried) + ".")


def merge_incomplete(entries: list[dict], old_entries: Sequence[dict],
                     incomplete: set[tuple[str, str]]) -> tuple[list[dict], list[str]]:
    """Unvollständig gelesene Paare (Platzierung, Technik) nie halb übernehmen (#2091, Review): sonst fiele eine
    fehlende Gruppe (etwa die 15-oz-Tasse) still auf die allgemeine Fläche und die Druckdatei hätte die falsche Größe.
    Mit gespeichertem Stand gelten für diese Paare dessen Einträge weiter (kein „Entfällt“, kein Hin und Her im
    Protokoll); ohne gespeicherten Stand fehlt das Paar ganz, bis Printful es vollständig liefert."""
    if not incomplete:
        return entries, []
    kept = [row for row in entries if (row["placement"], row["technique"]) not in incomplete]
    carried = [row for row in old_entries if (row["placement"], row["technique"]) in incomplete]
    # Übernommene Paare stehen nicht hier, sondern als Warnung mit Datum (``carried``, ``carried_warning``) - einmal.
    notes = []
    missing = incomplete - {(row["placement"], row["technique"]) for row in carried}
    if missing:
        notes.append("Unvollständig geliefert, nicht übernommen, bis Printful sie vollständig liefert: "
                     + ", ".join(_pair_label(pair) for pair in sorted(missing)) + ".")
    return kept + carried, notes


def _spec(entry: dict) -> dict:
    return {key: entry[key] for key in ("placement", "technique", "group", "width_px", "height_px", "dpi",
                                         "variant_ids")}


def spec_hash(entries: Sequence[dict]) -> str:
    """Prüfsumme über die Maße (nicht über die Bildadressen) - eine erzeugte Datei gilt nur zu genau diesen Maßen."""
    data = json.dumps(sorted((_spec(row) for row in entries), key=lambda row: (row["technique"], row["placement"],
                                                                                row["group"])),
                      sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def entry_hash(entry: dict) -> str:
    return hashlib.sha256(json.dumps(_spec(entry), sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def _size(entry: dict) -> str:
    return f"{entry['width_px']} × {entry['height_px']} px bei {entry['dpi']} DPI"


def diff(before: Sequence[dict], after: Sequence[dict]) -> list[str]:
    """Was sich an den Maßen geändert hat - als Sätze für den Admin und das Protokoll."""
    def key(row):
        return row["placement"], row["technique"], row["group"]

    old = {key(row): row for row in before}
    new = {key(row): row for row in after}
    out = []
    for item in sorted(set(old) | set(new)):
        name = f"{(new.get(item) or old.get(item))['label']} ({technique_label(item[1])})"
        if item[2] != GROUP_ALL:
            name += f", Varianten {', '.join(map(str, (new.get(item) or old.get(item))['variant_ids']))}"
        if item not in old:
            out.append(f"Neu: {name} - {_size(new[item])}.")
        elif item not in new:
            out.append(f"Entfällt: {name} (bisher {_size(old[item])}).")
        elif _spec(old[item]) != _spec(new[item]):
            out.append(f"Geändert: {name} - {_size(old[item])} → {_size(new[item])}.")
    return out


# ---------------------------------------------------------------- Speichern und Abgleich

async def get(db, printful_product_id: int) -> dict | None:
    if type(printful_product_id) is not int:
        return None
    template = await db.shop_print_templates.find_one({"printful_product_id": printful_product_id}, {"_id": 0})
    # Namen der Flächen beim Lesen deutsch (#2105) - auch für Vorlagen, die vor der Übersetzung gespeichert wurden.
    for entry in (template or {}).get("entries") or []:
        if isinstance(entry, dict) and entry.get("placement"):
            entry["label"] = placement_label(entry["placement"], entry.get("display_name"))
    return template


async def refresh(db, printful_product_id: int, *, provider: FulfillmentProvider, actor_id: str,
                  reason: Any = None) -> dict:
    """Druckvorgaben und Vorlagenbilder neu von Printful holen und speichern. Weichen die Maße von der gespeicherten
    Vorlage ab, steht das in ``changes`` (und im Protokoll) - erzeugte Druckdateien gelten dann nicht mehr. Scheitert
    Printful, bleibt der letzte Stand mit Datum; ``ok`` sagt, ob es geklappt hat."""
    reason = clean_reason(reason, required=False)
    product_id = CatalogProductId(printful_product_id)
    current = await get(db, printful_product_id)
    now = now_utc().isoformat()
    read_skipped: list[str] = []
    templates_failed = False
    try:
        areas = await provider.print_areas(product_id)
        try:
            templates = await provider.mockup_templates(product_id)
        except FulfillmentTransient:
            raise
        except FulfillmentError as exc:
            # Ohne Vorlagenbilder bleiben die Druckflächen wählbar - nur die Vorschau ist ohne Bild (#2091).
            logger.warning("[shop-print-templates] mockup-templates failed: %s", exc.reason)
            templates, templates_failed = (), True
            kept = bool((current or {}).get("previews"))
            read_skipped.append(f"Vorlagenbilder nicht abrufbar ({exc.text}) - "
                                + ("die bisherigen bleiben." if kept else "Vorschau ohne Bild."))
    except FulfillmentError as exc:
        logger.warning("[shop-print-templates] refresh failed: %s", exc.reason)
        # Bei „keine brauchbare Zeile“ sagt der Zusatz, woran es lag (nur Feld und erwarteter Typ, keine Werte).
        detail = exc.text + (f". {exc.provider_detail}" if exc.reason == "no_usable_rows" and exc.provider_detail else "")
        await db.shop_print_templates.update_one(
            {"printful_product_id": printful_product_id},
            {"$set": {"printful_product_id": printful_product_id, "last_error": {"at": now, "detail": detail}}},
            upsert=True)
        return {"ok": False, "changed": False, "changes": [], "detail": detail, "template": await get(db, printful_product_id)}
    read_skipped[:0] = [*getattr(areas, "skipped", ()), *getattr(templates, "skipped", ())]
    old_entries = (current or {}).get("entries") or []
    if getattr(areas, "unreadable", 0):
        # Eine Zeile ohne lesbare Platzierung oder Technik lässt sich keinem Paar zuordnen - sie könnte die Gruppe
        # irgendeiner Fläche sein. Dann keine neuen Maße übernehmen; der gespeicherte Stand bleibt (#2091, Review).
        detail = ("Printful liefert Druckvorgaben ohne lesbare Platzierung oder Technik - neue Maße nicht übernommen"
                  + (", der letzte Stand bleibt." if old_entries else "."))
        await db.shop_print_templates.update_one(
            {"printful_product_id": printful_product_id},
            {"$set": {"printful_product_id": printful_product_id, "last_error": {"at": now, "detail": detail},
                      "skipped": read_skipped}},
            upsert=True)
        return {"ok": False, "changed": False, "changes": [], "detail": detail, "template": await get(db, printful_product_id)}
    entries, previews, skipped = build(areas, templates)
    # Zu große Flächen (``MAX_FILE_PIXELS``): die Zeile ist gültig, Printful hat die Fläche wirklich so groß gemacht. Das
    # ganze Paar fällt weg (sonst fiele eine Gruppe auf „all“) und wird nie aus dem alten Stand übernommen - die
    # Druckdateien liefen sonst dauerhaft in der falschen Größe. „Entfällt“, Protokoll und Sperre greifen (#2091, Review).
    oversize = {(area.placement, area.technique) for area in areas if area.width_px * area.height_px > MAX_FILE_PIXELS}
    entries = [row for row in entries if (row["placement"], row["technique"]) not in oversize]
    incomplete = set(getattr(areas, "incomplete", ())) - oversize
    entries, notes = merge_incomplete(entries, old_entries, incomplete)
    if oversize:
        notes.append("Zu groß für eine Druckdatei, ganze Fläche nicht übernommen: "
                     + ", ".join(_pair_label(pair) for pair in sorted(oversize)) + ".")
    if templates_failed and (current or {}).get("previews"):
        # Ein dauerhafter Fehler bei den Vorlagenbildern (404, 401, 403) löscht keinen guten Stand (#2091, Review).
        previews = current["previews"]
    entries = sorted((link_previews(row, previews) for row in entries),
                     key=lambda row: (row["technique"], row["placement"], row["group"]))
    skipped = skipped + read_skipped + notes
    if not entries:
        detail = "Printful liefert für dieses Produkt keine Druckvorgaben (mockup-styles)." + (
            " " + " ".join(skipped) if skipped else "")
        await db.shop_print_templates.update_one(
            {"printful_product_id": printful_product_id},
            {"$set": {"printful_product_id": printful_product_id, "last_error": {"at": now, "detail": detail}}},
            upsert=True)
        return {"ok": False, "changed": False, "changes": [], "detail": detail, "template": await get(db, printful_product_id)}
    new_hash = spec_hash(entries)
    changes = diff(current.get("entries") or [], entries) if current and current.get("entries") else []
    carried = carried_state(carried_pairs(entries, incomplete), (current or {}).get("carried"), now)
    update: dict = {"printful_product_id": printful_product_id, "entries": entries, "previews": previews,
                    "hash": new_hash, "checked_at": now, "last_error": None, "skipped": skipped, "carried": carried}
    if not current or current.get("hash") != new_hash:
        update.update(fetched_at=now, changed_at=now if current and current.get("hash") else None,
                      changes=changes, previous_hash=(current or {}).get("hash"))
    await db.shop_print_templates.update_one({"printful_product_id": printful_product_id}, {"$set": update},
                                             upsert=True)
    if changes:
        await record_admin_action(db, "shop.print_template.change", actor_id=actor_id,
                                  target_id=str(printful_product_id), reason=reason,
                                  data={"changes": changes, "before_hash": current.get("hash"),
                                        "after_hash": new_hash})
    # Übernommene Paare sind kein glattes „ok“: der Abgleich meldet sie als Warnung (#2091, Review).
    return {"ok": True, "changed": bool(changes), "changes": changes, "detail": None,
            "warning": carried_warning(carried), "template": await get(db, printful_product_id)}


# Vorgabe, wenn weder das Produkt noch Printful eine Technik nennt (#2091): Direktdruck vor Transfer vor Stickerei - wie
# ``frontend/src/lib/shopTechniques.js`` (PREFERRED). Bisher galt die alphabetisch erste (``dtfilm``).
TECHNIQUE_PREFERENCE = ("dtg", "dtfilm", "dtf", "embroidery")


def entries_for(template: dict | None, technique: str | None) -> list[dict]:
    """Die Einträge für eine Technik (ohne Technik: die bevorzugte aus ``TECHNIQUE_PREFERENCE``, sonst die erste)."""
    entries = list((template or {}).get("entries") or [])
    if not entries:
        return []
    techniques = list(dict.fromkeys(row["technique"] for row in entries))
    chosen = technique if technique in techniques else next(
        (key for key in TECHNIQUE_PREFERENCE if key in techniques), techniques[0])
    return [row for row in entries if row["technique"] == chosen]


def placements_of(template: dict | None, technique: str | None) -> list[str]:
    return list(dict.fromkeys(row["placement"] for row in entries_for(template, technique)))


def groups_for(template: dict | None, technique: str | None, placement: str,
               variant_ids: Iterable[int] | None = None) -> list[tuple[dict, list[int] | None]]:
    """Die Flächen einer Platzierung mit den angebotenen Varianten, die darauf fallen - meist genau eine Gruppe
    (``all``). Gibt es Gruppen je Größe, bekommt jede ihre Varianten; der Rest fällt auf ``all``."""
    rows = [row for row in entries_for(template, technique) if row["placement"] == placement]
    if variant_ids is None:
        return [(row, row["variant_ids"]) for row in rows]
    wanted = set(variant_ids)
    out, claimed = [], set()
    for row in rows:
        if row["variant_ids"]:
            mine = sorted(wanted & set(row["variant_ids"]))
            if mine:
                out.append((row, mine))
                claimed.update(mine)
    rest = sorted(wanted - claimed)
    general = next((row for row in rows if not row["variant_ids"]), None)
    if general is not None and (rest or not out):
        out.append((general, rest or None))
    return out


def entry_for_variant(template: dict | None, technique: str | None, placement: str, variant_id: int | None) -> dict | None:
    rows = [row for row in entries_for(template, technique) if row["placement"] == placement]
    if variant_id is not None:
        own = next((row for row in rows if row["variant_ids"] and variant_id in row["variant_ids"]), None)
        if own:
            return own
    return next((row for row in rows if not row["variant_ids"]), None)


def preview_for(template: dict | None, entry: dict) -> dict | None:
    previews = (template or {}).get("previews") or []
    for index in entry.get("preview_indexes") or []:
        if 0 <= index < len(previews):
            return previews[index]
    return None


def preview_for_color(template: dict | None, entry: dict, color_ids: Iterable[int]) -> tuple[dict | None, bool]:
    """Das Vorlagenbild für eine Shirtfarbe (#2105) und ob es **farbspezifisch** ist. ``color_ids`` sind alle
    Printful-Varianten dieser Farbe. Gewählt wird unter den Bildern der Fläche (eigentliche Vorlage zuerst) das erste,
    dessen ``variant_ids`` eine Variante der Farbe enthalten (bei gleicher Rolle das farbspezifische) - sonst das
    erste. Farbspezifisch heißt: das Bild gilt nur für Varianten dieser einen Farbe. Gilt es für mehrere Farben oder für
    keine, färbt die Website es ein (``tint``)."""
    previews = (template or {}).get("previews") or []
    wanted = set(color_ids or ())
    mine = [previews[index] for index in entry.get("preview_indexes") or [] if 0 <= index < len(previews)]
    if not mine:
        return None, False

    def specific(item: dict) -> bool:
        ids = set(item.get("variant_ids") or ())
        return bool(ids) and bool(wanted) and ids <= wanted

    chosen = min(mine, key=lambda item: (not set(item.get("variant_ids") or ()) & wanted, _role_rank(item),
                                         not specific(item), item["index"]))
    return chosen, specific(chosen)


# ---------------------------------------------------------------- Einfärben eines nicht farbspezifischen Vorlagenbilds

# Ändert sich das Verfahren, entstehen neue Dateien im Zwischenspeicher (der Name enthält die Fassung).
TINT_VERSION = 1
TINT_MAX_SIDE = 1200  # größer braucht die Vorschau nicht - das Bild wird vorher verkleinert
TINT_NEUTRAL = (236, 236, 236)  # ruhiger Hintergrund hinter einem durchsichtigen Ghost-Bild
TINT_MIN_SHARE = 0.05  # unter 5 % Kleidungsfläche (nur Hilfslinien): nicht einfärben
TINT_MAX_TOLERANCE = 24


def _connected(passable, seeds):
    """Alle Pixel von ``passable``, die mit einem Saatpixel zusammenhängen (4er-Nachbarschaft) - Flood-Fill."""
    import numpy as np

    try:
        import cv2
    except ImportError:  # pragma: no cover - im Container ist OpenCV da (requirements.txt)
        reached = seeds & passable
        while True:
            grown = reached.copy()
            grown[1:] |= reached[:-1]
            grown[:-1] |= reached[1:]
            grown[:, 1:] |= reached[:, :-1]
            grown[:, :-1] |= reached[:, 1:]
            grown &= passable
            if np.array_equal(grown, reached):
                return reached
            reached = grown
    _count, labels = cv2.connectedComponents(passable.astype(np.uint8), connectivity=4)
    hit = np.unique(labels[seeds & passable])
    return np.isin(labels, hit[hit != 0])


def _leaks(background, transparent, area: dict | None) -> bool:
    """Ist der Hintergrund in die Mitte des Druckbereichs geflossen? Dort liegt immer Kleidung (oder ein Loch)."""
    if not area:
        return False
    height, width = background.shape
    left, top = int(area["left"] + area["width"] / 4), int(area["top"] + area["height"] / 4)
    right, bottom = int(area["left"] + area["width"] * 3 / 4), int(area["top"] + area["height"] * 3 / 4)
    left, top, right, bottom = max(0, left), max(0, top), min(width, right), min(height, bottom)
    if right <= left or bottom <= top:
        return False
    solid = ~transparent[top:bottom, left:right]
    return bool(solid.sum()) and (background[top:bottom, left:right] & solid).sum() > solid.sum() / 2


def tint(img: Image.Image, rgb: tuple[int, int, int], *, area: dict | None = None) -> Image.Image:
    """Ein Vorlagenbild in der Shirtfarbe ``rgb`` (#2105) - für deckende Fotos eines hellen Shirts und für
    durchsichtige Ghost-PNGs:

    1. **Hintergrund finden:** was vom Bildrand her zusammenhängt. Ist der Rand überwiegend durchsichtig, ist der
       Hintergrund die durchsichtige Fläche; sonst die Farbe des Rands (Median) mit einer Toleranz aus dem Rauschen des
       Rands (höchstens 24). Fließt der Hintergrund in die Mitte des Druckbereichs (helles Shirt, Lücke in der Kontur),
       noch einmal mit halber Toleranz.
    2. **Kleidung einfärben:** Helligkeit je Pixel geteilt durch die mittlere Helligkeit der Kleidung ist die
       Schattierung - die Shirtfarbe wird damit multipliziert (Falten und Schatten bleiben, Schwarz bleibt schwarz),
       Glanzlichter heben nur wenig an. Ränder eines deckenden Fotos weich übergeblendet.
    3. **Hintergrund:** bei einem deckenden Foto unverändert. Bei einem Ghost-PNG bleibt die Durchsicht innen (ein Loch
       für den Druckbereich), außen kommt ein ruhiges Hellgrau dahinter - sonst verschwände ein schwarzes Shirt auf der
       schwarzen Fläche dahinter.

    Weniger als 5 % Kleidung (nur Hilfslinien): unverändert. Rein und deterministisch, ohne Datenbank."""
    import numpy as np
    from PIL import ImageFilter

    source = img.convert("RGBA")
    if max(source.size) > TINT_MAX_SIDE:
        factor = TINT_MAX_SIDE / max(source.size)
        source = source.resize((max(1, round(source.width * factor)), max(1, round(source.height * factor))),
                               Image.Resampling.LANCZOS)
        area = {key: value * factor for key, value in area.items()} if area else None
    pixels = np.asarray(source).astype(np.float64)
    colour, alpha = pixels[..., :3], pixels[..., 3]
    height, width = alpha.shape
    border = np.zeros((height, width), dtype=bool)
    border[0, :] = border[-1, :] = border[:, 0] = border[:, -1] = True
    transparent = alpha < 128
    ghost = transparent[border].mean() > 0.5
    if ghost:
        background = _connected(transparent, border)
    else:
        solid_border = border & ~transparent
        reference = np.median(colour[solid_border], axis=0)
        distance = np.abs(colour - reference).max(axis=2)
        tolerance = float(np.clip(np.percentile(distance[solid_border], 99) + 4, 4, TINT_MAX_TOLERANCE))
        while True:
            background = _connected(transparent | (distance <= tolerance), border)
            if tolerance <= 1 or not _leaks(background, transparent, area):
                break
            tolerance = max(1.0, tolerance / 2)
    garment = ~background & (alpha > 0)
    if garment.mean() < TINT_MIN_SHARE:
        return source.copy()
    luminance = (colour @ np.array([0.2126, 0.7152, 0.0722])) / 255
    body = garment & (alpha >= 128)
    reference_light = max(float(np.median(luminance[body])) if body.any() else 1.0, 0.05)
    shade = luminance / reference_light
    target = np.array(rgb, dtype=np.float64)
    tinted = (target * np.clip(shade, 0, 1)[..., None]
              + (255 - target) * (np.clip(shade - 1, 0, 0.5) * 0.3)[..., None])
    if ghost:
        weight = (alpha > 0).astype(np.float64)
    else:
        mask = Image.fromarray((garment * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(0.8))
        weight = np.asarray(mask).astype(np.float64) / 255
    out = colour * (1 - weight[..., None]) + tinted * weight[..., None]
    out_alpha = alpha.copy()
    if ghost:
        share = alpha[background][..., None] / 255
        out[background] = out[background] * share + np.array(TINT_NEUTRAL, dtype=np.float64) * (1 - share)
        out_alpha[background] = 255
    result = np.dstack([np.clip(np.rint(out), 0, 255), out_alpha]).astype(np.uint8)
    return Image.fromarray(result, "RGBA")


# ---------------------------------------------------------------- Vorlagenbilder über die Website (Proxy mit Cache)

# Nur diese Hosts liefern Vorlagenbilder von Printful - eine Adresse aus der gespeicherten Vorlage mit anderem Host wird
# nicht geholt. Kein Platzhalter, keine Unterdomäne „irgendwas.printful.com“.
IMAGE_HOSTS = frozenset({"files.cdn.printful.com", "printful-upload.s3-accelerate.amazonaws.com",
                         "static.cdn.printful.com", "www.printful.com"})
IMAGE_MAX_BYTES = 8 * 1024 * 1024
IMAGE_MAX_PIXELS = 30_000_000
IMAGE_TIMEOUT = 15.0
IMAGE_TRANSPORT: httpx.AsyncBaseTransport | None = None  # nur Tests
CACHE_FOLDER = "shop-templates"


class TemplateImageUnavailable(ShopError):
    """Das Vorlagenbild ist gerade nicht zu haben (Printful nicht erreichbar, falsche Antwort) - 502."""


def cache_dir() -> Path:
    return storage.UPLOAD_DIR / CACHE_FOLDER


def allowed_image_url(url: Any) -> bool:
    if not isinstance(url, str) or len(url) > 2000:
        return False
    try:
        parsed = httpx.URL(url)
    except (httpx.InvalidURL, TypeError, ValueError):
        return False
    return (parsed.scheme == "https" and parsed.host in IMAGE_HOSTS and parsed.port in (None, 443)
            and not parsed.userinfo)


async def _download(url: str) -> bytes:
    async with httpx.AsyncClient(timeout=IMAGE_TIMEOUT, follow_redirects=False, transport=IMAGE_TRANSPORT) as client:
        async with client.stream("GET", url, headers={"Accept": "image/png, image/jpeg"}) as response:
            if response.status_code != 200:
                raise TemplateImageUnavailable(f"Printful liefert das Vorlagenbild gerade nicht ({response.status_code}).")
            kind = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
            if kind not in ("image/png", "image/jpeg"):
                raise TemplateImageUnavailable("Das Vorlagenbild ist kein PNG oder JPG.")
            declared = response.headers.get("content-length")
            if declared and declared.isdigit() and int(declared) > IMAGE_MAX_BYTES:
                raise TemplateImageUnavailable("Das Vorlagenbild ist zu groß.")
            chunks, size = [], 0
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > IMAGE_MAX_BYTES:
                    raise TemplateImageUnavailable("Das Vorlagenbild ist zu groß.")
                chunks.append(chunk)
    return b"".join(chunks)


def _reencode(data: bytes) -> bytes:
    """Nur Pixel: neu als PNG, ohne Metadaten. Zu viele Pixel oder kein Bild: abgelehnt."""
    try:
        with Image.open(BytesIO(data)) as probe:
            if (probe.format or "").upper() not in ("PNG", "JPEG"):
                raise TemplateImageUnavailable("Das Vorlagenbild ist kein PNG oder JPG.")
            if probe.width * probe.height > IMAGE_MAX_PIXELS:
                raise TemplateImageUnavailable("Das Vorlagenbild hat zu viele Pixel.")
            probe.load()
            pixels = probe.convert("RGBA")
    except TemplateImageUnavailable:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError) as exc:
        raise TemplateImageUnavailable("Das Vorlagenbild ließ sich nicht lesen.") from exc
    clean = Image.new("RGBA", pixels.size)
    clean.paste(pixels)
    out = BytesIO()
    clean.save(out, format="PNG", compress_level=6)
    return out.getvalue()


async def allowed_tints(db, printful_product_id: int) -> set[str]:
    """Farbcodes, in denen ein Vorlagenbild eingefärbt werden darf: nur aus den gespeicherten Printful-Daten der
    Produkte mit diesem Printful-Produkt - nie eine beliebige Farbe aus der Anfrage."""
    codes: set[str] = set()
    async for product in db.shop_products.find({"printful.product_id": printful_product_id}, {"_id": 0, "printful": 1}):
        codes |= shop_colors.codes_of(product)
    return codes


def _write_cache(path: Path, payload: bytes) -> None:
    """In den Zwischenspeicher: je Schreibvorgang eine eigene Zwischendatei, dann umbenennen. Zwei gleiche Anfragen
    gleichzeitig schreiben denselben Inhalt - scheitert das Umbenennen, weil die Zieldatei schon da ist (Windows sperrt
    sie beim Lesen), gilt das als Erfolg. Die Zwischendatei bleibt nie liegen."""
    storage.ensure_directory(cache_dir())
    temporary = path.with_name(f"{path.stem}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_bytes(payload)
        try:
            temporary.replace(path)
        except OSError:
            if not path.is_file():
                raise
    finally:
        temporary.unlink(missing_ok=True)


def _tinted_png(data: bytes, code: str, area: dict | None) -> bytes:
    with Image.open(BytesIO(data)) as img:
        img.load()
        result = tint(img, (int(code[0:2], 16), int(code[2:4], 16), int(code[4:6], 16)), area=area)
    out = BytesIO()
    result.save(out, format="PNG", compress_level=6)
    return out.getvalue()


async def template_image(db, printful_product_id: int, index: int, *, layer: str = "image",
                         tint: str | None = None) -> bytes:
    """Das Vorlagenbild Nummer ``index`` einer gespeicherten Vorlage als PNG - aus dem Zwischenspeicher oder einmal
    von Printful geholt. Nur Adressen aus der Vorlage, nur ``IMAGE_HOSTS``; sonst ``LookupError`` (404).

    Mit ``tint`` (``rrggbb``) eingefärbt (#2105) - nur in einem Farbcode aus den gespeicherten Printful-Daten
    (``allowed_tints``), zwischengespeichert je Bild und Farbe (Name aus der Prüfsumme)."""
    code = None
    if tint is not None:
        code = shop_colors.hex_of(tint)
        if code is None or len(str(tint).lstrip("#")) != 6 or code not in await allowed_tints(db, printful_product_id):
            raise LookupError("Diese Farbe gibt es bei diesem Produkt nicht.")
    data = await _template_image(db, printful_product_id, index, layer=layer)
    if code is None:
        return data
    preview = ((await get(db, printful_product_id)) or {})["previews"][index]
    url = preview.get("image_url" if layer == "image" else "background_url")
    path = cache_dir() / (hashlib.sha256(f"tint-v{TINT_VERSION}|{url}|{code}".encode()).hexdigest() + ".png")
    if path.is_file():
        return path.read_bytes()
    payload = await asyncio.to_thread(_tinted_png, data, code, preview.get("area"))
    _write_cache(path, payload)
    return payload


async def _template_image(db, printful_product_id: int, index: int, *, layer: str = "image") -> bytes:
    template = await get(db, printful_product_id)
    previews = (template or {}).get("previews") or []
    if type(index) is not int or not 0 <= index < len(previews) or layer not in ("image", "background"):
        raise LookupError("Dieses Vorlagenbild gibt es nicht.")
    url = previews[index].get("image_url" if layer == "image" else "background_url")
    if not allowed_image_url(url):
        raise LookupError("Dieses Vorlagenbild gibt es nicht.")
    name = hashlib.sha256(url.encode()).hexdigest() + ".png"
    path = cache_dir() / name
    if path.is_file():
        return path.read_bytes()
    try:
        data = await _download(url)
    except httpx.HTTPError as exc:
        raise TemplateImageUnavailable("Printful ist gerade nicht erreichbar.") from exc
    payload = _reencode(data)
    _write_cache(path, payload)
    return payload


async def template_image_rgba(db, template: dict, preview: dict, *, layer: str = "image",
                              tint: str | None = None) -> Image.Image | None:
    """Für die Vorschau: das Vorlagenbild als Pillow-Bild (mit ``tint`` eingefärbt) - ``None``, wenn es gerade nicht
    zu haben ist."""
    try:
        data = await template_image(db, template["printful_product_id"], preview["index"], layer=layer, tint=tint)
    except (LookupError, ShopError):
        return None
    with Image.open(BytesIO(data)) as img:
        img.load()
        return img.convert("RGBA")


# ---------------------------------------------------------------- Positions-Vorgaben (einstellbar)

PRESET_KINDS = {"motif": "Motiv", "text": "Gamertag, Vereinsnummer oder fester Text"}
ANCHORS = {"top": "oben", "middle": "mittig", "bottom": "unten"}
FOLLOWS = {"opposite": "gespiegelt zum ersten Motiv, senkrecht auf dessen Mitte", "below": "unter dem ersten Motiv",
           # #2142: unter der Ebene davor, gemessen vom sichtbaren Rand (Grundlinie bzw. Großbuchstaben) - etwa die
           # Rückennummer unter dem Namen.
           "stack": "unter der Ebene davor (Abstand in cm)"}
ALL_FAMILIES = list(FAMILIES)
DEFAULT_PRESETS: list[dict] = [
    {"key": "chest_right", "label": "Brust rechts (vom Träger aus)", "kind": "motif", "families": ["front"],
     "hint": "Vom Träger aus rechts - von vorne gesehen links. Hier sitzt der Löwe.",
     "center_x": 0.27, "anchor": "top", "top_cm": 5.0, "width_cm": 8.9},
    {"key": "chest_left", "label": "Brust links (vom Träger aus)", "kind": "motif", "families": ["front"],
     "hint": "Vom Träger aus links - von vorne gesehen rechts.",
     "center_x": 0.73, "anchor": "top", "top_cm": 5.0, "width_cm": 8.9},
    {"key": "front_center", "label": "Vorne mittig", "kind": "motif", "families": ["front"],
     "hint": "Mittig auf Brusthöhe.", "center_x": 0.5, "anchor": "top", "top_cm": 7.5, "width_cm": 20.0},
    {"key": "front_large", "label": "Vorne groß", "kind": "motif", "families": ["front"],
     "hint": "Über die ganze Breite der Vorderseite.", "center_x": 0.5, "anchor": "top", "top_cm": 2.5, "width_cm": 28.0},
    {"key": "back_large", "label": "Rücken groß", "kind": "motif", "families": ["back"],
     "hint": "Über die ganze Breite des Rückens.", "center_x": 0.5, "anchor": "top", "top_cm": 5.0, "width_cm": 28.0},
    {"key": "back_top", "label": "Rücken oben", "kind": "motif", "families": ["back"],
     "hint": "Zwischen den Schulterblättern.", "center_x": 0.5, "anchor": "top", "top_cm": 2.5, "width_cm": 12.0},
    {"key": "neck", "label": "Nacken", "kind": "motif", "families": ["back"],
     "hint": "Klein, direkt unter dem Kragen.", "center_x": 0.5, "anchor": "top", "top_cm": 0.0, "width_cm": 7.0},
    {"key": "sleeve", "label": "Ärmel", "kind": "motif", "families": ["sleeve"],
     "hint": "Mittig auf dem Ärmel.", "center_x": 0.5, "anchor": "middle", "top_cm": 0.0, "width_cm": 7.5},
    {"key": "label", "label": "Etikett", "kind": "motif", "families": ["label"],
     "hint": "Mittig im Etikett.", "center_x": 0.5, "anchor": "middle", "top_cm": 0.0, "width_cm": 6.0},
    {"key": "cap_front", "label": "Kappe vorne", "kind": "motif", "families": ["front"],
     "hint": "Mittig auf der Kappe - die Größe begrenzt die Fläche.", "center_x": 0.5, "anchor": "middle",
     "top_cm": 0.0, "width_cm": 10.0},
    {"key": "mug_wrap", "label": "Tasse umlaufend", "kind": "motif", "families": ["other"],
     "hint": "Über die ganze Druckfläche der Tasse.", "center_x": 0.5, "anchor": "middle", "top_cm": 0.0,
     "width_cm": 200.0},
    {"key": "mug_side", "label": "Tasse einseitig", "kind": "motif", "families": ["other"],
     "hint": "Auf einer Seite der Tasse.", "center_x": 0.25, "anchor": "middle", "top_cm": 0.0, "width_cm": 8.0},
    {"key": "towel_center", "label": "Tuch mittig", "kind": "motif", "families": ["other"],
     "hint": "Mittig auf dem Tuch.", "center_x": 0.5, "anchor": "middle", "top_cm": 0.0, "width_cm": 40.0},
    {"key": "text_opposite", "label": "Brust gegenüber dem Motiv", "kind": "text", "families": ["front"],
     "hint": "Gespiegelt zum ersten Motiv, die senkrechte Mitte des Namens auf der Mitte des Motivs - etwa der Gamertag "
             "gegenüber dem Löwen.", "follow": "opposite", "center_x": 0.5, "anchor": "top", "top_cm": 0.0},
    {"key": "text_below", "label": "Unter dem Motiv", "kind": "text", "families": ALL_FAMILIES,
     "hint": "Mittig unter dem ersten Motiv.", "follow": "below", "gap_cm": 1.0, "center_x": 0.5, "anchor": "top",
     "top_cm": 0.0},
    {"key": "text_back_top", "label": "Rücken oben (Name)", "kind": "text", "families": ["back"],
     "hint": "Name oben am Rücken.", "center_x": 0.5, "anchor": "top", "top_cm": 3.0},
    {"key": "text_center", "label": "Mittig (Name)", "kind": "text", "families": ALL_FAMILIES,
     "hint": "Mittig in der Fläche.", "center_x": 0.5, "anchor": "middle", "top_cm": 0.0},
    # Trikot (#2142): Name oben, die große Nummer darunter, der Vereinsname unten - mittig, Abstände in cm.
    {"key": "jersey_back_name", "label": "Trikot Rücken: Name oben", "kind": "text", "families": ["back"],
     "hint": "Name oben am Rücken, mittig - Abstand vom oberen Rand der Fläche in cm.", "center_x": 0.5,
     "anchor": "top", "top_cm": 8.0},
    {"key": "jersey_back_number", "label": "Trikot Rücken: Nummer darunter", "kind": "text", "families": ["back"],
     "hint": "Mittig unter der Ebene davor (etwa dem Namen) - Abstand zwischen den Buchstaben und den Ziffern in cm.",
     "follow": "stack", "gap_cm": 2.0, "center_x": 0.5, "anchor": "top", "top_cm": 0.0},
    {"key": "jersey_back_club", "label": "Trikot Rücken: Vereinsname unten", "kind": "text", "families": ["back"],
     "hint": "Unten am Rücken, mittig - Abstand vom unteren Rand der Fläche in cm.", "center_x": 0.5,
     "anchor": "bottom", "top_cm": 8.0},
]
# Die Vorgaben vor #2142: wer die Liste schon gespeichert hat, bekommt neue Vorgaben dazu (``load_presets``) - eine
# danach bewusst entfernte bleibt weg (``known_defaults`` am Dokument).
LEGACY_DEFAULT_KEYS = ("chest_right", "chest_left", "front_center", "front_large", "back_large", "back_top", "neck",
                       "sleeve", "label", "cap_front", "mug_wrap", "mug_side", "towel_center", "text_opposite",
                       "text_below", "text_back_top", "text_center")

# Vorlagen mit mehreren Ebenen (#2142): ein Klick in Schritt 3 setzt alle Ebenen einer Fläche. Jede Ebene nennt eine
# Positions-Vorgabe (oben) und ihre Größe - beides einstellbar wie die Vorgaben selbst.
SET_KINDS = {"motif": "Motiv", "gamertag": "Gamertag", "member_number": "Vereinsnummer", "text": "Fester Text"}
SPORT_FONT = "saira-condensed-900"
# Größen fürs Allover-Trikot (83,8 × 114,3 cm): der breiteste erlaubte Name (16 × „W“) passt bis zur Mindesthöhe in
# 45 cm, eine vierstellige Nummer in 40 cm (``shop_products._widest_problem`` prüft das beim Speichern).
DEFAULT_SETS: list[dict] = [
    {"key": "jersey_back", "label": "Trikot Rücken", "families": ["back"],
     "hint": "Name oben, die große Nummer darunter, der Vereinsname unten - mittig, in der Sportschrift.",
     "layers": [
         {"kind": "gamertag", "preset": "jersey_back_name", "text_height_cm": 7.0, "min_text_height_cm": 2.4,
          "max_width_cm": 45.0, "font": SPORT_FONT},
         {"kind": "member_number", "preset": "jersey_back_number", "text_height_cm": 20.0, "min_text_height_cm": 10.0,
          "max_width_cm": 40.0, "font": SPORT_FONT},
         {"kind": "text", "preset": "jersey_back_club", "text": "THE LION SQUAD", "text_height_cm": 3.5,  # vereinsname: ok – Rückendruck, Länge passt zum Trikot
          "min_text_height_cm": 1.75, "max_width_cm": 45.0, "font": SPORT_FONT}]},
    {"key": "jersey_chest", "label": "Trikot Brust", "families": ["front"],
     "hint": "Logo links (von vorne gesehen), die kleine Nummer rechts auf derselben Höhe.",
     "layers": [
         {"kind": "motif", "preset": "chest_right", "width_cm": 8.9},
         {"kind": "member_number", "preset": "text_opposite", "text_height_cm": 6.0, "min_text_height_cm": 3.0,
          "max_width_cm": 12.0, "font": SPORT_FONT}]},
]
MAX_SETS = 20
MAX_SET_LAYERS = 6  # wie shop_print_files.MAX_LAYERS
DEFAULT_RULES: dict[str, Any] = {
    # Sicherheitsrand je Art der Fläche in cm: ein Motiv muss so weit vom Rand der Druckfläche bleiben (Allover-Trikot:
    # die Sicherheitslinie im Vorlagenbild). Vorgabe 0 - Printful druckt bei Shirts die ganze Fläche.
    "safe_margin_cm": {name: 0.0 for name in FAMILIES},
    # Auflösung eines Rastermotivs (PNG) bei der gewählten Größe, als Anteil der DPI der Vorlage: darunter abgelehnt,
    # darunter gewarnt. Vorgabe: unter 2/3 der Vorlage (100 DPI bei 150) abgelehnt, unter der Vorlage gewarnt.
    "min_dpi_ratio": 0.66,
    "warn_dpi_ratio": 1.0,
    # Kleinste Breite eines Motivs in cm (Regler im Admin).
    "min_width_cm": 1.0,
}
PRESET_KEY = re.compile(r"^[a-z][a-z0-9_]{1,39}$")
MAX_PRESETS = 40


def _float(value: Any, label: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or not low <= value <= high:
        raise ShopError(f"{label}: eine Zahl von {_number(low, 2)} bis {_number(high, 2)}.")
    return round(float(value), 3)


def _text(value: Any, label: str, limit: int, *, required: bool = True) -> str:
    text = " ".join(str(value or "").split())
    if required and not text:
        raise ShopError(f"{label} fehlt.")
    if len(text) > limit:
        raise ShopError(f"{label}: höchstens {limit} Zeichen.")
    return text


def clean_preset(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise ShopError("Vorgabe: als Objekt angeben.")
    known = {"key", "label", "hint", "kind", "families", "center_x", "anchor", "top_cm", "width_cm", "follow", "gap_cm"}
    unknown = sorted(set(raw) - known)
    if unknown:
        raise ShopError(f"Vorgabe: unbekannte Felder {', '.join(unknown)}.")
    key = str(raw.get("key") or "")
    if not PRESET_KEY.match(key):
        raise ShopError("Kennung einer Vorgabe: Kleinbuchstaben, Ziffern und _ (z. B. chest_left).")
    label = _text(raw.get("label"), "Bezeichnung", 60)
    kind = raw.get("kind")
    if kind not in PRESET_KINDS:
        raise ShopError(f"{label}: Art „Motiv“ oder „Gamertag/Nummer“.")
    families = raw.get("families")
    if not isinstance(families, list) or not families or set(families) - set(FAMILIES):
        raise ShopError(f"{label}: mindestens eine Art Fläche ({', '.join(FAMILIES)}).")
    anchor = raw.get("anchor", "top")
    if anchor not in ANCHORS:
        raise ShopError(f"{label}: Anker oben, mittig oder unten.")
    preset = {"key": key, "label": label, "hint": _text(raw.get("hint"), "Hinweis", 240, required=False),
              "kind": kind, "families": [name for name in FAMILIES if name in families],
              "center_x": _float(raw.get("center_x", 0.5), f"{label}: waagrechte Mitte", 0.0, 1.0),
              "anchor": anchor, "top_cm": _float(raw.get("top_cm", 0.0), f"{label}: Abstand oben (cm)", 0.0, 300.0)}
    if kind == "motif":
        preset["width_cm"] = _float(raw.get("width_cm"), f"{label}: Standardbreite (cm)", 0.5, 400.0)
    else:
        follow = raw.get("follow")
        if follow not in (None, *FOLLOWS):
            raise ShopError(f"{label}: Bezug „gegenüber“, „unter dem Motiv“, „unter der Ebene davor“ oder keiner.")
        preset["follow"] = follow
        if follow in ("below", "stack"):
            preset["gap_cm"] = _float(raw.get("gap_cm", 1.0), f"{label}: Abstand (cm)", 0.0, 50.0)
    return preset


def clean_rules(raw: Any) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    margins = raw.get("safe_margin_cm") if isinstance(raw.get("safe_margin_cm"), dict) else {}
    unknown = sorted(set(margins) - set(FAMILIES))
    if unknown:
        raise ShopError(f"Sicherheitsrand: unbekannte Fläche {', '.join(unknown)}.")
    rules = {
        "safe_margin_cm": {name: _float(margins.get(name, DEFAULT_RULES["safe_margin_cm"][name]),
                                        f"Sicherheitsrand {FAMILIES[name]} (cm)", 0.0, 10.0) for name in FAMILIES},
        "min_dpi_ratio": _float(raw.get("min_dpi_ratio", DEFAULT_RULES["min_dpi_ratio"]), "Mindest-Auflösung", 0.3, 1.0),
        "warn_dpi_ratio": _float(raw.get("warn_dpi_ratio", DEFAULT_RULES["warn_dpi_ratio"]), "Warnschwelle", 0.3, 2.0),
        "min_width_cm": _float(raw.get("min_width_cm", DEFAULT_RULES["min_width_cm"]), "Kleinste Breite (cm)", 0.5, 20.0),
    }
    if rules["warn_dpi_ratio"] < rules["min_dpi_ratio"]:
        raise ShopError("Die Warnschwelle darf nicht unter der Mindest-Auflösung liegen.")
    return rules


def clean_presets(raw: Any) -> list[dict]:
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_PRESETS:
        raise ShopError(f"1 bis {MAX_PRESETS} Vorgaben.")
    presets = [clean_preset(item) for item in raw]
    keys = [item["key"] for item in presets]
    if len(set(keys)) != len(keys):
        raise ShopError("Jede Kennung einer Vorgabe nur einmal.")
    return presets


def _set_number(value: Any, label: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or not low <= value <= high:
        raise ShopError(f"{label}: eine Zahl von {_number(low, 2)} bis {_number(high, 2)} cm.")
    return round(float(value), 2)


def clean_set(raw: Any, presets: Sequence[dict]) -> dict:
    """Eine Vorlage mit mehreren Ebenen (#2142) - falsche Typen (etwa eine Liste statt einer Kennung) sind ein Fehler
    der Eingabe (400), nie ein Absturz."""
    try:
        return _clean_set(raw, presets)
    except ShopError:
        raise
    except (TypeError, ValueError, AttributeError) as exc:
        raise ShopError("Vorlage: ungültige Angaben - Kennung, Bezeichnung, Flächen und Ebenen als Text, Liste bzw. "
                        "Zahl.") from exc


def _clean_set(raw: Any, presets: Sequence[dict]) -> dict:
    """Eine Vorlage mit mehreren Ebenen (#2142) - jede Ebene mit Art, Positions-Vorgabe (passend zur Art und zur
    Fläche) und, wenn gewünscht, Größe, Schrift, Kontur und festem Text."""
    from services import shop_gamertag

    if not isinstance(raw, dict):
        raise ShopError("Vorlage: als Objekt angeben.")
    unknown = sorted(set(raw) - {"key", "label", "hint", "families", "layers"})
    if unknown:
        raise ShopError(f"Vorlage: unbekannte Felder {', '.join(unknown)}.")
    key = str(raw.get("key") or "")
    if not PRESET_KEY.match(key):
        raise ShopError("Kennung einer Vorlage: Kleinbuchstaben, Ziffern und _ (z. B. jersey_back).")
    label = _text(raw.get("label"), "Bezeichnung", 60)
    families = raw.get("families")
    if not isinstance(families, list) or not families or set(families) - set(FAMILIES):
        raise ShopError(f"{label}: mindestens eine Art Fläche ({', '.join(FAMILIES)}).")
    layers = raw.get("layers")
    if not isinstance(layers, list) or not 1 <= len(layers) <= MAX_SET_LAYERS:
        raise ShopError(f"{label}: 1 bis {MAX_SET_LAYERS} Ebenen.")
    by_key = {item["key"]: item for item in presets}
    rules = shop_gamertag.default_rules()
    clean_layers = []
    for layer in layers:
        known = {"kind", "preset", "width_cm", "text", *shop_gamertag.LAYER_SIZE_FIELDS, "font", "outline_cm"}
        if not isinstance(layer, dict) or set(layer) - known:
            raise ShopError(f"{label}: Ebene mit Art, Vorgabe, Größe, Schrift, Kontur und Text.")
        kind = layer.get("kind")
        if kind not in SET_KINDS:
            raise ShopError(f"{label}: Art der Ebene Motiv, Gamertag, Vereinsnummer oder fester Text.")
        preset = by_key.get(layer.get("preset"))
        if preset is None or preset["kind"] != ("motif" if kind == "motif" else "text"):
            raise ShopError(f"{label}: die Vorgabe „{layer.get('preset')}“ gibt es nicht (für {SET_KINDS[kind]}).")
        if not set(families) <= set(preset["families"]):
            raise ShopError(f"{label}: „{preset['label']}“ passt nicht zu allen Flächen der Vorlage.")
        item: dict = {"kind": kind, "preset": preset["key"]}
        if kind == "motif":
            if set(layer) - {"kind", "preset", "width_cm"}:
                raise ShopError(f"{label}: ein Motiv hat nur Vorgabe und Breite.")
            if layer.get("width_cm") is not None:
                item["width_cm"] = _set_number(layer["width_cm"], f"{label}: Breite", 0.5, 400.0)
        else:
            item.update(shop_gamertag.clean_layer_sizes(layer))
            item.update(shop_gamertag.clean_layer_style(layer, rules))
            if kind == "text":
                item["text"] = shop_gamertag.clean_fixed_text(layer.get("text"), rules)
            elif layer.get("text") is not None:
                raise ShopError(f"{label}: einen festen Text gibt es nur für die Art „Fester Text“.")
        clean_layers.append(item)
    return {"key": key, "label": label, "hint": _text(raw.get("hint"), "Hinweis", 240, required=False),
            "families": [name for name in FAMILIES if name in families], "layers": clean_layers}


def clean_sets(raw: Any, presets: Sequence[dict]) -> list[dict]:
    if not isinstance(raw, list) or len(raw) > MAX_SETS:
        raise ShopError(f"Höchstens {MAX_SETS} Vorlagen.")
    sets = [clean_set(item, presets) for item in raw]
    keys = [item["key"] for item in sets]
    if len(set(keys)) != len(keys):
        raise ShopError("Jede Kennung einer Vorlage nur einmal.")
    return sets


def _with_new_defaults(presets: list[dict], known: Any) -> list[dict]:
    """Neue Vorgaben aus einer späteren Fassung kommen zu einer gespeicherten Liste dazu - außer, sie war schon bekannt
    und wurde bewusst entfernt."""
    known = set(known) if isinstance(known, list) else set(LEGACY_DEFAULT_KEYS)
    have = {item["key"] for item in presets}
    extra = [item for item in clean_presets(DEFAULT_PRESETS) if item["key"] not in known | have]
    return presets + extra[:max(0, MAX_PRESETS - len(presets))]


def _with_new_sets(raw: Any, known: Any) -> list:
    """Neue Vorlagen aus einer späteren Fassung kommen zu einer gespeicherten Liste dazu - außer, sie war schon bekannt
    und wurde bewusst entfernt (``known_default_sets`` am Dokument)."""
    stored = list(raw) if isinstance(raw, list) else []
    have = {item.get("key") for item in stored if isinstance(item, dict)}
    known = set(known) if isinstance(known, list) else set(have)
    return stored + [item for item in DEFAULT_SETS if item["key"] not in known | have]


def _usable_sets(raw: Any, presets: Sequence[dict]) -> list[dict]:
    """Die Vorlagen, die zu den Vorgaben passen - eine, deren Vorgabe entfernt wurde, fällt still weg (laut im Log)."""
    out = []
    for item in raw if isinstance(raw, list) else []:
        try:
            out.append(clean_set(item, presets))
        except ShopError:
            logger.warning("[shop-print-templates] stored set skipped - preset missing or invalid")
    return out


async def load_presets(db) -> dict:
    """Die geltenden Vorgaben, Vorlagen und Regeln - gespeichert oder Vorgabe. Unsinn in der Datenbank gilt als
    Vorgabe."""
    doc = await db.settings.find_one({"id": SETTINGS_ID}, {"_id": 0}) or {}
    try:
        presets = (_with_new_defaults(clean_presets(doc["presets"]), doc.get("known_defaults")) if doc.get("presets")
                   else clean_presets(DEFAULT_PRESETS))
        rules = clean_rules(doc.get("rules") or {})
    except ShopError:
        logger.warning("[shop-print-templates] stored presets invalid - defaults apply")
        presets, rules = clean_presets(DEFAULT_PRESETS), clean_rules({})
    raw_sets = (_with_new_sets(doc["sets"], doc.get("known_default_sets")) if isinstance(doc.get("sets"), list)
                else DEFAULT_SETS)
    sets = _usable_sets(raw_sets, presets)
    return {"presets": presets, "rules": rules, "sets": sets, "updated_at": doc.get("updated_at"),
            "is_default": not doc.get("presets")}


async def save_presets(db, *, presets: Any = None, rules: Any = None, sets: Any = None, actor_id: str,
                       reason: Any) -> dict:
    """Vorgaben, Vorlagen bzw. Regeln ändern (Grund optional), vorher/nachher im Protokoll ``shop.print.presets``. Eine
    Vorgabe, die ein Produkt benutzt, bleibt dort gültig, solange es ihre Kennung gibt - entfernte Kennungen meldet die
    Prüfung des Produkts. Eine Vorlage muss auf bestehende Vorgaben zeigen."""
    reason = clean_reason(reason, required=False)
    current = await load_presets(db)
    after_presets = clean_presets(presets) if presets is not None else current["presets"]
    after_rules = clean_rules({**current["rules"], **rules}) if isinstance(rules, dict) else current["rules"]
    after_sets = clean_sets(sets, after_presets) if sets is not None else _usable_sets(current["sets"], after_presets)
    if after_presets == current["presets"] and after_rules == current["rules"] and after_sets == current["sets"]:
        return current
    await db.settings.update_one(
        {"id": SETTINGS_ID},
        {"$set": {"id": SETTINGS_ID, "presets": after_presets, "rules": after_rules, "sets": after_sets,
                  "known_defaults": [item["key"] for item in DEFAULT_PRESETS],
                  "known_default_sets": [item["key"] for item in DEFAULT_SETS],
                  "updated_at": now_utc().isoformat(), "updated_by": actor_id}}, upsert=True)
    before_keys = {item["key"]: item for item in current["presets"]}
    after_keys = {item["key"]: item for item in after_presets}
    data = {
        "added": sorted(set(after_keys) - set(before_keys)), "removed": sorted(set(before_keys) - set(after_keys)),
        "changed": sorted(key for key in set(before_keys) & set(after_keys) if before_keys[key] != after_keys[key]),
        "rules_before": current["rules"] if after_rules != current["rules"] else None,
        "rules_after": after_rules if after_rules != current["rules"] else None}
    if after_sets != current["sets"]:
        data["sets"] = {"before": [item["key"] for item in current["sets"]],
                        "after": [item["key"] for item in after_sets]}
    await record_admin_action(db, "shop.print.presets", actor_id=actor_id, target_id=SETTINGS_ID, reason=reason,
                              data=data)
    return await load_presets(db)


def presets_for(presets: Sequence[dict], placement_family: str, kind: str | None = None) -> list[dict]:
    return [item for item in presets if placement_family in item["families"] and (kind is None or item["kind"] == kind)]


PERSONAL_KINDS = {"gamertag": ("gamertag", "both"), "member_number": ("member_number", "both")}


def set_layers(item: dict, *, personalization: str, motif_key: str | None = None) -> tuple[list[dict], list[str]]:
    """Die Ebenen einer Vorlage (#2142) für ein Produkt: Gamertag bzw. Vereinsnummer nur mit passender
    Personalisierung (sonst ein Satz, was fehlt), Motive mit ``motif_key`` (sonst leer - die Auswahl kommt in Schritt
    3). Versatz 0; Größe, Schrift, Kontur und Text aus der Vorlage."""
    layers, skipped = [], []
    for layer in item["layers"]:
        kind = layer["kind"]
        if kind in PERSONAL_KINDS and personalization not in PERSONAL_KINDS[kind]:
            skipped.append(f"{SET_KINDS[kind]} ausgelassen - braucht die Personalisierung „{SET_KINDS[kind]}“.")
            continue
        out = {**layer, "offset_x_cm": 0.0, "offset_y_cm": 0.0}
        if kind == "motif":
            out["motif"] = {"key": motif_key or "", "by_color": {}}
        layers.append(out)
    return layers, skipped


# ---------------------------------------------------------------- Umrechnen auf eine Fläche

@dataclass(frozen=True)
class Box:
    """Ein Rahmen in Pixeln der Druckdatei (von links oben, von vorne gesehen)."""
    left: float
    top: float
    width: float
    height: float

    @property
    def right(self) -> float:
        return self.left + self.width

    @property
    def bottom(self) -> float:
        return self.top + self.height

    def rounded(self) -> tuple[int, int, int, int]:
        """Ganze Pixel - links und oben gerundet, Breite und Höhe aus den gerundeten Kanten (keine Lücke, kein Pixel
        zu viel)."""
        left, top = int(round(self.left)), int(round(self.top))
        return left, top, max(1, int(round(self.right)) - left), max(1, int(round(self.bottom)) - top)

    def as_dict(self, dpi: int) -> dict:
        left, top, width, height = self.rounded()
        return {"left_px": left, "top_px": top, "width_px": width, "height_px": height,
                "left_cm": round(px_to_cm(left, dpi), 2), "top_cm": round(px_to_cm(top, dpi), 2),
                "width_cm": round(px_to_cm(width, dpi), 2), "height_cm": round(px_to_cm(height, dpi), 2)}


def margin_px(entry: dict, rules: dict) -> float:
    return cm_to_px(float((rules.get("safe_margin_cm") or {}).get(entry["family"], 0.0)), entry["dpi"])


def max_width_cm(entry: dict, aspect: float, rules: dict) -> float:
    """Die größte Breite eines Motivs mit Seitenverhältnis ``aspect`` (Höhe/Breite) in dieser Fläche."""
    margin = margin_px(entry, rules)
    inner_w = entry["width_px"] - 2 * margin
    inner_h = entry["height_px"] - 2 * margin
    width = min(inner_w, inner_h / aspect if aspect > 0 else inner_w)
    return math.floor(px_to_cm(max(width, 0.0), entry["dpi"]) * 10) / 10


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(value, high)) if high >= low else low


def _anchored(entry: dict, preset: dict, width: float, height: float, margin: float) -> Box:
    area_w, area_h = entry["width_px"], entry["height_px"]
    left = preset["center_x"] * area_w - width / 2
    if preset["anchor"] == "middle":
        top = (area_h - height) / 2
    elif preset["anchor"] == "bottom":
        top = area_h - height - cm_to_px(preset["top_cm"], entry["dpi"])
    else:
        top = cm_to_px(preset["top_cm"], entry["dpi"])
    # Die Vorgabe ist eine Empfehlung: in der Fläche gehalten (innerhalb des Sicherheitsrands).
    return Box(_clamp(left, margin, area_w - margin - width), _clamp(top, margin, area_h - margin - height),
               width, height)


def place_motif(entry: dict, preset: dict, *, width_cm: float, aspect: float, offset_x_cm: float = 0.0,
                offset_y_cm: float = 0.0, rules: dict | None = None) -> Box:
    """Rahmen eines Motivs: Vorgabe auf die Fläche umgerechnet, Breite in cm, Höhe aus dem Seitenverhältnis, dann die
    Feinjustierung (Versatz in cm). Prüfen, ob es passt, tut ``problems``."""
    rules = rules or DEFAULT_RULES
    dpi = entry["dpi"]
    width = cm_to_px(width_cm, dpi)
    height = width * aspect
    box = _anchored(entry, preset, width, height, margin_px(entry, rules))
    return Box(box.left + cm_to_px(offset_x_cm, dpi), box.top + cm_to_px(offset_y_cm, dpi), width, height)


def place_text(entry: dict, preset: dict, *, width_px: float, height_px: float, follow: Box | None,
               offset_x_cm: float = 0.0, offset_y_cm: float = 0.0, rules: dict | None = None,
               above: tuple[float, float] | None = None, band_top: float = 0.0) -> Box:
    """Rahmen eines Namens (Gamertag, Vereinsnummer, fester Text): die Leinwand der Gamertag-Datei hat für jeden Namen
    dieselbe Größe, ihre senkrechte Mitte ist der Anker (``shop_gamertag.canvas``). „Gegenüber“ spiegelt die Mitte des
    ersten Motivs an der Mitte der Fläche und legt den Anker auf dessen senkrechte Mitte; „unter dem Motiv“ setzt den
    Namen mittig darunter. „Unter der Ebene davor“ (#2142) setzt den sichtbaren oberen Rand (``band_top`` Pixel unter
    dem Rand der Leinwand) ``gap_cm`` unter den sichtbaren unteren Rand der Ebene davor (``above``: deren waagrechte
    Mitte und unterer Rand)."""
    rules = rules or DEFAULT_RULES
    dpi = entry["dpi"]
    if preset.get("follow") == "stack":
        if above is None:
            raise ShopError(f"„{preset['label']}“ braucht eine Ebene davor auf derselben Fläche.")
        center_x, bottom = above
        box = Box(center_x - width_px / 2, bottom + cm_to_px(preset.get("gap_cm", 1.0), dpi) - band_top, width_px,
                  height_px)
        return Box(box.left + cm_to_px(offset_x_cm, dpi), box.top + cm_to_px(offset_y_cm, dpi), width_px, height_px)
    if preset.get("follow") and follow is None:
        raise ShopError(f"„{preset['label']}“ braucht ein Motiv auf derselben Fläche.")
    if preset.get("follow") == "opposite":
        center_x = entry["width_px"] - (follow.left + follow.width / 2)
        center_y = follow.top + follow.height / 2
        box = Box(center_x - width_px / 2, center_y - height_px / 2, width_px, height_px)
    elif preset.get("follow") == "below":
        center_x = follow.left + follow.width / 2
        box = Box(center_x - width_px / 2, follow.bottom + cm_to_px(preset.get("gap_cm", 1.0), dpi), width_px,
                  height_px)
    else:
        box = _anchored(entry, preset, width_px, height_px, margin_px(entry, rules))
    return Box(box.left + cm_to_px(offset_x_cm, dpi), box.top + cm_to_px(offset_y_cm, dpi), width_px, height_px)


def problems(entry: dict, box: Box, label: str, rules: dict | None = None) -> list[str]:
    """Liegt der Rahmen ganz in der Fläche (innerhalb des Sicherheitsrands)? Sonst Sätze mit px, cm und Zoll."""
    rules = rules or DEFAULT_RULES
    dpi = entry["dpi"]
    margin = margin_px(entry, rules)
    area = f"{entry['label']} ({measure(entry['width_px'], dpi)} × {measure(entry['height_px'], dpi)})"
    out = []
    tolerance = 0.5  # ein halbes Pixel: Rundung, kein Überstand
    if box.width < 1 or box.height < 1:
        out.append(f"{label} ist kleiner als ein Pixel.")
    if box.left < margin - tolerance:
        out.append(f"{label} ragt links um {measure(margin - box.left, dpi)} aus der Fläche {area}.")
    if box.top < margin - tolerance:
        out.append(f"{label} ragt oben um {measure(margin - box.top, dpi)} aus der Fläche {area}.")
    if box.right > entry["width_px"] - margin + tolerance:
        out.append(f"{label} ragt rechts um {measure(box.right - (entry['width_px'] - margin), dpi)} aus der Fläche "
                   f"{area}.")
    if box.bottom > entry["height_px"] - margin + tolerance:
        out.append(f"{label} ragt unten um {measure(box.bottom - (entry['height_px'] - margin), dpi)} aus der Fläche "
                   f"{area}.")
    if margin and out:
        out.append(f"Sicherheitsrand: {cm(px_to_cm(margin, dpi))}.")
    return out
