"""Map-Voting und Veto für Turniere - die Regeln ohne Datenbank (#2285, Teil 1; docs/entwicklung/turnier-map-voting.md).

Blatt-Modul wie ``league_veto_rules`` (D.3, #1618), auf dem es aufbaut: Turniere und Liga bleiben getrennte Systeme (Nr. 79), die
Simulation der Schritte (Pool, „jede Map nur einmal je Serie“, vervollständigbare Wahl) kommt aber aus derselben Quelle.

- **Vorlage je Turnier oder Phase:** ``{"default": Vorlage, "phases": {section: Vorlage}}`` - eine Phase ist die ``section`` des
  Spiels (``main``, ``loser``, ``grand_final`` …); ohne eigene Vorlage gilt ``default``.
- **Zwei Verfahren:** ``veto`` (Sperren, Wählen, Decider wie in der Liga, nur mit genau zwei Entries) und ``vote`` (echtes
  Map-Voting: je Position der Serie eine Abstimmung, eine Stimme je Match-Entry, beliebig viele Entries).
- **Solo und Team gleich:** Ein Entry ist die ``registration_id`` eines Slots - ob dahinter ein Spieler oder ein Team steht, sieht
  dieses Modul nicht.
- **Gleichstand** nach vorab festgelegter Regel (``tie_rule``), **offene oder verdeckte** Abstimmung: ``view`` und ``audit_entry``
  sind die einzigen Wege nach außen; verdeckt verraten sie fremde Stimmen weder während noch nach der Abstimmung.
"""
from __future__ import annotations

import re
import secrets

from services import league_veto_rules as rules

VOTE, VETO = "vote", "veto"
METHODS = (VOTE, VETO)
OPEN, HIDDEN = "open", "hidden"
VISIBILITIES = (OPEN, HIDDEN)
# Gleichstand: zuerst im Pool, das Los, oder die Stimme des am besten gesetzten Entries unter den Gleichständen.
TIE_POOL_ORDER, TIE_RANDOM, TIE_SEED = "pool_order", "random", "seed"
TIE_RULES = (TIE_POOL_ORDER, TIE_RANDOM, TIE_SEED)
ROUNDS_MAX = rules.POSITION_MAX
PHASES_MAX = 20
PHASE_RE = re.compile(r"^[a-z0-9_]{1,40}$")
DEFAULT_PHASE = "main"

VetoProblem = rules.VetoProblem


def defaults() -> dict:
    """Eine neue Vorlage: aus, Voting, offen, Gleichstand nach Pool-Reihenfolge, 60 Sekunden, keine Runden und Schritte."""
    return {"enabled": False, "method": VOTE, "visibility": OPEN, "tie_rule": TIE_POOL_ORDER, "step_seconds": 60,
            "rounds": [], "steps": []}


# ---------------------------------------------------------------- Vorlage: Form

def _choice(raw: dict, key: str, allowed: tuple, message: str):
    value = raw.get(key) or defaults()[key]
    if value not in allowed:
        raise VetoProblem(message)
    return value


def normalize(raw) -> dict:
    """Eine Vorlage aus einer Eingabe der Verwaltung - nur die Form. Ob sie zu Pool, Best of und Modusfolge passt, sagt
    ``template_problems``. Die Schritte des Vetos prüft ``league_veto_rules.normalize`` (ohne Vorgabe der Woche - die gibt es nur in der
    Liga)."""
    if not isinstance(raw, dict):
        raise VetoProblem("Die Vorlage für Map-Voting und Veto fehlt.")
    if set(raw) - set(defaults()):
        raise VetoProblem("Die Vorlage für Map-Voting und Veto enthält ein unbekanntes Feld.")
    enabled = raw.get("enabled", False)
    if not isinstance(enabled, bool):
        raise VetoProblem("Map-Voting an/aus: bitte ja oder nein.")
    method = _choice(raw, "method", METHODS, "Verfahren: bitte „Voting“ oder „Veto“ wählen.")
    visibility = _choice(raw, "visibility", VISIBILITIES, "Abstimmung: bitte „offen“ oder „verdeckt“ wählen.")
    tie_rule = _choice(raw, "tie_rule", TIE_RULES, "Gleichstand: bitte „Pool-Reihenfolge“, „Los“ oder „Setzliste“ wählen.")
    steps = rules.normalize({"step_seconds": raw.get("step_seconds", 60), "steps": raw.get("steps") or []})
    if any(step["kind"] == rules.PRESET for step in steps["steps"]):
        raise VetoProblem("Eine Vorgabe der Woche gibt es nur in der Liga.")
    rounds_raw = raw.get("rounds") or []
    if not isinstance(rounds_raw, list):
        raise VetoProblem("Die Runden der Abstimmung sind keine Liste.")
    if len(rounds_raw) > ROUNDS_MAX:
        raise VetoProblem(f"Höchstens {ROUNDS_MAX} Runden je Abstimmung.")
    rounds = []
    for number, item in enumerate(rounds_raw, 1):
        if not isinstance(item, dict) or set(item) - {"mode", "position"}:
            raise VetoProblem(f"Runde {number}: unbekannte Angaben.")
        mode = " ".join(str(item.get("mode") or "").split())
        if not mode or len(mode) > 40:
            raise VetoProblem(f"Runde {number}: bitte den Modus wählen.")
        position = rules._int(item.get("position"), f"Runde {number}: Position", 1, rules.POSITION_MAX)
        rounds.append({"mode": mode, "position": position})
    return {"enabled": enabled, "method": method, "visibility": visibility, "tie_rule": tie_rule,
            "step_seconds": steps["step_seconds"], "rounds": rounds, "steps": steps["steps"]}


def normalize_config(raw) -> dict:
    """Die Einstellung eines Turniers: ``default`` und je Phase eine eigene Vorlage."""
    if raw is None:
        return {"default": defaults(), "phases": {}}
    if not isinstance(raw, dict) or set(raw) - {"default", "phases"}:
        raise VetoProblem("Die Einstellung für Map-Voting und Veto enthält ein unbekanntes Feld.")
    phases_raw = raw.get("phases") or {}
    if not isinstance(phases_raw, dict):
        raise VetoProblem("Die Vorlagen je Phase sind keine Zuordnung.")
    if len(phases_raw) > PHASES_MAX:
        raise VetoProblem(f"Höchstens {PHASES_MAX} Phasen mit eigener Vorlage.")
    phases = {}
    for key, value in phases_raw.items():
        if not isinstance(key, str) or not PHASE_RE.match(key):
            raise VetoProblem("Eine Phase hat keinen gültigen Schlüssel.")
        phases[key] = normalize(value)
    return {"default": normalize(raw.get("default") or defaults()), "phases": phases}


def template_for(config, phase: str | None) -> dict | None:
    """Die aktive Vorlage für ein Spiel der Phase - ``None`` ohne Einstellung, mit Voting aus oder ohne Runden und Schritte. Ein von Hand
    verbogener Wert schaltet aus, er sperrt nichts."""
    try:
        normal = normalize_config(config)
    except VetoProblem:
        return None
    template = normal["phases"].get(phase or DEFAULT_PHASE) or normal["default"]
    if not template["enabled"]:
        return None
    if not (template["rounds"] if template["method"] == VOTE else template["steps"]):
        return None
    return template


# ---------------------------------------------------------------- Vorlage: Inhalt

def _vote_steps(template: dict) -> list[dict]:
    """Die Runden des Votings als Wahlen des Systems - so rechnet ``league_veto_rules`` den Pool."""
    return [{"kind": rules.PICK, "mode": item["mode"], "team": "A", "position": item["position"]}
            for item in sorted(template["rounds"], key=lambda item: item["position"])]


def template_problems(template: dict, *, pool: dict | None, best_of: int, order: list | None, repeat: str,
                      entries: int | None = None, labels: dict[str, str] | None = None) -> list[str]:
    """Was an der Vorlage nicht passt - deutsche Sätze, leer heißt: sie geht auf. ``entries`` (Anzahl der Entries im Spiel) prüft das
    Veto auf genau zwei und das Voting auf mindestens zwei."""
    out: list[str] = []
    if template["method"] == VETO:
        if entries is not None and entries != 2:
            out.append("Ein Veto braucht genau zwei Teilnehmer – für mehr bitte „Voting“ wählen.")
        return out + rules.template_problems({"steps": template["steps"]}, pool=pool, best_of=best_of, order=order,
                                             repeat=repeat, labels=labels)
    if entries is not None and entries < 2:
        out.append("Eine Abstimmung braucht mindestens zwei Teilnehmer.")
    if not template["rounds"]:
        return [*out, "Die Abstimmung hat noch keine Runden."]
    # Eine Runde ist eine Wahl: dieselben Sätze zu Position, Modusfolge und Poolgröße wie im Veto, nur mit „Runde“ statt „Schritt“.
    found = rules.template_problems({"steps": _vote_steps(template)}, pool=pool, best_of=best_of, order=order, repeat=repeat,
                                    labels=labels)
    return out + [line.replace("Schritt", "Runde") for line in found]


def fits_problem(template: dict, *, pool: dict | None, best_of: int, order: list | None, repeat: str, entries: int) -> str | None:
    """Warum die Vorlage für dieses Spiel nicht läuft - ``None``: sie passt."""
    if pool is None:
        return "Für dieses Spiel gilt kein Map-Pool."
    problems = template_problems(template, pool=pool, best_of=best_of, order=order, repeat=repeat, entries=entries)
    return problems[0] if problems else None


# ---------------------------------------------------------------- Entries

def entries_of(match: dict | None) -> list[str]:
    """Die Entries eines Spiels in Slot-Reihenfolge - Solo-Spieler und Teams gleich, jede ``registration_id`` einmal."""
    out: list[str] = []
    for slot in (match or {}).get("slots") or []:
        entry = slot.get("registration_id")
        if entry and entry not in out:
            out.append(entry)
    return out


# ---------------------------------------------------------------- Abstimmung

def open_round(remaining: dict[str, list[str]], template: dict, done: int, repeat: str) -> dict:
    """Die nächste Runde: Modus, Position und die wählbaren Maps (nur, was die Serie vervollständigbar lässt)."""
    steps = _vote_steps(template)[done:]
    if not steps:
        raise VetoProblem("Die Abstimmung ist schon zu Ende.", 409)
    options = rules.allowed_options(remaining, steps, repeat)
    if not options:
        raise VetoProblem("Für diese Runde ist keine Map mehr wählbar.", 409)
    return {"mode": steps[0]["mode"], "position": steps[0]["position"], "options": options, "votes": {}}


def cast(round_state: dict, entry: str, map_id: str, *, entries: list[str]) -> dict:
    """Eine Stimme abgeben - eine je Entry und Runde, danach endgültig. Gibt die Runde mit der neuen Stimme zurück."""
    if entry not in entries:
        raise VetoProblem("Nur Teilnehmer dieses Spiels stimmen ab.", 403)
    if entry in round_state["votes"]:
        raise VetoProblem("Für diese Runde ist schon abgestimmt.", 409)
    if map_id not in round_state["options"]:
        raise VetoProblem("Diese Map steht in dieser Runde nicht zur Wahl.")
    return {**round_state, "votes": {**round_state["votes"], entry: map_id}}


def complete(round_state: dict, entries: list[str]) -> bool:
    return all(entry in round_state["votes"] for entry in entries)


def counts(round_state: dict) -> dict[str, int]:
    """Stimmen je Map, alle wählbaren Maps in Pool-Reihenfolge (auch mit null)."""
    out = {map_id: 0 for map_id in round_state["options"]}
    for map_id in round_state["votes"].values():
        if map_id in out:
            out[map_id] += 1
    return out


def tally(round_state: dict, tie_rule: str, *, seeds: dict[str, int | None] | None = None, rng=None) -> dict:
    """Das Ergebnis einer Runde: ``map_id``, ``counts``, ``tied`` (die Maps mit den meisten Stimmen, falls mehr als eine) und ``by``
    (``votes`` oder die Regel, die entschieden hat). Ohne Stimmen sind alle wählbaren Maps gleichauf."""
    table = counts(round_state)
    best = max(table.values(), default=0)
    leaders = [map_id for map_id, value in table.items() if value == best]
    if not leaders:
        raise VetoProblem("Für diese Runde ist keine Map mehr wählbar.", 409)
    if len(leaders) == 1:
        return {"map_id": leaders[0], "counts": table, "tied": [], "by": "votes"}
    if tie_rule == TIE_RANDOM:
        winner = (rng or secrets.SystemRandom()).choice(leaders)
    elif tie_rule == TIE_SEED:
        winner = _by_seed(round_state["votes"], leaders, seeds or {})
    else:
        winner = leaders[0]
    return {"map_id": winner, "counts": table, "tied": leaders, "by": tie_rule}


def _by_seed(votes: dict[str, str], leaders: list[str], seeds: dict[str, int | None]) -> str:
    """Die Stimme des am besten gesetzten Entries (kleinste Zahl), der für eine der gleichauf liegenden Maps gestimmt hat; ohne Setzliste
    die Pool-Reihenfolge."""
    ranked = sorted((seed, entry) for entry, seed in seeds.items()
                    if isinstance(seed, int) and not isinstance(seed, bool) and votes.get(entry) in leaders)
    return votes[ranked[0][1]] if ranked else leaders[0]


# ---------------------------------------------------------------- Nach außen

def view(round_state: dict, visibility: str, *, viewer: str | None, closed: bool) -> dict:
    """Was eine Ansicht von einer Runde zeigt. Offen: alle Stimmen und Zahlen. Verdeckt: nur wer schon abgestimmt hat und die eigene
    Stimme; die Zahlen erst nach dem Ende, wer was gewählt hat nie."""
    voted = [entry for entry in round_state["votes"]]
    out = {"mode": round_state["mode"], "position": round_state["position"], "options": list(round_state["options"]), "voted": voted}
    if viewer in round_state["votes"]:
        out["own"] = round_state["votes"][viewer]
    if visibility == OPEN:
        out["votes"] = dict(round_state["votes"])
        out["counts"] = counts(round_state)
    elif closed:
        out["counts"] = counts(round_state)
    return out


def audit_entry(round_state: dict, entry: str, visibility: str) -> dict:
    """Was Protokoll und Ereignisse über eine Stimme erfahren - verdeckt ohne die Map."""
    out = {"mode": round_state["mode"], "position": round_state["position"], "entry": entry}
    if visibility == OPEN:
        out["map_id"] = round_state["votes"].get(entry)
    return out
