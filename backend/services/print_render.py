"""Bildschirm-Fassungen der Druck-PDFs (#2781): PNG-Vorschau, Bildschirm-PDF und QR-Prüfung durch Dekodieren.

Das Druck-PDF bleibt die Quelle: Es wird mit PDFium (``pypdfium2``, Apache-2.0/BSD-3) gerastert, auf das Endformat
beschnitten (ohne die 3 mm Beschnitt) und als RGB-Bild ausgegeben. Daraus entstehen

- die **Vorschau** im Admin (PNG, eine Seite),
- die **Bildschirm-PDF** für Mail und Social (RGB, Endformat, klein genug zum Anhängen),
- die **QR-Prüfung**: OpenCV (liegt für die Bildprüfung ohnehin im Backend) liest die Codes aus dem gerasterten Blatt.
  Ein Code, der sich nicht lesen lässt oder woanders hinführt, landet als Warnung in der Prüfung.

PDFium ist nicht threadsicher; die Routen rufen hier im Event-Loop auf, wie beim Bau der PDFs selbst.
"""

from __future__ import annotations

import io

import cv2
import numpy as np
import pypdfium2 as pdfium
from PIL import Image
from reportlab.lib.units import mm
from services.print_kit import BLEED_MM

PREVIEW_WIDTH = (
    1200  # Bildpunkte der Vorschau - scharf auf großen Bildschirmen, schnell geladen
)
SCREEN_DPI = 150  # Bildschirm-PDF: gut lesbar am Handy, eine A6-Doppelseite bleibt bei wenigen hundert KB
SCREEN_MAX_SIDE = 2000  # Plakate am Bildschirm: mehr Bildpunkte zeigt kein Handy, die Datei bleibt anhängbar
QR_DPI = 200  # Rasterung für das Dekodieren: QR-Module ab etwa 0,4 mm sind dann mehrere Bildpunkte breit
QR_MAX_SIDE = 3600  # Obergrenze je Seite, damit ein A2-Plakat nicht 4700 Bildpunkte hoch gerastert wird
_BLEED_PT = BLEED_MM * mm


def page_count(pdf: bytes) -> int:
    doc = pdfium.PdfDocument(pdf)
    try:
        return len(doc)
    finally:
        doc.close()


def _render(
    doc: pdfium.PdfDocument,
    index: int,
    *,
    dpi: float | None = None,
    width: int | None = None,
    max_side: int | None = None,
) -> Image.Image:
    """Eine Seite im Endformat (Beschnitt weg) als RGB-Bild."""
    page = doc[index]
    try:
        trim_w = page.get_width() - 2 * _BLEED_PT
        trim_h = page.get_height() - 2 * _BLEED_PT
        scale = width / trim_w if width else (dpi or 72) / 72
        if max_side:
            scale = min(scale, max_side / max(trim_w, trim_h))
        bitmap = page.render(scale=scale, crop=(_BLEED_PT,) * 4)
        try:
            return bitmap.to_pil().convert("RGB")
        finally:
            bitmap.close()
    finally:
        page.close()


def preview_png(pdf: bytes, page: int = 1, width: int = PREVIEW_WIDTH) -> bytes:
    """Seite ``page`` (ab 1) als PNG im Endformat. ``IndexError``, wenn es die Seite nicht gibt."""
    doc = pdfium.PdfDocument(pdf)
    try:
        if not 1 <= page <= len(doc):
            raise IndexError(page)
        image = _render(doc, page - 1, width=width)
    finally:
        doc.close()
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    return out.getvalue()


def screen_pdf(pdf: bytes, title: str, dpi: int = SCREEN_DPI) -> bytes:
    """Die Bildschirm-Fassung: jede Seite im Endformat als RGB-Bild (JPEG) in einem PDF, ohne Beschnitt und Druckboxen.

    Die Seite behält ihr Endformat in mm; große Formate bekommen dafür weniger Bildpunkte je Zoll.
    """
    doc = pdfium.PdfDocument(pdf)
    try:
        trim_w_in = (doc[0].get_width() - 2 * _BLEED_PT) / 72
        images = [
            _render(doc, index, dpi=dpi, max_side=SCREEN_MAX_SIDE)
            for index in range(len(doc))
        ]
    finally:
        doc.close()
    out = io.BytesIO()
    resolution = images[0].width / trim_w_in
    images[0].save(
        out,
        "PDF",
        save_all=True,
        append_images=images[1:],
        resolution=resolution,
        quality=85,
        title=title,
        author="THE LION SQUAD - eSPORTS",
    )
    return out.getvalue()


def decode_qr(pdf: bytes, pages: list[int] | None = None) -> list[str]:
    """Die Inhalte aller lesbaren QR-Codes auf den Seiten ``pages`` (ab 1; ohne Angabe: alle)."""
    doc = pdfium.PdfDocument(pdf)
    found: list[str] = []
    try:
        for number in pages or range(1, len(doc) + 1):
            if not 1 <= number <= len(doc):
                continue
            image = _render(doc, number - 1, dpi=QR_DPI, max_side=QR_MAX_SIDE)
            found.extend(
                _read_codes(cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2GRAY))
            )
    finally:
        doc.close()
    return found


def _read_codes(gray) -> list[str]:
    """QR-Codes in einem Graubild. Der ArUco-Detektor findet die Codes auf den Blättern zuverlässig; der klassische
    Mehrfach-Detektor übersieht sie auf manchen Plakaten. Der klassische Einzel-Detektor ist der Rückfall.
    """
    ok, texts, _points, _ = cv2.QRCodeDetectorAruco().detectAndDecodeMulti(gray)
    codes = [text for text in texts if text] if ok else []
    if not codes:
        text = cv2.QRCodeDetector().detectAndDecode(gray)[0]
        codes = [text] if text else []
    return codes


def check_qr(
    pdf: bytes, url: str, label: str, pages: list[int] | None = None
) -> str | None:
    """Warnung, wenn auf dem Blatt kein QR-Code zu ``url`` lesbar ist - sonst ``None``."""
    texts = decode_qr(pdf, pages)
    if url in texts:
        return None
    if texts:
        return f"{label}: Der QR-Code führt nicht zu {url}."
    return f"{label}: Der QR-Code ließ sich in der Prüfung nicht lesen – bitte vor dem Druck mit dem Handy testen."
