"""Turnier-Meldungen (#1209) ohne Datenbank: Wer ist nach einem Spiel weiter, wer im Loser Bracket, wer ausgeschieden?"""
from services import tournament_progress as progress


def _duel(*, edges, results, **extra):
    return {"id": "m1", "match_type": "duel", "round_name": "Halbfinale", "advancement": edges,
            "results": results, "status": "completed", **extra}


WIN_LOSE = [{"registration_id": "a", "rank": 1}, {"registration_id": "b", "rank": 2}]


def test_single_elimination_winner_goes_on_and_loser_is_out():
    match = _duel(edges=[{"flow": "W", "rank": 1, "to_match_key": "F"}], results=WIN_LOSE)
    assert progress.outcomes(match) == {"a": ("advanced", 1), "b": ("eliminated", 2)}


def test_double_elimination_loser_plays_on_in_the_lower_bracket():
    match = _duel(edges=[{"flow": "W", "rank": 1, "to_match_key": "W2"}, {"flow": "L", "rank": 1, "to_match_key": "L1"}],
                  results=WIN_LOSE)
    assert progress.outcomes(match) == {"a": ("advanced", 1), "b": ("lower", 2)}


def test_a_heat_takes_the_first_places_on():
    results = [{"registration_id": rid, "rank": rank} for rank, rid in enumerate("abcd", start=1)]
    match = {"id": "h1", "match_type": "ffa", "round_name": "Durchgang C", "status": "completed", "results": results,
             "advancement": [{"flow": "R", "rank": 1, "to_match_key": "F"}, {"flow": "R", "rank": 2, "to_match_key": "F"}]}
    assert progress.outcomes(match) == {"a": ("advanced", 1), "b": ("advanced", 2), "c": ("eliminated", 3), "d": ("eliminated", 4)}


def test_no_show_never_advances_on_the_winner_path():
    match = _duel(edges=[{"flow": "W", "rank": 1, "to_match_key": "F"}],
                  results=[{"registration_id": "a", "rank": 1, "forfeit": True}, {"registration_id": "b", "rank": 2}])
    assert progress.outcomes(match)["a"] == ("eliminated", 1)


def test_final_group_and_league_games_say_nothing():
    """Ohne Weiterleitung: Finale (dafür gibt es „Turnier beendet“), Gruppe, Liga-Spieltag."""
    assert progress.outcomes(_duel(edges=[], results=WIN_LOSE)) == {}
    assert progress.outcomes(_duel(edges=[{"flow": "W", "rank": 1}], results=WIN_LOSE, status="pending")) == {}


def test_the_old_engine_with_next_match_fields():
    match = {"id": "m1", "status": "completed", "winner_id": "a", "loser_id": "b", "next_match_id": "m9"}
    assert progress.outcomes(match) == {"a": ("advanced", 1), "b": ("eliminated", 2)}
    match["next_loser_match_id"] = "m8"
    assert progress.outcomes(match) == {"a": ("advanced", 1), "b": ("lower", 2)}


def test_the_texts():
    duel = {"round_name": "Halbfinale", "match_type": "duel"}
    assert progress.message("Winter Cup", duel, "advanced", 1, 2) == ("Du bist weiter!", "Winter Cup · Halbfinale: gewonnen – du bist in der nächsten Runde.")
    assert progress.message("Winter Cup", duel, "lower", 2, 2) == ("Weiter im Loser Bracket", "Winter Cup · Halbfinale: verloren – du spielst im Loser Bracket weiter.")
    assert progress.message("Winter Cup", duel, "eliminated", 2, 2) == ("Ausgeschieden", "Winter Cup · Halbfinale: leider raus. Danke fürs Mitspielen!")
    heat = {"round_name": "Durchgang C", "match_type": "ffa"}
    assert progress.message("Winter Cup", heat, "advanced", 2, 8) == ("Platz 2 im Durchgang C: weiter", "Winter Cup: Du bist in der nächsten Runde.")
    assert progress.message("Winter Cup", heat, "eliminated", 5, 8) == ("Ausgeschieden: Platz 5 von 8", "Winter Cup · Durchgang C: leider nicht weiter. Danke fürs Mitspielen!")


def test_pause_texts():
    assert progress.pause_message("Winter Cup", "2026-11-26T13:30:00+00:00") == ("Pause bis 14:30", "Winter Cup: Es geht um 14:30 Uhr weiter.")
    assert progress.pause_message("Winter Cup", None) == ("Kurze Pause", "Winter Cup: Kurze Pause – es geht gleich weiter.")


def test_round_names_read_as_german():
    """„Platz 1 im Runde 1“ war falsch (Prüfung 26.11.): in Runde 1, im Durchgang C, ohne Namen nur der Platz."""
    assert progress.message("Cup", {"match_type": "ffa", "round": 1}, "advanced", 1, 4)[0] == "Platz 1 in Runde 1: weiter"
    assert progress.message("Cup", {"match_type": "ffa", "round_name": "Durchgang C"}, "advanced", 2, 8)[0] == "Platz 2 im Durchgang C: weiter"
    assert progress.message("Cup", {"match_type": "ffa", "round_name": "Gruppe B"}, "advanced", 2, 8)[0] == "Platz 2 in Gruppe B: weiter"
    assert progress.message("Cup", {"match_type": "ffa", "round_name": "Viertelfinale"}, "advanced", 1, 4)[0] == "Platz 1 im Viertelfinale: weiter"
    assert progress.message("Cup", {"match_type": "ffa"}, "advanced", 2, 8) == ("Platz 2: weiter", "Cup: Du bist in der nächsten Runde.")
    assert progress.message("Cup", {"match_type": "duel"}, "eliminated", 2, 2) == ("Ausgeschieden", "Cup: leider raus. Danke fürs Mitspielen!")


def test_a_heat_whose_two_qualifiers_go_to_the_same_match_is_no_grand_final():
    """Prüfung 26.11. (dritte Runde): Ein Lauf ``A: W1→C, W2→C`` mit vier Teilnehmern ist kein Grand Final - Platz 3 und 4
    sind ausgeschieden, Platz 1 und 2 weiter, niemand liest „Entscheidungsspiel“."""
    results = [{"registration_id": rid, "rank": rank} for rank, rid in enumerate("abcd", start=1)]
    heat = {"id": "A", "match_type": "ffa", "round_name": "Durchgang A", "status": "completed", "results": results,
            "advancement": [{"flow": "W", "rank": 1, "to_match_key": "C"}, {"flow": "W", "rank": 2, "to_match_key": "C"}]}
    assert not progress.is_grand_final_with_decider(heat)
    assert progress.outcomes(heat) == {"a": ("advanced", 1), "b": ("advanced", 2), "c": ("eliminated", 3), "d": ("eliminated", 4)}
    # Auch ein Duell-Format mit drei Ergebnissen ist keins.
    three = {**heat, "match_type": "duel", "results": results[:3]}
    assert not progress.is_grand_final_with_decider(three)
    duel = {**heat, "match_type": "duel", "match_key": "GF", "results": results[:2]}
    assert progress.is_grand_final_with_decider(duel)


# ---------------------------------------------------------------- Platz und Tabellenplatz (#2569)

def _se(key, round_number, slots, to=None, status="completed"):
    edges = [{"flow": "W", "rank": 1, "to_match_key": to}] if to else []
    return {"id": key, "match_key": key, "stage_id": "s1", "round": round_number, "status": status,
            "slots": [{"registration_id": rid, "status": "bye" if rid is None else "filled"} for rid in slots],
            "advancement": edges}


def test_place_range_in_a_bracket_of_four():
    semi_a, semi_b, final = _se("A", 1, ["a", "b"], "C"), _se("B", 1, ["c", "d"], "C"), _se("C", 2, ["a", "c"], status="pending")
    stage = [semi_a, semi_b, final]
    assert progress.place_range(semi_a, stage, 4) == (3, 4, 4)
    assert progress.place_range(semi_a, stage, 10) == (3, 4, 10), "das Feld ist das ganze Turnier"
    assert progress.place_text((3, 4, 10)) == "Platz 3–4 von 10"
    assert progress.place_text((3, 3, 8)) == "Platz 3 von 8"


def test_place_range_skips_byes_and_heats():
    stage = [_se("A", 1, ["a", None], "C"), _se("B", 1, ["b", "c"], "C"), _se("C", 2, ["a", "b"], status="pending")]
    assert progress.place_range(stage[1], stage, 3) == (3, 3, 3), "das Freilos platziert niemanden"
    assert progress.place_range({**stage[1], "match_type": "ffa"}, stage, 3) is None


def test_place_range_reads_old_next_match_links():
    semi = {"id": "A", "stage_id": None, "status": "completed", "next_match_id": "C",
            "slots": [{"registration_id": "a"}, {"registration_id": "b"}]}
    other = {**semi, "id": "B", "slots": [{"registration_id": "c"}, {"registration_id": "d"}]}
    final = {"id": "C", "stage_id": None, "status": "pending", "slots": [{"registration_id": "a"}, {"registration_id": None}]}
    assert progress.place_range(semi, [semi, other, final], 4) == (3, 4, 4)


def test_eliminated_message_names_the_range():
    title, body = progress.message("Cup", {"match_type": "duel", "round_name": "Viertelfinale"}, "eliminated", 2, 2,
                                   place=(5, 8, 16))
    assert title == "Ausgeschieden – Platz 5–8 von 16"
    assert body == "Cup · Viertelfinale: leider raus. Danke fürs Mitspielen!"
    assert progress.message("Cup", {"round_name": "Halbfinale"}, "lower", 2, 2, bronze=True)[0] == "Spiel um Platz 3"


def test_group_outcomes_wait_for_an_open_tie_and_share_a_place_below_the_cut():
    row = {"complete": True, "needed": 2, "order": [
        {"registration_id": "a", "tied": False, "place": 1},
        {"registration_id": "b", "tied": False, "place": 2},
        {"registration_id": "c", "tied": False, "place": 3},
        {"registration_id": "d", "tied": False, "place": 3},
    ]}
    assert progress.group_outcomes(row) == {"a": ("advanced", 1), "b": ("advanced", 2),
                                            "c": ("eliminated", 3), "d": ("eliminated", 3)}
    open_tie = {**row, "order": [{**entry, "tied": entry["place"] <= 2} for entry in row["order"]]}
    assert set(progress.group_outcomes(open_tie)) == {"c", "d"}
    assert progress.group_outcomes({**row, "complete": False}) == {}


def test_group_message_texts():
    assert progress.group_message("Cup", "Gruppe B", "advanced", 2) == (
        "Tabellenplatz 2: weiter in die K.-o.-Runde", "Cup · Gruppe B: Du bist in der K.-o.-Runde.")
    assert progress.group_message("Cup", "Gruppe B", "eliminated", 3) == (
        "Ausgeschieden als Dritter", "Cup · Gruppe B: Tabellenplatz 3 – leider nicht weiter. Danke fürs Mitspielen!")
    assert progress.group_message("", "Gruppe B", "eliminated", 12)[0] == "Ausgeschieden auf Tabellenplatz 12"
