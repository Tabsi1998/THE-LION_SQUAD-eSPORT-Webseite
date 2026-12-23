"""Erfolge, Katalog I (#1670): Sieg in der Live-Abstimmung am Event-Abend.

„Vom Publikum gewählt“: Das Publikum stimmt am Handy ab (Spiel des Abends, Publikumsliebling, Beste Aktion); nennt die
siegreiche Antwort eine Person, zählt es für sie. Gezählt wird erst, wenn das Ergebnis eingefroren ist, und nur bei einer
klaren Mehrheit (services/event_poll_freeze.py, ``audience_winner``). Stufen 1, 3 und 10. Motiv und Symbol wie bei
den gestreamten Matches (Scheinwerfer), damit kein neues Bild nötig ist.
"""
from __future__ import annotations

from .catalog_a import _group


def _i(*args, **kwargs):
    return _group(*args, catalog="I", **kwargs)


NEW = [
    _i("audience_choice", "Vom Publikum gewählt", "community", "Gewinn eine Live-Abstimmung am Event-Abend.",
       "Am Event-Abend stimmt das Publikum am Handy ab – Spiel des Abends, Publikumsliebling oder Beste Aktion. Steht dein "
       "Name bei der Antwort, die mit klarer Mehrheit gewinnt, zählt es, sobald die Leitung die Abstimmung beendet. Ein "
       "Gleichstand zählt nicht.",
       "radio", "spotlight", "audience_votes_won", [1, 3, 10], "{n} Live-Abstimmungen gewonnen.", sort_order=644,
       singular="{n} Live-Abstimmung gewonnen."),
]

GROUPS_I: list[dict] = [group for group, _tiers in NEW]
TIERS_I: list[dict] = [t for _group, tiers in NEW for t in tiers]
