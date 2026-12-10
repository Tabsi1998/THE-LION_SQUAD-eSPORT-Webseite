"""Rangliste, Ergebnis-PDF und Urkunden stimmig (#2121): wer in der Rangliste steht, was „N“ und „Runde“ zählen und
welche Spalten das PDF je Format hat. Alle Namen sind erfunden."""

from pdf_service import _pdf_standings_tables, pdf_standings
from routes.export_routes import _tournament_certificate_metrics
from services.competition_snapshot import adapt_stage_matches, build_structure_snapshot
from services.competition_standings import (
    has_results,
    played_registrations,
    public_standings,
    reached_labels,
    stage_standings,
    standing_registrations,
)


def _duel(match_id, round_number, winner, loser, *, status="completed", section="main"):
    results = [
        {"registration_id": winner, "rank": 1, "outcome": "winner", "score": 2},
        {"registration_id": loser, "rank": 2, "outcome": "loser", "score": 1},
    ] if status == "completed" else []
    return {
        "id": match_id,
        "tournament_id": "t1",
        "stage_id": "s1",
        "stage_number": 1,
        "section": section,
        "round": round_number,
        "slots": [
            {"slot": 1, "registration_id": winner, "status": "filled", "source": {"type": "seed", "seed": 1}},
            {"slot": 2, "registration_id": loser, "status": "filled", "source": {"type": "seed", "seed": 2}},
        ],
        "results": results,
        "advancement": [],
        "status": status,
    }


REGS = [
    {"id": "r1", "display_name": "Nordlicht", "status": "checked_in"},
    {"id": "r2", "display_name": "Steinbock", "status": "approved"},
    {"id": "r3", "display_name": "Wolkenfuchs", "status": "approved"},
    {"id": "r4", "display_name": "Kieselkatze", "status": "approved"},
]


def test_a_knockout_loss_counts_as_a_loss_and_the_round_is_the_furthest_one():
    matches = adapt_stage_matches([
        _duel("a", 1, "r1", "r2"),
        _duel("b", 1, "r3", "r4"),
        _duel("f", 2, "r1", "r3"),
    ])

    rows = {row["registration_id"]: row for row in stage_standings(matches, REGS)}

    assert (rows["r1"]["won"], rows["r1"]["lost"], rows["r1"]["furthest_round"]) == (2, 0, 2)
    assert (rows["r3"]["won"], rows["r3"]["lost"], rows["r3"]["furthest_round"]) == (1, 1, 2)
    assert (rows["r2"]["won"], rows["r2"]["lost"]) == (0, 1)


def test_only_accepted_registrations_and_players_with_games_stand_in_the_table():
    matches = adapt_stage_matches([_duel("a", 1, "r1", "r5")])
    regs = [
        *REGS[:2],
        {"id": "r5", "display_name": "Ausgeschieden", "status": "disqualified"},
        {"id": "r6", "display_name": "Warteliste", "status": "waitlist"},
        {"id": "r7", "display_name": "Offen", "status": "pending"},
        {"id": "r8", "display_name": "Abgelehnt", "status": "rejected"},
        {"id": "r9", "display_name": "Nicht da", "status": "no_show"},
        {"id": "r10", "display_name": "Abgemeldet", "status": "withdrawn"},
    ]

    kept = {reg["id"] for reg in standing_registrations(regs, matches)}

    assert kept == {"r1", "r2", "r5"}


def test_knockout_without_any_result_has_no_places_yet():
    snapshot = build_structure_snapshot("t1", stage_matches=[_duel("a", 1, "r1", "r2", status="scheduled")])

    assert public_standings({"format": "single_elim"}, snapshot, REGS) == []
    assert public_standings({"format": "ffa"}, snapshot, REGS) == []


def test_a_league_without_results_still_lists_every_accepted_player():
    snapshot = build_structure_snapshot("t1", stage_matches=[])
    regs = [*REGS, {"id": "r6", "display_name": "Warteliste", "status": "waitlist"}]

    rows = public_standings({"format": "league"}, snapshot, regs)

    assert {row["registration_id"] for row in rows} == {"r1", "r2", "r3", "r4"}


def test_the_knockout_pdf_counts_rounds_not_points_and_names_teams():
    rows = [
        {"rank": 1, "display_name": "Nordlicht", "won": 2, "lost": 0, "points": 0, "furthest_round": 2},
        {"rank": 2, "display_name": "Wolkenfuchs", "won": 1, "lost": 1, "points": 0, "furthest_round": 2},
    ]

    [solo] = _pdf_standings_tables({"format": "single_elim", "team_mode": "solo"}, rows)
    [team] = _pdf_standings_tables({"format": "double_elim", "team_mode": "team"}, rows)

    assert solo["headers"] == ["Platz", "Name", "Siege", "Niederlagen", "Erreicht"]
    assert solo["rows"][1] == ["2", "Wolkenfuchs", "1", "1", "2"]
    [named] = _pdf_standings_tables({"format": "double_elim"}, [{**rows[1], "reached": "Loser Runde 4", "lost": None}])
    assert named["rows"][0][2:] == ["1", "–", "Loser Runde 4"], "ohne Wert ein Strich, nie eine erfundene 0"
    assert team["headers"][1] == "Team"


def test_the_league_pdf_has_draws_difference_and_points():
    rows = [
        {"rank": 1, "display_name": "Nordlicht", "played": 3, "won": 2, "drawn": 1, "lost": 0, "score_diff": 4, "points": 7},
        {"rank": 2, "display_name": "Steinbock", "played": 3, "won": 0, "drawn": 1, "lost": 2, "score_diff": -4, "points": 1},
    ]

    [table] = _pdf_standings_tables({"format": "league"}, rows)

    assert table["headers"] == ["Platz", "Name", "Sp", "S", "U", "N", "Diff", "Pkt"]
    assert table["rows"][0][-2:] == ["+4", "7"]
    assert table["rows"][1][-2] == "-4"


def test_the_swiss_pdf_has_buchholz():
    rows = [{"rank": 1, "display_name": "Nordlicht", "played": 3, "won": 2, "drawn": 1, "lost": 0, "buchholz": 4.5, "points": 2.5}]

    [table] = _pdf_standings_tables({"format": "swiss"}, rows)

    assert table["headers"] == ["Platz", "Name", "Sp", "S", "U", "N", "BHZ", "Pkt"]
    assert table["rows"][0][-2:] == ["4,5", "2,5"]


def test_the_swiss_pdf_shows_median_buchholz_and_who_advanced():
    """Schweizer System mit Median-Buchholz (#1559): eigene Spalte, dazu „weiter“ und „ausgeschieden“ am Namen."""
    rows = [
        {"rank": 1, "display_name": "Nordlicht", "played": 3, "won": 3, "drawn": 0, "lost": 0, "buchholz": 4, "median_buchholz": 1.5,
         "points": 3, "swiss_status": "advanced"},
        {"rank": 2, "display_name": "Steinbock", "played": 3, "won": 0, "drawn": 0, "lost": 3, "buchholz": 6, "median_buchholz": 2,
         "points": 0, "swiss_status": "eliminated"},
    ]

    [table] = _pdf_standings_tables({"format": "swiss"}, rows)

    assert table["headers"] == ["Platz", "Name", "Sp", "S", "U", "N", "MBHZ", "BHZ", "Pkt"]
    assert table["rows"][0][1] == "Nordlicht (weiter)" and table["rows"][0][-3:] == ["1,5", "4", "3"]
    assert table["rows"][1][1] == "Steinbock (ausgeschieden)"


def test_the_swiss_pdf_names_a_tie_at_the_last_advancing_place():
    rows = [{"rank": 2, "display_name": "Eisfuchs", "played": 3, "won": 2, "drawn": 0, "lost": 1, "buchholz": 4,
             "median_buchholz": 1.5, "points": 2, "swiss_status": "tied"}]

    [table] = _pdf_standings_tables({"format": "swiss"}, rows)

    assert table["rows"][0][1] == "Eisfuchs (Gleichstand an der Grenze)"


def test_the_tv_keeps_the_new_swiss_fields():
    from services.tv_display import display_standings

    [row] = display_standings([{"registration_id": "r1", "display_name": "Nordlicht", "rank": 1, "points": 3, "buchholz": 4,
                                "median_buchholz": 1.5, "swiss_status": "advanced", "tiebreak": "median_buchholz", "user_id": "u1"}])

    assert row["median_buchholz"] == 1.5 and row["swiss_status"] == "advanced" and row["tiebreak"] == "median_buchholz"
    assert "user_id" not in row


def test_the_ffa_pdf_has_average_place_and_points():
    rows = [{"rank": 1, "display_name": "Nordlicht", "played": 3, "won": 2, "lost": 1, "avg_rank": 1.33, "points": 28, "furthest_round": 2}]

    [table] = _pdf_standings_tables({"format": "ffa"}, rows)

    assert table["headers"] == ["Platz", "Name", "Sp", "Siege", "Ø Platz", "Punkte"]
    assert table["rows"][0][2:] == ["3", "2", "1,33", "28"]


def test_the_group_pdf_has_one_table_per_group_instead_of_dashes():
    rows = [
        {"group": {"id": "g1", "group_key": "a"}, "standings": [
            {"rank": 1, "display_name": "Nordlicht", "played": 1, "won": 1, "drawn": 0, "lost": 0, "score_diff": 1, "points": 3},
        ]},
        {"group": {"id": "g2", "group_key": "b", "name": "Gruppe Süd"}, "standings": [
            {"rank": 1, "display_name": "Steinbock", "played": 1, "won": 1, "drawn": 0, "lost": 0, "score_diff": 2, "points": 3},
        ]},
    ]

    tables = _pdf_standings_tables({"format": "groups"}, rows)

    assert [table["title"] for table in tables] == ["Gruppe A", "Gruppe Süd"]
    assert tables[0]["rows"] == [["1", "Nordlicht", "1", "1", "0", "0", "+1", "3"]]
    assert pdf_standings({"title": "Herbstpokal", "format": "groups"}, rows).startswith(b"%PDF-")


def test_the_fast_lap_championship_keeps_its_points():
    rows = [{"rank": 1, "display_name": "Nordlicht", "won": 2, "lost": 1, "points": 43}]

    [table] = _pdf_standings_tables({"title": "Fast Lap · Championship"}, rows)

    assert table["headers"] == ["Platz", "Name", "Siege", "Niederlagen", "Punkte"]
    assert table["rows"][0][2:] == ["2", "1", "43"]


def test_certificates_show_the_round_in_a_knockout_and_points_in_a_table():
    knockout = {"rank": 2, "won": 1, "lost": 1, "points": 0, "furthest_round": 2}
    league = {"rank": 1, "won": 2, "lost": 0, "points": 6, "score_diff": 3}

    assert _tournament_certificate_metrics(knockout, {"format": "single_elim"}) == [
        {"label": "Siege", "value": 1}, {"label": "Niederlagen", "value": 1}, {"label": "Erreicht", "value": 2}]
    assert _tournament_certificate_metrics({**knockout, "reached": "Halbfinale"}, {"format": "single_elim"})[-1] == {
        "label": "Erreicht", "value": "Halbfinale"}
    assert _tournament_certificate_metrics(league, {"format": "league"})[-1] == {"label": "Punkte", "value": 6}


def test_a_bye_is_no_result():
    bye = {**_duel("bye", 1, "r1", "r2"), "slots": [
        {"slot": 1, "registration_id": "r1", "status": "filled", "source": {"type": "seed", "seed": 1}},
        {"slot": 2, "registration_id": None, "status": "bye"},
    ], "results": [{"registration_id": "r1", "rank": 1, "outcome": "winner"}]}
    snapshot = build_structure_snapshot("t1", stage_matches=[bye, _duel("a", 1, "r3", "r4", status="scheduled")])

    assert not has_results(snapshot["matches"])
    assert public_standings({"format": "single_elim"}, snapshot, REGS) == []


def test_reached_names_the_round_from_the_tree_and_the_phase_with_several():
    double = adapt_stage_matches([
        {**_duel("w1", 1, "r1", "r2"), "round_name": "Winner Runde 1", "section": "WB"},
        {**_duel("w2", 1, "r3", "r4"), "round_name": "Winner Runde 1", "section": "WB"},
        {**_duel("l1", 2, "r2", "r4"), "round_name": "Loser Runde 2", "section": "LB"},
        {**_duel("gf", 3, "r1", "r3", status="scheduled"), "section": "GF"},
    ])
    labels = reached_labels(double, [{"id": "s1", "name": "Doppel-K.-o.", "number": 1, "stage_type": "double_elimination"}])
    assert labels["r1"] == "Grand Final" and labels["r3"] == "Grand Final"
    assert labels["r2"].startswith("Loser") and labels["r4"].startswith("Loser")

    phases = adapt_stage_matches([
        {**_duel("g1", 1, "r1", "r2"), "stage_id": "s1", "stage_number": 1, "section": "group_a"},
        {**_duel("f1", 1, "r1", "r3"), "stage_id": "s2", "stage_number": 2, "round_name": "Finale"},
    ])
    stages = [{"id": "s1", "name": "Gruppenphase", "number": 1}, {"id": "s2", "name": "Finalrunde", "number": 2}]
    labels = reached_labels(phases, stages)
    assert labels["r1"] == "Finalrunde · Finale"
    assert labels["r2"].startswith("Gruppenphase · ")


def test_the_knockout_standings_carry_how_far_everyone_got():
    snapshot = build_structure_snapshot("t1", stage_matches=[
        {**_duel("a", 1, "r1", "r2"), "round_name": "Halbfinale"},
        {**_duel("b", 1, "r3", "r4"), "round_name": "Halbfinale"},
        {**_duel("f", 2, "r1", "r3", status="scheduled"), "round_name": "Finale"},
    ], stages=[{"id": "s1", "name": "K.-o.", "number": 1, "stage_type": "single_elimination"}])

    rows = {row["registration_id"]: row for row in public_standings(
        {"format": "single_elim"}, snapshot, REGS, stages=[{"id": "s1", "name": "K.-o.", "number": 1}])}

    assert rows["r1"]["reached"] == "Finale" and rows["r2"]["reached"] == "Halbfinale"


def test_once_the_tree_is_fixed_only_who_stood_in_a_match_is_ranked():
    """#2873 (Generaltest Weberei Lions Cup): angemeldet, aber nie eingecheckt, oder zu spät eingecheckt und in keinen
    Lauf gekommen - wer in keinem Spiel stand, steht nicht in der Rangliste. Vor dem festen Baum (nur Vorschau) zählen
    alle Angenommenen und Eingecheckten wie bisher."""
    registrations = [
        {"id": "r1", "display_name": "Alpha", "status": "checked_in"},
        {"id": "r2", "display_name": "Bravo", "status": "checked_in"},
        {"id": "r3", "display_name": "Nie eingecheckt", "status": "approved"},
        {"id": "r4", "display_name": "Zu spät", "status": "checked_in"},
    ]
    heat = {
        "id": "final", "tournament_id": "t1", "stage_id": "s1", "stage_number": 1, "round": 1, "match_type": "ffa",
        "slots": [{"slot": 1, "registration_id": "r1", "status": "filled"},
                  {"slot": 2, "registration_id": "r2", "status": "filled"},
                  {"slot": 3, "registration_id": None, "status": "bye"}],
        "results": [{"registration_id": "r1", "rank": 1}, {"registration_id": "r2", "rank": 2}],
        "status": "completed",
    }
    preview = {**heat, "id": "preview", "is_preview": True, "status": "pending", "results": []}

    cup = {"id": "t1", "format": "ffa_custom_bracket"}
    assert [reg["id"] for reg in played_registrations(registrations, [preview], cup)] == ["r1", "r2", "r3", "r4"]
    assert [reg["id"] for reg in played_registrations(registrations, [heat], cup)] == ["r1", "r2"]
    snapshot = build_structure_snapshot("t1", stage_matches=[heat])
    rows = public_standings(cup, snapshot, registrations)
    assert [row["registration_id"] for row in rows] == ["r1", "r2"]
    # Eine Liga führt weiter alle - wer spät in die Staffel kam, steht ohne Spiel in der Tabelle.
    assert len(played_registrations(registrations, [heat], {"format": "league"})) == 4
