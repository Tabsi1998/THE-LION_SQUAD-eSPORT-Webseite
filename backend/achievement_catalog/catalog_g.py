"""Erfolge, Katalog G (#2691): acht neue Erfolge - Fabians Entscheidung vom 30.11.2026, jeder mit Stufen.

Jeder Zähler steht in services/achievement_counters.py (Abschnitt „Katalog G“) und liest nur, was der Server selbst
festhält; ausgelöst wird dort, wo das Ereignis passiert. Rückwirkend zählt, was die Daten hergeben - Kalender-Stammgast
und Rückblick fast nur ab jetzt, weil Abruftage und geöffnete Rückblicke vorher nicht gespeichert wurden.

„Geehrt“ und „Erste/r im Saal“ entscheidet nicht die Person selbst (der Vorstand ehrt, je Versammlung gibt es genau eine
Erste oder einen Ersten): Sie sind für alle sichtbar, zählen aber nicht für Kategorie-Meister und Hundert Prozent
(``role_only``, wie Vorstandsarbeit). Geheim ist keiner - alle acht lassen sich gezielt angehen.
"""
from __future__ import annotations

from .catalog_a import _group

REPLACED: dict[str, str] = {}
REDEFINED: tuple[str, ...] = ()


def _g(*args, **kwargs):
    return _group(*args, catalog="G", **kwargs)


NEW = [
    _g("feedback", "Rückmelder", "community", "Sag dem Verein, wie es war.",
       "Nach einem Turnier oder Event fragt die Seite „Wie war …?“ – jede abgegebene Bewertung zählt einmal. "
       "„Lieber nicht“ zählt nicht, und was du schreibst, bleibt ohne deinen Namen.",
       "thumbs-up", "feedback-star", "feedback_given", [1, 5, 15, 30, 60], "{n} Rückmeldungen gegeben.", sort_order=640,
       singular="{n} Rückmeldung gegeben."),
    _g("app_streak", "App-Serie", "community", "Öffne die LionsAPP Tag für Tag.",
       "Angemeldet die LionsAPP öffnen – an Tagen hintereinander. Jeder Tag zählt einmal, die längste Serie bleibt. "
       "Rückwirkend zählen die Tage, an denen die App schon ihre Sitzung erneuert hat.",
       "smartphone", "app-streak", "app_streak_max", [3, 7, 14, 30, 100], "{n} in Folge mit der App.", sort_order=641, unit=" Tage"),
    _g("calendar_regular", "Kalender-Stammgast", "community", "Lass deinen Kalender die Vereinstermine holen.",
       "Unter „Mein Kalender“ deinen persönlichen Abo-Link in deiner Kalender-App abonnieren – jeder Tag, an dem sie ihn "
       "abruft, zählt einmal.",
       "calendar-clock", "calendar-regular", "calendar_feed_days", [7, 30, 90, 180, 365], "Kalender-Abo an {n} abgerufen.",
       sort_order=642, unit=" Tagen"),
    _g("prize_pickup", "Abgeholt", "tournament", "Hol deine Gewinne ab.",
       "Jeder Gewinn, den der Verein als abgeholt vermerkt, zählt einmal – aus Turnieren, Fast Lap, Liga und Aktionen. Ein "
       "Team-Gewinn zählt für alle, die im Turnier für das Team gespielt haben.",
       "gift", "prize-pickup", "prizes_picked_up", [1, 3, 5, 10, 20], "{n} Gewinne abgeholt.", sort_order=240,
       singular="{n} Gewinn abgeholt."),
    _g("push_pro", "Push-Profi", "profile", "Verpass nichts – mit Push.",
       "Unter Mein Bereich → Benachrichtigungen selbst speichern und die Themen auf „Push“ stellen, mit Push in der App oder "
       "im Browser: Stufe I mit allen Themen von „Wenig“, Stufe II mit allen von „Wichtiges“, Stufe III mit allen Themen. "
       "Die Voreinstellung bei der Registrierung zählt nicht.",
       "radio-tower", "push-waves", "push_topics_stage", [1, 2, 3], "", sort_order=825,
       steps=["Push für alle Themen von „Wenig“.", "Push für alle Themen von „Wichtiges“.", "Push für alle Themen."]),
    _g("year_review", "Rückblick", "profile", "Schau dir dein Jahr bei LION an.",
       "Öffne „Dein Jahr bei LION“, sobald er ab Mitte Dezember da ist – jedes Jahr zählt einmal. Einen Rückblick bekommt, "
       "wer im Jahr gespielt, ein Event besucht oder eine Fast Lap gefahren hat.",
       "rotate-ccw", "year-review", "year_reviews_opened", [1, 3, 5], "{n} Jahresrückblicke angesehen.", sort_order=826,
       singular="{n} Jahresrückblick angesehen."),
    _g("honoured", "Geehrt", "club", "Werde vom Verein geehrt.",
       "Ehrungen, die der Vorstand in der Mitgliederverwaltung bei dir einträgt und freigibt – Ehrenmitgliedschaft, "
       "Verdienstnadel, Jubiläum. Jede zählt einmal, gezählt beim Abgleich mit der Mitgliederverwaltung. Zählt nicht für "
       "Kategorie-Meister und Hundert Prozent, weil der Verein ehrt.",
       "award", "honour-pin", "honours_received", [1, 2, 3], "{n} Ehrungen erhalten.", sort_order=922,
       singular="{n} Ehrung erhalten.", role_only=True),
    _g("first_in_hall", "Erster im Saal", "club", "Sei als Erste oder Erster bei der Generalversammlung.",
       "Als erste Person am Eingang der Generalversammlung eingelassen werden – mit Mitgliedskarte oder Mitgliedsnummer. Je "
       "Versammlung gibt es genau eine Erste oder einen Ersten; ein zurückgenommener Einlass zählt nicht. Zählt nicht für "
       "Kategorie-Meister und Hundert Prozent, weil es nur eine Person je Versammlung schafft.",
       "door-open", "first-door", "meetings_first_admitted", [1, 3, 5], "Bei {n} Generalversammlungen zuerst eingelassen.",
       sort_order=923, singular="Bei {n} Generalversammlung zuerst eingelassen.", role_only=True),
]
for _new_group, _new_tiers in NEW:
    if _new_group["category"] == "club":
        _new_group["member_only"] = True
        for _tier in _new_tiers:
            _tier["member_only"] = True

GROUPS_G: list[dict] = [group for group, _tiers in NEW]
TIERS_G: list[dict] = [t for _group, tiers in NEW for t in tiers]
