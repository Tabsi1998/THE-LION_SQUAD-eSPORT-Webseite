"""Turnier-Ereignisse (#1553): Disqualifikation und Austritt als Umbauplan auf den Spiel-Dokumenten - rein im
Speicher, gegen den echten Generator und Ergebnis-Anwender.

Regeln (Entscheidungen E12, E14): K.-o./Doppel-K.-o. - raus aus allen offenen Spielen, kein Loser-Bracket-Eintrag,
Gegner kampflos weiter (Freilos-Kette). Aufgabe/nicht erschienen dagegen nur dieses Spiel (Doppel-K.-o.: ins Loser
Bracket). Liga/Gruppen: 50-Prozent-Regel. Swiss: Ergebnisse bleiben, nicht mehr paaren. FFA: aus Folgeläufen raus,
Plätze rücken auf. Idempotent.
"""
import copy
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services.competition_graph_validation import validate_competition_graph  # noqa: E402
from services.competition_standings import stage_standings  # noqa: E402
from services.competition_snapshot import build_structure_snapshot  # noqa: E402
from services.custom_bracket import build_matches_v2_from_schema  # noqa: E402
from services.graph_swiss import swiss_round_documents  # noqa: E402
from services.advancement_draw import draw_group_of  # noqa: E402
from services.match_v2_results import (  # noqa: E402
    MatchV2ResultError,
    build_redraw_application,
    build_show_draw_application,
    build_v2_result_application,
)
from services.tournament_events import REMOVAL_KINDS, describe_op, describe_removal, plan_removal, removal_hash  # noqa: E402
from services.v2_match_flows import results_for_forfeit  # noqa: E402

NOW = "2026-10-31T10:00:00+00:00"
TERMINAL = {"completed", "forfeit", "cancelled"}
ACTIVE = {"ready", "scheduled", "in_progress", "waiting_result"}


def registrations(count: int) -> list[dict]:
    return [{"id": f"r{i}", "user_id": f"u{i}", "status": "approved", "seed": i} for i in range(1, count + 1)]


def build(count: int, stage_type: str, match_type: str = "duel", settings: dict | None = None, tournament: dict | None = None):
    base = {"id": "t", "seeding_mode": "manual", "max_participants": count, **(tournament or {})}
    stage = {"id": "s", "number": 1, "stage_type": stage_type, "match_type": match_type, "settings": settings or {}}
    return build_matches_v2_from_schema(base, stage, registrations(count))


def filled_ids(match: dict) -> list[str]:
    return [slot["registration_id"] for slot in match["slots"] if slot.get("status") == "filled" and slot.get("registration_id")]


def by_key_of(matches: list[dict]) -> dict[str, dict]:
    return {m["match_key"]: m for m in matches}


def apply_result(matches: list[dict], match: dict, ranking: list[str], **kwargs) -> dict:
    raw = [{"registration_id": reg, "rank": index + 1} for index, reg in enumerate(ranking)]
    application = build_v2_result_application(match, matches, raw, actor_id="staff", now_iso=NOW, **kwargs)
    match.update(application["match_set"])
    by_id = {row["id"]: row for row in matches}
    for target_id, update in application["target_sets"].items():
        by_id[target_id].update(update)
    return application


def apply_forfeit(matches: list[dict], match: dict, forfeiting: str) -> dict:
    raw = results_for_forfeit(match, forfeiting)
    application = build_v2_result_application(match, matches, raw, actor_id="staff", now_iso=NOW)
    match.update(application["match_set"])
    match["status"] = "forfeit"
    by_id = {row["id"]: row for row in matches}
    for target_id, update in application["target_sets"].items():
        by_id[target_id].update(update)
    return application


def open_matches_with(matches: list[dict], registration_id: str) -> list[str]:
    return [m["match_key"] for m in matches if m["status"] not in TERMINAL and registration_id in filled_ids(m)]


def assert_nobody_twice_ready(matches: list[dict]) -> None:
    seen: dict[str, str] = {}
    for match in matches:
        if match["status"] not in ACTIVE:
            continue
        for reg in filled_ids(match):
            assert reg not in seen, f"{reg} ist in {seen[reg]} und {match['match_key']} gleichzeitig spielbereit"
            seen[reg] = match["match_key"]


def assert_graph_valid(matches: list[dict]) -> None:
    report = validate_competition_graph(build_structure_snapshot("t", stage_matches=matches))
    assert report["valid"], [issue for issue in report["issues"] if issue["severity"] == "error"]


def section_of(match: dict) -> str:
    return str(match.get("section") or "").upper()


# ---------------------------------------------------------------------------------------------- Single Elimination

def test_removal_kinds_are_the_two_new_registration_statuses():
    assert REMOVAL_KINDS == ("withdrawn", "disqualified")


def test_single_elimination_dq_gives_the_waiting_opponent_a_walkover_and_clears_the_player_from_the_chain():
    """SE 8: r1 gewinnt A, r4 gewinnt B, E ist bereit. r1 wird disqualifiziert: r4 kommt in E kampflos weiter und
    steht im Finale, r1 steht nirgends mehr offen, kein Loser-Weg bekommt ihn."""
    matches = build(8, "single_elimination", tournament={"format": "single_elim"})
    by_key = by_key_of(matches)
    apply_result(matches, by_key["A"], ["r1", "r8"])
    apply_result(matches, by_key["B"], ["r4", "r5"])
    assert by_key["E"]["status"] == "ready" and set(filled_ids(by_key["E"])) == {"r1", "r4"}

    plan = plan_removal(matches, "r1", kind="disqualified", now_iso=NOW)

    assert plan["mode"] == "bracket"
    assert [op["kind"] for op in plan["ops"]] == ["slot_cleared", "walkover"]
    assert by_key["E"]["status"] == "completed"
    assert [row["registration_id"] for row in by_key["E"]["results"]] == ["r4"]
    assert by_key["E"]["result_meta"]["reason"] == "disqualified"
    assert by_key["E"]["result_meta"]["removed_registration_id"] == "r1"
    assert "r4" in filled_ids(by_key["G"]) and by_key["G"]["status"] == "pending"
    assert open_matches_with(matches, "r1") == []
    cleared = next(slot for slot in by_key["E"]["slots"] if slot["status"] == "bye")
    assert cleared["source_result"]["reason"] == "disqualified"
    assert cleared["source_result"]["removed_registration_id"] == "r1"
    assert by_key["E"]["id"] in plan["changed_ids"]
    assert_nobody_twice_ready(matches)
    assert_graph_valid(matches)
    # Der Plan in Worten für die Bestätigung der Turnierleitung.
    text = describe_removal(plan)
    assert "kampflos" in text and "E" in text


def test_single_elimination_chain_waits_for_the_other_source_and_then_walks_over():
    """r1 gewinnt A und sitzt in E; B ist noch offen. Nach der Disqualifikation ist der Platz in E frei; das Ergebnis
    von B schickt den Sieger kampflos weiter bis ins Finale - ohne weiteres Zutun."""
    matches = build(8, "single_elimination", tournament={"format": "single_elim"})
    by_key = by_key_of(matches)
    apply_result(matches, by_key["A"], ["r1", "r8"])
    plan = plan_removal(matches, "r1", kind="withdrawn", now_iso=NOW)
    assert [op["kind"] for op in plan["ops"]] == ["slot_cleared"]
    assert by_key["E"]["status"] == "pending" and filled_ids(by_key["E"]) == []
    apply_result(matches, by_key["B"], ["r4", "r5"])
    assert by_key["E"]["status"] == "completed" and by_key["E"]["results"][0]["registration_id"] == "r4"
    assert "r4" in filled_ids(by_key["G"])
    assert_nobody_twice_ready(matches)
    assert_graph_valid(matches)


def test_single_elimination_player_in_a_started_match_is_forfeited_not_walked_over():
    """Ein Spiel, das schon läuft, bekommt eine Wertung (Aufgebender zuletzt, Stand ``forfeit``)."""
    matches = build(4, "single_elimination", tournament={"format": "single_elim"})
    by_key = by_key_of(matches)
    by_key["A"]["status"] = "in_progress"
    by_key["A"]["started_at"] = NOW
    plan = plan_removal(matches, "r1", kind="disqualified", now_iso=NOW)
    assert [op["kind"] for op in plan["ops"]] == ["forfeit"]
    assert by_key["A"]["status"] == "forfeit"
    assert by_key["A"]["forfeit_registration_id"] == "r1"
    assert [(row["registration_id"], row["rank"], bool(row.get("forfeit"))) for row in by_key["A"]["results"]] == [("r4", 1, False), ("r1", 2, True)]
    assert "r4" in filled_ids(by_key["C"]) and "r1" not in filled_ids(by_key["C"])
    assert_graph_valid(matches)


def test_removal_is_idempotent():
    matches = build(8, "single_elimination", tournament={"format": "single_elim"})
    by_key = by_key_of(matches)
    apply_result(matches, by_key["A"], ["r1", "r8"])
    first = plan_removal(matches, "r1", kind="disqualified", now_iso=NOW)
    snapshot = copy.deepcopy(matches)
    second = plan_removal(matches, "r1", kind="disqualified", now_iso=NOW)
    assert first["ops"] and second["ops"] == [] and second["changed_ids"] == []
    assert matches == snapshot
    assert removal_hash(first) != removal_hash(second)


def test_removal_of_an_unknown_or_finished_player_changes_nothing():
    matches = build(4, "single_elimination", tournament={"format": "single_elim"})
    by_key = by_key_of(matches)
    apply_result(matches, by_key["A"], ["r1", "r4"])
    # r4 ist schon ausgeschieden: nichts mehr zu tun, der Status wird trotzdem gesetzt (Sache des Aufrufers).
    plan = plan_removal(matches, "r4", kind="withdrawn", now_iso=NOW)
    assert plan["ops"] == [] and plan["mode"] == "bracket"
    with pytest.raises(ValueError):
        plan_removal(matches, "r1", kind="gone", now_iso=NOW)


# ---------------------------------------------------------------------------------------------- Double Elimination

def test_double_elimination_forfeit_drops_into_the_loser_bracket_but_dq_does_not():
    """Aufgabe in A: r4 landet im Loser Bracket. Disqualifikation von r3 in B: r2 kommt kampflos weiter, der
    Verlierer-Platz von B im Loser Bracket bleibt ein Freilos - r3 taucht nirgends mehr auf."""
    matches = build(4, "double_elimination")
    by_key = by_key_of(matches)
    apply_forfeit(matches, by_key["A"], "r4")
    lb = [m for m in matches if section_of(m) == "LB"]
    assert any("r4" in filled_ids(m) for m in lb), "Aufgabe eines Spiels: ins Loser Bracket"

    plan = plan_removal(matches, "r3", kind="disqualified", now_iso=NOW)
    assert "walkover" in [op["kind"] for op in plan["ops"]]
    assert by_key["B"]["status"] == "completed" and by_key["B"]["results"][0]["registration_id"] == "r2"
    assert all("r3" not in filled_ids(m) for m in matches), "Disqualifikation: kein Loser-Bracket-Eintrag"
    assert_nobody_twice_ready(matches)
    assert_graph_valid(matches)
    # Weiterspielen bis zum Ende: r4 kommt im Loser Bracket kampflos weiter, das Finale ist erreichbar.
    for _ in range(50):
        ready = [m for m in matches if m["status"] == "ready"]
        if not ready:
            break
        match = ready[0]
        apply_result(matches, match, sorted(filled_ids(match)))
    assert all(m["status"] in TERMINAL for m in matches), [m["match_key"] for m in matches if m["status"] not in TERMINAL]


def test_double_elimination_dq_in_the_loser_bracket_walks_the_opponent_over():
    matches = build(8, "double_elimination")
    by_key = by_key_of(matches)
    for key in ("A", "B", "C", "D"):
        apply_result(matches, by_key[key], sorted(filled_ids(by_key[key])))
    lb_ready = [m for m in matches if section_of(m) == "LB" and m["status"] == "ready"]
    assert lb_ready
    target = lb_ready[0]
    victim, opponent = filled_ids(target)
    plan = plan_removal(matches, victim, kind="withdrawn", now_iso=NOW)
    assert "walkover" in [op["kind"] for op in plan["ops"]]
    assert target["status"] == "completed" and target["results"][0]["registration_id"] == opponent
    assert all(victim not in filled_ids(m) for m in matches if m["status"] not in TERMINAL)
    assert_nobody_twice_ready(matches)
    assert_graph_valid(matches)


@pytest.mark.parametrize("grand_final", ["reset", "single"])
@pytest.mark.parametrize("removed_side", ["upper", "lower"])
def test_double_elimination_removal_before_the_grand_final_respects_the_reset_rule(grand_final: str, removed_side: str):
    """Codex-Befund: ein kampflos entschiedenes Grand Final muss die Reset-Regel durchlaufen. Fällt der Sieger der
    Verliererrunde aus, gewinnt die Siegerrunde kampflos - das Reset-Spiel entfällt („nicht nötig“) und wird nicht
    selbst zum Freilos. Fällt der Sieger der Siegerrunde aus, gewinnt die Verliererrunde kampflos; mit Reset-Regel ist
    das Reset-Spiel dann nötig und ebenfalls kampflos entschieden."""
    matches = build(4, "double_elimination", tournament={"grand_final_mode": grand_final})
    by_key = by_key_of(matches)
    for _ in range(20):
        ready = [m for m in matches if m["status"] == "ready" and section_of(m) != "GF"]
        if not ready:
            break
        match = ready[0]
        apply_result(matches, match, sorted(filled_ids(match), key=lambda reg: int(reg[1:])))
    gf = by_key["GF"]
    assert gf["status"] == "ready"
    upper, lower = gf["slots"][0]["registration_id"], gf["slots"][1]["registration_id"]
    victim, survivor = (upper, lower) if removed_side == "upper" else (lower, upper)
    plan = plan_removal(matches, victim, kind="disqualified", now_iso=NOW)
    assert "walkover" in [op["kind"] for op in plan["ops"]]
    assert gf["status"] == "completed" and gf["results"][0]["registration_id"] == survivor
    reset = by_key.get("GFR")
    if grand_final == "single":
        assert reset is None
    elif removed_side == "lower":
        assert reset["status"] == "cancelled", "Sieg der Siegerrunde: das Reset-Spiel ist nicht nötig"
        assert reset["result_meta"]["source"] == "bracket_reset" and reset["result_meta"]["needed"] is False
    else:
        assert reset["status"] == "completed" and reset["results"][0]["registration_id"] == survivor
        assert reset["result_meta"]["source"] == "auto_bye", "die Verliererrunde gewinnt: Reset nötig, aber ohne Gegner kampflos"
    assert all(m["status"] in TERMINAL for m in matches), [m["match_key"] for m in matches if m["status"] not in TERMINAL]
    rows = stage_standings(matches, registrations(4))
    assert rows[0]["registration_id"] == survivor
    assert_nobody_twice_ready(matches)
    assert_graph_valid(matches)


# ---------------------------------------------------------------------------------------------- Liga und Gruppen

def league_of_six() -> list[dict]:
    """Jeder gegen jeden, ein Umlauf: 5 Spieltage, jeder hat 5 Spiele."""
    matches = build(6, "round_robin_groups", settings={"group_count": 1}, tournament={"format": "round_robin"})
    assert len(matches) == 15
    return matches


def matches_of(matches: list[dict], registration_id: str) -> list[dict]:
    return [m for m in matches if registration_id in [s.get("registration_id") for s in m["slots"]]]


def play(matches: list[dict], registration_id: str, count: int) -> None:
    """Die ersten ``count`` Spiele der Person nach Spieltag: die Person gewinnt."""
    mine = sorted(matches_of(matches, registration_id), key=lambda m: (int(m.get("round") or 0), int(m.get("order") or 0)))
    for match in mine[:count]:
        others = [reg for reg in filled_ids(match) if reg != registration_id]
        apply_result(matches, match, [registration_id, *others])


def test_league_withdrawal_after_two_of_five_matchdays_annuls_all_games_of_the_player():
    matches = league_of_six()
    play(matches, "r1", 2)
    plan = plan_removal(matches, "r1", kind="withdrawn", now_iso=NOW)
    assert plan["mode"] == "annulled" and plan["played"] == 2 and plan["total"] == 5
    mine = matches_of(matches, "r1")
    assert all(m["status"] == "cancelled" for m in mine)
    assert all((m.get("result_meta") or {}).get("reason") == "withdrawn" and m["result_meta"].get("annulled") for m in mine)
    played = [m for m in mine if m["results"]]
    assert len(played) == 2, "gespielte Ergebnisse bleiben als Historie am Spiel"
    assert all(m["result_meta"].get("previous_status") == "completed" for m in played)
    others = [m for m in matches if m not in mine]
    assert all(m["status"] == "ready" for m in others)
    assert [op["kind"] for op in plan["ops"]] == ["annulled"] * 5
    text = describe_removal(plan)
    assert "annulliert" in text and "2 von 5" in text


def test_league_staffel_with_all_for_opponents_never_annuls_and_the_table_counts_every_game():
    """E.1 (#1625, Kommentar 02.11.): nach 2 von 5 Spieltagen keine Annullierung - die offenen Spiele werden kampflos
    verloren gewertet, die gespielten bleiben am Spiel, die Tabelle zählt alle für die Gegner, das Team steht unten."""
    from services.competition_standings import round_robin_standings, table_rules
    from services.scoring_rules import LEAGUE_TABLE_DEFAULTS
    from services.tournament_events import exit_rule_of

    staffel = {"format": "league", "best_of": 3, "scoring_rules": copy.deepcopy(LEAGUE_TABLE_DEFAULTS)}
    assert exit_rule_of(staffel) == "all_for_opponents"
    assert exit_rule_of({"format": "league"}) == "half"
    assert exit_rule_of({"scoring_rules": {"match_points": {"win": 3, "draw": 1, "loss": 0}}}) == "half"
    matches = league_of_six()
    play(matches, "r1", 2)
    plan = plan_removal(matches, "r1", kind="withdrawn", now_iso=NOW, exit_rule=exit_rule_of(staffel))
    assert plan["mode"] == "opponents" and (plan["played"], plan["total"]) == (2, 5)
    mine = matches_of(matches, "r1")
    assert sorted(m["status"] for m in mine) == ["completed", "completed", "forfeit", "forfeit", "forfeit"]
    assert not any((m.get("result_meta") or {}).get("annulled") for m in mine)
    assert [op["kind"] for op in plan["ops"]] == ["forfeit"] * 3
    text = describe_removal(plan)
    assert "alle 5 Spiele zählen für die Gegner" in text and "3 offene werden" in text and "Tabellenende" in text
    snapshot = build_structure_snapshot("t", stage_matches=matches)
    regs = registrations(6)
    regs[0].update({"status": "withdrawn", "removal": {"at": NOW, "mode": "opponents"}})
    rows = round_robin_standings(snapshot["matches"], regs, table_rules(staffel), tournament=staffel)
    assert rows[-1]["registration_id"] == "r1" and rows[-1]["exit"]["kind"] == "withdrawn"
    assert rows[-1]["points"] == 0 and rows[-1]["played"] == 5
    assert all(row["points"] == 3 and row["forfeit_won"] == 1 for row in rows[:-1] if row["played"])
    # Ohne die Einstellung bleibt es bei der 50-%-Regel.
    again = league_of_six()
    play(again, "r1", 2)
    assert plan_removal(again, "r1", kind="withdrawn", now_iso=NOW, exit_rule="half")["mode"] == "annulled"


def test_league_withdrawal_after_three_of_five_matchdays_forfeits_the_rest():
    matches = league_of_six()
    play(matches, "r1", 3)
    plan = plan_removal(matches, "r1", kind="withdrawn", now_iso=NOW)
    assert plan["mode"] == "forfeit" and plan["played"] == 3
    mine = matches_of(matches, "r1")
    done = [m for m in mine if m["status"] == "completed"]
    forfeited = [m for m in mine if m["status"] == "forfeit"]
    assert len(done) == 3 and len(forfeited) == 2
    for match in forfeited:
        assert match["forfeit_registration_id"] == "r1"
        loser = next(row for row in match["results"] if row["registration_id"] == "r1")
        assert loser["forfeit"] is True and loser["rank"] == 2
    assert [op["kind"] for op in plan["ops"]] == ["forfeit", "forfeit"]
    assert "kampflos" in describe_removal(plan)


def test_league_exactly_half_played_counts_as_enough():
    """4 Spieler, 3 Spiele je Person: 1 gespielt < 1,5 → annulliert; bei 6 Spielen (Hin- und Rückrunde) 3 → Rest."""
    matches = build(4, "league", tournament={"format": "league"})
    assert len(matches_of(matches, "r1")) == 6
    play(matches, "r1", 3)
    plan = plan_removal(matches, "r1", kind="disqualified", now_iso=NOW)
    assert plan["mode"] == "forfeit"


def test_group_withdrawal_touches_only_the_own_group():
    matches = build(8, "round_robin_groups", settings={"group_count": 2}, tournament={"format": "groups"})
    group_a = [m for m in matches if m["section"] == "group_A"]
    group_b = [m for m in matches if m["section"] == "group_B"]
    assert len(group_a) == 6 and len(group_b) == 6
    victim = filled_ids(group_a[0])[0]
    play(matches, victim, 1)
    before_b = copy.deepcopy(group_b)
    plan = plan_removal(matches, victim, kind="withdrawn", now_iso=NOW)
    assert plan["mode"] == "annulled" and plan["total"] == 3
    assert group_b == before_b
    assert all(m["status"] == "cancelled" for m in matches_of(matches, victim))


# ---------------------------------------------------------------------------------------------- Swiss

def swiss(count: int) -> tuple[dict, dict, list[dict]]:
    tournament = {"id": "t", "format": "swiss", "match_duration_minutes": 30}
    stage = {"id": "s", "number": 1, "stage_type": "swiss", "match_type": "duel", "settings": {}}
    regs = registrations(count)
    return tournament, stage, regs


def test_swiss_drop_forfeits_the_open_game_and_keeps_every_result():
    tournament, stage, regs = swiss(4)
    matches = swiss_round_documents(tournament, stage, regs, [], round_number=1, seed=1)
    for match in matches:
        apply_result(matches, match, sorted(filled_ids(match)))
    round_two = swiss_round_documents(tournament, stage, regs, matches, round_number=2, seed=1)
    matches.extend(round_two)
    first_round = copy.deepcopy([m for m in matches if m["round"] == 1])
    open_match = next(m for m in round_two if "r1" in filled_ids(m))
    plan = plan_removal(matches, "r1", kind="withdrawn", now_iso=NOW)
    assert plan["mode"] == "swiss"
    assert [op["kind"] for op in plan["ops"]] == ["forfeit"]
    assert open_match["status"] == "forfeit" and open_match["forfeit_registration_id"] == "r1"
    assert [m for m in matches if m["round"] == 1] == first_round, "Ergebnisse bleiben"
    # Nicht mehr paaren: die nächste Runde kennt r1 nicht mehr (Anmeldungsstatus filtert, hier nachgestellt).
    remaining = [reg for reg in regs if reg["id"] != "r1"]
    round_three = swiss_round_documents(tournament, stage, remaining, matches, round_number=3, seed=1)
    assert all("r1" not in filled_ids(m) for m in round_three)


def test_swiss_bye_of_the_dropped_player_keeps_its_point():
    tournament, stage, regs = swiss(3)
    matches = swiss_round_documents(tournament, stage, regs, [], round_number=1, seed=1)
    bye = next(m for m in matches if len(filled_ids(m)) == 1)
    seated = filled_ids(bye)[0]
    assert bye["status"] == "completed", "ein Freilos ist im Swiss ein entschiedenes Spiel mit einem Punkt"
    plan = plan_removal(matches, seated, kind="disqualified", now_iso=NOW)
    assert plan["ops"] == [] and plan["mode"] == "swiss"
    assert bye["status"] == "completed", "der Punkt bleibt - Ergebnisse bleiben"


# ---------------------------------------------------------------------------------------------- FFA-Läufe

def ffa(count: int, *, cap: int = 4, quota: int = 2) -> tuple[list[dict], dict]:
    stage = {"id": "s", "number": 1, "stage_type": "ffa_custom_bracket", "match_type": "ffa",
             "settings": {"match_size": cap, "qualifiers_per_match": quota, "min_players": 2}}
    base = {"id": "t", "seeding_mode": "manual", "max_participants": count}
    return build_matches_v2_from_schema(base, stage, registrations(count)), stage


def rebuild(matches: list[dict], stage: dict) -> dict:
    from services.heat_rebuild import rebuild_heats, stage_heat_rules
    return rebuild_heats(matches, now_iso=NOW, **stage_heat_rules(stage, matches))


def test_ffa_removal_frees_the_seat_and_the_heat_planner_follows():
    """9 Fahrer, Läufe 3 + 3 + 3. Ein Ausfall in A: der Platz wird frei, der Lauf fährt mit 2 - der Lauf-Planer
    (#1550, dieselbe Funktion wie nach einem Ergebnis) senkt die Quote auf 1 und markiert den Folgeplatz."""
    matches, stage = ffa(9)
    by_key = by_key_of(matches)
    a_players = filled_ids(by_key["A"])
    plan = plan_removal(matches, a_players[0], kind="withdrawn", now_iso=NOW)
    assert [op["kind"] for op in plan["ops"]] == ["slot_cleared"]
    assert len(filled_ids(by_key["A"])) == 2 and by_key["A"]["status"] == "ready"
    result = rebuild(matches, stage)
    assert {op["kind"] for op in result["ops"]} == {"quota"}
    assert by_key["A"]["settings"]["qualifiers_per_match"] == 1
    assert_nobody_twice_ready(matches)
    assert_graph_valid(matches)
    for match in matches:
        if match["status"] == "ready":
            apply_result(matches, match, sorted(filled_ids(match)))
            rebuild(matches, stage)
    assert_nobody_twice_ready(matches)


def test_ffa_dq_after_a_heat_lets_the_next_place_move_up():
    """Lauf A ist gefahren (r1 Erster, r4 Zweiter, r5 Dritter), das Halbfinale noch nicht gestartet. Disqualifikation
    von r1: sein Platz im Halbfinale geht an r5 - Plätze rücken auf."""
    matches, stage = ffa(9)
    by_key = by_key_of(matches)
    first, second, third = filled_ids(by_key["A"])
    apply_result(matches, by_key["A"], [first, second, third])
    semi = next(m for m in matches if first in filled_ids(m) and m["round"] == 2)
    assert set(filled_ids(semi)) >= {first, second} and third not in filled_ids(semi)
    plan = plan_removal(matches, first, kind="disqualified", now_iso=NOW)
    assert "readvanced" in [op["kind"] for op in plan["ops"]]
    assert third in filled_ids(semi) and first not in filled_ids(semi)
    assert by_key["A"]["results"][0]["registration_id"] == first, "das gefahrene Ergebnis bleibt"
    moved = next(slot for slot in semi["slots"] if slot.get("registration_id") == third)
    assert moved["source_result"]["from_match_id"] == by_key["A"]["id"] and moved["source_result"]["rank"] == 3
    assert_nobody_twice_ready(matches)
    assert_graph_valid(matches)


@pytest.mark.parametrize("mode", [None, "instant"], ids=["fest", "sofort"])
def test_ffa_dq_never_moves_up_who_already_played_on(mode):
    """12 Fahrer (B:1 → E, B:2 → D): Lauf B ist gefahren, sein Zweiter hat in D schon gespielt und ist weiter. Fällt
    der Erste aus, rückt nicht der Zweite auf (er säße dann in zwei spielbereiten Läufen), sondern der Dritte. Fest wie
    sofort (#1590) - sofort wird so lange gebaut, bis das Los die beiden trennt."""
    stage = {"id": "s", "number": 1, "stage_type": "ffa_custom_bracket", "match_type": "ffa",
             "settings": {"match_size": 4, "qualifiers_per_match": 2, "min_players": 2}}
    base = {"id": "t", "seeding_mode": "manual", "max_participants": 12, **({"advancement_mode": mode} if mode else {})}
    for _attempt in range(40):
        matches = build_matches_v2_from_schema(base, stage, registrations(12))
        by_key = by_key_of(matches)
        first, second, third, fourth = filled_ids(by_key["B"])
        apply_result(matches, by_key["B"], [first, second, third, fourth])
        seat_of_first = next(m for m in matches if m["round"] == 2 and first in filled_ids(m))
        seat_of_second = next(m for m in matches if m["round"] == 2 and second in filled_ids(m))
        if seat_of_first["id"] != seat_of_second["id"]:
            break
    assert seat_of_first["id"] != seat_of_second["id"]
    # Die übrigen Läufe der Runde 1 fahren - dann fährt der Lauf des Zweiten, und er kommt weiter.
    for key in "AC":
        apply_result(matches, by_key[key], filled_ids(by_key[key]))
    assert seat_of_second["status"] == "ready"
    ranking = [second] + [reg for reg in filled_ids(seat_of_second) if reg != second]
    apply_result(matches, seat_of_second, ranking)
    assert any(second in filled_ids(m) for m in matches if m["round"] == 3), "der Zweite ist schon weiter"
    assert seat_of_first["status"] in {"pending", "ready"}
    plan = plan_removal(matches, first, kind="disqualified", now_iso=NOW)
    assert first not in filled_ids(seat_of_first)
    assert third in filled_ids(seat_of_first), "der Dritte rückt nach"
    assert second not in filled_ids(seat_of_first), "wer schon weitergespielt hat, bleibt, wo er ist"
    moved = next(op for op in plan["ops"] if op["kind"] == "readvanced")
    assert moved["registration_id"] == third
    assert_nobody_twice_ready(matches)
    assert_graph_valid(matches)


def test_ffa_dq_does_not_touch_a_heat_that_has_been_called_or_started():
    matches, stage = ffa(9)
    by_key = by_key_of(matches)
    first, second, third = filled_ids(by_key["A"])
    apply_result(matches, by_key["A"], [first, second, third])
    semi = next(m for m in matches if first in filled_ids(m) and m["round"] == 2)
    semi["called_at"] = NOW
    plan = plan_removal(matches, first, kind="disqualified", now_iso=NOW)
    assert "readvanced" not in [op["kind"] for op in plan["ops"]]
    assert first in filled_ids(semi), "ein aufgerufener Lauf wird nicht umgebaut - die Wertung kommt mit dem Ergebnis"


# ---------------------------------------------------------------------------------------------- Läufe mit Loser Bracket

# Zwei Läufe zu viert: die zwei Besten ins Finale F, Platz 3 und 4 ins Loser Bracket LA (wie der Läufe-Cup im Seed).
HEATS_WITH_LOSERS = """[WB]
A=[1,2,3,4]
B=[5,6,7,8]
F=[W:A:1,W:A:2,W:B:1,W:B:2]

[LB]
LA=[L:A:1,L:A:2,L:B:1,L:B:2]
"""
# Der Läufe-Cup aus dem Abnahme-Seed: 16 Fahrer, je Runde zwei Läufe in Sieger- und Verlierer-Weg (gemischt: Gruppen).
CUP_WITH_LOSERS = """[WB]
A=[1,2,3,4]
B=[5,6,7,8]
C=[9,10,11,12]
D=[13,14,15,16]
E=[W:A:1,W:A:2,W:B:1,W:B:2]
F=[W:C:1,W:C:2,W:D:1,W:D:2]
G=[W:E:1,W:E:2,W:F:1,W:F:2]

[LB]
LA=[L:A:1,L:A:2,L:B:1,L:B:2]
LB=[L:C:1,L:C:2,L:D:1,L:D:2]
LC=[W:LA:1,W:LA:2,L:E:1,L:E:2]
LD=[W:LB:1,W:LB:2,L:F:1,L:F:2]
LE=[W:LC:1,W:LC:2,W:LD:1,W:LD:2]
LF=[W:LE:1,W:LE:2,L:G:1,L:G:2]
"""


def heats_with_losers(scheme: str = HEATS_WITH_LOSERS, count: int = 8, mode: str | None = None) -> list[dict]:
    stage = {"id": "s", "number": 1, "stage_type": "ffa_custom_bracket", "match_type": "ffa",
             "settings": {"schema": scheme, "match_size": 4, "qualifiers_per_match": 2, "min_players": 2}}
    base = {"id": "t", "seeding_mode": "manual", "max_participants": count, **({"advancement_mode": mode} if mode else {})}
    return build_matches_v2_from_schema(base, stage, registrations(count))


def from_heat(target: dict, heat: dict) -> dict[int, str]:
    """Wer aus diesem Lauf in ``target`` sitzt - je Platz im Lauf."""
    return {int(slot["source_result"]["rank"]): slot["registration_id"] for slot in target["slots"]
            if (slot.get("source_result") or {}).get("from_match_id") == heat["id"] and slot.get("registration_id")}


def assert_once_per_round(matches: list[dict]) -> None:
    """Der Baum zeigt jede Person höchstens einmal je Runde - Sieger- und Verlierer-Weg zusammen (#1839)."""
    seen: dict[tuple[int, str], str] = {}
    for match in matches:
        if match["status"] == "cancelled":
            continue
        for reg in filled_ids(match):
            key = (int(match["round"]), reg)
            assert key not in seen, f"{reg} steht in Runde {key[0]} in {seen[key]} und {match['match_key']}"
            seen[key] = match["match_key"]


def play_ready(matches: list[dict]) -> None:
    """Alle spielbereiten Läufe nach Sitzplatz eintragen, bis keiner mehr bereit ist - bricht ein Eintragen ab, schlägt
    der Test fehl (z. B. „nicht mehrfach weitergeleitet“)."""
    for _ in range(40):
        ready = [m for m in matches if m["status"] == "ready"]
        if not ready:
            return
        apply_result(matches, ready[0], filled_ids(ready[0]))
        assert_once_per_round(matches)


def test_heat_withdrawal_moves_the_next_place_from_the_loser_bracket_into_the_final():
    """#1839: Lauf A ist gefahren (r1 bis r4), r1 tritt aus. r3 rückt ins Finale nach und verlässt dafür das Loser
    Bracket; dort rückt r4 auf, der letzte Platz aus A wird ein Freilos. Beide Wege rücken gleich auf - wie beim
    Eintragen mit Ausgeschiedenen (#1823)."""
    matches = heats_with_losers()
    by_key = by_key_of(matches)
    apply_result(matches, by_key["A"], ["r1", "r2", "r3", "r4"])
    assert from_heat(by_key["LA"], by_key["A"]) == {3: "r3", 4: "r4"}

    plan = plan_removal(matches, "r1", kind="withdrawn", now_iso=NOW)
    assert from_heat(by_key["F"], by_key["A"]) == {2: "r2", 3: "r3"}
    assert from_heat(by_key["LA"], by_key["A"]) == {4: "r4"}, "r3 sitzt nicht zugleich im Loser Bracket"
    freed = [slot for slot in by_key["LA"]["slots"] if (slot.get("source") or {}).get("match_key") == "A"
             and not slot.get("registration_id")]
    assert len(freed) == 1 and freed[0]["status"] == "bye", "der letzte Platz aus A im Loser Bracket wird ein Freilos"
    moved = {(op["match_key"], op["registration_id"]) for op in plan["ops"] if op["kind"] == "readvanced"}
    assert moved == {("F", "r2"), ("F", "r3"), ("LA", "r4")}
    assert by_key["A"]["results"][0]["registration_id"] == "r1", "das gefahrene Ergebnis bleibt"
    assert_once_per_round(matches)
    assert_graph_valid(matches)

    again = plan_removal(matches, "r1", kind="withdrawn", now_iso=NOW, eliminated={"r1"})
    assert again["ops"] == [] and again["changed_ids"] == [], "ein zweiter Lauf ändert nichts"
    play_ready(matches)
    assert by_key["F"]["status"] == "completed" and by_key["LA"]["status"] == "completed"
    assert all("r1" not in filled_ids(by_key[key]) for key in ("F", "LA")), "wer ausgetreten ist, rückt nirgends ein"


@pytest.mark.parametrize("state", ["called", "completed"])
def test_heat_withdrawal_after_the_loser_round_was_called_or_entered_moves_nobody_out_of_it(state):
    """Variante: das Loser Bracket ist schon aufgerufen oder eingetragen. Wer dort gefahren ist (oder gleich fährt),
    bleibt dort - er rückt nicht ins Finale nach; der Platz im Finale wird ein Freilos."""
    matches = heats_with_losers()
    by_key = by_key_of(matches)
    apply_result(matches, by_key["A"], ["r1", "r2", "r3", "r4"])
    apply_result(matches, by_key["B"], ["r5", "r6", "r7", "r8"])
    if state == "called":
        by_key["LA"]["called_at"] = NOW
    else:
        apply_result(matches, by_key["LA"], ["r7", "r3", "r8", "r4"])
    loser_round = copy.deepcopy(by_key["LA"])

    plan = plan_removal(matches, "r1", kind="withdrawn", now_iso=NOW)
    assert by_key["LA"] == loser_round, "das Loser Bracket bleibt, wie es ist"
    assert from_heat(by_key["F"], by_key["A"]) == {2: "r2"}
    assert [op["registration_id"] for op in plan["ops"] if op["kind"] == "readvanced"] == ["r2"]
    assert_once_per_round(matches)
    assert_graph_valid(matches)


def test_heat_withdrawal_with_the_final_called_leaves_the_loser_bracket_alone():
    """Variante: das Finale ist schon aufgerufen - dort wird nicht umgebaut (die Wertung kommt mit dem Ergebnis), also
    rückt auch im Loser Bracket niemand auf."""
    matches = heats_with_losers()
    by_key = by_key_of(matches)
    apply_result(matches, by_key["A"], ["r1", "r2", "r3", "r4"])
    apply_result(matches, by_key["B"], ["r5", "r6", "r7", "r8"])
    by_key["F"]["called_at"] = NOW
    loser_round = copy.deepcopy(by_key["LA"])

    plan = plan_removal(matches, "r1", kind="withdrawn", now_iso=NOW)
    assert "readvanced" not in [op["kind"] for op in plan["ops"]]
    assert "r1" in filled_ids(by_key["F"]) and by_key["LA"] == loser_round
    assert_once_per_round(matches)


@pytest.mark.parametrize("mode", [None, "instant", "draw_round"], ids=["fest", "sofort", "topf"])
def test_heat_withdrawal_in_the_cup_moves_up_on_both_paths_in_every_mode(mode):
    """Der Läufe-Cup mit Loser Bracket, Runde 1 gefahren: fester Baum, sofort zufällig (#1590) und Auslosung nach der
    Runde (#1548, ausgeloste Plätze). Der Erste aus A tritt aus: der Dritte rückt in den Sieger-Weg, der Vierte bleibt
    allein aus A im Loser Bracket. Danach lässt sich alles bis zum Ende eintragen."""
    matches = heats_with_losers(CUP_WITH_LOSERS, 16, mode)
    by_key = by_key_of(matches)
    for key in "ABCD":
        apply_result(matches, by_key[key], filled_ids(by_key[key]))
    first, second, third, fourth = [row["registration_id"] for row in by_key["A"]["results"]]
    winners = [m for m in matches if section_of(m) != "LB" and m["round"] == 2]
    losers = [m for m in matches if section_of(m) == "LB" and m["round"] == 2]

    plan_removal(matches, first, kind="withdrawn", now_iso=NOW)
    seated_winners = {reg for m in winners for reg in filled_ids(m)}
    seated_losers = {reg for m in losers for reg in filled_ids(m)}
    assert {second, third} <= seated_winners and first not in seated_winners
    assert fourth in seated_losers and third not in seated_losers
    assert_once_per_round(matches)
    assert_graph_valid(matches)
    again = plan_removal(matches, first, kind="withdrawn", now_iso=NOW, eliminated={first})
    assert again["ops"] == [] and again["changed_ids"] == [], "ein zweiter Lauf ändert nichts"
    # Korrektur von A danach (gleiches Ergebnis): jeder bleibt auf seinem Platz - auch auf ausgelosten Plätzen, an denen
    # jetzt der Rang des Nachrückers steht.
    before = seating_of(matches, 2)
    apply_result(matches, by_key["A"], [first, second, third, fourth], eliminated={first}, force=True)
    assert seating_of(matches, 2) == before
    play_ready(matches)
    assert all(m["status"] in TERMINAL for m in matches), [m["match_key"] for m in matches if m["status"] not in TERMINAL]


def seating_of(matches: list[dict], round_no: int) -> dict[tuple[str, int], str | None]:
    return {(m["match_key"], int(slot["slot"])): slot.get("registration_id")
            for m in matches if m["round"] == round_no for slot in m["slots"]}


def show_draw(matches: list[dict], group: str, eliminated: set[str]) -> None:
    application = build_show_draw_application(matches, group, now_iso=NOW, eliminated=eliminated)
    by_id = {row["id"]: row for row in matches}
    for target_id, update in application["target_sets"].items():
        by_id[target_id].update(update)


def play_show(matches: list[dict], eliminated: set[str]) -> None:
    """Bis zum Ende: bereite Läufe eintragen, bereite Show-Runden auslosen (wie die Turnierleitung)."""
    for _ in range(60):
        ready = [m for m in matches if m["status"] == "ready"]
        if ready:
            apply_result(matches, ready[0], filled_ids(ready[0]), eliminated=eliminated)
        else:
            waiting = sorted({draw_group_of(m) for m in matches if isinstance(m.get("draw_ready"), dict) and not m.get("draw")})
            if not waiting:
                return
            show_draw(matches, waiting[0], eliminated)
        assert_once_per_round(matches)


SHOW_CASES = ["vor-dem-ende-der-runde", "runde-fertig-nicht-gelost", "sieger-weg-gelost", "loser-weg-gelost", "beide-gelost"]


@pytest.mark.parametrize("case", SHOW_CASES)
def test_heat_withdrawal_with_the_show_draw_moves_up_on_both_paths(case):
    """Show-Auslosung (#1590), je Gruppe von der Turnierleitung gelost: der Erste aus A tritt aus - vor dem Ende der
    Runde, vor dem Los, nachdem nur der Sieger- oder nur der Verlierer-Weg gelost ist, oder nach beiden Losen. Immer
    dasselbe: der Zweite und der Dritte sind im Sieger-Weg, der Vierte allein aus A im Loser Bracket, sein letzter
    Platz ist ein Freilos - nie doppelt, niemand fällt heraus. Eine Korrektur von A danach ändert nichts, und alles
    lässt sich bis zum Ende eintragen und auslosen."""
    matches = heats_with_losers(CUP_WITH_LOSERS, 16, "draw_show")
    by_key = by_key_of(matches)
    winner_group, loser_group = draw_group_of(by_key["E"]), draw_group_of(by_key["LA"])
    first, second, third, fourth = filled_ids(by_key["A"])
    apply_result(matches, by_key["A"], [first, second, third, fourth])
    gone = {first}
    if case == "vor-dem-ende-der-runde":
        plan_removal(matches, first, kind="withdrawn", now_iso=NOW)
    for key in "BCD":
        apply_result(matches, by_key[key], filled_ids(by_key[key]), eliminated=gone if case == "vor-dem-ende-der-runde" else None)
    before_removal = {"sieger-weg-gelost": [winner_group], "loser-weg-gelost": [loser_group],
                      "beide-gelost": [winner_group, loser_group]}.get(case, [])
    for group in before_removal:
        show_draw(matches, group, set())
    if case != "vor-dem-ende-der-runde":
        plan_removal(matches, first, kind="withdrawn", now_iso=NOW)
    for group in (winner_group, loser_group):
        if group not in before_removal:
            show_draw(matches, group, gone)

    winners = {reg for m in matches if m["round"] == 2 and section_of(m) != "LB" for reg in filled_ids(m)}
    losers = {reg for m in matches if m["round"] == 2 and section_of(m) == "LB" for reg in filled_ids(m)}
    assert {second, third} <= winners and fourth in losers
    assert third not in losers and first not in winners | losers
    assert len(winners) + len(losers) == 15, "alle außer dem Ausgetretenen sitzen in Runde 2 - einer hat ein Freilos"
    assert_once_per_round(matches)
    assert_graph_valid(matches)
    before = seating_of(matches, 2)
    apply_result(matches, by_key["A"], [first, second, third, fourth], eliminated=gone, force=True)
    assert seating_of(matches, 2) == before, "die Korrektur findet jeden auf seinem Platz"
    play_show(matches, gone)
    assert all(m["status"] in TERMINAL for m in matches), [m["match_key"] for m in matches if m["status"] not in TERMINAL]


def test_heat_withdrawal_after_the_show_draw_keeps_who_already_sits_in_the_drawn_heat():
    """#1942 (F6): der Dritte und der Vierte aus A sind gelost im selben Loser-Lauf. Der Erste tritt aus, der Dritte
    rückt in den Sieger-Weg. Der Vierte saß schon in diesem Lauf - der Plan meldet kein „rückt nach“ für ihn, er
    behält seinen Sitz, und der Plan sagt, dass der Lauf einen weniger hat. Ein zweiter Lauf ändert nichts, eine
    Korrektur von A findet jeden auf seinem Platz."""
    for _attempt in range(100):
        matches = heats_with_losers(CUP_WITH_LOSERS, 16, "draw_show")
        by_key = by_key_of(matches)
        for key in "ABCD":
            apply_result(matches, by_key[key], filled_ids(by_key[key]))
        for group in (draw_group_of(by_key["E"]), draw_group_of(by_key["LA"])):
            show_draw(matches, group, set())
        first, second, third, fourth = [row["registration_id"] for row in by_key["A"]["results"]]
        heat = next(m for m in matches if section_of(m) == "LB" and m["round"] == 2 and fourth in filled_ids(m))
        if third in filled_ids(heat):
            break
    else:
        pytest.fail("kein Los mit dem Dritten und Vierten aus A im selben Loser-Lauf")
    seat = next(slot for slot in heat["slots"] if slot.get("registration_id") == fourth)

    plan = plan_removal(matches, first, kind="withdrawn", now_iso=NOW)
    assert seat.get("registration_id") == fourth, "der Vierte behält seinen gelosten Sitz"
    assert third not in filled_ids(heat) and len(filled_ids(heat)) == 3
    assert not [op for op in plan["ops"] if op["kind"] == "readvanced" and op["registration_id"] == fourth]
    cleared = [op for op in plan["ops"] if op["kind"] == "slot_cleared" and op["match_id"] == heat["id"]]
    assert len(cleared) == 1 and describe_op(cleared[0]) == f"{heat['match_key']}: der Platz wird frei, 3 bleiben."
    assert_once_per_round(matches)
    assert_graph_valid(matches)

    again = plan_removal(matches, first, kind="withdrawn", now_iso=NOW, eliminated={first})
    assert again["ops"] == [] and again["changed_ids"] == [], "ein zweiter Lauf ändert nichts"
    before = seating_of(matches, 2)
    apply_result(matches, by_key["A"], [first, second, third, fourth], eliminated={first}, force=True)
    assert seating_of(matches, 2) == before, "die Korrektur findet jeden auf seinem Platz"
    play_show(matches, {first})
    assert all(m["status"] in TERMINAL for m in matches), [m["match_key"] for m in matches if m["status"] not in TERMINAL]


@pytest.mark.parametrize("called", ["sieger-weg", "loser-weg"])
def test_heat_withdrawal_with_the_show_draw_keeps_a_called_heat_as_it_is(called):
    """Show-Auslosung, nur ein Weg gelost und dort ist ein Lauf schon aufgerufen: wer darin sitzt, bleibt; sein Platz
    zählt mit - das spätere Los des anderen Wegs rechnet dieselbe Reihe. Niemand steht doppelt, niemand fällt heraus."""
    matches = heats_with_losers(CUP_WITH_LOSERS, 16, "draw_show")
    by_key = by_key_of(matches)
    winner_group, loser_group = draw_group_of(by_key["E"]), draw_group_of(by_key["LA"])
    for key in "ABCD":
        apply_result(matches, by_key[key], filled_ids(by_key[key]))
    first, second, third, fourth = [row["registration_id"] for row in by_key["A"]["results"]]
    drawn, other = (winner_group, loser_group) if called == "sieger-weg" else (loser_group, winner_group)
    show_draw(matches, drawn, set())
    sitting = first if called == "sieger-weg" else third
    heat = next(m for m in matches if m["round"] == 2 and sitting in filled_ids(m))
    heat["called_at"] = NOW
    kept = filled_ids(heat)

    plan_removal(matches, first, kind="withdrawn", now_iso=NOW)
    show_draw(matches, other, {first})
    assert filled_ids(heat) == kept, "der aufgerufene Lauf bleibt, wie er ist"
    seated = [reg for m in matches if m["round"] == 2 for reg in filled_ids(m)]
    assert second in seated and third in seated and fourth in seated
    if called == "loser-weg":
        assert first not in seated
    assert_once_per_round(matches)
    assert_graph_valid(matches)


def test_redraw_after_a_heat_withdrawal_keeps_the_withdrawn_out():
    """„Neu auslosen“ nach dem Austritt (Auslosung nach der Runde): wer ausgetreten ist, kommt mit dem neuen Los nicht
    zurück; der Zweite und der Dritte bleiben im Sieger-Weg, der Vierte im Loser Bracket."""
    matches = heats_with_losers(CUP_WITH_LOSERS, 16, "draw_round")
    by_key = by_key_of(matches)
    for key in "ABCD":
        apply_result(matches, by_key[key], filled_ids(by_key[key]))
    first, second, third, fourth = [row["registration_id"] for row in by_key["A"]["results"]]
    plan_removal(matches, first, kind="withdrawn", now_iso=NOW)
    for group in (draw_group_of(by_key["E"]), draw_group_of(by_key["LA"])):
        application = build_redraw_application(matches, group, now_iso=NOW, eliminated={first})
        by_id = {row["id"]: row for row in matches}
        for target_id, update in application["target_sets"].items():
            by_id[target_id].update(update)
    winners = {reg for m in matches if m["round"] == 2 and section_of(m) != "LB" for reg in filled_ids(m)}
    losers = {reg for m in matches if m["round"] == 2 and section_of(m) == "LB" for reg in filled_ids(m)}
    assert {second, third} <= winners and fourth in losers and third not in losers
    assert first not in winners | losers
    assert_once_per_round(matches)


def test_heat_withdrawal_with_the_first_seat_called_keeps_the_second_in_place():
    """12 Fahrer (B:1 → E, B:2 → D): der Lauf des Ersten ist schon aufgerufen, er bleibt dort (die Wertung kommt mit
    dem Ergebnis). Sein Platz zählt in der Reihe mit - der Zweite behält seinen Platz in D, niemand fällt heraus."""
    matches, _stage = ffa(12)
    by_key = by_key_of(matches)
    first, second, third, fourth = filled_ids(by_key["B"])
    apply_result(matches, by_key["B"], [first, second, third, fourth])
    seat_of_first = next(m for m in matches if m["round"] == 2 and first in filled_ids(m))
    seat_of_second = next(m for m in matches if m["round"] == 2 and second in filled_ids(m))
    assert seat_of_first["id"] != seat_of_second["id"]
    seat_of_first["called_at"] = NOW

    plan = plan_removal(matches, first, kind="withdrawn", now_iso=NOW)
    assert "readvanced" not in [op["kind"] for op in plan["ops"]]
    assert first in filled_ids(seat_of_first) and second in filled_ids(seat_of_second)
    assert third not in {reg for m in matches if m["round"] == 2 for reg in filled_ids(m)}
    assert_once_per_round(matches)


def test_duel_withdrawal_in_double_elimination_does_not_move_the_loser_up():
    """Duelle bleiben, wie sie sind: im Doppel-K.-o. rückt nach einem gespielten Spiel niemand aus dem Loser Bracket
    nach - der Gegner im Folgespiel kommt kampflos weiter, der Verlierer bleibt im Loser Bracket."""
    matches = build(8, "double_elimination")
    by_key = by_key_of(matches)
    apply_result(matches, by_key["A"], ["r1", "r8"])
    lower = [m["match_key"] for m in matches if "r8" in filled_ids(m) and m["status"] not in TERMINAL]
    plan = plan_removal(matches, "r1", kind="withdrawn", now_iso=NOW)
    assert "readvanced" not in [op["kind"] for op in plan["ops"]]
    assert [m["match_key"] for m in matches if "r8" in filled_ids(m) and m["status"] not in TERMINAL] == lower
    assert all(section_of(by_key[key]) == "LB" for key in lower)
    assert_once_per_round(matches)
    assert_graph_valid(matches)


# ---------------------------------------------------------------------------------------------- Ergebnis-Vertrag

def test_forfeit_with_a_single_seated_player_is_gradable_and_sends_nobody_on():
    """Heute brauchte eine Wertung zwei belegte Plätze (v2_match_flows). Ein Spiel „1 Spieler + offener Platz“ lässt
    sich jetzt werten: der Spieler verliert kampflos, sein Sieger-Platz im Folgespiel wird ein Freilos."""
    matches = build(8, "single_elimination", tournament={"format": "single_elim"})
    by_key = by_key_of(matches)
    apply_result(matches, by_key["A"], ["r1", "r8"])
    assert filled_ids(by_key["E"]) == ["r1"]
    raw = results_for_forfeit(by_key["E"], "r1")
    assert raw == [{"registration_id": "r1", "rank": 1, "forfeit": True}]
    application = build_v2_result_application(by_key["E"], matches, raw, actor_id="staff", now_iso=NOW)
    target_slot = next(s for s in by_key["G"]["slots"] if (s.get("source") or {}).get("match_key") == "E")
    assert target_slot["status"] == "bye" and target_slot.get("registration_id") is None
    assert application["match_set"]["status"] == "completed"
    with pytest.raises(MatchV2ResultError):
        results_for_forfeit(by_key["E"], "r9")


def test_an_eliminated_player_never_fills_a_slot_again():
    """Nach der Disqualifikation gilt bei jedem späteren Ergebnis und jeder Korrektur: die Person rückt nirgends mehr
    ein - ihr Platz wird ein Freilos, im Lauf rückt der Nächste auf."""
    matches = build(4, "single_elimination", tournament={"format": "single_elim"})
    by_key = by_key_of(matches)
    apply_result(matches, by_key["A"], ["r1", "r4"], eliminated={"r1"})
    final_slot = next(s for s in by_key["C"]["slots"] if (s.get("source") or {}).get("match_key") == "A")
    assert final_slot["status"] == "bye" and final_slot.get("registration_id") is None
    assert final_slot["source_result"]["reason"] == "eliminated"

    heats, _stage = ffa(9)
    heat = by_key_of(heats)["A"]
    first, second, third = filled_ids(heat)
    apply_result(heats, heat, [first, second, third], eliminated={first})
    semi = next(m for m in heats if second in filled_ids(m) and m["round"] == 2)
    assert set(filled_ids(semi)) >= {second, third} and first not in filled_ids(semi)


def test_a_forfeiting_player_does_not_advance_on_the_winner_path():
    """Zwei Fahrer in einem Lauf mit Quote 2: wer nicht erschienen ist, kommt nicht weiter - der Platz wird frei."""
    matches, _stage = ffa(9)
    heat = by_key_of(matches)["A"]
    first, second, third = filled_ids(heat)
    plan_removal(matches, third, kind="withdrawn", now_iso=NOW)
    assert filled_ids(heat) == [first, second] and heat["settings"]["qualifiers_per_match"] == 2
    raw = [{"registration_id": first, "rank": 1}, {"registration_id": second, "rank": 2, "forfeit": True}]
    application = build_v2_result_application(heat, matches, raw, actor_id="staff", now_iso=NOW)
    heat.update(application["match_set"])
    by_id = {row["id"]: row for row in matches}
    for target_id, update in application["target_sets"].items():
        by_id[target_id].update(update)
    semi = next(m for m in matches if any((s.get("source") or {}).get("match_key") == "A" for s in m["slots"]))
    assert first in filled_ids(semi) and second not in [s.get("registration_id") for s in semi["slots"]]
    freed = next(s for s in semi["slots"] if (s.get("source") or {}).get("match_key") == "A" and s.get("source", {}).get("rank") == 2)
    assert freed["status"] == "bye" and freed["source_result"]["reason"] == "forfeit"


def test_lineups_are_closed_for_withdrawn_and_disqualified_teams():
    from services.team_lineup import CLOSED_REGISTRATIONS, lineup_open
    assert {"withdrawn", "disqualified"} <= CLOSED_REGISTRATIONS
    tournament = {"status": "check_in"}
    assert lineup_open(tournament, {"status": "approved"}) is True
    assert lineup_open(tournament, {"status": "disqualified"}) is False


@pytest.mark.parametrize("ops, expected", [
    ([{"kind": "walkover", "text": "E: A kommt kampflos weiter."}],
     "Disqualifikation: 1 Spiel betroffen, 1 wird kampflos gewertet. E: A kommt kampflos weiter."),
    ([{"kind": "walkover", "text": "E: A kommt kampflos weiter."}, {"kind": "slot_freed", "text": "G: der Platz wird frei."}],
     "Disqualifikation: 2 Spiele betroffen, 1 wird kampflos gewertet. E: A kommt kampflos weiter. G: der Platz wird frei."),
    ([{"kind": "slot_freed", "text": "G: der Platz wird frei."}, {"kind": "slot_freed", "text": "H: der Platz wird frei."}],
     "Disqualifikation: 2 Spiele betroffen, keines wird kampflos gewertet. G: der Platz wird frei. H: der Platz wird frei."),
    ([{"kind": "walkover", "text": "E."}, {"kind": "forfeit", "text": "F."}],
     "Disqualifikation: 2 Spiele betroffen, 2 werden kampflos gewertet. E. F."),
])
def test_removal_summary_counts_in_singular_and_plural(ops, expected):
    """#1793: „1 Spiel betroffen“, „2 Spiele betroffen“ - nicht „1 Spiele“."""
    assert describe_removal({"kind": "disqualified", "mode": "tree", "ops": ops}) == expected


@pytest.mark.parametrize("rest, text", [(1, "1 offenes wird kampflos verloren gewertet"), (2, "2 offene werden kampflos verloren gewertet")])
def test_league_forfeit_summary_counts_in_singular_and_plural(rest, text):
    ops = [{"kind": "forfeit", "text": "x."} for _ in range(rest)]
    summary = describe_removal({"kind": "withdrawn", "mode": "forfeit", "played": 3, "total": 5, "ops": ops})
    assert text in summary
