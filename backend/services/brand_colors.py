"""Vereinsfarbe an einer Stelle (#2729): Türkis/Blau #23AAE1 wie im Logo.

Website (``--tls-brand-rgb`` in frontend/src/styles/system.css), App (mobile/src/theme.ts), Mails, PDFs, Bilder und
Discord nehmen denselben Wert. Bis Dezember 2026 stand überall #29B6E8 - der alte Standard. Wer ihn noch in einer
Einstellung gespeichert hat (Branding „Akzentfarbe“, Discord-Vorlagen, Namensfarben im Shop), bekommt beim Lesen die
neue Farbe: ``brand_or_default`` bzw. ``is_legacy_brand``. Eine bewusst andere Farbe bleibt, wie sie ist.
Der Wächter tests/test_brand_color_guard_unit.py hält den alten Wert aus dem übrigen Code fern.
"""
from __future__ import annotations

BRAND_HEX = "#23AAE1"
BRAND_RGB = (35, 170, 225)
BRAND_INT = 0x23AAE1

# Der alte Standard - nur zum Erkennen gespeicherter Werte, nie zum Anzeigen.
LEGACY_BRAND_HEX = "#29B6E8"
LEGACY_BRAND_INT = 0x29B6E8


def is_legacy_brand(value) -> bool:
    """True, wenn ``value`` genau der alte Standard ist (#29B6E8, 29b6e8 oder als Zahl)."""
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return value == LEGACY_BRAND_INT
    text = str(value or "").strip().lstrip("#").upper()
    return text == LEGACY_BRAND_HEX[1:]


def brand_or_default(value, default: str | None = BRAND_HEX) -> str | None:
    """Gespeicherte Farbe zum Anzeigen: leer → ``default``, der alte Standard → die Vereinsfarbe, sonst ``value``.

    Mit ``default=None`` bleibt „keine Farbe“ erhalten (Liga-Akzent, Gruppen-Akzent, Material-Farbe)."""
    if not value:
        return default
    return BRAND_HEX if is_legacy_brand(value) else value
