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

Einstellbar an einer Stelle (Verwaltung → Discord → Gestaltung → Vereinsstil, ``load_style``/``save_style``):
Akzentfarbe, Fußzeile (muss den Vereinsnamen enthalten) und das Bild rechts/in der Fußzeile. Die eingestellte
Akzentfarbe ersetzt überall den Standard-Akzent; Statusfarben und bewusst andere Farben bleiben.
"""
from __future__ import annotations

import copy
import logging
import re
from urllib.parse import urlparse

from models import now_utc
from services.brand_colors import BRAND_HEX, BRAND_INT, LEGACY_BRAND_HEX, is_legacy_brand
from services.club_name import CLUB_NAME

logger = logging.getLogger(__name__)

ACCENT = BRAND_INT
FOOTER_TEXT = CLUB_NAME
FOOTER_SEPARATOR = " · "
LOGO_PATH = "/assets/brand/tls-favicon.png"
FOOTER_LIMIT = 2048
SETTINGS_ID = "discord_design"   # dasselbe Dokument wie die Vorlagen der Gestaltung
FOOTER_MAX = 200
IMAGE_MAX = 500
HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
DEFAULT_STYLE = {"accent": BRAND_HEX, "footer": FOOTER_TEXT, "image": ""}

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


def footer_text(text: str | None, name: str = FOOTER_TEXT) -> str:
    """Fußzeile mit dem Vereinsnamen (bzw. der eingestellten Fußzeile) vorne; steht sie schon drin, bleibt der Text."""
    name = str(name or "").strip() or FOOTER_TEXT
    current = str(text or "").strip()
    if not current:
        return name[:FOOTER_LIMIT]
    if name in current:
        return current[:FOOTER_LIMIT]
    if CLUB_NAME in current:   # der bloße Vereinsname wird zur eingestellten Fußzeile - nicht doppelt
        return current.replace(CLUB_NAME, name, 1)[:FOOTER_LIMIT]
    return f"{name}{FOOTER_SEPARATOR}{current}"[:FOOTER_LIMIT]


def clean_style(body) -> tuple[dict, list[str]]:
    """Der Vereinsstil aus der Verwaltung: (bereinigter Stil, Fehler in Worten) - leere Felder heißen Standard."""
    body = body if isinstance(body, dict) else {}
    errors: list[str] = []
    accent = str(body.get("accent") or "").strip() or DEFAULT_STYLE["accent"]
    if not HEX_COLOR.match(accent):
        errors.append("Die Akzentfarbe braucht die Form #RRGGBB.")
    elif is_legacy_brand(accent):
        errors.append(f"Das alte Cyan {LEGACY_BRAND_HEX} ist abgelöst – nimm {BRAND_HEX}.")
    footer = " ".join(str(body.get("footer") or "").split()) or DEFAULT_STYLE["footer"]
    if len(footer) > FOOTER_MAX:
        errors.append(f"Die Fußzeile darf höchstens {FOOTER_MAX} Zeichen haben.")
    if CLUB_NAME not in footer:
        errors.append(f"Die Fußzeile muss den Vereinsnamen exakt enthalten: „{CLUB_NAME}“.")
    errors += [f"Fußzeile: {problem}" for problem in wording_problems(footer)]
    image = str(body.get("image") or "").strip()
    if image and (len(image) > IMAGE_MAX or " " in image
                  or not ((image.startswith("https://") and urlparse(image).netloc) or (image.startswith("/") and not image.startswith("//")))):
        errors.append("Das Bild braucht eine https-Adresse oder einen Pfad der Website (/…).")
    return {"accent": accent.upper(), "footer": footer, "image": image}, errors


def stored_style(doc: dict | None) -> dict:
    """Der gespeicherte Stil - was fehlt oder nicht (mehr) passt, ist Standard."""
    stored = (doc or {}).get("style")
    style, errors = clean_style(stored if isinstance(stored, dict) else {})
    if errors:
        return dict(DEFAULT_STYLE)
    return style


def resolved_style(style: dict | None, base_url: str | None) -> dict:
    """Für ``apply_style``: Farbe als Zahl, Fußzeile, Bild als volle Adresse (ohne eigenes Bild: der Löwe)."""
    style = style or DEFAULT_STYLE
    base = (base_url or "").rstrip("/")
    image = str(style.get("image") or "")
    if image.startswith("/"):
        image = f"{base}{image}" if base.startswith(("http://", "https://")) else ""
    return {"accent": int(str(style.get("accent") or DEFAULT_STYLE["accent"])[1:], 16),
            "footer": str(style.get("footer") or FOOTER_TEXT), "image": image or logo_url(base_url)}


async def load_style(db) -> dict:
    return stored_style(await db.settings.find_one({"id": SETTINGS_ID}, {"_id": 0, "style": 1}))


async def save_style(db, style: dict, actor_id: str | None) -> None:
    await db.settings.update_one({"id": SETTINGS_ID}, {"$set": {"style": style, "style_changed": {"at": now_utc().isoformat(), "by": actor_id}},
                                                       "$setOnInsert": {"id": SETTINGS_ID}}, upsert=True)


async def reset_style(db) -> None:
    await db.settings.update_one({"id": SETTINGS_ID}, {"$unset": {"style": "", "style_changed": ""}})


def apply_style(embed: dict | None, logo: str | None = None, *, now=None, style: dict | None = None) -> dict | None:
    """Das Embed im Vereinsstil - eine Kopie, das Original bleibt unverändert. ``style`` aus ``resolved_style``
    (eingestellte Akzentfarbe, Fußzeile, Bild); ohne gilt der Standard mit ``logo``. ``compact`` im Embed (#2254,
    Moderations-Protokoll): ohne Vorschaubild, damit 500 Meldungen im Monat schmal bleiben."""
    if not isinstance(embed, dict):
        return embed
    accent = style["accent"] if style else ACCENT
    footer_name = style["footer"] if style else FOOTER_TEXT
    logo = (style or {}).get("image") or logo
    out = copy.deepcopy(embed)
    compact = bool(out.pop("compact", False))
    color = out.get("color")
    if color is None or color == "" or is_legacy_brand(color) or color == ACCENT:
        out["color"] = accent
    footer = out.get("footer") if isinstance(out.get("footer"), dict) else {}
    footer = {**footer, "text": footer_text(footer.get("text"), footer_name)}
    if logo and not footer.get("icon_url"):
        footer["icon_url"] = logo
    out["footer"] = footer
    thumbnail = out.get("thumbnail") if isinstance(out.get("thumbnail"), dict) else {}
    if logo and not thumbnail.get("url") and not compact:
        out["thumbnail"] = {"url": logo}
    if not out.get("timestamp"):
        out["timestamp"] = (now or now_utc()).isoformat()
    return out


async def house_style(embed: dict | None) -> dict | None:
    """``apply_style`` mit dem eingestellten Vereinsstil und der öffentlichen Adresse der Website."""
    if not isinstance(embed, dict):
        return embed
    from database import get_db
    from services.discord_links import _public_base_url

    from pymongo.errors import PyMongoError

    base = await _public_base_url()
    try:
        style = await load_style(get_db())
    except PyMongoError:   # ohne Datenbank geht die Nachricht trotzdem raus - im Standardstil
        logger.warning("Discord-Vereinsstil nicht lesbar - Standardstil")
        style = None
    return apply_style(embed, style=resolved_style(style, base))
