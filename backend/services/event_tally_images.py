"""Bilder der Getränke an der Strichliste (#2634): aus Dolibarr übernommen oder bei eigenen Einträgen hochgeladen.

**Quelle:** die erste Bilddatei unter „Verknüpfte Dateien“ des Dolibarr-Produkts (``GET /documents?modulepart=product``,
Datei über ``GET /documents/download``). In Dolibarr wird nie geschrieben.

**Momentaufnahme wie beim Preis:** Beim Hinzufügen und bei „Aus Dolibarr neu übernehmen“ holt der Server das Bild, prüft
es und legt es als eigenes Bild der Website ab - derselbe Weg wie jeder Bild-Upload (``image_store.store_public_image``:
neu kodiert, mit den üblichen Fassungen, in der Medienverwaltung, mit Bildprüfung). Am Getränk steht nur die Adresse der
Website. Terminal und Event-Seite fragen Dolibarr nie; ein Bild aus Dolibarr geht nie ungeprüft weiter.

**Prüfung** (``check``): Der Inhalt eines fremden Servers ist unvertrauenswürdig - es zählt der Inhalt, nie die Endung oder
der angegebene Typ. Nur PNG und WebP, kein SVG, kein bewegtes Bild, höchstens 1 MB, an der langen Seite 256 bis 2048
Pixel. Die Größe begrenzt schon die Dateiliste und dann der Lesedeckel des Dolibarr-Clients - mehr wird nie gelesen.

**Fehler** (kein Bild, falsches Format, zu groß, Dolibarr gestört oder zu langsam): Das Getränk kommt trotzdem, ohne Bild
und mit einem klaren Hinweis in der Verwaltung. Beim Neu-Übernehmen bleibt ein bisheriges Bild stehen, wenn Dolibarr nur
gerade nicht antwortet; sagt Dolibarr „kein Bild“ oder ist das Bild falsch, ist es weg - wie in Dolibarr.

**Striche** tragen kein Bild: Das Bild gehört zum Getränk. Die alte Datei nach einem neuen Bild räumt die
Medienverwaltung auf (sie ist dort als unbenutzt zu sehen), nicht die Strichliste.

Vorgabe für die Bilder (Handbuch): PNG oder WebP mit Transparenz, quadratisch 1:1, 512 × 512 px, höchstens 1 MB.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import logging
import re
from io import BytesIO

from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError

from models import now_utc
from services.image_upload import SVG_SNIFF_BYTES, _encode_image_bytes, looks_like_svg
from services.log_safe import log_safe
from storage import PUBLIC_UPLOAD_DIR

logger = logging.getLogger("tls.events.tally.images")

MAX_BYTES = 1024 * 1024
MIN_SIDE, MAX_SIDE = 256, 2048
# So lange darf das Bild beim Hinzufügen dauern - wie die Auswahl der Produkte; danach kommt das Getränk ohne Bild.
WAIT_SECONDS = 15.0
# Base64 macht aus 3 Bytes 4, dazu der Rahmen der Antwort - mehr liest der Client nie.
DOWNLOAD_MAX_BYTES = MAX_BYTES * 4 // 3 + 64 * 1024
MEDIA_SCOPE = "admin"
SOURCE_DOLIBARR, SOURCE_UPLOAD = "dolibarr", "upload"
FILE_NAME_MAX = 120
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
# Was in Dolibarr als Bild zählt (an der Endung) - geprüft wird danach der Inhalt.
IMAGE_SUFFIXES = (".png", ".webp", ".jpg", ".jpeg", ".gif", ".svg", ".svgz", ".bmp", ".tif", ".tiff", ".avif", ".heic", ".heif", ".ico")
OTHER_RASTER_MAGIC = (b"\xff\xd8\xff", b"GIF8", b"BM", b"II*\x00", b"MM\x00*", b"\x00\x00\x01\x00")

ISSUE_TEXTS = {
    "none": "In Dolibarr hat das Produkt unter „Verknüpfte Dateien“ kein Bild – das Getränk steht ohne Bild da.",
    "format": "Das Bild ist kein PNG oder WebP. Bitte als PNG oder WebP mit durchsichtigem Hintergrund hinterlegen (512 × 512 px, höchstens 1 MB).",
    "svg": "Das Bild ist ein SVG – das geht aus Sicherheitsgründen nicht. Bitte als PNG oder WebP hinterlegen.",
    "broken": "Die Datei ist keine lesbare Bilddatei (der Inhalt passt nicht zur Endung) – bitte als PNG oder WebP neu exportieren.",
    "too_large": "Das Bild ist größer als 1 MB – bitte verkleinern, 512 × 512 px reichen.",
    "pixels_small": "Das Bild ist zu klein – bitte mindestens 256 px, am besten 512 × 512 px.",
    "pixels_large": "Das Bild ist größer als 2048 px – 512 × 512 px reichen.",
    "animated": "Bewegte Bilder gehen nicht – bitte ein stehendes PNG oder WebP.",
    "unavailable": "Dolibarr war beim Laden des Bilds nicht erreichbar – später „Aus Dolibarr neu übernehmen“.",
    "timeout": "Dolibarr hat für das Bild zu lange gebraucht – später „Aus Dolibarr neu übernehmen“.",
    "forbidden": "Der Website-Benutzer darf in Dolibarr die Dateien der Produkte nicht lesen – Recht „Produkte lesen“ prüfen.",
    "storage": "Das Bild ließ sich auf der Website nicht speichern – bitte später noch einmal.",
}
ISSUE_CODES = tuple(ISSUE_TEXTS)
# Dolibarr antwortet gerade nicht (oder der Speicher hakt): ein bisheriges Bild bleibt stehen.
TRANSIENT = frozenset({"unavailable", "timeout", "forbidden", "storage"})
NOTE_TEXTS = {"opaque": "Das Bild hat keinen durchsichtigen Hintergrund – auf dunklem Grund wirkt es wie ein Kasten."}
IMAGE_FIELDS = ("image_url", "image_width", "image_height", "image_sha256", "image_source", "image_file", "image_taken_at", "image_note")


class ImageRefused(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code if code in ISSUE_TEXTS else "broken"


def issue_text(code: str | None, *, kept: bool = False, dolibarr: bool = False) -> str:
    """Der Satz zu einem Problem - mit „das bisherige Bild bleibt“ bzw. „ohne Bild“ beim Übernehmen aus Dolibarr."""
    text = ISSUE_TEXTS.get(code or "", "")
    if not text:
        return ""
    if kept:
        return f"{text} Das bisherige Bild bleibt."
    if dolibarr and code != "none":
        return f"{text} Das Getränk steht ohne Bild da."
    return text


# ---------------------------------------------------------------- Prüfen

def _transparent(data: bytes) -> bool:
    with Image.open(BytesIO(data)) as image:
        if "A" not in image.getbands():
            return False
        low, _high = image.getchannel("A").getextrema()
        return low < 250


def check(data: bytes) -> dict:
    """Ist das ein Bild, wie es die Strichliste nimmt? Sonst ``ImageRefused`` mit dem Grund. Erst Größe und Anfang der Datei
    (ohne zu dekodieren), dann Format, Bewegung und Pixel aus dem Kopf, zuletzt neu kodiert wie jeder Upload - Metadaten
    fallen dabei weg. Liefert das neu kodierte Bild (``_encode_image_bytes``) mit ``sha256`` der Quelle und ``note``."""
    if not data:
        raise ImageRefused("broken")
    if len(data) > MAX_BYTES:
        raise ImageRefused("too_large")
    png = data.startswith(PNG_MAGIC)
    webp = data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if not (png or webp):
        if looks_like_svg("", "", data[:SVG_SNIFF_BYTES]):
            raise ImageRefused("svg")
        if data.startswith(OTHER_RASTER_MAGIC) or data[4:12] in (b"ftypavif", b"ftypheic", b"ftypheix", b"ftypmif1"):
            raise ImageRefused("format")
        raise ImageRefused("broken")
    try:
        with Image.open(BytesIO(data)) as image:
            if (image.format or "").upper() != ("PNG" if png else "WEBP"):
                raise ImageRefused("broken")
            width, height = image.size
            if getattr(image, "is_animated", False) and int(getattr(image, "n_frames", 1) or 1) > 1:
                raise ImageRefused("animated")
    except ImageRefused:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ImageRefused("broken") from exc
    if max(width, height) > MAX_SIDE:
        raise ImageRefused("pixels_large")
    if max(width, height) < MIN_SIDE or min(width, height) < 16:
        raise ImageRefused("pixels_small")
    try:
        encoded = _encode_image_bytes(data, "", ".png" if png else ".webp", "getraenk")
    except HTTPException as exc:
        raise ImageRefused("broken") from exc
    encoded["sha256"] = hashlib.sha256(data).hexdigest()
    encoded["note"] = None if _transparent(encoded["data"]) else "opaque"
    return encoded


# ---------------------------------------------------------------- Ablegen

def _clean_name(name) -> str:
    """Der Dateiname nur zum Anzeigen - ohne Pfad und Steuerzeichen, gekürzt. Gespeichert wird unter eigenem Namen."""
    text = re.sub(r"[\x00-\x1f\x7f]", "", str(name or "")).replace("\\", "/").rsplit("/", 1)[-1].strip()
    return text[:FILE_NAME_MAX]


def empty_fields() -> dict:
    return {field: None for field in IMAGE_FIELDS}


async def _store(db, checked: dict, owner: dict, name: str, source: str) -> dict:
    from services.image_store import store_public_image

    stored = await store_public_image(db, checked, owner=owner, media_scope=MEDIA_SCOPE, filename_hint=name or "getraenk",
                                      directory=PUBLIC_UPLOAD_DIR)
    return {"image_url": stored["url"], "image_width": checked["width"], "image_height": checked["height"],
            "image_sha256": checked["sha256"], "image_source": source, "image_file": name, "image_taken_at": now_utc().isoformat(),
            "image_note": checked.get("note")}


def _upload_name(url) -> str:
    """Der Dateiname hinter der Adresse eines Uploads - ohne ``?v=…`` (gedreht, #2122) und ohne Fragment (Review K4)."""
    from services.uploads_inventory import upload_filename

    text = str(url or "")
    name = upload_filename(text) if text.startswith("/api/static/uploads/") else None
    return name if name and "/" not in name and "\\" not in name and not name.startswith(".") else ""


def _still_there(drink: dict | None) -> bool:
    name = _upload_name((drink or {}).get("image_url"))
    return bool(name) and (PUBLIC_UPLOAD_DIR / name).is_file()


async def discard(db, fields: dict | None) -> None:
    """Ein eben abgelegtes Bild wieder entfernen, wenn das Getränk am Ende nicht gespeichert wurde (Review #2634 S1/K3):
    Datei, kleinere Fassungen, Eintrag in der Medienverwaltung und eine noch offene Bildprüfung. Nur für Bilder, die dieser
    Aufruf selbst abgelegt hat - nie für ein Bild, das schon an einem Getränk steht."""
    from services.image_variants import VARIANT_WIDTHS, variant_path

    name = _upload_name((fields or {}).get("image_url"))
    if not name:
        return
    path = PUBLIC_UPLOAD_DIR / name
    for target in (path, *(variant_path(path, width) for width in VARIANT_WIDTHS)):
        try:
            target.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("Strichliste: Bild %s nicht entfernt (%s)", log_safe(target.name), type(exc).__name__)
    await db.media_uploads.delete_many({"filename": name})
    await db.media_scans.delete_many({"url": f"/api/static/uploads/{name}", "state": "pending"})


# ---------------------------------------------------------------- Aus Dolibarr

def _is_image_name(name) -> bool:
    return str(name or "").lower().endswith(IMAGE_SUFFIXES)


def _position(row: dict) -> int:
    value = str(row.get("position") if row.get("position") is not None else "").strip()
    return int(value) if value.isdigit() else 10**9


def first_image(rows: list[dict]) -> dict | None:
    """Die erste Bilddatei wie unter „Verknüpfte Dateien“: nach der Reihenfolge in Dolibarr, sonst nach Namen."""
    files = [row for row in rows or [] if str(row.get("type") or "file") == "file" and _is_image_name(row.get("name"))]
    files.sort(key=lambda row: (_position(row), str(row.get("name") or "").lower()))
    return files[0] if files else None


def _folder(row: dict, ref: str) -> str:
    """Der Ordner des Produkts relativ zu den Produkt-Dokumenten - aus der Dateiliste, sonst wie Dolibarr aus der Referenz."""
    folder = str(row.get("level1name") or "").strip()
    if folder and "/" not in folder and "\\" not in folder and folder not in (".", ".."):
        return folder
    return re.sub(r"[^A-Za-z0-9._-]", "_", str(ref or "")) or "_"


def _size(row: dict) -> int | None:
    value = str(row.get("size") if row.get("size") is not None else "").strip()
    return int(value) if value.isdigit() else None


async def _download(client, original_file: str) -> bytes:
    """Die Datei holen - nie mehr als ``DOWNLOAD_MAX_BYTES``, und die base64-Länge prüfen, bevor dekodiert wird."""
    data = await client.product_document(original_file, max_bytes=DOWNLOAD_MAX_BYTES)
    content = data.get("content")
    if not isinstance(content, str):
        raise ImageRefused("broken")
    text = "".join(content.split())
    if len(text) > (MAX_BYTES + 2) // 3 * 4 + 4:
        raise ImageRefused("too_large")
    try:
        return base64.b64decode(text, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ImageRefused("broken") from exc


async def _fetch(client, product: dict) -> tuple[str, bytes]:
    rows = await client.product_documents(int(product["id"]))
    entry = first_image(rows)
    if not entry:
        raise ImageRefused("none")
    # Geladen wird unter dem Namen aus Dolibarr - der Client weist Pfade, Steuerzeichen und Überlanges ab (dann
    # ``bad_request``). Gekürzt und bereinigt wird nur für die Anzeige (Review K5).
    original = str(entry.get("name") or "")
    size = _size(entry)
    if size is not None and size > MAX_BYTES:
        raise ImageRefused("too_large")
    return _clean_name(original), await _download(client, f"{_folder(entry, product.get('ref') or '')}/{original}")


def _dolibarr_kind(kind: str) -> str:
    if kind == "too_large":
        return "too_large"
    if kind == "bad_request":
        # Ein Dateiname, den der Client nicht abfragt (Pfad, Steuerzeichen, zu lang) - kein Netzproblem (Review K5).
        return "broken"
    if kind in ("forbidden", "unauthorized"):
        return "forbidden"
    if kind == "not_found":
        return "none"
    return "unavailable"


async def from_dolibarr(db, product: dict, owner: dict, current: dict | None = None) -> dict:
    """Das Bild eines Produkts übernehmen. ``product``: die Sicht aus ``service_view`` (``id``, ``ref``); ``current``: das
    Getränk beim Neu-Übernehmen. Gibt ``{"fields": …, "issue": Code oder None, "notice": Satz}`` zurück - nie eine
    Ausnahme: das Getränk kommt immer."""
    from services.dolibarr_client import DolibarrClient, DolibarrError, load_settings

    has_image = bool((current or {}).get("image_url"))
    try:
        client = DolibarrClient(await load_settings(db))
        name, data = await asyncio.wait_for(_fetch(client, product), timeout=WAIT_SECONDS)
        sha = hashlib.sha256(data).hexdigest()
        if has_image and (current or {}).get("image_sha256") == sha and _still_there(current):
            # Unverändert in Dolibarr: dasselbe Bild, keine neue Datei.
            fields = {field: (current or {}).get(field) for field in IMAGE_FIELDS}
            fields.update({"image_file": name, "image_taken_at": now_utc().isoformat()})
            return {"fields": {**fields, "image_issue": None}, "issue": None, "notice": ""}
        # Prüfen und Kodieren kostet Rechenzeit - nicht im Event-Loop (Review K6).
        checked = await asyncio.to_thread(check, data)
        fields = await _store(db, checked, owner, name, SOURCE_DOLIBARR)
        return {"fields": {**fields, "image_issue": None}, "issue": None, "notice": ""}
    except asyncio.TimeoutError:
        issue = "timeout"
    except ImageRefused as exc:
        issue = exc.code
    except DolibarrError as exc:
        issue = _dolibarr_kind(exc.kind)
    except HTTPException:
        issue = "storage"
    logger.info("Strichliste: Bild von Produkt %s nicht übernommen (%s)", log_safe(product.get("id")), issue)
    if issue in TRANSIENT and has_image:
        kept = {field: (current or {}).get(field) for field in IMAGE_FIELDS}
        return {"fields": {**kept, "image_issue": issue}, "issue": issue, "notice": issue_text(issue, kept=True)}
    return {"fields": {**empty_fields(), "image_issue": issue}, "issue": issue, "notice": issue_text(issue, dolibarr=True)}


# ---------------------------------------------------------------- Hochgeladen (eigener Eintrag)

async def from_upload(db, file, owner: dict) -> dict:
    """Ein Bild für einen eigenen Eintrag - dieselbe Prüfung wie aus Dolibarr. Gelesen wird höchstens 1 MB und ein Byte.
    ``ImageRefused`` bei einem falschen Bild; bei vollem Speicher die 500 des Uploads."""
    data = await file.read(MAX_BYTES + 1)
    checked = await asyncio.to_thread(check, data)
    fields = await _store(db, checked, owner, _clean_name(getattr(file, "filename", "")), SOURCE_UPLOAD)
    return {**fields, "image_issue": None}


# ---------------------------------------------------------------- Ansichten

def public_url(drink: dict) -> str | None:
    url = drink.get("image_url")
    return url if isinstance(url, str) and url.startswith("/api/static/uploads/") else None


def admin_fields(drink: dict) -> dict:
    """Für die Verwaltung: Bild, woher, wann, und der Hinweis zum letzten Übernehmen."""
    issue = drink.get("image_issue")
    url = public_url(drink)
    return {"image_url": url, "image_source": drink.get("image_source") if url else None, "image_file": drink.get("image_file") or "",
            "image_taken_at": drink.get("image_taken_at") if url else None, "image_issue": issue,
            "image_issue_text": issue_text(issue, kept=bool(url) and issue in TRANSIENT, dolibarr=drink.get("source") == SOURCE_DOLIBARR),
            "image_note_text": NOTE_TEXTS.get(drink.get("image_note") or "", "") if url else ""}
