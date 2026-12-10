"""Standings projections over canonical competition matches."""

from __future__ import annotations

# ``is_bye`` (#2336) steht bei der einen Regel für Spiele und Siege (services/match_winner, #2337) und bleibt hier importierbar.
from services.graph_swiss import swiss_settings, swiss_state
from services.match_winner import is_bye, is_real_match, no_show_ids, participant_ids, won_by
from services.round_labels import TABLE_FORMATS, TABLE_STAGE_TYPES, section_kind
from services.scoring_rules import maps_mode, rank_with_ties


TERMINAL_MATCH_STATUSES = {"completed", "forfeit"}
# Wer in der Rangliste steht (#2121): angenommen oder eingecheckt - Warteliste, Ausstehend und Abgelehnt nie.
STANDING_REGISTRATION_STATUSES = {"approved", "checked_in"}


def _safe_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _display_name(registration: dict) -> str:
    return (
        registration.get("display_name")
        or registration.get("ingame_name")
        or (registration.get("user") or {}).get("display_name")
        or "Teilnehmer"
    )


def _sole_winner(match: dict) -> str | None:
    """The single winner, or nothing when the match ended level.

    The graph engine expresses a draw as two participants sharing rank 1, so
    picking the first winner it finds would silently turn every draw into a win.

    Ergebnisse direkt aus ``matches_v2`` (Einzug aus der Gruppe, #1778) tragen nur ``rank``, kein ``outcome``. Dann
    gilt der alleinige Platz 1, wie in ``services.match_winner``; wer nicht erschienen ist (``forfeit``) oder nicht ins
    Ziel kam, gewinnt nie (#2844: sonst war jedes Spiel dort ein Unentschieden, auch ein kampflos gewertetes).
    """
    results = [result for result in match.get("results") or [] if isinstance(result, dict)]
    if not any(result.get("outcome") for result in results):
        firsts = [result for result in results if _safe_int(result.get("rank"), 0) == 1]
        if len(firsts) == 1 and not firsts[0].get("forfeit") and not firsts[0].get("dnf"):
            return firsts[0].get("registration_id")
        return None
    winners = [result.get("registration_id") for result in results if result.get("outcome") == "winner"]
    return winners[0] if len(winners) == 1 else None


def _duel_entries(match: dict) -> tuple[dict | None, dict | None, dict | None, dict | None]:
    slots = sorted(match.get("slots") or [], key=lambda slot: _safe_int(slot.get("position"), 999))
    slot_a = slots[0] if slots else None
    slot_b = slots[1] if len(slots) > 1 else None
    results = {row.get("registration_id"): row for row in match.get("results") or []}
    result_a = results.get((slot_a or {}).get("registration_id"))
    result_b = results.get((slot_b or {}).get("registration_id"))
    return slot_a, slot_b, result_a, result_b


def _section_kind(match: dict) -> str:
    return section_kind(match.get("section"))


# Die Plätze auf dem Podest - wer im entscheidenden Lauf nicht erschienen ist, steht nie darauf (#2891).
PODIUM_PLACES = 3


def decided_places(matches: list[dict]) -> dict[str, int]:
    """Welche Plätze der Baum selbst schon vergeben hat (#1549): das entscheidende Spiel schlägt jede Zählung.

    Grand Final (das letzte gespielte - ein nicht nötiger Reset zählt nicht) vergibt Platz 1 und 2, ein Finallauf mit
    mehr Leuten alle seine Plätze (#2870); sonst das Finale der Siegerrunde; im Doppel-K.-o. ist der Sieger der
    Verliererrunde Zweiter, wenn es kein Grand Final gibt, und ihr Finalverlierer Dritter. Ein Finale mit mehreren
    Plätzen (FFA) vergibt alle seine Plätze, das Spiel um Platz 3 die Plätze 3 und 4. Nur die letzte Phase zählt.
    Wer in einem dieser Läufe (mehr als zwei Spieler) nicht erschienen ist, bekommt daraus keinen Platz (#2891,
    ``deciding_no_shows``)."""
    return _decided(matches)[0]


def deciding_no_shows(matches: list[dict]) -> set[str]:
    """Wer im Lauf, der die Plätze vergibt (Finale, Grand Final, Loser Final, Spiel um Platz 3), nicht erschienen ist
    (#2891) - nur in Läufen mit mehr als zwei Spielern; ein kampfloses Duell bleibt eine gewöhnliche Wertung."""
    return _decided(matches)[1]


def _decided(matches: list[dict]) -> tuple[dict[str, int], set[str]]:
    decided = [match for match in matches if match.get("status") in TERMINAL_MATCH_STATUSES and match.get("results")]
    if not decided:
        return {}, set()
    last_stage = max(_safe_int(match.get("stage_number")) for match in decided)
    decided = [match for match in decided if _safe_int(match.get("stage_number")) == last_stage]
    by_kind: dict[str, list[dict]] = {}
    for match in decided:
        by_kind.setdefault(_section_kind(match), []).append(match)
    # Nur das Loser Bracket derselben Phase zählt - eines aus einer Vorrunde ändert nichts am Finale danach.
    has_loser_bracket = any(
        _section_kind(match) == "loser" and _safe_int(match.get("stage_number")) == last_stage for match in matches
    )

    def last_of(kind: str) -> dict | None:
        rows = by_kind.get(kind) or []
        if not rows:
            return None
        top_round = max(_safe_int(row.get("round")) for row in rows)
        final_round = [row for row in rows if _safe_int(row.get("round")) == top_round]
        return final_round[0] if len(final_round) == 1 else None

    def heat_no_shows(match: dict | None) -> set[str]:
        # Nur im Lauf mit mehr als zwei Spielern - ein kampfloses Duell bleibt eine gewöhnliche Wertung.
        return no_show_ids(match) if match and len(participant_ids(match)) > 2 else set()

    # Wer in einem entscheidenden Lauf fehlte, danach aber in einem späteren angetreten ist, gilt nicht als abwesend
    # (Befund zu #2891: im Doppel-K.-o. im Finale der Siegerrunde gefehlt, dann Loser Final und Grand Final gewonnen).
    # Reihenfolge im Baum: Finale der Siegerrunde und Spiel um Platz 3, dann Loser Final, zuletzt Grand Final.
    absent: set[str] = set()
    for kind in ("main", "bronze", "loser", "grand_final"):
        match = last_of(kind)
        if match:
            absent -= participant_ids(match) - no_show_ids(match)
            absent |= heat_no_shows(match)

    def ranked(match: dict | None) -> list[str]:
        missing = heat_no_shows(match)
        rows = sorted((row for row in (match or {}).get("results") or []
                       if row.get("registration_id") and row["registration_id"] not in missing),
                      key=lambda row: _safe_int(row.get("rank"), 999))
        return [row["registration_id"] for row in rows]

    places: dict[str, int] = {}

    def place(registration_id: str | None, rank: int) -> None:
        if registration_id and registration_id not in places and rank not in places.values():
            places[registration_id] = rank

    grand_final = ranked(last_of("grand_final"))
    main_final = ranked(last_of("main"))
    loser_final = ranked(last_of("loser"))
    if grand_final:
        # Ein Finallauf mit mehr als zwei Leuten (``[FINAL]`` zu viert, #2870) vergibt alle seine Plätze - sonst
        # entschied die Zählung über Platz 3, und Podest und Pokal gingen an den Vierten oder an jemanden ohne Finale.
        for index, registration_id in enumerate(grand_final, start=1):
            place(registration_id, index)
    elif has_loser_bracket:
        place(main_final[0] if main_final else None, 1)
        place(loser_final[0] if loser_final else None, 2)
    else:
        for index, registration_id in enumerate(main_final, start=1):
            place(registration_id, index)
    if has_loser_bracket and len(loser_final) > 1:
        place(loser_final[1], 3)
    for index, registration_id in enumerate(ranked(last_of("bronze"))[:2], start=3):
        place(registration_id, index)
    return places, absent


def stage_standings(matches: list[dict], registrations: list[dict]) -> list[dict]:
    places, absent = _decided(matches)
    rank_map = {
        registration["id"]: {
            "registration_id": registration["id"],
            # Team-Kennung wie in der öffentlichen Anmeldung (#1593): „mit deinem Team“ auch im K.-o.
            "team_id": registration.get("team_id"),
            "display_name": _display_name(registration),
            "played": 0,
            "won": 0,
            "top2": 0,
            "lost": 0,
            "points": 0,
            "rank_sum": 0,
            "furthest_round": 0,
            "best_rank": None,
            # Freilos-Spiele (#2336): stehen nicht in ``played``/``won``, zählen aber für die Reihenfolge wie bisher.
            "byes": 0,
        }
        for registration in registrations
        if registration.get("id")
    }
    # Siege samt Freilos - nur für die Sortierung, damit sich kein Platz verschiebt (Saisonpunkte, Preise, Pokale).
    bye_wins: dict[str, int] = {}
    for match in matches:
        if match.get("status") not in TERMINAL_MATCH_STATUSES:
            continue
        # Ein Freilos ist kein Spiel und kein Sieg (#2336, wie #1796): angezeigt wird es nicht als Spiel.
        bye = is_bye(match)
        for result in match.get("results") or []:
            registration_id = result.get("registration_id")
            if registration_id not in rank_map:
                continue
            rank = _safe_int(result.get("rank"), 999)
            row = rank_map[registration_id]
            row["rank_sum"] += rank
            row["furthest_round"] = max(row["furthest_round"], _safe_int(match.get("round")))
            row["best_rank"] = rank if row["best_rank"] is None else min(row["best_rank"], rank)
            if bye:
                row["byes"] += 1
                if rank == 1:
                    bye_wins[registration_id] = bye_wins.get(registration_id, 0) + 1
            else:
                row["played"] += 1
                if rank == 1:
                    row["won"] += 1
                else:
                    # Jeder Platz hinter dem ersten ist eine Niederlage (#2121) - sonst stand im K.-o. bei „N“ immer 0.
                    row["lost"] += 1
            if rank <= 2:
                row["top2"] += 1
            score = result.get("points")
            if score is None:
                score = result.get("score")
            if isinstance(score, (int, float)):
                row["points"] += score
    rows = list(rank_map.values())
    for row in rows:
        # Durchschnitt wie vor #2336 samt Freilos - er ist Teil der Reihenfolge.
        entries = row["played"] + row["byes"]
        row["avg_rank"] = round(row["rank_sum"] / entries, 2) if entries else None
    rows.sort(
        key=lambda row: (
            # Vom Baum vergebene Plätze zuerst (Platz 1 vor Platz 2), dann die Zählung - Siege samt Freilos (#2336).
            -places.get(row["registration_id"], 10_000),
            row["furthest_round"],
            row["won"] + bye_wins.get(row["registration_id"], 0),
            row["top2"],
            row["points"],
            -(row["avg_rank"] or 999),
        ),
        reverse=True,
    )
    # Nicht erschienen im entscheidenden Lauf (#2891): nie aufs Podest. Wer anwesend war, rückt nach; die Person steht
    # gleich dahinter. Rückt niemand nach, bleibt der Platz auf dem Podest frei - sie steht trotzdem erst auf Platz 4.
    # Verschoben wird nur nach unten: wer ohnehin hinter dem Podest steht (etwa im Loser Final gefehlt und damit nicht
    # im Grand Final), behält seinen Platz und rückt nie vor jemanden, der weiter gekommen ist.
    absent &= set(rank_map)
    if absent:
        podium_end, seen = len(rows), 0
        for index, row in enumerate(rows):
            if row["registration_id"] not in absent:
                seen += 1
                if seen == PODIUM_PLACES:
                    podium_end = index + 1
                    break
        head = rows[:podium_end]
        rows = (
            [row for row in head if row["registration_id"] not in absent]
            + [row for row in head if row["registration_id"] in absent]
            + rows[podium_end:]
        )
    for index, row in enumerate(rows, start=1):
        row["rank"] = max(index, PODIUM_PLACES + 1) if row["registration_id"] in absent else index
        if row["registration_id"] in absent:
            row["no_show_final"] = True
    return rows


def elimination_standings(matches: list[dict], registrations: list[dict]) -> list[dict]:
    rank_map = {
        registration["id"]: {
            "registration_id": registration["id"],
            "team_id": registration.get("team_id"),
            "display_name": _display_name(registration),
            "furthest_round": 0,
            "wins": 0,
            "losses": 0,
        }
        for registration in registrations
        if registration.get("id")
    }
    for match in matches:
        round_number = _safe_int(match.get("round"))
        for slot in match.get("slots") or []:
            registration_id = slot.get("registration_id")
            if registration_id in rank_map:
                rank_map[registration_id]["furthest_round"] = max(
                    rank_map[registration_id]["furthest_round"],
                    round_number,
                )
        if match.get("status") not in TERMINAL_MATCH_STATUSES:
            continue
        for result in match.get("results") or []:
            registration_id = result.get("registration_id")
            if registration_id not in rank_map:
                continue
            outcome = result.get("outcome")
            if outcome == "winner" or (outcome is None and _safe_int(result.get("rank"), 999) == 1):
                rank_map[registration_id]["wins"] += 1
            elif outcome in {"loser", "forfeit"} or (outcome is None and result.get("rank") is not None):
                rank_map[registration_id]["losses"] += 1
    rows = list(rank_map.values())
    rows.sort(key=lambda row: (row["furthest_round"], row["wins"], -row["losses"]), reverse=True)
    for index, row in enumerate(rows, start=1):
        row["rank"] = index
    return rows


TABLE_TIEBREAK_FIELDS = {"wins": "won", "score_diff": "score_diff", "score_for": "score_for"}


def table_rules(tournament: dict | None) -> dict | None:
    """Punkte und Gleichstand einer Liga aus ``tournament.scoring_rules`` (docs/LIGA.md), normalisiert. ``None`` ohne
    Feld - dann gilt die Tabelle wie bisher (3/1/0, Punkte → Siege → Differenz)."""
    raw = (tournament or {}).get("scoring_rules")
    if not isinstance(raw, dict):
        return None
    from services.scoring_rules import normalize_rules

    try:
        return normalize_rules(raw)
    except ValueError:
        return None


# Gleichstand in Turnier-Tabellen (#1559): Gruppenphase und „Jeder gegen jeden“ ohne Liga-Regeln. Die Reihenfolge steht
# am Turnier (``table_tiebreakers``); ohne das Feld gilt wie bisher Siege, dann Differenz.
TOURNAMENT_TABLE_TIEBREAKERS = ("head_to_head", "score_diff", "score_for", "wins")
LEGACY_TABLE_TIEBREAKERS = ("wins", "score_diff")
TOURNAMENT_MATCH_POINTS = {"win": 3, "draw": 1, "loss": 0}
SWISS_MATCH_POINTS = {"win": 1, "draw": 0.5, "loss": 0}


def tournament_table_tiebreakers(tournament: dict | None) -> list[str] | None:
    """Die Reihenfolge bei Punktgleichheit eines Turniers - ``None`` ohne Einstellung (dann rechnet die Tabelle wie vor
    #1559) und in einer Liga-Staffel (die rechnet nach den Regeln ihrer Season, ``scoring_rules``)."""
    if isinstance((tournament or {}).get("scoring_rules"), dict):
        return None
    raw = (tournament or {}).get("table_tiebreakers")
    if not isinstance(raw, (list, tuple)):
        return None
    chosen: list[str] = []
    for key in raw:
        if key in TOURNAMENT_TABLE_TIEBREAKERS and key not in chosen:
            chosen.append(key)
    return chosen


def rank_table(rows: list[dict], matches: list[dict], criteria: list[str], *, match_points: dict | None = None,
               head_to_head_criteria: list[str] | None = None, schedule: list[dict] | None = None,
               all_pairs: bool = False) -> None:
    """Die gemeinsame Stelle für Gleichstand (#1559): Punkte, dann ``criteria`` der Reihe nach - gerechnet von derselben
    Funktion wie die Liga-Staffel (``_rank_league``), samt direktem Vergleich mit Mini-Tabelle und neu gerechneter
    Restgruppe. Sortiert ``rows`` an Ort und Stelle, setzt ``rank`` (1, 2, 2, 4) und ``tiebreak`` (was entschied).

    ``match_points``: Punkte der Mini-Tabelle; ``all_pairs``: der direkte Vergleich zählt nur, wenn sich alle
    Punktgleichen untereinander getroffen haben (Schweizer System - dort spielt nicht jeder gegen jeden)."""
    for row in rows:
        row.setdefault("tiebreak", None)
    rules = {
        "table_tiebreakers": list(criteria),
        "match_points": dict(match_points or TOURNAMENT_MATCH_POINTS),
        "head_to_head_criteria": list(head_to_head_criteria or ("points", "score_diff", "score_for")),
        "exit_rule": "half",
    }
    _rank_league(rows, matches, rules, [], schedule=schedule, all_pairs=all_pairs)


def _round_robin_rows(matches: list[dict], registrations: list[dict], rules: dict | None = None) -> list[dict]:
    points = (rules or {}).get("match_points") or {"win": 3, "draw": 1, "loss": 0}
    win_points, draw_points, loss_points = points.get("win", 3), points.get("draw", 1), points.get("loss", 0)
    stats = {
        registration["id"]: {
            "registration_id": registration["id"],
            "user_id": registration.get("user_id"),
            "team_id": registration.get("team_id"),
            "display_name": _display_name(registration),
            "played": 0,
            "won": 0,
            "lost": 0,
            "drawn": 0,
            "score_for": 0,
            "score_against": 0,
            "points": 0,
        }
        for registration in registrations
        if registration.get("id")
    }
    for match in matches:
        if match.get("status") not in TERMINAL_MATCH_STATUSES:
            continue
        slot_a, slot_b, result_a, result_b = _duel_entries(match)
        registration_a = (slot_a or {}).get("registration_id")
        registration_b = (slot_b or {}).get("registration_id")
        score_a = (result_a or {}).get("score")
        score_b = (result_b or {}).get("score")
        score_a = score_a if isinstance(score_a, (int, float)) else 0
        score_b = score_b if isinstance(score_b, (int, float)) else 0
        if registration_a in stats:
            stats[registration_a]["played"] += 1
            stats[registration_a]["score_for"] += score_a
            stats[registration_a]["score_against"] += score_b
        if registration_b in stats:
            stats[registration_b]["played"] += 1
            stats[registration_b]["score_for"] += score_b
            stats[registration_b]["score_against"] += score_a
        winner_id = _sole_winner(match)
        if winner_id == registration_a and registration_a in stats:
            stats[registration_a]["won"] += 1
            stats[registration_a]["points"] += win_points
            if registration_b in stats:
                stats[registration_b]["lost"] += 1
                stats[registration_b]["points"] += loss_points
        elif winner_id == registration_b and registration_b in stats:
            stats[registration_b]["won"] += 1
            stats[registration_b]["points"] += win_points
            if registration_a in stats:
                stats[registration_a]["lost"] += 1
                stats[registration_a]["points"] += loss_points
        else:
            if registration_a in stats:
                stats[registration_a]["drawn"] += 1
                stats[registration_a]["points"] += draw_points
            if registration_b in stats:
                stats[registration_b]["drawn"] += 1
                stats[registration_b]["points"] += draw_points
    rows = list(stats.values())
    for row in rows:
        row["score_diff"] = row["score_for"] - row["score_against"]
    if rules is None:
        _rank_with_ties(rows, lambda row: (row["points"], row["won"], row["score_diff"]))
    else:
        # Liga (docs/LIGA.md): Punkte, dann die Gleichstands-Reihenfolge der Season (z. B. Differenz, mehr Maps).
        order = [TABLE_TIEBREAK_FIELDS[key] for key in rules.get("table_tiebreakers") or [] if key in TABLE_TIEBREAK_FIELDS]
        _rank_with_ties(rows, lambda row: (row["points"], *(row[field] for field in order)))
    return rows


def round_robin_standings(matches: list[dict], registrations: list[dict], rules: dict | None = None, *,
                          tournament: dict | None = None) -> list[dict]:
    """Liga, Round Robin und jede Gruppe: Punkte, Differenz, Form und Bewegung seit dem letzten Spieltag. ``rules``
    (``table_rules(tournament)``): Punkte je Sieg/Remis/Niederlage und Gleichstand einer Liga - ohne wie bisher. Mit
    ``rules`` rechnet die Tabelle der Liga-Staffel (E.1, ``_league_rows``); ``tournament`` liefert dazu Best of,
    Punktabzüge und Entscheide der Leitung."""
    if rules is None:
        # Turnier ohne Liga-Regeln (#1559): mit ``table_tiebreakers`` am Turnier die gemeinsame Rechnung, sonst wie bisher.
        criteria = tournament_table_tiebreakers(tournament)

        def compute(rows_matches, rows_registrations):
            rows = _round_robin_rows(rows_matches, rows_registrations, rules)
            if criteria is not None:
                # Der ganze Spielplan entscheidet, ob unter Punktgleichen alles gespielt ist - wie in der Liga.
                rank_table(rows, rows_matches, criteria, schedule=matches)
            return rows
        return _with_form_and_movement(compute, matches, registrations)
    effective = _league_matches(matches, registrations, rules, (tournament or {}).get("best_of"))
    # Der ganze Spielplan: Ob unter Punktgleichen alles gespielt ist, entscheidet er - auch für die Tabelle des vorigen
    # Spieltags (Bewegung), die nur einen Teil der Spiele sieht.
    context = {**(tournament or {}), "_schedule": effective}

    def league_compute(rows_matches, rows_registrations):
        return _league_rows(rows_matches, rows_registrations, rules, context)
    rows = _with_form_and_movement(league_compute, effective, registrations)
    # Angefochtene Ergebnisse (#1619, E.2, Nr. 30): Sie zählen vorläufig mit (``contested_result_mode: counts``) - die Zeile nennt,
    # wie viele ihrer Spiele „in Klärung“ sind. Mit ``excluded`` ist das Spiel ``disputed`` und zählt hier gar nicht.
    contested: dict[str, int] = {}
    for match in effective:
        if match.get("contested") and match.get("status") in TERMINAL_MATCH_STATUSES:
            for slot in match.get("slots") or []:
                if isinstance(slot, dict) and slot.get("registration_id"):
                    contested[slot["registration_id"]] = contested.get(slot["registration_id"], 0) + 1
    for row in rows:
        row["contested"] = contested.get(row.get("registration_id"), 0)
    return rows


# ---------------------------------------------------------------- Liga-Staffel (E.1, #1625, docs/LIGA.md)

EXIT_STATUSES = ("withdrawn", "disqualified")


def exit_of(registration: dict) -> dict | None:
    """Ist die Anmeldung ausgeschieden (Austritt, Auflösung als Austritt, Disqualifikation)? ``{kind, at}`` oder ``None``.
    ``removal_at`` setzt die öffentliche Tabelle, weil die Projektion der Anmeldung ``removal`` nicht mitgibt."""
    status = registration.get("status")
    if status not in EXIT_STATUSES:
        return None
    return {"kind": status, "at": registration.get("removal_at") or (registration.get("removal") or {}).get("at")}


def default_win_maps(match: dict, best_of_default=None) -> int:
    """Die Maps eines Default-Wins (Nr. 26): so viele, wie der Sieger eines Best of braucht - BO5 3, BO3 2, BO1 1."""
    best_of = _safe_int(match.get("best_of"), 0) or _safe_int(best_of_default, 0) or 1
    return best_of // 2 + 1


def _rewritten(match: dict, results: list[dict], **flags) -> dict:
    return {**match, "results": results, **flags}


def _league_matches(matches: list[dict], registrations: list[dict], rules: dict, best_of=None) -> list[dict]:
    """Die Spiele, wie die Tabelle einer Liga-Staffel sie zählt - als Kopien, das Spiel selbst bleibt unverändert:

    - Beide nicht erschienen (beide Seiten ``forfeit``): beide verlieren, keine Maps (Nr. 27).
    - Kampflos (Stand ``forfeit``): mit ``forfeit_score: best_of`` bekommt der Sieger die Maps des Best of (Nr. 26).
    - ``exit_rule: all_for_opponents``: jedes Spiel eines ausgeschiedenen Teams zählt wie ein Default-Win für den Gegner,
      ein Spiel zweier ausgeschiedener Teams für keinen (Nr. 48).
    """
    exits = {row["id"]: exit_of(row) for row in registrations if row.get("id")}
    for_opponents = rules.get("exit_rule") == "all_for_opponents"
    # Mit Map-Punkten (#2312) zählt kampflos immer mit den Maps des Best of - sonst bekäme der Sieger 0 Punkte.
    best_of_maps = rules.get("forfeit_score") == "best_of" or maps_mode(rules)
    out: list[dict] = []
    for match in matches:
        slot_a, slot_b, result_a, result_b = _duel_entries(match)
        side_a = (slot_a or {}).get("registration_id")
        side_b = (slot_b or {}).get("registration_id")
        if match.get("status") not in TERMINAL_MATCH_STATUSES or not side_a or not side_b:
            out.append(match)
            continue
        maps = default_win_maps(match, best_of)
        gone_a = for_opponents and bool(exits.get(side_a))
        gone_b = for_opponents and bool(exits.get(side_b))
        if gone_a and gone_b:
            continue
        if gone_a or gone_b:
            loser, winner = (side_a, side_b) if gone_a else (side_b, side_a)
            score = maps if best_of_maps else None
            out.append(_rewritten(match, [
                {"registration_id": winner, "rank": 1, "outcome": "winner", "score": score},
                {"registration_id": loser, "rank": 2, "outcome": "loser", "forfeit": True, "score": 0 if score else None},
            ], table_forfeit=loser, table_exit=loser))
            continue
        if (result_a or {}).get("forfeit") and (result_b or {}).get("forfeit"):
            out.append(_rewritten(match, [
                {"registration_id": side_a, "rank": 2, "outcome": "loser", "forfeit": True, "score": None},
                {"registration_id": side_b, "rank": 2, "outcome": "loser", "forfeit": True, "score": None},
            ], table_double_loss=True))
            continue
        winner = _sole_winner(match)
        if match.get("status") == "forfeit" and winner in (side_a, side_b):
            loser = side_b if winner == side_a else side_a
            if best_of_maps:
                out.append(_rewritten(match, [
                    {"registration_id": winner, "rank": 1, "outcome": "winner", "score": maps},
                    {"registration_id": loser, "rank": 2, "outcome": "loser", "forfeit": True, "score": 0},
                ], table_forfeit=loser))
            else:
                out.append({**match, "table_forfeit": loser})
            continue
        out.append(match)
    return out


def _league_rows(matches: list[dict], registrations: list[dict], rules: dict, context: dict) -> list[dict]:
    """Die Tabelle einer Liga-Staffel auf den Spielen aus ``_league_matches``: Zählung wie ``_round_robin_rows``, dazu
    kampflos, Punktabzug, Ausscheiden und die Reihenfolge nach ``table_tiebreakers`` (``_rank_league``)."""
    points = rules.get("match_points") or {"win": 3, "draw": 1, "loss": 0}
    win_points, draw_points, loss_points = points.get("win", 3), points.get("draw", 1), points.get("loss", 0)
    by_maps = maps_mode(rules)
    stats = {}
    for registration in registrations:
        if not registration.get("id"):
            continue
        stats[registration["id"]] = {
            "registration_id": registration["id"],
            "user_id": registration.get("user_id"),
            "team_id": registration.get("team_id"),
            "display_name": _display_name(registration),
            "played": 0, "won": 0, "lost": 0, "drawn": 0, "score_for": 0, "score_against": 0, "points": 0,
            "forfeit_won": 0, "forfeit_lost": 0, "deducted_points": 0,
            "exit": exit_of(registration), "tiebreak": None, "lead_decision": None,
        }

    def lose(registration_id: str | None, maps=0) -> None:
        if registration_id in stats:
            stats[registration_id]["lost"] += 1
            # Map-Punkte (#2312): auch der Verlierer bekommt seine gewonnenen Maps (3:2 ergibt 3 und 2).
            stats[registration_id]["points"] += maps if by_maps else loss_points

    for match in matches:
        if match.get("status") not in TERMINAL_MATCH_STATUSES:
            continue
        slot_a, slot_b, result_a, result_b = _duel_entries(match)
        registration_a = (slot_a or {}).get("registration_id")
        registration_b = (slot_b or {}).get("registration_id")
        score_a = (result_a or {}).get("score")
        score_b = (result_b or {}).get("score")
        score_a = score_a if isinstance(score_a, (int, float)) else 0
        score_b = score_b if isinstance(score_b, (int, float)) else 0
        for own, own_score, other_score in ((registration_a, score_a, score_b), (registration_b, score_b, score_a)):
            if own in stats:
                stats[own]["played"] += 1
                stats[own]["score_for"] += own_score
                stats[own]["score_against"] += other_score
        if match.get("table_double_loss"):
            for own in (registration_a, registration_b):
                lose(own)
                if own in stats:
                    stats[own]["forfeit_lost"] += 1
            continue
        forfeit_loser = match.get("table_forfeit")
        winner_id = _sole_winner(match)
        if winner_id == registration_a and registration_a in stats:
            stats[registration_a]["won"] += 1
            stats[registration_a]["points"] += score_a if by_maps else win_points
            lose(registration_b, score_b)
        elif winner_id == registration_b and registration_b in stats:
            stats[registration_b]["won"] += 1
            stats[registration_b]["points"] += score_b if by_maps else win_points
            lose(registration_a, score_a)
        else:
            for own, own_score in ((registration_a, score_a), (registration_b, score_b)):
                if own in stats:
                    stats[own]["drawn"] += 1
                    stats[own]["points"] += own_score if by_maps else draw_points
            continue
        if forfeit_loser:
            if forfeit_loser in stats:
                stats[forfeit_loser]["forfeit_lost"] += 1
            if winner_id in stats and winner_id != forfeit_loser:
                stats[winner_id]["forfeit_won"] += 1
    for deduction in context.get("point_deductions") or []:
        row = stats.get((deduction or {}).get("registration_id"))
        amount = (deduction or {}).get("points")
        if row is not None and isinstance(amount, (int, float)) and not isinstance(amount, bool) and amount > 0:
            row["deducted_points"] += amount
    rows = list(stats.values())
    for row in rows:
        row["points"] -= row["deducted_points"]
        row["score_diff"] = row["score_for"] - row["score_against"]
    _rank_league(rows, matches, rules, context.get("table_decisions") or [], schedule=context.get("_schedule"))
    return rows


# ``buchholz`` und ``median_buchholz`` gibt es nur im Schweizer System (#1559) - die Liga kann sie nicht wählen
# (``scoring_rules.TABLE_TIEBREAKERS``).
TIEBREAK_FIELDS = {"wins": "won", "score_diff": "score_diff", "score_for": "score_for",
                   "buchholz": "buchholz", "median_buchholz": "median_buchholz"}


def _partition(rows: list[dict], key) -> list[list[dict]]:
    """Gruppen gleicher Werte, größter Wert zuerst; innerhalb bleibt die Reihenfolge (stabil wie ``rank_with_ties``)."""
    groups: list[list[dict]] = []
    for row in sorted(rows, key=key, reverse=True):
        if groups and key(groups[-1][0]) == key(row):
            groups[-1].append(row)
        else:
            groups.append([row])
    return groups


def _mini_table(group: list[dict], matches: list[dict], rules: dict) -> dict[str, tuple]:
    """Mini-Tabelle (Nr. 42): nur die Spiele der Gruppe untereinander, sortiert nach ``head_to_head_criteria``."""
    ids = {row["registration_id"] for row in group}
    points = rules.get("match_points") or {"win": 3, "draw": 1, "loss": 0}
    by_maps = maps_mode(rules)
    mini = {registration_id: {"points": 0, "score_for": 0, "score_against": 0} for registration_id in ids}
    for match in matches:
        if match.get("status") not in TERMINAL_MATCH_STATUSES:
            continue
        slot_a, slot_b, result_a, result_b = _duel_entries(match)
        side_a = (slot_a or {}).get("registration_id")
        side_b = (slot_b or {}).get("registration_id")
        if side_a not in ids or side_b not in ids or side_a == side_b:
            continue
        for own, own_result, other_result in ((side_a, result_a, result_b), (side_b, result_b, result_a)):
            own_score = (own_result or {}).get("score")
            other_score = (other_result or {}).get("score")
            mini[own]["score_for"] += own_score if isinstance(own_score, (int, float)) else 0
            mini[own]["score_against"] += other_score if isinstance(other_score, (int, float)) else 0
        if match.get("table_double_loss"):
            mini[side_a]["points"] += 0 if by_maps else points.get("loss", 0)
            mini[side_b]["points"] += 0 if by_maps else points.get("loss", 0)
            continue
        if by_maps:
            # Map-Punkte (#2312): auch im direkten Vergleich zählen die gewonnenen Maps der Spiele untereinander.
            for own, own_result in ((side_a, result_a), (side_b, result_b)):
                own_score = (own_result or {}).get("score")
                mini[own]["points"] += own_score if isinstance(own_score, (int, float)) else 0
            continue
        winner_id = _sole_winner(match)
        if winner_id in (side_a, side_b):
            loser = side_b if winner_id == side_a else side_a
            mini[winner_id]["points"] += points.get("win", 3)
            mini[loser]["points"] += points.get("loss", 0)
        else:
            mini[side_a]["points"] += points.get("draw", 1)
            mini[side_b]["points"] += points.get("draw", 1)
    criteria = rules.get("head_to_head_criteria") or ["points", "score_diff", "score_for"]

    def value(entry: dict, name: str):
        return entry["score_for"] - entry["score_against"] if name == "score_diff" else entry[name]
    return {registration_id: tuple(value(entry, name) for name in criteria) for registration_id, entry in mini.items()}


def _head_to_head_complete(group: list[dict], matches: list[dict], schedule: list[dict] | None, *,
                           all_pairs: bool = False) -> bool:
    """Sind alle Spiele der Gruppe untereinander gespielt? Entscheidung des Obmanns zu E.1: sonst zählt der direkte
    Vergleich nicht. ``schedule``: der ganze Spielplan; ``matches``: was in dieser Tabelle zählt. ``all_pairs`` (#1559,
    Schweizer System): dazu muss jedes Paar der Gruppe mindestens einmal gegeneinander gespielt haben - in der Liga und
    in Gruppen steht das ohnehin im Spielplan."""
    ids = {row["registration_id"] for row in group}

    def sides_of(match: dict) -> list:
        return [slot.get("registration_id") for slot in match.get("slots") or [] if slot.get("registration_id")]

    def inside(match: dict) -> bool:
        sides = sides_of(match)
        return len(sides) == 2 and set(sides) <= ids and sides[0] != sides[1]

    decided = [match for match in matches if match.get("status") in TERMINAL_MATCH_STATUSES and inside(match)]
    played = {match.get("id") for match in decided}
    complete = all(match.get("id") in played for match in (schedule if schedule is not None else matches)
                   if inside(match) and match.get("status") != "cancelled" and not match.get("is_preview"))
    if complete and all_pairs:
        met = {frozenset(sides_of(match)) for match in decided}
        return len(met) == len(ids) * (len(ids) - 1) // 2
    return complete


def _decision_for(group: list[dict], decisions: list[dict]) -> dict | None:
    """Der Entscheid der Leitung für genau diese Gruppe - der jüngste, wenn es mehrere gäbe."""
    ids = {row["registration_id"] for row in group}
    matching = [decision for decision in decisions
                if isinstance(decision, dict) and set(decision.get("registration_ids") or []) == ids]
    return max(matching, key=lambda decision: str(decision.get("decided_at") or "")) if matching else None


def _rank_league(rows: list[dict], matches: list[dict], rules: dict, decisions: list[dict], *,
                 schedule: list[dict] | None = None, all_pairs: bool = False) -> None:
    """Reihenfolge der Liga-Staffel: Punkte, dann ``table_tiebreakers`` der Reihe nach (Nr. 25, 42). Ausgeschiedene mit
    ``all_for_opponents`` stehen unten (Nr. 43). Sortiert ``rows`` an Ort und Stelle und setzt ``rank`` (1, 2, 2, 4).
    Turnier-Tabellen rechnen über ``rank_table`` mit derselben Funktion (#1559); ``all_pairs`` siehe dort."""
    criteria = list(rules.get("table_tiebreakers") or [])

    def separated(part: list[dict], criterion: str) -> None:
        if len(part) == 1 and part[0]["tiebreak"] is None:
            part[0]["tiebreak"] = criterion

    def head_to_head(group: list[dict], index: int) -> list[list[dict]]:
        if not _head_to_head_complete(group, matches, schedule, all_pairs=all_pairs):
            # Noch nicht alles gespielt: das Kriterium fällt weg, es geht mit dem nächsten weiter.
            return resolve(group, index + 1)
        mini = _mini_table(group, matches, rules)
        parts = _partition(group, lambda row: mini[row["registration_id"]])
        if len(parts) == 1:
            return resolve(group, index + 1)
        out: list[list[dict]] = []
        for part in parts:
            separated(part, "head_to_head")
            # Restgruppe: Mini-Tabelle neu, nur mit ihren Spielen (Nr. 42).
            out.extend([part] if len(part) == 1 else head_to_head(part, index))
        return out

    def resolve(group: list[dict], index: int) -> list[list[dict]]:
        if len(group) == 1 or index >= len(criteria):
            return [group]
        criterion = criteria[index]
        if criterion == "head_to_head":
            return head_to_head(group, index)
        if criterion == "lead_decision":
            decision = _decision_for(group, decisions)
            if not decision:
                return resolve(group, index + 1)
            order = {registration_id: position for position, registration_id in enumerate(decision["registration_ids"])}
            info = {"id": decision.get("id"), "reason": decision.get("reason"), "decided_at": decision.get("decided_at"),
                    # Wie entschieden wurde (F.1, Nr. 156) - nur wenn die Leitung es angegeben hat.
                    **({"method": decision["method"]} if decision.get("method") else {})}
            for row in group:
                row["tiebreak"] = "lead_decision"
                row["lead_decision"] = info
            return [[row] for row in sorted(group, key=lambda row: order[row["registration_id"]])]
        field = TIEBREAK_FIELDS.get(criterion)
        if not field:
            return resolve(group, index + 1)
        parts = _partition(group, lambda row: row[field])
        out = []
        for part in parts:
            if len(parts) > 1:
                separated(part, criterion)
            out.extend(resolve(part, index + 1))
        return out

    bottom = rules.get("exit_rule") == "all_for_opponents"
    active = [row for row in rows if not (bottom and row.get("exit"))]
    gone = [row for row in rows if bottom and row.get("exit")]
    blocks: list[list[dict]] = []
    for group in _partition(active, lambda row: row["points"]):
        blocks.extend(resolve(group, 0))
    # Tabellenende (Nr. 43): wer später ausschied, steht weiter oben; Disqualifizierte immer unter den anderen.
    gone.sort(key=lambda row: str(row["exit"].get("at") or ""), reverse=True)
    gone.sort(key=lambda row: row["exit"]["kind"] == "disqualified")
    blocks.extend([row] for row in gone)
    position = 1
    ordered: list[dict] = []
    for block in blocks:
        for row in block:
            row["rank"] = position
            ordered.append(row)
        position += len(block)
    rows[:] = ordered


def swiss_standings(matches: list[dict], registrations: list[dict], tournament: dict | None = None) -> list[dict]:
    """Die Tabelle des Schweizer Systems. Mit ``swiss_settings`` am Turnier (#1559) gilt dessen Reihenfolge bei
    Punktgleichheit (Median-Buchholz, Buchholz, direkter Vergleich, Siege), und die Zeile sagt, wer nach der
    Abschlussregel weiter oder raus ist (``swiss_status``). Ohne das Feld rechnet sie wie vorher."""
    if not isinstance((tournament or {}).get("swiss_settings"), dict):
        return _with_form_and_movement(_swiss_rows, matches, registrations)
    settings = swiss_settings(tournament)

    def compute(rows_matches, rows_registrations):
        return _swiss_rows(rows_matches, rows_registrations, settings, schedule=matches)
    rows = _with_form_and_movement(compute, matches, registrations)
    _mark_swiss_progress(rows, matches, registrations, settings)
    return rows


def _mark_swiss_progress(rows: list[dict], matches: list[dict], registrations: list[dict], settings: dict) -> None:
    """``swiss_status`` je Zeile: ``advanced`` (weiter) oder ``eliminated`` (raus) nach der Abschlussregel. Mit fester
    Rundenzahl sind die besten ``top_n`` weiter, sobald die letzte Runde gewertet ist. Teilen sich mehrere den letzten
    Platz, der weiterkommt, und reichen die Plätze nicht für alle, sind sie ``tied`` („Gleichstand an der Grenze“) -
    wer von ihnen weiter ist, entscheidet die Turnierleitung. Wer nicht mehr teilnimmt (ausgetreten, disqualifiziert),
    bekommt keine Marke."""
    playing = {row["id"] for row in registrations
               if row.get("id") and (row.get("status") or "approved") in STANDING_REGISTRATION_STATUSES}
    rule = settings.get("end_rule")
    if rule == "wins_losses":
        for row in rows:
            if row["registration_id"] not in playing:
                continue
            if row["won"] >= settings["wins_to_advance"]:
                row["swiss_status"] = "advanced"
            elif row["lost"] >= settings["losses_to_exit"]:
                row["swiss_status"] = "eliminated"
    elif rule == "rounds" and settings.get("top_n"):
        if swiss_state(settings, sorted(playing), [match for match in matches if not match.get("is_preview")])["complete"]:
            top_n = settings["top_n"]
            # Nur wer noch teilnimmt, belegt einen Platz: Ein ausgetretenes Team auf Rang 1 macht seinen Platz frei.
            active = sorted((row for row in rows if row["registration_id"] in playing), key=lambda row: row["rank"])
            if not active:
                return
            cutoff = active[min(top_n, len(active)) - 1]["rank"]
            inside = [row for row in active if row["rank"] <= cutoff]
            # Mehr Teams als Plätze: Die Punktgleichen auf dem letzten dieser Ränge passen nicht alle hinein.
            shared = cutoff if len(inside) > top_n else None
            for row in inside:
                row["swiss_status"] = "tied" if row["rank"] == shared else "advanced"


# Der Wettbewerbsrang (#1593) wohnt seit #1741 im gemeinsamen Rechenkern; der alte Name bleibt als Weiterleitung.
_rank_with_ties = rank_with_ties


FORM_LENGTH = 5


def _played_in_order(matches: list[dict]) -> list[dict]:
    terminal = [match for match in matches if match.get("status") in TERMINAL_MATCH_STATUSES]
    return sorted(terminal, key=lambda match: (_safe_int(match.get("round")), _safe_int(match.get("order"))))


def _form(matches: list[dict]) -> dict[str, list[str]]:
    """Die letzten Spiele je Anmeldung als „W“ (Sieg), „D“ (Unentschieden), „L“ (Niederlage) - das jüngste rechts.

    Ein Freilos zählt wie in der Tabelle als Sieg.
    """
    form: dict[str, list[str]] = {}
    for match in _played_in_order(matches):
        slot_a, slot_b, _result_a, _result_b = _duel_entries(match)
        registration_a = (slot_a or {}).get("registration_id")
        registration_b = (slot_b or {}).get("registration_id")
        if registration_a and registration_b is None:
            form.setdefault(registration_a, []).append("W")
            continue
        winner_id = _sole_winner(match)
        for registration_id in (registration_a, registration_b):
            if not registration_id:
                continue
            # Beide nicht erschienen (E.1): für beide eine Niederlage, kein Unentschieden.
            letter = "L" if match.get("table_double_loss") else \
                "D" if winner_id is None else "W" if winner_id == registration_id else "L"
            form.setdefault(registration_id, []).append(letter)
    return {registration_id: letters[-FORM_LENGTH:] for registration_id, letters in form.items()}


def _with_form_and_movement(compute, matches: list[dict], registrations: list[dict]) -> list[dict]:
    """Pfeile in der Tabelle (#1179): der Platz nach dem vorigen Spieltag, solange der jüngste läuft.

    Verglichen wird mit der Tabelle ohne den jüngsten Spieltag, an dem schon ein Ergebnis steht. Gibt es davor keinen
    gespielten Spieltag, bleibt ``previous_rank`` leer - dann zeigt niemand einen Pfeil.
    """
    rows = compute(matches, registrations)
    played_rounds = sorted({_safe_int(match.get("round")) for match in _played_in_order(matches)})
    previous: dict[str, int] = {}
    if len(played_rounds) > 1:
        latest = played_rounds[-1]
        earlier = [match for match in matches if _safe_int(match.get("round")) < latest]
        previous = {row["registration_id"]: row["rank"] for row in compute(earlier, registrations)}
    form = _form(matches)
    for row in rows:
        row["form"] = form.get(row["registration_id"], [])
        row["previous_rank"] = previous.get(row["registration_id"])
    return rows


def _median_buchholz(opponent_points: list) -> float:
    """Median-Buchholz (#1559): die Punkte der Gegner ohne den besten und den schlechtesten - ein einzelner sehr starker
    oder sehr schwacher Gegner verzerrt den Wert dann nicht. Mit weniger als drei Gegnern zählt die einfache Summe."""
    if len(opponent_points) < 3:
        return sum(opponent_points)
    return sum(sorted(opponent_points)[1:-1])


def _swiss_rows(matches: list[dict], registrations: list[dict], settings: dict | None = None, *,
                schedule: list[dict] | None = None) -> list[dict]:
    stats = {
        registration["id"]: {
            "registration_id": registration["id"],
            "user_id": registration.get("user_id"),
            "team_id": registration.get("team_id"),
            "display_name": _display_name(registration),
            "points": 0,
            "played": 0,
            "won": 0,
            "drawn": 0,
            "lost": 0,
            "opponents": [],
        }
        for registration in registrations
        if registration.get("id")
    }
    for match in matches:
        if match.get("status") not in TERMINAL_MATCH_STATUSES:
            continue
        slot_a, slot_b, _result_a, _result_b = _duel_entries(match)
        registration_a = (slot_a or {}).get("registration_id")
        registration_b = (slot_b or {}).get("registration_id")
        if registration_a in stats and registration_b is None:
            # Freilos: zaehlt als voller Punkt, aber gegen niemanden.
            stats[registration_a]["played"] += 1
            stats[registration_a]["won"] += 1
            stats[registration_a]["points"] += 1
            continue
        if registration_a not in stats or registration_b not in stats:
            continue
        stats[registration_a]["played"] += 1
        stats[registration_b]["played"] += 1
        stats[registration_a]["opponents"].append(registration_b)
        stats[registration_b]["opponents"].append(registration_a)
        winner_id = _sole_winner(match)
        if winner_id == registration_a:
            stats[registration_a]["won"] += 1
            stats[registration_a]["points"] += 1
            stats[registration_b]["lost"] += 1
        elif winner_id == registration_b:
            stats[registration_b]["won"] += 1
            stats[registration_b]["points"] += 1
            stats[registration_a]["lost"] += 1
        else:
            stats[registration_a]["drawn"] += 1
            stats[registration_b]["drawn"] += 1
            stats[registration_a]["points"] += 0.5
            stats[registration_b]["points"] += 0.5
    criteria = None if settings is None else list(settings.get("tiebreakers") or [])
    for row in stats.values():
        opponent_points = [stats[opponent]["points"] for opponent in row["opponents"] if opponent in stats]
        row["buchholz"] = sum(opponent_points)
        if criteria and "median_buchholz" in criteria:
            row["median_buchholz"] = _median_buchholz(opponent_points)
        row.pop("opponents", None)
    rows = list(stats.values())
    if criteria is None:
        _rank_with_ties(rows, lambda row: (row["points"], row["buchholz"], row["won"]))
    else:
        # Die Reihenfolge des Turniers (#1559) über die gemeinsame Rechnung; der direkte Vergleich zählt nur, wenn sich
        # alle Punktgleichen getroffen haben, und rechnet seine Mini-Tabelle mit 1 und ½.
        rank_table(rows, matches, criteria, match_points=SWISS_MATCH_POINTS, head_to_head_criteria=["points"],
                   schedule=schedule, all_pairs=True)
    return rows


# Gruppenphase → K.-o.-Phase (#1778): Entscheidung bei Gleichstand (Begründung, wer, wann) und Widerspruch im Baum
# gehören nur der Leitung - jede Tabelle (Rangliste, Event, Saison, Profil) gibt die Gruppe ohne sie heraus.
STAFF_ONLY_GROUP_FIELDS = ("placement_decision", "advancement_conflict")


def public_group(group: dict) -> dict:
    return {key: value for key, value in (group or {}).items() if key not in STAFF_ONLY_GROUP_FIELDS}


def group_standings(matches: list[dict], registrations: list[dict], groups: list[dict], *,
                    tournament: dict | None = None) -> list[dict]:
    """Je Gruppe eine Tabelle. ``tournament`` (#1559): seine Reihenfolge bei Punktgleichheit (``table_tiebreakers``) gilt
    in jeder Gruppe für sich - der direkte Vergleich sieht nur die Spiele der Gruppe."""
    # Nur die Einstellung der Tabelle - Punktabzüge und Entscheide einer Liga gibt es in Gruppen nicht.
    table_settings = {"table_tiebreakers": tournament_table_tiebreakers(tournament)}
    registration_map = {registration["id"]: registration for registration in registrations if registration.get("id")}
    result = []
    for group in groups:
        group_id = group.get("id")
        section = f"group_{group.get('group_key')}"
        group_matches = [
            match
            for match in matches
            if match.get("group_id") == group_id or match.get("section") == section
        ]
        group_registrations = [
            registration_map[registration_id]
            for registration_id in group.get("participant_ids") or []
            if registration_id in registration_map
        ]
        result.append({
            "group": public_group(group),
            "standings": round_robin_standings(group_matches, group_registrations, tournament=table_settings),
        })
    return result


def standings_for_structure(
    tournament: dict,
    snapshot: dict,
    registrations: list[dict],
    *,
    groups: list[dict] = (),
) -> list[dict]:
    """Select the existing standings policy over one canonical read model."""

    matches = snapshot.get("matches") or []
    format_key = tournament.get("format")
    stage_matches = [match for match in matches if match.get("source", {}).get("engine") == "stage"]
    if stage_matches:
        # Der Speicher entscheidet nicht über die Tabelle: ein Schweizer Turnier
        # braucht Buchholz und ein Gruppenturnier seine Gruppentabellen, egal in
        # welcher Engine die Matches liegen.
        if format_key == "swiss":
            return swiss_standings(stage_matches, registrations, tournament)
        if format_key == "groups":
            return group_standings(stage_matches, registrations, list(groups), tournament=tournament)
        if format_key in {"round_robin", "league"}:
            return round_robin_standings(stage_matches, registrations, table_rules(tournament), tournament=tournament)
        return stage_standings(stage_matches, registrations)
    legacy_matches = [match for match in matches if match.get("source", {}).get("engine") == "legacy"]
    if format_key in {"round_robin", "league"}:
        return round_robin_standings(legacy_matches, registrations, table_rules(tournament), tournament=tournament)
    if format_key == "swiss":
        return swiss_standings(legacy_matches, registrations, tournament)
    if format_key == "groups":
        return group_standings(legacy_matches, registrations, list(groups), tournament=tournament)
    return elimination_standings(legacy_matches, registrations)


def _registration_ids_in(matches) -> set[str]:
    return {
        entry.get("registration_id")
        for match in matches
        for entry in [*(match.get("slots") or []), *(match.get("results") or [])]
        if entry.get("registration_id")
    }


def standing_registrations(registrations: list[dict], matches: list[dict]) -> list[dict]:
    """Die Anmeldungen der Rangliste (#2121): angenommen oder eingecheckt - und wer schon in einem Spiel steht.

    So bleibt, wer mit Spielen ausgeschieden ist (disqualifiziert, abgemeldet, nicht erschienen), mit ihnen in der
    Tabelle; Warteliste, Ausstehend, Abgelehnt und Nicht erschienen ohne Spiel stehen nie darin. Ohne Status gilt eine
    Anmeldung als angenommen (Altbestand). Im Baum zählt danach nur, wer gespielt hat (``played_registrations``).
    """
    in_matches = _registration_ids_in(matches)
    return [
        registration
        for registration in registrations
        if (registration.get("status") or "approved") in STANDING_REGISTRATION_STATUSES
        or registration.get("id") in in_matches
    ]


def played_registrations(registrations: list[dict], matches: list[dict], tournament: dict | None = None) -> list[dict]:
    """Steht der Baum fest, zählt nur, wer in mindestens einem Spiel stand (#2873) - für Rangliste, Auszeichnungen und
    Spielerzahl. Nicht, wer angemeldet war und nie eingecheckt hat, und nicht, wer zu spät kam und in kein Spiel mehr
    rückte. Fest ist der Baum mit dem ersten Spiel außerhalb der Vorschau; abgesagte Spiele (zusammengelegte Läufe)
    zählen nicht. Tabellen (Liga, Jeder gegen jeden, Schweizer System, Gruppen) führen weiter alle - wer spät in eine
    Staffel kommt, steht dort ohne Spiel."""
    if (tournament or {}).get("format") in TABLE_FORMATS:
        return list(registrations)
    fixed = [match for match in matches if not match.get("is_preview") and match.get("status") != "cancelled"]
    if not fixed:
        return list(registrations)
    seated = _registration_ids_in(fixed)
    return [registration for registration in registrations if registration.get("id") in seated]


def has_results(matches: list[dict]) -> bool:
    """Steht schon ein echtes Ergebnis fest? Ein Freilos (ein Spiel mit nur einem Platz, beim Erzeugen gleich
    entschieden) zählt nicht - sonst stünden bei 6 Spielern sofort Plätze 1 bis 6 da."""
    def played(match: dict) -> bool:
        filled = {slot.get("registration_id") for slot in match.get("slots") or [] if slot.get("registration_id")}
        return len(filled) >= 2
    return any(match.get("status") in TERMINAL_MATCH_STATUSES and match.get("results") and played(match) for match in matches)


def reached_labels(matches: list[dict], stages: list[dict] = (), tournament: dict | None = None) -> dict[str, str]:
    """Wie weit jemand im Baum kam (#2121), mit dem Namen der Runde wie im Baum: „Halbfinale“, „Winner Runde 3“,
    „Loser Final“, „Grand Final“ - bei mehreren Phasen mit der Phase davor („Finalrunde · Halbfinale“). Zählt das
    späteste Spiel (Phase, dann Runde), in dem die Anmeldung steht."""
    from services.round_labels import attach_round_labels

    playable = [dict(match) for match in matches
                if match.get("status") != "cancelled" and match.get("source", {}).get("engine") == "stage"]
    if not playable:
        return {}
    attach_round_labels(playable, list(stages or []), tournament)
    stage_names = {stage.get("id"): stage.get("name") for stage in stages or [] if isinstance(stage, dict)}
    multi = len({_safe_int(match.get("stage_number")) for match in playable}) > 1
    furthest: dict[str, tuple[tuple[int, int], dict]] = {}
    for match in playable:
        position = (_safe_int(match.get("stage_number")), _safe_int(match.get("round")))
        for slot in match.get("slots") or []:
            registration_id = slot.get("registration_id")
            if registration_id and (registration_id not in furthest or position > furthest[registration_id][0]):
                furthest[registration_id] = (position, match)
    labels = {}
    for registration_id, (_position, match) in furthest.items():
        label = match.get("round_label") or f"Runde {_safe_int(match.get('round'))}"
        stage_name = stage_names.get(match.get("stage_id"))
        labels[registration_id] = f"{stage_name} · {label}" if multi and stage_name else label
    return labels


# Wann ein Turnier sein Ergebnis hat - erst dann sagt der Weg „raus“ (vorher könnte noch ein Spiel kommen).
FINISHED_TOURNAMENT_STATUSES = {"completed", "results_published", "archived"}


def _round_phrase(label: str) -> str:
    """„im Halbfinale“, „im Grand Final“ - aber „in Runde 2“, „in Loser Runde 3“."""
    first = label.split(" ")[0].lower()
    second = (label.split(" ")[1:2] or [""])[0].lower()
    if first == "runde" or (first in {"winner", "loser"} and second == "runde"):
        return f"in {label}"
    return f"im {label}"


def _path_label(match: dict, rounds: dict[tuple, list[int]]) -> str:
    """Der Rundenname für den Weg: wie im Baum, aber die letzte Runde einer Baumseite heißt immer „Loser Final“ bzw.
    „Winner Final“ - erkannt an ihrer Stelle in der Seite, nicht an der Zahl im Namen (im Loser Bracket weicht die
    gespeicherte Runde von der gelesenen Nummer ab, „Loser Runde 6“ ist dort ``round`` 7)."""
    label = str(match.get("round_label") or "").strip()
    section = section_kind(match.get("section"))
    order = rounds.get((match.get("stage_id"), section)) or []
    last = bool(order) and _safe_int(match.get("round")) == order[-1]
    if last and section == "loser" and (not label or label.lower().startswith("loser")):
        return "Loser Final"
    if last and section == "main" and label.lower().startswith("winner"):
        # Ohne Loser Bracket (Doppel-K.-o. mit zwei Teilnehmern) ist das letzte Spiel schlicht das Finale.
        has_loser = bool(rounds.get((match.get("stage_id"), "loser")))
        return "Winner Final" if has_loser else "Finale"
    return label


def _single_winner(match: dict) -> str | None:
    """Die eine Anmeldung auf Platz 1 - bei Unentschieden oder ohne Sieger keine."""
    results = [row for row in match.get("results") or [] if row.get("registration_id")]
    firsts = [row for row in results if _safe_int(row.get("rank"), 999) == 1 or row.get("outcome") == "winner"]
    return firsts[0]["registration_id"] if len(firsts) == 1 else None


def place_paths(matches: list[dict], stages: list[dict] = (), tournament: dict | None = None,
                registrations: list[dict] | None = None) -> dict[str, str]:
    """Wie der Platz im Baum zustande kam (#2336): „Finale gewonnen“, „im Finale“, „Spiel um Platz 3 gewonnen“, „im
    Halbfinale raus“. Im K.-o. entscheidet die erreichte Runde den Platz, nicht die Zahl der Siege - das Podest sagt
    deshalb, wo jemand zuletzt spielte und ob er dieses Spiel gewann.

    Nur aus Fakten: das späteste echte Spiel (Phase, dann Runde) mit seinem Ergebnis für die Anmeldung, nur in einer
    Phase mit Duell-Baum (keine Läufe, keine Tabelle) und nur, wenn das Turnier beendet ist. Liegt danach noch ein
    gewonnenes Freilos (der Gegner wurde ausgeschlossen oder zog zurück), heißt es „Finale kampflos gewonnen“. Wer
    selbst ausgeschlossen ist oder zurückzog (Status außerhalb von angenommen/eingecheckt, ``registrations``), bekommt
    keinen Weg. Fehlt etwas davon, steht für die Anmeldung nichts da - das Podest zeigt dann wie bisher die Siege."""
    from services.round_labels import attach_round_labels, rounds_by_section, stage_kind

    if (tournament or {}).get("status") not in FINISHED_TOURNAMENT_STATUSES:
        return {}
    playable = [dict(match) for match in matches
                if match.get("status") != "cancelled" and match.get("source", {}).get("engine") == "stage"]
    if not playable:
        return {}
    attach_round_labels(playable, list(stages or []), tournament)
    rounds = rounds_by_section(playable)
    stage_types = {stage.get("id"): stage.get("stage_type") for stage in stages or [] if isinstance(stage, dict)}
    tournament_format = (tournament or {}).get("format")
    left = {reg.get("id") for reg in registrations or []
            if (reg.get("status") or "approved") not in STANDING_REGISTRATION_STATUSES}
    furthest: dict[str, tuple[tuple[int, int], dict]] = {}
    furthest_bye: dict[str, tuple[tuple[int, int], dict]] = {}
    for match in playable:
        target = furthest_bye if is_bye(match) else furthest
        position = (_safe_int(match.get("stage_number")), _safe_int(match.get("round")))
        for slot in match.get("slots") or []:
            registration_id = slot.get("registration_id")
            if registration_id and (registration_id not in target or position > target[registration_id][0]):
                target[registration_id] = (position, match)

    def knockout(match: dict) -> bool:
        kind = stage_kind(stage_types.get(match.get("stage_id")) or match.get("stage_type"), tournament_format,
                          match.get("match_type"))
        return kind == "knockout" and match.get("status") in TERMINAL_MATCH_STATUSES

    paths: dict[str, str] = {}
    for registration_id in set(furthest) | set(furthest_bye):
        if registration_id in left:
            continue
        real = furthest.get(registration_id)
        walkover = furthest_bye.get(registration_id)
        if walkover and (not real or walkover[0] > real[0]):
            # Das letzte „Spiel“ war ein Freilos: nur ein gewonnenes zählt als Weg - kampflos.
            match = walkover[1]
            label = _path_label(match, rounds)
            if knockout(match) and label and _single_winner(match) == registration_id:
                paths[registration_id] = f"{label} kampflos gewonnen"
            continue
        match = real[1]
        if not knockout(match):
            continue
        if not any(row.get("registration_id") == registration_id for row in match.get("results") or []):
            continue
        winner = _single_winner(match)
        if not winner:
            continue  # Unentschieden oder kein Sieger: kein Weg, der sich sicher sagen lässt.
        won = winner == registration_id
        label = _path_label(match, rounds)
        if not label:
            continue
        section = section_kind(match.get("section"))
        main_rounds = rounds.get((match.get("stage_id"), "main")) or []
        final_like = section in {"grand_final", "bronze"} or (
            section == "main" and main_rounds and _safe_int(match.get("round")) == main_rounds[-1])
        if won:
            paths[registration_id] = f"{label} gewonnen"
        elif final_like:
            paths[registration_id] = _round_phrase(label)
        else:
            paths[registration_id] = f"{_round_phrase(label)} raus"
    return paths


def games_won_text(won) -> str:
    """„4 Spiele gewonnen“, „1 Spiel gewonnen“, „kein Spiel gewonnen“ - die zweite Zeile unter dem Weg (#2336)."""
    count = _safe_int(won)
    if count <= 0:
        return "kein Spiel gewonnen"
    return f"{count} {'Spiel' if count == 1 else 'Spiele'} gewonnen"


def public_standings(
    tournament: dict,
    snapshot: dict,
    registrations: list[dict],
    *,
    groups: list[dict] = (),
    stages: list[dict] = (),
) -> list[dict]:
    """Die Rangliste, wie Website, App, PDF und TV sie zeigen (#2121).

    Nur die Anmeldungen aus ``standing_registrations`` - im Baum davon nur, wer gespielt hat (#2873). Ein K.-o.- oder FFA-Turnier vergibt Plätze erst mit dem ersten
    echten Ergebnis - vorher ist die Liste leer („Noch keine Ergebnisse“) statt Platz 1 bis N nach der Anmeldung; dort
    sagt ``reached``, wie weit jemand kam. Tabellen (Liga, Jeder gegen jeden, Schweizer System, Gruppen) stehen von
    Anfang an mit allen Teilnehmern.
    """
    matches = snapshot.get("matches") or []
    if tournament.get("format") in TABLE_FORMATS:
        return standings_for_structure(tournament, snapshot, standing_registrations(registrations, matches), groups=groups)
    if not has_results(matches):
        return []
    standing = played_registrations(standing_registrations(registrations, matches), matches, tournament)
    rows = standings_for_structure(tournament, snapshot, standing, groups=groups)
    labels = reached_labels(matches, stages, tournament)
    paths = place_paths(matches, stages, tournament, registrations)
    for row in rows:
        if row.get("registration_id") in labels:
            row["reached"] = labels[row["registration_id"]]
            # Die Erklärung, warum jemand aus dem Finale nicht auf dem Podest steht (#2891).
            if row.get("no_show_final"):
                row["reached"] = f"{row['reached']} · nicht erschienen"
        # Wie der Platz zustande kam (#2336) - nur im beendeten Duell-Baum.
        if row.get("registration_id") in paths:
            row["place_path"] = paths[row["registration_id"]]
    return rows


def _section_key(value) -> str:
    return str(value or "").strip().lower()


def placements_for_structure(
    snapshot: dict,
    registrations: list[dict],
    *,
    sections: set[str] | None = None,
    tournament: dict | None = None,
) -> dict[int, list[dict]]:
    """Resolve prize/season placements through the canonical read contract.

    Explicit legacy ``final_position`` values remain authoritative for historical
    tournaments.  If none exist, Stage/FFA results use the shared standings
    projection.  This preserves the old fallback behaviour while giving every
    downstream consumer one engine-independent entry point.

    Ein Platz kann geteilt sein (#1593): Liga, Jeder gegen jeden und Schweizer System (über ``tournament``) nehmen ihre
    Tabelle mit Gleichstand - zwei Erste stehen beide auf Platz 1, der nächste ist 3. Darum je Platz eine Liste.
    """

    registration_map = {
        registration["id"]: registration
        for registration in registrations
        if registration.get("id")
    }
    wanted_sections = {
        _section_key(section)
        for section in sections or set()
        if section
    }

    def wanted(match: dict) -> bool:
        return not wanted_sections or _section_key(match.get("section")) in wanted_sections

    legacy_matches = [
        match
        for match in snapshot.get("matches") or []
        if match.get("source", {}).get("engine") == "legacy" and wanted(match)
    ]
    placements: dict[int, list[dict]] = {}
    placed_registration_ids: set[str] = set()
    for match in legacy_matches:
        registration_id = next(
            (
                result.get("registration_id")
                for result in match.get("results") or []
                if result.get("outcome") == "winner"
            ),
            None,
        )
        rank = _safe_int(match.get("final_position"))
        registration = registration_map.get(registration_id)
        if (
            not registration_id
            or not rank
            or not registration
            or rank in placements
            or registration_id in placed_registration_ids
        ):
            continue
        placements[rank] = [{
            "registration_id": registration_id,
            "user_id": registration.get("user_id"),
            "team_id": registration.get("team_id"),
        }]
        placed_registration_ids.add(registration_id)
    if placements:
        return placements

    stage_matches = [
        match
        for match in snapshot.get("matches") or []
        if match.get("source", {}).get("engine") == "stage" and wanted(match)
    ]
    format_key = (tournament or {}).get("format")
    if not wanted_sections and format_key in {"round_robin", "league"}:
        rows = round_robin_standings(stage_matches, registrations, table_rules(tournament), tournament=tournament)
    elif not wanted_sections and format_key == "swiss":
        rows = swiss_standings(stage_matches, registrations, tournament)
    else:
        rows = stage_standings(stage_matches, registrations)
    for row in rows:
        registration_id = row.get("registration_id")
        rank = _safe_int(row.get("rank"))
        registration = registration_map.get(registration_id)
        # Wer nur Freilose hatte, hat trotzdem einen Platz (#2336) - ``played`` zählt sie nicht mehr.
        if not registration_id or not rank or not (row.get("played") or row.get("byes")) or not registration:
            continue
        placements.setdefault(rank, []).append({
            "registration_id": registration_id,
            "user_id": registration.get("user_id"),
            "team_id": registration.get("team_id"),
        })
    return placements


def placement_rows_for_structure(snapshot: dict, registrations: list[dict], *, tournament: dict | None = None) -> list[dict]:
    """Return ordered placement rows suitable for season-point awards - a shared place appears once per holder."""

    return [
        {**placement, "rank": rank}
        for rank, group in sorted(placements_for_structure(snapshot, registrations, tournament=tournament).items())
        for placement in group
    ]


# Formate ohne Endspiel (#2337), falls die Phase ihren Typ nicht nennt: Tabellen kennen kein Finale.
NO_FINAL_FORMATS = frozenset({"round_robin", "league", "swiss", "time_trial", "grand_prix"})


def final_match(snapshot: dict, *, tournament: dict | None = None) -> dict | None:
    """Das Finale eines Turniers (#2337) - oder ``None``, wenn es keines gibt.

    Nur die letzte Phase zählt. Mit Grand Final ist es das erste Grand-Final-Spiel (nie das Reset-Spiel), sonst das
    eine Spiel in der höchsten Runde des Hauptbaums - im Doppel-K.-o. ohne Grand Final also das Winner-Finale. Davor muss
    es etwas gegeben haben: eine frühere Runde oder eine frühere Phase; ein einzelner Lauf ist kein Finale. Das Spiel um
    Platz 3 und die Verliererrunde sind nie das Finale; Tabellen (Jeder gegen jeden, Liga, Schweizer System, reine
    Gruppenphase) haben keines."""
    matches = [match for match in snapshot.get("matches") or [] if match.get("status") != "cancelled" and not match.get("is_preview")]
    if not matches:
        return None
    last_stage = max(_safe_int(match.get("stage_number")) for match in matches)
    stage_rows = [match for match in matches if _safe_int(match.get("stage_number")) == last_stage]
    stage_types = {stage.get("id"): stage.get("stage_type") for stage in snapshot.get("stages") or [] if isinstance(stage, dict)}
    stage_type = next((stage_types[match.get("stage_id")] for match in stage_rows if stage_types.get(match.get("stage_id"))), None)
    if stage_type in TABLE_STAGE_TYPES or (not stage_type and (tournament or {}).get("format") in NO_FINAL_FORMATS):
        return None

    def position(match: dict) -> tuple:
        return _safe_int(match.get("round")), _safe_int(match.get("order")), str(match.get("id") or "")

    grand_finals = [match for match in stage_rows
                    if _section_kind(match) == "grand_final" and "reset" not in str(match.get("round_name") or "").lower()]
    if grand_finals:
        return min(grand_finals, key=position)
    main = [match for match in stage_rows if _section_kind(match) == "main"]
    rounds = sorted({_safe_int(match.get("round")) for match in main})
    if not rounds:
        return None
    top_round = [match for match in main if _safe_int(match.get("round")) == rounds[-1]]
    came_from_somewhere = len(rounds) >= 2 or any(_safe_int(match.get("stage_number")) < last_stage for match in matches)
    return top_round[0] if len(top_round) == 1 and came_from_somewhere else None


def final_participants(snapshot: dict, *, tournament: dict | None = None) -> set[str]:
    """Wer im Finale stand (#2337): beide im Endspiel bzw. Grand Final, im Mehrspieler-Finale der ganze Finallauf.

    Das Finale muss gespielt sein. Ein kampfloses Finale (Gegner nicht erschienen oder Freilos) zählt für niemanden als
    „im Finale gestanden“; wer im Finallauf als nicht erschienen steht, war nicht dabei."""
    match = final_match(snapshot, tournament=tournament)
    if not match or match.get("status") != "completed" or not is_real_match(match):
        return set()
    present = participant_ids(match) - no_show_ids(match)
    return present if len(present) >= 2 else set()


def badge_match_progress(pairs) -> dict:
    """Spielmacher, Sieger und längste Siegesserie über Paare (Spiel, eigene Anmeldungen in diesem Spiel) - je Spiel steht
    fest, für welche Anmeldung die Person angetreten ist (Team und Liga, ``services.achievement_participation``).

    Was als Spiel zählt, steht in ``services.match_winner`` (#2337): ein Freilos nie, ein kampflos gewertetes Spiel
    (``forfeit``) für den Sieger als Spiel und Sieg. Wer nicht erschienen ist, bekommt kein Spiel gezählt - die Serie
    reißt trotzdem."""

    relevant = [(match, set(own)) for match, own in pairs if is_real_match(match) and participant_ids(match) & set(own)]
    relevant.sort(key=lambda pair: (
        # Nach Abschluss, nicht nach der letzten Änderung: eine spätere Ergebniskorrektur verschiebt die Serie nicht.
        str(pair[0].get("completed_at") or pair[0].get("updated_at") or pair[0].get("scheduled_at") or ""),
        _safe_int(pair[0].get("stage_number")),
        _safe_int(pair[0].get("round")),
        _safe_int(pair[0].get("order")),
        str(pair[0].get("id") or ""),
    ))

    played = 0
    won = 0
    streak = 0
    streak_max = 0
    for match, own in relevant:
        showed_up = not (no_show_ids(match) & own)
        played += int(showed_up)
        # Dieselbe Regel wie alle Sieg-Erfolge (#1796): ein Unentschieden (zwei Mal Platz 1) ist kein Sieg - der
        # Turnierbaum schreibt es als „winner“.
        if showed_up and won_by(match, own):
            won += 1
            streak += 1
            streak_max = max(streak_max, streak)
        else:
            streak = 0
    return {
        "matches_played": played,
        "matches_won": won,
        "match_streak_max": streak_max,
    }


def registration_match_summary(matches: list[dict], registration_ids: set[str]) -> dict:
    """Count terminal matches and wins once across canonical match shapes."""

    played = 0
    won = 0
    for match in matches:
        if match.get("status") not in TERMINAL_MATCH_STATUSES:
            continue
        participants = {
            slot.get("registration_id")
            for slot in match.get("slots") or []
            if slot.get("registration_id")
        }
        if not participants.intersection(registration_ids):
            continue
        played += 1
        # Dieselbe Regel wie die Sieg-Erfolge (#1796, #1806): ein geteilter Platz 1 ist kein Sieg.
        if won_by(match, registration_ids):
            won += 1
    return {"matches_played": played, "matches_won": won}
