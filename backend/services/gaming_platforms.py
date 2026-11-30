"""Spielplattformen (#1282): dieselbe Liste wie ``PLATFORMS`` im Web (``frontend/src/lib/platforms.js``), die auch das Profil nutzt.

Ein Turnier speichert die Plattform als Namen aus der Liste („PC“, „PlayStation 5“, „Switch 2“ …) oder als freien Text
unter „Andere“. Ältere Turniere tragen frei getippte Schreibweisen („Swich 2“, „Nintendo Switch“). Eine Migration gibt es
dafür nicht: ``platform_label`` bildet bekannte Schreibweisen beim Lesen und beim Speichern auf den Namen aus der Liste
ab - an genau dieser einen Stelle. Unbekannter Text bleibt, wie er ist (nur Leerraum bereinigt).

Der Wächter ``tests/test_gaming_platforms_unit.py`` hält die Liste gleich mit der im Web.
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


def apply_platform(doc: dict | None) -> None:
    """Liest die Plattform eines Turniers so, wie sie überall erscheint (Seite, Liste, Verwaltung, App)."""
    if isinstance(doc, dict) and "platform" in doc:
        doc["platform"] = platform_label(doc.get("platform"))
