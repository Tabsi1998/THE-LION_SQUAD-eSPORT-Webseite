"""Custom tournament bracket schema parser and v2 match generator.

The schema is intentionally small and explicit:

    [WB]
    A=[1,2,3,4]
    B=[W:A:1,W:A:2,5,6]

Numeric tokens are seed slots. Reference tokens use FLOW:MATCH:RANK. W picks
qualified ranks, L picks non-qualified ranks after the configured qualifiers,
and R picks the raw absolute rank.

``G:GRUPPE:PLATZ`` (#1778) ist ein Platz aus der Tabelle einer Gruppe der Gruppenphase, etwa ``G:A:1`` für den
Sieger von Gruppe A. Er verweist über die Phase hinaus und bleibt offen, bis die Gruppe fertig ist - dann füllt ihn
``services/group_knockout``.

Ein Duell, dessen beide Plätze ``W:X:1`` und ``W:X:2`` desselben Duells X sind,
ist ein Reset-Spiel (Grand Final Reset, #1549): es wird nur gespielt, wenn in X
der Spieler aus Platz 2 gewinnt - Platz 1 von X ist die Siegerrunde.
"""
from __future__ import annotations

import random
import re
import uuid
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from services.advancement_draw import (
    DRAW_RNG,
    MIXED_MODES,
    advancement_mode_of,
    mark_draw_groups,
    shuffle_league_rounds,
)
from services.match_v2_results import resolve_walkovers


ASSIGNMENT_RE = re.compile(r"^(?P<key>[A-Za-z0-9_.-]+)\s*=\s*\[(?P<slots>.*)\]\s*$")
SECTION_RE = re.compile(r"^\[(?P<section>[A-Za-z0-9_. -]+)\]\s*$")
SOURCE_RE = re.compile(r"^(?P<flow>[WLR]):(?P<match>[A-Za-z0-9_.-]+):(?P<rank>[1-9][0-9]*)$")
GROUP_SOURCE_RE = re.compile(r"^G:(?P<group>[A-Za-z0-9]+):(?P<rank>[1-9][0-9]*)$")
ROUND_RE = re.compile(r"\b(?:round|runde|spieltag)\s+([0-9]+)\b", re.IGNORECASE)


class BracketSchemaError(ValueError):
    pass


def _new_id() -> str:
    return str(uuid.uuid4())


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class BracketMatchSpec:
    key: str
    section: str
    order: int
    sources: list[dict[str, Any]]
    round_hint: int | None = None
    round_name_hint: str | None = None


def _strip_inline_comment(line: str) -> str:
    return line.split("#", 1)[0].strip()


def _parse_source(raw: str) -> dict[str, Any]:
    token = raw.strip()
    if not token:
        raise BracketSchemaError("Leerer Slot im Schema gefunden")
    if token.lower() in {"bye", "-", "null", "none"}:
        return {"type": "bye", "raw": token}
    if token.isdigit():
        seed = int(token)
        if seed <= 0:
            raise BracketSchemaError(f"Setzplatz muss größer 0 sein: {token}")
        return {"type": "seed", "seed": seed, "raw": token}
    group = GROUP_SOURCE_RE.match(token)
    if group:
        return {"type": "group", "group_key": group.group("group"), "rank": int(group.group("rank")), "raw": token}
    match = SOURCE_RE.match(token)
    if not match:
        raise BracketSchemaError(f"Ungültiger Slot-Ausdruck: {token}")
    return {
        "type": "rank",
        "flow": match.group("flow"),
        "match_key": match.group("match"),
        "rank": int(match.group("rank")),
        "raw": token,
    }


def parse_custom_bracket_schema(schema: str) -> list[BracketMatchSpec]:
    if not schema or not str(schema).strip():
        raise BracketSchemaError("Schema fehlt")

    section = "MAIN"
    round_hint: int | None = None
    round_name: str | None = None
    matches: list[BracketMatchSpec] = []
    seen: set[str] = set()

    for line_no, raw_line in enumerate(str(schema).splitlines(), start=1):
        raw = raw_line.strip()
        if not raw:
            continue
        if raw.startswith("#"):
            text = raw.lstrip("#").strip()
            if text:
                round_name = text
                found_round = ROUND_RE.search(text)
                round_hint = int(found_round.group(1)) if found_round else None
            continue
        section_match = SECTION_RE.match(raw)
        if section_match:
            section = section_match.group("section").strip()
            round_hint = None
            round_name = None
            continue

        line = _strip_inline_comment(raw)
        if not line:
            continue
        assignment = ASSIGNMENT_RE.match(line)
        if not assignment:
            raise BracketSchemaError(f"Zeile {line_no}: erwartet MATCH=[...]")
        key = assignment.group("key").strip()
        if key in seen:
            raise BracketSchemaError(f"Spiel-Key doppelt vergeben: {key}")
        seen.add(key)
        slot_raw = assignment.group("slots").strip()
        if not slot_raw:
            raise BracketSchemaError(f"Spiel {key} hat keine Spielplätze")
        sources = [_parse_source(part) for part in slot_raw.split(",")]
        matches.append(BracketMatchSpec(
            key=key,
            section=section,
            order=len(matches) + 1,
            sources=sources,
            round_hint=round_hint,
            round_name_hint=round_name,
        ))

    if not matches:
        raise BracketSchemaError("Schema enthaelt keine Spiele")
    _validate_references(matches)
    return matches


def _validate_references(matches: list[BracketMatchSpec]) -> None:
    by_key = {m.key: m for m in matches}
    for match in matches:
        for source in match.sources:
            if source.get("type") != "rank":
                continue
            ref = source["match_key"]
            if ref not in by_key:
                raise BracketSchemaError(f"Spiel {match.key} referenziert unbekanntes Spiel {ref}")
            if ref == match.key:
                raise BracketSchemaError(f"Spiel {match.key} referenziert sich selbst")

    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(key: str) -> None:
        if key in visited:
            return
        if key in visiting:
            raise BracketSchemaError(f"Zyklische Referenz im Schema bei Spiel {key}")
        visiting.add(key)
        for source in by_key[key].sources:
            if source.get("type") == "rank":
                visit(source["match_key"])
        visiting.remove(key)
        visited.add(key)

    for key in by_key:
        visit(key)


def infer_rounds(matches: list[BracketMatchSpec]) -> dict[str, int]:
    by_key = {m.key: m for m in matches}
    cache: dict[str, int] = {}

    def depth(key: str) -> int:
        if key in cache:
            return cache[key]
        refs = [source["match_key"] for source in by_key[key].sources if source.get("type") == "rank"]
        if not refs:
            value = by_key[key].round_hint or 1
        else:
            value = max(depth(ref) for ref in refs) + 1
            if by_key[key].round_hint:
                value = max(value, by_key[key].round_hint)
        cache[key] = value
        return value

    return {match.key: depth(match.key) for match in matches}


def _ordered_registrations(registrations: list[dict], seeding_mode: str,
                           rng: random.Random | None = None) -> list[dict]:
    regs = [r for r in registrations if r.get("status") in ("approved", "checked_in")]
    if seeding_mode in {"manual", "ranking"}:
        regs.sort(key=lambda r: (r.get("seed") is None, r.get("seed") or 999999, r.get("created_at") or ""))
    elif seeding_mode == "random":
        regs = list(regs)
        (rng or random).shuffle(regs)
    else:
        regs.sort(key=lambda r: (r.get("seed") is None, r.get("seed") or 999999, r.get("created_at") or ""))
    return regs


def _next_power_of_two(n: int) -> int:
    return 1 if n <= 1 else 2 ** math.ceil(math.log2(n))


def _seed_positions(size: int) -> list[int]:
    if size == 1:
        return [1]
    prev = _seed_positions(size // 2)
    result = []
    for seed in prev:
        result.append(seed)
        result.append(size + 1 - seed)
    return result


def _match_key(index: int) -> str:
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    key = ""
    value = index
    while True:
        key = alphabet[value % 26] + key
        value = value // 26 - 1
        if value < 0:
            return key


def _auto_single_elim_schema(slot_count: int, bronze_match: bool = False,
                             first_round: list[str] | None = None) -> str:
    """``first_round`` (#1778): die Plätze der ersten Runde in Baum-Reihenfolge, statt der Setzplätze - so baut die
    K.-o.-Phase nach Gruppen denselben Baum mit ``G:``-Quellen und Freilosen."""
    bracket_size = _next_power_of_two(max(2, slot_count))
    sources = list(first_round) if first_round else [str(seed) for seed in _seed_positions(bracket_size)]
    lines = ["[WB]"]
    next_key_index = 0
    round_num = 1
    round_keys: list[list[str]] = []
    while len(sources) > 1:
        lines.append(f"# Runde {round_num}")
        next_sources = []
        keys_this_round: list[str] = []
        for idx in range(0, len(sources), 2):
            key = _match_key(next_key_index)
            next_key_index += 1
            lines.append(f"{key}=[{sources[idx]},{sources[idx + 1]}]")
            keys_this_round.append(key)
            next_sources.append(f"W:{key}:1")
        round_keys.append(keys_this_round)
        sources = next_sources
        round_num += 1
    if bronze_match and len(round_keys) >= 2 and len(round_keys[-2]) >= 2:
        semifinals = round_keys[-2]
        key = _match_key(next_key_index)
        lines.append("")
        lines.append("[BRONZE]")
        lines.append("# Spiel um Platz 3")
        lines.append(f"{key}=[L:{semifinals[0]}:1,L:{semifinals[1]}:1]")
    return "\n".join(lines)


GRAND_FINAL_MODES = ("none", "single", "reset")
DEFAULT_GRAND_FINAL_MODE = "reset"

# Wie die Verlierer der Winner-Runden 2, 3, … ins Loser Bracket einsortiert werden (#1549). Je Baumgröße eine
# Reihenfolge je Abstiegsrunde; per Simulation gewählt (scratchpad lb_ordering_sim.py): ein Wiedersehen zweier
# Spieler ist damit frühestens in Loser-Runde log2(N) möglich - bei 8 Spielern das Loser-Halbfinale, bei 16 das
# Loser-Viertelfinale. Früher geht es mathematisch nicht; „natural“ hätte in jeder zweiten Runde Wiedersehen.
LOSER_DROP_ORDERINGS = {
    4: ("natural",),
    8: ("reverse", "natural"),
    16: ("reverse", "natural", "natural"),
    32: ("reverse_half_shift", "half_shift", "natural", "natural"),
    64: ("half_shift", "reverse", "reverse_half_shift", "reverse", "natural"),
}


def _ordered(keys: list[str], ordering: str) -> list[str]:
    half = len(keys) // 2
    if ordering == "reverse":
        return list(reversed(keys))
    if ordering == "half_shift":
        return keys[half:] + keys[:half]
    if ordering == "reverse_half_shift":
        return list(reversed(keys[:half])) + list(reversed(keys[half:]))
    return list(keys)


def _loser_drop_ordering(bracket_size: int, drop_index: int) -> str:
    orderings = LOSER_DROP_ORDERINGS.get(bracket_size) or LOSER_DROP_ORDERINGS[64]
    return orderings[drop_index] if drop_index < len(orderings) else "natural"


def grand_final_mode(tournament: dict, stage_settings: dict | None = None) -> str:
    """Grand Final: keines, eines oder mit Reset - Phase vor Turnier, Vorgabe mit Reset (Entscheidung E4)."""
    for value in ((stage_settings or {}).get("grand_final"), tournament.get("grand_final_mode")):
        if value in GRAND_FINAL_MODES:
            return value
    return DEFAULT_GRAND_FINAL_MODE


def _auto_double_elim_schema(slot_count: int, grand_final: str = DEFAULT_GRAND_FINAL_MODE) -> str:
    bracket_size = _next_power_of_two(max(2, slot_count))
    if bracket_size == 2:
        lines = ["[WB]", "# Winner Bracket", "A=[1,2]"]
        if grand_final != "none":
            lines += ["", "[GF]", "# Grand Final", "GF=[W:A:1,L:A:1]"]
        if grand_final == "reset":
            lines += ["# Grand Final Reset", "GFR=[W:GF:1,W:GF:2]"]
        return "\n".join(lines)

    lines = ["[WB]"]
    sources = [str(seed) for seed in _seed_positions(bracket_size)]
    next_key_index = 0
    wb_rounds: list[list[str]] = []
    round_num = 1
    while len(sources) > 1:
        lines.append(f"# Winner Runde {round_num}")
        round_keys: list[str] = []
        next_sources = []
        for idx in range(0, len(sources), 2):
            key = _match_key(next_key_index)
            next_key_index += 1
            lines.append(f"{key}=[{sources[idx]},{sources[idx + 1]}]")
            round_keys.append(key)
            next_sources.append(f"W:{key}:1")
        wb_rounds.append(round_keys)
        sources = next_sources
        round_num += 1

    lines.append("")
    lines.append("[LB]")
    lb_key_index = 0
    lb_prev: list[str] = []
    first_wb = wb_rounds[0]
    lines.append("# Loser Runde 1")
    for idx in range(0, len(first_wb), 2):
        key = f"L{_match_key(lb_key_index)}"
        lb_key_index += 1
        lines.append(f"{key}=[L:{first_wb[idx]}:1,L:{first_wb[idx + 1]}:1]")
        lb_prev.append(key)

    lb_round_num = 2
    for drop_index, wb_round in enumerate(wb_rounds[1:]):
        drop_round: list[str] = []
        lines.append(f"# Loser Runde {lb_round_num}")
        lb_round_num += 1
        # Gespiegelt einsortieren: wer in Winner-Runde 1 gegeneinander spielte, trifft sich hier nicht wieder.
        dropping = _ordered(list(wb_round), _loser_drop_ordering(bracket_size, drop_index))
        for idx, wb_key in enumerate(dropping):
            if idx >= len(lb_prev):
                break
            key = f"L{_match_key(lb_key_index)}"
            lb_key_index += 1
            lines.append(f"{key}=[W:{lb_prev[idx]}:1,L:{wb_key}:1]")
            drop_round.append(key)
        lb_prev = drop_round
        if len(lb_prev) > 1:
            collapse_round: list[str] = []
            lines.append(f"# Loser Runde {lb_round_num}")
            lb_round_num += 1
            for idx in range(0, len(lb_prev), 2):
                key = f"L{_match_key(lb_key_index)}"
                lb_key_index += 1
                lines.append(f"{key}=[W:{lb_prev[idx]}:1,W:{lb_prev[idx + 1]}:1]")
                collapse_round.append(key)
            lb_prev = collapse_round

    wb_final = wb_rounds[-1][0]
    lb_final = lb_prev[0]
    if grand_final == "none":
        return "\n".join(lines)
    lines.append("")
    lines.append("[GF]")
    lines.append("# Grand Final")
    lines.append(f"GF=[W:{wb_final}:1,W:{lb_final}:1]")
    if grand_final == "reset":
        lines.append("# Grand Final Reset")
        lines.append("GFR=[W:GF:1,W:GF:2]")
    return "\n".join(lines)


def _snake_split(items: list, count: int) -> list[list]:
    """Verteilt in Schlangenlinie auf ``count`` Listen - Größen unterscheiden sich um höchstens 1."""
    count = max(1, min(int(count or 1), len(items) or 1))
    buckets: list[list] = [[] for _ in range(count)]
    for index, item in enumerate(items):
        row, position = divmod(index, count)
        buckets[position if row % 2 == 0 else count - 1 - position].append(item)
    return [bucket for bucket in buckets if bucket]


def heat_quota(size: int, match_size: int, qualifiers_per_match: int) -> int:
    """Wie viele aus einem Lauf dieser Größe weiterkommen: die Quote der vollen Laufgröße, anteilig aufgerundet -
    mindestens einer, und mindestens einer scheidet aus. Für #1550 (Zusammenlegen) dieselbe Regel."""
    if size <= 1:
        return 1
    share = math.ceil(size * qualifiers_per_match / max(1, match_size))
    return max(1, min(share, size - 1))


def ffa_heat_plan(participants: int, match_size: int, qualifiers_per_match: int) -> list[list[tuple[int, int]]]:
    """Läufe je Ebene als (Größe, Weiterkommer): so wenige Läufe wie die Laufgröße erlaubt, ausgeglichen (Unterschied
    höchstens 1, nie ein Lauf mit einem Spieler), Ebene für Ebene, bis die Übrigen in einen Lauf passen - das Finale.
    5 Spieler bei Laufgröße 4 ergeben 3 + 2 (nicht 4 + 1), 9 ergeben 3 + 3 + 3, 40 brauchen fünf Ebenen."""
    match_size = max(2, int(match_size or 4))
    qualifiers_per_match = max(1, min(int(qualifiers_per_match or 2), match_size - 1))
    remaining = max(1, int(participants or 1))
    levels: list[list[tuple[int, int]]] = []
    while remaining > match_size:
        heat_count = max(1, min(math.ceil(remaining / match_size), remaining // 2))
        sizes = [len(bucket) for bucket in _snake_split(list(range(remaining)), heat_count)]
        levels.append([(size, heat_quota(size, match_size, qualifiers_per_match)) for size in sizes])
        remaining = sum(quota for _size, quota in levels[-1])
    levels.append([(remaining, 0)])
    return levels


def _auto_ffa_custom_schema(slot_count: int, match_size: int, qualifiers_per_match: int) -> str:
    bracket_size = max(2, slot_count)
    levels = ffa_heat_plan(bracket_size, match_size, qualifiers_per_match)
    lines = ["[WB]"]
    next_key_index = 0
    tokens: list[str] = [str(seed) for seed in range(1, bracket_size + 1)]
    for level_index, level in enumerate(levels):
        if level_index == len(levels) - 1 and len(levels) > 1:
            lines += ["", "# Finale"]
        elif level_index == len(levels) - 2 and len(levels) > 2:
            lines += ["", "# Halbfinale"]
        elif level_index > 0:
            lines += ["", f"# Runde {level_index + 1}"]
        else:
            lines.append("# Runde 1")
        heats = _snake_split(tokens, len(level))
        keys: list[str] = []
        for heat in heats:
            key = _match_key(next_key_index)
            next_key_index += 1
            keys.append(key)
            lines.append(f"{key}=[{','.join(heat)}]")
        # Die Weiterkommer der nächsten Ebene: erst alle Laufsieger, dann alle Zweiten - in Schlangenlinie verteilt,
        # damit die Sieger verschiedener Läufe nicht im selben Lauf landen.
        max_quota = max((quota for _size, quota in level), default=0)
        tokens = [
            f"W:{key}:{rank}"
            for rank in range(1, max_quota + 1)
            for key, (_size, quota) in zip(keys, level)
            if rank <= quota
        ]
    return "\n".join(lines)


def distribute_into_groups(slot_count: int, group_count: int) -> list[list[int]]:
    """Spread the seeds across the groups in snake order.

    Straight distribution would put seeds 1 and 2 in the same group; the snake
    keeps the strongest apart, which is the point of seeding in the first place.
    """
    size = max(2, int(slot_count or 2))
    count = max(1, min(int(group_count or 1), size // 2 or 1))
    groups: list[list[int]] = [[] for _ in range(count)]
    for index in range(size):
        row, position = divmod(index, count)
        target = position if row % 2 == 0 else count - 1 - position
        groups[target].append(index + 1)
    return [group for group in groups if group]


def _round_robin_rounds(seeds: list[int]) -> list[list[tuple[int, int]]]:
    """Everyone against everyone, spread over matchdays by the circle method.

    Listing the pairings as one flat block would put every match of a group on
    the same day. The circle method gives each participant exactly one match per
    matchday, which is what a group stage has to be schedulable as.
    """
    players: list[int | None] = list(seeds)
    if len(players) % 2 == 1:
        players.append(None)
    size = len(players)
    rounds: list[list[tuple[int, int]]] = []
    for _ in range(max(0, size - 1)):
        pairs = [
            (players[index], players[size - 1 - index])
            for index in range(size // 2)
            if players[index] is not None and players[size - 1 - index] is not None
        ]
        if pairs:
            rounds.append(pairs)
        players = [players[0]] + [players[-1]] + players[1:-1]
    return rounds


def group_label(number: int) -> str:
    return chr(ord("A") + number - 1) if number <= 26 else str(number)


def group_section(number: int) -> str:
    """Section name for one group.

    Deliberately the same ``group_<key>`` shape the classic engine writes into
    ``bracket``, so the group standings find their matches without having to
    know which engine produced them.
    """
    return f"group_{group_label(number)}"


def _auto_groups_schema(slot_count: int, group_count: int, single_as_group: bool = False) -> str:
    """Build a group stage: each group its own section, round robin inside.

    Group play is fully known in advance - who meets whom does not depend on
    any result - so it fits the declarative schema without a dynamic generator.

    Heimrecht (#1559): Die Kreismethode stellt den ersten Setzplatz einer Gruppe in jedem Spiel nach vorn. Darum werden
    die Seiten je Gruppe fair verteilt (``balanced_home``, wie in der Liga mit einfacher Runde) - Paarungen und Spieltage
    bleiben, jeder hat höchstens ein Heimspiel mehr oder weniger als Auswärtsspiele.

    Eine Gruppe (#2845): Im Format „Jeder gegen jeden“ ist eine einzige Gruppe ein Round Robin ohne Gruppennamen - sonst
    stünde über jedem Spielplan ein „Gruppe A“, das sich von keiner Gruppe B unterscheidet. Im Format „Gruppenphase“
    (``single_as_group``) bleibt sie „Gruppe A“: Gruppenliste, Tabelle und K.-o.-Phase suchen nach ``group_A``; ohne den
    Abschnitt entstand beim Auslosen keine Gruppe und das Speichern endete in einem Serverfehler.
    """
    groups = distribute_into_groups(slot_count, group_count)
    single = len(groups) == 1 and not single_as_group
    lines: list[str] = []
    key_index = 0
    for number, seeds in enumerate(groups, start=1):
        lines.append(f"[{'round_robin' if single else group_section(number)}]")
        for matchday, pairs in enumerate(balanced_home(_round_robin_rounds(seeds)), start=1):
            lines.append(f"# Spieltag {matchday}")
            for left, right in pairs:
                key = _match_key(key_index)
                key_index += 1
                lines.append(f"{key}=[{left},{right}]")
        lines.append("")
    return "\n".join(lines).strip()


def balanced_home(rounds: list[list[tuple[int, int]]]) -> list[list[tuple[int, int]]]:
    """Heimrecht fair für eine einfache Runde (Liga, nur Hinrunde - docs/LIGA.md, Abschnitt 5): jedes Team hat höchstens
    ein Heimspiel mehr oder weniger als Auswärtsspiele.

    Die Paarungen und ihre Spieltage bleiben; nur die Seiten werden gedreht. Rechnung über einen Euler-Kreis: Teams mit
    ungerader Spielzahl bekommen paarweise eine Hilfskante, dann wird jeder Kreis in Laufrichtung orientiert - so hat
    jedes Team gleich viele Heim- wie Auswärtsspiele, bis auf höchstens die eine Hilfskante. Gleiche Eingabe, gleiches
    Ergebnis."""
    edges: list[tuple[int, int]] = [pair for pairs in rounds for pair in pairs]
    if not edges:
        return [list(pairs) for pairs in rounds]
    teams = sorted({team for pair in edges for team in pair})
    degree = {team: 0 for team in teams}
    for home, away in edges:
        degree[home] += 1
        degree[away] += 1
    odd = [team for team in teams if degree[team] % 2]
    all_edges = list(edges) + [(odd[index], odd[index + 1]) for index in range(0, len(odd) - 1, 2)]
    adjacency: dict[int, list[tuple[int, int]]] = {team: [] for team in teams}
    for edge_id, (left, right) in enumerate(all_edges):
        adjacency[left].append((right, edge_id))
        adjacency[right].append((left, edge_id))
    used = [False] * len(all_edges)
    oriented: dict[int, tuple[int, int]] = {}
    pointer = {team: 0 for team in teams}
    for start in teams:
        stack: list[int] = [start]
        while stack:
            node = stack[-1]
            moved = False
            while pointer[node] < len(adjacency[node]):
                other, edge_id = adjacency[node][pointer[node]]
                pointer[node] += 1
                if used[edge_id]:
                    continue
                used[edge_id] = True
                oriented[edge_id] = (node, other)
                stack.append(other)
                moved = True
                break
            if not moved:
                stack.pop()
    out: list[list[tuple[int, int]]] = []
    edge_id = 0
    for pairs in rounds:
        day = []
        for _ in pairs:
            day.append(oriented[edge_id])
            edge_id += 1
        out.append(day)
    return out


def _check_league_weeks(tournament: dict | None, teams: int, legs: int) -> None:
    """Runden ≤ aktive Wochen (docs/LIGA.md, Abschnitt 5) auch beim Erzeugen und Neu-Auslosen - nur mit
    ``matchday_weeks_total`` (Liga-Staffel); ohne das Feld keine Prüfung wie bisher."""
    total = (tournament or {}).get("matchday_weeks_total")
    if not total:
        return
    from services.league_rounds import rounds_problem

    problem = rounds_problem(teams, legs, int(total), list((tournament or {}).get("matchday_blocked_weeks") or []))
    if problem:
        raise BracketSchemaError(problem)


def league_legs(tournament: dict | None, stage: dict | None = None) -> int:
    """Runden einer Liga: 1 = nur Hinrunde, 2 = Hin- und Rückrunde. Fehlt das Feld, 2 - wie bisher."""
    settings = (stage or {}).get("settings") or {}
    value = settings.get("round_robin_legs") or (tournament or {}).get("round_robin_legs")
    return 1 if str(value) == "1" else 2


def _auto_league_schema(slot_count: int, rng=None, legs: int = 2) -> str:
    """Build a league: everyone against everyone, home and away.

    The second half repeats the first with the sides swapped, which is what
    makes it a league rather than a round robin - and it keeps the fixture list
    fair, because the home side of a duel decides who is listed first and who
    fills slot two.

    Mit ``rng`` (gemischt, #1548) sind Reihenfolge der Spieltage und Heimrecht gelost; die Paarungen bleiben.
    ``legs=1`` (Liga nur mit Hinrunde, docs/LIGA.md): keine Rückrunde, dafür Heimrecht fair verteilt
    (``balanced_home``); gelost wird dann nur die Reihenfolge der Spieltage und alle Seiten gemeinsam.
    """
    seeds = list(range(1, max(2, int(slot_count or 2)) + 1))
    first_leg = _round_robin_rounds(seeds)
    single = int(legs or 2) == 1
    if single:
        first_leg = balanced_home(first_leg)
    if rng is not None:
        first_leg = shuffle_league_rounds(first_leg, rng, balanced=single)
    return_leg = [] if single else [[(away, home) for home, away in pairs] for pairs in first_leg]

    lines = ["[LIGA]"]
    key_index = 0
    for matchday, pairs in enumerate(first_leg + return_leg, start=1):
        lines.append(f"# Spieltag {matchday}")
        for home, away in pairs:
            key = _match_key(key_index)
            key_index += 1
            lines.append(f"{key}=[{home},{away}]")
    return "\n".join(lines)


def groups_from_generated_matches(matches: list[dict]) -> list[dict]:
    """Read back which participant ended up in which group.

    The seeding happens inside the match builder, so rather than repeating that
    logic the group roster is derived from the matches it produced - that way
    the roster can never disagree with the fixtures.
    """
    rosters: dict[str, list[str]] = {}
    for match in sorted(matches, key=lambda item: (item.get("round") or 0, item.get("order") or 0)):
        section = str(match.get("section") or "")
        if not section.startswith("group_"):
            continue
        roster = rosters.setdefault(section, [])
        for slot in match.get("slots") or []:
            registration_id = slot.get("registration_id")
            if registration_id and registration_id not in roster:
                roster.append(registration_id)
    return [
        {
            "id": _new_id(),
            "name": f"Gruppe {section[len('group_'):]}",
            "group_key": section[len("group_"):],
            "section": section,
            "participant_ids": roster,
        }
        for section, roster in sorted(rosters.items())
    ]


def _auto_ffa_single_match_schema(slot_count: int) -> str:
    size = max(2, int(slot_count or 2))
    sources = ",".join(str(seed) for seed in range(1, size + 1))
    return f"[MAIN]\n# Heat\nA=[{sources}]"


def _with_custom_bronze_match(schema: str) -> str:
    specs = parse_custom_bracket_schema(schema)
    if any((spec.section or "").strip().lower() in {"bronze", "spiel um platz 3", "platz 3"} for spec in specs):
        return schema

    referenced = {
        source["match_key"]
        for spec in specs
        for source in spec.sources
        if source.get("type") == "rank"
    }
    finals = [spec for spec in specs if spec.key not in referenced]
    if not finals:
        return schema
    rounds = infer_rounds(specs)
    final = max(finals, key=lambda spec: (rounds.get(spec.key, 0), spec.order))
    semifinal_sources = [
        source for source in final.sources
        if source.get("type") == "rank" and source.get("flow") == "W" and int(source.get("rank") or 0) == 1
    ]
    if len(semifinal_sources) != 2:
        return schema

    seen_keys = {spec.key for spec in specs}
    next_index = len(specs)
    key = _match_key(next_index)
    while key in seen_keys:
        next_index += 1
        key = _match_key(next_index)
    left = semifinal_sources[0]["match_key"]
    right = semifinal_sources[1]["match_key"]
    return "\n".join([
        schema.rstrip(),
        "",
        "[BRONZE]",
        "# Spiel um Platz 3",
        f"{key}=[L:{left}:1,L:{right}:1]",
    ])


def _resolve_schema(tournament: dict, stage: dict, registrations: list[dict], preview: bool,
                    league_rng=None) -> str | None:
    settings = stage.get("settings") or {}
    schema = settings.get("schema") or settings.get("custom_schema") or settings.get("bracket_schema")
    if schema:
        if bool(tournament.get("bronze_match")) and (stage.get("stage_type") or "") == "custom_bracket":
            return _with_custom_bronze_match(schema)
        return schema
    if (stage.get("stage_type") or "") == "single_elimination":
        size = int(tournament.get("max_participants") or 2) if preview else max(2, len(registrations))
        return _auto_single_elim_schema(size, bool(tournament.get("bronze_match")))
    if (stage.get("stage_type") or "") == "double_elimination":
        size = int(tournament.get("max_participants") or 2) if preview else max(2, len(registrations))
        return _auto_double_elim_schema(size, grand_final_mode(tournament, settings))
    if (stage.get("stage_type") or "") == "custom_bracket":
        size = int(tournament.get("max_participants") or 2) if preview else max(2, len(registrations))
        return _auto_single_elim_schema(size, bool(tournament.get("bronze_match")))
    if (stage.get("stage_type") or "") == "ffa_custom_bracket":
        size = int(tournament.get("max_participants") or 2) if preview else max(2, len(registrations))
        return _auto_ffa_custom_schema(
            size,
            int(settings.get("match_size") or 4),
            int(settings.get("qualifiers_per_match") or 2),
        )
    if (stage.get("stage_type") or "") == "round_robin_groups":
        size = int(tournament.get("max_participants") or 2) if preview else max(2, len(registrations))
        return _auto_groups_schema(size, int(settings.get("group_count") or 2),
                                   single_as_group=(tournament.get("format") or "") == "groups")
    if (stage.get("stage_type") or "") == "league":
        size = int(tournament.get("max_participants") or 2) if preview else max(2, len(registrations))
        legs = league_legs(tournament, stage)
        _check_league_weeks(tournament, size, legs)
        return _auto_league_schema(size, league_rng, legs=legs)
    if (stage.get("stage_type") or "") == "simple":
        size = int(tournament.get("max_participants") or 2) if preview else max(2, len(registrations))
        return _auto_ffa_single_match_schema(size)
    return None


def _validate_stage_flow(tournament: dict, stage: dict, specs: list[BracketMatchSpec]) -> None:
    stage_type = (stage.get("stage_type") or "").strip()
    tournament_format = (tournament.get("format") or "").strip()
    single_elimination = stage_type == "single_elimination" or tournament_format == "single_elim"
    if not single_elimination:
        return

    loser_sections = {"lb", "loser", "lower", "lower_bracket", "loser bracket", "looser"}
    bronze_sections = {"bronze", "br", "spiel um platz 3", "platz 3"}
    for spec in specs:
        section = (spec.section or "").strip().lower()
        if section in loser_sections:
            raise BracketSchemaError("Einzelausscheidung darf kein Loser-Bracket enthalten")
        if section not in bronze_sections and any(source.get("type") == "rank" and source.get("flow") == "L" for source in spec.sources):
            raise BracketSchemaError("Einzelausscheidung darf keine Verlierer in Folgematches weiterleiten")


def _ready_status_for_slots(slots: list[dict], min_players: int) -> str:
    filled = sum(1 for slot in slots if slot.get("status") == "filled" and slot.get("registration_id"))
    has_pending_ref = any(
        slot.get("status") == "pending" and (slot.get("source") or {}).get("type") in ("rank", "group")
        for slot in slots
    )
    return "ready" if not has_pending_ref and filled >= min_players else "pending"


def _clear_seed_slot(slot: dict, preview: bool) -> None:
    slot["registration_id"] = None
    slot["user_id"] = None
    slot["status"] = "preview" if preview else "bye"


def _fill_seed_slot(slot: dict, registration: dict) -> None:
    slot["registration_id"] = registration.get("id")
    slot["user_id"] = registration.get("user_id")
    slot["status"] = "filled"


def _balanced_entry_counts(capacities: list[int], participant_count: int, min_players: int) -> list[int]:
    if not capacities or participant_count <= 0:
        return [0 for _ in capacities]
    max_capacity = max(capacities)
    if max_capacity <= 0:
        return [0 for _ in capacities]

    if participant_count >= sum(min(capacity, min_players) for capacity in capacities):
        active_indexes = list(range(len(capacities)))
    else:
        active_count = max(1, math.ceil(participant_count / max_capacity))
        active_indexes = list(range(min(active_count, len(capacities))))

    counts = [0 for _ in capacities]
    remaining = participant_count
    while remaining > 0:
        progressed = False
        for index in active_indexes:
            if remaining <= 0:
                break
            if counts[index] >= capacities[index]:
                continue
            counts[index] += 1
            remaining -= 1
            progressed = True
        if not progressed:
            break
    return counts


def _compact_entry_seed_slots(docs: list[dict], preview: bool) -> None:
    """Spread real first-round entrants across open seed slots before the bracket is fixed."""
    groups: dict[tuple, list[dict]] = {}
    for doc in docs:
        slots = doc.get("slots") or []
        if not slots or doc.get("round") != 1:
            continue
        if any((slot.get("source") or {}).get("type") == "rank" for slot in slots):
            continue
        seed_slots = [slot for slot in slots if (slot.get("source") or {}).get("type") == "seed"]
        if not seed_slots:
            continue
        key = (
            doc.get("section") or "MAIN",
            doc.get("stage_type") or "",
            doc.get("match_type") or "",
            int((doc.get("settings") or {}).get("min_players") or 2),
        )
        groups.setdefault(key, []).append(doc)

    for (_section, _stage_type, match_type, min_players), group in groups.items():
        if match_type == "duel":
            continue
        if len(group) < 2:
            continue
        group.sort(key=lambda item: (item.get("order") or 0, item.get("match_key") or ""))
        seed_slots_by_match: list[list[dict]] = [
            [slot for slot in (doc.get("slots") or []) if (slot.get("source") or {}).get("type") == "seed"]
            for doc in group
        ]
        participants = []
        seen_registration_ids: set[str] = set()
        for slots in seed_slots_by_match:
            for slot in slots:
                registration_id = slot.get("registration_id")
                if not registration_id or registration_id in seen_registration_ids:
                    continue
                source = slot.get("source") or {}
                participants.append({
                    "id": registration_id,
                    "user_id": slot.get("user_id"),
                    "seed": source.get("seed") or slot.get("seed") or 999999,
                })
                seen_registration_ids.add(registration_id)

        if not participants:
            continue
        participants.sort(key=lambda item: (int(item.get("seed") or 999999), item.get("id") or ""))
        capacities = [len(slots) for slots in seed_slots_by_match]
        if len(participants) >= sum(capacities):
            continue
        target_counts = _balanced_entry_counts(capacities, len(participants), int(min_players or 2))

        for slots in seed_slots_by_match:
            for slot in slots:
                _clear_seed_slot(slot, preview)

        target_slots: list[dict] = []
        for slot_index in range(max(capacities)):
            for match_index, slots in enumerate(seed_slots_by_match):
                if slot_index >= target_counts[match_index]:
                    continue
                if slot_index < len(slots):
                    target_slots.append(slots[slot_index])

        for registration, slot in zip(participants, target_slots):
            _fill_seed_slot(slot, registration)

        for doc in group:
            if preview:
                doc["status"] = "preview"
            else:
                doc["status"] = _ready_status_for_slots(doc.get("slots") or [], int((doc.get("settings") or {}).get("min_players") or 2))


def _apply_auto_byes(docs: list[dict], draw_rng=None, draw_now: bool = True) -> None:
    """Freilose beim Bau (#1549): ein Spiel mit genau einem Teilnehmer und keinem offenen Zufluss ist kampflos
    entschieden - der Sieger geht nur den Sieger-Weg weiter, nie ins Loser Bracket oder Spiel um Platz 3. Dieselbe
    Kette läuft später nach jedem Ergebnis (services/match_v2_results.resolve_walkovers). Gemischt (#1548): ist eine
    ganze Runde schon beim Bau kampflos entschieden, wird ihre Folgerunde gleich ausgelost."""
    by_id = {doc["id"]: doc for doc in docs}
    ordered = sorted(docs, key=lambda item: (item.get("round") or 0, item.get("order") or 0))
    resolve_walkovers([doc["id"] for doc in ordered], by_id, {}, _now_utc().isoformat(), rng=draw_rng, draw_now=draw_now)


def _reset_rule(spec: BracketMatchSpec, by_key: dict[str, BracketMatchSpec]) -> dict | None:
    """Ein Duell aus ``W:X:1`` und ``W:X:2`` desselben Duells X ist das Reset-Spiel zu X (Modulbeschreibung)."""
    sources = spec.sources
    if len(sources) != 2 or any(source.get("type") != "rank" or source.get("flow") != "W" for source in sources):
        return None
    keys = {source["match_key"] for source in sources}
    if len(keys) != 1 or {int(source["rank"]) for source in sources} != {1, 2}:
        return None
    origin = by_key.get(next(iter(keys)))
    if not origin or len(origin.sources) != 2:
        return None
    return {"of_match_key": origin.key, "upper_slot": 1}


def _effective_qualifiers(doc: dict, default: int) -> int:
    """Die Quote eines Laufs ist, was der Baum von ihm weiterleitet (#1549: kleinere Läufe schicken weniger weiter).
    Nur für Läufe ohne Verlierer-Weg - sonst verschöbe sich die Zählung von ``L:``-Verweisen."""
    advancement = doc.get("advancement") or []
    if not advancement or any(entry.get("flow") != "W" for entry in advancement):
        return default
    ranks = {int(entry.get("rank") or 0) for entry in advancement}
    return max(1, min(max(ranks), default)) if ranks else default


def build_matches_v2_from_schema(tournament: dict, stage: dict, registrations: list[dict],
                                 preview: bool = False,
                                 rng: random.Random | None = None,
                                 draw_rng=None,
                                 defer_draws: bool = False) -> list[dict]:
    """``rng``: Setzliste bei zufälligem Seeding. ``draw_rng``: das Los beim Mischen (#1548), sonst ``secrets``.
    ``defer_draws``: kein Los beim Bau (Strukturplan) - gelost wird beim Anwenden (``apply_deferred_draws``)."""
    settings = stage.get("settings") or {}
    # Weiterkommen in vier Modi (#1590): jedes Spiel trägt den Modus, mit dem es gebaut wurde.
    advancement_mode = advancement_mode_of(tournament, settings)
    shuffle = advancement_mode in MIXED_MODES
    draw_rng = draw_rng or DRAW_RNG
    custom_schema = settings.get("schema") or settings.get("custom_schema") or settings.get("bracket_schema")
    league_draw = (shuffle and not preview and not defer_draws
                   and (stage.get("stage_type") or "") == "league" and not custom_schema)
    schema = _resolve_schema(tournament, stage, registrations, preview, draw_rng if league_draw else None)
    specs = parse_custom_bracket_schema(schema)
    _validate_stage_flow(tournament, stage, specs)
    rounds = infer_rounds(specs)
    ordered_regs = _ordered_registrations(
        registrations,
        tournament.get("seeding_mode") or "random",
        rng,
    )
    seed_to_reg = {index + 1: reg for index, reg in enumerate(ordered_regs)}
    now = _now_utc().isoformat()
    match_type = stage.get("match_type") or settings.get("match_type") or "ffa"
    stage_type = stage.get("stage_type") or "custom_bracket"
    min_players = int(settings.get("min_players") or (2 if match_type == "ffa" else 2))
    qualifiers_per_match = int(settings.get("qualifiers_per_match") or (2 if match_type == "ffa" else 1))

    docs: list[dict] = []
    by_key: dict[str, dict] = {}
    spec_by_key = {spec.key: spec for spec in specs}
    for spec in specs:
        slots = []
        has_ref = False
        filled_count = 0
        for idx, source in enumerate(spec.sources, start=1):
            slot = {
                "slot": idx,
                "source": dict(source),
                "registration_id": None,
                "user_id": None,
                "seed": source.get("seed"),
                "status": "pending",
            }
            if source.get("type") == "seed":
                reg = seed_to_reg.get(int(source["seed"]))
                if reg:
                    slot["registration_id"] = reg.get("id")
                    slot["user_id"] = reg.get("user_id")
                    slot["status"] = "filled"
                    filled_count += 1
                else:
                    slot["status"] = "preview" if preview else "bye"
            elif source.get("type") == "bye":
                slot["status"] = "bye"
            else:
                has_ref = True
            slots.append(slot)

        doc = {
            "id": _new_id(),
            "tournament_id": tournament["id"],
            "stage_id": stage["id"],
            "stage_number": stage.get("number"),
            "stage_type": stage_type,
            "match_type": match_type,
            "match_key": spec.key,
            "section": spec.section,
            "round": rounds[spec.key],
            "round_name": spec.round_name_hint or f"Runde {rounds[spec.key]}",
            "order": spec.order,
            "slots": slots,
            "results": [],
            "advancement": [],
            "settings": {
                # Ein Spiel braucht nie mehr Teilnehmer, als es Plätze hat - sonst bliebe ein kleiner Lauf ewig offen.
                "min_players": max(1, min(min_players, len(slots))),
                "match_size": len(slots),
                "qualifiers_per_match": qualifiers_per_match,
                **({"bracket_reset": reset_rule} if (reset_rule := _reset_rule(spec, spec_by_key)) else {}),
                "score_type": settings.get("score_type") or "points",
                "calculation": settings.get("calculation") or "points",
                "randomize_advancement_rounds": shuffle,
                # Nur ein gemischter Modus steht am Spiel (#1590) - der feste Baum bleibt, wie er immer gebaut wurde,
                # damit ein Strukturplan aus der Zeit davor beim Anwenden denselben Baum ergibt.
                **({"advancement_mode": advancement_mode} if shuffle else {}),
            },
            "status": "preview" if preview else ("ready" if not has_ref and filled_count >= min(min_players, len(slots)) else "pending"),
            "is_preview": bool(preview),
            "generation_mode": "preview" if preview else "seeded",
            "scheduled_at": None,
            "station_id": None,
            "created_at": now,
            "updated_at": now,
        }
        docs.append(doc)
        by_key[spec.key] = doc

    for doc in docs:
        for slot in doc["slots"]:
            source = slot.get("source") or {}
            if source.get("type") != "rank":
                continue
            ref_doc = by_key.get(source["match_key"])
            if not ref_doc:
                continue
            ref_doc["advancement"].append({
                "flow": source["flow"],
                "rank": source["rank"],
                "to_match_key": doc["match_key"],
                "to_match_id": doc["id"],
                "to_slot": slot["slot"],
            })
    for doc in docs:
        doc["settings"]["qualifiers_per_match"] = _effective_qualifiers(doc, qualifiers_per_match)
    if shuffle:
        mark_draw_groups(docs)
    if league_draw:
        # Liga (#1548): die Spieltage sind beim Bau gelost - das steht an jeder Partie.
        draw = {"id": _new_id(), "group": specs[0].section, "kind": "league", "trigger": "build", "drawn_at": now}
        for doc in docs:
            doc["draw"] = dict(draw)

    _compact_entry_seed_slots(docs, preview)

    if not preview:
        _apply_auto_byes(docs, draw_rng, draw_now=not defer_draws)

    return sorted(docs, key=lambda m: (m["round"], m["order"]))
