"""PDF export service using reportlab. Brand-consistent THE LION SQUAD - eSPORTS PDFs."""
from services.club_name import CLUB_NAME
from services import pdf_style
from services.pdf_style import (  # noqa: F401 - Namen für Aufrufer und Tests
    CLUB_TZ, CYAN, CYAN_INK, FONT, FONT_BOLD, FONT_ITALIC, FONT_MONO, GOLD, GOLD_INK, INK, INK_FAINT, INK_SOFT,
    MARK_INK, PAPER, RULE, TINT, WHITE, ACCENT_INK_HEX, GOLD_INK_HEX,
)
import io
import math
import os
import re
from pathlib import Path
from datetime import timezone as dt_timezone
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
    CondPageBreak, Flowable, HRFlowable, Image as PlatypusImage, KeepTogether, Paragraph, Spacer, Table,
)
from PIL import Image, ImageChops, ImageColor

from services.svg_logo import raster_path
from services.date_text import as_utc

# Farben, Schriften, Maße, Kopf und Fuß: ``services/pdf_style`` (#3089). Die Namen bleiben hier erreichbar.
club_now = pdf_style.club_now
_created_line = pdf_style.created_line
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
    return pdf_style.paragraph_styles()


def _header(story, styles, kicker: str, title: str, meta: str = ""):
    """Titelblock der ersten Seite (Kicker, Titel, Meta-Zeile) - die Dokumentart steht rechts im Kopf jeder Seite."""
    story.extend(pdf_style.title_block(_normalize_pdf_text(kicker), _normalize_pdf_text(title), _normalize_pdf_text(meta)))


def _tournament_kicker(tournament: dict) -> str:
    """Kicker über dem Titel: Spiel und Event, soweit bekannt - sonst „Turnier“."""
    tournament = tournament or {}
    parts = [tournament.get(key) for key in ("event_title", "game_name", "game") if isinstance(tournament.get(key), str)]
    return " · ".join(part.strip() for part in parts if part and part.strip()) or "Turnier"


def _stand_meta(*parts) -> str:
    """Meta-Zeile unter dem Titel: Angaben, dann „Stand <Tag>“ in Vereinszeit."""
    return " · ".join([*(str(part) for part in parts if part), "Stand " + club_now().strftime("%d.%m.%Y")])


def _normalize_pdf_text(text: str | None, *, strip_trailing_separator: bool = True) -> str:
    value = str(text or "").replace("\u00a0", " ").strip()
    value = re.sub(r"\s*•\s*", " • ", value)
    value = re.sub(r"\s*\|\s*", " | ", value)
    value = re.sub(r"\s+", " ", value).strip()
    if strip_trailing_separator:
        value = re.sub(r"(?:[•|]\s*)+$", "", value).strip()
    return value


def _pdf_domain(branding: dict | None) -> str:
    return str((branding or {}).get("domain") or "lionsquad.at").replace("https://", "").replace("http://", "").strip("/")


def _page_frame(canvas, doc, center: str = "", *, sponsors: bool = True, left: str = "") -> None:
    """Der Rahmen jeder Seite (Tabelle, Textdokument, Bericht): Kopf mit Wortmarke und Dokumentart, Sponsorenband,
    Fuß. Die Dokumentart steht in ``doc.tls_doc_type``; „Seite x von y“ schreibt ``pdf_style.PagedCanvas``."""
    page_w, page_h = doc.pagesize
    branding = getattr(doc, "tls_pdf_branding", {}) or {}
    domain = _pdf_domain(branding)
    pdf_style.draw_page_head(canvas, page_w, page_h, doc_type=getattr(doc, "tls_doc_type", ""), domain=domain,
                             logo=_light_brand_path(branding))
    if sponsors:
        band = [(str(row.get("name") or ""), _local_upload_path(row.get("logo_url")))
                for row in getattr(doc, "tls_pdf_sponsors", []) or [] if row.get("name") or row.get("logo_url")]
        pdf_style.draw_sponsor_band(canvas, page_w, band)
    pdf_style.draw_page_foot(canvas, page_w, left or pdf_style.foot_left(domain), center)


def _page_bg(canvas, doc):
    _page_frame(canvas, doc, pdf_style.created_text())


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
    # Zuerst die Papier-Fassung der Wortmarke (#3089): Weiß wird Tinte, Löwe und „E-SPORTS“ bleiben sichtbar.
    if not extra_urls and pdf_style.PAPER_WORDMARK.is_file():
        return pdf_style.PAPER_WORDMARK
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
    x = pdf_style.MARGIN
    y = page_h - 1.85 * cm
    if not (logo_path and _draw_logo(canvas, logo_path, x, y, 4.8 * cm, 1.1 * cm)):
        canvas.setFillColor(INK)
        canvas.setFont(FONT_BOLD, 10)
        canvas.drawString(x, y + 0.42 * cm, CLUB_NAME)
        canvas.setFillColor(CYAN_INK)
        canvas.setFont(FONT_BOLD, 6)
        canvas.drawString(x, y + 0.16 * cm, "E-SPORTS")

    domain = str(branding.get("domain") or "lionsquad.at").replace("https://", "").replace("http://", "").strip("/")
    canvas.setFillColor(INK_SOFT)
    canvas.setFont(FONT_BOLD, 6)
    canvas.drawRightString(page_w - pdf_style.MARGIN, y + 0.48 * cm, domain.upper())
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.4)
    canvas.line(pdf_style.MARGIN, page_h - 2.08 * cm, page_w - pdf_style.MARGIN, page_h - 2.08 * cm)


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
    canvas.line(pdf_style.MARGIN, band_top, page_w - pdf_style.MARGIN, band_top)
    canvas.setFillColor(CYAN_INK)
    canvas.setFont(FONT_BOLD, 6)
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
            canvas.setFont(FONT_BOLD, 6.5)
            canvas.drawCentredString(x + slot_w / 2, y + 3.5 * mm, str(sponsor.get("name") or "")[:28])


def _doc(buffer, title: str, orientation="portrait", sponsors: list | None = None, branding: dict | None = None,
         doc_type: str = "", **margins):
    """Ein PDF mit Kopf und Fuß. Mit Sponsoren hält der Inhalt Abstand zum Band, sonst nur zum Fuß."""
    size = landscape(A4) if orientation == "landscape" else A4
    sponsors = [row for row in sponsors or [] if row.get("name") or row.get("logo_url")]
    margins.setdefault("bottom", pdf_style.BOTTOM_MARGIN if sponsors else pdf_style.BOTTOM_MARGIN_PLAIN)
    doc = pdf_style.new_document(buffer, _normalize_pdf_text(title), size, **margins)
    doc.tls_pdf_sponsors = sponsors
    doc.tls_pdf_branding = branding or {}
    doc.tls_doc_type = doc_type
    return doc


def pdf_participants(tournament: dict, registrations: list, pdf_sponsors: list | None = None, pdf_branding: dict | None = None) -> bytes:
    buf = io.BytesIO()
    doc = _doc(buf, f"Teilnehmer - {tournament.get('title','')}", sponsors=pdf_sponsors, branding=pdf_branding,
               doc_type="Teilnehmerliste")
    story = []
    _header(story, None, _tournament_kicker(tournament), tournament.get("title", ""),
            _stand_meta(f"{len(registrations)} Anmeldungen"))
    rows = [[str(i), r.get("display_name") or r.get("ingame_name") or "—", r.get("discord") or "—",
             _team_label(r.get("team")), _registration_status_label(r.get("status"))]
            for i, r in enumerate(registrations, 1)]
    widths = [12 * mm, 62 * mm, 38 * mm, 32 * mm, 30 * mm]
    story.append(pdf_style.list_table(["#", "Spieler", "Discord", "Team", "Status"], rows, widths, numbers=[0], soft=[2]))
    doc.build(story, onFirstPage=_page_bg, onLaterPages=_page_bg)
    return buf.getvalue()


def pdf_f1_leaderboard(challenge: dict, track: dict, entries: list, pdf_sponsors: list | None = None, pdf_branding: dict | None = None) -> bytes:
    buf = io.BytesIO()
    track_name = (track or {}).get("name", "")
    doc = _doc(buf, f"F1 {challenge.get('title','')} - {track_name}", sponsors=pdf_sponsors, branding=pdf_branding,
               doc_type="Rangliste")
    story = []
    _header(story, None, " · ".join(part for part in ("Fast Lap", track_name) if part), challenge.get("title", ""),
            _stand_meta(f"{len(entries)} Fahrer"))
    # Zeit rechtsbündig in Rajdhani, der Abstand zur Bestzeit gleich daneben in Tinte weich.
    rows = [[str(e.get("rank", "")), e.get("display_name", "—"), e.get("time_str", "—"),
             e.get("gap_str") or ("–" if e.get("rank") == 1 else ""), str(e.get("attempts", ""))] for e in entries]
    widths = [16 * mm, 78 * mm, 30 * mm, 26 * mm, 24 * mm]
    story.append(pdf_style.list_table(["Platz", "Fahrer", "Beste Zeit", "Abstand", "Versuche"], rows, widths,
                                      numbers=[2, 3, 4], rank=0, name=1, soft=[3]))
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
                         padding: float = 16.0, font_name: str = FONT,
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


def _pdf_duel_winner(match: dict) -> int | None:
    """Wer ein beendetes Duell gewonnen hat: 0 (links), 1 (rechts) oder ``None``."""
    if match.get("status") != "completed":
        return None
    slots = _pdf_match_slots(match)
    results = {row.get("registration_id"): row for row in match.get("results") or [] if row.get("registration_id")}
    ranks = [(results.get(slot.get("registration_id")) or {}).get("rank") for slot in slots[:2]]
    if 1 in ranks and ranks.count(1) == 1:
        return ranks.index(1)
    return None


def pdf_matches(tournament: dict, matches: list, reg_map: dict, pdf_sponsors: list | None = None, pdf_branding: dict | None = None) -> bytes:
    """Spielplan: je Runde ein Zwischenkopf, darunter die Spiele mit eigener Kopfzeile. Ergebnis mittig in Rajdhani,
    Sieger fett, offene Spiele „– : –“ blass."""
    buf = io.BytesIO()
    doc = _doc(buf, f"Matchplan - {tournament.get('title','')}", "landscape", sponsors=pdf_sponsors, branding=pdf_branding,
               doc_type="Spielplan")
    story = []
    _header(story, None, _tournament_kicker(tournament), tournament.get("title", ""), _stand_meta(f"{len(matches)} Spiele"))
    headers, rows, widths = _pdf_match_table(matches, reg_map)
    duel = "vs" in headers
    if duel:
        headers = [("Ergebnis" if head == "vs" else head) for head in headers]
        winners = [_pdf_duel_winner(match) for match in matches]
    # Runde als Zwischenkopf statt als Spalte: die Spalte fällt weg, die Namen bekommen ihre Breite.
    rest = widths[0] / (len(widths) - 1)
    group_widths = [width + rest for width in widths[1:]]
    groups: list[tuple[str, list, list]] = []
    for index, row in enumerate(rows):
        if row[0] or not groups:
            if not groups or groups[-1][0] != row[0]:
                groups.append((row[0], [], []))
        groups[-1][1].append(row[1:])
        groups[-1][2].append(winners[index] if duel and index < len(winners) else None)
    for label, group_rows, group_winners in groups:
        extra = []
        if duel:
            for r, (row, winner) in enumerate(zip(group_rows, group_winners), start=1):
                if winner is not None:
                    extra.append(("FONTNAME", (winner * 2, r), (winner * 2, r), FONT_BOLD))
                if row[1].replace("—", "").replace(":", "").strip() == "":
                    row[1] = "– : –"
                    extra.append(("TEXTCOLOR", (1, r), (1, r), INK_FAINT))
        table = pdf_style.list_table(headers[1:], group_rows, group_widths, center=[1] if duel else [], extra=extra)
        if label:
            story.append(CondPageBreak(3 * pdf_style.ROW_H + 10 * mm))
            story.append(pdf_style.SpacedText(label, size=9, tracking=1.6, space_after=2 * mm))
        story.append(table)
        story.append(Spacer(1, 6 * mm))
    if not rows:
        story.append(Paragraph("Noch keine Spiele angesetzt.", _base_styles()["TLSBody"]))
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
_ZONE_COLORS = pdf_style.ZONE_COLORS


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
    doc = _doc(buf, f"Rangliste - {tournament.get('title','')}", sponsors=pdf_sponsors, branding=pdf_branding,
               doc_type="Tabelle")
    styles = _base_styles()
    story = []
    tables = _pdf_standings_tables(tournament, rows)
    count = sum(len(table["rows"]) for table in tables)
    _header(story, styles, _tournament_kicker(tournament), tournament.get("title", ""),
            _stand_meta(f"{count} Teilnehmer" if count else ""))
    # A4 hoch: 174 mm Platz - Rang und Zahlen schmal, der Name nimmt den Rest.
    content = pdf_style.content_width(doc)
    for table in tables:
        numbers = len(table["headers"]) - 2
        number_width = 15 * mm if numbers > 3 else 24 * mm
        columns = [46 * mm if index in table["wide"] else number_width for index in range(numbers)]
        widths = [16 * mm, content - 16 * mm - sum(columns), *columns]
        body = table["rows"] or [["", "Noch keine Ergebnisse", *[""] * numbers]]
        numeric = [2 + index for index in range(numbers) if index not in table["wide"]]
        t = pdf_style.list_table(table["headers"], body, widths, numbers=numeric, rank=0, name=1,
                                 zones=table.get("zones") if table["rows"] else None)
        if table["title"]:
            # Die Gruppenüberschrift bleibt bei ihrer Tabelle - nie allein unten auf einer Seite.
            story.append(KeepTogether([Paragraph(escape(_normalize_pdf_text(table["title"])), styles["TLSSection"]), t]))
        else:
            story.append(t)
    if rewards:
        body = [[_normalize_pdf_text(cell) for cell in row] for row in rewards]
        widths = [24 * mm, 50 * mm, 25 * mm, pdf_style.content_width(doc) - 99 * mm]
        reward_table = pdf_style.list_table(["Platz", "Belohnung", "Art", "Bekommen"], body, widths)
        story.append(KeepTogether([Paragraph("Belohnungen", styles["TLSSection"]), reward_table]))
    doc.build(story, onFirstPage=_page_bg, onLaterPages=_page_bg)
    return buf.getvalue()


def pdf_league_overall(title: str, sections: list[dict], pdf_sponsors: list | None = None, pdf_branding: dict | None = None,
                       note: str = "") -> bytes:
    """Gesamtwertung einer Liga über Seasons (F.5, #2215): je Abschnitt (Co-Teams, Spieler) Platz, Name, Punkte je Season und Summe.
    ``sections``: ``[{title, headers, rows}]``; ein Streichergebnis steht in Klammern."""
    buf = io.BytesIO()
    doc = _doc(buf, f"Gesamtwertung - {title}", orientation="landscape", sponsors=pdf_sponsors, branding=pdf_branding,
               doc_type="Gesamtwertung")
    styles = _base_styles()
    story = []
    _header(story, styles, "Liga", title, _stand_meta())
    if note:
        story.extend(pdf_style.note_box("Hinweis", _normalize_pdf_text(note), pdf_style.content_width(doc)))
        story.append(Spacer(1, 4 * mm))
    # A4 quer: 261 mm Platz - Platz und Zahlen schmal, der Name nimmt den Rest.
    content = pdf_style.content_width(doc)
    for section in sections:
        numbers = len(section["headers"]) - 2
        number_width = min(26 * mm, (content - 16 * mm - 60 * mm) / max(numbers, 1))
        widths = [16 * mm, content - 16 * mm - number_width * numbers, *[number_width] * numbers]
        body = [[_normalize_pdf_text(str(cell)) for cell in row] for row in section["rows"]] or [["", "Noch niemand in der Wertung", *[""] * numbers]]
        table = pdf_style.list_table(section["headers"], body, widths, numbers=range(2, 2 + numbers), rank=0, name=1)
        heading = Paragraph(escape(_normalize_pdf_text(section["title"])), styles["TLSSection"])
        # Abschnittstitel nie allein unten auf der Seite; eine lange Tabelle darf umbrechen.
        story.extend([CondPageBreak(14 * mm + 4 * pdf_style.ROW_H), heading, table])
    doc.build(story, onFirstPage=_page_bg, onLaterPages=_page_bg)
    return buf.getvalue()


def pdf_checkin(tournament: dict, registrations: list, pdf_sponsors: list | None = None, pdf_branding: dict | None = None) -> bytes:
    """Check-in-Liste zum Abhaken am Einlass: Kästchen vorn, Zeilen hoch genug zum Schreiben, rechts Unterschrift und
    Notiz als Schreiblinie. Ohne Sponsorenband - die Liste liegt am Tisch und braucht den Platz für Zeilen."""
    buf = io.BytesIO()
    doc = _doc(buf, f"Check-in - {tournament.get('title','')}", sponsors=[], branding=pdf_branding,
               doc_type="Check-in-Liste")
    story = []
    _header(story, None, _tournament_kicker(tournament), tournament.get("title", ""),
            _stand_meta(f"{len(registrations)} Anmeldungen"))
    widths = [1.0 * cm, 0.9 * cm, 4.6 * cm, 3.4 * cm, 3.4 * cm, 3.7 * cm]
    # Spaltenköpfe gesperrt wie in ``pdf_style.list_table``; die Nummer mittig wie die Zahl darunter.
    data = [[pdf_style.SpacedText(text, size=8.5, tracking=1.0, align="center" if text == "#" else "left")
             for text in ("", "#", "Spieler", "Discord", "Unterschrift", "Notiz")]]
    sizes = []
    for i, r in enumerate(registrations, 1):
        box = pdf_style.CheckBox(r.get("status") == "checked_in", pdf_style.CHECKIN_BOX, color=INK, line=0.6)
        row = [box, str(i)]
        for col, value in ((2, r.get("display_name") or "—"), (3, r.get("discord") or "—")):
            # Eine Zeile je Eintrag: lange Namen erst verkleinern (bis 8 pt), dann kürzen.
            text, room, size = _normalize_pdf_text(value), widths[col] - 16, 9.0
            while size > 8 and stringWidth(text, FONT, size) > room:
                size -= 0.5
            row.append(_truncate_to_width(text, room, FONT, size))
            if size < 9:
                sizes.append(("FONTSIZE", (col, i), (col, i), size))
        data.append(row + [pdf_style.WriteLine(), pdf_style.WriteLine()])
    t = Table(data, colWidths=widths, rowHeights=[pdf_style.ROW_H] + [pdf_style.CHECKIN_ROW_H] * len(registrations),
              repeatRows=1)
    # Schreiblinien statt Zebra: jede Zeile weiß, keine senkrechten Linien, zwischen den Zeilen eine feine Linie.
    base = [cmd for cmd in pdf_style.table_style().getCommands() if cmd[0] != "GRID"]
    t.setStyle(pdf_style.layout_table_style(
        *base,
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [PAPER]),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, RULE),
        ("ALIGN", (0, 1), (1, -1), "CENTER"),
        ("VALIGN", (4, 1), (5, -1), "BOTTOM"),
        ("BOTTOMPADDING", (4, 1), (5, -1), 7),
        ("LEFTPADDING", (0, 0), (1, -1), 4),
        ("RIGHTPADDING", (0, 0), (1, -1), 4),
        *sizes,
    ))
    story.append(t)
    doc.build(story, onFirstPage=_page_bg, onLaterPages=_page_bg)
    return buf.getvalue()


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


def _draw_centered_wrapped(canvas, text: str, center_x: float, first_baseline_y: float, max_width: float,
                           font_name: str = FONT_BOLD, start_size: int = 30, min_size: int = 15,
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


# ---------------------------------------------------------------- Schilder und Aushänge (#3089)
# Stationsschild und QR-Schild hängen an der Wand oder stehen am Tisch und werden aus 2-5 m gelesen. Darum kein Kopf
# und Fuß wie bei den Listen, sondern ein eigener Rahmen: Kante oben, Wortmarke mittig, unten Sponsoren oder die
# Vereinszeile (docs/entwicklung/pdf-stil.md, „Schilder und Aushänge“).
SIGN_TEXT = pdf_style.PRINT_FONT
SIGN_BOLD = pdf_style.PRINT_FONT_BOLD
SIGN_NUM = pdf_style.PRINT_FONT_NUM
SIGN_ASCENT = 0.74  # Asap und Rajdhani ragen etwa so weit über die Grundlinie
SIGN_DESCENT = 0.22


def _url_label(url: str) -> str:
    """Die Adresse zum Abtippen: ohne „https://“ und ohne Schrägstrich am Ende."""
    return re.sub(r"^https?://", "", str(url or "").strip()).rstrip("/")


def _draw_sign_frame(canvas, page_w: float, page_h: float, branding: dict | None, sponsors: list | None,
                     counter: str = "") -> tuple[float, float]:
    """Rahmen eines Schilds. Gibt die freie Fläche dazwischen zurück: (oben, unten)."""
    margin = pdf_style.SIGN_MARGIN
    canvas.setFillColor(PAPER)
    canvas.rect(0, 0, page_w, page_h, fill=1, stroke=0)
    canvas.setFillColor(CYAN)
    canvas.rect(0, page_h - pdf_style.SIGN_ACCENT_BAR, page_w, pdf_style.SIGN_ACCENT_BAR, fill=1, stroke=0)

    logo_h = pdf_style.SIGN_LOGO_H
    logo_y = page_h - margin - logo_h
    logo = pdf_style.paper_wordmark()
    if logo is not None:
        width, height = logo.getSize()
        draw_w = logo_h * width / height
        canvas.drawImage(logo, (page_w - draw_w) / 2, logo_y, draw_w, logo_h, mask="auto")
    else:
        path = _light_brand_path(branding)
        if not (path and _draw_logo(canvas, path, page_w / 2 - 3 * cm, logo_y, 6 * cm, logo_h)):
            canvas.setFillColor(INK)
            canvas.setFont(SIGN_BOLD, 16)
            canvas.drawCentredString(page_w / 2, logo_y + 4 * mm, CLUB_NAME)

    rows = [s for s in (sponsors or []) if s.get("name") or s.get("logo_url")][: pdf_style.SIGN_SPONSOR_MAX]
    if rows:
        top = margin + pdf_style.SIGN_SPONSOR_BAND
        canvas.setStrokeColor(RULE)
        canvas.setLineWidth(0.6)
        canvas.line(margin, top, page_w - margin, top)
        canvas.setFillColor(INK_FAINT)
        pdf_style.draw_spaced(canvas, "UNTERSTÜTZT VON", page_w / 2, top - 5 * mm, SIGN_NUM, 7.5, 1.4,
                              align="center")
        slot_w = min(pdf_style.SIGN_SPONSOR_SLOT, (page_w - 2 * margin) / len(rows))
        start_x = (page_w - slot_w * len(rows)) / 2
        for index, sponsor in enumerate(rows):
            x = start_x + index * slot_w + 3 * mm
            box_w = slot_w - 6 * mm
            path = _local_upload_path(sponsor.get("logo_url"))
            if not (path and _draw_logo(canvas, path, x, margin, box_w, pdf_style.SIGN_SPONSOR_H)):
                name = _normalize_pdf_text(sponsor.get("name"))
                canvas.setFillColor(INK_SOFT)
                canvas.setFont(SIGN_BOLD, 9)
                canvas.drawCentredString(x + box_w / 2, margin + pdf_style.SIGN_SPONSOR_H / 2 - 3,
                                         _truncate_to_width(name, box_w, SIGN_BOLD, 9))
        bottom = top + 6 * mm
    else:
        canvas.setFillColor(INK_FAINT)
        pdf_style.draw_spaced(canvas, f"{pdf_style.CLUB_LINE} · LIONSQUAD.AT", page_w / 2, margin + 2 * mm,
                              SIGN_NUM, 8, 1.4, align="center")
        bottom = margin + 10 * mm
    if counter:
        canvas.setFillColor(INK_FAINT)
        canvas.setFont(SIGN_TEXT, 6.5)
        canvas.drawRightString(page_w - margin, pdf_style.SIGN_COUNTER_BASE, counter)
    return logo_y - 8 * mm, bottom


def _sign_fit(text: str, max_width: float, font: str, start: float, floor: float,
              max_lines: int = 2) -> tuple[list[str], float]:
    """Zeilen und Größe für ein Hauptwort: von ``start`` abwärts, bis der ganze Text in ``max_lines`` Zeilen passt;
    passt er auch bei ``floor`` nicht, wird die letzte Zeile gekürzt (mit „...“)."""
    words = str(text or "").split()
    size = start
    while True:
        lines = _wrap_to_width(" ".join(words), max_width, font, size, max_lines)
        complete = " ".join(lines).split() == words
        if complete and all(stringWidth(line, font, size) <= max_width for line in lines):
            return lines, size
        if size <= floor:
            if not complete and lines:
                room = max_width - stringWidth("...", font, size)
                lines[-1] = _truncate_to_width(lines[-1], room, font, size).removesuffix("...").rstrip() + "..."
            return lines, size
        size -= 1


def _sign_qr(canvas, url: str, x: float, y: float, size: float) -> None:
    """QR in Tinte auf Weiß, Ruhezone 4 Module, nichts in der Mitte - so liest ihn jedes Telefon."""
    matrix = pdf_style.qr_matrix(url, "M")
    pdf_style.draw_qr_matrix(canvas, matrix, x, y, size, quiet=size * 4 / (len(matrix) + 8), color=INK)


def _station_stack(station: dict, name_size: int, text_w: float) -> list[tuple]:
    """Der Textblock eines Stationsschilds als Zeilen (Art, Text, Schrift, Größe, Abstand zur vorigen Grundlinie)."""
    name = _normalize_pdf_text(station.get("name") or station.get("label") or station.get("id") or "Station").upper()
    second = " · ".join(
        part for part in (_normalize_pdf_text(station.get("device_type")), _normalize_pdf_text(station.get("game")))
        if part
    ).upper()
    notes = _normalize_pdf_text(station.get("notes"))
    lines, size = _sign_fit(name, text_w, SIGN_BOLD, name_size, 40)
    stack = [("kicker", "SPIELSTATION", SIGN_NUM, 18, 0.0)]
    for index, line in enumerate(lines):
        stack.append(("name", line, SIGN_BOLD, size, 9 * mm + size * SIGN_ASCENT if index == 0 else size * 1.02))
    stack.append(("rule", "", "", 0, 9 * mm))
    if second:
        second_size = 24
        while second_size > 14 and pdf_style.spaced_width(second, SIGN_NUM, second_size, 1.5) > text_w:
            second_size -= 1
        stack.append(("second", second, SIGN_NUM, second_size, 13 * mm))
    if notes:
        note_lines = _wrap_to_width(notes, min(text_w, 150 * mm), SIGN_TEXT, 13, 3)
        for index, line in enumerate(note_lines):
            stack.append(("note", line, SIGN_TEXT, 13, (14 if second else 13) * mm if index == 0 else 6 * mm))
    return stack


def _stack_height(stack: list[tuple]) -> float:
    first, last = stack[0], stack[-1]
    return first[3] * SIGN_ASCENT + sum(item[4] for item in stack) + last[3] * SIGN_DESCENT


def _draw_stack(canvas, stack: list[tuple], center_x: float, top: float) -> None:
    y = top - stack[0][3] * SIGN_ASCENT
    for kind, text, font, size, gap in stack:
        y -= gap
        if kind == "rule":
            canvas.setStrokeColor(CYAN)
            canvas.setLineWidth(1.2)
            canvas.line(center_x - 20 * mm, y, center_x + 20 * mm, y)
        elif kind == "kicker":
            canvas.setFillColor(CYAN_INK)
            pdf_style.draw_spaced(canvas, text, center_x, y, font, size, 3, align="center")
        elif kind == "second":
            canvas.setFillColor(INK_SOFT)
            pdf_style.draw_spaced(canvas, text, center_x, y, font, size, 1.5, align="center")
        else:
            canvas.setFillColor(INK)
            canvas.setFont(font, size)
            canvas.drawCentredString(center_x, y, text)


def _qr_call(canvas, text: str, url: str, center_x: float, qr_y: float, qr_size: float) -> None:
    canvas.setFillColor(CYAN_INK)
    pdf_style.draw_spaced(canvas, text.upper(), center_x, qr_y + qr_size + 3 * mm, SIGN_NUM, 10, 1.6, align="center")
    canvas.setFillColor(INK_SOFT)
    canvas.setFont(SIGN_TEXT, 9)
    canvas.drawCentredString(center_x, qr_y - 4 * mm, _truncate_to_width(_url_label(url), qr_size + 2 * cm, SIGN_TEXT, 9))


def pdf_station_signs(
    tournament: dict,
    stations: list,
    pdf_sponsors: list | None = None,
    pdf_branding: dict | None = None,
    orientation: str = "portrait",
    qr_url: str = "",
    qr_call: str = "Ergebnis melden",
) -> bytes:
    """Je Station ein Schild (A4 hoch oder quer): Stationsname groß, Gerät · Spiel, Hinweis, optional QR."""
    buf = io.BytesIO()
    landscape_mode = orientation == "landscape"
    page_size = landscape(A4) if landscape_mode else A4
    c = pdf_style.new_canvas(buf, page_size, _normalize_pdf_text(f"Stationen - {tournament.get('title') or ''}"),
                             initialFontName=SIGN_TEXT)
    page_w, page_h = page_size
    margin = pdf_style.SIGN_MARGIN
    rows = stations or [{"name": "Station", "device_type": "", "notes": ""}]
    url = str(qr_url or "").strip()

    for page, station in enumerate(rows, 1):
        area_top, area_bottom = _draw_sign_frame(c, page_w, page_h, pdf_branding, pdf_sponsors,
                                                 f"Station {page} von {len(rows)}")
        center_x, text_w = page_w / 2, page_w - 2 * margin
        if url and landscape_mode:
            # Quer: Text links (Spalte 62 % der Breite), QR rechts.
            qr_size = 62 * mm
            qr_x = page_w - margin - qr_size - 8 * mm
            qr_y = (area_top + area_bottom) / 2 - qr_size / 2 - 2 * mm
            _sign_qr(c, url, qr_x, qr_y, qr_size)
            _qr_call(c, qr_call, url, qr_x + qr_size / 2, qr_y, qr_size)
            text_w = page_w * 0.62 - 2 * margin
            center_x = margin + text_w / 2 + 4 * mm
        elif url:
            # Hoch: QR unten mittig, der Text teilt sich die Fläche darüber.
            qr_size = 80 * mm
            qr_y = area_bottom + 6 * mm
            _sign_qr(c, url, (page_w - qr_size) / 2, qr_y, qr_size)
            _qr_call(c, qr_call, url, page_w / 2, qr_y, qr_size)
            area_bottom = qr_y + qr_size + 12 * mm

        # Name so groß wie möglich (96 bzw. 84 pt bis 40 pt), solange der Block in die freie Fläche passt.
        size = 84 if landscape_mode else 96
        stack = _station_stack(station, size, text_w)
        while size > 40 and _stack_height(stack) > area_top - area_bottom:
            size -= 2
            stack = _station_stack(station, size, text_w)
        height = _stack_height(stack)
        top = min(area_top, (area_top + area_bottom) / 2 + height / 2)
        _draw_stack(c, stack, center_x, top)
        c.showPage()

    c.save()
    return buf.getvalue()


# ---------------------------------------------------------------- Urkunde (#3089)
# Premium-Layout nach ``docs/entwicklung/pdf-stil.md`` („Premium-Urkunde“), Vorlage ``scripts/make_pdf_style_samples.py``:
# Guilloche-Rahmen, Rosette mit Platzierung, Siegel, zwei Unterschriftsfelder, ein Farbsatz je Rang. Alles Vektor -
# kein gekacheltes Maskottchen, kein Banner im Hintergrund. Maße in mm von oben (``top``) bzw. unten, wie in der Doku.
CERT_TEXT, CERT_BOLD, CERT_NUM = pdf_style.PRINT_FONT, pdf_style.PRINT_FONT_BOLD, pdf_style.PRINT_FONT_NUM
CERT_WORDMARK = pdf_style.FONT_DIR / "tls-wordmark.png"
CERT_MASCOT = pdf_style.FONT_DIR / "tls-mascot.png"
_CERT_ORDINALS = {2: "zweiten", 3: "dritten", 4: "vierten"}


def issue_place(legal: dict | None) -> str:
    """Ort auf der Urkunde: Vereinssitz, sonst Ort der Vereinsadresse - nie fest im Code. Leer, wenn beides fehlt."""
    legal = legal or {}
    return str(legal.get("registered_seat") or legal.get("city") or "").strip()


def issue_line(place: str, date: str, number: str = "") -> str:
    """„Ort, Datum · Urkunden-Nr. …“ - ohne Ort nur das Datum, ohne Nummer entfällt sie."""
    place = _normalize_pdf_text(place)
    line = f"{place}, {date}" if place else date
    return f"{line} · Urkunden-Nr. {number}" if number else line


def _cert_rank(value) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def certificate_order(certificates: list) -> list:
    """Mehrfach-Urkunden in Übergabe-Reihenfolge: nach Platz, Teilnahme-Urkunden (ohne Platz) danach nach Namen."""
    def key(item: dict):
        row = item.get("row") or {}
        rank = _cert_rank(row.get("rank") or item.get("rank"))
        name = str(row.get("display_name") or item.get("display_name") or "").casefold()
        return (0 if rank else 1, rank, name)

    return sorted(certificates or [], key=key)


def certificate_texts(rank: int) -> dict:
    """Titel, Anlass-Zeile und Platzierung je Rang - eine Stelle für die Wörter auf der Urkunde."""
    if rank == 1:
        lead = "für den Sieg beim"
    elif rank:
        lead = f"für den {_CERT_ORDINALS.get(rank, f'{rank}.')} Platz beim"
    else:
        lead = "für die erfolgreiche Teilnahme am"
    headline = "SIEGERURKUNDE" if rank == 1 else ("URKUNDE" if rank else "TEILNAHMEURKUNDE")
    return {"headline": headline, "lead": lead, "palette": pdf_style.rank_palette(rank)}


def _paper_png(path: Path) -> bytes | None:
    """Die Wortmarke in der Papier-Fassung: Weiß wird Tinte, Türkis bleibt. Die Vereinslogos sind weiß auf transparent
    (für den dunklen Auftritt) - unverändert verschwinden Löwe und „E-SPORTS“ auf jedem Ausdruck."""
    try:
        with Image.open(str(path)) as source:
            image = source.convert("RGBA")
    except Exception:
        return None
    bbox = image.getchannel("A").getbbox()
    if bbox:
        image = image.crop(bbox)
    red, green, blue, alpha = image.split()
    light = [channel.point(lambda v: 255 if v > 200 else 0) for channel in (red, green, blue)]
    mask = ImageChops.multiply(ImageChops.multiply(light[0], light[1]), light[2])
    ink = Image.new("RGBA", image.size, ImageColor.getrgb(pdf_style.INK_HEX) + (255,))
    ink.putalpha(alpha)
    out = io.BytesIO()
    Image.composite(ink, image, mask).save(out, "PNG")
    return out.getvalue()


_PAPER_CACHE: dict[str, bytes | None] = {}


def _paper_logo(path: Path) -> ImageReader | None:
    key = str(path)
    if key not in _PAPER_CACHE:
        _PAPER_CACHE[key] = _paper_png(path)
    data = _PAPER_CACHE[key]
    return ImageReader(io.BytesIO(data)) if data else None


def _cropped_logo(path: Path | None) -> ImageReader | None:
    if not path:
        return None
    try:
        with Image.open(str(path)) as source:
            image = source.convert("RGBA")
        bbox = image.getchannel("A").getbbox()
        return ImageReader(image.crop(bbox) if bbox else image)
    except Exception:
        return None


def _image_h(canvas, image: ImageReader, cx: float, y: float, height: float, max_w: float) -> None:
    """Ein Bild mittig auf ``cx``, Unterkante ``y``, ``height`` hoch (schmaler, falls es breiter als ``max_w`` würde)."""
    iw, ih = image.getSize()
    if not iw or not ih:
        return
    w = height * iw / ih
    if w > max_w:
        height, w = height * max_w / w, max_w
    canvas.drawImage(image, cx - w / 2, y, w, height, mask="auto")


def _spaced(canvas, text: str, x: float, y: float, font: str, size: float, tracking: float, *,
            align: str = "left") -> float:
    """Gesperrter Text (Versalien-Labels); ``tracking`` in pt je Zeichen."""
    width = stringWidth(text, font, size) + tracking * max(0, len(text) - 1)
    if align == "center":
        x -= width / 2
    elif align == "right":
        x -= width
    canvas.saveState()  # sonst bleibt die Sperrung am Canvas hängen
    t = canvas.beginText(x, y)
    t.setFont(font, size)
    t.setCharSpace(tracking)
    t.textOut(text)
    canvas.drawText(t)
    canvas.restoreState()
    return width


def _fit(text: str, font: str, start: float, floor: float, width: float) -> tuple[str, float]:
    """Erst verkleinern bis ``floor``, dann kürzen - so steht ein langer Name ganz da, solange es geht."""
    size = start
    while size > floor and stringWidth(text, font, size) > width:
        size -= 0.5
    return _truncate_to_width(text, width, font, size), size


def _guilloche_band(canvas, page_w: float, page_h: float, inset: float, band: float, color, *,
                    curves: int = 7, waves_per_cm: float = 0.55) -> None:
    """Feines Linienmuster im Rahmen (wie auf Wertpapieren). Jede Seite hat eine ganze Zahl Wellen, deshalb treffen
    sich alle Linien sauber in den Ecken."""
    canvas.setStrokeColor(color)
    canvas.setLineWidth(0.4)
    mid, amp = band / 2, band / 2 * 0.92
    sides = (
        (inset, inset, 1, 0, 0, 1, page_w - 2 * inset),
        (page_w - inset, inset, 0, 1, -1, 0, page_h - 2 * inset),
        (page_w - inset, page_h - inset, -1, 0, 0, -1, page_w - 2 * inset),
        (inset, page_h - inset, 0, -1, 1, 0, page_h - 2 * inset),
    )
    for sx, sy, dx, dy, nx, ny, length in sides:
        waves = max(1, round(length / cm * waves_per_cm))
        steps = int(length / (0.6 * mm))
        for k in range(curves):
            phase = math.pi * k / curves
            path = canvas.beginPath()
            for s in range(steps + 1):
                t = s / steps
                off = mid + amp * math.sin(2 * math.pi * waves * t + phase) * math.sin(math.pi * t) ** 0.15
                x, y = sx + dx * length * t + nx * off, sy + dy * length * t + ny * off
                (path.moveTo if s == 0 else path.lineTo)(x, y)
            canvas.drawPath(path, stroke=1, fill=0)


def _rosette(canvas, cx: float, cy: float, r: float, color) -> None:
    """Spirograph-Rosette hinter der Platzierung - ein einziges Ornament, kein Muster über die Seite."""
    canvas.setStrokeColor(color)
    canvas.setLineWidth(0.3)
    rr, d = r * 0.31, r * 0.62
    path = canvas.beginPath()
    steps = 2400
    for s in range(steps + 1):
        t = 2 * math.pi * 31 * s / steps
        x = cx + (r - rr) * math.cos(t) + d * math.cos((r - rr) / rr * t)
        y = cy + (r - rr) * math.sin(t) - d * math.sin((r - rr) / rr * t)
        (path.moveTo if s == 0 else path.lineTo)(x, y)
    canvas.drawPath(path, stroke=1, fill=0)


def _diamond(canvas, x: float, y: float, size: float, color, core: float = 0.0) -> None:
    canvas.saveState()
    canvas.translate(x, y)
    canvas.rotate(45)
    canvas.setFillColor(color)
    canvas.rect(-size / 2, -size / 2, size, size, fill=1, stroke=0)
    if core:
        canvas.setFillColor(WHITE)
        canvas.rect(-core / 2, -core / 2, core, core, fill=1, stroke=0)
    canvas.restoreState()


def _circle_text(canvas, text: str, cx: float, cy: float, r: float, font: str, size: float) -> None:
    """Umschrift im Uhrzeigersinn über den ganzen Kreis, der Rest gleichmäßig als Sperrung verteilt."""
    total = sum(stringWidth(ch, font, size) for ch in text)
    gap = max(0.0, (2 * math.pi * r - total) / len(text))
    angle = math.pi + stringWidth(text[0], font, size) / 2 / r
    canvas.setFont(font, size)
    for ch in text:
        w = stringWidth(ch, font, size) + gap
        angle -= w / 2 / r
        canvas.saveState()
        canvas.translate(cx + r * math.cos(angle), cy + r * math.sin(angle))
        canvas.rotate(math.degrees(angle) - 90)
        canvas.drawCentredString(0, 0, ch)
        canvas.restoreState()
        angle -= w / 2 / r


def _seal(canvas, cx: float, cy: float, r: float, accent, ink, mascot: ImageReader | None, year: str) -> None:
    """Siegel mit Zackenrand, Umschrift und dem weißen Maskottchen - die einzige Stelle, an der es noch steht."""
    canvas.setFillColor(accent)
    path = canvas.beginPath()
    teeth = 48
    for i in range(teeth * 2 + 1):
        a = math.pi * i / teeth
        rad = r if i % 2 == 0 else r * 0.94
        (path.moveTo if i == 0 else path.lineTo)(cx + rad * math.cos(a), cy + rad * math.sin(a))
    path.close()
    canvas.drawPath(path, fill=1, stroke=0)
    canvas.setFillColor(ink)
    canvas.circle(cx, cy, r * 0.88, fill=1, stroke=0)
    canvas.setStrokeColor(WHITE)
    canvas.setLineWidth(0.5)
    canvas.circle(cx, cy, r * 0.84, fill=0, stroke=1)
    canvas.circle(cx, cy, r * 0.58, fill=0, stroke=1)
    canvas.setFillColor(WHITE)
    _circle_text(canvas, f"{CLUB_NAME} · {year} · ", cx, cy, r * 0.66, CERT_NUM, r * 0.16)
    if mascot:
        _image_h(canvas, mascot, cx, cy - r * 0.40, r * 0.80, r * 0.95)


def _certificate_page(canvas, page_w: float, page_h: float, certificate: dict, *, wordmark, mascot,
                      issue: str, year: str, signers: dict, sponsor_names: list[str]) -> None:
    source = certificate.get("source") or {}
    row = certificate.get("row") or {}
    rank = _cert_rank(row.get("rank") or certificate.get("rank"))
    texts = certificate_texts(rank)
    accent, ink, light = texts["palette"]
    cx = page_w / 2

    def top(value_mm: float) -> float:
        return page_h - value_mm * mm

    canvas.setFillColor(PAPER)
    canvas.rect(0, 0, page_w, page_h, fill=1, stroke=0)

    # Rahmen: Guilloche-Band 9-17 mm, außen 1,6 pt Akzent mit Eck-Rauten, innen 0,5 pt Rang-Tinte bei 19 mm.
    _guilloche_band(canvas, page_w, page_h, 9 * mm, 8 * mm, light)
    canvas.setStrokeColor(accent)
    canvas.setLineWidth(1.6)
    canvas.rect(9 * mm, 9 * mm, page_w - 18 * mm, page_h - 18 * mm, fill=0, stroke=1)
    canvas.setStrokeColor(ink)
    canvas.setLineWidth(0.5)
    canvas.rect(19 * mm, 19 * mm, page_w - 38 * mm, page_h - 38 * mm, fill=0, stroke=1)
    for ex, ey in ((9 * mm, 9 * mm), (page_w - 9 * mm, 9 * mm), (9 * mm, page_h - 9 * mm), (page_w - 9 * mm, page_h - 9 * mm)):
        _diamond(canvas, ex, ey, 4.4 * mm, accent, core=2 * mm)

    # Kopf: Wortmarke (Papier-Fassung), Titel, Zierlinie mit Raute.
    if wordmark:
        _image_h(canvas, wordmark, cx, top(44), 15 * mm, 120 * mm)
    else:
        canvas.setFillColor(INK)
        canvas.setFont(CERT_BOLD, 16)
        canvas.drawCentredString(cx, top(40), CLUB_NAME)
    canvas.setFillColor(INK)
    _spaced(canvas, texts["headline"], cx, top(62), CERT_NUM, 30, 5, align="center")
    canvas.setStrokeColor(accent)
    canvas.setLineWidth(0.8)
    canvas.line(cx - 40 * mm, top(67), cx - 4 * mm, top(67))
    canvas.line(cx + 4 * mm, top(67), cx + 40 * mm, top(67))
    _diamond(canvas, cx, top(67), 2.6 * mm, accent)

    # Name (Spieler oder Team): 34 pt, verkleinert bis 20 pt bei mehr als 140 mm, dann gekürzt.
    canvas.setFillColor(INK_SOFT)
    _spaced(canvas, "VERLIEHEN AN", cx, top(80), CERT_NUM, 9, 2.4, align="center")
    recipient = _normalize_pdf_text(row.get("display_name") or certificate.get("display_name") or "Teilnehmer")
    name, size = _fit(recipient, CERT_BOLD, 34, 20, 140 * mm)
    if name != recipient:
        name, size = _fit(recipient, CERT_BOLD, 20, 20, 160 * mm)
    canvas.setFillColor(INK)
    canvas.setFont(CERT_BOLD, size)
    canvas.drawCentredString(cx, top(95), name)
    canvas.setStrokeColor(accent)
    canvas.setLineWidth(0.6)
    canvas.line(cx - 65 * mm, top(99), cx + 65 * mm, top(99))

    # Platzierung: Rosette, weißer Kreis mit Doppelring, Ziffer in Rang-Tinte.
    py = top(141)
    _rosette(canvas, cx, py, 25 * mm, light)
    canvas.setFillColor(WHITE)
    canvas.circle(cx, py, 19 * mm, fill=1, stroke=0)
    canvas.setStrokeColor(accent)
    canvas.setLineWidth(1.2)
    canvas.circle(cx, py, 19 * mm, fill=0, stroke=1)
    canvas.setLineWidth(0.4)
    canvas.circle(cx, py, 17.6 * mm, fill=0, stroke=1)
    canvas.setFillColor(ink)
    if rank:
        digits = str(rank)
        canvas.setFont(CERT_NUM, 74 if len(digits) == 1 else (60 if len(digits) == 2 else 44))
        canvas.drawCentredString(cx, py - 9 * mm, digits)
        _spaced(canvas, "PLATZ", cx, py - 14.5 * mm, CERT_NUM, 9, 3, align="center")
    else:
        total = _cert_rank(certificate.get("participant_count"))
        _spaced(canvas, "TEILNAHME", cx, py - 1.5 * mm, CERT_NUM, 13, 1.8, align="center")
        if total:
            canvas.setFillColor(INK_SOFT)
            _spaced(canvas, f"1 VON {total}", cx, py - 8 * mm, CERT_NUM, 8, 1.6, align="center")

    # Anlass: Einleitung, Event, Spiel · Wertung.
    canvas.setFillColor(INK_SOFT)
    canvas.setFont(CERT_TEXT, 11)
    canvas.drawCentredString(cx, top(186), texts["lead"])
    event = _normalize_pdf_text(source.get("title") or CLUB_NAME)
    event_text, event_size = _fit(event, CERT_BOLD, 18, 11, 150 * mm)
    canvas.setFillColor(INK)
    canvas.setFont(CERT_BOLD, event_size)
    canvas.drawCentredString(cx, top(195), event_text)
    context = " · ".join(
        _normalize_pdf_text(part).upper()
        for part in (source.get("game") or source.get("subtitle") or certificate.get("subtitle"),
                     certificate.get("category") or "Gesamtwertung")
        if _normalize_pdf_text(part)
    )
    context_text, context_size = _fit(context, CERT_NUM, 9.5, 7, 150 * mm)
    canvas.setFillColor(ink)
    _spaced(canvas, context_text, cx, top(202), CERT_NUM, context_size, 1.6, align="center")

    # Kennzahlen: bis 3, ohne Kästen, mit feinen Trennstrichen.
    metrics = [m for m in (certificate.get("metrics") or []) if m and m.get("value") not in (None, "")][:3]
    if metrics:
        slot = 48 * mm
        left = cx - slot * len(metrics) / 2
        my = top(219)
        for index, metric in enumerate(metrics):
            mx = left + slot * (index + 0.5)
            value, value_size = _fit(_normalize_pdf_text(str(metric.get("value"))), CERT_NUM, 17, 10, slot - 4 * mm)
            canvas.setFillColor(INK)
            canvas.setFont(CERT_NUM, value_size)
            canvas.drawCentredString(mx, my, value)
            label = _truncate_to_width(str(metric.get("label") or "").upper(), slot - 8 * mm, CERT_NUM, 7)
            canvas.setFillColor(INK_FAINT)
            _spaced(canvas, label, mx, my - 5 * mm, CERT_NUM, 7, 1.3, align="center")
            if index:
                canvas.setStrokeColor(RULE)
                canvas.setLineWidth(0.5)
                canvas.line(left + slot * index, my - 6 * mm, left + slot * index, my + 6 * mm)

    # Unterschriften links und rechts (ohne Namen bleibt die Linie zum händischen Unterschreiben), Siegel dazwischen.
    sy = 46 * mm
    for sx, role, key in ((52 * mm, "TURNIERLEITUNG", "lead"), (page_w - 52 * mm, "VORSTAND", "board")):
        canvas.setStrokeColor(INK)
        canvas.setLineWidth(0.5)
        canvas.line(sx - 28 * mm, sy, sx + 28 * mm, sy)
        who = _normalize_pdf_text((signers or {}).get(key))
        if who:
            canvas.setFillColor(INK)
            canvas.setFont(CERT_TEXT, 8.5)
            canvas.drawCentredString(sx, sy - 4.5 * mm, _truncate_to_width(who, 54 * mm, CERT_TEXT, 8.5))
        canvas.setFillColor(INK_FAINT)
        _spaced(canvas, role, sx, sy - 8.5 * mm, CERT_NUM, 7, 1.4, align="center")
    _seal(canvas, cx, sy + 2 * mm, 15 * mm, accent, ink, mascot, year)

    canvas.setFillColor(INK_SOFT)
    canvas.setFont(CERT_TEXT, 8)
    canvas.drawCentredString(cx, 29 * mm, issue)
    if sponsor_names:
        line = _truncate_to_width("MIT UNTERSTÜTZUNG VON  ·  " + "  ·  ".join(sponsor_names), 150 * mm, CERT_NUM, 6.5)
        canvas.setFillColor(INK_FAINT)
        _spaced(canvas, line, cx, 22.5 * mm, CERT_NUM, 6.5, 1.2, align="center")


def pdf_certificates(
    certificates: list,
    pdf_sponsors: list | None = None,
    pdf_branding: dict | None = None,
    *,
    issue_place: str = "",
    signers: dict | None = None,
    issued_label: str | None = None,
) -> bytes:
    """A4-Urkunden für Turnier- und Fast-Lap-Platzierungen, eine Seite je Urkunde, nach Platz sortiert.

    ``issue_place`` (Vereinssitz aus den Vereinsdaten), ``signers`` (``lead``, ``board``) und das Datum gelten für den
    ganzen Satz. Ohne Ort steht nur das Datum da.
    """
    rows = certificate_order(certificates)
    if not rows:
        rows = [{"source": {"title": CLUB_NAME}, "row": {"display_name": "Teilnehmer", "rank": None}}]
    event = _normalize_pdf_text((rows[0].get("source") or {}).get("title") or CLUB_NAME)
    title = f"{'Urkunden' if len(rows) > 1 else 'Urkunde'} – {event}"
    buf = io.BytesIO()
    page_w, page_h = A4
    c = pdf_style.new_canvas(buf, A4, title, initialFontName=CERT_TEXT)

    branding = pdf_branding or {}
    wordmark = _paper_logo(CERT_WORDMARK)
    mascot = _cropped_logo(_brand_asset_path(branding.get("mascot_url")) or CERT_MASCOT)
    today = club_now()
    issued = _normalize_pdf_text(issued_label or today.strftime("%d.%m.%Y"))
    year = issued[-4:] if re.search(r"\d{4}$", issued) else str(today.year)
    issue = issue_line(issue_place, issued)
    sponsor_names = [
        _normalize_pdf_text(s.get("name")).upper() for s in (pdf_sponsors or []) if _normalize_pdf_text(s.get("name"))
    ][:3]
    for certificate in rows:
        _certificate_page(c, page_w, page_h, certificate, wordmark=wordmark, mascot=mascot, issue=issue,
                          year=year, signers=signers or {}, sponsor_names=sponsor_names)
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
    **issue,
) -> bytes:
    return pdf_certificates(
        [{"source": source, "row": row, "category": category, "metrics": metrics or []}],
        pdf_sponsors=pdf_sponsors,
        pdf_branding=pdf_branding,
        **issue,
    )


def pdf_qr_sign(
    title: str,
    url: str,
    subtitle: str = "",
    eyebrow: str = "QR CODE",
    pdf_sponsors: list | None = None,
    pdf_branding: dict | None = None,
    call: str = "Scannen und öffnen",
) -> bytes:
    """QR-Schild A4 (Anmeldung, Check-in, Anzeigen, Wegweiser): Kicker, Titel, großer QR im Rahmen, Aufruf, Adresse."""
    buf = io.BytesIO()
    page_w, page_h = A4
    c = pdf_style.new_canvas(buf, A4, _normalize_pdf_text(title) or "QR-Schild", initialFontName=SIGN_TEXT)
    area_top, area_bottom = _draw_sign_frame(c, page_w, page_h, pdf_branding, pdf_sponsors)
    margin = pdf_style.SIGN_MARGIN
    text_w = page_w - 2 * margin - 1 * cm

    kicker = _normalize_pdf_text(eyebrow or "QR CODE").upper()[:64]
    c.setFillColor(CYAN_INK)
    pdf_style.draw_spaced(c, kicker, page_w / 2, area_top - 16 * SIGN_ASCENT - 6 * mm, SIGN_NUM, 16, 3,
                          align="center")

    display_title = _normalize_pdf_text(title) or CLUB_NAME  # Vereinsname nie upper() (#2773)
    lines, size = _sign_fit(display_title, text_w, SIGN_BOLD, 44, 24)
    y = area_top - 6 * mm - 16 * SIGN_ASCENT - 8 * mm - size * SIGN_ASCENT
    c.setFillColor(INK)
    c.setFont(SIGN_BOLD, size)
    for index, line in enumerate(lines):
        if index:
            y -= size * 1.08
        c.drawCentredString(page_w / 2, y, line)
    y -= size * SIGN_DESCENT
    if subtitle:
        sub_lines = _wrap_to_width(_normalize_pdf_text(subtitle), text_w, SIGN_TEXT, 13, 2)
        c.setFillColor(INK_SOFT)
        c.setFont(SIGN_TEXT, 13)
        for line in sub_lines:
            y -= 7 * mm
            c.drawCentredString(page_w / 2, y, line)

    # QR 110 mm im Rahmen; bei langem Titel rückt er nach unten und wird nötigenfalls kleiner (nie unter 70 mm).
    below = 16 * mm + 7 * mm + 4 * mm  # Aufruf und Adresse unter dem Rahmen
    qr_size = min(110 * mm, y - 12 * mm - 6 * mm - below - area_bottom - 6 * mm)
    qr_size = max(qr_size, 70 * mm)
    qr_y = y - 12 * mm - 6 * mm - qr_size
    qr_x = (page_w - qr_size) / 2
    target = str(url or "https://lionsquad.at")
    c.setStrokeColor(RULE)
    c.setLineWidth(0.6)
    c.roundRect(qr_x - 6 * mm, qr_y - 6 * mm, qr_size + 12 * mm, qr_size + 12 * mm, 3 * mm, stroke=1, fill=0)
    _sign_qr(c, target, qr_x, qr_y, qr_size)

    c.setFillColor(INK)
    pdf_style.draw_spaced(c, _normalize_pdf_text(call).upper(), page_w / 2, qr_y - 16 * mm, SIGN_NUM, 14, 2.4,
                          align="center")
    c.setFillColor(INK_SOFT)
    c.setFont(SIGN_TEXT, 11)
    c.drawCentredString(page_w / 2, qr_y - 23 * mm, _truncate_to_width(_url_label(target), text_w, SIGN_TEXT, 11))
    c.showPage()
    c.save()
    return buf.getvalue()


# ---------------------------------------------------------------- Regelwerk der Liga (docs/LIGA.md, #1646)

# Randstrich und Hinweis der geänderten Abschnitte: Der Strich trägt die Farbe, das Wort „GEÄNDERT“ sagt es auch ohne Farbe.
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
    html = re.sub(r"`(.+?)`", rf'<font face="{FONT_MONO}">\1</font>', html)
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
            out += f'<a href="{escape(target, {chr(34): "&quot;"})}" color="{ACCENT_INK_HEX}"><u>{label}</u></a>'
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
        self.canv.setLineWidth(pdf_style.MARK_WIDTH)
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
        "code": ParagraphStyle("RulesCode", parent=body, fontName=FONT_MONO, fontSize=8, leading=11, backColor=TINT, borderPadding=4),
        "cell": ParagraphStyle("RulesCell", parent=body, fontSize=8.5, leading=11, spaceAfter=0),
        "cell_small": ParagraphStyle("RulesCellSmall", parent=body, fontSize=6, leading=8, spaceAfter=0),
        "meta": ParagraphStyle("RulesMeta", parent=body, textColor=INK_SOFT, fontSize=8.5, leading=12, spaceAfter=2),
        "h1": ParagraphStyle("RulesH1", parent=base["TLSSection"], fontSize=13, leading=17, spaceBefore=14, spaceAfter=6, keepWithNext=1),
        "h2": ParagraphStyle("RulesH2", parent=base["TLSSection"], fontSize=11, leading=15, spaceBefore=10, spaceAfter=4, keepWithNext=1),
        "h3": ParagraphStyle("RulesH3", parent=base["TLSBody"], fontName=FONT_BOLD, fontSize=9.5, leading=13, spaceBefore=8, spaceAfter=3, keepWithNext=1),
        "box_title": ParagraphStyle("RulesBoxTitle", parent=base["TLSSection"], fontSize=11, leading=15, spaceBefore=4, spaceAfter=3, textColor=CYAN_INK),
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
    pad = 3 if columns > 6 else 5
    table.setStyle(pdf_style.text_table_style(
        ("LEFTPADDING", (0, 0), (-1, -1), pad), ("RIGHTPADDING", (0, 0), (-1, -1), pad),
        *([("LINEBEFORE", (0, 0), (0, -1), pdf_style.MARK_WIDTH, MARK_INK)] if marked else []),
    ))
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
    table.setStyle(pdf_style.text_table_style(
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        *style, *([("LINEBEFORE", (0, 0), (0, -1), 2.2, MARK_INK)] if marked else []),
    ))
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
        link = f'<a href="#{escape(row["anchor"])}" color="{ACCENT_INK_HEX}"><u>{title}</u></a>' if row["anchor"] in anchors else title
        story.append(Paragraph(f"{word}: {link}", styles["toc"]))
    for row in removed:
        story.append(Paragraph(f"Entfernt: {escape(_rules_pdf_text(row.get('title') or 'Einleitung'))}", styles["toc"]))
    story.append(Spacer(1, 10))
    return story


_RULES_NUMBER = re.compile(r"^(§\s*\d+[a-z]?|\d+(?:\.\d+)*\.?)\s+(.+)$")


def _rules_heading(title: str) -> str:
    """Abschnittstitel: die Nummer davor („§ 3“, „2.1“) in Rajdhani und Türkis-Tinte, der Name in Asap."""
    text = _rules_pdf_text(title)
    match = _RULES_NUMBER.match(text)
    if not match:
        return escape(text)
    return (f'<font name="{pdf_style.FONT_NUM}" color="{ACCENT_INK_HEX}">{escape(match.group(1))}</font>&nbsp;&nbsp;'
            f"{escape(match.group(2))}")


def pdf_league_rules(document: dict, pdf_branding: dict | None = None) -> bytes:
    """Eine Fassung des Regelwerks: Version und Datum auf jeder Seite, geänderte Abschnitte mit Strich und Wort. Alles kommt aus der
    Fassung; ohne Erzeugungszeit, damit dieselbe Fassung dieselbe Datei gibt."""
    buf = io.BytesIO()
    title = _rules_pdf_text(document.get("title") or "Regelwerk")
    doc = _doc(buf, f"{title} - Version {document.get('version')}", branding=pdf_branding, doc_type="Regelwerk")
    doc.invariant = 1
    footer = _rules_footer_text(document)
    styles = _rules_styles()
    sections = document.get("sections") or []
    anchors = {row["anchor"] for row in sections}
    width = pdf_style.content_width(doc)

    def page(canvas, template):
        # Ohne Sponsorenband und ohne Erstellt-Zeit: dieselbe Fassung gibt dieselbe Datei.
        _page_frame(canvas, template, footer, sponsors=False)

    story: list = []
    _header(story, styles, _rules_pdf_text(document.get("context")) or "Regelwerk", title, footer)
    if document.get("change_reason"):
        story.append(Paragraph(escape(_rules_pdf_text(f"Änderungsgrund: {document['change_reason']}")), styles["meta"]))
    story.append(Spacer(1, 10))
    story.extend(_rules_change_box(document, styles, anchors))
    headed = [row for row in sections if row.get("title") and int(row.get("level") or 0) <= 2]
    if len(headed) >= 3:
        story.append(Paragraph("Inhalt", styles["h2"]))
        for row in headed:
            indent = "&nbsp;&nbsp;&nbsp;" if int(row.get("level") or 0) > 1 else ""
            story.append(Paragraph(f'{indent}<a href="#{escape(row["anchor"])}" color="{ACCENT_INK_HEX}">{escape(_rules_pdf_text(row["title"]))}</a>', styles["toc"]))
        story.append(Spacer(1, 8))
    for row in sections:
        marked = bool(row.get("mark"))
        make = _MarkedParagraph if marked else Paragraph
        if row.get("title"):
            word = {"new": "NEU", "changed": "GEÄNDERT"}.get(row.get("mark"))
            hint = f' <font size="7" color="{ACCENT_INK_HEX}">{word} IN VERSION {document.get("version")}</font>' if word else ""
            markup = f'<a name="{escape(row["anchor"])}"/>{_rules_heading(row["title"])}{hint}'
            story.append(make(markup, styles[f"h{min(max(int(row.get('level') or 1), 1), 3)}"]))
        elif marked:
            story.append(make(f'<a name="{escape(row["anchor"])}"/><font size="7" color="{ACCENT_INK_HEX}">GEÄNDERT IN VERSION {document.get("version")}</font>', styles["meta"]))
        story.extend(_rules_blocks(row.get("body_md") or "", styles, width, anchors, marked))
    doc.build(story, onFirstPage=page, onLaterPages=page)
    return buf.getvalue()


# ---------------------------------------------------------------- Sponsoring-Bericht (#2723)
# Ein Bericht je Sponsor mit Verlängerungsangebot, im Stil der Paketbeschreibung „Sponsoring“: dunkler Kopf mit Logo und
# „SPONSORING“ nur auf der ersten Seite (der Rest bleibt hell, wie jedes PDF hier), je Stufe ein farbiger Balken, ein
# gerahmter Kasten mit den Leistungen und ein Preisfähnchen. Alle Texte kommen fertig aus ``services.sponsor_report.document``.

# Je Stufe: Balken von - bis, Rahmen, Fähnchen, Schrift auf dem Balken, Schrift auf dem Fähnchen.
SPONSOR_TIER_STYLES = pdf_style.TIER_COLORS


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
        canvas.linearGradient(0, 0, self.width, 0, (start, end), extend=False)
        canvas.restoreState()
        canvas.setFillColor(text_color)
        canvas.setFont(FONT_BOLD, 11)
        label = self.label.upper() + (" · FORTSETZUNG" if self.drawn else "")
        canvas.drawCentredString(self.width / 2, self.height / 2 - 4, label)
        self.drawn += 1


class _PriceFlag(Flowable):
    """Das Preisfähnchen rechts unten im Paket - mit den drei Strichen davor wie in der Vorlage."""

    def __init__(self, text: str, fill, ink, height: float = 0.95 * cm):
        super().__init__()
        self.text, self.fill, self.ink, self.height = text, fill, ink, height
        self.flag_width = stringWidth(text, FONT_BOLD, 12) + 1.5 * cm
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
        canvas.setFont(FONT_BOLD, 12)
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
        "h1": ParagraphStyle("SRH1", parent=body, fontName=FONT_BOLD, fontSize=15, leading=19, spaceBefore=18, spaceAfter=3),
        "h2": ParagraphStyle("SRH2", parent=body, fontName=FONT_BOLD, fontSize=10.5, leading=14, textColor=CYAN_INK, spaceBefore=11,
                             spaceAfter=4),
        "body": ParagraphStyle("SRText", parent=body, spaceAfter=6),
        "box_label": ParagraphStyle("SRBoxLabel", parent=body, fontName=FONT_BOLD, fontSize=7.5, leading=10, textColor=CYAN_INK, spaceAfter=5),
        "fact_label": ParagraphStyle("SRFactLabel", parent=body, fontSize=8, leading=11, textColor=INK_SOFT),
        "fact_value": ParagraphStyle("SRFactValue", parent=body, fontName=FONT_BOLD, fontSize=9.5, leading=12.5),
        "club": ParagraphStyle("SRClub", parent=body, fontSize=8.8, leading=12.5),
        "bullet": ParagraphStyle("SRBullet", parent=body, leftIndent=14, bulletIndent=3, spaceAfter=2),
        "group": ParagraphStyle("SRGroup", parent=body, fontName=FONT_BOLD, leftIndent=16, bulletIndent=4, spaceBefore=4, spaceAfter=1),
        "sub": ParagraphStyle("SRSub", parent=body, leftIndent=32, bulletIndent=20, spaceAfter=1),
        "cell": ParagraphStyle("SRCell", parent=body, fontSize=9, leading=12),
        "head_cell": ParagraphStyle("SRHeadCell", parent=body, fontName=pdf_style.FONT_NUM, fontSize=8.5, leading=10, textColor=CYAN_INK),
        "leistungen": ParagraphStyle("SRLeistungen", parent=body, fontName=FONT_BOLD, fontSize=12.5, leading=16, spaceAfter=1),
        "includes": ParagraphStyle("SRIncludes", parent=body, fontName=FONT_ITALIC, fontSize=8.8, leading=12, textColor=INK_SOFT, spaceAfter=4),
        "num_value": ParagraphStyle("SRNumValue", parent=body, fontName=pdf_style.FONT_NUM, fontSize=26, leading=28, textColor=INK),
        "num_label": ParagraphStyle("SRNumLabel", parent=body, fontSize=8.5, leading=11, textColor=INK_SOFT),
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
    data = [[Paragraph(escape(text.upper()), styles["head_cell"]) for text in head]]
    data += [[Paragraph(cell, styles["cell"]) for cell in row] for row in rows]
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(pdf_style.text_table_style())
    return table


def _report_package(package: dict, styles: dict, width: float) -> list:
    """Ein Paket wie in der Vorlage: Balken, Kasten mit „Leistungen:“, „beinhaltet alle Leistungen aus …“, Bereiche mit ihren
    Leistungen und das Preisfähnchen.

    Eine Tabelle mit einer Zeile je Absatz statt einer großen Zelle: So bricht ein langes Paket (bis zu 40 Leistungen) über
    die Seite um, statt das PDF mit „LayoutError“ abstürzen zu lassen. Der Balken ist die Kopfzeile und steht auf der
    Folgeseite wieder oben; der Rahmen schließt sich auf jeder Seite."""
    style = SPONSOR_TIER_STYLES.get(package.get("tier")) or SPONSOR_TIER_STYLES["main"]
    border = style[2]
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
    price = [_PriceFlag(_normalize_pdf_text(package.get("amount_text")), style[3], style[5])]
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
    table.setStyle(pdf_style.layout_table_style(*commands))
    # Balken und die ersten Zeilen beginnen gemeinsam - nie ein Balken allein unten auf der Seite.
    return [CondPageBreak(4.5 * cm), table]


def _report_numbers(numbers: list[dict], styles: dict, width: float) -> list:
    """Die Zahlen als Kacheln: vier je Reihe, mit langen Werten („100.000.000+“) drei - und die Schrift so klein, dass jeder
    Wert in einer Zeile bleibt, nie getrennt."""
    # Kachel nach Vorgabe: dünner Rahmen, 0,8 mm Türkis-Kante oben, Zahl in Rajdhani, Label darunter.
    out = []
    gap = 4 * mm
    per_row = 4 if all(len(str(row.get("value") or "")) <= 7 for row in numbers) else 3
    for start in range(0, len(numbers), per_row):
        chunk = numbers[start:start + per_row]
        tile = (width - gap * (len(chunk) - 1)) / len(chunk)
        widest = max(stringWidth(_normalize_pdf_text(row.get("value")), pdf_style.FONT_NUM, 1) for row in chunk) or 1
        size = max(11.0, min(26.0, (tile - 24) / widest))
        value_style = ParagraphStyle("SRNumValueFit", parent=styles["num_value"], fontSize=size, leading=size + 3)
        cells: list = []
        widths: list = []
        commands: list = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 9),
                          ("BOTTOMPADDING", (0, 0), (-1, -1), 9), ("LEFTPADDING", (0, 0), (-1, -1), 4 * mm)]
        for index, row in enumerate(chunk):
            if index:
                cells.append("")
                widths.append(gap)
            column = len(cells)
            cells.append([Paragraph(_report_text(row.get("value")), value_style),
                          Paragraph(_report_text(row.get("label")), styles["num_label"])])
            widths.append(tile)
            commands += [("BOX", (column, 0), (column, 0), 0.6, RULE),
                         ("LINEABOVE", (column, 0), (column, 0), 0.8 * mm, CYAN)]
        table = Table([cells], colWidths=widths)
        table.setStyle(pdf_style.layout_table_style(*commands))
        out.extend([table, Spacer(1, 5)])
    return out


def _report_footer_lines(document: dict) -> list[str]:
    """Vereinszeile, darunter Titel mit Sponsor und Stand. Ein langer Firmenname bricht um - nie gekürzt."""
    sponsor = _normalize_pdf_text((document.get("sponsor") or {}).get("name"))
    return [_normalize_pdf_text((document.get("club") or {}).get("line")),
            _normalize_pdf_text(f"{document.get('title')} · {sponsor} · Stand {document.get('stand')}")]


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
    """Sponsoring-Bericht mit Verlängerungsangebot (#2723): Eckdaten, Leistungsnachweis, Reichweite des Vereins (#3122),
    Vereinszahlen, Angebot. Ohne ``offer`` (nur Auskunft) endet er nach den Zahlen."""
    buf = io.BytesIO()
    branding = pdf_branding or {}
    sponsor = document.get("sponsor") or {}
    doc = _doc(buf, f"{document.get('title')} - {sponsor.get('name')}", branding=branding, doc_type="Bericht",
               author=_normalize_pdf_text((document.get("club") or {}).get("name")))
    styles = _sponsor_report_styles()
    # Der Rahmen der Seite hat innen je 6 pt Rand - so breit wie der Text sind Tabellen und Kästen erst mit diesem Abzug
    # (wie beim Regelwerk, ``pdf_league_rules``).
    width = pdf_style.content_width(doc)
    footer = _report_footer_lines(document)

    def page(canvas, template):
        # Kein Sponsorenband: sonst stünden andere Sponsoren im Bericht für diesen einen.
        _page_frame(canvas, template, footer[1], sponsors=False, left=footer[0])

    story: list = []
    # Titelblock: Kicker (Art des Berichts), Name des Sponsors, Zeitraum. Das Logo des Empfängers steht rechts daneben,
    # höchstens 14 mm hoch, in Originalfarben.
    heading = pdf_style.title_block(
        _normalize_pdf_text(document.get("title")), _normalize_pdf_text(sponsor.get("name")),
        _normalize_pdf_text(f"Zeitraum {document.get('period')} · Stand {document.get('stand')}" if document.get("period")
                            else f"Stand {document.get('stand')}"))
    logo = _fit_image(_local_upload_path(sponsor.get("logo_url")), 4.2 * cm, 14 * mm)
    if logo:
        top = Table([[heading[:-1], logo]], colWidths=[width - 4.8 * cm, 4.8 * cm])
        top.setStyle(pdf_style.layout_table_style(*[("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                                                    ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
        story.extend([top, heading[-1]])
    else:
        story.extend(heading)

    # Eckdaten und Verein nebeneinander.
    fact_rows = [[Paragraph(_report_text(row["label"]), styles["fact_label"]),
                  Paragraph("<br/>".join(_report_text(line) for line in str(row["value"] or "").split("\n")), styles["fact_value"])]
                 for row in document.get("facts") or []]
    facts = Table(fact_rows, colWidths=[2.9 * cm, 9.6 * cm - 2.9 * cm - 20]) if fact_rows else Spacer(1, 1)
    if fact_rows:
        facts.setStyle(pdf_style.layout_table_style(*[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    club = document.get("club") or {}
    club_lines = [f"<b>{_report_text(club.get('name'))}</b>" if club.get("name") else "", *[_report_text(line) for line in club.get("address") or []],
                  f"ZVR {_report_text(club.get('zvr'))}" if club.get("zvr") else "", _report_text(club.get("email")), _report_text(club.get("phone")),
                  _report_text(club.get("web"))]
    club_cell = [Paragraph("VEREIN", styles["box_label"]), Paragraph("<br/>".join(line for line in club_lines if line) or "–", styles["club"])]
    boxes = Table([[[Paragraph("ECKDATEN", styles["box_label"]), facts], "", club_cell]], colWidths=[9.6 * cm, 0.4 * cm, width - 10.0 * cm])
    boxes.setStyle(pdf_style.layout_table_style(*[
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

    if document.get("club_reach"):
        # Reichweite des ganzen Vereins im Zeitraum (#3122) - Auskunft, kein Angebot.
        story.extend(_report_heading("Reichweite des Vereins", styles, "h1"))
        story.append(Paragraph(_report_text("Was der Verein im selben Zeitraum insgesamt erreicht hat."), styles["meta"]))
        story.append(Spacer(1, 4))
        story.extend(Paragraph(_report_text(line), styles["bullet"], bulletText="•") for line in document["club_reach"])

    if document.get("numbers"):
        story.extend(_report_heading("Der Verein in Zahlen", styles, "h1"))
        story.append(Spacer(1, 4))
        story.extend(_report_numbers(document["numbers"], styles, width))

    offer = document.get("offer")
    if not offer:
        # Nur Auskunft (#3122): ohne Betrag, Paket und Angebot.
        doc.build(story, onFirstPage=page, onLaterPages=page)
        return buf.getvalue()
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
    doc.build(story, onFirstPage=page, onLaterPages=page)
    return buf.getvalue()


# ---------------------------------------------------------------- Mediadaten-Blatt (#1956)

class _DryCanvas:
    """Schluckt jeden Aufruf - so misst das Blatt seine Höhe mit denselben Funktionen, mit denen es zeichnet."""

    def __getattr__(self, name):
        return self

    def __call__(self, *args, **kwargs):
        return self


def _md_spaced(c, text: str, x: float, y: float, font: str, size: float, tracking: float, *, align: str = "left") -> float:
    """Gesperrter Text (Versalien-Labels), ``tracking`` in pt je Zeichen."""
    width = stringWidth(text, font, size) + tracking * (len(text) - 1)
    if align == "right":
        x -= width
    c.saveState()
    t = c.beginText(x, y)
    t.setFont(font, size)
    t.setCharSpace(tracking)
    t.textOut(text)
    c.drawText(t)
    c.restoreState()
    return width


def _md_wrap(text: str, font: str, size: float, width: float) -> list[str]:
    lines, cur = [], ""
    for word in str(text or "").split():
        test = f"{cur} {word}".strip()
        if not cur or stringWidth(test, font, size) <= width:
            cur = test
        else:
            lines.append(cur)
            cur = word
    return lines + [cur] if cur else lines


def _md_fit(text: str, font: str, size: float, width: float) -> str:
    """Ein Text, der in eine Zelle muss: zu lang wird er mit „…“ gekürzt statt über den Rand zu laufen."""
    text = _normalize_pdf_text(text)
    if stringWidth(text, font, size) <= width:
        return text
    while text and stringWidth(text + "…", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "…"


class _MediadatenSheet(Flowable):
    """Das ganze Blatt als eine Fläche im Rahmen der Seite (Kopf und Fuß zeichnet ``_page_frame``). Passt nicht alles,
    fallen Blöcke weg: erst Erfolge, dann das Diagramm, dann Spiele über die erste Zeile hinaus, zuletzt Reichweite-Zeilen
    von unten. Die Seite wird nie abgeschnitten (``docs/entwicklung/mediadaten.md``)."""

    BOX_H = 26 * mm  # Hinweis und Kontakt stehen fest unten
    GAP = 6 * mm

    def __init__(self, sheet: dict):
        super().__init__()
        self.sheet = dict(sheet)
        self.width = self.height = 0
        self.dropped: list[str] = []

    def wrap(self, avail_width, avail_height):
        self.width, self.height = avail_width, avail_height
        self._fit()
        return avail_width, avail_height

    # -- Einpassen
    def _fit(self) -> None:
        sheet = self.sheet
        steps = [("honours", lambda s: s.update(honours=[])), ("chart", lambda s: s.update(years=[])),
                 ("games", lambda s: s.update(games_one_row=True))]
        while self._layout(_DryCanvas(), sheet) < self.BOX_H + self.GAP:
            if steps:
                name, apply = steps.pop(0)
                apply(sheet)
                self.dropped.append(name)
            elif sheet.get("games"):
                sheet["games"] = []
                self.dropped.append("games:all")
            elif sheet.get("reach"):
                sheet["reach"] = sheet["reach"][:-1]
                self.dropped.append("reach:row")
            else:
                break

    def draw(self):
        self._layout(self.canv, self.sheet)

    # -- Zeichnen (oder Messen): gibt die Unterkante des Inhalts zurück
    def _layout(self, c, s: dict) -> float:
        w = self.width
        y = self.height - 4 * mm
        c.setFillColor(CYAN_INK)
        _md_spaced(c, _normalize_pdf_text(s.get("kicker")).upper(), 0, y, FONT_BOLD, 8.5, 1.4)
        c.setFillColor(INK)
        c.setFont(FONT_BOLD, 19)
        c.drawString(0, y - 9 * mm, _md_fit(s.get("title"), FONT_BOLD, 19, w))
        c.setFillColor(INK_SOFT)
        c.setFont(FONT, 8.5)
        c.drawString(0, y - 14.5 * mm, _md_fit(s.get("meta"), FONT, 8.5, w))
        y -= 22 * mm
        intro = _md_wrap(_normalize_pdf_text(s.get("intro")), FONT, 10, w)[:3]
        for line in intro:
            c.setFillColor(INK)
            c.setFont(FONT, 10)
            c.drawString(0, y, line)
            y -= 14.5
        if intro:
            y -= 4 * mm
        y = self._kpis(c, s.get("kpis") or [], y, w)
        if s.get("reach"):
            c.setFillColor(INK)
            c.setFont(FONT_BOLD, 12.5)
            c.drawString(0, y, "Reichweite")
            c.setFillColor(INK_SOFT)
            c.setFont(FONT, 8)
            c.drawRightString(w, y, _normalize_pdf_text(f"Zeitraum {s.get('period')}"))
            y = self._reach(c, s["reach"], y - 4 * mm, w)
        bottom = self._columns(c, s, y, w)
        if not isinstance(c, _DryCanvas):
            self._footer_blocks(c, s, w)
        return bottom

    def _kpis(self, c, items: list[dict], y: float, w: float) -> float:
        if not items:
            return y
        gap = 4 * mm
        for start in range(0, len(items), 4):
            row = items[start:start + 4]
            n = max(3, len(row))
            tile = (w - gap * (n - 1)) / n
            for i, item in enumerate(row):
                x = i * (tile + gap)
                c.setStrokeColor(RULE)
                c.setLineWidth(0.6)
                c.rect(x, y - 25 * mm, tile, 25 * mm, fill=0, stroke=1)
                c.setFillColor(CYAN)
                c.rect(x, y - 0.8 * mm, tile, 0.8 * mm, fill=1, stroke=0)
                c.setFillColor(INK)
                c.setFont(FONT_BOLD, 22)
                c.drawString(x + 4 * mm, y - 12 * mm, item["value"])
                c.setFillColor(INK_SOFT)
                _md_spaced(c, _md_fit(item["label"].upper(), FONT_BOLD, 6.8, tile - 10 * mm), x + 4 * mm, y - 17.5 * mm, FONT_BOLD, 6.8, 0.6)
                c.setFillColor(INK_FAINT)
                c.setFont(FONT, 6.8)
                c.drawString(x + 4 * mm, y - 21.5 * mm, _md_fit(item["note"], FONT, 6.8, tile - 8 * mm))
            y -= 25 * mm + gap
        return y - 3 * mm

    def _reach(self, c, rows: list[dict], y: float, w: float) -> float:
        row_h = 6.6 * mm
        first, second = 48 * mm, w - 48 * mm - 34 * mm
        c.setFillColor(TINT)
        c.rect(0, y - row_h, w, row_h, fill=1, stroke=0)
        c.setFillColor(CYAN_INK)
        _md_spaced(c, "KANAL", 2 * mm, y - 4.4 * mm, FONT_BOLD, 7.5, 1.0)
        _md_spaced(c, "WAS GEZÄHLT WIRD", first + 2 * mm, y - 4.4 * mm, FONT_BOLD, 7.5, 1.0)
        _md_spaced(c, "WERT", w - 2 * mm, y - 4.4 * mm, FONT_BOLD, 7.5, 1.0, align="right")
        y -= row_h
        c.setStrokeColor(INK)
        c.setLineWidth(0.8)
        c.line(0, y, w, y)
        for index, row in enumerate(rows):
            if index % 2:
                c.setFillColor(TINT)
                c.rect(0, y - row_h, w, row_h, fill=1, stroke=0)
            c.setFillColor(INK)
            c.setFont(FONT_BOLD, 9)
            c.drawString(2 * mm, y - 4.4 * mm, _md_fit(row["channel"], FONT_BOLD, 9, first - 4 * mm))
            c.setFillColor(INK_SOFT)
            c.setFont(FONT, 8.5)
            what = f"{row['what']} · {row['when']}" if row.get("when") else row["what"]
            c.drawString(first + 2 * mm, y - 4.4 * mm, _md_fit(what, FONT, 8.5, second - 4 * mm))
            c.setFillColor(INK)
            c.setFont(FONT_BOLD, 9.5)
            c.drawRightString(w - 2 * mm, y - 4.5 * mm, row["value"])
            y -= row_h
            c.setStrokeColor(RULE)
            c.setLineWidth(0.4)
            c.line(0, y, w, y)
        return y - 8 * mm

    def _columns(self, c, s: dict, y: float, w: float) -> float:
        """Unten zwei Spalten: links das Diagramm, rechts Spiele und Erfolge. Ohne Diagramm rücken Spiele nach links."""
        col = (w - 10 * mm) / 2
        right = col + 10 * mm
        blocks = [name for name, present in (("chart", s.get("years")), ("games", s.get("games")), ("honours", s.get("honours"))) if present]
        if not blocks:
            return y
        place = {name: (0 if i == 0 else right) for i, name in enumerate(blocks)}
        if len(blocks) == 3:
            place["honours"] = right
        bottom, right_top = y, y
        for name in blocks:
            x = place[name]
            top = right_top if x == right else y
            c.setFillColor(CYAN_INK)
            if name == "chart":
                _md_spaced(c, "EVENTS UND TURNIERE JE JAHR", x, top, FONT_BOLD, 7.5, 1.2)
                end = self._bars(c, s["years"], x, top - 4 * mm, col)
            elif name == "games":
                _md_spaced(c, "GESPIELT WIRD", x, top, FONT_BOLD, 7.5, 1.2)
                end = self._chips(c, s["games"], x, top - 3.5 * mm, col, one_row=bool(s.get("games_one_row")))
            else:
                _md_spaced(c, "ERFOLGE", x, top, FONT_BOLD, 7.5, 1.2)
                end = top - 6 * mm
                for line in s["honours"]:
                    for part in _md_wrap(_normalize_pdf_text(line), FONT, 9, col):
                        c.setFillColor(INK)
                        c.setFont(FONT, 9)
                        c.drawString(x, end, part)
                        end -= 4.6 * mm
                    end -= 1 * mm
            if x == right:
                right_top = end - 7 * mm
            bottom = min(bottom, end)
        return bottom

    def _bars(self, c, years: list[dict], x: float, y: float, w: float, h: float = 28 * mm) -> float:
        top = max(row["count"] for row in years) or 1
        bar = w / len(years)
        c.setStrokeColor(RULE)
        c.setLineWidth(0.4)
        for k in range(4):
            c.line(x, y - h + k * h / 3, x + w, y - h + k * h / 3)
        for i, row in enumerate(years):
            height = (h - 6 * mm) * row["count"] / top
            cx = x + i * bar + bar / 2
            c.setFillColor(CYAN)
            c.rect(cx - bar * 0.22, y - h, bar * 0.44, height, fill=1, stroke=0)
            c.setFillColor(INK)
            c.setFont(FONT_BOLD, 9.5)
            c.drawCentredString(cx, y - h + height + 1.5 * mm, _md_int(row["count"]))
            c.setFont(FONT, 8)
            c.drawCentredString(cx, y - h - 4.5 * mm, row["label"])
            if row.get("onsite"):
                c.setFillColor(INK_FAINT)
                c.setFont(FONT, 6.3)
                c.drawCentredString(cx, y - h - 8 * mm, f"{row['onsite']} Teiln.")
        return y - h - 8 * mm

    def _chips(self, c, words: list[str], x: float, y: float, max_w: float, *, one_row: bool = False) -> float:
        cx, size, pad, gap, h = x, 8, 2.4 * mm, 2 * mm, 5.8 * mm
        for word in words:
            word = _md_fit(word, FONT, size, max_w - 2 * pad)
            w = stringWidth(word, FONT, size) + 2 * pad
            if cx + w > x + max_w:
                if one_row:
                    break
                cx, y = x, y - h - gap
            c.setStrokeColor(RULE)
            c.setLineWidth(0.6)
            c.roundRect(cx, y - h, w, h, 1.5 * mm, stroke=1, fill=0)
            c.setFillColor(INK)
            c.setFont(FONT, size)
            c.drawString(cx + pad, y - h + 2 * mm, word)
            cx += w + gap
        return y - h

    def _footer_blocks(self, c, s: dict, w: float) -> None:
        """Unten: links „So entstehen die Zahlen“, rechts der Kontakt (Funktion, nicht Name) und auf Wunsch ein QR-Code."""
        box_w = w - 76 * mm
        top = self.BOX_H
        lines = _md_wrap(_normalize_pdf_text(s.get("info")), FONT, 8, box_w - 10 * mm)
        h = 9 * mm + len(lines) * 4 * mm
        c.setFillColor(TINT)
        c.rect(0, top - h, box_w, h, fill=1, stroke=0)
        c.setFillColor(CYAN)
        c.rect(0, top - h, 1.2 * mm, h, fill=1, stroke=0)
        c.setFillColor(CYAN_INK)
        _md_spaced(c, "SO ENTSTEHEN DIE ZAHLEN", 5 * mm, top - 5.5 * mm, FONT_BOLD, 7.5, 1.1)
        ty = top - 10.5 * mm
        for line in lines:
            c.setFillColor(INK_SOFT)
            c.setFont(FONT, 8)
            c.drawString(5 * mm, ty, line)
            ty -= 4 * mm
        contact = s.get("contact") or {}
        x = w - 70 * mm
        text_w = 70 * mm - (25 * mm if contact.get("qr") else 0)
        c.setFillColor(CYAN_INK)
        _md_spaced(c, "KONTAKT", x, top - 5.5 * mm, FONT_BOLD, 7.5, 1.1)
        line_y = top - 11 * mm
        for line in _md_wrap(_normalize_pdf_text(contact.get("role") or "Vorstand"), FONT_BOLD, 9.5, text_w)[:2]:
            c.setFillColor(INK)
            c.setFont(FONT_BOLD, 9.5)
            c.drawString(x, line_y, _md_fit(line, FONT_BOLD, 9.5, text_w))
            line_y -= 4.5 * mm
        c.setFillColor(INK_SOFT)
        c.setFont(FONT, 8.5)
        for value in (contact.get("email"), contact.get("web")):
            if value:
                c.drawString(x, line_y, _md_fit(value, FONT, 8.5, text_w))
                line_y -= 4.5 * mm
        if contact.get("qr"):
            pdf_style.draw_qr_matrix(c, pdf_style.qr_matrix(contact["qr"]), w - 22 * mm, top - 24 * mm, 22 * mm, quiet=1 * mm)


def _md_int(value: int) -> str:
    return f"{int(value):,}".replace(",", ".")


def pdf_mediadaten(sheet: dict, pdf_branding: dict | None = None) -> bytes:
    """Mediadaten-Blatt für Sponsoren-Gespräche (#1956): eine Seite A4 im gemeinsamen Stil, nur Auskunft - ohne Pakete, Preise
    und Sponsorenband. ``sheet`` kommt aus ``services/mediadaten.document``."""
    buf = io.BytesIO()
    doc = _doc(buf, f"Mediadaten - {sheet.get('title')}", branding=pdf_branding or {}, doc_type="Mediadaten")
    club_line = _normalize_pdf_text(sheet.get("club_line"))
    stand_line = _normalize_pdf_text(f"Mediadaten · Stand {sheet.get('stand')} · nur Summen, keine Personen")

    def page(canvas, template):
        # Kopf und Fuß wie beim Sponsorbericht (PDF-Stil 2): links die Vereinszeile, Mitte der Stand, ohne Band.
        _page_frame(canvas, template, stand_line, sponsors=False, left=club_line)

    doc.build([_MediadatenSheet(sheet)], onFirstPage=page, onLaterPages=page)
    return buf.getvalue()


# ---------------------------------------------------------------- Vereinsjahr (#1959)
class _YearTiles(Flowable):
    """Eine Reihe Kacheln wie im Mediadaten-Blatt: große Zahl, Bezeichnung, kleine Anmerkung. Höchstens vier je Reihe."""

    TILE_H = 24 * mm
    GAP = 4 * mm

    def __init__(self, tiles: list[dict]):
        super().__init__()
        self.tiles = list(tiles)
        self.width = 0

    def wrap(self, avail_width, avail_height):
        self.width = avail_width
        rows = max(1, math.ceil(len(self.tiles) / 4))
        self.height = rows * self.TILE_H + (rows - 1) * self.GAP
        return avail_width, self.height

    def draw(self):
        c, w = self.canv, self.width
        top = self.height
        for start in range(0, len(self.tiles), 4):
            row = self.tiles[start:start + 4]
            n = max(3, len(row))
            tile = (w - self.GAP * (n - 1)) / n
            for i, item in enumerate(row):
                x = i * (tile + self.GAP)
                c.setStrokeColor(RULE)
                c.setLineWidth(0.6)
                c.rect(x, top - self.TILE_H, tile, self.TILE_H, fill=0, stroke=1)
                c.setFillColor(CYAN)
                c.rect(x, top - 0.8 * mm, tile, 0.8 * mm, fill=1, stroke=0)
                c.setFillColor(INK)
                c.setFont(FONT_BOLD, 22)
                c.drawString(x + 4 * mm, top - 11.5 * mm, _md_fit(item["text"], FONT_BOLD, 22, tile - 8 * mm))
                c.setFillColor(INK_SOFT)
                label, room = item["label"].upper(), tile - 8 * mm
                # Lange Bezeichnungen („Turnier-Anmeldungen“ bei vier Kacheln) erst enger sperren, dann kleiner - gekürzt nur als Notnagel.
                size, tracking = 6.8, 0.6
                while size > 5.6 and stringWidth(label, FONT_BOLD, size) + tracking * (len(label) - 1) > room:
                    tracking, size = (0.2, size) if tracking > 0.2 else (tracking, size - 0.2)
                _md_spaced(c, _md_fit(label, FONT_BOLD, size, room - tracking * len(label)), x + 4 * mm, top - 17 * mm, FONT_BOLD, size, tracking)
                if item.get("note"):
                    c.setFillColor(INK_FAINT)
                    c.setFont(FONT, 6.8)
                    c.drawString(x + 4 * mm, top - 21 * mm, _md_fit(item["note"], FONT, 6.8, tile - 8 * mm))
            top -= self.TILE_H + self.GAP


def _year_section(section: dict, styles, width: float) -> list:
    """Ein Abschnitt: Überschrift, Kacheln, darunter die Liste (größte Events, Bestzeiten, Alben) oder die Partner."""
    head = [Paragraph(escape(_normalize_pdf_text(section["title"])), styles["TLSSection"])]
    if section.get("lead"):
        head.append(Paragraph(escape(_normalize_pdf_text(section["lead"])), styles["TLSBody"]))
        head.append(Spacer(1, 4))
    if section.get("tiles"):
        head.append(_YearTiles(section["tiles"]))
    parts = [KeepTogether(head)]
    rows = section.get("rows") or []
    if rows:
        data = [[_normalize_pdf_text(section.get("rows_title") or ""), "", ""]]
        for row in rows:
            data.append([_md_fit(row["label"], FONT, 9, width * 0.55), _normalize_pdf_text(row.get("note")), _normalize_pdf_text(row["text"])])
        table = Table(data, colWidths=[width * 0.58, width * 0.18, width * 0.24], repeatRows=1, hAlign="LEFT")
        table.setStyle(pdf_style.table_style(("ALIGN", (2, 0), (2, -1), "RIGHT")))
        parts += [Spacer(1, 6), table]
    names = section.get("names") or []
    if names:
        parts += [Spacer(1, 6), Paragraph(escape(_normalize_pdf_text("Danke an " + ", ".join(names) + ".")), styles["TLSBody"])]
    parts.append(Spacer(1, 6))
    return parts


def pdf_club_year(doc_data: dict, pdf_branding: dict | None = None, *, doc_type: str = "Vereinsjahr") -> bytes:
    """Das Vereinsjahr in Zahlen (#1959) für die Generalversammlung: A4 hoch im gemeinsamen Stil, ein Abschnitt nach dem
    anderen, leere Abschnitte fehlen schon im Dokument. ``doc_data`` kommt aus ``services/club_year.document`` - dieselben
    Abschnitte zeigen Beamer-Ansicht und öffentliche Seite. Der Jahresbericht des Vorstands (#1694) nutzt denselben Aufbau
    (``doc_type="Jahresbericht"``)."""
    buf = io.BytesIO()
    doc = _doc(buf, doc_data.get("title") or doc_type, branding=pdf_branding or {}, doc_type=doc_type)
    styles = _base_styles()
    # Der Rahmen der Seite hat links und rechts 6 pt Innenabstand - so breit wie die Kacheln, nicht wie die Seite.
    width = pdf_style.content_width(doc)
    story = [Paragraph(escape(_normalize_pdf_text(doc_data.get("kicker")).upper()), styles["TLSSubtitle"]),
             Paragraph(escape(_normalize_pdf_text(doc_data.get("title"))), styles["TLSTitle"]),
             Paragraph(escape(_normalize_pdf_text(doc_data.get("meta"))), styles["TLSFoot"]), Spacer(1, 8)]
    for part in str(doc_data.get("intro") or "").split("\n"):
        if part.strip():
            story += [Paragraph(escape(_normalize_pdf_text(part)), styles["TLSBody"]), Spacer(1, 4)]
    sections = doc_data.get("sections") or []
    for section in sections:
        story += _year_section(section, styles, width)
    if not sections:
        story.append(Paragraph("Für dieses Jahr gibt es noch keine Zahlen.", styles["TLSBody"]))
    story += [Spacer(1, 8), Paragraph(escape(_normalize_pdf_text(doc_data.get("info"))), styles["TLSFoot"])]
    footer = _normalize_pdf_text(f"{doc_data.get('title')} · Stand {doc_data.get('stand')} · nur Summen, keine Personen")

    def page(canvas, template):
        # Kopf und Fuß im PDF-Stil 2 ohne Sponsorenband; „Seite x von y“ schreibt ``pdf_style.PagedCanvas``.
        _page_frame(canvas, template, footer, sponsors=False)

    doc.build(story, onFirstPage=page, onLaterPages=page)
    return buf.getvalue()
