"""Erfolge neu, Stufe 5 (#2743): die echte Medaille fürs Teilen-Bild - aus vorgerenderten Ebenen, mit Pillow zusammengesetzt.

Die Medaillen sind im Web SVG mit Verläufen, Masken, Filtern und CSS. Der Server rendert kein SVG: das Skript
``frontend/scripts/render-achievement-art.mjs`` zeichnet jede Medaille, jedes Wappen und jede Szene einmal mit denselben
Bausteinen und derselben CSS im Browser und legt sie als WebP samt ``manifest.json`` unter ``backend/assets/achievement_art``
ab. Die liegen nur im Backend-Image, nie unter einer öffentlichen Adresse - auch die Szenen der geheimen Erfolge.
Ablauf beim Neu-Rendern: docs/entwicklung/erfolge-teilen-bild.md.

- Holz bis Diamant: drei Ebenen - unter dem Motiv, das Motiv der Stufe (Holz bis Platin weiß gerendert und in der hellen Farbe des
  Materials eingefärbt, Diamant als fertige Gravur), darüber Glanz und Funkeln. Das Motiv wird wie im Web gewählt (``motif_file``).
- Geheim (gefunden): die Szene der Gruppe, nach ihrer neutralen Kennung ``scene_id``.
- Legendär: das Wappen der Gruppe; hängt das Band am Jahr, schreibt der Server die Zahl selbst (wie ``MarkText``).

Fehlt etwas (Manifest, Datei, unbekannte Kennung), liefert ``medal_image`` None - das Teilen-Bild fällt dann auf den
bisherigen Stil zurück.
"""
from __future__ import annotations

import io
import json
import logging
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

logger = logging.getLogger("tls.achievements.art")

ART_DIR = Path(__file__).resolve().parents[1] / "assets" / "achievement_art"
MEDAL_MATERIALS = ("wood", "iron", "bronze", "silver", "gold", "platinum", "diamond")
MARK_FONT = Path(__file__).resolve().parents[1] / "static" / "fonts" / "rajdhani-latin-700.woff2"


@lru_cache(maxsize=1)
def manifest() -> dict | None:
    try:
        data = json.loads((ART_DIR / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.warning("[achievements] Medaillen fürs Teilen-Bild fehlen: %s", type(exc).__name__)
        return None
    return data if isinstance(data, dict) and data.get("files") else None


@lru_cache(maxsize=24)  # je Ebene gut 1 MB im Speicher; die häufigen bleiben, der Rest wird neu gelesen
def _layer(rel: str) -> Image.Image | None:
    data = manifest()
    if not data or rel not in data["files"]:
        return None
    try:
        with Image.open(ART_DIR / rel) as image:
            return image.convert("RGBA")
    except OSError:
        logger.warning("[achievements] Medaillen-Ebene fehlt: %s", rel)
        return None


def _resolve(key, motifs: dict) -> str | None:
    """Wie ``resolveArt`` in badgeArt.jsx: ein Motiv, sonst sein Verwandter (Alias), sonst nichts."""
    wanted = str(key or "").strip()
    if wanted in motifs["keys_set"]:
        return wanted
    alias = motifs["aliases"].get(wanted)
    return alias if alias in motifs["keys_set"] else None


def _icon_name(value) -> str:
    """Wie ``normalizeIconName`` in AchievementIcon.jsx."""
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", str(value or "").strip())
    return re.sub(r"[\s_]+", "-", text).lower()


@lru_cache(maxsize=1)
def _motifs() -> dict | None:
    data = manifest()
    if not data:
        return None
    motifs = data.get("motifs") or {}
    # Die Endung der Bilder (WebP, früher PNG) steht im Manifest - an der Grundebene von Holz abgelesen.
    suffix = Path(str(((data.get("materials") or {}).get("wood") or {}).get("under") or "x.webp")).suffix
    return {"keys_set": set(motifs.get("keys") or []), "aliases": dict(motifs.get("aliases") or {}), "icons": set(motifs.get("icons") or []),
            "suffix": suffix}


def motif_file(variant: str, art, icon) -> str | None:
    """Das Motiv einer Stufe wie im Web (Badge.jsx → Medal.jsx): erst das Motiv der Gruppe (``art``), dann ein Motiv zum
    Symbol (``icon``), sonst das Lucide-Symbol selbst, unbekannt der Pokal."""
    motifs = _motifs()
    if motifs is None:
        return None
    key = _resolve(art, motifs) or _resolve(icon, motifs)
    if key:
        return f"motif/{variant}/{key}{motifs['suffix']}"
    name = _icon_name(icon or art)
    return f"icon/{variant}/{name if name in motifs['icons'] else '_fallback'}{motifs['suffix']}"


def _tinted(mask: Image.Image, color: str) -> Image.Image:
    """Das weiß gerenderte Motiv in der Farbe des Materials. Multipliziert statt nur die Form zu füllen: die dunklen
    Details der Motive (schwarz mit Deckkraft, etwa die Knöpfe am Controller) bleiben so dunkler - genau wie im Web."""
    from services.share_image import hex_color

    solid = Image.new("RGB", mask.size, hex_color(color)[:3])
    layer = ImageChops.multiply(mask.convert("RGB"), solid).convert("RGBA")
    layer.putalpha(mask.getchannel("A"))
    return layer


def _coin_or_gem(material: str, art, icon) -> Image.Image | None:
    info = (manifest() or {}).get("materials", {}).get(material)
    if not info:
        return None
    under, over = _layer(info["under"]), _layer(info["over"])
    motif = _layer(motif_file(info["motif"], art, icon) or "")
    if under is None or over is None or motif is None:
        return None
    image = under.copy()
    image.alpha_composite(_tinted(motif, info["motif_color"]) if info.get("motif_color") else motif)
    image.alpha_composite(over)
    return image


@lru_cache(maxsize=8)
def _mark_font(size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.FreeTypeFont(io.BytesIO(MARK_FONT.read_bytes()), size)
    except OSError:
        from services.share_image import font

        return font(size)


def _draw_mark(image: Image.Image, mark: dict, text: str) -> None:
    """Die Jahreszahl im Band - Lage, Größe, Abstand und Farbe aus dem Wappen (MarkText), im Raster der Medaille."""
    from services.share_image import hex_color

    data = manifest() or {}
    scale = data["medal_px"] / 100
    offset = (data["canvas_px"] - data["medal_px"]) / 2
    size = max(6, round(float(mark.get("size") or 6) * scale))
    face = _mark_font(size)
    spacing = float(mark.get("spacing") or 0) * scale
    draw = ImageDraw.Draw(image)
    widths = [draw.textlength(char, font=face) for char in text]
    total = sum(widths) + spacing * (len(text) - 1)
    x = offset + float(mark.get("x") or 50) * scale - (total / 2 if mark.get("anchor", "middle") == "middle" else 0)
    baseline = offset + float(mark.get("y") or 50) * scale
    color = hex_color(mark.get("fill") or "#ffffff")
    for char, width in zip(text, widths):
        draw.text((x, baseline), char, font=face, fill=color, anchor="ls")
        x += width + spacing


def _legend(scene: dict, *, band_year: str | None, award_year: str | None) -> Image.Image | None:
    base = _layer(scene["file"])
    if base is None:
        return None
    image = base.copy()
    mark = scene.get("mark")
    if not mark:
        return image
    year = band_year if mark.get("kind") == "year" else award_year
    if year:
        _draw_mark(image, mark, str(year))
        return image
    fallback = _layer(scene.get("mark_file") or "")
    if fallback is not None:
        image.alpha_composite(fallback)  # ohne Jahr wie im Web: Stern bzw. Platzhalter im Band
    return image


def scene_of(payload: dict, kind: str) -> dict | None:
    scene = ((manifest() or {}).get("scenes") or {}).get(str(payload.get("scene_id") or ""))
    return scene if scene and scene.get("kind") == kind else None


def medal_image(payload: dict, *, award_year: str | None = None) -> Image.Image | None:
    """Die Medaille einer Vergabe als RGBA-Bild (Leinwand ``canvas_px``², Medaille ``medal_px`` in der Mitte) - oder None."""
    material = str(payload.get("material") or "")
    try:
        if material in MEDAL_MATERIALS:
            return _coin_or_gem(material, payload.get("art"), payload.get("icon"))
        if material == "hidden":
            scene = scene_of(payload, "secret")
            base = _layer(scene["file"]) if scene else None
            return base.copy() if base is not None else None
        if material == "legendary":
            scene = scene_of(payload, "legendary")
            return _legend(scene, band_year=payload.get("band_year"), award_year=award_year) if scene else None
    except Exception:  # noqa: BLE001 - ein Fehler hier darf das Teilen-Bild nicht kosten, es gibt den Rückfall
        logger.exception("[achievements] Medaille fürs Teilen-Bild nicht zusammengesetzt")
    return None
