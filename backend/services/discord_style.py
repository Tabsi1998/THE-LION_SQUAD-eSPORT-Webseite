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

Text-Regeln der Markenlinie (``wording_problems``): per Du, „Komm in die Community“, nie „Rudel“ als Einladung, nie
„Verein mit Jugendlichen“, „Fast Lap Challenge“ statt „Fast Lap“; die Link-Sammlung ist ``LINKTREE_URL``. Die
Vorlagen der Verwaltung lassen sich mit einem Verstoß nicht speichern.
"""
from __future__ import annotations

import copy
import re

from models import now_utc
from services.brand_colors import BRAND_INT, is_legacy_brand
from services.club_name import CLUB_NAME

ACCENT = BRAND_INT
FOOTER_TEXT = CLUB_NAME
FOOTER_SEPARATOR = " · "
LOGO_PATH = "/assets/brand/tls-favicon.png"
FOOTER_LIMIT = 2048

FAST_LAP = "Fast Lap Challenge"
LINKTREE_URL = "https://linktr.ee/TheLionSquadeSports"
INVITE = "Komm in die Community"

# Text-Regeln: (Muster, was stattdessen). Groß/klein egal.
WORDING_RULES = (
    (re.compile(r"\brudel", re.IGNORECASE), "„Rudel“ nicht verwenden – lade mit „Komm in die Community“ ein."),
    (re.compile(r"verein\s+mit\s+jugendlichen", re.IGNORECASE), "„Verein mit Jugendlichen“ nicht verwenden."),
    (re.compile(r"\bfast\s+lap\b(?!\s+challenge)(?!s)", re.IGNORECASE), "„Fast Lap Challenge“ statt „Fast Lap“."),
)

# Statusfarben - nur, wo die Farbe etwas sagt.
STATUS = {
    "live": 0x9146FF,      # Twitch-Lila: jemand ist gerade live
    "ended": 0x4E5058,     # Grau: vorbei
    "success": 0x00FF88,   # Grün: geschafft, offen zum Mitmachen
    "error": 0xFF3B30,     # Rot: Fehler, Betriebsmeldung
    "gold": 0xFFD700,      # Gold: Sieg, Ergebnis, Preis
}


def wording_problems(text: str | None) -> list[str]:
    """Verstöße gegen die Text-Regeln in Worten - leer heißt: passt."""
    value = str(text or "")
    return [message for pattern, message in WORDING_RULES if pattern.search(value)]


def brand_wording(text: str | None) -> str:
    """Werte von der Website (z. B. die Erfolgsgruppe „Fast Lap“) in der Sprache der Markenlinie für Discord."""
    return WORDING_RULES[2][0].sub(FAST_LAP, str(text or ""))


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
