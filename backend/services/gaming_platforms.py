"""Spielplattformen (#1282): dieselbe Liste wie ``PLATFORMS`` im Web (``frontend/src/lib/platforms.js``), die auch das Profil nutzt.

Ein Turnier speichert die Plattform als Namen aus der Liste („PC“, „PlayStation 5“, „Switch 2“ …) oder als freien Text
unter „Andere“. Ältere Turniere tragen frei getippte Schreibweisen („Swich 2“, „Nintendo Switch“). Eine Migration gibt es
dafür nicht: ``platform_label`` bildet bekannte Schreibweisen beim Lesen und beim Speichern auf den Namen aus der Liste
ab - an genau dieser einen Stelle. Unbekannter Text bleibt, wie er ist (nur Leerraum bereinigt).

Mehrere Plattformen (Crossplay, #2679): Turniere und Fast Laps speichern zusätzlich ``platforms`` - die Namen aus der
Liste in deren Reihenfolge, dahinter Freitext unter „Andere“. ``platform`` (Text) bleibt für die App und ältere Stellen und
wird aus der Liste gebildet („PC · PlayStation 5 · Xbox Series“). Alte Texte wie „PC / PS5 / Xbox“ zerlegt
``platform_list`` beim Lesen - ebenfalls ohne Migration.

Der Wächter ``tests/test_gaming_platforms_unit.py`` hält die Liste (und die Kurznamen) gleich mit der im Web.
"""

from __future__ import annotations

import re

# (Wert im Profil, Name) - Reihenfolge und Namen wie ``PLATFORMS`` im Web.
PLATFORMS: tuple[tuple[str, str], ...] = (
    ("PC", "PC"),
    ("PS5", "PlayStation 5"),
    ("PS4", "PlayStation 4"),
    ("Xbox", "Xbox Series"),
    ("Xbox_One", "Xbox One"),
    ("Switch2", "Switch 2"),
    ("Switch", "Switch"),
    ("Mobile", "Mobile"),
    ("Steam_Deck", "Steam Deck"),
    ("VR", "VR"),
)
LABELS: tuple[str, ...] = tuple(label for _value, label in PLATFORMS)
# Freitext unter „Andere“: so viel, wie ein Name braucht - gespeicherte längere Altwerte bleiben lesbar.
MAX_LENGTH = 60

# Weitere Schreibweisen je Name, als Schlüssel ohne Leer- und Sonderzeichen in Kleinbuchstaben (siehe ``_key``).
# Ein vorangestelltes „Nintendo“ oder „Sony“ fällt vorher weg („Nintendo Switch 2“ → „switch2“).
_ALIASES: dict[str, tuple[str, ...]] = {
    "PC": ("windows", "windowspc", "pcwindows", "computer"),
    "PlayStation 5": ("playstation5", "ps5"),
    "PlayStation 4": ("playstation4", "ps4"),
    "Xbox Series": ("xbox", "xboxseries", "xboxseriesx", "xboxseriess", "xboxseriesxs", "xboxseriessx", "xsx"),
    "Xbox One": ("xboxone", "xbox1"),
    "Switch 2": ("switch2", "swich2", "switsch2", "switchii", "ns2", "nsw2"),
    "Switch": ("switch", "swich", "switsch", "nsw"),
    "Mobile": ("handy", "smartphone", "mobil", "ios", "android", "iosandroid", "androidios"),
    "Steam Deck": ("steamdeck",),
    "VR": ("virtualreality",),
}
_PREFIXES = ("nintendo", "sony")


def _key(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.casefold())


def _build_index() -> dict[str, str]:
    index: dict[str, str] = {}
    for value, label in PLATFORMS:
        index[_key(value)] = label
        index[_key(label)] = label
    for label, keys in _ALIASES.items():
        for key in keys:
            index[key] = label
    return index


_INDEX = _build_index()


def known_label(value) -> str | None:
    """Der Name aus der Liste für eine bekannte Schreibweise - sonst ``None``."""
    key = _key(str(value or ""))
    if not key:
        return None
    if key in _INDEX:
        return _INDEX[key]
    for prefix in _PREFIXES:
        if key.startswith(prefix) and key[len(prefix):] in _INDEX:
            return _INDEX[key[len(prefix):]]
    return None


def platform_label(value) -> str | None:
    """Was angezeigt und gespeichert wird: der Name aus der Liste, sonst der Text selbst; leer wird ``None``."""
    text = " ".join(str(value or "").split())
    if not text:
        return None
    return known_label(text) or text


# Kurznamen, wenn mehrere Plattformen in einer Zeile stehen („PC · PS5 · Xbox Series“) - wie ``PLATFORM_SHORT`` im Web.
SHORT: dict[str, str] = {"PlayStation 5": "PS5", "PlayStation 4": "PS4"}
# Alle Namen der Liste und ein Freitext unter „Andere“ - mehr Einträge kann die Auswahl nicht erzeugen.
MAX_PLATFORMS = len(PLATFORMS) + 1
# Trennzeichen in alten Texten („PC / PS5 / Xbox“, „PS4, PS5“, „PC + Konsole“, „PS4 und PS5“).
_SEPARATORS = re.compile(r"\s*(?:[/,;|+&·•]|\bund\b|\band\b)\s*", re.IGNORECASE)


def clean_platforms(values) -> list[str]:
    """Eine gewählte Liste: jeder Eintrag wie ``platform_label``, Namen aus der Liste in deren Reihenfolge, Freitext danach
    (in der gewählten Reihenfolge); Leeres und Doppeltes fällt weg."""
    known: set[str] = set()
    other: list[str] = []
    for value in values or []:
        label = platform_label(value)
        if not label:
            continue
        if label in LABELS:
            known.add(label)
        elif label.casefold() not in {item.casefold() for item in other}:
            other.append(label)
    return [label for label in LABELS if label in known] + other


def platform_list(value) -> list[str]:
    """Die Plattformen aus einem gespeicherten Text. Ein bekannter Name bleibt einer („Xbox Series X|S“); sonst wird an
    Trennzeichen zerlegt, aber nur, wenn mindestens ein Teil ein bekannter Name ist - „Arcade / Flipper“ bleibt ganz."""
    text = platform_label(value)
    if not text:
        return []
    if text in LABELS:
        return [text]
    parts = [part for part in _SEPARATORS.split(text) if part and part.strip()]
    if len(parts) < 2 or not any(known_label(part) for part in parts):
        return [text]
    return clean_platforms(parts)


def platform_text(platforms) -> str | None:
    """Der Text ``platform`` aus der Liste: volle Namen mit Mittelpunkt, leer wird ``None``."""
    return " · ".join(platforms or []) or None


def is_crossplay(platforms) -> bool:
    """Mehr als eine Plattform heißt Crossplay."""
    return len(platforms or []) > 1


def platform_share_text(platforms) -> str | None:
    """Für Teilen-Vorschauen: eine Plattform mit vollem Namen, mehrere als „Crossplay: PC, PS5, Xbox Series“."""
    items = list(platforms or [])
    if not items:
        return None
    if len(items) == 1:
        return items[0]
    return "Crossplay: " + ", ".join(SHORT.get(item, item) for item in items)


def platforms_of(doc: dict | None) -> list[str]:
    """Die Plattformen eines Turniers oder einer Fast Lap: die gespeicherte Liste, sonst aus dem Text ``platform``."""
    if not isinstance(doc, dict):
        return []
    stored = doc.get("platforms")
    if isinstance(stored, list):
        cleaned = clean_platforms(stored)
        if cleaned:
            return cleaned
    return platform_list(doc.get("platform"))


def apply_platform(doc: dict | None) -> None:
    """Liest die Plattform so, wie sie überall erscheint (Seite, Liste, Verwaltung, App): ``platforms`` als Liste und
    ``platform`` als Text daraus. Ein Dokument ohne beide Schlüssel (schmale Abfrage) bleibt, wie es ist."""
    if not isinstance(doc, dict) or ("platform" not in doc and "platforms" not in doc):
        return
    items = platforms_of(doc)
    doc["platforms"] = items
    doc["platform"] = platform_text(items)
