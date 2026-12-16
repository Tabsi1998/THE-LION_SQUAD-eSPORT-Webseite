"""Spiel-Plakette (#1317): ein Kürzel (MK8, RL, FC26) auf der Farbe des Spiels - überall gleich.

Die Verwaltung legt die Farbe einmal je Spiel fest (``games.plaque_color``, ``#RRGGBB``). Ohne Farbe gilt eine ruhige Farbe
aus ``FALLBACK_PALETTE``, fest abgeleitet aus der Spiel-ID (FNV-1a über die UTF-8-Bytes) - dieselbe Rechnung steht in
``frontend/src/lib/gamePlaque.js``; ein Test je Seite prüft dieselben Beispiel-IDs.

Jede Antwort, die ein Spiel mitliefert, trägt ``plaque_color`` schon aufgelöst - Website und App rechnen nichts nach.
Die Spiele-Liste sagt dazu mit ``plaque_color_set``, ob die Farbe gewählt oder abgeleitet ist (für die Verwaltung).

Die Ersatzfarben meiden die Farb-Rollen (#1305: Cyan, Rot, Orange, Grün, Gold, Violett) und tragen weiße Schrift mit
mindestens 4,5 : 1.
"""
from __future__ import annotations

import re

HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")

FALLBACK_PALETTE = (
    "#2E5E8C",  # Stahlblau
    "#8C3B5E",  # Beere
    "#4A5A7A",  # Schiefer
    "#7A5A2E",  # Bronzebraun
    "#5C4B8A",  # Indigo
    "#9C4A26",  # Siena
    "#35666E",  # Petrol
    "#6E4B3A",  # Nuss
)


def clean_color(value) -> str | None:
    """``#RRGGBB`` in Großbuchstaben; leer heißt „keine eigene Farbe“, alles andere ist ein Fehler."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if not HEX_COLOR.fullmatch(text):
        raise ValueError("Farbe als #RRGGBB angeben, z. B. #2E5E8C.")
    return text.upper()


def _fnv1a(text: str) -> int:
    value = 0x811C9DC5
    for byte in text.encode("utf-8"):
        value ^= byte
        value = (value * 0x01000193) & 0xFFFFFFFF
    return value


def fallback_color(game_id) -> str:
    """Die Ersatzfarbe eines Spiels - stabil, solange die ID bleibt."""
    return FALLBACK_PALETTE[_fnv1a(str(game_id or "")) % len(FALLBACK_PALETTE)]


def _stored(game: dict) -> str | None:
    value = game.get("plaque_color")
    return value.strip().upper() if isinstance(value, str) and HEX_COLOR.fullmatch(value.strip()) else None


def color_of(game: dict | None) -> str:
    game = game or {}
    return _stored(game) or fallback_color(game.get("id") or game.get("slug") or game.get("name"))


def attach(game: dict | None, *, with_flag: bool = False) -> dict | None:
    """Setzt ``plaque_color`` aufgelöst an ein Spiel; ``with_flag`` sagt dazu, ob die Farbe gewählt ist."""
    if not isinstance(game, dict):
        return game
    if with_flag:
        game["plaque_color_set"] = _stored(game) is not None
    game["plaque_color"] = color_of(game)
    return game
