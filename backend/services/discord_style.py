"""Vereinsstil der Discord-Nachrichten an einer Stelle (#2785).

Jede Nachricht des Bots - Meldungen, Threads, Brackets, Direktnachrichten, Antworten auf Befehle - bekommt beim Senden
denselben Rahmen wie die Embed-Vorlagen der Markenlinie:

- Akzentfarbe #23AAE1 (``ACCENT``), wo keine Farbe gesetzt ist oder noch der alte Standard steht,
- der offizielle Löwe als kleines Bild rechts, wo keines gesetzt ist,
- die Fußzeile mit dem Vereinsnamen „THE LION SQUAD - eSPORTS“ und dem Löwen als Symbol - steht schon ein Text da,
  kommt der Name davor („THE LION SQUAD - eSPORTS · Stand: …“),
- ein Zeitstempel, wo keiner gesetzt ist.

Was eine Vorlage oder eine Meldung selbst setzt, bleibt (eigenes Bild rechts, eigene Farbe). Statusfarben (``STATUS``)
nur dort, wo die Farbe etwas bedeutet: Live, beendet, Erfolg/offen, Fehler, Sieg. Alles andere trägt den Akzent.
``apply_style`` ist idempotent - zweimal angewendet ändert nichts mehr.
"""
from __future__ import annotations

import copy

from models import now_utc
from services.brand_colors import BRAND_INT, is_legacy_brand
from services.club_name import CLUB_NAME

ACCENT = BRAND_INT
FOOTER_TEXT = CLUB_NAME
FOOTER_SEPARATOR = " · "
LOGO_PATH = "/assets/brand/tls-favicon.png"
FOOTER_LIMIT = 2048

# Statusfarben - nur, wo die Farbe etwas sagt.
STATUS = {
    "live": 0x9146FF,      # Twitch-Lila: jemand ist gerade live
    "ended": 0x4E5058,     # Grau: vorbei
    "success": 0x00FF88,   # Grün: geschafft, offen zum Mitmachen
    "error": 0xFF3B30,     # Rot: Fehler, Betriebsmeldung
    "gold": 0xFFD700,      # Gold: Sieg, Ergebnis, Preis
}


def logo_url(base_url: str | None) -> str | None:
    """Der Löwe unter der öffentlichen Adresse der Website - ohne Adresse kein Bild (Discord lädt nur volle Adressen)."""
    base = (base_url or "").rstrip("/")
    return f"{base}{LOGO_PATH}" if base.startswith(("http://", "https://")) else None


def footer_text(text: str | None) -> str:
    """Fußzeile mit dem Vereinsnamen vorne; steht er schon drin, bleibt der Text."""
    current = str(text or "").strip()
    if not current:
        return FOOTER_TEXT
    if FOOTER_TEXT in current:
        return current[:FOOTER_LIMIT]
    return f"{FOOTER_TEXT}{FOOTER_SEPARATOR}{current}"[:FOOTER_LIMIT]


def apply_style(embed: dict | None, logo: str | None = None, *, now=None) -> dict | None:
    """Das Embed im Vereinsstil - eine Kopie, das Original bleibt unverändert."""
    if not isinstance(embed, dict):
        return embed
    out = copy.deepcopy(embed)
    color = out.get("color")
    if color is None or color == "" or is_legacy_brand(color):
        out["color"] = ACCENT
    footer = out.get("footer") if isinstance(out.get("footer"), dict) else {}
    footer = {**footer, "text": footer_text(footer.get("text"))}
    if logo and not footer.get("icon_url"):
        footer["icon_url"] = logo
    out["footer"] = footer
    thumbnail = out.get("thumbnail") if isinstance(out.get("thumbnail"), dict) else {}
    if logo and not thumbnail.get("url"):
        out["thumbnail"] = {"url": logo}
    if not out.get("timestamp"):
        out["timestamp"] = (now or now_utc()).isoformat()
    return out


async def house_style(embed: dict | None) -> dict | None:
    """``apply_style`` mit dem Löwen unter der öffentlichen Adresse der Website."""
    if not isinstance(embed, dict):
        return embed
    from services.discord_links import _public_base_url

    return apply_style(embed, logo_url(await _public_base_url()))
