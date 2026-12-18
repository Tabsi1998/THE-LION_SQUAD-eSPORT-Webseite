"""Ergebnis je Map mit Aufstellung in der Liga (docs/LIGA.md, Abschnitte 2, 5 und 6; #1650, Teile von #1617).

Bei Spielen einer Liga-Staffel (Turnier mit ``league_context``) meldet eine Seite die gespielten Maps: je Map Position,
Modus, Map aus dem geltenden Pool, Sieger, auf Wunsch die Punkte und ihre **eigene** Aufstellung. Die Gegenseite
bestätigt und ergänzt **ihre** Aufstellung. Ein Map-Veto gibt es nicht im System - die Maps werden beim Ergebnis aus dem
Pool erfasst.

Gespeichert wird am Spiel (``matches_v2``):

- ``games``: die geltenden Maps (``MatchGame``) - beim Bestätigen, durch die 48-h-Automatik oder die Turnierleitung,
- ``reports[].games``: die Sicht der jeweiligen Meldung bis zur Bestätigung,
- ``lineups_missing``: Seiten ohne Aufstellung (Bestätigung aus der App, Automatik),
- ``lineups``: die Teilnehmerliste je Seite, wenn die Staffel ``lineup_mode: series`` trägt (#2204) - einmal je Spiel, nicht je Map,
- ``lineup_user_ids``: alle Aufgestellten aus ``games``, ``lineups`` und offenen Meldungen - für die Doppel-Einsatz-Prüfung,
- ``map_pool_id``: der Pool, aus dem gemeldet wurde (beim ersten Melden, wenn leer).

Alle Prüfungen stehen hier und melden sich auf Deutsch (``LeagueGamesError``). Turniere ohne ``league_context``
berührt nichts davon - dort bleibt ``games`` unbeachtet.
"""

from __future__ import annotations

import contextlib
import math
from dataclasses import dataclass, field
from typing import Any

from services import league_eligibility, league_participants, league_result_rules, league_roster, map_pools
from services.match_audience import registrations_for_match, responsible_user_ids, roster_ids, teams_by_id, users_for
from services.matchday_schedule import matchday_number_of
from services.date_text import as_utc

APP_DETAIL = "Bitte im Web mit Maps und Aufstellung melden."
CONFIRM_DIFFERENT_DETAIL = (
    "Deine Maps, Modi oder Sieger weichen von der Meldung der Gegenseite ab. Wenn ihre Meldung "
    "nicht stimmt, bitte über „Problem melden“ Einspruch einlegen."
)
LINEUP_MISSING_TEXT = "Bitte Aufstellung im Web nachtragen."
# Teilnehmerliste einmal je Spiel (#2204): Staffeln ohne ``lineup_mode`` bleiben bei der Aufstellung je Map.
SERIES, PER_MAP = "series", "per_map"
SERIES_APP_DETAIL = "Bitte im Web mit Maps und Teilnehmerliste melden."
SERIES_MISSING_TITLE = "Teilnehmerliste fehlt noch"
SERIES_MISSING_TEXT = ("Das Ergebnis gilt. Bitte im Web eintragen, wer gespielt hat – das geht für Captain und Vertreter bis zum "
                       "Ablauf der Frist. Wer nicht auf der Liste steht, zählt nicht als Einsatz.")
NO_POOL_DETAIL = "Für diese Staffel ist noch kein Map-Pool hinterlegt – bitte die Turnierleitung fragen."
DEFAULT_AMEND_HOURS = 48
# Ein Spiel mit festem Ergebnis: seine Maps gelten, offene Meldungen nicht mehr (Doppel-Einsatz-Index).
DECIDED_STATUSES = {"completed", "forfeit"}
MAX_SCORE = 1_000_000


class LeagueGamesError(Exception):
    def __init__(self, detail: str, status_code: int = 422):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


def lineup_mode_of(tournament: dict | None) -> str:
    return SERIES if (tournament or {}).get("lineup_mode") == SERIES else PER_MAP


def is_league(tournament: dict | None) -> bool:
    """Liga-Spiel heißt: das Turnier ist eine Staffel (``league_context``). Alle anderen Turniere bleiben wie bisher."""
    return bool((tournament or {}).get("league_context"))


@dataclass
class LeagueSetup:
    tournament: dict
    stage: dict | None
    match: dict
    best_of: int
    team_size: int
    mode_order: list[str]
    pool: dict | None
    registrations: list[dict]
    rosters: dict[str, set[str]] = field(default_factory=dict)
    names: dict[str, str] = field(default_factory=dict)
    # Map-Wiederholung in einer Serie (#2096): "never", "other_mode" (Vorgabe) oder "always".
    map_repeat: str = "other_mode"
    # Spiel-ID je Season (#2108): Stand je Seite und Person (``league_roster.status`` mit dem Co-Team der Seite - der
    # Stichtag gilt je Co-Team) und der Kontext zum Festhalten.
    id_status: dict[str, dict[str, dict]] = field(default_factory=dict)
    roster: Any = None
    # Teilnehmerliste einmal je Spiel (#2204) und ihre Mindestzahl.
    lineup_mode: str = PER_MAP
    min_players: int = 1
    # Ergebnisregeln (C.3, #1617): Punkte je Map Pflicht und die Fotos am Spiel, auf die eine Map verweisen darf.
    scores_required: bool = False
    proof_ids: set[str] = field(default_factory=set)
    # Der Regelstand, mit dem geprüft wird: der der Staffel - beim Bestätigen der der Erstmeldung (``use_snapshot``).
    result_rules: dict = field(default_factory=dict)
    # Solo-Staffel (#1629, P3, S8): Jede Seite ist eine Person - aufgestellt wird sie automatisch, ohne Aufstellungsschritt.
    solo: bool = False

    def person_lineups(self) -> dict[str, list[str]]:
        """Solo: je Seite die Person selbst (ihr Kader) - nur, wenn sie spielberechtigt ist und das Konto noch besteht. Eine Seite, deren
        Person nicht spielen darf, fehlt hier und bleibt ohne Liste (``lineups_missing``). Team-Staffeln: leer, sie stellen selbst auf."""
        if not self.solo:
            return {}
        known = self.roster.people if self.roster else {}
        out = {}
        for reg_id in self.reg_ids:
            people = sorted(self.rosters.get(reg_id) or set())
            states = self.id_status.get(reg_id) or {}
            if people and all(user_id in known and (states.get(user_id) or {}).get("ok", False) for user_id in people):
                out[reg_id] = people
        return out

    def rule_snapshot(self) -> dict:
        """Was eine Meldung als ihren Regelstand festhält."""
        return {"result_rules": dict(self.result_rules), "scores_required": self.scores_required}

    def use_snapshot(self, held: dict) -> None:
        self.result_rules = dict(held.get("result_rules") or {})
        self.scores_required = bool(held.get("scores_required"))

    @property
    def is_series(self) -> bool:
        return self.lineup_mode == SERIES

    @property
    def app_detail(self) -> str:
        return SERIES_APP_DETAIL if self.is_series else APP_DETAIL

    @property
    def reg_ids(self) -> list[str]:
        """Die Seiten in der Reihenfolge der Plätze (Heim zuerst) - wie Überschrift und Spielplan. Die Datenbank liefert
        die Anmeldungen in beliebiger Reihenfolge; daraus kamen im Meldeformular vertauschte Sieger-Knöpfe (#2096)."""
        known = [reg["id"] for reg in self.registrations if reg.get("id")]
        slots = [slot.get("registration_id") for slot in self.match.get("slots") or [] if isinstance(slot, dict)]
        ordered = [reg_id for reg_id in slots if reg_id in known]
        return list(dict.fromkeys(ordered + known))

    @property
    def needed(self) -> int:
        return self.best_of // 2 + 1


def _positive_int(value, fallback: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return number if number >= 1 else fallback


def effective_mode_order(tournament: dict | None, pool: dict | None) -> list[str]:
    """Die Reihenfolge der Modi, die für dieses Spiel gilt (#2129): nur wenn der geltende Pool alle ihre Modi hat. Sonst
    wäre keine Meldung möglich - der Pool der Staffel wechselt beim Übertragen auch nach dem ersten Ergebnis, die
    Reihenfolge nicht; dann wählen die Teams den Modus frei. Ein festgehaltener Pool behält seine Reihenfolge."""
    order = [str(mode) for mode in (tournament or {}).get("game_mode_order") or [] if mode]
    known = {group["mode"] for group in _pool_modes(pool)}
    return order if not pool or set(order) <= known else []


async def setup(db, match: dict, tournament: dict | None = None, stage: dict | None = None) -> LeagueSetup | None:
    """Alles, was die Prüfung eines Liga-Spiels braucht - ``None``, wenn das Spiel zu keiner Staffel gehört."""
    from services.match_v2_results import result_best_of

    if tournament is None:
        tournament = await db.tournaments.find_one({"id": match.get("tournament_id")}, {"_id": 0})
    if not is_league(tournament):
        return None
    if stage is None and match.get("stage_id"):
        stage = await db.tournament_stages.find_one({"id": match["stage_id"]}, {"_id": 0})
    registrations = await registrations_for_match(db, match)
    teams = await teams_by_id(db, registrations)
    rosters = {
        reg["id"]: roster_ids(reg, teams.get(reg.get("team_id") or "")) for reg in registrations if reg.get("id")
    }
    everyone = set().union(*rosters.values()) if rosters else set()
    # Die eine Prüfung (#2204): über dem Stand der Spiel-ID liegen die Regeln der Season - ohne Regeln bleibt es der ID-Stand.
    eligibility = await league_eligibility.context_for_tournament(db, tournament, everyone, match=match)
    pool = await map_pools.effective_pool(db, tournament, stage=stage, match=match)
    return LeagueSetup(
        tournament=tournament,
        stage=stage,
        match=match,
        best_of=await result_best_of(db, match),
        team_size=_positive_int(tournament.get("team_size"), 1),
        mode_order=effective_mode_order(tournament, pool),
        pool=pool,
        registrations=registrations,
        rosters=rosters,
        names={
            reg["id"]: reg.get("display_name") or reg.get("ingame_name") or "Team"
            for reg in registrations
            if reg.get("id")
        },
        map_repeat=map_repeat_of(tournament),
        id_status={
            reg["id"]: league_eligibility.statuses(eligibility, rosters.get(reg["id"]) or set(), reg.get("squad_id"))
            for reg in registrations
            if reg.get("id")
        },
        roster=eligibility.roster if eligibility else None,
        lineup_mode=lineup_mode_of(tournament),
        # Solo (S8/S11): auf der Liste steht die Person selbst - immer genau eine, egal was an der Staffel steht.
        min_players=league_participants.solo_minimum(tournament, _positive_int(tournament.get("lineup_min_players"), 1)),
        scores_required=league_result_rules.scores_required(tournament),
        proof_ids=await league_result_rules.attached_proofs(db, match.get("id")),
        result_rules=league_result_rules.snapshot(tournament)["result_rules"],
        solo=league_participants.is_solo_staffel(tournament),
    )


# ---------------------------------------------------------------- Prüfen

MAP_REPEAT = ("never", "other_mode", "always")


def map_repeat_of(tournament: dict | None) -> str:
    """Wie oft eine Map in einer Serie vorkommen darf (Season-Vorgabe, an der Staffel) - fehlt sie, gilt
    „gleiche Map nur in anderem Modus“."""
    value = (tournament or {}).get("map_repeat")
    return value if value in MAP_REPEAT else "other_mode"


def _check_repeat(setup: LeagueSetup, games: list[dict], mode: str | None, map_id: str, label: str) -> None:
    """Dieselbe Map im selben Modus nur einmal je Serie (Vorgabe); bei „nie“ jede Map nur einmal, bei „immer“ frei."""
    if setup.map_repeat == "always":
        return
    for earlier in games:
        if earlier["map_id"] != map_id:
            continue
        name = earlier.get("map_name") or "Diese Map"
        if setup.map_repeat == "never":
            raise LeagueGamesError(f"{label}: {name} lief schon als Map {earlier['position']} – in dieser Serie "
                                   "kommt jede Map nur einmal vor.")
        if earlier.get("mode") == mode:
            where = f" ({earlier.get('mode_label')})" if earlier.get("mode_label") else ""
            raise LeagueGamesError(f"{label}: {name}{where} lief schon als Map {earlier['position']} – dieselbe Map "
                                   "im selben Modus nur einmal je Serie.")


def _pool_modes(pool: dict | None) -> list[dict]:
    return [group for group in (pool or {}).get("modes") or [] if group.get("mode")]


def _mode_label(pool: dict | None, mode: str | None) -> str:
    for group in (pool or {}).get("modes") or []:
        if group.get("mode") == mode:
            return group.get("label") or str(mode or "")
    return str(mode or "")


def _mode_icon(pool: dict | None, mode: str | None) -> str | None:
    """Das Symbol des Modus aus dem Pool (#2266) - Schnappschuss wie der Name, ``None`` ohne Symbol."""
    for group in (pool or {}).get("modes") or []:
        if mode and group.get("mode") == mode:
            return group.get("icon_url") or None
    return None


def _map_snapshot(pool: dict | None, mode: str | None, map_id: str) -> dict:
    for group in (pool or {}).get("modes") or []:
        if group.get("mode") == mode:
            for item in group.get("maps") or []:
                if item.get("map_id") == map_id:
                    return item
    return {}


def _score(value, label: str) -> int | float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise LeagueGamesError(f"{label}: Punkte bitte als Zahl angeben.")
    if not math.isfinite(number) or number < 0 or number > MAX_SCORE:
        raise LeagueGamesError(f"{label}: Punkte müssen zwischen 0 und {MAX_SCORE} liegen.")
    return int(number) if number == int(number) else number


def _person_or(setup: LeagueSetup, registration_id: str, raw) -> list:
    """Solo (S8): ohne Angabe steht die Person selbst da - geprüft wird sie trotzdem wie jede Aufstellung."""
    if setup.solo and not [item for item in raw or [] if str(item or "").strip()]:
        return sorted(setup.rosters.get(registration_id) or set())
    return raw


def _lineup(setup: LeagueSetup, registration_id: str, raw, label: str, position: int | None = None) -> list[str]:
    side = setup.names.get(registration_id, "Team")
    raw = _person_or(setup, registration_id, raw)
    ids = [str(item).strip() for item in raw or [] if str(item or "").strip()]
    if len(set(ids)) != len(ids):
        raise LeagueGamesError(f"{label}: jede Person steht nur einmal in der Aufstellung von {side}.")
    if len(ids) != setup.team_size:
        raise LeagueGamesError(f"{label}: die Aufstellung von {side} braucht genau {setup.team_size} Spieler.")
    roster = setup.rosters.get(registration_id) or set()
    if any(user_id not in roster for user_id in ids):
        raise LeagueGamesError(f"{label}: aufgestellt werden nur Spieler aus dem Kader von {side}.")
    # Spiel-ID je Season (#2108): neu aufstellbar ist nur, wer eine gültige ID hat (festgehalten oder im Profil). Wer
    # auf dieser Map schon in der gespeicherten Aufstellung der Seite steht, bleibt - sonst scheiterte jede Korrektur
    # der Turnierleitung an einem Altbestand (das Ergebnis-Fenster schickt die vorhandenen Aufstellungen mit).
    kept = _lined_up_before(setup, registration_id, position) if position else set()
    states = setup.id_status.get(registration_id) or {}
    for user_id in ids:
        state = states.get(user_id)
        if state and not state["ok"] and user_id not in kept:
            raise LeagueGamesError(f"{label}: {state['name']} kann nicht aufgestellt werden – {state['reason']}")
    return ids


def _listed_before(setup: LeagueSetup, registration_id: str) -> set[str]:
    """Wer auf der Teilnehmerliste dieser Seite schon steht: am Spiel, in ihrer letzten Meldung, im gehaltenen Ergebnis."""
    from services.v2_match_flows import latest_reports

    match = setup.match
    out = set((match.get("lineups") or {}).get(registration_id) or [])
    out.update((latest_reports(match.get("reports")).get(registration_id) or {}).get("lineup") or [])
    held = match.get("pending_result")
    if isinstance(held, dict):
        out.update((held.get("lineups") or {}).get(registration_id) or [])
    return out


def _participants(setup: LeagueSetup, registration_id: str, raw) -> list[str]:
    """Die Teilnehmerliste einer Seite prüfen - dieselbe Prüfung, die der Check-in nutzt (D.2)."""
    raw = _person_or(setup, registration_id, raw)
    try:
        return league_eligibility.check_participants(
            setup.id_status.get(registration_id) or {}, raw, minimum=setup.min_players,
            roster=setup.rosters.get(registration_id) or set(), side=setup.names.get(registration_id, "Team"),
            kept=_listed_before(setup, registration_id))
    except league_eligibility.EligibilityError as problem:
        raise LeagueGamesError(problem.detail, problem.status_code) from None


def with_series(games: list[dict] | None, lineups: dict | None) -> list[dict]:
    """Maps plus Teilnehmerliste als Eintrag ohne Map: So lesen Doppel-Einsatz, „beide Seiten“ und Festhalten beides gleich."""
    return [*(games or []), *([{"lineups": lineups}] if lineups else [])]


def participants(match: dict) -> list[str]:
    """Wer als Einsatz zählt (#2204, liest #2214): die geltende Teilnehmerliste, im Altbestand die Aufstellungen der Maps. Wer nicht
    darauf steht, zählt nicht."""
    ids: set[str] = set()
    for game in with_series(match.get("games"), match.get("lineups")):
        for lineup in (game.get("lineups") or {}).values():
            ids.update(user_id for user_id in lineup or [] if user_id)
    return sorted(ids)


def _lined_up_before(setup: LeagueSetup, registration_id: str, position: int) -> set[str]:
    """Wer auf dieser Map schon für diese Seite aufgestellt ist: in den Maps des Spiels, in der letzten Meldung je
    Seite und in einem gehaltenen Ergebnis."""
    from services.v2_match_flows import latest_reports

    match = setup.match
    sources = [match.get("games") or []]
    sources += [report.get("games") or [] for report in latest_reports(match.get("reports")).values()]
    held = match.get("pending_result")
    if isinstance(held, dict):
        sources.append(held.get("games") or [])
    out: set[str] = set()
    for games in sources:
        for game in games:
            if int(game.get("position") or 0) == int(position):
                out.update((game.get("lineups") or {}).get(registration_id) or [])
    return out


async def lock_lineup_ids(db, setup: LeagueSetup, games: list[dict] | None, registration_ids) -> None:
    """Nach einer **gespeicherten** Aufstellung (Meldung, Ergebnis, Nachtrag): die ID der Aufgestellten für die Season
    festhalten, wo noch keine festgehalten ist (#2108). Die Aufrufer rufen es erst nach dem Schreiben auf."""
    wanted = set(registration_ids or [])
    people = {
        user_id
        for game in games or []
        for reg_id, lineup in (game.get("lineups") or {}).items()
        if reg_id in wanted
        for user_id in lineup or []
    }
    await league_roster.lock_lineup(db, setup.roster, people, None)


def normalize_games(
    setup: LeagueSetup,
    items: list[dict],
    *,
    required_lineups: set[str] | frozenset = frozenset(),
    allowed_lineups: set[str] | frozenset = frozenset(),
    staff: bool = False,
    skip_rules: bool = False,
) -> list[dict]:
    """Die gemeldeten Maps nach dem Vertrag prüfen und in die gespeicherte Form bringen (``MatchGame``).

    ``items``: ``{position, mode, map_id, winner_registration_id, scores, lineups: {registration_id: [user_id]}}`` und die
    freiwilligen Zusatzfelder (C.3). ``required_lineups``: Seiten, deren Aufstellung jede Map haben muss; ``allowed_lineups``:
    Seiten, die eine haben dürfen (die eigene beim Melden, beide bei der Turnierleitung). ``staff``: die Leitung (darf eine Map
    zusprechen); ``skip_rules``: Ergebnisregel und Punktepflicht übergehen (nur Superadmin mit Grund, nie Best of)."""
    if not setup.pool:
        raise LeagueGamesError(NO_POOL_DETAIL)
    if not items:
        raise LeagueGamesError("Bitte mindestens eine Map eintragen.")
    if len(items) > setup.best_of:
        raise LeagueGamesError(f"Best of {setup.best_of}: höchstens {setup.best_of} Maps.")
    positions = sorted(int(item.get("position") or 0) for item in items)
    if positions != list(range(1, len(items) + 1)):
        raise LeagueGamesError("Die Maps brauchen die Positionen 1, 2, 3 … ohne Lücke.")
    sides = setup.reg_ids
    with_modes = bool(_pool_modes(setup.pool))
    # Veto (D.3, #1618): Die Captains melden die Maps, die das Veto festgelegt hat - die Leitung trägt über /result frei ein.
    planned = {} if staff else {int(row["position"]): row for row in setup.match.get("planned_games") or []
                                if isinstance(row, dict) and row.get("position")}
    games: list[dict] = []
    wins = {reg_id: 0 for reg_id in sides}
    for item in sorted(items, key=lambda row: int(row.get("position") or 0)):
        position = int(item["position"])
        label = f"Map {position}"
        mode = (str(item.get("mode") or "").strip() or None) if with_modes else None
        plan = planned.get(position)
        if plan and (str(item.get("map_id") or "").strip() != plan.get("map_id") or (mode or None) != (plan.get("mode") or None)):
            where = f" ({plan.get('mode_label')})" if plan.get("mode_label") else ""
            raise LeagueGamesError(f"{label}: laut Veto wird hier {plan.get('map_name') or 'eine andere Map'}{where} gespielt.")
        if with_modes:
            if not mode or mode not in {group["mode"] for group in _pool_modes(setup.pool)}:
                raise LeagueGamesError(f"{label}: bitte einen Modus aus dem Pool wählen.")
            if setup.mode_order:
                expected = setup.mode_order[(position - 1) % len(setup.mode_order)]
                if mode != expected:
                    raise LeagueGamesError(f"{label}: gespielt wird hier {_mode_label(setup.pool, expected)}.")
        map_id = str(item.get("map_id") or "").strip()
        if not map_pools.allowed(setup.pool, mode, map_id):
            where = f" für {_mode_label(setup.pool, mode)}" if mode else ""
            raise LeagueGamesError(f"{label}: diese Map ist im Pool{where} nicht freigegeben.")
        _check_repeat(setup, games, mode, map_id, label)
        winner = str(item.get("winner_registration_id") or "").strip()
        if winner not in sides:
            raise LeagueGamesError(f"{label}: bitte den Sieger der Map wählen.")
        if any(count >= setup.needed for count in wins.values()):
            raise LeagueGamesError(f"Nach Map {position - 1} stand der Sieger schon fest – keine weitere Map.")
        wins[winner] += 1
        scores_raw = item.get("scores") or {}
        if not isinstance(scores_raw, dict) or any(key not in sides for key in scores_raw):
            raise LeagueGamesError(f"{label}: Punkte gehören zu den beiden Seiten des Spiels.")
        scores = {key: _score(value, label) for key, value in scores_raw.items() if value is not None and value != ""}
        extras = _checked_extras(setup, item, mode, winner, scores, label, staff=staff, skip_rules=skip_rules)
        lineups_raw = item.get("lineups") or {}
        if not isinstance(lineups_raw, dict) or any(key not in allowed_lineups for key in lineups_raw):
            raise LeagueGamesError(f"{label}: eine Aufstellung gibt nur die eigene Seite an.")
        own_auto = setup.solo and not staff
        if own_auto:
            # Solo (S8): Die eigene Seite stellt automatisch die Person auf - darf sie nicht spielen, sagt die Prüfung es (422).
            lineups_raw = {**{key: [] for key in sorted(allowed_lineups)}, **lineups_raw}
        elif setup.solo:
            # Die Leitung (Review SOLLTE 2, wie in Team-Ligen): Eingetragen wird, wer spielen darf; die andere Seite bleibt ohne Liste.
            people = setup.person_lineups()
            lineups_raw = {**{key: people[key] for key in sorted(allowed_lineups) if key in people}, **lineups_raw}
        lineups = {key: _lineup(setup, key, value, label, position) for key, value in lineups_raw.items() if value or own_auto}
        for reg_id in required_lineups:
            if reg_id not in lineups:
                raise LeagueGamesError(f"{label}: bitte die eigene Aufstellung angeben ({setup.team_size} Spieler).")
        snapshot = _map_snapshot(setup.pool, mode, map_id)
        icon = _mode_icon(setup.pool, mode)
        games.append(
            {
                "position": position,
                "mode": mode,
                "mode_label": _mode_label(setup.pool, mode) if mode else None,
                # Symbol des Modus (#2266): nur wenn der Pool eines hält.
                **({"mode_icon_url": icon} if icon else {}),
                "map_id": map_id,
                "map_name": snapshot.get("name"),
                "map_image_url": snapshot.get("image_url"),
                "winner_registration_id": winner,
                "scores": scores,
                "lineups": lineups,
                **extras,
            }
        )
    if max(wins.values() or [0]) < setup.needed:
        raise LeagueGamesError(
            f"Best of {setup.best_of}: eine Seite braucht {setup.needed} gewonnene "
            f"{'Map' if setup.needed == 1 else 'Maps'}."
        )
    check_both_sides(setup, games, allowed_lineups)
    return games


def _checked_extras(setup: LeagueSetup, item: dict, mode: str | None, winner: str, scores: dict, label: str, *,
                    staff: bool, skip_rules: bool) -> dict:
    """Zusatzfelder und Ergebnisregel einer Map (C.3, #1617). Eine zugesprochene Map hat keine Punkte und keine Regel."""
    try:
        extras = league_result_rules.game_extras(item, label=label, sides=setup.reg_ids, staff=staff, proof_ids=setup.proof_ids)
        if extras.get("decision") == league_result_rules.AWARDED:
            if scores:
                raise league_result_rules.RuleProblem(f"{label}: Eine zugesprochene Map hat keine Punkte.")
        elif not skip_rules:
            loser = next((side for side in setup.reg_ids if side != winner), "")
            league_result_rules.check_map(league_result_rules.rule_for(setup.result_rules, mode), scores, winner, loser, label=label,
                                          names=setup.names, required=setup.scores_required)
    except league_result_rules.RuleProblem as problem:
        raise LeagueGamesError(problem.detail, problem.status_code) from None
    return extras


def derived_results(setup: LeagueSetup, games: list[dict]) -> list[dict]:
    """Das Ergebnis aus den Maps: Sieger auf Platz 1, ``score`` = gewonnene Maps je Seite."""
    wins = {reg_id: 0 for reg_id in setup.reg_ids}
    for game in games:
        wins[game["winner_registration_id"]] = wins.get(game["winner_registration_id"], 0) + 1
    ordered = sorted(wins.items(), key=lambda pair: -pair[1])
    return [
        {"registration_id": reg_id, "rank": index + 1, "score": count} for index, (reg_id, count) in enumerate(ordered)
    ]


def check_results(setup: LeagueSetup, games: list[dict], results: list[dict]) -> None:
    """Das gemeldete Ergebnis passt zu den Maps - Platz und gewonnene Maps je Seite."""
    expected = {row["registration_id"]: row for row in derived_results(setup, games)}
    given = {row.get("registration_id"): row for row in results or []}
    for reg_id, row in expected.items():
        other = given.get(reg_id) or {}
        score = other.get("score")
        if int(other.get("rank") or 0) != row["rank"] or score is None or float(score) != float(row["score"]):
            text = ":".join(str(item["score"]) for item in derived_results(setup, games))
            raise LeagueGamesError(f"Der Spielstand passt nicht zu den Maps – laut Maps steht es {text}.")


def same_outcome(first: list[dict] | None, second: list[dict] | None) -> bool:
    """Zwei Meldungen nennen dieselben Maps: Position, Modus, Map und Sieger (Punkte und Aufstellungen zählen nicht)."""

    def key(games):
        return [
            (g.get("position"), g.get("mode"), g.get("map_id"), g.get("winner_registration_id")) for g in games or []
        ]

    return key(first) == key(second)


def with_lineups(base: list[dict], other: list[dict] | None, registration_id: str) -> list[dict]:
    """Die Maps der Erstmeldung, ergänzt um die Aufstellung einer Seite aus einer zweiten Meldung."""
    by_position = {game.get("position"): game for game in other or []}
    out = []
    for game in base:
        lineups = dict(game.get("lineups") or {})
        lineup = ((by_position.get(game.get("position")) or {}).get("lineups") or {}).get(registration_id)
        if lineup:
            lineups[registration_id] = lineup
        out.append({**game, "lineups": lineups})
    return out


def missing_lineups(games: list[dict], registration_ids: list[str]) -> list[str]:
    """Seiten, denen in irgendeiner Map die Aufstellung fehlt."""
    return [
        reg_id for reg_id in registration_ids if any(reg_id not in (game.get("lineups") or {}) for game in games or [])
    ]


def _lineup_sources(match: dict) -> list[list[dict]]:
    """Welche Aufstellungen gerade gelten: steht ein Ergebnis fest (``results`` oder Status entschieden), nur ``games``
    des Spiels - auch leer, etwa nach „Nicht erschienen“ ohne Maps; sonst je Seite nur ihre letzte Meldung. Ein
    gehaltenes Ergebnis (10 Sekunden „Rückgängig“) zählt mit seinen Maps schon dazu."""
    from services.v2_match_flows import latest_reports

    if match.get("games") or match.get("results") or str(match.get("status") or "") in DECIDED_STATUSES:
        sources = [with_series(match.get("games"), match.get("lineups"))]
    else:
        sources = [with_series(report.get("games"), {key: report["lineup"]} if report.get("lineup") else None)
                   for key, report in latest_reports(match.get("reports")).items()]
    held = match.get("pending_result")
    if isinstance(held, dict) and (held.get("games") or held.get("lineups")):
        sources.append(with_series(held.get("games"), held.get("lineups")))
    return sources


def lineup_union(match: dict) -> list[str]:
    """Alle geltenden Aufgestellten (``_lineup_sources``) - der Index für den Doppel-Einsatz."""
    ids: set[str] = set()
    for games in _lineup_sources(match):
        for game in games:
            for lineup in (game.get("lineups") or {}).values():
                ids.update(user_id for user_id in lineup or [] if user_id)
    return sorted(ids)


def _sides_of(match: dict, user_id: str) -> set[str]:
    return _sides_by_person(_lineup_sources(match)).get(user_id, set())


def _sides_by_person(sources: list[list[dict]]) -> dict[str, set[str]]:
    """Je Person die Seiten, für die sie in diesen Maps aufgestellt ist."""
    sides: dict[str, set[str]] = {}
    for games in sources:
        for game in games:
            for reg_id, lineup in (game.get("lineups") or {}).items():
                for user_id in lineup or []:
                    if user_id:
                        sides.setdefault(user_id, set()).add(reg_id)
    return sides


def check_both_sides(setup: LeagueSetup, games: list[dict], own_sides) -> None:
    """Dieselbe Person steht nie auf beiden Seiten desselben Spiels (#2202) - über alle Maps. ``own_sides``: die Seiten, deren
    Aufstellung ``games`` neu setzt; für die anderen zählt, was am Spiel gilt (etwa die Meldung der Gegenseite beim
    Bestätigen). Altbestand: Wer dort schon auf beiden Seiten steht, hält keine Korrektur auf - sonst käme ein altes Spiel
    nicht mehr aus diesem Stand heraus; das Protokoll hält es fest (``log_both_sides_kept``)."""
    fresh, _kept = _on_both_sides(setup, games, own_sides)
    if fresh:
        user_id, sides = fresh[0]
        state = next((setup.id_status[side][user_id] for side in sides if user_id in setup.id_status.get(side, {})), None)
        name = (state or {}).get("name") or "Eine Person"
        raise LeagueGamesError(f"{name} steht schon in der Aufstellung der anderen Seite – dieselbe Person spielt nie "
                               "auf beiden Seiten eines Spiels.")


def _on_both_sides(setup: LeagueSetup, games: list[dict], own_sides) -> tuple[list[tuple[str, set[str]]], list[str]]:
    """Wer danach auf beiden Seiten stünde: neu dazugekommen (mit den neuen Seiten) und schon vorher so gespeichert."""
    stored = _sides_by_person(_lineup_sources(setup.match))
    own = set(own_sides)
    fresh, kept = [], []
    for user_id, sides in sorted(_sides_by_person([games]).items()):
        if sides & own and len(sides | (stored.get(user_id, set()) - own)) > 1:
            if len(stored.get(user_id, set())) > 1:
                kept.append(user_id)
            else:
                fresh.append((user_id, sides))
    return fresh, kept


async def log_both_sides_kept(db, setup: LeagueSetup, games: list[dict] | None, own_sides, actor_id: str | None) -> None:
    """Protokoll, wenn eine Korrektur Altbestand auf beiden Seiten durchlässt - nur die Zahl, ohne Personen. ``setup.match``
    ist der Stand vor dem Schreiben."""
    from models import new_id, now_utc

    _fresh, kept = _on_both_sides(setup, games or [], own_sides)
    if kept:
        await db.audit_logs.insert_one({
            "id": new_id(),
            "action": "match.lineup.both_sides_kept",
            "target_id": setup.match.get("tournament_id"),
            "actor_id": actor_id,
            "data": {"match_id": setup.match.get("id"), "people": len(kept)},
            "created_at": now_utc().isoformat(),
        })


async def check_double_use(db, setup: LeagueSetup, games: list[dict], registration_ids: set[str] | list[str]) -> None:
    """Kein Doppel-Einsatz: dieselbe Person steht am selben Spieltag in Staffeln derselben Season nicht in den
    Aufstellungen zweier Anmeldungen (``lineup_user_ids``-Index). Verglichen wird nur unter Staffeln derselben Art (#2404, H2): Im
    K.-o. ist die Nummer die Runde - wer an Spieltag 1 gespielt hat, darf in Playoff-Runde 1 spielen."""
    season_id = (setup.tournament.get("league_context") or {}).get("season_id")
    kind = (setup.tournament.get("league_context") or {}).get("kind")
    matchday = matchday_number_of(setup.match)
    if not season_id or not matchday:
        return
    own_side_of = {}
    for game in games:
        for reg_id, lineup in (game.get("lineups") or {}).items():
            if reg_id in registration_ids:
                for user_id in lineup or []:
                    own_side_of[user_id] = reg_id
    if not own_side_of:
        return
    tournament_ids = [
        row["id"]
        for row in await db.tournaments.find({"league_context.season_id": season_id, "league_context.kind": kind}, {"_id": 0, "id": 1}).to_list(200)
        if row.get("id")
    ]
    others = await db.matches_v2.find(
        {
            "tournament_id": {"$in": tournament_ids},
            "id": {"$ne": setup.match.get("id")},
            "lineup_user_ids": {"$in": sorted(own_side_of)},
        },
        {"_id": 0},
    ).to_list(200)
    for other in others:
        if matchday_number_of(other) != matchday:
            continue
        for user_id, reg_id in own_side_of.items():
            if _sides_of(other, user_id) - {reg_id}:
                person = (
                    await users_for(db, [user_id], {"_id": 0, "id": 1, "display_name": 1, "username": 1}) or [{}]
                )[0]
                name = person.get("display_name") or person.get("username") or "Eine Person"
                raise LeagueGamesError(
                    f"{name} steht an diesem Spieltag schon in der Aufstellung eines anderen Teams "
                    "– jede Person spielt je Spieltag nur für ein Team.",
                    409,
                )


async def refresh_lineup_index(db, match_id: str) -> None:
    """``lineup_user_ids`` nach dem Stand am Spiel neu setzen (nach Meldung, Ergebnis, Nachtrag, Rückgängig)."""
    match = await db.matches_v2.find_one(
        {"id": match_id}, {"_id": 0, "games": 1, "lineups": 1, "reports": 1, "results": 1, "status": 1, "pending_result": 1}
    )
    if not match:
        return
    ids = lineup_union(match)
    if ids:
        await db.matches_v2.update_one({"id": match_id}, {"$set": {"lineup_user_ids": ids}})
    else:
        await db.matches_v2.update_one({"id": match_id}, {"$unset": {"lineup_user_ids": ""}})


async def remember_pool(db, setup: LeagueSetup) -> None:
    """Beim ersten Melden mit Maps hält das Spiel den Pool fest, aus dem gemeldet wurde (#1616)."""
    if setup.pool and setup.pool.get("id") and not setup.match.get("map_pool_id"):
        await db.matches_v2.update_one(
            {"id": setup.match["id"], "map_pool_id": None}, {"$set": {"map_pool_id": setup.pool["id"]}}
        )


PERSON_BLOCKED_TITLE = "Spieler nicht spielberechtigt"


async def _tell_lead_person_blocked(db, match: dict, tournament: dict, registrations: list[dict]) -> None:
    """Solo (Review MUSS 1): Das Ergebnis gilt, eine Person durfte dabei nicht spielen und steht ohne Einsatz da. Nachtragen kann im
    Web niemand etwas - die Leitung hört davon (Nachricht an „Ergebnisse“/„Spiele betreuen“, Protokoll) und entscheidet."""
    from models import new_id, now_utc
    from services.league_permissions import staff_user_ids
    from services.user_notifications import create_user_notification

    names = ", ".join(reg.get("display_name") or "Spieler" for reg in registrations)
    verb = "war" if len(registrations) == 1 else "waren"
    label = match.get("round_name") or match.get("matchday_label") or "ein Spiel"
    body = (f"{tournament.get('title') or 'Liga'} · {label}: {names} {verb} beim Ergebnis nicht spielberechtigt und "
            f"{'steht' if len(registrations) == 1 else 'stehen'} ohne Einsatz da. Das Ergebnis gilt – bitte prüfen und bei Bedarf "
            "korrigieren oder kampflos werten.")
    # Einmal je Spiel und Seite - wie die Nachricht (``dedupe_key``): ein zweiter Lauf protokolliert nicht noch einmal.
    blocked = sorted(reg["id"] for reg in registrations if reg.get("id"))
    logged = {reg_id for row in await db.audit_logs.find(
        {"action": "match.lineup.person_blocked", "data.match_id": match.get("id")}, {"_id": 0, "data": 1}).to_list(50)
        for reg_id in (row.get("data") or {}).get("registration_ids") or []}
    fresh = [reg_id for reg_id in blocked if reg_id not in logged]
    if fresh:
        await db.audit_logs.insert_one({
            "id": new_id(), "action": "match.lineup.person_blocked", "target_id": match.get("tournament_id"), "actor_id": None,
            "data": {"match_id": match.get("id"), "registration_ids": fresh}, "created_at": now_utc().isoformat(),
        })
    league_id = (tournament.get("league_context") or {}).get("league_id")
    for user_id in sorted(await staff_user_ids(db, league_id, ("results", "matches"))):
        await create_user_notification(
            user_id, PERSON_BLOCKED_TITLE, body, url=f"/matches/{match.get('id')}", kind="match_result",
            meta={"match_id": match.get("id"), "tournament_id": match.get("tournament_id"), "reason": "solo_person_blocked",
                  "dedupe_key": f"solo-person-blocked:{match.get('id')}:{user_id}"},
        )


async def tell_missing_lineups(db, match: dict, registration_ids: list[str]) -> None:
    """Wer ohne Aufstellung bestätigt hat (App, Automatik), wird gebeten, sie im Web nachzutragen."""
    from services.user_notifications import create_user_notification

    if not registration_ids:
        return
    registrations = [reg for reg in await registrations_for_match(db, match) if reg.get("id") in set(registration_ids)]
    tournament = await db.tournaments.find_one({"id": match.get("tournament_id")}, {"_id": 0, "title": 1, "lineup_mode": 1, "team_mode": 1,
                                                                                  "league_context": 1}) or {}
    if league_participants.is_solo_staffel(tournament):
        await _tell_lead_person_blocked(db, match, tournament, registrations)
        return
    label = match.get("round_name") or match.get("matchday_label") or "dein Spiel"
    series = lineup_mode_of(tournament) == SERIES
    for user in await users_for(db, await responsible_user_ids(db, registrations)):
        await create_user_notification(
            user["id"],
            SERIES_MISSING_TITLE if series else "Aufstellung fehlt noch",
            f"{tournament.get('title') or 'Liga'} · {label}: {SERIES_MISSING_TEXT if series else LINEUP_MISSING_TEXT}",
            url=f"/matches/{match.get('id')}",
            kind="match_result",
            meta={
                "match_id": match.get("id"),
                "tournament_id": match.get("tournament_id"),
                "reason": "lineup_missing",
                "dedupe_key": f"lineup-missing:{match.get('id')}:{user['id']}",
            },
        )
        if series:
            from services.league_mail import send_league_mail

            await send_league_mail(db, user["id"], SERIES_MISSING_TITLE, f"{tournament.get('title') or 'Liga'} · {label}: {SERIES_MISSING_TEXT}",
                                   f"/matches/{match.get('id')}", f"lineup-missing:{match.get('id')}:{user['id']}:mail")


# ---------------------------------------------------------------- Melden und Bestätigen


async def prepare_report(
    db, setup: LeagueSetup, raw_games: list[dict] | None, own_registration_id: str, results: list[dict],
    lineup: list[str] | None = None, photo_id: str | None = None,
) -> tuple[list[dict] | None, list[str] | None]:
    """Eine Meldung eines Liga-Spiels prüfen. Mit Maps: alles nach dem Vertrag, die eigene Aufstellung je Map oder - mit
    ``lineup_mode: series`` - die Teilnehmerliste der eigenen Seite, passend zur Meldung der Gegenseite (sonst 409 mit Hinweis auf
    Einspruch). Ohne Maps (die App): nur als Bestätigung einer vorhandenen Meldung mit gleichem Stand - sonst 422 „Bitte im Web mit
    Maps und Aufstellung melden“. Liefert Maps und Liste."""
    from services.v2_match_flows import latest_reports, reports_conflict

    others = [
        report for key, report in latest_reports(setup.match.get("reports")).items() if key != own_registration_id
    ]
    other = others[-1] if others else None
    if photo_id:
        # Das Foto dieser Meldung hängt die Route gleich an - eine Map darf schon darauf verweisen (C.3).
        setup.proof_ids = {*setup.proof_ids, photo_id}
    if other and other.get("games"):
        # Es gilt die Regel der Erstmeldung (C.3) - wie bei der App-Bestätigung und der 48-h-Automatik, die ihre Maps übernehmen.
        setup.use_snapshot(league_result_rules.snapshot_of(other))
    raw_games = _scores_from_other(setup, raw_games, other)
    if raw_games and setup.is_series:
        games = normalize_games(setup, [{**game, "lineups": {}} for game in raw_games])
        check_results(setup, games, results)
        if other and other.get("games") and not same_outcome(other["games"], games):
            raise LeagueGamesError(CONFIRM_DIFFERENT_DETAIL, 409)
        ids = _participants(setup, own_registration_id, lineup)
        listed = with_series(None, {own_registration_id: ids})
        check_both_sides(setup, listed, {own_registration_id})
        await check_double_use(db, setup, listed, {own_registration_id})
        return games, ids
    if raw_games:
        items = [
            {**game, "lineups": {own_registration_id: game.get("lineup")} if game.get("lineup") else {}}
            for game in raw_games
        ]
        games = normalize_games(
            setup, items, required_lineups={own_registration_id}, allowed_lineups={own_registration_id}
        )
        check_results(setup, games, results)
        if other and other.get("games") and not same_outcome(other["games"], games):
            raise LeagueGamesError(CONFIRM_DIFFERENT_DETAIL, 409)
        await check_double_use(db, setup, games, {own_registration_id})
        return games, None
    if not other or not other.get("games"):
        raise LeagueGamesError(setup.app_detail)
    if reports_conflict([other, {"registration_id": own_registration_id, "results": results}]):
        raise LeagueGamesError(setup.app_detail)
    if setup.solo:
        # Solo (Review MUSS 1): Bestätigen aus der App heißt mitspielen - eine Person, die nicht spielen darf, bestätigt nicht (422 mit
        # ihrem Grund, wie beim Check-in). Die Liste trägt danach das Bestätigen selbst ein (``with_people_lineups``).
        _participants(setup, own_registration_id, None)
    return None, None


def _scores_from_other(setup: LeagueSetup, raw_games: list[dict] | None, other: dict | None) -> list[dict] | None:
    """Bestätigen ohne Punkte (C.3): Es zählen ohnehin die Punkte der ersten Meldung - mit Regeln oder Punktepflicht prüft der
    Server daher mit ihnen, sonst scheiterte jede Bestätigung. Ohne Regeln bleibt die Meldung, wie sie kam."""
    if not raw_games or not (other or {}).get("games") or not (setup.scores_required or setup.result_rules):
        return raw_games
    theirs = {game.get("position"): game.get("scores") or {} for game in other["games"]}
    out = []
    for game in raw_games:
        own = {key: value for key, value in (game.get("scores") or {}).items() if value is not None and value != ""}
        out.append(game if own or not theirs.get(game.get("position")) else {**game, "scores": dict(theirs[game.get("position")])})
    return out


def consensus_games(reports: list[dict] | None, registration_ids: list[str]) -> tuple[list[dict] | None, list[str]]:
    """Die geltenden Maps aus zwei übereinstimmenden Meldungen: die Maps der früheren Meldung, ergänzt um die
    Aufstellung der späteren; dazu die Seiten, denen noch eine Aufstellung fehlt."""
    from services.v2_match_flows import latest_reports

    latest = latest_reports(reports)
    order = {id(report): index for index, report in enumerate(reports or [])}
    ranked = sorted(latest.items(), key=lambda pair: order.get(id(pair[1]), 0))
    base = next(((key, report) for key, report in ranked if report.get("games")), None)
    if not base:
        return None, []
    games = [dict(game) for game in base[1]["games"]]
    for key, report in ranked:
        if key != base[0] and report.get("games"):
            games = with_lineups(games, report["games"], key)
    return games, missing_lineups(games, registration_ids)


def consensus_lineups(reports: list[dict] | None, registration_ids: list[str]) -> tuple[dict[str, list[str]], list[str]]:
    """Die Teilnehmerlisten aus den letzten Meldungen je Seite - dazu die Seiten, denen eine fehlt (Bestätigung aus der App)."""
    from services.v2_match_flows import latest_reports

    latest = latest_reports(reports)
    lineups = {reg_id: latest[reg_id]["lineup"] for reg_id in registration_ids if (latest.get(reg_id) or {}).get("lineup")}
    return lineups, missing_participants(lineups, registration_ids)


def missing_participants(lineups: dict | None, registration_ids: list[str]) -> list[str]:
    return [reg_id for reg_id in registration_ids if not (lineups or {}).get(reg_id)]


def with_people_lineups(people: dict[str, list[str]], games: list[dict] | None, lineups: dict | None,
                        registration_ids: list[str]) -> tuple[list[dict] | None, dict | None, list[str] | None]:
    """Solo (#1629, P3, S8): Fehlt einer Seite die Aufstellung (Bestätigung aus der App, 48-h-Automatik), ist es die Person selbst -
    je Map bzw. auf der Teilnehmerliste (``lineups`` nicht ``None``). ``people``: je Seite die Person (``person_lineups``); leer heißt
    Team-Staffel, dann bleibt alles, wie es kam (``None`` als fehlende Seiten: der Aufrufer rechnet selbst)."""
    if not people:
        return games, lineups, None
    if lineups is not None:
        filled = {**people, **lineups}
        return games, filled, missing_participants(filled, registration_ids)
    filled_games = [{**game, "lineups": {**people, **(game.get("lineups") or {})}} for game in games] if games is not None else None
    return filled_games, lineups, missing_lineups(filled_games or [], registration_ids) if filled_games is not None else None


def admin_games(setup: LeagueSetup, raw_games: list[dict], results: list[dict], *,
                skip_rules: bool = False) -> tuple[list[dict], list[str]]:
    """Maps der Turnierleitung (Eintragen oder Korrektur): Aufstellungen beider Seiten, je Seite freiwillig."""
    sides = set(setup.reg_ids)
    games = normalize_games(setup, raw_games, allowed_lineups=sides, staff=True, skip_rules=skip_rules)
    check_results(setup, games, results)
    return games, missing_lineups(games, setup.reg_ids)


def admin_series(setup: LeagueSetup, raw_games: list[dict], raw_lineups: dict | None, results: list[dict], *,
                 skip_rules: bool = False) -> tuple[list[dict], dict[str, list[str]], list[str]]:
    """Dasselbe mit Teilnehmerliste (#2204): die Maps ohne Aufstellung, dazu die Listen beider Seiten, je Seite freiwillig."""
    sides = set(setup.reg_ids)
    if not isinstance(raw_lineups or {}, dict) or any(key not in sides for key in raw_lineups or {}):
        raise LeagueGamesError("Eine Teilnehmerliste gehört zu einer der beiden Seiten des Spiels.")
    games = normalize_games(setup, [{**game, "lineups": {}} for game in raw_games], staff=True, skip_rules=skip_rules)
    check_results(setup, games, results)
    # Solo (S8): Die Listen sind die Personen selbst - die Leitung muss sie nicht eintragen. Wer nicht spielen darf, bleibt ohne Liste
    # in ``missing`` (Review SOLLTE 2, wie in Team-Ligen); eine fremde Person bleibt 422.
    raw_lineups = {**setup.person_lineups(), **(raw_lineups or {})} if setup.solo else raw_lineups
    lineups = {key: _participants(setup, key, value) for key, value in (raw_lineups or {}).items() if value}
    check_both_sides(setup, with_series(None, lineups), sides)
    return games, lineups, missing_participants(lineups, setup.reg_ids)


# ---------------------------------------------------------------- Aufstellung nachtragen


AMEND_CLOSED_DETAIL = "Die Frist zum Nachtragen ist vorbei – ändern kann die Aufstellung jetzt nur die Turnierleitung."
SERIES_AMEND_CLOSED = "Die Frist zum Nachtragen ist vorbei – die Liga-Leitung hat den Fall bekommen. Das Ergebnis bleibt gültig."
REASON_MIN_LENGTH = 5


def _parse_moment(value):
    """Ein gespeicherter Zeitpunkt in UTC - ohne Zone gilt die Wiener Uhr (#1568, ``date_text.as_utc``)."""
    return as_utc(value)


def amend_deadline(setup: LeagueSetup):
    """Bis wann die Seiten ihre Aufstellung nachtragen: ``lineup_amend_hours`` nach dem Ergebnis (Vorgabe 48 h). Zeit in
    einer Sperrzeit zählt nicht mit (#2096) - wie bei Termin- und Bestätigungsfristen; ohne Sperrzeiten genau
    Ergebnis + Stunden."""
    return amend_deadline_for(setup.tournament, setup.match)


def amend_deadline_for(tournament: dict | None, match: dict):
    """Dieselbe Frist ohne vollen Aufbau - für die Aufgabe „Aufstellung nachtragen“ auf der Startseite (#2110)."""
    from services.matchday_schedule import response_deadline

    done = _parse_moment(match.get("completed_at"))
    if not done:
        return None
    tournament = tournament or {}
    return response_deadline(tournament, done, _positive_int(tournament.get("lineup_amend_hours"), DEFAULT_AMEND_HOURS), rests=True)


async def amend_participants(
    db, setup: LeagueSetup, lineup: list[str] | None, *, registration_id: str, actor_id: str, staff: bool, reason: str | None
) -> dict:
    """Die Teilnehmerliste einer Seite nachtragen (#2204): Captain oder Vertreter bis ``lineup_amend_hours`` ab der Bestätigung, danach
    die Leitung - sie immer mit Grund. Das Ergebnis bleibt unberührt."""
    from models import new_id, now_utc

    match = setup.match
    if not match.get("games"):
        raise LeagueGamesError("Für dieses Spiel steht noch kein Ergebnis fest – die Liste kommt mit der Meldung.", 409)
    if registration_id not in setup.reg_ids:
        raise LeagueGamesError("Diese Seite spielt in diesem Spiel nicht.")
    reason_text = (reason or "").strip()
    if staff:
        if len(reason_text) < REASON_MIN_LENGTH:
            raise LeagueGamesError(f"Bitte einen Grund angeben (mindestens {REASON_MIN_LENGTH} Zeichen).")
    else:
        deadline = amend_deadline(setup)
        if deadline and now_utc() > deadline:
            raise LeagueGamesError(SERIES_AMEND_CLOSED, 409)
    ids = _participants(setup, registration_id, lineup)
    listed = with_series(None, {registration_id: ids})
    check_both_sides(setup, listed, {registration_id})
    await check_double_use(db, setup, listed, {registration_id})
    current = match.get("lineups")
    lineups = {**(current or {}), registration_id: ids}
    missing = missing_participants(lineups, setup.reg_ids)
    change: dict = {"$set": {"lineups": lineups, "lineups_missing": missing, "updated_at": now_utc().isoformat()}}
    if not missing:
        change["$unset"] = {"lineup_overdue_at": ""}
    stored = await db.matches_v2.update_one({"id": match["id"], "lineups": current}, change)
    if not stored.matched_count:
        raise LeagueGamesError("Das Spiel hat sich gerade geändert – bitte neu laden und noch einmal speichern.", 409)
    await lock_lineup_ids(db, setup, listed, {registration_id})
    await refresh_lineup_index(db, match["id"])
    await log_both_sides_kept(db, setup, listed, {registration_id}, actor_id)
    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": "match.lineup.amend",
        "target_id": match.get("tournament_id"),
        "actor_id": actor_id,
        "data": {"match_id": match["id"], "registration_id": registration_id, "by_staff": staff, "people": len(ids),
                 **({"reason": reason_text} if reason_text else {})},
        "created_at": now_utc().isoformat(),
    })
    return await db.matches_v2.find_one({"id": match["id"]}, {"_id": 0})


async def amend_lineups(
    db, setup: LeagueSetup, items: list[dict], *, registration_id: str, actor_id: str, staff: bool, reason: str | None
) -> dict:
    """Die Aufstellung einer Seite je Map nachtragen oder ändern (``PUT /api/matches/{id}/lineups``). Die Seiten bis
    ``lineup_amend_hours`` nach dem Ergebnis, danach nur die Turnierleitung - sie immer mit Grund."""
    from models import new_id, now_utc

    match = setup.match
    games = match.get("games") or []
    if not games:
        raise LeagueGamesError(
            "Für dieses Spiel stehen die Maps noch nicht fest – die Aufstellung kommt mit der Meldung.", 409
        )
    if registration_id not in setup.reg_ids:
        raise LeagueGamesError("Diese Seite spielt in diesem Spiel nicht.")
    reason_text = (reason or "").strip()
    if staff:
        if len(reason_text) < REASON_MIN_LENGTH:
            raise LeagueGamesError(f"Bitte einen Grund angeben (mindestens {REASON_MIN_LENGTH} Zeichen).")
    else:
        deadline = amend_deadline(setup)
        if deadline and now_utc() > deadline:
            raise LeagueGamesError(AMEND_CLOSED_DETAIL, 409)
    wanted = {int(item.get("position") or 0): item.get("lineup") for item in items}
    if sorted(wanted) != sorted(int(game.get("position") or 0) for game in games):
        raise LeagueGamesError("Bitte für jede Map des Spiels die Aufstellung angeben.")
    new_games = [
        {
            **game,
            "lineups": {
                **(game.get("lineups") or {}),
                registration_id: _lineup(
                    setup, registration_id, wanted[game["position"]], f"Map {game['position']}", game["position"]
                ),
            },
        }
        for game in games
    ]
    check_both_sides(setup, new_games, {registration_id})
    await check_double_use(db, setup, new_games, {registration_id})
    missing = missing_lineups(new_games, setup.reg_ids)
    stored = await db.matches_v2.update_one(
        {"id": match["id"], "games": games},
        {"$set": {"games": new_games, "lineups_missing": missing, "updated_at": now_utc().isoformat()}},
    )
    if not stored.matched_count:
        raise LeagueGamesError("Das Spiel hat sich gerade geändert – bitte neu laden und noch einmal speichern.", 409)
    await lock_lineup_ids(db, setup, new_games, {registration_id})
    await refresh_lineup_index(db, match["id"])
    await log_both_sides_kept(db, setup, new_games, {registration_id}, actor_id)
    await db.audit_logs.insert_one(
        {
            "id": new_id(),
            "action": "match.lineup.amend",
            "target_id": match.get("tournament_id"),
            "actor_id": actor_id,
            "data": {
                "match_id": match["id"],
                "registration_id": registration_id,
                "by_staff": staff,
                **({"reason": reason_text} if reason_text else {}),
            },
            "created_at": now_utc().isoformat(),
        }
    )
    return await db.matches_v2.find_one({"id": match["id"]}, {"_id": 0})


# ---------------------------------------------------------------- Matchseite


def _games_view(games: list[dict] | None, people: dict[str, dict], with_lineups: bool = True) -> list[dict]:
    """Maps für die Matchseite - Aufstellungen nur mit Namen und nur für Beteiligte und Turnierleitung (#1650)."""
    out = []
    for game in games or []:
        out.append(
            {
                **{
                    key: game.get(key)
                    for key in (
                        "position",
                        "mode",
                        "mode_label",
                        "map_id",
                        "map_name",
                        "map_image_url",
                        "winner_registration_id",
                        "scores",
                    )
                },
                # Zusatzfelder (C.3) nur, wenn gesetzt; den Nachweis sehen nur Beteiligte und Leitung - wie Aufstellungen.
                **{key: game[key] for key in ("mode_icon_url", "status", "decision", "host_registration_id") if game.get(key)},
                # Grund einer Wiederholung (#2268): wie die Vorfälle nur für die beiden Teams und die Leitung.
                **({"replay_reason": game["replay_reason"]} if with_lineups and game.get("replay_reason") else {}),
                **({"proof_id": game["proof_id"]} if with_lineups and game.get("proof_id") else {}),
                # Vorfall zur Map (D.5, #1619): nur Beteiligte und Leitung - öffentlich bleibt „wiederholt“ bzw. „zugesprochen“.
                **({"incident_id": game["incident_id"]} if with_lineups and game.get("incident_id") else {}),
                "lineups": (
                    {
                        reg_id: [people.get(user_id) or {"id": user_id, "name": "Spieler"} for user_id in lineup or []]
                        for reg_id, lineup in (game.get("lineups") or {}).items()
                    }
                    if with_lineups
                    else {}
                ),
            }
        )
    return out


def _lobby_ids(setup: LeagueSetup, side_id: str | None, staff: bool) -> list[dict]:
    """Je Seite die Spieler mit der Spiel-ID, die in der Season gilt - leer bei Spielen ohne Pflicht-ID. Eine Sperre bleibt
    bei der eigenen Seite und der Leitung: Für die Gegenseite fehlt der gesperrte Spieler in der Liste."""
    if not setup.roster or not getattr(setup.roster, "fields", None):
        return []
    out = []
    for reg_id in setup.reg_ids:
        players = []
        for user_id in setup.rosters.get(reg_id) or set():
            state = (setup.id_status.get(reg_id) or {}).get(user_id) or {}
            if state.get("state") == league_roster.BANNED and reg_id != side_id and not staff:
                continue
            # Die Gegenseite sieht nur den Stand der Spiel-ID, nie einen Grund aus den Regeln der Season (#2204).
            own = reg_id == side_id or staff
            players.append({"id": user_id, "name": state.get("name") or "Spieler", "text": state.get("text"),
                            "ok": bool(state.get("ok", True) if own else state.get("id_ok", True)),
                            "reason": state.get("reason") if own else state.get("id_reason")})
        players.sort(key=lambda row: row["name"].lower())
        out.append({"registration_id": reg_id, "name": setup.names.get(reg_id), "players": players})
    return out


def default_time(setup: LeagueSetup) -> str | None:
    """Der Standardtermin der Spielwoche dieses Spiels (Season 1: Sonntag 20:00 Wien) - er gilt ohne Einigung, auch
    solange ihn noch kein Lauf ins Spiel geschrieben hat (#2096). ``None``, wenn die Woche ihn nicht enthält."""
    from services.matchday_schedule import (
        MatchdayScheduleError,
        default_time_for,
        matchday_number_of,
        matchday_settings,
        tournament_matchday_window,
    )

    number = matchday_number_of(setup.match)
    if not number or not setup.tournament.get("start_date"):
        return None
    settings = matchday_settings(setup.tournament)
    try:
        window = tournament_matchday_window(setup.tournament, number)
        moment = default_time_for(setup.tournament, window, weekday=settings["weekday"], hour=settings["hour"],
                                  minute=settings["minute"])
    except (MatchdayScheduleError, TypeError, ValueError):
        return None
    return moment.isoformat() if moment else None


async def page_block(db, setup: LeagueSetup, *, side_id: str | None, can_act: bool, staff: bool = False,
                     can_override: bool = False) -> dict:
    """Was die Matchseite zum Melden, Bestätigen, Nachtragen und Anzeigen braucht. ``side_id``: die Anmeldung, zu der
    die Person gehört (sonst ``None``); ``can_act``: sie darf für diese Seite handeln; ``staff``: Turnierleitung - sie
    bekommt dazu die Kader beider Seiten fürs Ergebnis-Fenster; ``can_override``: sie darf eine Ergebnisregel übergehen
    (Superadmin, C.3). Aufstellungen sehen nur Beteiligte und die Leitung; Gäste bekommen Maps, Sieger und Punkte wie in der
    Staffel-API."""
    sees_lineups = bool(side_id) or staff
    from models import now_utc
    from services.v2_match_flows import latest_reports

    match = setup.match
    # Vorfälle (D.5, #1619): Meldungen von vor einem Neustart oder einer Wiederholung zählen nicht - das Formular fragt neu.
    from services.league_incident_rules import current_reports

    latest = latest_reports(current_reports(match))
    own_report = latest.get(side_id) if side_id else None
    other_reports = [report for key, report in latest.items() if key != side_id]
    # Regelstand fürs Formular (C.3): Wer bestätigt, wird nach der Regel der Erstmeldung geprüft; sonst gilt die der Staffel.
    proposal = other_reports[-1] if side_id and other_reports else None
    held = league_result_rules.snapshot_of(proposal) if (proposal or {}).get("games") else setup.rule_snapshot()
    roster = sorted(setup.rosters.get(side_id) or set()) if side_id else []
    wanted = set(roster)
    if staff:
        for members in setup.rosters.values():
            wanted.update(members)
    for games in [match.get("games") or []] + [report.get("games") or [] for report in latest.values()]:
        for game in games:
            for lineup in (game.get("lineups") or {}).values():
                wanted.update(lineup or [])
    for lineup in (match.get("lineups") or {}).values():
        wanted.update(lineup or [])
    wanted.update((own_report or {}).get("lineup") or [])
    people = {}
    if wanted:
        for user in await db.users.find(
            {"id": {"$in": sorted(wanted)}}, {"_id": 0, "id": 1, "display_name": 1, "username": 1, "avatar_url": 1}
        ).to_list(500):
            people[user["id"]] = {
                "id": user["id"],
                "name": user.get("display_name") or user.get("username") or "Spieler",
                "avatar_url": user.get("avatar_url"),
            }
    deadline = amend_deadline(setup)
    open_window = bool(match.get("games")) and (deadline is None or now_utc() <= deadline)

    def pickable(user_id: str, reg_id: str | None) -> dict:
        """Ein Spieler zum Aufstellen - mit Spiel-ID der Season und, wenn nicht aufstellbar, dem Grund (#2108)."""
        state = (setup.id_status.get(reg_id or "") or {}).get(user_id) or {}
        return {
            **(people.get(user_id) or {"id": user_id, "name": "Spieler"}),
            "game_id_text": state.get("text"),
            "lineup_blocked": None if state.get("ok", True) else state.get("reason"),
        }

    def named(user_ids) -> list[dict]:
        return [people.get(user_id) or {"id": user_id, "name": "Spieler"} for user_id in user_ids or []]

    return {
        "lineup_mode": setup.lineup_mode,
        "lineup_min_players": setup.min_players if setup.is_series else None,
        # Solo (S8): aufgestellt wird automatisch die Person - das Formular zeigt keine Aufstellung zum Ankreuzen.
        "auto_lineup": setup.solo,
        # Begriffe je Teilnehmerart (#2815): die Matchseite spricht in der Solo-Liga von Spielern statt von Teams und Captains.
        "participant_kind": "solo" if setup.solo else "team",
        "participants": {reg_id: named(lineup) for reg_id, lineup in (match.get("lineups") or {}).items()} if sees_lineups else {},
        "own_lineup": named((match.get("lineups") or {}).get(side_id) or (own_report or {}).get("lineup")) if side_id else [],
        # Solo (#1629): Nachtragen gibt es nicht - eine überfällige Liste meldet die Seite dort nie (auch nicht aus älteren Ständen).
        "lineup_overdue": bool(match.get("lineup_overdue_at")) and sees_lineups and not setup.solo,
        "best_of": setup.best_of,
        "needed": setup.needed,
        "team_size": setup.team_size,
        "mode_order": setup.mode_order,
        "pool": setup.pool,
        "sides": [{"registration_id": reg_id, "name": setup.names.get(reg_id)} for reg_id in setup.reg_ids],
        "own_registration_id": side_id,
        "roster": [pickable(user_id, side_id) for user_id in roster],
        "rosters": (
            {
                reg_id: [pickable(user_id, reg_id) for user_id in sorted(members)]
                for reg_id, members in setup.rosters.items()
            }
            if staff
            else {}
        ),
        # Spiel-IDs beider Seiten für die Lobby (#2108) - nur Beteiligte und Turnierleitung, wie Aufstellungen.
        "lobby_ids": _lobby_ids(setup, side_id, staff) if sees_lineups else [],
        "id_label": league_roster.labels(setup.roster.fields) if setup.roster and setup.roster.fields else None,
        "games": _games_view(match.get("games"), people, sees_lineups),
        # Veto (D.3, #1618): die festgelegte Spielreihenfolge - das Meldeformular übernimmt Modus und Map je Position.
        "planned_games": [dict(row) for row in match.get("planned_games") or [] if isinstance(row, dict)],
        "lineups_missing": list(match.get("lineups_missing") or []),
        "own_games": _games_view((own_report or {}).get("games"), people) if side_id else [],
        "proposal_games": (
            _games_view((other_reports[-1] if other_reports else {}).get("games"), people) if side_id or staff else []
        ),
        "can_amend_lineup": bool(can_act and side_id and open_window),
        "amend_until": deadline.isoformat() if deadline else None,
        "app_detail": setup.app_detail,
        "default_time": default_time(setup),
        "map_repeat": setup.map_repeat,
        # Ergebnisregeln (C.3, #1617): je Modus des Pools, Punktepflicht, Positionen nach dem Serienende.
        "result_rules": {group["mode"]: rule for group in _pool_modes(setup.pool)
                         if (rule := league_result_rules.rule_for(held["result_rules"], group["mode"]))},
        "scores_required": held["scores_required"],
        "not_played": league_result_rules.not_played(match.get("games"), setup.best_of),
        "can_override_rules": bool(staff and can_override),
    }


@contextlib.asynccontextmanager
async def season_lock(db, tournament: dict | None):
    """Sperre je Season für den Doppel-Einsatz (#1650): Prüfung, Schreiben und Index laufen über Staffeln derselben
    Season nacheinander. Immer nach der Turnier-Sperre nehmen, nie umgekehrt. Ohne Liga-Rahmen: keine Sperre."""
    from services.mutation_lock import mutation_lock

    season_id = ((tournament or {}).get("league_context") or {}).get("season_id")
    if not season_id:
        yield
        return
    async with mutation_lock(db, f"league_season:{season_id}:lineups", wait_seconds=5.0):
        yield
