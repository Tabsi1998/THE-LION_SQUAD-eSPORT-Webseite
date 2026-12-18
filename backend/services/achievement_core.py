"""Kern der Erfolge ohne Rück-Importe (#1420): Vorfall-Typen und der Zugang zur Auswertung.

Die Auswertung selbst (``badges.evaluate_user_progress``) vergibt Stufen, schreibt XP und stellt Folge-Auswertungen in
die Warteschlange - sie steht also über der Warteschlange und den Zählern. Damit die beiden sie trotzdem aufrufen
können (Warteschlange abarbeiten, nächtlicher Abgleich), meldet badges.py sie beim Import hier an. Jeder Einstiegspunkt
lädt badges.py über services/bootstrap.py; fehlt die Anmeldung trotzdem, holt ``evaluator`` sie einmal nach, sonst gibt
es einen klaren Fehler statt einer stillen Lücke.
"""
from __future__ import annotations

from services.brand_colors import BRAND_INT
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Awaitable, Callable
from zoneinfo import ZoneInfo

from services import wiring

# Phase B v4.1: Vorfall-Typ -> negative Stufe (Admin, Wertung „nicht erschienen“, Streit, Abbruch).
NEGATIVE_INCIDENTS = {
    "afk":              "neg_afk",
    "no_show":          "neg_no_show",
    "ghost":            "neg_ghost",
    "rage_quit":        "neg_rage_quit",
    "controller_throw": "neg_controller_throw",
    "chat_warning":     "neg_chat_warning",
    "dispute_open":     "neg_dispute",
    "team_no_show":     "neg_team_no_show",
    "wrong_lobby":       "neg_wrong_lobby",
    "mute_master":       "neg_mute_master",
    "screenshot_missing": "neg_screenshot_missing",
    "patchday_victim":   "neg_patchday_victim",
    "cable_chaos":       "neg_cable_chaos",
    "alt_tab_champion":  "neg_alt_tab_champion",
    "rulebook_speedrun": "neg_rulebook_speedrun",
    "start_sleep":       "neg_start_sleep",
    "setup_curse":       "neg_setup_curse",
    "capslock_captain":  "neg_capslock_captain",
    "stream_muted":      "neg_stream_muted",
    "wrong_game":        "neg_wrong_game",
    "bracket_blind":     "neg_bracket_blind",
    "ping_panic":        "neg_ping_panic",
    "keyboard_gymnastics": "neg_keyboard_gymnastics",
    "controller_lowbat": "neg_controller_lowbat",
    "last_second_update": "neg_last_second_update",
    "rule_question_loop": "neg_rule_question_loop",
    "wrong_car":         "neg_wrong_car",
    "boxenfunk_chaos":   "neg_boxenfunk_chaos",
    "photo_finish_fail": "neg_photo_finish_fail",
    "lobby_tourist":     "neg_lobby_tourist",
    "capslock_strategy": "neg_capslock_strategy",
    "snack_meta":        "neg_snack_meta",
    "warmup_worldchamp": "neg_warmup_worldchamp",
    "setup_jenga":       "neg_setup_jenga",
}


# Farben der Gratulation (#568): je Level, seit Erfolge II (#611) je Material - das Level bleibt der Rückfall.
LEVEL_COLORS = {1: 0xCD7F32, 2: 0xC0C0C0, 3: 0xFFD700, 4: BRAND_INT, 5: 0xFF3B30}
# Erfolge II (#611): Farbe je Material für Einbettungen; das alte Level bleibt als Rückfall.
MATERIAL_COLORS = {key: int(str(value["color"]).lstrip("#"), 16) for key, value in __import__("achievement_catalog").MATERIALS.items()}

# Sammlungen der Zähler (#616) und der Signale (#678) - die Mitglieder-Aktivität und die Fundstücke lesen sie mit.
VIENNA = ZoneInfo("Europe/Vienna")
STATS = "user_achievement_stats"
SIGNALS = "user_signals"
# Name → Regeln: höchstens so oft je Tag, nur in dieser Saison (wenn gesetzt), nur in diesen Phasen.
# ``live``: zählt nur im Augenblick selbst und lässt sich nicht nachmelden (Silvester um Mitternacht, App geöffnet).
# ``server``: zählt nur der Server selbst, wenn er das Ereignis geprüft hat (Türchen geöffnet) - ein Client kann es nicht melden.
# ``window``: zählt nur an diesem Tag ab dieser Stunde, Wiener Zeit (#2338, Gruselnacht: 31.10. ab 18 Uhr). Nachgemeldet
# zählt nur dieser Tag - die Stunde lässt sich dann nicht mehr prüfen.
SIGNAL_RULES: dict[str, dict] = {
    "halloween_pumpkin": {"per_day": 1, "season": "halloween", "window": {"month": 10, "day": 31, "from_hour": 18}},
    "halloween_bats_scared": {"per_day": 30, "season": "halloween"},
    "halloween_ghosts_freed": {"per_day": 20, "season": "halloween"},
    "halloween_cat_petted": {"per_day": 10, "season": "halloween"},
    "snowflakes_clicked": {"per_day": 200, "season": "snow"},
    "online_at_new_year": {"per_day": 1, "season": "new_year", "phases": {"pre_countdown", "countdown", "show", "fade"}, "live": True},
    "key_sequence": {"per_day": 1},
    "lost_404": {"per_day": 1},
    "logo_clicks": {"per_day": 100},
    "explorer_done": {"per_day": 1},
    # Kalender-Abo, Mitgliedskarte und App-Tag (services/achievement_triggers.py) erkennt nur der Server selbst: am Abruf
    # des Abo-Links (seit #2691 je Tag - Kalender-Stammgast), am Abruf der eigenen Karte und an der Anmeldung der App. Ein
    # Client meldet sie nicht.
    # ``day_only`` (#2691): auch erster und letzter Zeitpunkt (``first_at``, ``last_at``) nur als Tag, ohne Uhrzeit.
    "calendar_used": {"per_day": 1, "server": True, "day_only": True},
    "member_card_added": {"per_day": 1, "server": True},
    "app_open": {"per_day": 1, "live": True, "server": True},
    # Rundgang (#2690): setzt nur der Server, wenn der Rundgang bis zum Ende durchgegangen ist (services/onboarding.py).
    "tutorial_done": {"per_day": 1, "server": True},
    # Rückblick (#2691): setzt nur der Server, wenn jemand seinen Jahresrückblick im Zeitraum öffnet - je Tag einmal; das
    # Jahr ergibt sich aus dem Tag (Oktober bis Dezember: dieses Jahr, Jänner bis März: das vorige).
    "year_review_opened": {"per_day": 1, "server": True, "day_only": True},
    "advent_door": {"per_day": 24, "season": "advent_calendar", "server": True},
    # Löwen-Sprung (#3018): setzt nur der Server, wenn eine Runde auf der 404-Seite plausibel ist und genug Punkte hat
    # (services/loewen_sprung.py) - je Tag einmal.
    "loewen_sprung": {"per_day": 1, "server": True},
    "easter_egg": {"per_day": 50, "season": "easter_hunt"},
}

# Alte Signalnamen → neuer Name (#3012): Ältere Clients melden noch unter dem alten Namen und zählen so weiter. Gespeichert
# wird unter dem neuen; Zähler lesen bereits gespeicherte Signale unter dem alten Namen mit.
SIGNAL_ALIASES: dict[str, str] = {
    "konami": "key_sequence",
}


def signal_name(name: str) -> str:
    """Der gültige Signalname - ein alter Name aus ``SIGNAL_ALIASES`` wird zum neuen."""
    return SIGNAL_ALIASES.get(name, name)


Evaluator = Callable[..., Awaitable[int]]
_evaluator: Evaluator | None = None


def register_evaluator(evaluate: Evaluator) -> None:
    """Die Auswertung anmelden - badges.py tut das beim Import."""
    global _evaluator
    _evaluator = evaluate


def evaluator() -> Evaluator:
    """Die angemeldete Auswertung; ohne Anmeldung einmal nachladen (services/wiring.py), sonst ein Fehler, bevor etwas
    aus der Warteschlange genommen wird."""
    if _evaluator is None:
        wiring.ensure()
    if _evaluator is None:
        raise RuntimeError("Erfolge-Auswertung nicht angemeldet - badges.py wurde nicht geladen")
    return _evaluator


def due_tiers(tiers: list[dict], counters: dict, earned_codes: set, *, active_member: bool, only_keys=None,
              retired_groups=frozenset()) -> list[dict]:
    """Die Stufen, die jetzt fällig sind: noch nicht vergeben, Zähler am Ziel, Mitglieder-Stufen nur für Mitglieder.
    Dieselbe Prüfung für die Auswertung (badges) und den Probelauf der Neuberechnung (#2340). Nicht mehr Erreichbares
    (#2339: die Stufe retired oder ihre Gruppe in ``retired_groups``) vergibt keine Automatik mehr."""
    from services.achievement_reach import is_retired

    due = []
    for t in tiers:
        if t["code"] in earned_codes:
            continue
        if t.get("group_code") in retired_groups or is_retired(t):
            continue
        if t.get("member_only") and not active_member:
            continue
        ck = t.get("condition_key")
        target = t.get("progress_target") or 0
        if not ck or not target:
            continue
        if only_keys is not None and ck not in only_keys:
            continue
        if counters.get(ck, 0) >= target:
            due.append(t)
    return due


# Neuberechnung (#2340, services/achievement_recount.py): was in ``quiet_scope`` geschieht, gehört zur Neuberechnung -
# Aufstiege melden sich nicht, Folge-Auswertungen bleiben still. Hier im Kern, damit Warteschlange und XP es fragen
# können, ohne nach oben zu importieren.
_recount_quiet: ContextVar[bool] = ContextVar("achievement_recount_quiet", default=False)


@contextmanager
def quiet_scope():
    token = _recount_quiet.set(True)
    try:
        yield
    finally:
        _recount_quiet.reset(token)


def in_quiet_scope() -> bool:
    return _recount_quiet.get()


# Laut vergebene Stufen (#2340): Was der Server der Seite als „gerade vergeben“ meldet (Signale, Türchen, Ostereier,
# „Erfolge prüfen“), zählt nur diese - sonst zeigte die Zeremonie die neuesten n Stufen, darunter längst gesehene.
_loud_awards: ContextVar[list | None] = ContextVar("achievement_loud_awards", default=None)


@contextmanager
def loud_awards():
    """Liefert die Liste der Stufen, die in dieser Klammer laut vergeben wurden."""
    codes: list[str] = []
    token = _loud_awards.set(codes)
    try:
        yield codes
    finally:
        _loud_awards.reset(token)


def note_loud_award(code: str) -> None:
    codes = _loud_awards.get()
    if codes is not None:
        codes.append(code)


# Der Eintrag des stillen Modus in ``settings`` - hier, damit auch die Kronen ihn lesen, ohne nach oben zu importieren.
RECOUNT_SETTING_ID = "achievements_recount"


async def recount_silent(db) -> bool:
    """Ist der stille Modus der Neuberechnung gerade an?"""
    doc = await db.settings.find_one({"id": RECOUNT_SETTING_ID}, {"_id": 0, "active": 1})
    return bool(doc and doc.get("active"))
