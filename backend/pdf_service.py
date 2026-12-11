"""PDF export service using reportlab. Brand-consistent THE LION SQUAD - eSPORTS PDFs."""
from services.club_name import CLUB_NAME
from services.brand_colors import BRAND_HEX
import io
import os
import re
from pathlib import Path
from datetime import datetime, timezone as dt_timezone
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.platypus import (
    CondPageBreak, Flowable, HRFlowable, Image as PlatypusImage, KeepTogether, SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
)
from PIL import Image

from services.svg_logo import raster_path
from services.date_text import as_utc

CLUB_TZ = ZoneInfo("Europe/Vienna")


def club_now() -> datetime:
    """Jetzt am Ort des Vereins - der Server läuft in UTC, auf dem Papier soll die Zeit stehen, die an der Wand hängt."""
    return datetime.now(CLUB_TZ)


def _created_line() -> str:
    """Fußzeile der Ausdrucke: wann die Datei entstanden ist, in Vereinszeit."""
    return "THE LION SQUAD - eSPORTS - Erstellt am " + club_now().strftime("%d.%m.%Y, %H:%M")


# Bildschirmfarben der Plattform. Sie bleiben als schmale Linien und Akzente,
# tragen aber keinen Text auf hellem Grund.
CYAN = colors.HexColor(BRAND_HEX)
GOLD = colors.HexColor("#D6B45F")
BLACK = colors.HexColor("#0A0A0A")
WHITE = colors.white

# Druckfarben. Diese Dateien landen auf Papier: heller Grund, dunkle Schrift,
# Akzente als schmale Linien statt als Flächen. Eine ganzseitig schwarze A4
# kostet eine Menge Toner und liest sich ausgedruckt schlechter, nicht besser.
PAPER = colors.white
INK = colors.HexColor("#14181D")
INK_SOFT = colors.HexColor("#5A6472")
INK_FAINT = colors.HexColor("#8B95A3")
RULE = colors.HexColor("#D7DDE4")
TINT = colors.HexColor("#F3F6F9")
# Das Cyan des Bildschirms hat auf hellem Grund zu wenig Kontrast: Text nimmt
# die dunklere Variante, Linien weiter die helle.
CYAN_INK = colors.HexColor("#125B7B")
GOLD_INK = colors.HexColor("#8A6D22")
MUTED = INK_SOFT
DARK = TINT
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", "/app/backend/uploads"))
PUBLIC_UPLOAD_DIR = UPLOAD_DIR / "public"
REPO_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_BRAND_DIR = REPO_ROOT / "frontend" / "public" / "assets" / "brand"


# Die Liste ging bisher von einem Feld "tag" aus, das Teams gar nicht führen -
# die Spalte blieb deshalb immer leer. Name zuerst, Kürzel als Rückfall.
def _team_label(team) -> str:
    if not isinstance(team, dict):
        return "—"
    for key in ("name", "tag", "title"):
        value = (team.get(key) or "").strip() if isinstance(team.get(key), str) else team.get(key)
        if value:
            return str(value)
    return "—"


# Auf einer ausgedruckten Liste stand bisher "checked_in".
REGISTRATION_STATUS_LABELS = {
    "pending": "Offen",
    "approved": "Bestätigt",
    "rejected": "Abgelehnt",
    "waitlist": "Warteliste",
    "checked_in": "Eingecheckt",
    "no_show": "Nicht erschienen",
    "cancelled": "Abgemeldet",
    "registered": "Angemeldet",
}


def _registration_status_label(status) -> str:
    key = str(status or "").strip()
    if not key:
        return "—"
    return REGISTRATION_STATUS_LABELS.get(key, key.replace("_", " ").capitalize())


# Im Matchplan stand die Uhrzeit als roher ISO-Zeitstempel
# ("2026-09-13T19:30:00+00:00"). Der ist doppelt so breit wie die Spalte und
# lief deshalb in die Nachbarspalte - eine der Ueberlappungen, die gemeldet
# wurden. Gespeichert wird in UTC; gedruckt wird die Zeit des Vereins.
MATCH_STATUS_LABELS = {
    "pending": "Offen",
    "ready": "Bereit",
    "scheduled": "Angesetzt",
    "in_progress": "Läuft",
    "waiting_result": "Wartet auf Ergebnis",
    "disputed": "Strittig",
    "completed": "Beendet",
    "forfeit": "Gewertet",
    "cancelled": "Abgesagt",
}


def _match_status_label(status) -> str:
    key = str(status or "").strip()
    if not key:
        return "—"
    return MATCH_STATUS_LABELS.get(key, key.replace("_", " ").capitalize())


def _pdf_datetime_label(value, tz_name: str | None = None) -> str:
    """Ein Termin, wie er auf Papier lesbar ist: 13.09.2026 21:30."""
    if not value:
        return "—"
    moment = as_utc(value)  # ohne Zone die Wiener Uhr (#1568)
    if moment is None:
        return _normalize_pdf_text(str(value))
    try:
        moment = moment.astimezone(ZoneInfo(tz_name or "Europe/Vienna"))
    except Exception:
        moment = moment.astimezone(dt_timezone.utc)
    return moment.strftime("%d.%m.%Y %H:%M")


def _base_styles():
    s = getSampleStyleSheet()
    s.add(ParagraphStyle(name="TLSTitle", fontName="Helvetica-Bold", fontSize=20,
                          textColor=INK, leading=24, spaceAfter=8))
    s.add(ParagraphStyle(name="TLSSubtitle", fontName="Helvetica-Bold", fontSize=8.5,
                          textColor=CYAN_INK, leading=12, letterSpacing=1, spaceAfter=10))
    s.add(ParagraphStyle(name="TLSSection", fontName="Helvetica-Bold", fontSize=12,
                          textColor=CYAN_INK, leading=16, spaceBefore=12, spaceAfter=6))
    s.add(ParagraphStyle(name="TLSBody", fontName="Helvetica", fontSize=9,
                          textColor=INK, leading=12))
    s.add(ParagraphStyle(name="TLSFoot", fontName="Helvetica", fontSize=7,
                          textColor=INK_SOFT, leading=9))
    return s


def _header(story, styles, subtitle: str, title: str):
    story.append(Paragraph(escape(_normalize_pdf_text(f"THE LION SQUAD - eSPORTS · {subtitle}")), styles["TLSSubtitle"]))
    story.append(Paragraph(escape(_normalize_pdf_text(title)), styles["TLSTitle"]))
    story.append(Spacer(1, 10))


def _normalize_pdf_text(text: str | None, *, strip_trailing_separator: bool = True) -> str:
    value = str(text or "").replace("\u00a0", " ").strip()
    value = re.sub(r"\s*•\s*", " • ", value)
    value = re.sub(r"\s*\|\s*", " | ", value)
    value = re.sub(r"\s+", " ", value).strip()
    if strip_trailing_separator:
        value = re.sub(r"(?:[•|]\s*)+$", "", value).strip()
    return value


def _page_bg(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(PAPER)
    canvas.rect(0, 0, doc.pagesize[0], doc.pagesize[1], fill=1, stroke=0)
    # Schmale Akzentlinie oben statt einer schwarzen Fläche über die ganze Seite.
    canvas.setFillColor(CYAN)
    canvas.rect(0, doc.pagesize[1] - 3, doc.pagesize[0], 3, fill=1, stroke=0)
    _draw_brand_header(canvas, doc, getattr(doc, "tls_pdf_branding", {}))
    _draw_sponsor_footer(canvas, doc, getattr(doc, "tls_pdf_sponsors", []))
    # Footer
    canvas.setFillColor(INK_FAINT)
    canvas.setFont("Helvetica", 7)
    canvas.drawString(2 * cm, 0.72 * cm, _created_line())
    canvas.drawRightString(doc.pagesize[0] - 2 * cm, 0.72 * cm, f"Seite {doc.page}")
    canvas.restoreState()


def _local_upload_path(url: str | None) -> Path | None:
    raw = str(url or "").strip()
    if not raw:
        return None
    path = urlparse(raw).path or raw
    if not path.startswith(("/api/static/uploads/", "/static/uploads/", "/uploads/")):
        return None
    filename = Path(path).name
    for base in (PUBLIC_UPLOAD_DIR, UPLOAD_DIR):
        candidate = base / filename
        if candidate.is_file():
            # Ein SVG-Logo (#1952) kommt als seine PNG-Fassung ins PDF.
            return raster_path(candidate)
    return None


def _brand_asset_path(url: str | None) -> Path | None:
    raw = str(url or "").strip()
    if not raw:
        return None
    path = urlparse(raw).path or raw
    if path.startswith("/assets/brand/"):
        candidate = FRONTEND_BRAND_DIR / Path(path).name
        return candidate if candidate.is_file() else None
    return _local_upload_path(raw)


def _draw_logo(canvas, path: Path, x: float, y: float, max_w: float, max_h: float, crop_transparent: bool = False) -> bool:
    try:
        if crop_transparent:
            with Image.open(str(path)).convert("RGBA") as source:
                bbox = source.getchannel("A").getbbox()
                if bbox:
                    left, top, right, bottom = bbox
                    pad = max(2, int(max(right - left, bottom - top) * 0.03))
                    crop_box = (
                        max(0, left - pad),
                        max(0, top - pad),
                        min(source.width, right + pad),
                        min(source.height, bottom + pad),
                    )
                    img = ImageReader(source.crop(crop_box))
                else:
                    img = ImageReader(source)
        else:
            img = ImageReader(str(path))
        width, height = img.getSize()
        if not width or not height:
            return False
        ratio = min(max_w / width, max_h / height)
        draw_w = width * ratio
        draw_h = height * ratio
        canvas.drawImage(img, x + (max_w - draw_w) / 2, y + (max_h - draw_h) / 2, draw_w, draw_h, mask="auto")
        return True
    except Exception:
        return False


# Der Branding-Bereich führt jedes Logo doppelt: eine Fassung für dunklen und
# eine für hellen Hintergrund. PDFs landen auf Papier und sind hell, brauchen
# also die helle Fassung. Ein Logo "für dunklen Hintergrund" ist meist weiß und
# auf Papier schlicht unsichtbar - genau das war beim Maskottchen der Fall.
def _light_brand_path(branding: dict | None, *extra_urls) -> Path | None:
    branding = branding or {}
    # Bewusst ohne Maskottchen und QR-Logo: beide sind auf den dunklen Auftritt
    # gezeichnet und meist rein hell. Findet sich keine passende Fassung, malt
    # der Aufrufer lieber den Schriftzug als ein Logo, das auf Papier verschwindet.
    for url in (
        *extra_urls,
        branding.get("pdf_logo_url"),
        branding.get("logo_light_url"),
        branding.get("favicon_light_url"),
        branding.get("logo_url"),
    ):
        path = _brand_asset_path(url)
        if path:
            return path
    return None


def _draw_brand_header(canvas, doc, branding: dict | None):
    branding = branding or {}
    page_w, page_h = doc.pagesize
    logo_path = _light_brand_path(branding) or _brand_asset_path("/assets/brand/tls-wordmark.png")
    x = 2 * cm
    y = page_h - 1.85 * cm
    if not (logo_path and _draw_logo(canvas, logo_path, x, y, 4.8 * cm, 1.1 * cm)):
        canvas.setFillColor(INK)
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawString(x, y + 0.42 * cm, CLUB_NAME)
        canvas.setFillColor(CYAN_INK)
        canvas.setFont("Helvetica-Bold", 6)
        canvas.drawString(x, y + 0.16 * cm, "E-SPORTS")

    domain = str(branding.get("domain") or "lionsquad.at").replace("https://", "").replace("http://", "").strip("/")
    canvas.setFillColor(INK_SOFT)
    canvas.setFont("Helvetica-Bold", 6)
    canvas.drawRightString(page_w - 2 * cm, y + 0.48 * cm, domain.upper())
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.4)
    canvas.line(2 * cm, page_h - 2.08 * cm, page_w - 2 * cm, page_h - 2.08 * cm)


def _draw_cover_image(canvas, path: Path, page_w: float, page_h: float, opacity: float = 0.13) -> bool:
    try:
        img = ImageReader(str(path))
        width, height = img.getSize()
        if not width or not height:
            return False
        scale = max(page_w / width, page_h / height)
        draw_w = width * scale
        draw_h = height * scale
        canvas.saveState()
        if hasattr(canvas, "setFillAlpha"):
            canvas.setFillAlpha(opacity)
        canvas.drawImage(img, (page_w - draw_w) / 2, (page_h - draw_h) / 2, draw_w, draw_h, mask="auto")
        canvas.restoreState()
        return True
    except Exception:
        return False


def _watermark_shape(path: Path, tint=(118, 130, 143)):
    """Die Silhouette einer Vorlage, eingefärbt und auf ihren Inhalt beschnitten.

    Die Farbe der Vorlage spielt keine Rolle: das Maskottchen ist reinweiß und
    auf Papier sonst unsichtbar.
    """
    with Image.open(str(path)).convert("RGBA") as source:
        alpha = source.getchannel("A")
        bbox = alpha.getbbox()
        if bbox:
            alpha = alpha.crop(bbox)
        shape = Image.new("RGBA", alpha.size, tuple(tint) + (0,))
        shape.putalpha(alpha)
        return ImageReader(shape)


def _draw_tiled_watermark(canvas, path: Path, page_w: float, page_h: float, *,
                          size: float = 3.4 * cm, gap: float = 2.4 * cm,
                          opacity: float = 0.055, angle: float = 18.0) -> bool:
    """Das Maskottchen als versetztes Muster über die ganze Seite.

    Ein Turnierbanner taugt schlecht als Wasserzeichen: es trägt meist selbst
    Schrift, und die liest sich quer über der Urkunde als zweiter Text. Ein
    wiederholtes Zeichen trägt keine Bedeutung und stört deshalb nicht - es
    bleibt Papier mit Muster.

    Jede zweite Reihe ist versetzt, damit kein Gitter entsteht.
    """
    try:
        reader = _watermark_shape(path)
        width, height = reader.getSize()
        if not width or not height:
            return False
        ratio = min(size / width, size / height)
        tile_w, tile_h = width * ratio, height * ratio
        step_x = tile_w + gap
        step_y = tile_h + gap

        canvas.saveState()
        if hasattr(canvas, "setFillAlpha"):
            canvas.setFillAlpha(opacity)
        canvas.translate(page_w / 2, page_h / 2)
        canvas.rotate(angle)
        # Gedreht wird um die Seitenmitte, deshalb muss das Muster über die
        # Diagonale hinausreichen, damit keine Ecke leer bleibt.
        reach = (page_w + page_h) / 1.6
        row = 0
        y = -reach
        while y < reach:
            offset = (step_x / 2) if row % 2 else 0.0
            x = -reach + offset
            while x < reach:
                canvas.drawImage(reader, x, y, tile_w, tile_h, mask="auto")
                x += step_x
            y += step_y
            row += 1
        canvas.restoreState()
        return True
    except Exception:
        return False


def _draw_watermark_logo(canvas, path: Path, center_x: float, center_y: float,
                         max_size: float, opacity: float = 0.12,
                         tint=(118, 130, 143)) -> bool:
    """Zeichnet nur die Form eines Logos als flächige Tönung.

    Das Vereinsmaskottchen ist reinweiß - gezeichnet für den dunklen Auftritt
    am Bildschirm. Auf hellem Papier wäre es bei jeder Deckkraft unsichtbar.
    Für ein Wasserzeichen zählt deshalb die Silhouette, nicht die Farbe der
    Vorlage; ein echtes Spiel-Banner bringt seine eigenen Farben mit und wird
    unverändert gezeichnet.
    """
    try:
        with Image.open(str(path)).convert("RGBA") as source:
            alpha = source.getchannel("A")
            bbox = alpha.getbbox()
            if bbox:
                alpha = alpha.crop(bbox)
            shape = Image.new("RGBA", alpha.size, tuple(tint) + (0,))
            shape.putalpha(alpha)
            reader = ImageReader(shape)
        width, height = reader.getSize()
        if not width or not height:
            return False
        ratio = min(max_size / width, max_size / height)
        draw_w, draw_h = width * ratio, height * ratio
        canvas.saveState()
        if hasattr(canvas, "setFillAlpha"):
            canvas.setFillAlpha(opacity)
        canvas.drawImage(reader, center_x - draw_w / 2, center_y - draw_h / 2,
                         draw_w, draw_h, mask="auto")
        canvas.restoreState()
        return True
    except Exception:
        return False


def _draw_alpha_rect(canvas, x: float, y: float, width: float, height: float, color, opacity: float) -> None:
    canvas.saveState()
    if hasattr(canvas, "setFillAlpha"):
        canvas.setFillAlpha(opacity)
    canvas.setFillColor(color)
    canvas.rect(x, y, width, height, fill=1, stroke=0)
    canvas.restoreState()


def _draw_alpha_logo(
    canvas,
    path: Path,
    x: float,
    y: float,
    max_w: float,
    max_h: float,
    opacity: float,
    crop_transparent: bool = False,
) -> bool:
    canvas.saveState()
    if hasattr(canvas, "setFillAlpha"):
        canvas.setFillAlpha(opacity)
    drawn = _draw_logo(canvas, path, x, y, max_w, max_h, crop_transparent=crop_transparent)
    canvas.restoreState()
    return drawn


def _draw_sponsor_footer(canvas, doc, sponsors: list | None):
    sponsors = [s for s in (sponsors or []) if s.get("name") or s.get("logo_url")]
    if not sponsors:
        return
    page_w = doc.pagesize[0]
    max_items = 8 if page_w > 22 * cm else 6
    sponsors = sponsors[:max_items]
    band_top = 2.85 * cm
    canvas.setFillColor(TINT)
    canvas.rect(0, 0.95 * cm, page_w, band_top - 0.95 * cm, fill=1, stroke=0)
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.4)
    canvas.line(2 * cm, band_top, page_w - 2 * cm, band_top)
    canvas.setFillColor(CYAN_INK)
    canvas.setFont("Helvetica-Bold", 6)
    canvas.drawCentredString(page_w / 2, 2.46 * cm, "PRÄSENTIERT VON UNSEREN PARTNERN")
    gap = 4 * mm
    available_w = page_w - 4 * cm
    slot_w = min(4.8 * cm, (available_w - gap * (len(sponsors) - 1)) / max(1, len(sponsors)))
    slot_h = 9.5 * mm
    start_x = (page_w - (slot_w * len(sponsors) + gap * (len(sponsors) - 1))) / 2
    y = 1.38 * cm
    for index, sponsor in enumerate(sponsors):
        x = start_x + index * (slot_w + gap)
        logo_path = _local_upload_path(sponsor.get("logo_url"))
        drawn = bool(logo_path and _draw_logo(canvas, logo_path, x, y, slot_w, slot_h))
        if not drawn:
            canvas.setFillColor(INK)
            canvas.setFont("Helvetica-Bold", 6.5)
            canvas.drawCentredString(x + slot_w / 2, y + 3.5 * mm, str(sponsor.get("name") or "")[:28])


def _placement_label(rank: int | str | None) -> str:
    try:
        value = int(rank or 0)
    except (TypeError, ValueError):
        value = 0
    return {
        1: "1. Platz",
        2: "2. Platz",
        3: "3. Platz",
        4: "4. Platz",
    }.get(value, f"{value}. Platz" if value else "Platzierung")


def _certificate_title(rank: int | str | None) -> str:
    try:
        value = int(rank or 0)
    except (TypeError, ValueError):
        value = 0
    return {
        1: "Siegerurkunde",
        2: "Urkunde zum 2. Platz",
        3: "Urkunde zum 3. Platz",
        4: "Urkunde zum 4. Platz",
    }.get(value, "Teilnahmeurkunde")


def _doc(buffer, title: str, orientation="portrait", sponsors: list | None = None, branding: dict | None = None):
    size = landscape(A4) if orientation == "landscape" else A4
    doc = SimpleDocTemplate(buffer, pagesize=size, title=_normalize_pdf_text(title),
                              leftMargin=2 * cm, rightMargin=2 * cm,
                              topMargin=3.0 * cm, bottomMargin=3.35 * cm)
    doc.tls_pdf_sponsors = sponsors or []
    doc.tls_pdf_branding = branding or {}
    return doc


def _table_style():
    return TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), TINT),
        ("TEXTCOLOR", (0, 0), (-1, 0), CYAN_INK),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("ALIGN", (0, 0), (-1, 0), "LEFT"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), 9),
        ("TEXTCOLOR", (0, 1), (-1, -1), INK),
        # Zeilenwechsel als ganz helle Tönung: am Bildschirm erkennbar, im Druck
        # sparsam. Ein Vollton je zweiter Zeile ist beides nicht.
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [PAPER, TINT]),
        ("LINEBELOW", (0, 0), (-1, 0), 1, CYAN_INK),
        ("GRID", (0, 1), (-1, -1), 0.25, RULE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ])


def pdf_participants(tournament: dict, registrations: list, pdf_sponsors: list | None = None, pdf_branding: dict | None = None) -> bytes:
    buf = io.BytesIO()
    doc = _doc(buf, f"Teilnehmer - {tournament.get('title','')}", sponsors=pdf_sponsors, branding=pdf_branding)
    styles = _base_styles()
    story = []
    _header(story, styles, "Teilnehmerliste", tournament.get("title", ""))
    data = [["#", "Spieler", "Discord", "Team", "Status"]]
    for i, r in enumerate(registrations, 1):
        data.append([
            str(i),
            r.get("display_name") or r.get("ingame_name") or "—",
            r.get("discord") or "—",
            _team_label(r.get("team")),
            _registration_status_label(r.get("status")),
        ])
    t = Table(data, colWidths=[1.2 * cm, 7 * cm, 4 * cm, 2.5 * cm, 3 * cm], repeatRows=1)
    t.setStyle(_table_style())
    story.append(t)
    doc.build(story, onFirstPage=_page_bg, onLaterPages=_page_bg)
    return buf.getvalue()


def pdf_f1_leaderboard(challenge: dict, track: dict, entries: list, pdf_sponsors: list | None = None, pdf_branding: dict | None = None) -> bytes:
    buf = io.BytesIO()
    doc = _doc(buf, f"F1 {challenge.get('title','')} - {track.get('name','') if track else ''}", sponsors=pdf_sponsors, branding=pdf_branding)
    styles = _base_styles()
    story = []
    _header(story, styles, f"F1 Fast Lap · {track.get('name','')}", challenge.get("title", ""))
    data = [["Rang", "Fahrer", "Beste Zeit", "Abstand", "Versuche"]]
    for e in entries:
        data.append([str(e.get("rank", "")),
                     e.get("display_name", "—"),
                     e.get("time_str", "—"),
                     e.get("gap_str") or ("Leader" if e.get("rank") == 1 else ""),
                     str(e.get("attempts", ""))])
    t = Table(data, colWidths=[1.5 * cm, 7 * cm, 3.5 * cm, 3 * cm, 2.5 * cm], repeatRows=1)
    t.setStyle(_table_style())
    story.append(t)
    doc.build(story, onFirstPage=_page_bg, onLaterPages=_page_bg)
    return buf.getvalue()


def _pdf_registration_name(registration: dict | None) -> str:
    return str(
        (registration or {}).get("display_name")
        or (registration or {}).get("ingame_name")
        or "TBD"
    )


def _pdf_slot_position(slot: dict) -> int:
    try:
        return int(slot.get("position") or slot.get("slot") or 999)
    except (TypeError, ValueError):
        return 999


def _pdf_match_slots(match: dict) -> list[dict]:
    if match.get("slots"):
        return sorted(
            match.get("slots") or [],
            key=_pdf_slot_position,
        )
    return [
        {"position": 1, "registration_id": match.get("participant_a_id")},
        {"position": 2, "registration_id": match.get("participant_b_id")},
    ]


def _pdf_result_value(result: dict | None, *, include_rank: bool = False) -> str:
    if not result:
        return ""
    value = result.get("points")
    suffix = " P"
    if value is None:
        value = result.get("score")
        suffix = ""
    if value is None and result.get("time_ms") is not None:
        value = f"{result['time_ms']} ms"
        suffix = ""
    rank = result.get("rank")
    if value is not None and include_rank and rank is not None:
        return f"#{rank} · {value}{suffix}"
    if value is not None:
        return f"{value}{suffix}"
    return f"#{rank}" if rank is not None else ""


def _pdf_duel_row(match: dict, reg_map: dict) -> list[str]:
    slots = _pdf_match_slots(match)
    slot_a = slots[0] if slots else {}
    slot_b = slots[1] if len(slots) > 1 else {}
    result_map = {
        result.get("registration_id"): result
        for result in match.get("results") or []
        if result.get("registration_id")
    }
    registration_a = slot_a.get("registration_id")
    registration_b = slot_b.get("registration_id")
    score_a = _pdf_result_value(result_map.get(registration_a))
    score_b = _pdf_result_value(result_map.get(registration_b))
    if not match.get("slots"):
        score_a = str(match.get("score_a", 0))
        score_b = str(match.get("score_b", 0))
    return [
        match.get("round_name") or f"R{match.get('round')}",
        _pdf_registration_name(reg_map.get(registration_a)),
        f"{score_a or '—'} : {score_b or '—'}",
        _pdf_registration_name(reg_map.get(registration_b)),
        _pdf_datetime_label(match.get("scheduled_at")),
        match.get("station_label") or match.get("station_name") or match.get("station_id") or "—",
        _match_status_label(match.get("status")),
    ]


def _pdf_multi_slot_rows(match: dict, reg_map: dict) -> list[list[str]]:
    result_map = {
        result.get("registration_id"): result
        for result in match.get("results") or []
        if result.get("registration_id")
    }
    rows = []
    slots = _pdf_match_slots(match)
    for index, slot in enumerate(slots):
        registration_id = slot.get("registration_id")
        name = _pdf_registration_name(reg_map.get(registration_id))
        value = _pdf_result_value(result_map.get(registration_id), include_rank=True)
        rows.append([
            (match.get("round_name") or f"R{match.get('round')}") if index == 0 else "",
            f"{name} ({value})" if value else name,
            _pdf_datetime_label(match.get("scheduled_at")) if index == 0 else "",
            (match.get("station_label") or match.get("station_name") or match.get("station_id") or "—") if index == 0 else "",
            _match_status_label(match.get("status")) if index == 0 else "",
        ])
    return rows or [[
        match.get("round_name") or f"R{match.get('round')}",
        "TBD",
        _pdf_datetime_label(match.get("scheduled_at")),
        match.get("station_label") or match.get("station_name") or match.get("station_id") or "—",
        _match_status_label(match.get("status")),
    ]]


# ReportLab bricht einfache Zeichenketten in einer Tabelle nicht um: ein langer
# Name lief deshalb aus seiner Spalte in die Nachbarspalte. Das war eine der
# gemeldeten Kollisionen - sichtbar erst bei Namen, die lang genug sind.
def _fit_rows_to_columns(rows: list[list[str]], widths: list[float],
                         padding: float = 16.0, font_name: str = "Helvetica",
                         font_size: int = 9) -> list[list[str]]:
    fitted = []
    for row in rows:
        fitted.append([
            _truncate_to_width(str(cell), max(10.0, widths[index] - padding), font_name, font_size)
            if index < len(widths) else str(cell)
            for index, cell in enumerate(row)
        ])
    return fitted


def _pdf_match_table(matches: list, reg_map: dict) -> tuple[list[str], list[list[str]], list]:
    multi_slot = any(len(_pdf_match_slots(match)) > 2 for match in matches)
    if multi_slot:
        headers = ["Runde", "Teilnehmer / Ergebnis", "Zeit", "Station", "Status"]
        rows = [row for match in matches for row in _pdf_multi_slot_rows(match, reg_map)]
        widths = [3 * cm, 13 * cm, 3.25 * cm, 3 * cm, 3.25 * cm]
    else:
        headers = ["Runde", "Teilnehmer A", "vs", "Teilnehmer B", "Zeit", "Station", "Status"]
        rows = [_pdf_duel_row(match, reg_map) for match in matches]
        # Die Zeitspalte muss "13.09.2026 21:30" ganz fassen; mit 3 cm blieb
        # davon "13.09.2026 21:..." stehen.
        widths = [3 * cm, 5.7 * cm, 2.2 * cm, 5.7 * cm, 3.7 * cm, 2.6 * cm, 3.2 * cm]
    return headers, _fit_rows_to_columns(rows, widths), widths


def pdf_matches(tournament: dict, matches: list, reg_map: dict, pdf_sponsors: list | None = None, pdf_branding: dict | None = None) -> bytes:
    buf = io.BytesIO()
    doc = _doc(buf, f"Matchplan - {tournament.get('title','')}", "landscape", sponsors=pdf_sponsors, branding=pdf_branding)
    styles = _base_styles()
    story = []
    _header(story, styles, "Matchplan", tournament.get("title", ""))
    headers, rows, widths = _pdf_match_table(matches, reg_map)
    t = Table([headers, *rows], colWidths=widths, repeatRows=1)
    t.setStyle(_table_style())
    story.append(t)
    doc.build(story, onFirstPage=_page_bg, onLaterPages=_page_bg)
    return buf.getvalue()


def _pdf_number(value) -> str:
    """Zahlen wie auf der Website: ganze ohne Komma, sonst mit deutschem Komma (Schweizer System: 2,5 Punkte). Fehlt
    der Wert, steht ein Strich - eine erfundene 0 wäre falsch."""
    if value is None:
        return "–"
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "0"
    if float(value).is_integer():
        return str(int(value))
    return f"{round(value, 2):g}".replace(".", ",")


def _pdf_signed(value) -> str:
    """Differenz mit Vorzeichen. Das Minus bleibt ein Bindestrich: die PDF-Schrift (Helvetica) kennt das Minuszeichen
    der Website nicht."""
    text = _pdf_number(value)
    if isinstance(value, (int, float)) and value > 0:
        return f"+{text}"
    return text


def _pdf_reached(value) -> str:
    """Wie weit jemand kam: der Rundenname aus dem Baum („Halbfinale“, „Loser Runde 4“), sonst die Nummer der Runde."""
    if isinstance(value, str) and value.strip():
        return value.strip()
    return _pdf_number(value)


def _first(row: dict, *keys):
    for key in keys:
        if row.get(key) is not None:
            return row.get(key)
    return None


# Spalten der Rangliste je Art (#2121) - dieselben wie in der Tabelle der Website (lib/standingsTable.js).
_STANDING_COLUMNS = {
    "league": [("Sp", ("played",), _pdf_number), ("S", ("won",), _pdf_number), ("U", ("drawn",), _pdf_number),
               ("N", ("lost",), _pdf_number), ("Diff", ("score_diff",), _pdf_signed), ("Pkt", ("points",), _pdf_number)],
    "swiss": [("Sp", ("played",), _pdf_number), ("S", ("won",), _pdf_number), ("U", ("drawn",), _pdf_number),
              ("N", ("lost",), _pdf_number), ("BHZ", ("buchholz",), _pdf_number), ("Pkt", ("points",), _pdf_number)],
    # Mit Median-Buchholz (#1559) - nur, wenn er bei Punktgleichheit zählt und die Zeilen ihn tragen.
    "swiss_median": [("Sp", ("played",), _pdf_number), ("S", ("won",), _pdf_number), ("U", ("drawn",), _pdf_number),
                     ("N", ("lost",), _pdf_number), ("MBHZ", ("median_buchholz",), _pdf_number),
                     ("BHZ", ("buchholz",), _pdf_number), ("Pkt", ("points",), _pdf_number)],
    "ffa": [("Sp", ("played",), _pdf_number), ("Siege", ("won", "wins"), _pdf_number),
            ("Ø Platz", ("avg_rank",), _pdf_number), ("Punkte", ("points",), _pdf_number)],
    "knockout": [("Siege", ("won", "wins"), _pdf_number), ("Niederlagen", ("lost", "losses"), _pdf_number),
                 ("Erreicht", ("reached", "furthest_round"), _pdf_reached)],
    # Ohne Turnierbaum (Fast-Lap-Championship): Siege, Niederlagen und Punkte wie bisher.
    "plain": [("Siege", ("won", "wins"), _pdf_number), ("Niederlagen", ("lost", "losses"), _pdf_number),
              ("Punkte", ("points",), _pdf_number)],
}


def _standings_kind(tournament: dict, rows: list[dict]) -> str:
    from services.round_labels import HEAT_FORMATS

    if any("score_diff" in row for row in rows):
        return "league"
    if any("median_buchholz" in row for row in rows):
        return "swiss_median"
    if any("buchholz" in row for row in rows):
        return "swiss"
    if (tournament or {}).get("format") in HEAT_FORMATS:
        return "ffa"
    if any("furthest_round" in row for row in rows):
        return "knockout"
    return "plain"


def _pdf_group_title(group: dict, index: int) -> str:
    if group.get("name"):
        return str(group["name"])
    return f"Gruppe {str(group['group_key']).upper()}" if group.get("group_key") else f"Gruppe {index + 1}"


_EXIT_SUFFIX = {"withdrawn": "ausgetreten", "disqualified": "disqualifiziert"}
# Schweizer System (#1559): weiter oder raus nach der Abschlussregel - dieselben Wörter wie in der Webtabelle.
_SWISS_STATUS_TEXT = {"advanced": "weiter", "eliminated": "ausgeschieden", "tied": "Gleichstand an der Grenze"}
# Zonen für Auf- und Abstieg (F.2, #1627): dieselben Wörter und Farben wie in der Webtabelle (lib/leagueTable.js ZONE_LABELS).
# Nie nur über die Farbe (#1648): die beiden Relegationen heißen verschieden - der Druck hat keine Pfeil-Schrift, das Wort trägt.
_ZONE_TEXT = {"promotion": "Aufstieg", "playoff_promotion": "Relegation um den Aufstieg",
              "playoff_relegation": "Relegation gegen den Abstieg", "relegation": "Abstieg"}
_ZONE_COLORS = {"promotion": colors.HexColor("#1FD08E"), "playoff_promotion": colors.HexColor("#8FE8C7"),
                "playoff_relegation": colors.HexColor("#FFCFA1"), "relegation": colors.HexColor("#FF9F43")}


def _standing_name(row: dict) -> str:
    """Der Name in der Rangliste - am Tabellenende einer Liga-Staffel mit „(ausgetreten)“ bzw. „(disqualifiziert)“ (E.1)."""
    name = str(row.get("display_name") or "Teilnehmer")
    suffix = _EXIT_SUFFIX.get(((row.get("exit") or {}) if isinstance(row.get("exit"), dict) else {}).get("kind"))
    notes = [suffix] if suffix else []
    if _SWISS_STATUS_TEXT.get(row.get("swiss_status") or ""):
        notes.append(_SWISS_STATUS_TEXT[row["swiss_status"]])
    # Angefochtene Ergebnisse (E.2, #1619): wie in der Webtabelle - sie zählen vorläufig, die Zeile sagt es.
    contested = row.get("contested") if isinstance(row.get("contested"), int) and not isinstance(row.get("contested"), bool) else 0
    if contested > 0:
        notes.append("1 Spiel in Klärung" if contested == 1 else f"{contested} Spiele in Klärung")
    # Nachmeldung (#2422): wie in Webtabelle und TV - erklärt die kleinere Spielzahl.
    if row.get("late_entry") is True:
        from services.bracket_common import late_entry_note

        notes.append(late_entry_note(True, row.get("late_from_week")))
    if _ZONE_TEXT.get(row.get("zone") or ""):
        notes.append(_ZONE_TEXT[row["zone"]])
    return f"{name} ({', '.join(notes)})" if notes else name


def _pdf_standings_tables(tournament: dict, rows: list) -> list[dict]:
    """Die Tabellen des Ergebnis-PDFs (#2121): je Gruppe eine (mit Namen), sonst eine; Spalten je Art der Tabelle, der
    Namenskopf „Team“ bei Team-Turnieren."""
    tournament = tournament or {}
    name_head = "Team" if (tournament.get("team_mode") or "solo") != "solo" else "Name"
    grouped = [entry for entry in rows or [] if isinstance(entry, dict) and isinstance(entry.get("standings"), list)]
    sections = (
        [(_pdf_group_title(entry.get("group") or {}, index), entry["standings"]) for index, entry in enumerate(grouped)]
        if grouped else [("", [row for row in rows or [] if isinstance(row, dict)])]
    )
    tables = []
    for title, section_rows in sections:
        columns = _STANDING_COLUMNS[_standings_kind(tournament, section_rows)]
        tables.append({
            "title": title,
            # Der Rundenname braucht Platz, die Zahlen nicht.
            "wide": [index for index, (label, _keys, _fmt) in enumerate(columns) if label == "Erreicht"],
            "headers": ["Platz", name_head, *[label for label, _keys, _fmt in columns]],
            # Zone je Zeile (Liga-Staffel, F.2): ein farbiger Strich links - nur bei Zeilen mit Zone.
            "zones": [row.get("zone") if row.get("zone") in _ZONE_COLORS else None for row in section_rows],
            "rows": [
                [str(row.get("rank", "")), _standing_name(row),
                 *[fmt(_first(row, *keys)) for _label, keys, fmt in columns]]
                for row in section_rows
            ],
        })
    return tables


def pdf_standings(tournament: dict, rows: list, pdf_sponsors: list | None = None, pdf_branding: dict | None = None,
                  rewards: list[list[str]] | None = None) -> bytes:
    """Rangliste bzw. Tabelle. ``rewards`` (F.4, #2214): je Belohnung einer abgeschlossenen Liga-Staffel ``[Platz, Belohnung, Art,
    Inhaber]`` - steht als Abschnitt „Belohnungen“ unter der Tabelle."""
    buf = io.BytesIO()
    doc = _doc(buf, f"Rangliste - {tournament.get('title','')}", sponsors=pdf_sponsors, branding=pdf_branding)
    styles = _base_styles()
    story = []
    _header(story, styles, "Rangliste", tournament.get("title", ""))
    tables = _pdf_standings_tables(tournament, rows)
    # A4 hoch: 18 cm Platz - Rang und Zahlen schmal, der Name nimmt den Rest.
    for table in tables:
        numbers = len(table["headers"]) - 2
        number_width = 1.6 * cm if numbers > 3 else 2.6 * cm
        columns = [5 * cm if index in table["wide"] else number_width for index in range(numbers)]
        widths = [1.5 * cm, 18 * cm - 1.5 * cm - sum(columns), *columns]
        body = table["rows"] or [["", "Noch keine Ergebnisse", *[""] * numbers]]
        t = Table([table["headers"], *_fit_rows_to_columns(body, widths)], colWidths=widths, repeatRows=1)
        t.setStyle(_table_style())
        marks = [("LINEBEFORE", (0, index), (0, index), 4, _ZONE_COLORS[zone])
                 for index, zone in enumerate(table.get("zones") or [], start=1) if zone]
        if marks:
            t.setStyle(TableStyle(marks))
        if table["title"]:
            # Die Gruppenüberschrift bleibt bei ihrer Tabelle - nie allein unten auf einer Seite.
            story.append(KeepTogether([Paragraph(escape(_normalize_pdf_text(table["title"])), styles["TLSSection"]), t]))
        else:
            story.append(t)
    if rewards:
        widths = [3 * cm, 5 * cm, 2.5 * cm, 7.5 * cm]
        body = [[_normalize_pdf_text(cell) for cell in row] for row in rewards]
        reward_table = Table([["Platz", "Belohnung", "Art", "Bekommen"], *_fit_rows_to_columns(body, widths)], colWidths=widths, repeatRows=1)
        reward_table.setStyle(_table_style())
        story.append(KeepTogether([Paragraph("Belohnungen", styles["TLSSection"]), reward_table]))
    doc.build(story, onFirstPage=_page_bg, onLaterPages=_page_bg)
    return buf.getvalue()


def pdf_league_overall(title: str, sections: list[dict], pdf_sponsors: list | None = None, pdf_branding: dict | None = None,
                       note: str = "") -> bytes:
    """Gesamtwertung einer Liga über Seasons (F.5, #2215): je Abschnitt (Co-Teams, Spieler) Platz, Name, Punkte je Season und Summe.
    ``sections``: ``[{title, headers, rows}]``; ein Streichergebnis steht in Klammern."""
    buf = io.BytesIO()
    doc = _doc(buf, f"Gesamtwertung - {title}", orientation="landscape", sponsors=pdf_sponsors, branding=pdf_branding)
    styles = _base_styles()
    story = []
    _header(story, styles, "Gesamtwertung", title)
    if note:
        story.append(Paragraph(escape(_normalize_pdf_text(note)), styles["TLSBody"]))
        story.append(Spacer(1, 6))
    # A4 quer: 25,7 cm Platz - Platz und Zahlen schmal, der Name nimmt den Rest.
    for section in sections:
        numbers = len(section["headers"]) - 2
        number_width = min(2.6 * cm, (25.7 * cm - 1.5 * cm - 6 * cm) / max(numbers, 1))
        widths = [1.5 * cm, 25.7 * cm - 1.5 * cm - number_width * numbers, *[number_width] * numbers]
        body = [[_normalize_pdf_text(str(cell)) for cell in row] for row in section["rows"]] or [["", "Noch niemand in der Wertung", *[""] * numbers]]
        table = Table([section["headers"], *_fit_rows_to_columns(body, widths)], colWidths=widths, repeatRows=1)
        table.setStyle(_table_style())
        story.append(Paragraph(escape(_normalize_pdf_text(section["title"])), styles["TLSSection"]))
        story.append(table)
    doc.build(story, onFirstPage=_page_bg, onLaterPages=_page_bg)
    return buf.getvalue()


def pdf_checkin(tournament: dict, registrations: list, pdf_sponsors: list | None = None, pdf_branding: dict | None = None) -> bytes:
    buf = io.BytesIO()
    doc = _doc(buf, f"Check-in - {tournament.get('title','')}", sponsors=pdf_sponsors, branding=pdf_branding)
    styles = _base_styles()
    story = []
    _header(story, styles, "Check-in Liste", tournament.get("title", ""))
    data = [["#", "Spieler", "Discord", "Check-in", "Unterschrift"]]
    for i, r in enumerate(registrations, 1):
        checked = "☑" if r.get("status") == "checked_in" else "☐"
        data.append([str(i), r.get("display_name", "—"), r.get("discord") or "—", checked, "________________"])
    t = Table(data, colWidths=[1.2 * cm, 6 * cm, 4 * cm, 2 * cm, 5 * cm], repeatRows=1)
    t.setStyle(_table_style())
    story.append(t)
    doc.build(story, onFirstPage=_page_bg, onLaterPages=_page_bg)
    return buf.getvalue()


def _fit_font_size(text: str, max_width: float, font_name: str = "Helvetica-Bold", start: int = 72, minimum: int = 28) -> int:
    value = str(text or "").strip() or "Station"
    size = start
    while size > minimum and stringWidth(value, font_name, size) > max_width:
        size -= 2
    return size


def _truncate_to_width(text: str, max_width: float, font_name: str, font_size: int) -> str:
    value = str(text or "").strip()
    if stringWidth(value, font_name, font_size) <= max_width:
        return value
    suffix = "..."
    while value and stringWidth(value + suffix, font_name, font_size) > max_width:
        value = value[:-1].rstrip()
    return (value + suffix) if value else suffix


def _wrap_to_width(text: str, max_width: float, font_name: str, font_size: int, max_lines: int) -> list[str]:
    words = str(text or "").strip().split()
    if not words:
        return [""]
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if not current or stringWidth(candidate, font_name, font_size) <= max_width:
            current = candidate
            continue
        lines.append(current)
        current = word
        if len(lines) >= max_lines:
            break
    if current and len(lines) < max_lines:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
    if lines:
        lines[-1] = _truncate_to_width(lines[-1], max_width, font_name, font_size)
    return lines


# Helvetica ragt rund 0,76 der Schriftgröße über die Grundlinie und 0,24
# darunter. Wer Blöcke stapelt, muss damit rechnen.
TEXT_ASCENT = 0.76
TEXT_DESCENT = 0.24


def _fit_lines(text: str, max_width: float, font_name: str, start_size: int,
               min_size: int, max_lines: int) -> tuple[list[str], int]:
    """Zeilen und Schriftgröße - dieselbe Rechnung, die auch gezeichnet wird."""
    value = str(text or "").strip()
    size = start_size
    lines = [value]
    while size > min_size:
        lines = _wrap_to_width(value, max_width, font_name, size, max_lines)
        if len(lines) <= max_lines and all(stringWidth(line, font_name, size) <= max_width for line in lines):
            break
        size -= 1
    return _wrap_to_width(value, max_width, font_name, size, max_lines), size


def text_block(top: float, text: str, *, max_width: float, start_size: int, min_size: int,
               font_name: str = "Helvetica-Bold", max_lines: int = 2,
               leading_factor: float = 1.1, gap_before: float = 0.0) -> dict:
    """Ein Textblock, gestapelt an seiner Oberkante statt an der Grundlinie.

    Genau hier steckte der Fehler auf der Urkunde: der Code rückte um einen
    festen Abstand weiter und setzte dort die *Grundlinie* der nächsten Zeile.
    Bei 35 pt ragt die Versalhöhe aber 0,86 cm über die Grundlinie, während der
    Abstand 0,72 cm betrug - die Überschrift lief zwangsläufig in die Zeile
    darüber. Ein Block kennt jetzt Oberkante, Höhe und Unterkante, und ein
    Stapel daraus kann sich nicht mehr selbst überlappen.
    """
    lines, size = _fit_lines(text, max_width, font_name, start_size, min_size, max_lines)
    block_top = top - gap_before
    leading = size * leading_factor
    height = size * TEXT_ASCENT + leading * (len(lines) - 1) + size * TEXT_DESCENT
    return {
        "lines": lines,
        "size": size,
        "font": font_name,
        "leading": leading,
        "top": block_top,
        "first_baseline": block_top - size * TEXT_ASCENT,
        "bottom": block_top - height,
        "height": height,
    }


def _draw_text_block(canvas, block: dict, center_x: float, color) -> float:
    canvas.setFillColor(color)
    canvas.setFont(block["font"], block["size"])
    y = block["first_baseline"]
    for line in block["lines"]:
        canvas.drawCentredString(center_x, y, line)
        y -= block["leading"]
    return block["bottom"]


def _certificate_stack_at(page_w: float, top: float, scale: float, *, subtitle: str,
                          headline: str, recipient: str, occasion: str) -> list[dict]:
    blocks = [text_block(
        top, subtitle.upper(), max_width=page_w - 5.2 * cm,
        start_size=9, min_size=7, max_lines=1, leading_factor=1.2, gap_before=0)]
    blocks.append(text_block(
        blocks[-1]["bottom"], headline.upper(), max_width=page_w - 4.6 * cm,
        start_size=max(19, int(34 * scale)), min_size=19, max_lines=2,
        leading_factor=1.10, gap_before=0.42 * cm * scale))
    blocks.append(text_block(
        blocks[-1]["bottom"], "AUSGEZEICHNET WIRD", max_width=page_w - 5.2 * cm,
        start_size=8.5, min_size=7, max_lines=1, leading_factor=1.2, gap_before=0.52 * cm * scale))
    blocks.append(text_block(
        blocks[-1]["bottom"], recipient, max_width=page_w - 4.0 * cm,
        start_size=max(18, int(36 * scale)), min_size=18, max_lines=2,
        leading_factor=1.06, gap_before=0.34 * cm * scale))
    blocks.append(text_block(
        blocks[-1]["bottom"], "für die Leistung bei", max_width=page_w - 5.2 * cm,
        font_name="Helvetica", start_size=9.5, min_size=8, max_lines=1,
        leading_factor=1.2, gap_before=0.62 * cm * scale))
    blocks.append(text_block(
        blocks[-1]["bottom"], occasion, max_width=page_w - 4.6 * cm,
        start_size=max(9, int(15 * scale)), min_size=9, max_lines=3,
        leading_factor=1.16, gap_before=0.26 * cm * scale))
    return blocks


def certificate_text_stack(page_w: float, top: float, *, subtitle: str, headline: str,
                           recipient: str, occasion: str, min_bottom: float = 0.0) -> list[dict]:
    """Der Kopf der Urkunde als Stapel: Untertitel, Titel, Hinweis, Name, Anlass.

    Als eigene Funktion, weil sie ohne Zeichenfläche auskommt und damit prüfbar
    ist. Zwei Zusagen hält sie ein, egal wie lang ein Name oder ein Turniertitel
    ist: kein Block ragt in den darüberliegenden, und der Stapel endet oberhalb
    von ``min_bottom`` - dort beginnt die Medaille, und dort war vorher kein
    Anschlag.
    """
    scale = 1.0
    blocks = _certificate_stack_at(page_w, top, scale, subtitle=subtitle, headline=headline,
                                   recipient=recipient, occasion=occasion)
    while blocks[-1]["bottom"] < min_bottom and scale > 0.55:
        scale -= 0.05
        blocks = _certificate_stack_at(page_w, top, scale, subtitle=subtitle, headline=headline,
                                       recipient=recipient, occasion=occasion)
    return blocks


def _draw_centered_wrapped(canvas, text: str, center_x: float, first_baseline_y: float, max_width: float,
                           font_name: str = "Helvetica-Bold", start_size: int = 30, min_size: int = 15,
                           max_lines: int = 2, leading_factor: float = 1.18) -> float:
    value = str(text or "").strip()
    size = start_size
    while size > min_size:
        lines = _wrap_to_width(value, max_width, font_name, size, max_lines)
        if len(lines) <= max_lines and all(stringWidth(line, font_name, size) <= max_width for line in lines):
            break
        size -= 1
    lines = _wrap_to_width(value, max_width, font_name, size, max_lines)
    canvas.setFont(font_name, size)
    y = first_baseline_y
    leading = size * leading_factor
    for line in lines:
        canvas.drawCentredString(center_x, y, line)
        y -= leading
    return y


def pdf_station_signs(
    tournament: dict,
    stations: list,
    pdf_sponsors: list | None = None,
    pdf_branding: dict | None = None,
    orientation: str = "portrait",
) -> bytes:
    """One print-friendly page per station for event signage."""
    buf = io.BytesIO()
    page_size = landscape(A4) if orientation == "landscape" else A4
    c = pdf_canvas.Canvas(buf, pagesize=page_size, pageCompression=1)
    page_w, page_h = page_size

    class _Doc:
        pagesize = page_size
        page = 1

    doc = _Doc()
    branding = pdf_branding or {}
    sponsors = pdf_sponsors or []
    rows = stations or [{"name": "Station", "device_type": "", "notes": ""}]

    for page, station in enumerate(rows, 1):
        doc.page = page
        c.setFillColor(PAPER)
        c.rect(0, 0, page_w, page_h, fill=1, stroke=0)
        c.setFillColor(CYAN)
        c.rect(0, page_h - 4, page_w, 4, fill=1, stroke=0)
        _draw_brand_header(c, doc, branding)

        content_top = page_h - 2.90 * cm
        content_bottom = 3.35 * cm
        content_h = content_top - content_bottom
        center_y = content_bottom + content_h * (0.54 if orientation == "landscape" else 0.52)

        c.setStrokeColor(RULE)
        c.setLineWidth(1.2)
        c.roundRect(1.65 * cm, content_bottom, page_w - 3.3 * cm, content_h, 8, stroke=1, fill=0)

        station_name = _normalize_pdf_text(station.get("name") or station.get("label") or station.get("id") or "Station")
        device = _normalize_pdf_text(station.get("device_type") or "")
        notes = _normalize_pdf_text(station.get("notes") or "")
        tournament_title = _normalize_pdf_text(tournament.get("title") or "THE LION SQUAD - eSPORTS Event")

        c.setFillColor(CYAN_INK)
        c.setFont("Helvetica-Bold", 13 if orientation == "landscape" else 11)
        c.drawCentredString(page_w / 2, content_top - 1.05 * cm, "SPIELSTATION")

        c.setFillColor(INK)
        name_font_size = _fit_font_size(
            station_name.upper(),
            page_w - 4.2 * cm,
            start=104 if orientation == "landscape" else 82,
            minimum=40 if orientation == "landscape" else 32,
        )
        c.setFont("Helvetica-Bold", name_font_size)
        c.drawCentredString(page_w / 2, center_y + (0.95 * cm if orientation == "landscape" else 1.90 * cm), station_name.upper())

        if device:
            c.setFillColor(CYAN_INK)
            c.setFont("Helvetica-Bold", 28 if orientation == "landscape" else 23)
            c.drawCentredString(page_w / 2, center_y - (0.75 * cm if orientation == "landscape" else 0.05 * cm), device.upper())

        c.setFillColor(INK)
        _draw_centered_wrapped(
            c,
            tournament_title,
            page_w / 2,
            center_y - (1.88 * cm if orientation == "landscape" else 1.32 * cm),
            page_w - 5.2 * cm,
            start_size=16 if orientation == "landscape" else 15,
            min_size=10,
            max_lines=2,
            leading_factor=1.16,
        )

        if notes:
            c.setFillColor(INK_SOFT)
            c.setFont("Helvetica", 12)
            c.drawCentredString(
                page_w / 2,
                center_y - (3.05 * cm if orientation == "landscape" else 2.52 * cm),
                _truncate_to_width(notes, page_w - 5.6 * cm, "Helvetica", 12),
            )

        c.setStrokeColor(CYAN_INK)
        c.setLineWidth(1.5)
        c.line(3.8 * cm, content_bottom + 1.55 * cm, page_w - 3.8 * cm, content_bottom + 1.55 * cm)

        # Sass vorher genau auf der Rahmenlinie. Innerhalb des Rahmens ist Platz,
        # und unterhalb davon beginnt bereits das Sponsorenband.
        c.setFillColor(INK_SOFT)
        c.setFont("Helvetica-Bold", 8)
        c.drawCentredString(page_w / 2, content_bottom + 0.62 * cm, "THE LION SQUAD - eSPORTS")

        _draw_sponsor_footer(c, doc, sponsors)
        c.setFillColor(INK_FAINT)
        c.setFont("Helvetica", 7)
        c.drawString(2 * cm, 0.72 * cm, _created_line())
        c.drawRightString(page_w - 2 * cm, 0.72 * cm, f"Station {page}/{len(rows)}")
        c.showPage()

    c.save()
    return buf.getvalue()


def _certificate_page(canvas, doc, certificate: dict, branding: dict | None, sponsors: list | None) -> None:
    page_w, page_h = doc.pagesize
    branding = branding or {}
    source = certificate.get("source") or {}
    row = certificate.get("row") or {}
    rank = row.get("rank") or certificate.get("rank")
    title = _normalize_pdf_text(source.get("title") or CLUB_NAME)
    recipient = _normalize_pdf_text(row.get("display_name") or certificate.get("display_name") or "Teilnehmer")
    category = _normalize_pdf_text(certificate.get("category") or "Gesamtwertung")
    subtitle = _normalize_pdf_text(certificate.get("subtitle") or source.get("subtitle") or "eSports")
    # Ein eigenes Urkundenbild bleibt möglich; ohne das wird gekachelt.
    watermark_path = (
        _brand_asset_path(source.get("certificate_watermark_url"))
        or _brand_asset_path((branding or {}).get("mascot_url"))
        or _brand_asset_path((branding or {}).get("qr_logo_url"))
        or _brand_asset_path("/assets/brand/tls-mascot.png")
    )
    # Beim Wasserzeichen darf es das Maskottchen sein: gezeichnet wird dort nur
    # seine Form, die Farbe der Vorlage spielt keine Rolle.
    mascot_path = (
        _light_brand_path(branding)
        or _brand_asset_path((branding or {}).get("mascot_url"))
        or _brand_asset_path("/assets/brand/tls-mascot.png")
    )

    # Heller Grund, darauf das Banner des Spiels als Wasserzeichen über die
    # ganze Seite. Vorher lag darüber ein Schleier mit 76 % Deckkraft: das
    # Banner war praktisch unsichtbar und die Urkunde eine schwarze Fläche.
    canvas.setFillColor(PAPER)
    canvas.rect(0, 0, page_w, page_h, fill=1, stroke=0)
    # Das Maskottchen als versetztes Muster über die ganze Seite. Ein
    # Turnierbanner als Wasserzeichen sah quer über der Urkunde nach einem
    # zweiten Text aus - man las Fragmente wie "BEWEISE DEIN KÖNNEN" mitten
    # durch den Namen. Ein wiederholtes Zeichen trägt keine Bedeutung und
    # bleibt deshalb Hintergrund.
    if watermark_path:
        _draw_tiled_watermark(canvas, watermark_path, page_w, page_h)
    canvas.setFillColor(CYAN)
    canvas.rect(0, page_h - 4, page_w, 4, fill=1, stroke=0)
    canvas.setFillColor(GOLD)
    canvas.rect(0, page_h - 6.2, page_w, 1.2, fill=1, stroke=0)

    _draw_brand_header(canvas, doc, branding)

    border_x = 1.25 * cm
    border_y = 3.22 * cm
    border_w = page_w - 2.5 * cm
    border_h = page_h - 6.30 * cm
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(1.2)
    canvas.roundRect(border_x, border_y, border_w, border_h, 8, stroke=1, fill=0)
    canvas.setStrokeColor(GOLD_INK)
    canvas.setLineWidth(0.9)
    canvas.roundRect(border_x + 0.24 * cm, border_y + 0.24 * cm, border_w - 0.48 * cm, border_h - 0.48 * cm, 5, stroke=1, fill=0)
    canvas.setStrokeColor(CYAN)
    canvas.setLineWidth(1.0)
    corner = 1.35 * cm
    for x0, y0, sx, sy in (
        (border_x + 0.52 * cm, border_y + border_h - 0.52 * cm, 1, -1),
        (border_x + border_w - 0.52 * cm, border_y + border_h - 0.52 * cm, -1, -1),
        (border_x + 0.52 * cm, border_y + 0.52 * cm, 1, 1),
        (border_x + border_w - 0.52 * cm, border_y + 0.52 * cm, -1, 1),
    ):
        canvas.line(x0, y0, x0 + sx * corner, y0)
        canvas.line(x0, y0, x0, y0 + sy * corner)

    canvas.saveState()
    canvas.translate(1.02 * cm, page_h / 2)
    canvas.rotate(90)
    canvas.setFillColor(INK_FAINT)
    canvas.setFont("Helvetica-Bold", 6.5)
    canvas.drawCentredString(0, 0, "THE LION SQUAD - eSPORTS · URKUNDE")
    canvas.restoreState()

    # Der Kopf wird gestapelt statt an festen Grundlinien gesetzt. Die
    # Medaillengruppe darunter ist der Anschlag, unter den er nicht rutschen
    # darf - und sie rückt umgekehrt nach oben nach, wenn der Kopf kurz ist,
    # damit in der Mitte kein Loch stehen bleibt.
    medal_floor = 11.15 * cm
    medal_cy = medal_floor
    stack = certificate_text_stack(
        page_w,
        page_h - 3.95 * cm,
        subtitle=_normalize_pdf_text(subtitle),
        headline=_certificate_title(rank),
        recipient=recipient,
        occasion=title,
        min_bottom=medal_floor + 1.7 * cm,
    )
    # Nach oben nachrücken, aber nie so weit, dass die Kennzahlen darunter
    # bedrängt werden.
    medal_cy = min(stack[-1]["bottom"] - 1.75 * cm, 13.9 * cm)
    medal_cy = max(medal_cy, medal_floor)
    _draw_text_block(canvas, stack[0], page_w / 2, CYAN_INK)
    _draw_text_block(canvas, stack[1], page_w / 2, INK)
    _draw_text_block(canvas, stack[2], page_w / 2, GOLD_INK)
    recipient_bottom = _draw_text_block(canvas, stack[3], page_w / 2, INK)
    canvas.setStrokeColor(GOLD_INK)
    canvas.setLineWidth(0.75)
    canvas.line(4.0 * cm, recipient_bottom + 0.16 * cm, page_w - 4.0 * cm, recipient_bottom + 0.16 * cm)
    _draw_text_block(canvas, stack[4], page_w / 2, INK_SOFT)
    _draw_text_block(canvas, stack[5], page_w / 2, INK)

    medal_cx = page_w / 2
    canvas.setFillColor(PAPER)
    canvas.setStrokeColor(GOLD_INK)
    canvas.setLineWidth(1.4)
    canvas.circle(medal_cx, medal_cy, 1.26 * cm, stroke=1, fill=1)
    canvas.setStrokeColor(CYAN_INK)
    canvas.setLineWidth(0.6)
    canvas.circle(medal_cx, medal_cy, 1.04 * cm, stroke=1, fill=0)
    canvas.setFillColor(GOLD_INK)
    canvas.setFont("Helvetica-Bold", 21)
    canvas.drawCentredString(medal_cx, medal_cy + 0.08 * cm, _placement_label(rank).split(" ")[0])
    canvas.setFillColor(INK_SOFT)
    canvas.setFont("Helvetica-Bold", 5.8)
    canvas.drawCentredString(medal_cx, medal_cy - 0.48 * cm, "PLATZIERUNG")

    canvas.setFillColor(CYAN_INK)
    canvas.setFont("Helvetica-Bold", 15)
    canvas.drawCentredString(page_w / 2, medal_cy - 1.89 * cm, _placement_label(rank).upper())
    canvas.setFillColor(INK_SOFT)
    canvas.setFont("Helvetica-Bold", 9)
    canvas.drawCentredString(page_w / 2, medal_cy - 2.49 * cm, _truncate_to_width(category.upper(), page_w - 5.0 * cm, "Helvetica-Bold", 9))

    metrics = [m for m in (certificate.get("metrics") or []) if m and (m.get("value") not in (None, ""))]
    if metrics:
        visible_metrics = metrics[:4]
        slot_w = min(4.15 * cm, (page_w - 4.8 * cm) / max(1, len(visible_metrics)))
        gap = 0.22 * cm
        total_w = slot_w * len(visible_metrics) + gap * (len(visible_metrics) - 1)
        start_x = (page_w - total_w) / 2
        metric_y = 7.18 * cm
        for index, metric in enumerate(visible_metrics):
            x = start_x + index * (slot_w + gap)
            canvas.setStrokeColor(RULE)
            canvas.setFillColor(TINT)
            canvas.roundRect(x, metric_y, slot_w, 1.20 * cm, 5, fill=1, stroke=1)
            canvas.setFillColor(GOLD_INK)
            canvas.setFont("Helvetica-Bold", 5.8)
            canvas.drawCentredString(x + slot_w / 2, metric_y + 0.78 * cm, str(metric.get("label") or "").upper()[:20])
            # "Spielberg | Red Bull Ring" wurde vorher hart auf
            # "Spielberg | Red B..." gekürzt. Erst verkleinern, dann kürzen -
            # ein Streckenname gehört ganz auf die Urkunde.
            value = _normalize_pdf_text(str(metric.get("value")))
            value_size = 11
            while value_size > 7 and stringWidth(value, "Helvetica-Bold", value_size) > slot_w - 0.30 * cm:
                value_size -= 0.5
            canvas.setFillColor(INK)
            canvas.setFont("Helvetica-Bold", value_size)
            canvas.drawCentredString(
                x + slot_w / 2, metric_y + 0.30 * cm,
                _truncate_to_width(value, slot_w - 0.30 * cm, "Helvetica-Bold", value_size))

    issued = _normalize_pdf_text(certificate.get("issued_label") or club_now().strftime("%d.%m.%Y"))
    canvas.setStrokeColor(INK_FAINT)
    canvas.setLineWidth(0.6)
    canvas.line(3.0 * cm, 5.05 * cm, 8.05 * cm, 5.05 * cm)
    canvas.line(page_w - 8.05 * cm, 5.05 * cm, page_w - 3.0 * cm, 5.05 * cm)
    canvas.setFillColor(INK_SOFT)
    canvas.setFont("Helvetica-Bold", 7)
    canvas.drawCentredString(5.52 * cm, 4.66 * cm, f"AUSGESTELLT AM {issued}".upper())
    canvas.drawCentredString(page_w - 5.52 * cm, 4.66 * cm, "TURNIERLEITUNG")

    if mascot_path:
        _draw_logo(canvas, mascot_path, (page_w - 1.78 * cm) / 2, 4.15 * cm, 1.78 * cm, 1.78 * cm, crop_transparent=True)

    _draw_sponsor_footer(canvas, doc, sponsors or [])
    canvas.setFillColor(INK_FAINT)
    canvas.setFont("Helvetica", 7)
    canvas.drawString(2 * cm, 0.72 * cm, _created_line())
    canvas.drawRightString(page_w - 2 * cm, 0.72 * cm, "Urkunde")


def pdf_certificates(
    certificates: list,
    pdf_sponsors: list | None = None,
    pdf_branding: dict | None = None,
) -> bytes:
    """A4 certificate pages for tournament and Fast-Lap placements."""
    buf = io.BytesIO()
    page_size = A4
    c = pdf_canvas.Canvas(buf, pagesize=page_size, pageCompression=1)

    class _Doc:
        pagesize = page_size
        page = 1

    doc = _Doc()
    rows = certificates or []
    if not rows:
        rows = [{"source": {"title": CLUB_NAME}, "row": {"display_name": "Teilnehmer", "rank": None}}]
    for page, certificate in enumerate(rows, 1):
        doc.page = page
        _certificate_page(c, doc, certificate, pdf_branding or {}, pdf_sponsors or [])
        c.showPage()
    c.save()
    return buf.getvalue()


def pdf_certificate(
    source: dict,
    row: dict,
    category: str = "Gesamtwertung",
    metrics: list | None = None,
    pdf_sponsors: list | None = None,
    pdf_branding: dict | None = None,
) -> bytes:
    return pdf_certificates(
        [{"source": source, "row": row, "category": category, "metrics": metrics or []}],
        pdf_sponsors=pdf_sponsors,
        pdf_branding=pdf_branding,
    )


def qr_badge_sources(branding: dict | None) -> tuple[Path | None, Path | None]:
    """Welches Bild in die Mitte eines QR-Codes gehört, und wie gezeichnet wird.

    Der Kreis in der Mitte ist weiß. Die Rückfallkette bestand vorher nur aus
    Bildern für dunklen Hintergrund: war ``qr_logo_url`` nicht gesetzt, blieb
    der Kreis leer, weil ein rein weißes Maskottchen auf Weiß nichts zeigt.

    Zurück kommt entweder ein Bild, das unverändert gezeichnet wird, oder eine
    Vorlage, von der nur die Silhouette gezeichnet wird - so trägt auch ein
    weißes Logo.
    """
    branding = branding or {}
    for key in ("qr_logo_url", "favicon_light_url", "logo_light_url"):
        path = _brand_asset_path(branding.get(key))
        if path:
            return path, None
    for key in ("mascot_url", "logo_url", "logo_dark_url"):
        path = _brand_asset_path(branding.get(key))
        if path:
            return None, path
    return None, _brand_asset_path("/assets/brand/tls-mascot.png")


def _draw_qr_code(canvas, value: str, x: float, y: float, size: float, branding: dict | None = None) -> None:
    widget = qr.QrCodeWidget(value, barLevel="H", barBorder=4)
    bounds = widget.getBounds()
    width = bounds[2] - bounds[0]
    height = bounds[3] - bounds[1]
    drawing = Drawing(size, size, transform=[size / width, 0, 0, size / height, 0, 0])
    drawing.add(widget)
    canvas.setFillColor(PAPER)
    canvas.roundRect(x - 1.2 * mm, y - 1.2 * mm, size + 2.4 * mm, size + 2.4 * mm, 7, fill=1, stroke=0)
    renderPDF.draw(drawing, canvas, x, y)

    logo_path, silhouette_path = qr_badge_sources(branding)
    badge_size = size * 0.205
    logo_size = badge_size * 0.76
    center_x = x + size / 2
    center_y = y + size / 2
    badge_r = badge_size / 2
    logo_x = center_x - logo_size / 2
    logo_y = center_y - logo_size / 2
    canvas.setFillColor(PAPER)
    canvas.circle(center_x, center_y, badge_r, fill=1, stroke=0)
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(max(0.9, size * 0.006))
    canvas.circle(center_x, center_y, badge_r, fill=0, stroke=1)
    if logo_path:
        _draw_logo(canvas, logo_path, logo_x, logo_y, logo_size, logo_size, crop_transparent=True)
    elif silhouette_path:
        _draw_watermark_logo(canvas, silhouette_path, center_x, center_y, logo_size,
                             opacity=1.0, tint=(20, 24, 29))


def pdf_qr_sign(
    title: str,
    url: str,
    subtitle: str = "",
    eyebrow: str = "QR CODE",
    pdf_sponsors: list | None = None,
    pdf_branding: dict | None = None,
) -> bytes:
    """A4 QR sign for registration, check-in, displays, and event wayfinding."""
    buf = io.BytesIO()
    page_size = A4
    c = pdf_canvas.Canvas(buf, pagesize=page_size, pageCompression=1)
    page_w, page_h = page_size

    class _Doc:
        pagesize = page_size
        page = 1

    doc = _Doc()
    branding = pdf_branding or {}

    c.setFillColor(PAPER)
    c.rect(0, 0, page_w, page_h, fill=1, stroke=0)
    c.setFillColor(CYAN)
    c.rect(0, page_h - 4, page_w, 4, fill=1, stroke=0)
    _draw_brand_header(c, doc, branding)

    c.setFillColor(CYAN_INK)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawCentredString(page_w / 2, page_h - 4.25 * cm, _normalize_pdf_text(eyebrow or "QR CODE").upper()[:64])

    display_title = _normalize_pdf_text(title).upper() if title else CLUB_NAME  # Vereinsname nie upper() (#2773)
    c.setFillColor(INK)
    title_bottom = _draw_centered_wrapped(
        c,
        display_title,
        page_w / 2,
        page_h - 5.28 * cm,
        page_w - 4.8 * cm,
        start_size=27,
        min_size=14,
        max_lines=3,
        leading_factor=1.13,
    )

    if subtitle:
        c.setFillColor(colors.HexColor("#CBD5E1"))
        _draw_centered_wrapped(
            c,
            _normalize_pdf_text(subtitle),
            page_w / 2,
            min(title_bottom - 0.42 * cm, page_h - 7.05 * cm),
            page_w - 4.6 * cm,
            start_size=12.5,
            min_size=10,
            max_lines=2,
            leading_factor=1.15,
        )

    qr_size = 10.65 * cm
    qr_x = (page_w - qr_size) / 2
    qr_y = 7.95 * cm
    _draw_qr_code(c, str(url or "https://lionsquad.at"), qr_x, qr_y, qr_size, branding)

    c.setFillColor(CYAN_INK)
    c.setFont("Helvetica-Bold", 14.5)
    c.drawCentredString(page_w / 2, 6.58 * cm, "SCANNEN UND ÖFFNEN")

    c.setFillColor(colors.HexColor("#CBD5E1"))
    c.setFont("Helvetica", 8.4)
    url_text = str(url or "").strip()
    c.drawCentredString(page_w / 2, 5.96 * cm, _truncate_to_width(url_text, page_w - 4.6 * cm, "Helvetica", 8.4))

    _draw_sponsor_footer(c, doc, pdf_sponsors or [])
    c.setFillColor(INK_FAINT)
    c.setFont("Helvetica", 7)
    c.drawString(2 * cm, 0.72 * cm, _created_line())
    c.drawRightString(page_w - 2 * cm, 0.72 * cm, "QR-Schild")
    c.showPage()
    c.save()
    return buf.getvalue()


# ---------------------------------------------------------------- Regelwerk der Liga (docs/LIGA.md, #1646)

# Randstrich und Hinweis der geänderten Abschnitte: Der Strich trägt die Farbe, das Wort „GEÄNDERT“ sagt es auch ohne Farbe.
MARK_INK = GOLD_INK
_RULES_PDF_SUBSTITUTES = {"→": "->", "←": "<-", "≥": ">=", "≤": "<=", "≠": "!=", "✓": "OK", "✔": "OK", "✗": "X", "✘": "X"}
_RULES_LINK = re.compile(r"(!?)\[([^\]\n]+)\]\(([^)\s]+)\)")
_RULES_SAFE_LINK = re.compile(r"^(https?://|mailto:|tel:)", re.IGNORECASE)
_RULES_IMAGE_LINE = re.compile(r"^!\[[^\]\n]*\]\(([^)\s]+)\)$")
_RULES_TABLE_DIVIDER = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")


def _rules_pdf_text(value, keep_block: bool = False) -> str:
    """Die Standardschrift kann nur Westeuropäisches: Bekannte Zeichen bekommen eine Umschreibung, Emoji fallen weg."""
    out = []
    for char in str(value or ""):
        if _is_block_char(char):
            # Geschütztes Zeichen eines Bausteins (#2218): als Text das echte Zeichen; pdf_rules_inline hält es bis zum Schluss geschützt.
            out.append(char if keep_block else _RULES_BLOCK_CHARS[ord(char) - _RULES_PROTECT_BASE])
            continue
        try:
            char.encode("cp1252")
            out.append(char)
        except UnicodeEncodeError:
            out.append(_RULES_PDF_SUBSTITUTES.get(char, ""))
    return "".join(out)


def _rules_inline_marks(raw: str) -> str:
    html = escape(raw)
    html = re.sub(r"`(.+?)`", r'<font face="Courier">\1</font>', html)
    html = re.sub(r"~~(.+?)~~", r"<strike>\1</strike>", html)
    html = re.sub(r"\+\+(.+?)\+\+", r"<u>\1</u>", html)
    html = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html)
    return re.sub(r"\*(.+?)\*", r"<i>\1</i>", html)


# Bausteinwerte (Namen aus Bibliothek und Modus, #2218): Ihre Steuerzeichen stehen als Zeichen aus dem privaten Bereich da
# (``services.markdown_text``), die keine Regel trifft. Erst hier am Ende werden sie wieder das echte, maskierte Zeichen. Der frei
# geschriebene Text bleibt unberührt, auch ein Backslash darin.
_RULES_BLOCK_CHARS = "\\`*_[]()!~+"
_RULES_PROTECT_BASE = 0xE000


def _is_block_char(char: str) -> bool:
    return _RULES_PROTECT_BASE <= ord(char) < _RULES_PROTECT_BASE + len(_RULES_BLOCK_CHARS)


def _rules_restore(markup: str) -> str:
    return "".join(escape(_RULES_BLOCK_CHARS[ord(char) - _RULES_PROTECT_BASE]) if _is_block_char(char) else char for char in markup)


def pdf_rules_inline(raw: str, anchors=frozenset()) -> str:
    """Eine Zeile Markdown als Absatz-Markup - alles maskiert, nur unsere Tags; Links nur auf sichere Ziele oder eigene Anker,
    Bilder als Hinweis (das PDF lädt nichts nach). Geschützte Zeichen aus Bausteinen kommen als Text heraus."""
    return _rules_restore(_rules_inline(_rules_pdf_text(raw, keep_block=True), anchors))


def _rules_inline(text: str, anchors) -> str:
    out = ""
    last = 0
    for match in _RULES_LINK.finditer(text):
        out += _rules_inline_marks(text[last:match.start()])
        label = _rules_inline_marks(match.group(2))
        target = match.group(3)
        if match.group(1):
            out += f"[Bild: {escape(match.group(2))}]"
        elif _RULES_SAFE_LINK.match(target) or (target.startswith("#") and target[1:] in anchors):
            out += f'<a href="{escape(target, {chr(34): "&quot;"})}" color="#125B7B"><u>{label}</u></a>'
        else:
            out += label
        last = match.end()
    return out + _rules_inline_marks(text[last:])


def _rules_para(make, raw: str, style, anchors, **extra):
    """Ein Absatz aus einer Zeile Markdown. Überkreuzte Marken („**a*b**c*“) verzeiht der Browser, der Absatz-Parser nicht: dann
    steht der Text ohne Formatierung da, statt dass das ganze PDF scheitert."""
    try:
        return make(pdf_rules_inline(raw, anchors), style, **extra)
    except ValueError:
        return make(escape(_rules_pdf_text(raw)), style, **extra)


class _MarkedParagraph(Paragraph):
    """Absatz eines geänderten Abschnitts: Randstrich links, auch wenn er über Seiten läuft (``split`` baut dieselbe Klasse)."""

    def draw(self):
        self.canv.saveState()
        self.canv.setStrokeColor(MARK_INK)
        self.canv.setLineWidth(2.2)
        self.canv.line(-9, -float(self.style.spaceAfter or 0), -9, self.height)
        self.canv.restoreState()
        super().draw()


def _rules_styles() -> dict:
    base = _base_styles()
    body = ParagraphStyle("RulesBody", parent=base["TLSBody"], fontSize=9.5, leading=13.5, spaceAfter=6)
    return {
        "body": body,
        "item": ParagraphStyle("RulesItem", parent=body, leftIndent=14, bulletIndent=2, spaceAfter=3),
        "quote": ParagraphStyle("RulesQuote", parent=body, leftIndent=12, textColor=INK_SOFT),
        "code": ParagraphStyle("RulesCode", parent=body, fontName="Courier", fontSize=8, leading=11, backColor=TINT, borderPadding=4),
        "cell": ParagraphStyle("RulesCell", parent=body, fontSize=8.5, leading=11, spaceAfter=0),
        "cell_small": ParagraphStyle("RulesCellSmall", parent=body, fontSize=6, leading=8, spaceAfter=0),
        "meta": ParagraphStyle("RulesMeta", parent=body, textColor=INK_SOFT, fontSize=8.5, leading=12, spaceAfter=2),
        "h1": ParagraphStyle("RulesH1", parent=base["TLSSection"], fontSize=13, leading=17, spaceBefore=14, spaceAfter=6, keepWithNext=1),
        "h2": ParagraphStyle("RulesH2", parent=base["TLSSection"], fontSize=11, leading=15, spaceBefore=10, spaceAfter=4, keepWithNext=1),
        "h3": ParagraphStyle("RulesH3", parent=base["TLSBody"], fontName="Helvetica-Bold", fontSize=9.5, leading=13, spaceBefore=8, spaceAfter=3, keepWithNext=1),
        "box_title": ParagraphStyle("RulesBoxTitle", parent=base["TLSSection"], fontSize=11, leading=15, spaceBefore=4, spaceAfter=3, textColor=MARK_INK),
        "toc": ParagraphStyle("RulesToc", parent=body, spaceAfter=1, fontSize=9, leading=12.5),
        "TLSTitle": base["TLSTitle"], "TLSSubtitle": base["TLSSubtitle"],
    }


def _rules_table(rows: list[list[str]], styles: dict, width: float, anchors, marked: bool):
    if tuple(rows[0]) == _RULES_GEAR_HEAD:
        return _rules_gear_table(rows, styles, width, anchors, marked)
    columns = max(len(row) for row in rows)
    cell = styles["cell_small"] if columns > 6 else styles["cell"]
    data = [[_rules_para(Paragraph, row[index] if index < len(row) else "", cell, anchors) for index in range(columns)] for row in rows]
    table = Table(data, colWidths=[width / columns] * columns, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), TINT), ("GRID", (0, 0), (-1, -1), 0.25, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 3 if columns > 6 else 5), ("RIGHTPADDING", (0, 0), (-1, -1), 3 if columns > 6 else 5),
        *([("LINEBEFORE", (0, 0), (0, -1), 2.2, MARK_INK)] if marked else []),
    ]))
    table.hAlign = "LEFT"
    return table


# Erlaubte Ausrüstung ab layout 5 (#2305, services.loadout_bans.GEAR_HEAD und CELL_BREAK): je Kategorie eine Tabelle Bild · Waffe ·
# Aufsätze. Nur an diesem Kopf erkannt - jede andere Tabelle bleibt, wie sie war. Ein Bild in der ersten Spalte ist ein kleines Vorschaubild
# aus dem eigenen Upload, eine Zelle mit Zeilenwechsel (U+2028) wird mehrere Absätze, eine Zeile nur mit erster Zelle (Kopf einer
# Waffenklasse) geht über die ganze Breite.
_RULES_GEAR_HEAD = ("Bild", "Waffe", "Aufsätze")
_RULES_CELL_BREAK = " "
_RULES_GEAR_IMAGE = (2.4 * cm, 1.35 * cm)


def _rules_cell_image(url: str):
    """Ein kleines Vorschaubild für eine Tabellenzelle: verkleinert eingebettet (das PDF bleibt klein), Seitenverhältnis bleibt. Fehlt die
    Datei oder ist sie kaputt: ``None``."""
    path = _local_upload_path(url)
    if not path:
        return None
    box_w, box_h = _RULES_GEAR_IMAGE
    try:
        with Image.open(path) as picture:
            picture.load()
            small = picture.convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None
    small.thumbnail((int(box_w / cm * 118), int(box_h / cm * 118)))
    if not small.width or not small.height:
        return None
    buffer = io.BytesIO()
    small.save(buffer, format="PNG", optimize=True)
    buffer.seek(0)
    scale = min(box_w / small.width, box_h / small.height)
    flowable = PlatypusImage(buffer, width=small.width * scale, height=small.height * scale)
    flowable.hAlign = "LEFT"
    return flowable


def _rules_gear_table(rows: list[list[str]], styles: dict, width: float, anchors, marked: bool):
    cell = styles["cell"]
    # Ein zweites Wort („eingeschränkt:“ nach „gesperrt:“) bekommt etwas Luft davor.
    lead = ParagraphStyle("RulesCellLead", parent=cell, spaceBefore=3)
    image_w = _RULES_GEAR_IMAGE[0] + 10
    data, style = [], []

    def text_cell(raw: str):
        parts = [part for part in str(raw or "").split(_RULES_CELL_BREAK) if part.strip()]
        paragraphs = [_rules_para(Paragraph, part, lead if index and part.startswith("**") else cell, anchors)
                      for index, part in enumerate(parts)]
        return paragraphs[0] if len(paragraphs) == 1 else paragraphs or ""

    for index, row in enumerate(rows):
        row = [*row, "", "", ""][:3]
        if index and row[0] and not row[1] and not row[2]:
            data.append([_rules_para(Paragraph, row[0], cell, anchors), "", ""])
            style += [("SPAN", (0, index), (-1, index)), ("BACKGROUND", (0, index), (-1, index), TINT)]
            continue
        found = _RULES_IMAGE_LINE.match(row[0].strip()) if index else None
        first = (_rules_cell_image(found.group(1)) or "") if found else text_cell(row[0])
        data.append([first, text_cell(row[1]), text_cell(row[2])])
    table = Table(data, colWidths=[image_w, (width - image_w) * 0.34, (width - image_w) * 0.66], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), TINT), ("GRID", (0, 0), (-1, -1), 0.25, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        *style, *([("LINEBEFORE", (0, 0), (0, -1), 2.2, MARK_INK)] if marked else []),
    ]))
    table.hAlign = "LEFT"
    return table


def _rules_image(url: str, width: float):
    """Ein Bild auf eigener Zeile aus dem eigenen Upload, höchstens so breit wie der Text. Fehlt die Datei oder ist sie kaputt: ``None``."""
    path = _local_upload_path(url)
    if not path:
        return None
    try:
        with Image.open(path) as picture:
            picture.verify()
        with Image.open(path) as picture:
            image_w, image_h = picture.size
    except (OSError, ValueError, SyntaxError):
        return None
    scale = min(width / image_w, 16 * cm / image_h, 1)
    flowable = PlatypusImage(str(path), width=image_w * scale, height=image_h * scale)
    flowable.hAlign = "LEFT"
    return flowable


def _rules_blocks(body_md: str, styles: dict, width: float, anchors, marked: bool) -> list:
    """Markdown wie ``markdownLite`` im Web - Absätze, Listen, Zitate, Tabellen, Code. Rohes HTML bleibt Text."""
    make = _MarkedParagraph if marked else Paragraph
    lines = str(body_md or "").replace("\r\n", "\n").split("\n")
    out: list = []
    index = 0

    def cells(line: str) -> list[str]:
        return [part.strip() for part in line.strip().removeprefix("|").removesuffix("|").split("|")]

    while index < len(lines):
        raw = lines[index]
        index += 1
        if raw.strip().startswith("```"):
            code: list[str] = []
            while index < len(lines) and not lines[index].strip().startswith("```"):
                code.append(lines[index])
                index += 1
            index += 1
            markup = "<br/>".join(escape(_rules_pdf_text(line)).replace("  ", "&nbsp;&nbsp;") for line in code)
            out.append(make(markup, styles["code"]))
        elif "|" in raw and index < len(lines) and _RULES_TABLE_DIVIDER.match(lines[index]):
            rows = [cells(raw)]
            index += 1
            while index < len(lines) and "|" in lines[index] and not _RULES_TABLE_DIVIDER.match(lines[index]):
                rows.append(cells(lines[index]))
                index += 1
            out.append(_rules_table(rows, styles, width, anchors, marked))
            out.append(Spacer(1, 6))
        elif re.match(r"^\s*[-*]\s+", raw):
            out.append(_rules_para(make, re.sub(r"^\s*[-*]\s+", "", raw), styles["item"], anchors, bulletText="•"))
        elif re.match(r"^\s*\d+\.\s+", raw):
            number = re.match(r"^\s*(\d+)\.", raw).group(1)
            out.append(_rules_para(make, re.sub(r"^\s*\d+\.\s+", "", raw), styles["item"], anchors, bulletText=f"{number}."))
        elif raw.startswith(">"):
            out.append(_rules_para(make, re.sub(r"^>\s?", "", raw), styles["quote"], anchors))
        elif re.match(r"^---+$", raw):
            out.append(HRFlowable(width="100%", thickness=0.5, color=RULE, spaceBefore=4, spaceAfter=8))
        elif raw.strip():
            own_line = _RULES_IMAGE_LINE.match(raw.strip())
            picture = _rules_image(own_line.group(1), width) if own_line else None
            if picture:
                out.extend([picture, Spacer(1, 6)])
            else:
                out.append(_rules_para(make, raw, styles["body"], anchors))
    return out


def _rules_day(value) -> str:
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", str(value or ""))
    return f"{match.group(3)}.{match.group(2)}.{match.group(1)}" if match else "—"


def _rules_footer_text(document: dict) -> str:
    stand = _pdf_datetime_label(document.get("published_at"))[:10]
    parts = (document.get("context"), f"Version {document.get('version')}", f"gültig ab {_rules_day(document.get('valid_from'))}", f"Stand {stand}")
    return _rules_pdf_text(" · ".join(str(part) for part in parts if part))


def _rules_change_box(document: dict, styles: dict, anchors) -> list:
    sections = document.get("sections") or []
    marked = [row for row in sections if row.get("mark")]
    removed = document.get("removed") or []
    if not marked and not removed:
        return []
    story: list = [Paragraph(f"Neu in Version {document.get('version')}", styles["box_title"])]
    if document.get("base_label"):
        story.append(Paragraph(escape(f"Vergleich mit {document['base_label']}. Markierte Abschnitte haben links einen Strich."), styles["meta"]))
    for row in marked:
        word = "Neu" if row["mark"] == "new" else "Geändert"
        title = escape(_rules_pdf_text(row.get("title") or "Einleitung"))
        link = f'<a href="#{escape(row["anchor"])}" color="#125B7B"><u>{title}</u></a>' if row["anchor"] in anchors else title
        story.append(Paragraph(f"{word}: {link}", styles["toc"]))
    for row in removed:
        story.append(Paragraph(f"Entfernt: {escape(_rules_pdf_text(row.get('title') or 'Einleitung'))}", styles["toc"]))
    story.append(Spacer(1, 10))
    return story


def pdf_league_rules(document: dict, pdf_branding: dict | None = None) -> bytes:
    """Eine Fassung des Regelwerks: Version und Datum auf jeder Seite, geänderte Abschnitte mit Strich und Wort. Alles kommt aus der
    Fassung; ohne Erzeugungszeit, damit dieselbe Fassung dieselbe Datei gibt."""
    buf = io.BytesIO()
    title = _rules_pdf_text(document.get("title") or "Regelwerk")
    doc = _doc(buf, f"{title} - Version {document.get('version')}", branding=pdf_branding)
    doc.invariant = 1
    footer = _rules_footer_text(document)
    styles = _rules_styles()
    sections = document.get("sections") or []
    anchors = {row["anchor"] for row in sections}
    width = doc.width - 12

    def page(canvas, template):
        canvas.saveState()
        canvas.setFillColor(PAPER)
        canvas.rect(0, 0, template.pagesize[0], template.pagesize[1], fill=1, stroke=0)
        canvas.setFillColor(CYAN)
        canvas.rect(0, template.pagesize[1] - 3, template.pagesize[0], 3, fill=1, stroke=0)
        _draw_brand_header(canvas, template, getattr(template, "tls_pdf_branding", {}))
        canvas.setFillColor(INK_SOFT)
        canvas.setFont("Helvetica", 7.5)
        canvas.drawString(2 * cm, 0.72 * cm, _truncate_to_width(footer, template.pagesize[0] - 6 * cm, "Helvetica", 7.5))
        canvas.drawRightString(template.pagesize[0] - 2 * cm, 0.72 * cm, f"Seite {template.page}")
        canvas.restoreState()

    story: list = []
    _header(story, styles, f"Regelwerk · {_rules_pdf_text(document.get('context'))}", title)
    story.append(Paragraph(escape(footer), styles["meta"]))
    if document.get("change_reason"):
        story.append(Paragraph(escape(_rules_pdf_text(f"Änderungsgrund: {document['change_reason']}")), styles["meta"]))
    story.append(Spacer(1, 10))
    story.extend(_rules_change_box(document, styles, anchors))
    headed = [row for row in sections if row.get("title") and int(row.get("level") or 0) <= 2]
    if len(headed) >= 3:
        story.append(Paragraph("Inhalt", styles["h2"]))
        for row in headed:
            indent = "&nbsp;&nbsp;&nbsp;" if int(row.get("level") or 0) > 1 else ""
            story.append(Paragraph(f'{indent}<a href="#{escape(row["anchor"])}" color="#125B7B">{escape(_rules_pdf_text(row["title"]))}</a>', styles["toc"]))
        story.append(Spacer(1, 8))
    for row in sections:
        marked = bool(row.get("mark"))
        make = _MarkedParagraph if marked else Paragraph
        if row.get("title"):
            word = {"new": "NEU", "changed": "GEÄNDERT"}.get(row.get("mark"))
            hint = f' <font size="7" color="#8A6D22">{word} IN VERSION {document.get("version")}</font>' if word else ""
            markup = f'<a name="{escape(row["anchor"])}"/>{escape(_rules_pdf_text(row["title"]))}{hint}'
            story.append(make(markup, styles[f"h{min(max(int(row.get('level') or 1), 1), 3)}"]))
        elif marked:
            story.append(make(f'<a name="{escape(row["anchor"])}"/><font size="7" color="#8A6D22">GEÄNDERT IN VERSION {document.get("version")}</font>', styles["meta"]))
        story.extend(_rules_blocks(row.get("body_md") or "", styles, width, anchors, marked))
    doc.build(story, onFirstPage=page, onLaterPages=page)
    return buf.getvalue()


# ---------------------------------------------------------------- Sponsoring-Bericht (#2723)
# Ein Bericht je Sponsor mit Verlängerungsangebot, im Stil der Paketbeschreibung „Sponsoring“: dunkler Kopf mit Logo und
# „SPONSORING“ nur auf der ersten Seite (der Rest bleibt hell, wie jedes PDF hier), je Stufe ein farbiger Balken, ein
# gerahmter Kasten mit den Leistungen und ein Preisfähnchen. Alle Texte kommen fertig aus ``services.sponsor_report.document``.

# Je Stufe: Balken von - bis, Rahmen, Fähnchen, Schrift auf dem Balken, Schrift auf dem Fähnchen.
SPONSOR_TIER_STYLES = {
    "bronze": ("#93603A", "#D08A45", "#CD7F32", "#8C5A33", INK, WHITE),
    "silver": ("#A9A9A9", "#E6E6E6", "#D4D4D4", "#A3A3A3", INK, INK),
    "gold": ("#C39410", "#FFD84A", "#F2C200", "#C39410", INK, INK),
    "platinum": ("#BCD4E2", "#EAF2F8", "#CFE0EC", "#BCD4E2", INK, INK),
    "main": ("#125B7B", BRAND_HEX, BRAND_HEX, "#125B7B", INK, WHITE),
}
REPORT_BAND_H = 5.0 * cm
REPORT_BAND_INK = colors.HexColor("#050709")


class _TierBar(Flowable):
    """Der Balken über einem Paket: Verlauf in der Farbe der Stufe, ihr Name in der Mitte. Bricht das Paket über eine Seite um,
    steht der Balken oben auf der nächsten Seite noch einmal - dann mit „Fortsetzung“."""

    def __init__(self, label: str, style: tuple, height: float = 0.95 * cm):
        super().__init__()
        self.label, self.style, self.height = label, style, height
        self.width = 0
        self.drawn = 0

    def wrap(self, avail_width, avail_height):
        self.width = avail_width
        return self.width, self.height

    def draw(self):
        canvas = self.canv
        start, end, _border, _flag, text_color, _flag_text = self.style
        canvas.saveState()
        path = canvas.beginPath()
        path.rect(0, 0, self.width, self.height)
        canvas.clipPath(path, stroke=0, fill=0)
        canvas.linearGradient(0, 0, self.width, 0, (colors.HexColor(start), colors.HexColor(end)), extend=False)
        canvas.restoreState()
        canvas.setFillColor(text_color)
        canvas.setFont("Helvetica-Bold", 11)
        label = self.label.upper() + (" · FORTSETZUNG" if self.drawn else "")
        canvas.drawCentredString(self.width / 2, self.height / 2 - 4, label)
        self.drawn += 1


class _PriceFlag(Flowable):
    """Das Preisfähnchen rechts unten im Paket - mit den drei Strichen davor wie in der Vorlage."""

    def __init__(self, text: str, fill, ink, height: float = 0.95 * cm):
        super().__init__()
        self.text, self.fill, self.ink, self.height = text, fill, ink, height
        self.flag_width = stringWidth(text, "Helvetica-Bold", 12) + 1.5 * cm
        self.width = 0

    def wrap(self, avail_width, avail_height):
        self.width = avail_width
        return self.width, self.height

    def draw(self):
        canvas = self.canv
        height, notch = self.height, 0.32 * cm
        x0 = max(1.2 * cm, self.width - self.flag_width)
        canvas.saveState()
        canvas.setFillColor(self.fill)
        path = canvas.beginPath()
        path.moveTo(x0, 0)
        for point in ((x0 + self.flag_width, 0), (x0 + self.flag_width - notch, height / 2), (x0 + self.flag_width, height), (x0, height)):
            path.lineTo(*point)
        path.close()
        canvas.drawPath(path, fill=1, stroke=0)
        canvas.setLineCap(1)
        for level, length in ((0.78, 0.95), (0.5, 0.55), (0.22, 0.95)):
            canvas.setStrokeColor(self.fill)
            canvas.setLineWidth(3)
            canvas.line(x0 - length * cm, height * level, x0 + 0.2 * cm, height * level)
            canvas.setStrokeColor(WHITE)
            canvas.setLineWidth(1.2)
            canvas.line(x0 + 0.05 * cm, height * level, x0 + 0.45 * cm, height * level)
        canvas.setFillColor(self.ink)
        canvas.setFont("Helvetica-Bold", 12)
        canvas.drawCentredString(x0 + 0.45 * cm + (self.flag_width - notch - 0.45 * cm) / 2, height / 2 - 4.2, self.text)
        canvas.restoreState()


def _sponsor_report_styles() -> dict:
    base = _base_styles()
    body = ParagraphStyle("SRBody", parent=base["TLSBody"], fontSize=9.5, leading=13.5)
    return {
        "eyebrow": ParagraphStyle("SREyebrow", parent=base["TLSSubtitle"], spaceAfter=2),
        "title": ParagraphStyle("SRTitle", parent=base["TLSTitle"], fontSize=22, leading=26, spaceAfter=4),
        "meta": ParagraphStyle("SRMeta", parent=body, textColor=INK_SOFT, fontSize=8.5, leading=12),
        # Ohne keepWithNext: das hielte die Überschrift mit der ganzen folgenden Tabelle zusammen (halbe Seite Lücke). Den
        # Umbruch regelt ``_report_heading``.
        "h1": ParagraphStyle("SRH1", parent=body, fontName="Helvetica-Bold", fontSize=15, leading=19, spaceBefore=18, spaceAfter=3),
        "h2": ParagraphStyle("SRH2", parent=body, fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=CYAN_INK, spaceBefore=11,
                             spaceAfter=4),
        "body": ParagraphStyle("SRText", parent=body, spaceAfter=6),
        "box_label": ParagraphStyle("SRBoxLabel", parent=body, fontName="Helvetica-Bold", fontSize=7.5, leading=10, textColor=CYAN_INK, spaceAfter=5),
        "fact_label": ParagraphStyle("SRFactLabel", parent=body, fontSize=8, leading=11, textColor=INK_SOFT),
        "fact_value": ParagraphStyle("SRFactValue", parent=body, fontName="Helvetica-Bold", fontSize=9.5, leading=12.5),
        "club": ParagraphStyle("SRClub", parent=body, fontSize=8.8, leading=12.5),
        "bullet": ParagraphStyle("SRBullet", parent=body, leftIndent=14, bulletIndent=3, spaceAfter=2),
        "group": ParagraphStyle("SRGroup", parent=body, fontName="Helvetica-Bold", leftIndent=16, bulletIndent=4, spaceBefore=4, spaceAfter=1),
        "sub": ParagraphStyle("SRSub", parent=body, leftIndent=32, bulletIndent=20, spaceAfter=1),
        "cell": ParagraphStyle("SRCell", parent=body, fontSize=9, leading=12),
        "head_cell": ParagraphStyle("SRHeadCell", parent=body, fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=CYAN_INK),
        "leistungen": ParagraphStyle("SRLeistungen", parent=body, fontName="Helvetica-Bold", fontSize=12.5, leading=16, spaceAfter=1),
        "includes": ParagraphStyle("SRIncludes", parent=body, fontName="Helvetica-Oblique", fontSize=8.8, leading=12, textColor=INK_SOFT, spaceAfter=4),
        "num_value": ParagraphStyle("SRNumValue", parent=body, fontName="Helvetica-Bold", fontSize=20, leading=23, textColor=CYAN_INK, alignment=1),
        "num_label": ParagraphStyle("SRNumLabel", parent=body, fontSize=8.5, leading=11, textColor=INK_SOFT, alignment=1),
        "vat": ParagraphStyle("SRVat", parent=body, fontSize=7.5, leading=10, textColor=INK_SOFT, alignment=2),
    }


def _report_text(value) -> str:
    return escape(_normalize_pdf_text(value))


def _report_paragraphs(text: str, style) -> list:
    """Ein freier Text mit Absätzen (Leerzeile) und Zeilenwechseln."""
    blocks = [block.strip() for block in re.split(r"\n\s*\n", str(text or "").replace("\r\n", "\n")) if block.strip()]
    return [Paragraph("<br/>".join(escape(re.sub(r"[ \t]+", " ", line).strip()) for line in block.split("\n")), style) for block in blocks]


def _fit_image(path: Path | None, max_w: float, max_h: float):
    if not path:
        return None
    try:
        width, height = ImageReader(str(path)).getSize()
        ratio = min(max_w / width, max_h / height)
        return PlatypusImage(str(path), width=width * ratio, height=height * ratio)
    except Exception:
        return None


def _report_table(head: list[str], rows: list[list[str]], widths: list[float], styles: dict):
    data = [[Paragraph(escape(text), styles["head_cell"]) for text in head]]
    data += [[Paragraph(cell, styles["cell"]) for cell in row] for row in rows]
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), TINT), ("LINEBELOW", (0, 0), (-1, 0), 0.8, CYAN_INK),
        ("LINEBELOW", (0, 1), (-1, -1), 0.25, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    return table


def _report_package(package: dict, styles: dict, width: float) -> list:
    """Ein Paket wie in der Vorlage: Balken, Kasten mit „Leistungen:“, „beinhaltet alle Leistungen aus …“, Bereiche mit ihren
    Leistungen und das Preisfähnchen.

    Eine Tabelle mit einer Zeile je Absatz statt einer großen Zelle: So bricht ein langes Paket (bis zu 40 Leistungen) über
    die Seite um, statt das PDF mit „LayoutError“ abstürzen zu lassen. Der Balken ist die Kopfzeile und steht auf der
    Folgeseite wieder oben; der Rahmen schließt sich auf jeder Seite."""
    style = SPONSOR_TIER_STYLES.get(package.get("tier")) or SPONSOR_TIER_STYLES["main"]
    border = colors.HexColor(style[2])
    # (Absatz, Abstand darüber). Auch eine Leistung hat etwas Luft nach oben: Bricht das Paket vor ihr um, steht sie auf der
    # Folgeseite gleich unter dem Rahmen.
    rows: list = []
    if package.get("includes") or package.get("groups"):
        rows.append((Paragraph("Leistungen:", styles["leistungen"]), 11))
    if package.get("includes"):
        rows.append((Paragraph(f"({_report_text(package['includes'])})", styles["includes"]), 0))
    for group in package.get("groups") or []:
        if group.get("group"):
            rows.append((Paragraph(_report_text(group["group"]) + ":", styles["group"], bulletText="•"), 6))
            rows.extend((Paragraph(_report_text(item), styles["sub"], bulletText="–"), 3) for item in group.get("items") or [])
        else:
            rows.extend((Paragraph(_report_text(item), styles["bullet"], bulletText="•"), 3) for item in group.get("items") or [])
    price = [_PriceFlag(_normalize_pdf_text(package.get("amount_text")), colors.HexColor(style[3]), style[5])]
    if package.get("vat"):
        price.append(Paragraph(f"inkl. {str(package['vat']).rstrip('0').rstrip('.').replace('.', ',')} % USt.", styles["vat"]))
    rows.append((price, 10 if rows else 11))
    data = [[[_TierBar(package.get("label") or "", style), Spacer(1, 5)]]] + [[content] for content, _gap in rows]
    commands = [
        ("LEFTPADDING", (0, 0), (-1, 0), 0), ("RIGHTPADDING", (0, 0), (-1, 0), 0),
        ("TOPPADDING", (0, 0), (-1, 0), 0), ("BOTTOMPADDING", (0, 0), (-1, 0), 0),
        ("LEFTPADDING", (0, 1), (-1, -1), 13), ("RIGHTPADDING", (0, 1), (-1, -1), 13),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 0), ("BOTTOMPADDING", (0, -1), (-1, -1), 11),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (0, 1), (-1, -1), 2.6, border),
        # Umbruch: unten auf der Seite schließt sich der Rahmen.
        ("LINEBELOW", (0, "splitlast"), (-1, "splitlast"), 2.6, border),
    ]
    commands += [("TOPPADDING", (0, index), (-1, index), gap) for index, (_content, gap) in enumerate(rows, start=1)]
    table = Table(data, colWidths=[width], repeatRows=1)
    table.setStyle(TableStyle(commands))
    # Balken und die ersten Zeilen beginnen gemeinsam - nie ein Balken allein unten auf der Seite.
    return [CondPageBreak(4.5 * cm), table]


def _report_numbers(numbers: list[dict], styles: dict, width: float) -> list:
    """Die Zahlen als Kacheln: vier je Reihe, mit langen Werten („100.000.000+“) drei - und die Schrift so klein, dass jeder
    Wert in einer Zeile bleibt, nie getrennt."""
    out = []
    per_row = 4 if all(len(str(row.get("value") or "")) <= 7 for row in numbers) else 3
    for start in range(0, len(numbers), per_row):
        chunk = numbers[start:start + per_row]
        tile = width / len(chunk)
        widest = max(stringWidth(_normalize_pdf_text(row.get("value")), "Helvetica-Bold", 1) for row in chunk) or 1
        size = max(11.0, min(20.0, (tile - 16) / widest))
        value_style = ParagraphStyle("SRNumValueFit", parent=styles["num_value"], fontSize=size, leading=size + 3)
        cells = [[Paragraph(_report_text(row.get("value")), value_style), Paragraph(_report_text(row.get("label")), styles["num_label"])]
                 for row in chunk]
        table = Table([cells], colWidths=[tile] * len(chunk))
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), TINT), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LINEAFTER", (0, 0), (-2, -1), 5, PAPER),
            ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ]))
        out.extend([table, Spacer(1, 5)])
    return out


def _report_band(canvas, doc, branding: dict) -> None:
    """Der dunkle Kopf der ersten Seite: Flächen in Vereinsblau, das Logo für dunklen Grund, „SPONSORING“ mit Linie."""
    width, height = doc.pagesize
    bottom = height - REPORT_BAND_H
    canvas.setFillColor(REPORT_BAND_INK)
    canvas.rect(0, bottom, width, REPORT_BAND_H, fill=1, stroke=0)
    # Volle Farben mit Verlauf statt Deckkraft: manche Betrachter lassen Transparenz weg und zeigten dann grelle Flächen.
    for points, start, end, gradient in (
        (((0, height), (width * 0.34, height), (0, height - REPORT_BAND_H * 0.85)), "#155376", "#050709", ((0, height), (width * 0.2, height - REPORT_BAND_H * 0.55))),
        (((width * 0.58, height), (width, height), (width, bottom), (width * 0.71, bottom)), "#0A2331", "#124561", ((width * 0.6, height), (width, bottom))),
        (((width * 0.71, bottom), (width, height - REPORT_BAND_H * 0.40), (width, bottom)), "#155A7D", "#1F78A3", ((width * 0.71, bottom), (width, height - REPORT_BAND_H * 0.4))),
    ):
        canvas.saveState()
        path = canvas.beginPath()
        path.moveTo(*points[0])
        for point in points[1:]:
            path.lineTo(*point)
        path.close()
        canvas.clipPath(path, stroke=0, fill=0)
        (x0, y0), (x1, y1) = gradient
        canvas.linearGradient(x0, y0, x1, y1, (colors.HexColor(start), colors.HexColor(end)), extend=True)
        canvas.restoreState()
    logo = _brand_asset_path(branding.get("logo_dark_url")) or _brand_asset_path("/assets/brand/tls-wordmark.png")
    if not (logo and _draw_logo(canvas, logo, 1.6 * cm, height - 3.15 * cm, 8.6 * cm, 2.5 * cm, crop_transparent=True)):
        canvas.setFillColor(WHITE)
        canvas.setFont("Helvetica-Bold", 18)
        canvas.drawString(2 * cm, height - 2.1 * cm, CLUB_NAME)
    canvas.setFillColor(WHITE)
    canvas.setFont("Helvetica", 30)
    canvas.drawRightString(width - 2 * cm, bottom + 1.15 * cm, "SPONSORING")
    canvas.setLineWidth(1.6)
    canvas.setStrokeColor(WHITE)
    canvas.line(2 * cm, bottom + 0.75 * cm, width * 0.52, bottom + 0.75 * cm)
    canvas.setStrokeColor(CYAN)
    canvas.line(width * 0.52, bottom + 0.75 * cm, width - 2 * cm, bottom + 0.75 * cm)
    canvas.setFillColor(CYAN)
    canvas.setFont("Helvetica-Bold", 7)
    canvas.drawString(2 * cm, bottom + 1.15 * cm, "BERICHT UND VERLÄNGERUNG")


def _words_to_lines(text: str, font: str, size: float, width: float) -> list[str]:
    """Ein Text in Zeilen dieser Breite - an Wortgrenzen umgebrochen, nichts gekürzt."""
    lines, current = [], ""
    for word in text.split(" "):
        trial = f"{current} {word}".strip()
        if current and stringWidth(trial, font, size) > width:
            lines.append(current)
            current = word
        else:
            current = trial
    return lines + ([current] if current else [])


REPORT_FOOTER_SIZE = 7.0
REPORT_FOOTER_LEADING = 0.31 * cm
REPORT_FOOTER_BASE = 0.62 * cm
REPORT_BOTTOM_MARGIN = 2.35 * cm


def _report_footer(canvas, doc, document: dict) -> None:
    """Vereinszeile, Titel mit Sponsor und Stand, rechts „Seite N“. Ein langer Firmenname bricht auf eine zweite Zeile um -
    nie gekürzt, nie unter der Seitenzahl."""
    width = doc.pagesize[0]
    number = f"Seite {doc.page}"
    room = width - 4 * cm - stringWidth("Seite 999", "Helvetica", REPORT_FOOTER_SIZE) - 0.4 * cm
    sponsor = _normalize_pdf_text((document.get("sponsor") or {}).get("name"))
    lines = [*_words_to_lines(_normalize_pdf_text((document.get("club") or {}).get("line")), "Helvetica", REPORT_FOOTER_SIZE, room),
             *_words_to_lines(_normalize_pdf_text(f"{document.get('title')} · {sponsor} · Stand {document.get('stand')}"), "Helvetica", REPORT_FOOTER_SIZE, room)]
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.4)
    rule = REPORT_FOOTER_BASE + len(lines) * REPORT_FOOTER_LEADING + 0.05 * cm
    canvas.line(2 * cm, rule, width - 2 * cm, rule)
    canvas.setFillColor(INK_SOFT)
    canvas.setFont("Helvetica", REPORT_FOOTER_SIZE)
    for index, line in enumerate(reversed(lines)):
        canvas.drawString(2 * cm, REPORT_FOOTER_BASE + index * REPORT_FOOTER_LEADING, line)
    canvas.drawRightString(width - 2 * cm, REPORT_FOOTER_BASE, number)


def _report_heading(text: str, styles: dict, level: str = "h2") -> list:
    """Eine Überschrift, die nie allein unten auf der Seite steht: Ist kein Platz mehr für sie und die erste Zeile darunter,
    beginnt eine neue Seite. Mehr hält sie nicht zusammen - eine lange Tabelle bricht um, statt eine halbe Seite Lücke zu lassen."""
    return [CondPageBreak((3.2 if level == "h1" else 2.6) * cm), Paragraph(text, styles[level])]


def _report_reach(reach: dict, styles: dict, width: float) -> list:
    """Reichweite in Zahlen (#1955): Klicks und Bildzeit in Sätzen, dazu die Bildzeit je Turnier bzw. Event als Tabelle und
    was (noch) nicht messbar ist."""
    story: list = []
    if not any(reach.get(key) for key in ("clicks", "views", "airtime", "notes")):
        return story
    story.extend(_report_heading("Reichweite in Zahlen", styles))
    for line in [*(reach.get("clicks") or []), *(reach.get("views") or []), *(reach.get("airtime") or [])]:
        story.append(Paragraph(_report_text(line), styles["bullet"], bulletText="•"))
    if reach.get("airtime_rows"):
        story.append(Spacer(1, 3))
        rows = [[escape(row["day"]), _report_text(row["name"]) + (f" · {_report_text(row['event'])}" if row.get("event") else ""),
                 escape(row["time"])] for row in reach["airtime_rows"]]
        story.append(_report_table(["Datum", "Turnier bzw. Event", "Auf dem Bildschirm"], rows,
                                   [2.8 * cm, width - 6.6 * cm, 3.8 * cm], styles))
    for line in reach.get("notes") or []:
        story.append(Paragraph(_report_text(line), styles["meta"]))
    return story


def _report_proof(proof: dict, styles: dict, width: float) -> list:
    story: list = _report_reach(proof.get("reach") or {}, styles, width)
    if proof.get("web"):
        story.extend(_report_heading("Website, App und E-Mails", styles))
        story.extend(Paragraph(_report_text(line), styles["bullet"], bulletText="•") for line in proof["web"])
    if proof.get("events"):
        # Gezählt ist die Seite des Events auf der Website - was vor Ort hing, steht unter „Weitere Leistungen“.
        story.extend(_report_heading(f"Event-Seiten mit Logo ({len(proof['events'])})", styles))
        story.append(_report_table(["Datum", "Event"], [[escape(row["day"]), _report_text(row["name"])] for row in proof["events"]],
                                   [2.8 * cm, width - 2.8 * cm], styles))
    if proof.get("pdf") or proof.get("tournaments"):
        count = len(proof.get("tournaments") or [])
        title = f"Turniere und Turnier-PDFs ({count} {'Turnier' if count == 1 else 'Turniere'})" if count else "Turnier-PDFs"
        story.extend(_report_heading(title, styles))
        story.extend(Paragraph(_report_text(line), styles["bullet"], bulletText="•") for line in proof.get("pdf") or [])
        if proof.get("tournaments"):
            story.append(Spacer(1, 3))
            story.append(_report_table(["Datum", "Turnier"], [[escape(row["day"]), _report_text(row["name"])] for row in proof["tournaments"]],
                                       [2.8 * cm, width - 2.8 * cm], styles))
    if proof.get("tv"):
        story.extend(_report_heading("TV und Beamer", styles))
        story.extend(Paragraph(_report_text(line), styles["bullet"], bulletText="•") for line in proof["tv"])
    if proof.get("items"):
        story.extend(_report_heading("Weitere Leistungen", styles))
        rows = [[escape(row["day"]), (f"<b>{_report_text(row['event'])}</b> · " if row.get("event") else "") + _report_text(row["text"])]
                for row in proof["items"]]
        story.append(_report_table(["Datum", "Was"], rows, [2.8 * cm, width - 2.8 * cm], styles))
    if not story:
        story.append(Paragraph("Für diesen Zeitraum ist nichts erfasst.", styles["body"]))
    return story


def pdf_sponsor_report(document: dict, pdf_branding: dict | None = None) -> bytes:
    """Sponsoring-Bericht mit Verlängerungsangebot (#2723): Eckdaten, Leistungsnachweis, Vereinszahlen, Angebot."""
    buf = io.BytesIO()
    branding = pdf_branding or {}
    sponsor = document.get("sponsor") or {}
    doc = SimpleDocTemplate(buf, pagesize=A4, title=_normalize_pdf_text(f"{document.get('title')} - {sponsor.get('name')}"),
                            author=_normalize_pdf_text((document.get("club") or {}).get("name")),
                            leftMargin=2 * cm, rightMargin=2 * cm, topMargin=3.0 * cm, bottomMargin=REPORT_BOTTOM_MARGIN)
    doc.tls_pdf_branding = branding
    styles = _sponsor_report_styles()
    # Der Rahmen der Seite hat innen je 6 pt Rand - so breit wie der Text sind Tabellen und Kästen erst mit diesem Abzug
    # (wie beim Regelwerk, ``pdf_league_rules``).
    width = doc.width - 12

    def first(canvas, template):
        canvas.saveState()
        canvas.setFillColor(PAPER)
        canvas.rect(0, 0, template.pagesize[0], template.pagesize[1], fill=1, stroke=0)
        _report_band(canvas, template, branding)
        _report_footer(canvas, template, document)
        canvas.restoreState()

    def later(canvas, template):
        canvas.saveState()
        canvas.setFillColor(PAPER)
        canvas.rect(0, 0, template.pagesize[0], template.pagesize[1], fill=1, stroke=0)
        canvas.setFillColor(CYAN)
        canvas.rect(0, template.pagesize[1] - 3, template.pagesize[0], 3, fill=1, stroke=0)
        _draw_brand_header(canvas, template, branding)
        _report_footer(canvas, template, document)
        canvas.restoreState()

    story: list = [Spacer(1, REPORT_BAND_H - 3.0 * cm + 0.75 * cm)]
    # Kopf: Logo des Sponsors (helle Fassung), Name, Zeitraum.
    heading = [Paragraph(_report_text(str(document.get("title") or "").upper()), styles["eyebrow"]),
               Paragraph(_report_text(sponsor.get("name")), styles["title"]),
               Paragraph(_report_text(f"Zeitraum {document.get('period')} · Stand {document.get('stand')}" if document.get("period")
                                      else f"Stand {document.get('stand')}"), styles["meta"])]
    logo = _fit_image(_local_upload_path(sponsor.get("logo_url")), 4.2 * cm, 2.2 * cm)
    if logo:
        top = Table([[logo, heading]], colWidths=[4.8 * cm, width - 4.8 * cm])
        top.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
        story.append(top)
    else:
        story.extend(heading)
    story.append(Spacer(1, 12))

    # Eckdaten und Verein nebeneinander.
    fact_rows = [[Paragraph(_report_text(row["label"]), styles["fact_label"]),
                  Paragraph("<br/>".join(_report_text(line) for line in str(row["value"] or "").split("\n")), styles["fact_value"])]
                 for row in document.get("facts") or []]
    facts = Table(fact_rows, colWidths=[2.9 * cm, 9.6 * cm - 2.9 * cm - 20]) if fact_rows else Spacer(1, 1)
    if fact_rows:
        facts.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    club = document.get("club") or {}
    club_lines = [f"<b>{_report_text(club.get('name'))}</b>" if club.get("name") else "", *[_report_text(line) for line in club.get("address") or []],
                  f"ZVR {_report_text(club.get('zvr'))}" if club.get("zvr") else "", _report_text(club.get("email")), _report_text(club.get("phone")),
                  _report_text(club.get("web"))]
    club_cell = [Paragraph("VEREIN", styles["box_label"]), Paragraph("<br/>".join(line for line in club_lines if line) or "–", styles["club"])]
    boxes = Table([[[Paragraph("ECKDATEN", styles["box_label"]), facts], "", club_cell]], colWidths=[9.6 * cm, 0.4 * cm, width - 10.0 * cm])
    boxes.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), TINT), ("BACKGROUND", (2, 0), (2, 0), TINT), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ]))
    story.append(boxes)

    proof = document.get("proof") or {}
    story.extend(_report_heading("Leistungsnachweis", styles, "h1"))
    story.append(Paragraph(_report_text(f"Was die Website im Zeitraum erfasst hat, bis {proof.get('until')}." if proof.get("until")
                                        else "Was die Website im Zeitraum erfasst hat."), styles["meta"]))
    story.extend(_report_proof(proof, styles, width))

    if document.get("numbers"):
        story.extend(_report_heading("Der Verein in Zahlen", styles, "h1"))
        story.append(Spacer(1, 4))
        story.extend(_report_numbers(document["numbers"], styles, width))

    offer = document.get("offer") or {}
    # Überschrift und persönlicher Text bleiben beisammen - die Anrede allein unten auf der Seite liest sich falsch.
    story.append(KeepTogether([
        Paragraph("Verlängerungsangebot", styles["h1"]),
        Paragraph(_report_text(f"Nächste Laufzeit: {offer.get('term') or 'nach Vereinbarung'}"), styles["meta"]),
        Spacer(1, 6),
        *_report_paragraphs(offer.get("personal_text") or "", styles["body"]),
    ]))
    if offer.get("package"):
        story.append(Spacer(1, 4))
        story.extend(_report_package(offer["package"], styles, width))
    if offer.get("upgrade"):
        # Die Überschrift gehört zum Paket: dessen Seitenumbruch-Regel (Balken plus erste Zeilen) schließt sie mit ein.
        story.append(CondPageBreak(5.5 * cm))
        story.append(Paragraph("Oder eine Stufe höher", styles["h2"]))
        story.extend(_report_package(offer["upgrade"], styles, width))
    doc.build(story, onFirstPage=first, onLaterPages=later)
    return buf.getvalue()
