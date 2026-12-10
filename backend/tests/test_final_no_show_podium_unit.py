"""Nicht erschienen im Finallauf (#2891): wer im entscheidenden Lauf fehlt, steht nie auf dem Podest."""
from services.competition_snapshot import adapt_stage_matches
from services.competition_standings import (
    decided_places,
    placements_for_structure,
    public_standings,
    stage_standings,
)

REGS = [{"id": f"r{index}", "display_name": f"Spieler {index}", "user_id": f"u{index}"} for index in range(1, 7)]


def _heat(match_id, round_number, ranks, *, absent=(), section="MAIN"):
    """Ein Lauf: ``ranks`` in der Reihenfolge des Ergebnisses, ``absent`` als „nicht erschienen“ hinten."""
    order = list(ranks) + list(absent)
    return {
        "id": match_id, "tournament_id": "t1", "stage_id": "s1", "stage_number": 1, "round": round_number,
        "section": section, "status": "completed",
        "slots": [{"slot": index, "registration_id": reg, "status": "filled"} for index, reg in enumerate(order, start=1)],
        "results": [{"registration_id": reg, "rank": index} for index, reg in enumerate(ranks, start=1)]
        + [{"registration_id": reg, "rank": len(ranks) + 1, "forfeit": True, "note": "Nicht erschienen"} for reg in absent],
        "advancement": [],
    }


def _cup(final_absent=("r2",)):
    """Zwei Vorläufe zu dritt, die Ersten und der beste Zweite ins Finale zu dritt."""
    return [
        _heat("h1", 1, ["r2", "r1", "r3"]),
        _heat("h2", 1, ["r4", "r5", "r6"]),
        _heat("final", 2, [reg for reg in ("r1", "r4", "r2") if reg not in final_absent], absent=final_absent),
    ]


def test_absent_finalist_gets_no_decided_place():
    assert decided_places(_cup()) == {"r1": 1, "r4": 2}


def test_absent_finalist_leaves_the_podium_and_the_next_moves_up():
    rows = stage_standings(_cup(), REGS)
    order = [(row["registration_id"], row["rank"]) for row in rows]

    # r2 gewann den Vorlauf, war im Finale aber nicht da: Platz 3 geht an den besten Anwesenden dahinter (r5).
    assert order[:4] == [("r1", 1), ("r4", 2), ("r5", 3), ("r2", 4)]
    assert next(row for row in rows if row["registration_id"] == "r2")["no_show_final"] is True
    assert not any(row.get("no_show_final") for row in rows if row["registration_id"] != "r2")


def test_without_anyone_to_move_up_the_podium_place_stays_empty():
    """Ein einziger Lauf zu dritt, einer fehlt: Platz 3 bleibt frei, die Person steht auf 4."""
    rows = stage_standings([_heat("only", 1, ["r1", "r2"], absent=("r3",))], REGS[:3])

    assert [(row["registration_id"], row["rank"]) for row in rows] == [("r1", 1), ("r2", 2), ("r3", 4)]


def test_trophy_placements_skip_the_absent_finalist():
    snapshot = {"matches": adapt_stage_matches([_heat("only", 1, ["r1", "r2"], absent=("r3",))])}

    placements = placements_for_structure(snapshot, REGS[:3])

    by_rank = {rank: [p["registration_id"] for p in group] for rank, group in placements.items()}
    assert by_rank == {1: ["r1"], 2: ["r2"], 4: ["r3"]}


def test_public_standings_explain_the_missing_final():
    tournament = {"id": "t1", "format": "ffa", "status": "results_published"}
    snapshot = {"matches": adapt_stage_matches(_cup())}

    regs = [{**reg, "status": "approved"} for reg in REGS]
    rows = {row["registration_id"]: row for row in public_standings(tournament, snapshot, regs)}

    assert rows["r2"]["reached"].endswith("· nicht erschienen")
    assert "nicht erschienen" not in rows["r1"]["reached"]


def test_present_finalists_keep_their_places_with_one_absent_of_four():
    matches = [
        _heat("h1", 1, ["r1", "r2", "r3"]),
        _heat("h2", 1, ["r4", "r5", "r6"]),
        _heat("final", 2, ["r4", "r1", "r5"], absent=("r2",)),
    ]

    rows = stage_standings(matches, REGS)

    assert [(row["registration_id"], row["rank"]) for row in rows][:4] == [("r4", 1), ("r1", 2), ("r5", 3), ("r2", 4)]


def test_a_walkover_duel_final_stays_as_it_was():
    """Kampflos im Duell ist eine gewöhnliche Wertung - der Abwesende bleibt Zweiter."""
    duel = _heat("final", 2, ["r1"], absent=("r2",))

    assert decided_places([_heat("h1", 1, ["r1", "r3"]), _heat("h2", 1, ["r2", "r4"]), duel]) == {"r1": 1, "r2": 2}


def test_absent_in_a_final_heat_marked_as_grand_final():
    """Freier Baum mit ``[FINAL]`` (zählt als Grand Final): dieselbe Regel."""
    matches = [
        _heat("h1", 1, ["r2", "r1", "r3"]),
        _heat("h2", 1, ["r4", "r5", "r6"]),
        _heat("final", 2, ["r1", "r4"], absent=("r2",), section="FINAL"),
    ]

    rows = stage_standings(matches, REGS)

    assert [(row["registration_id"], row["rank"]) for row in rows][:4] == [("r1", 1), ("r4", 2), ("r5", 3), ("r2", 4)]


def _double_elim(*, grand_final=True, gf_absent=()):
    """Doppel-K.-o. mit Läufen zu dritt: r2 fehlt im Finale der Siegerrunde, gewinnt dann das Loser Final."""
    matches = [
        _heat("h1", 1, ["r1", "r2", "r3"]),
        _heat("h2", 1, ["r4", "r5", "r6"]),
        _heat("wb-final", 2, ["r1", "r4"], absent=("r2",)),
        _heat("lb-final", 3, ["r2", "r5", "r3"], section="LB"),
    ]
    if grand_final:
        ranks = [reg for reg in ("r2", "r1", "r4") if reg not in gf_absent]
        matches.append(_heat("gf", 4, ranks, absent=gf_absent, section="GF"))
    return matches


def test_absent_in_the_winners_final_but_winning_the_grand_final_is_first():
    """Befund zu #2891: wer danach noch in einem entscheidenden Lauf angetreten ist, gilt nicht als abwesend."""
    rows = stage_standings(_double_elim(), REGS)

    assert [(row["registration_id"], row["rank"]) for row in rows][:3] == [("r2", 1), ("r1", 2), ("r4", 3)]
    assert not any(row.get("no_show_final") for row in rows)


def test_absent_in_the_winners_final_without_grand_final_keeps_the_loser_final_place():
    rows = stage_standings(_double_elim(grand_final=False), REGS)

    assert [(row["registration_id"], row["rank"]) for row in rows][:3] == [("r1", 1), ("r2", 2), ("r5", 3)]
    assert not any(row.get("no_show_final") for row in rows)


def test_absent_in_the_grand_final_still_leaves_the_podium():
    """Fehlt jemand erst im letzten entscheidenden Lauf, rückt er trotzdem vom Podest."""
    rows = stage_standings(_double_elim(gf_absent=("r2",)), REGS)

    order = [(row["registration_id"], row["rank"]) for row in rows]
    assert order[:2] == [("r1", 1), ("r4", 2)]
    assert ("r2", 4) in order
    assert next(row for row in rows if row["registration_id"] == "r2")["no_show_final"] is True


REGS_8 = [{"id": f"r{index}", "display_name": f"Spieler {index}", "user_id": f"u{index}"} for index in range(1, 9)]


def _double_elim_four(*, wb_absent=()):
    """Doppel-K.-o. mit Läufen zu viert, Grand Final zu viert: r2 fehlt im Loser Final und kommt nicht weiter."""
    return [
        _heat("h1", 1, ["r1", "r2", "r3", "r7"]),
        _heat("h2", 1, ["r4", "r5", "r6", "r8"]),
        _heat("wb-final", 2, [reg for reg in ("r1", "r4", "r5", "r2") if reg not in wb_absent], absent=wb_absent),
        _heat("lb-final", 3, ["r5", "r3", "r6"], absent=("r2",), section="LB"),
        _heat("gf", 4, ["r4", "r1", "r5", "r3"], section="GF"),
    ]


def test_absent_in_the_loser_final_is_never_pushed_up():
    """Befund zu #2891: wer im Loser Final fehlt, steht hinter allen aus dem Grand Final - nicht auf Platz 4."""
    rows = stage_standings(_double_elim_four(), REGS_8)

    order = [(row["registration_id"], row["rank"]) for row in rows]
    assert order[:5] == [("r4", 1), ("r1", 2), ("r5", 3), ("r3", 4), ("r2", 5)]
    assert next(row for row in rows if row["registration_id"] == "r2")["no_show_final"] is True


def test_absent_in_the_winners_final_and_the_loser_final_is_never_pushed_up():
    rows = stage_standings(_double_elim_four(wb_absent=("r2",)), REGS_8)

    order = [(row["registration_id"], row["rank"]) for row in rows]
    assert order[:5] == [("r4", 1), ("r1", 2), ("r5", 3), ("r3", 4), ("r2", 5)]


def test_trophy_placements_keep_the_grand_final_fourth_on_four():
    snapshot = {"matches": adapt_stage_matches(_double_elim_four())}

    placements = placements_for_structure(snapshot, REGS_8)

    by_rank = {rank: [p["registration_id"] for p in group] for rank, group in placements.items()}
    assert by_rank[4] == ["r3"]
    assert "r2" not in [reg for rank in (1, 2, 3, 4) for reg in by_rank.get(rank, [])]
