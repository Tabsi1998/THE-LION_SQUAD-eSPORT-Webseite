"""Bausteine des Regelwerks aus den Einstellungen der Season (docs/LIGA.md, „Regelwerk aus den Einstellungen“, #2269): Modi,
Spielformat, Tabelle und Wertung, Termine, Spielberechtigung. Jeder Baustein liefert seine Daten strukturiert im Klartext (``data``,
so wird eingefroren) und macht erst beim Darstellen Markdown daraus - Web (``markdown``, mit Symbolen) und PDF/Vergleich (``text``).
Jeder Wert aus der Verwaltung geht durch ``markdown_text.text_cell``: nie ein Link, nie fett, nie eine Tabellenspalte.

Kein Wert eines Titels steht hier; die Sätze beschreiben nur, was die Einstellung bedeutet. Blatt-Modul für ``league_rule_blocks``
(das die Bausteine registriert) und ``league_rule_vars`` (die Variablen lesen dieselben Daten).
"""
from __future__ import annotations

from datetime import date

from models import normalize_rule, rule_time_limit_seconds
from services import game_maps, game_modes, league_participants, league_platform, league_veto_rules, map_pools, mode_icons
from services.league_schedule import DEFAULTS as SCHEDULE_DEFAULTS, ScheduleProblem, home_rule_name, normalize as normalize_schedule
from services.markdown_text import text_cell
from services.scoring_rules import division_rules, normalize_rules

MARKDOWN, TEXT = "markdown", "text"
# Fassung fürs PDF (#2305): wie ``text``; nur die erlaubte Ausrüstung ab layout 5 zeigt darin ein kleines Bild je Waffe in der Tabelle.
PDF = "pdf"
# Symbol eines Modus (#2266): ein Markdown-Bild mit genau diesem Text vor dem Namen, nur in ``markdown``. Das Web zeigt es klein (rules.css).
ICON_ALT = "Modus-Symbol"
NO_MODES = "*Für diese Season sind noch keine Modi festgelegt.*"
NOT_SET = "–"
WEEKDAYS = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
MAP_REPEAT_WORDS = {
    "other_mode": "Dieselbe Map darf in einer Serie nur in einem anderen Modus noch einmal gespielt werden.",
    "never": "Jede Map wird in einer Serie höchstens einmal gespielt.",
    "always": "Maps dürfen sich in einer Serie wiederholen.",
}
MAP_REPEAT_SHORT = {"other_mode": "nur in einem anderen Modus", "never": "jede Map nur einmal", "always": "frei"}
TIEBREAKER_WORDS = {"head_to_head": "direkter Vergleich", "score_diff": "Map-Differenz", "score_for": "gewonnene Maps",
                    "wins": "mehr Siege", "lead_decision": "Entscheid der Liga-Leitung"}
CRITERION_WORDS = {"points": "Punkte", "score_diff": "Map-Differenz", "score_for": "gewonnene Maps"}
ENTRY_POLICY_WORDS = {"all": "alle Konten", "members": "nur Vereinsmitglieder"}
# Anmeldungen automatisch annehmen (#2348): ganze Sätze ohne Punkt, für den Baustein und ``{{application.acceptance}}``.
AUTO_ACCEPT_WORDS = {True: "Anmeldungen werden automatisch angenommen, solange ein Startplatz frei ist; sind alle vergeben oder wartet schon jemand, "
                           "kommen sie auf die Warteliste; die Liga-Leitung kann nachträglich mit Grund ablehnen oder auf die Warteliste zurückstufen",
                     False: "Die Liga-Leitung prüft jede Anmeldung"}
LINEUP_WORDS = {"series": "Teilnehmerliste je Spiel", "per_map": "Aufstellung je Map"}

_cell = text_cell


# ---------------------------------------------------------------- gemeinsame Helfer

def icon_markdown(url: str | None, variant: str) -> str:
    """Das Symbol als Markdown vor dem Namen - nur in ``markdown`` und nur Raster-Bilder aus dem eigenen Upload (keine SVG im Regelwerk)."""
    found = mode_icons.raster_icon(url) if variant == MARKDOWN else None
    return f"![{ICON_ALT}]({found}) " if found else ""


def duration(seconds) -> str:
    """Sekunden lesbar: volle Minuten als „10 Min.“, sonst „1:30 Min.“ bzw. „0:45 Min.“."""
    total = int(seconds or 0)
    minutes, rest = divmod(total, 60)
    return f"{minutes} Min." if not rest else f"{minutes}:{rest:02d} Min."


def number(value) -> str:
    """Eine Zahl, wie Menschen sie lesen: 250 statt 250.0, 12,5 statt 12.5."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).replace(".", ",")


def day_label(value) -> str:
    """Ein Wiener Kalendertag ``JJJJ-MM-TT`` als „TT.MM.JJJJ“ - alles andere unverändert."""
    text = str(value or "")
    try:
        parsed = date.fromisoformat(text[:10])
    except ValueError:
        return text
    return f"{parsed.day:02d}.{parsed.month:02d}.{parsed.year}"


def hours(value) -> str:
    count = int(value or 0)
    return f"{count} Stunde" if count == 1 else f"{count} Stunden"


def days(value) -> str:
    count = int(value or 0)
    return f"{count} Tag" if count == 1 else f"{count} Tage"


def players(value) -> str:
    count = int(value or 0)
    return f"{count} Spieler"


def maps_to_win(best_of) -> int:
    return int(best_of or 1) // 2 + 1


def period_label(period: dict) -> str:
    """„Weihnachtspause 21.12.2026–03.01.2027“ - ohne Namen nur die Tage."""
    label = " ".join(str(period.get("label") or "").split())
    span = f"{day_label(period.get('start_date'))}–{day_label(period.get('end_date'))}"
    return f"{label} {span}" if label else span


async def game_of(db, league: dict) -> dict | None:
    if not league.get("game_id"):
        return None
    return await db.games.find_one({"id": league["game_id"]}, {"_id": 0})


async def divisions_of(db, season: dict) -> list[dict]:
    return await db.league_divisions.find({"season_id": season["id"], "status": "active"}, {"_id": 0}).sort("level", 1).to_list(50)


def _division_label(division: dict) -> str:
    from services.league_service import division_label

    return division_label(division)


def _mode_docs(game: dict | None) -> dict[str, dict]:
    modes = (game or {}).get("match_modes")
    return {mode["mode"]: mode for mode in modes if isinstance(mode, dict) and mode.get("mode")} if isinstance(modes, list) else {}


# ---------------------------------------------------------------- Modi der Season

def rule_sentence(rule: dict | None) -> str:
    """Die Ergebnisregel in Klartext: Ziel, Rundenlimit, Verlängerung, Remis - alles ausdrücklich, nichts still."""
    if not rule or not rule.get("kind"):
        return "keine Ergebnisregel hinterlegt"
    kind = rule.get("kind")
    if kind == "score":
        head = f"Punkte bis zum Ziel {number(rule.get('target'))}"
    elif kind == "rounds":
        head = f"{number(rule.get('target'))} gewonnene Runden"
        if rule.get("round_limit"):
            head += f", höchstens {number(rule.get('round_limit'))} Runden"
    else:
        head = "Der höhere Endstand gewinnt"
    overtime = "Verlängerung bei Gleichstand" if rule.get("overtime") else "keine Verlängerung"
    draw = "Remis möglich" if rule.get("draw_allowed") else "kein Remis"
    return " · ".join((head, overtime, draw))


def time_sentence(rule: dict | None) -> str:
    """„10 Min. je Map · 1:30 Min. je Runde“ - ohne Zeiten ein Strich."""
    parts = []
    if (rule or {}).get("time_limit_seconds"):
        parts.append(f"{duration(rule['time_limit_seconds'])} je Map")
    if (rule or {}).get("round_time_seconds"):
        parts.append(f"{duration(rule['round_time_seconds'])} je Runde")
    return " · ".join(parts) or NOT_SET


def _season_rule(season: dict, game: dict | None, key: str) -> dict | None:
    """Die Regel eines Modus: die Kopie der Season (C.3), bei älteren Seasons ohne Kopie die des Spiels - mit Zeiten in Sekunden."""
    held = season.get("result_rules")
    if isinstance(held, dict):
        rule = held.get(key)
    else:
        rule = (_mode_docs(game).get(key) or {}).get("result_rule")
    if not isinstance(rule, dict) or not rule.get("kind"):
        return None
    rule = dict(normalize_rule(rule))
    seconds = rule_time_limit_seconds(rule)
    return {"kind": rule.get("kind"), "target": rule.get("target"), "round_limit": rule.get("round_limit"),
            "time_limit_seconds": seconds, "round_time_seconds": rule.get("round_time_seconds") or None,
            "overtime": bool(rule.get("overtime")), "draw_allowed": bool(rule.get("draw_allowed"))}


# Die Modi der Season stehen im Blatt-Modul ``game_modes`` (#2298: auch die Sperrliste braucht sie, ohne Import-Kreis).
season_mode_keys = game_modes.season_mode_keys


def modes_data(season: dict, game: dict | None, pool: dict | None) -> dict:
    """Die Daten des Bausteins: je Modus Name (heutiger Name des Spiels), Symbol, Spieler je Seite, Beschreibung und Regel."""
    docs = _mode_docs(game)
    pool_labels = {group.get("mode"): group.get("label") for group in (pool or {}).get("modes") or []}
    rows = []
    for key in season_mode_keys(season, game, pool):
        doc = docs.get(key) or {}
        row = {"mode": key, "label": doc.get("label") or pool_labels.get(key) or key,
               "players_per_side": doc.get("players_per_side") or None,
               "description": " ".join(str(doc.get("description") or "").split()),
               "rule": _season_rule(season, game, key)}
        if doc.get("icon_url"):
            row["icon_url"] = doc["icon_url"]
        rows.append(row)
    return {"rows": rows}


def render_modes(data: dict, variant: str = MARKDOWN) -> str:
    """Tabelle Modus · Ergebnisregel · Zeit · Spieler je Seite; die Beschreibung als Zeile darunter, wenn es eine gibt."""
    rows = data.get("rows") or []
    if not rows:
        return NO_MODES
    lines = ["| Modus | Ergebnisregel | Zeit | Spieler je Seite |", "| --- | --- | --- | --- |"]
    for row in rows:
        lines.append(f"| {icon_markdown(row.get('icon_url'), variant)}{_cell(row.get('label'))} | {_cell(rule_sentence(row.get('rule')))} "
                     f"| {_cell(time_sentence(row.get('rule')))} | {players(row['players_per_side']) if row.get('players_per_side') else NOT_SET} |")
    notes = [f"- {_cell(row.get('label'))}: {_cell(row['description'])}" for row in rows if row.get("description")]
    return "\n".join(lines + ([""] + notes if notes else []))


async def build_modes(db, league: dict, season: dict) -> dict:
    game = await game_of(db, league)
    pool = map_pools.valid_for(await map_pools.current(db, "league_season", season["id"]), league.get("game_id"))
    data = modes_data(season, game, pool)
    return {"source": {"modes": [row["mode"] for row in data["rows"]], "map_pool_id": (pool or {}).get("id")}, "data": data}


def modes_images(data: dict) -> list[str]:
    urls: list[str] = []
    for row in data.get("rows") or []:
        url = mode_icons.raster_icon(row.get("icon_url"))
        if url and url not in urls:
            urls.append(url)
    return urls


# ---------------------------------------------------------------- Spielformat

FORMAT_KEYS = ("best_of", "team_size", "min_squad_size")


def _effective(season: dict, division: dict | None) -> dict:
    from services.league_service import effective_settings

    return effective_settings(season, division)


def format_data(season: dict, divisions: list[dict]) -> dict:
    base = _effective(season, None)
    data = {"best_of": int(base.get("best_of") or 1), "maps_to_win": maps_to_win(base.get("best_of")),
            "team_size": int(base.get("team_size") or 1), "min_squad_size": base.get("min_squad_size"),
            "max_squad_size": season.get("max_squad_size") or None, "map_repeat": base.get("map_repeat") or "other_mode",
            "lineup_mode": season.get("lineup_mode") or "per_map", "lineup_min_players": season.get("lineup_min_players") or None,
            "divisions": []}
    for division in divisions:
        merged = _effective(season, division)
        if any(merged.get(key) != base.get(key) for key in FORMAT_KEYS):
            data["divisions"].append({"label": _division_label(division), **{key: merged.get(key) for key in FORMAT_KEYS}})
    return data


def render_format(data: dict, variant: str = MARKDOWN) -> str:
    lines = [f"- Serie: Best of {data.get('best_of')} – gewonnen hat, wer {data.get('maps_to_win')} Maps gewinnt.",
             f"- Teamgröße: {players(data.get('team_size'))} je Map."]
    if data.get("max_squad_size"):
        lines.append(f"- Kader: mindestens {data.get('min_squad_size') or 1}, höchstens {data['max_squad_size']} Spieler.")
    else:
        lines.append(f"- Kader: mindestens {players(data.get('min_squad_size') or 1)}.")
    lines.append(f"- Map-Wiederholung: {MAP_REPEAT_WORDS.get(data.get('map_repeat'), MAP_REPEAT_WORDS['other_mode'])}")
    if data.get("lineup_mode") == "series":
        lines.append(f"- Teilnehmerliste: einmal je Spiel, mindestens {players(data.get('lineup_min_players') or 1)}.")
    else:
        lines.append("- Aufstellung: je Map.")
    for row in data.get("divisions") or []:
        parts = [f"Best of {row.get('best_of')}", f"Teamgröße {row.get('team_size')}", f"Mindestkader {row.get('min_squad_size')}"]
        lines.append(f"- Abweichend in {_cell(row.get('label'))}: {', '.join(parts)}.")
    return "\n".join(lines)


async def build_format(db, league: dict, season: dict) -> dict:
    data = format_data(season, await divisions_of(db, season))
    return {"source": {key: data.get(key) for key in ("best_of", "team_size", "min_squad_size", "max_squad_size", "map_repeat")}, "data": data}


# ---------------------------------------------------------------- Tabelle und Wertung

TABLE_KEYS = ("points", "points_mode", "allow_draws", "tiebreakers", "head_to_head", "forfeit_score", "exit_rule", "best_of")


def _table_rules(raw, best_of=None) -> dict:
    rules = normalize_rules(raw if isinstance(raw, dict) else {})
    return {"points": {key: rules["match_points"].get(key) for key in ("win", "draw", "loss")},
            "points_mode": rules.get("match_points_mode") or "result", "allow_draws": bool(rules.get("allow_draws")),
            "tiebreakers": list(rules.get("table_tiebreakers") or []), "head_to_head": list(rules.get("head_to_head_criteria") or []),
            "forfeit_score": rules.get("forfeit_score") or "recorded", "exit_rule": rules.get("exit_rule") or "half",
            # Das Best of der Season bzw. Liga N (#2424, A5): Daraus entsteht das Beispiel zu den Map-Punkten.
            "best_of": int(best_of or 1)}


def table_data(season: dict, divisions: list[dict]) -> dict:
    base = _table_rules(season.get("scoring_rules"), _effective(season, None).get("best_of"))
    data = {**base, "divisions": []}
    for division in divisions:
        overrides = division.get("overrides") or {}
        own = overrides.get("scoring_rules")
        best_of = _effective(season, division).get("best_of")
        if isinstance(own, dict) or int(best_of or 1) != base["best_of"]:
            # Nur die eigenen Punkte legen sich über die Season (#2318); mit Map-Punkten gelten keine eigenen. Ein eigenes Best of
            # ändert das Beispiel zu den Map-Punkten (#2424).
            merged = _table_rules(division_rules(season.get("scoring_rules"), own) if isinstance(own, dict) else season.get("scoring_rules"),
                                  best_of)
            # Nur, was sich im Text unterscheidet: Remis-Punkte einer Liga N ohne Remis ändern nichts am Satz.
            if _table_lines(merged) != _table_lines(base):
                data["divisions"].append({"label": _division_label(division), **merged})
    return data


def tiebreakers_sentence(rules: dict) -> str:
    """„direkter Vergleich (Punkte, Map-Differenz, gewonnene Maps), Map-Differenz, gewonnene Maps, Entscheid der Liga-Leitung“."""
    words = []
    for key in rules.get("tiebreakers") or []:
        word = TIEBREAKER_WORDS.get(key, key)
        if key == "head_to_head":
            word += " (" + ", ".join(CRITERION_WORDS.get(item, item) for item in rules.get("head_to_head") or []) + ")"
        words.append(word)
    return ", ".join(words) or "Teams teilen sich den Platz"


def _by_maps(rules: dict) -> bool:
    """Punkte nach gewonnenen Maps (#2312)? Eingefrorene Fassungen ohne ``points_mode`` zählen Sieg/Remis/Niederlage."""
    return rules.get("points_mode") == "maps"


def map_points_example(best_of) -> str | None:
    """Das Beispiel zu „je gewonnene Map ein Punkt“ aus dem Best of (#2424, A5): Best of 5 „3:2 ergibt 3 und 2 Punkte, 3:0 ergibt 3 und 0“,
    Best of 3 „2:1 …, 2:0 …“, Best of 7 „4:3 …, 4:0 …“; ohne knappen Ausgang (Best of 1) nur „1:0 ergibt 1 und 0 Punkte“. ``None``
    ohne Best of - früher eingefrorene Fassungen tragen es nicht."""
    if best_of in (None, ""):
        return None
    win = maps_to_win(best_of)
    close = int(best_of) - win
    clear = f"{win}:0 ergibt {win} und 0"
    if close <= 0:
        return f"{clear} Punkte"
    return f"{win}:{close} ergibt {win} und {close} Punkte, {clear}"


def points_sentence(rules: dict) -> str:
    """Die Punktevergabe in Worten: „Sieg 3, Niederlage 0 Punkte“ oder je gewonnene Map ein Punkt (#2312) - mit dem Beispiel aus dem
    Best of (#2424), in einer Fassung ohne Best of ohne Zahlen."""
    if _by_maps(rules):
        example = map_points_example(rules.get("best_of"))
        if example is None:
            return "je gewonnene Map ein Punkt - jedes Team bekommt so viele Punkte, wie es Maps gewonnen hat"
        return f"je gewonnene Map ein Punkt ({example})"
    points = rules.get("points") or {}
    if rules.get("allow_draws"):
        return f"Sieg {number(points.get('win'))}, Remis {number(points.get('draw'))}, Niederlage {number(points.get('loss'))} Punkte"
    return f"Sieg {number(points.get('win'))}, Niederlage {number(points.get('loss'))} Punkte"


def forfeit_sentence(rules: dict) -> str:
    if rules.get("forfeit_score") == "best_of" or _by_maps(rules):
        return "Der Sieger bekommt so viele Maps, wie zum Sieg der Serie nötig sind, der andere 0."
    return "Gewertet wird, was die Liga-Leitung einträgt."


def exit_sentence(rules: dict) -> str:
    if rules.get("exit_rule") == "all_for_opponents":
        return ("Tritt ein Team aus oder wird es disqualifiziert, zählt jedes seiner Spiele - auch die gespielten - als kampflos für den "
                "Gegner; das Team steht am Tabellenende.")
    return ("Scheidet ein Team vor der Hälfte seiner Spiele aus, werden seine Spiele annulliert; danach werden die offenen Spiele kampflos "
            "verloren gewertet und der Platz richtet sich nach den Punkten.")


def _table_lines(rules: dict) -> list[str]:
    if rules.get("allow_draws"):
        draws = "Eine Serie darf unentschieden enden." + (" Auch dann zählen die gewonnenen Maps." if _by_maps(rules) else "")
    else:
        draws = "Jede Serie hat einen Sieger - ein Remis gibt es nicht."
    both_out = "keine Punkte, keine Maps" if _by_maps(rules) else "Niederlagenpunkte, keine Maps"
    return [f"- Punkte: {points_sentence(rules)}.", f"- Remis: {draws}",
            f"- Bei Punktgleichheit entscheidet der Reihe nach: {tiebreakers_sentence(rules)}.",
            f"- Kampflos (Default-Win): {forfeit_sentence(rules)}",
            f"- Beide nicht erschienen: Beide Teams verlieren - {both_out}.",
            f"- Ausscheiden: {exit_sentence(rules)}"]


def render_table(data: dict, variant: str = MARKDOWN) -> str:
    lines = _table_lines(data)
    for row in data.get("divisions") or []:
        lines += ["", f"**Abweichend in {_cell(row.get('label'))}**", "", *_table_lines(row)]
    return "\n".join(lines)


async def build_table(db, league: dict, season: dict) -> dict:
    data = table_data(season, await divisions_of(db, season))
    return {"source": {key: data.get(key) for key in TABLE_KEYS}, "data": data}


# ---------------------------------------------------------------- Termine

def schedule_rules_of(season: dict) -> dict | None:
    """Die Terminregeln (D.1) der Season - ``None`` ohne das Feld; ein von Hand verbogener Wert zählt wie die Vorgaben."""
    raw = season.get("schedule_rules")
    if not isinstance(raw, dict):
        return None
    try:
        return normalize_schedule({key: value for key, value in raw.items() if key in SCHEDULE_DEFAULTS})
    except ScheduleProblem:
        return dict(SCHEDULE_DEFAULTS)


def schedule_data(season: dict) -> dict:
    from services.league_service import week_days

    weeks = week_days(season)
    first, last = (weeks[0][0], weeks[-1][1]) if weeks else (None, None)
    return {
        "weeks_total": int(season.get("weeks_total") or 0),
        "start_day": first.isoformat() if first else None, "end_day": last.isoformat() if last else None,
        "matchday_days": int(season.get("matchday_days") or 7),
        "weekday_from": first.weekday() if first else None, "weekday_to": weeks[0][1].weekday() if weeks else None,
        "default_weekday": season.get("default_match_weekday") if season.get("default_match_weekday") is not None else 6,
        "default_time": str(season.get("default_match_time") or "20:00"),
        "blocked_periods": [{"label": " ".join(str(row.get("label") or "").split()), "start_date": row.get("start_date"), "end_date": row.get("end_date")}
                            for row in season.get("blocked_periods") or [] if isinstance(row, dict)],
        "response_hours": season.get("match_schedule_response_hours") or None,
        "rules": schedule_rules_of(season),
        # Erinnerung „Ergebnis fehlt“ je Season abschaltbar (E.5, #1647) - ohne Feld an (Vorgabe).
        "result_reminder": result_reminder_on(season),
    }


def result_reminder_on(season: dict) -> bool:
    from services import league_reminder_rules

    return bool((league_reminder_rules.stored(season) or league_reminder_rules.defaults())["result_missing"])


def default_slot(data: dict) -> str:
    """„Sonntag, 20:00 Uhr“."""
    return f"{WEEKDAYS[int(data.get('default_weekday') or 0) % 7]}, {data.get('default_time') or '20:00'} Uhr"


def week_sentence(data: dict) -> str:
    """„7 Tage, Dienstag bis Montag“ bzw. „3 Tage“."""
    count = int(data.get("matchday_days") or 7)
    if data.get("weekday_from") is not None and data.get("weekday_to") is not None and count == 7:
        return f"{days(count)}, {WEEKDAYS[data['weekday_from']]} bis {WEEKDAYS[data['weekday_to']]}"
    return days(count)


def render_schedule(data: dict, variant: str = MARKDOWN) -> str:
    lines = []
    if data.get("start_day") and data.get("end_day"):
        lines.append(f"- Season: {data.get('weeks_total')} Spielwochen vom {day_label(data['start_day'])} bis {day_label(data['end_day'])}.")
    else:
        lines.append(f"- Season: {data.get('weeks_total')} Spielwochen.")
    lines.append(f"- Spielwoche: {week_sentence(data)}.")
    lines.append(f"- Standardtermin: {default_slot(data)} - gilt, wenn sich die Teams nicht anders einigen.")
    periods = data.get("blocked_periods") or []
    lines.append("- Sperrzeiten: " + (", ".join(_cell(period_label(row)) for row in periods) if periods else "keine") + ".")
    if data.get("response_hours"):
        lines.append(f"- Antwortfrist auf Terminvorschläge: {hours(data['response_hours'])}.")
    rules = data.get("rules")
    if rules:
        if rules.get("home_rule"):
            # Nur ein Termin in der Spielwoche gilt von selbst (Nr. 17, ``league_schedule.home_rule_at``) - wie die Matchseite es sagt.
            lines.append(f"- {home_rule_name(rules.get('home_rule_hours'))}: Ein unbeantworteter Terminvorschlag des Heimteams gilt nach "
                         f"{hours(rules.get('home_rule_hours') or SCHEDULE_DEFAULTS['home_rule_hours'])}, wenn er in der Spielwoche liegt.")
        else:
            lines.append(f"- {home_rule_name(rules.get('home_rule_hours'))}: aus - ohne Einigung gilt der Standardtermin.")
        if int(rules.get("reschedule_max") or 0) > 0:
            where = "in derselben Spielwoche" if rules.get("reschedule_same_week") else "auch in einer anderen Spielwoche"
            lines.append(f"- Verschiebung: höchstens {rules['reschedule_max']} je Spiel durch die Teams, Antrag spätestens "
                         f"{hours(rules.get('reschedule_notice_hours'))} vor dem Termin, der neue Termin {where}. Alles darüber entscheidet die Liga-Leitung.")
        else:
            lines.append("- Verschiebung: nur durch die Liga-Leitung.")
        if data.get("result_reminder", True):
            lines.append(f"- Ergebnis: Erinnerung {hours(rules.get('result_reminder_hours'))} nach dem Termin ohne Meldung, überfällig nach "
                         f"{hours(rules.get('result_overdue_hours'))}.")
        else:
            lines.append(f"- Ergebnis: ohne Meldung überfällig nach {hours(rules.get('result_overdue_hours'))}.")
    else:
        lines.append("- Verschiebung: Termine laufen über Terminvorschläge, Verschiebungen entscheidet die Liga-Leitung.")
    return "\n".join(lines)


async def build_schedule(db, league: dict, season: dict) -> dict:
    data = schedule_data(season)
    return {"source": {key: data.get(key) for key in ("start_day", "end_day", "default_weekday", "default_time", "response_hours")}, "data": data}


# ---------------------------------------------------------------- Spielberechtigung

async def id_field_labels(db, league: dict) -> list[str]:
    """Die Spiel-ID-Felder, die die Season verlangt - über die effektive ID-Quelle des Spiels (#2249)."""
    from services import league_roster

    game = await league_roster._game(db, league.get("game_id"))
    return [str(item.get("label") or item.get("key") or "") for item in league_roster.required_fields(game) if item.get("label") or item.get("key")]


async def platform_data(db, season: dict) -> dict | None:
    """Die Plattform je Season (#2270) im Klartext: Feld, erlaubte Plattformen, Crossplay, Eingabegerät und die Abweichungen je Liga N -
    ``None`` ohne jede Angabe."""
    block = await league_platform.season_block(db, season)
    if not block:
        return None
    rows = [{"label": row.get("label"), **row.get("values", {})} for row in block.get("divisions") or [] if row.get("differs")]
    return {"field": block.get("field_label"), **block.get("values", {}), "divisions": rows}


def _platform_extras(row: dict) -> str:
    """„ · Crossplay aus · Eingabegerät: Controller“ - nur, was festgelegt ist."""
    parts = []
    if row.get("crossplay"):
        parts.append(f"Crossplay {_cell(row['crossplay'])}")
    if row.get("input_device"):
        parts.append(f"Eingabegerät: {_cell(row['input_device'])}")
    return "".join(f" · {part}" for part in parts)


def _late_days(season: dict) -> int | None:
    from services import league_late

    closes, start = league_late.aware(season.get("application_closes_at")), league_late.aware(season.get("start_date"))
    if not season.get("application_opens_at") or not closes or not start or closes <= start:
        return None
    return league_late.late_days(season)


LATE_WORDS = ("Wer nach dem Start einer laufenden Staffel zugeteilt wird, spielt nur die noch offenen Spielwochen, ohne Nachholspiele "
              "für vergangene Wochen")


SOLO_SQUAD_WORDS = "Jede Person spielt für sich – Kaderregeln und Transfers gibt es in dieser Liga nicht."


def eligibility_data(season: dict, id_fields: list[str], platform: dict | None = None, *, solo: bool = False) -> dict:
    """``solo`` (#1629, P3): In der Solo-Liga ist der Kader die Person - ein Co-Team je Season, Wartezeit, Stichtag und Transfers gibt
    es nicht; die Daten tragen dann ``participant_kind: "solo"``. Team-Seasons: genau die Daten von vorher (keine neue Fassung nötig)."""
    from services.league_eligibility import rules_view

    rules = rules_view(season, solo=solo)
    return {
        **({"participant_kind": "solo"} if solo else {}),
        "min_age": rules.get("min_age") or 0,
        "one_team_per_season": bool(rules.get("one_team_per_season")),
        "new_player_wait_days": rules.get("new_player_wait_days") or 0,
        "roster_deadline": rules.get("roster_deadline") or None,
        "transfer_windows": [{"label": " ".join(str(row.get("label") or "").split()), "start_date": row.get("start_date"), "end_date": row.get("end_date")}
                             for row in rules.get("transfer_windows") or [] if isinstance(row, dict)],
        "entry_policy": season.get("entry_policy") or "all",
        # Nur mit Selbstanmeldung (Anmeldefenster): ``None`` sonst, dann keine Zeile. Ältere eingefrorene Fassungen tragen den Schlüssel nicht.
        "auto_accept": bool(season.get("application_auto_accept")) if season.get("application_opens_at") and season.get("application_closes_at") else None,
        # Nachmeldung (#2422, Nr. 183, 184): nur wenn das Fenster über den Start hinausgeht - ``None`` sonst, dann keine Zeile.
        "late_days": _late_days(season),
        "unique_game_ids": bool(rules.get("unique_game_ids")),
        "id_fields": list(id_fields),
        # Plattform je Season (#2270, ``platform_data``): ``None`` ohne jede Angabe, dann keine Zeile.
        "platform": platform or None,
    }


def render_eligibility(data: dict, variant: str = MARKDOWN) -> str:
    lines = [f"- Zulassung: {ENTRY_POLICY_WORDS.get(data.get('entry_policy'), ENTRY_POLICY_WORDS['all'])}."]
    if data.get("auto_accept") is not None:
        lines.append(f"- Annahme: {AUTO_ACCEPT_WORDS[bool(data['auto_accept'])]}.")
    if data.get("late_days") is not None:
        until = (f"bis {days(data['late_days'])} nach dem Season-Start" if data["late_days"]
                 else "nur bis zum Season-Start")
        lines.append(f"- Nachmeldung: {until}. {LATE_WORDS}.")
    if data.get("min_age"):
        lines.append(f"- Mindestalter: {data['min_age']} Jahre am Prüftag, laut Geburtsdatum im Profil.")
    else:
        lines.append("- Mindestalter: keine Vorgabe.")
    fields = data.get("id_fields") or []
    if fields:
        unique = " Jede Spiel-ID gilt nur einmal je Season." if data.get("unique_game_ids") else ""
        lines.append(f"- Spiel-IDs: Jeder Spieler hinterlegt im Profil {', '.join(_cell(name) for name in fields)}.{unique}")
    else:
        lines.append("- Spiel-IDs: Für dieses Spiel ist keine Spiel-ID vorgeschrieben.")
    platform = data.get("platform")
    if platform:
        # Plattform je Season (#2270): erlaubte Plattformen (mit dem Feld, in dem sie steht), Crossplay und Eingabegerät, je Liga N die Abweichung.
        field = f" (Feld „{_cell(platform['field'])}“)" if platform.get("field") else ""
        lines.append(f"- Plattform: {_cell(platform.get('platforms') or league_platform.EVERY_PLATFORM)}{field}{_platform_extras(platform)}.")
        for row in platform.get("divisions") or []:
            lines.append(f"- Abweichend in {_cell(row.get('label'))}: {_cell(row.get('platforms') or league_platform.EVERY_PLATFORM)}{_platform_extras(row)}.")
    if data.get("participant_kind") == "solo":
        # Solo-Liga (#1629, P3): Der Kader ist die Person - keine Zeilen zu Co-Team je Season, Wartezeit, Stichtag und Transfers.
        lines.append(f"- Kader: {SOLO_SQUAD_WORDS}")
        return "\n".join(lines)
    if data.get("one_team_per_season"):
        lines.append("- Ein Co-Team je Season: Eine Person steht in dieser Season nur in einem Co-Team; ein Wechsel geht nur als Transfer.")
    if data.get("new_player_wait_days"):
        lines.append(f"- Wartezeit: Neuzugänge nach dem Ende von Spielwoche 1 warten {days(data['new_player_wait_days'])} ab der Aufnahme, "
                     "nach einem Transfer immer.")
    else:
        lines.append("- Wartezeit: keine - Neuzugänge spielen sofort.")
    if data.get("roster_deadline"):
        lines.append(f"- Stichtag für den Kader: {day_label(data['roster_deadline'])} - danach warten Neue auf die Freigabe der Liga-Leitung.")
    if data.get("one_team_per_season"):
        windows = data.get("transfer_windows") or []
        if windows:
            lines.append("- Transferfenster: " + ", ".join(_cell(period_label(row)) for row in windows) + ".")
        else:
            lines.append("- Transfers: In dieser Season gibt es keine Transferfenster.")
    return "\n".join(lines)


async def build_eligibility(db, league: dict, season: dict) -> dict:
    data = eligibility_data(season, await id_field_labels(db, league), platform=await platform_data(db, season),
                            solo=league_participants.is_solo(league))
    return {"source": {key: data.get(key) for key in ("min_age", "new_player_wait_days", "roster_deadline", "entry_policy", "auto_accept", "id_fields", "platform",
                                                      "late_days")},
            "data": data}


# ---------------------------------------------------------------- Modi des Spiels (für Variablen und Auswahllisten)

def game_mode_labels(game: dict | None) -> dict[str, str]:
    return {row["mode"]: row["label"] for row in game_maps.game_modes(game)}


# ---------------------------------------------------------------- Veto (D.3, #1618)

NO_VETO = "*In dieser Season gibt es kein Veto – die Maps werden beim Ergebnis eingetragen.*"
TEAM_A_WORDS = {"home": "Team A ist das Heimteam laut Spielplan, Team B der Gast.", "draw": "Team A wird je Spiel vom System gelost."}
TEAM_A_SHORT = {"home": "das Heimteam laut Spielplan", "draw": "per Los je Spiel"}
PRESET_RULE = ("- Vorgabe der Woche: Wo die Schrittfolge es nennt, legt die Liga-Leitung die Map je Spielwoche fest. Sie gilt für alle Spiele "
               # „Spielwoche“ wie Nr. 125 (#2424, A6): Spielwoche N ist Spieltag N, ein verschobenes Spiel bleibt in seiner Woche.
               "dieser Spielwoche – auch für ein verschobenes –, niemand kann sie sperren oder wählen. Solange sie für eine Woche fehlt, "
               # Nr. 124, 127: Nach dem Nachtragen beginnt es erst, wenn beide Seiten bereit sind (``league_veto.set_ready``); im Notfall
               # startet die Leitung mit Pflichtgrund (``league_veto.lead_start``, #2424).
               "beginnt das Veto nicht; wird sie nachgetragen, beginnt es, sobald beide Teams „Bereit zum Veto“ getippt haben; im Notfall "
               "kann die Liga-Leitung es mit Grund starten.")
NO_PRESETS_YET = "noch keine eingetragen"


def veto_rules_of(season: dict) -> dict | None:
    """Die Veto-Vorlage (D.3) der Season - ``None`` ohne Feld, mit Veto aus oder ohne Schritte; ein von Hand verbogener Wert zählt wie aus."""
    raw = season.get("veto_rules")
    if not isinstance(raw, dict):
        return None
    try:
        rules = league_veto_rules.normalize(raw)
    except league_veto_rules.VetoProblem:
        return None
    return rules if rules["enabled"] and rules["steps"] else None


def veto_divisions(season: dict, divisions: list[dict] | None) -> list[dict]:
    """Die Ligen N mit eigenem Best of (Nr. 106): Die Vorlage belegt die Positionen der Season, dort läuft kein Veto
    (``league_veto.outlook`` → ``skipped``, „Was fehlt noch?“ warnt) - ``[{label, best_of}]``, sonst leer."""
    base = int(_effective(season, None).get("best_of") or 1)
    rows = []
    for division in divisions or []:
        best_of = int(_effective(season, division).get("best_of") or 1)
        if best_of != base:
            rows.append({"label": _division_label(division), "best_of": best_of})
    return rows


def veto_data(season: dict, game: dict | None, divisions: list[dict] | None = None) -> dict:
    """Die Daten des Bausteins: Team-A-Regel, Zeit je Schritt und die Schritte mit dem heutigen Namen des Modus, dazu die Ligen N ohne
    Veto (#2426) - ``{enabled: false}`` ohne Veto."""
    rules = veto_rules_of(season)
    if not rules:
        return {"enabled": False}
    labels = game_mode_labels(game)
    return {"enabled": True, "team_a": rules["team_a"], "step_seconds": int(rules["step_seconds"]),
            "steps": [{"kind": step["kind"], "mode": step["mode"], "mode_label": labels.get(step["mode"], step["mode"]), "team": step["team"],
                       "position": step["position"]} for step in rules["steps"]],
            "divisions": veto_divisions(season, divisions)}


# Anlage B (#2426, Nr. 100): je Schrittart Aktion, wer handelt und was der Schritt bewirkt - die Sätze entstehen beim Darstellen.
VETO_ACTIONS = {league_veto_rules.BAN: "Sperren (Ban)", league_veto_rules.PICK: "Wählen (Pick)", league_veto_rules.DECIDER: "Decider",
                league_veto_rules.PRESET: "Vorgabe der Woche"}
VETO_ACTORS = {league_veto_rules.DECIDER: "System", league_veto_rules.PRESET: "Liga-Leitung"}
VETO_HEAD = ["| Schritt | Modus | Aktion | Am Zug | Wirkung | Zeit |", "| ---: | --- | --- | --- | --- | --- |"]


def _veto_effect(step: dict) -> str:
    position = step.get("position")
    if step["kind"] == league_veto_rules.BAN:
        return "eine Map dieses Modus fällt weg"
    if step["kind"] == league_veto_rules.DECIDER:
        return f"die übrige Map wird Map {position}"
    if step["kind"] == league_veto_rules.PRESET:
        return f"Map {position}, je Spielwoche festgelegt"
    return f"Map {position} der Serie"


def _veto_row(index: int, step: dict, seconds: int) -> str:
    kind = step["kind"]
    system = kind in league_veto_rules.SYSTEM_KINDS
    actor = VETO_ACTORS.get(kind) or f"Team {step.get('team') or '?'}"
    return (f"| {index} | {_cell(step.get('mode_label') or step.get('mode') or '')} | {VETO_ACTIONS.get(kind, kind)} | {actor} "
            f"| {_veto_effect(step)} | {NOT_SET if system else f'{seconds} Sek.'} |")


def render_veto(data: dict, variant: str = MARKDOWN) -> str:
    """Anlage B (#2426): die Regeln zum Ablauf (Team A/B, Start, Zeit je Schritt, Zeitüberschreitung, keine Seitenwahl, Eingriffe der
    Leitung, mit Vorgabe der Woche der Bereit-Start), dann die Schrittfolge als Tabelle und die Ligen N ohne Veto. Ohne Vorlage ein Satz -
    steht der Baustein allein in einer Anlage, entfällt sie (``is_empty``)."""
    if not data.get("enabled") or not data.get("steps"):
        return NO_VETO
    seconds = int(data.get("step_seconds") or 60)
    kinds = {step.get("kind") for step in data["steps"]}
    system = [VETO_ACTIONS[kind] for kind in (league_veto_rules.DECIDER, league_veto_rules.PRESET) if kind in kinds]
    system_note = f" {' und '.join(system)} setzt das System ohne Wartezeit." if system else ""
    lines = [
        f"- Team A und B: {TEAM_A_WORDS.get(data.get('team_a'), TEAM_A_WORDS['home'])}",
        "- Start: Das Veto beginnt, sobald beide Teams eingecheckt sind; Map 1 folgt direkt danach.",
        f"- Zeit je Schritt: {seconds} Sekunden für das Team am Zug.{system_note}",
        "- Zeitüberschreitung: Nach Ablauf wählt das System zufällig aus den noch zulässigen Maps - nur aus solchen, mit denen sich die "
        "Serie noch vollständig bilden lässt.",
        # Nr. 92: keine Schrittart für die Seite - die Seiten ergeben sich im Spiel.
        "- Seitenwahl: keine - die Seiten ergeben sich im Spiel aus Heim und Gast.",
        # Nr. 107: ``league_veto.LEAD_ACTIONS``.
        "- Liga-Leitung: Sie wählt nie für ein Team; mit Grund kann sie das Veto pausieren, fortsetzen, einen Schritt zurücknehmen oder neu "
        "starten.",
    ]
    if league_veto_rules.preset_steps(data["steps"]):
        # Vorgabe der Woche (#2326, Nr. 122): welche Map es je Woche ist, steht nicht hier - die Variable ``veto.presets`` nennt sie.
        lines.append(PRESET_RULE)
    lines += ["", *VETO_HEAD, *[_veto_row(index, step, seconds) for index, step in enumerate(data["steps"], 1)]]
    # Ältere Fassungen tragen ``divisions`` nicht - dann keine Zeile (Nr. 106).
    divisions = data.get("divisions") or []
    if divisions:
        lines.append("")
    lines += [f"- Abweichend in {_cell(row.get('label'))}: Best of {row.get('best_of')} – dort gibt es kein Veto, die Maps werden beim "
              "Ergebnis eingetragen." for row in divisions]
    return "\n".join(lines)


def veto_is_empty(data: dict) -> bool:
    """Ohne Vorlage keine Anlage B (#2426): steht der Baustein allein in einer Anlage, entfällt sie."""
    return not data.get("enabled") or not data.get("steps")


def veto_presets_text(season: dict, game: dict | None, pool: dict | None) -> str | None:
    """Die Vorgaben der Woche in einem Satz für die Variable ``veto.presets`` (#2326): „Spielwoche 1: Hafen (Kontrolle); Spielwoche 2:
    Kai (Kontrolle)“ - ``None`` ohne Veto oder ohne Schritt „Vorgabe der Woche“, „noch keine eingetragen“ ohne Einträge. Genannt wird nur,
    was die Vorlage braucht und im Pool steht."""
    rules = veto_rules_of(season)
    modes = [step["mode"] for step in league_veto_rules.preset_steps((rules or {}).get("steps"))]
    if not modes:
        return None
    labels = {**league_veto_rules.pool_labels(pool), **game_mode_labels(game)}
    names = {mode: {item["map_id"]: item.get("name") for item in rows} for mode, rows in league_veto_rules.pool_maps(pool).items()}
    parts = []
    for row in league_veto_rules.presets_of(season.get("veto_presets")):
        name = (names.get(row["mode"]) or {}).get(row["map_id"])
        if row["mode"] in modes and name:
            parts.append(f"Spielwoche {row['week']}: {name} ({labels.get(row['mode']) or row['mode']})")
    return "; ".join(parts) or NO_PRESETS_YET


# ---------------------------------------------------------------- Wertung durch die Leitung (#2424, A7/A8)

def _preset_of(season: dict, key: str) -> int:
    from services.league_presets import PRESETS

    value = season.get(key)
    return int(PRESETS[key] if value in (None, "") else value)


def lead_rulings_data(season: dict) -> dict:
    """Die Fristen, die die beiden Sätze nennen - aus der Season, ohne Feld die Vorgabe (``league_presets``)."""
    return {"incident_answer_minutes": _preset_of(season, "incident_answer_minutes"),
            "moss_upload_hours": _preset_of(season, "moss_upload_hours")}


def render_lead_rulings(data: dict, variant: str = MARKDOWN) -> str:
    """Was das System nicht selbst wertet (Nr. 103, 109; Nr. 24 Einigung, sonst Leitung; Nr. 32 keine Automatik): die Schwelle der frühen
    Phase prüft es nicht (``league_incident_rules``: die Teams wählen „Neustart (frühe Phase)“), eine fehlende MOSS-Datei meldet es nur
    (``league_procedure_sweep``: „Gewertet wird nichts automatisch“)."""
    minutes = duration(int(data.get("incident_answer_minutes") or 0) * 60)
    return "\n".join([
        "- Abbruch in der frühen Phase: Ob eine Map noch in der frühen Phase abgebrochen wurde – in Modi mit Runden vor dem Beginn der "
        "ersten Runde, sonst vor dem ersten Punkt –, prüft das System nicht. Die Teams einigen sich über den gemeldeten Vorfall "
        f"(Vorschlag „Neustart (frühe Phase)“). Lehnt die Gegenseite ab oder antwortet sie nicht binnen {minutes}, wertet die "
        "Liga-Leitung von Hand.",
        f"- Fehlende MOSS-Datei: Kommt eine angeforderte MOSS-Datei nicht binnen {hours(data.get('moss_upload_hours'))}, meldet das "
        "System das der Liga-Leitung – gewertet wird nichts automatisch. Ob die Maps des Spielers als verloren gelten oder ein technisches "
        "Problem entschuldigt ist, entscheidet die Liga-Leitung von Hand; ebenso bei einer unvollständigen oder veränderten Datei.",
    ])


async def build_lead_rulings(db, league: dict, season: dict) -> dict:
    data = lead_rulings_data(season)
    return {"source": dict(data), "data": data}


async def build_veto(db, league: dict, season: dict) -> dict:
    data = veto_data(season, await game_of(db, league), await divisions_of(db, season))
    source = ({"team_a": data["team_a"], "step_seconds": data["step_seconds"],
               "steps": [{key: step[key] for key in ("kind", "mode", "team", "position")} for step in data["steps"]],
               "divisions": data["divisions"]}
              if data.get("enabled") else None)
    return {"source": {"veto_rules": source}, "data": data}
