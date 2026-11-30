"""News-Kategorien (#1249, #1237): Schlüssel und deutscher Name an einer Stelle.

Die Auswahl im Editor, der Filter auf /news (``GET /api/news-meta``) und die Suche (``GET /api/search``) zeigen denselben
Namen - nie den Rohwert („announcement“, „events“). Dieselben Begriffe stehen in frontend/src/lib/newsCategories.js und in
der App.
"""
from __future__ import annotations

NEWS_CATEGORIES = [
    {"k": "club", "l": "Verein"},
    {"k": "tournaments", "l": "Turniere"},
    {"k": "events", "l": "Events"},
    {"k": "community", "l": "Community"},
    {"k": "sponsors", "l": "Sponsoren"},
    {"k": "members", "l": "Mitglieder"},
    {"k": "teams", "l": "Teams"},
    {"k": "announcement", "l": "Ankündigung"},
    {"k": "recap", "l": "Rückblick"},
    {"k": "maintenance", "l": "Wartung"},
]
# Ältere Beiträge tragen auch Kategorien außerhalb der Auswahl - dieselben Begriffe wie lib/newsCategories.js.
EXTRA_CATEGORY_LABELS = {"video": "Video"}
_LABELS = {row["k"]: row["l"] for row in NEWS_CATEGORIES} | EXTRA_CATEGORY_LABELS


def category_label(value) -> str:
    """Deutscher Name einer Kategorie; ein unbekannter Schlüssel wird lesbar gemacht („gaming_night“ → „Gaming night“)."""
    key = str(value or "").strip().lower()
    if not key:
        return ""
    return _LABELS.get(key) or key.replace("_", " ").capitalize()
