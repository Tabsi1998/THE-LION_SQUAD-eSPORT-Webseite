"""Erfolge, Katalog H (#3018): Erfolge zum Mini-Spiel Löwen-Sprung auf der 404-Seite.

„Verirrt, aber flink“: eine Runde mit mindestens 500 Punkten. Nicht geheim - wer sich verirrt, sieht das Spiel ohnehin.
Punkte und Spieldauer prüft der Server (services/loewen_sprung.py), das Signal setzt nur er; auf der statischen
Ausfallseite gibt es keinen Erfolg. Einstufig, deshalb nicht in Katalog G (dort hat jeder Erfolg Stufen). Motiv und Symbol
wie „Schnell dabei“ (Blitz), damit kein neues Bild nötig ist.
"""
from __future__ import annotations

from .catalog_a import _group


def _h(*args, **kwargs):
    return _group(*args, catalog="H", **kwargs)


NEW = [
    _h("lost_but_quick", "Verirrt, aber flink", "community", "Hol im Löwen-Sprung 500 Punkte.",
       "Auf einer Seite, die es nicht gibt (der 404-Seite), wartet das Mini-Spiel Löwen-Sprung. Angemeldet in einer Runde "
       "mindestens 500 Punkte holen – die Runde muss am Stück gespielt sein, Punkte und Spieldauer prüft der Server.",
       "zap", "lightning", "loewen_sprung_days", [1], "Im Löwen-Sprung 500 Punkte geholt.", sort_order=643),
]

GROUPS_H: list[dict] = [group for group, _tiers in NEW]
TIERS_H: list[dict] = [t for _group, tiers in NEW for t in tiers]
