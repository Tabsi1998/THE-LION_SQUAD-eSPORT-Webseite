"""Ziel-Liga der neuen Season (F.2, #1627): erst das Ziel, dann die nächste aktive Liga N - auch mit archivierter Liga oben, in der Mitte
und unten."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services.league_successor import target_level  # noqa: E402


def test_all_active_one_step():
    assert [target_level([1, 2, 3], 2, move) for move in (-1, 0, 1)] == [1, 2, 3]


def test_archived_in_the_middle_never_two_steps():
    levels = [1, 3, 4]  # Liga 2 archiviert
    assert target_level(levels, 2, -1) == 1
    assert target_level(levels, 2, 0) == 3
    assert target_level(levels, 2, 1) == 3  # Gegenprobe zur alten Rechnung: nicht Liga 4
    assert target_level(levels, 1, 1) == 3
    assert target_level(levels, 3, -1) == 1
    assert target_level(levels, 3, 1) == 4


def test_archived_on_top_and_at_the_bottom():
    assert [target_level([2, 3], 1, move) for move in (-1, 0, 1)] == [2, 2, 2]
    assert target_level([2, 3], 2, -1) == 2
    assert [target_level([1, 2], 3, move) for move in (-1, 0, 1)] == [2, 2, 2]
    assert target_level([1, 2], 2, 1) == 2


def test_two_archived_in_a_row_keep_the_movement():
    # Aktiv [1, 4]: Liga 2 und 3 archiviert - der Absteiger aus 1 geht nach 4, der Aufsteiger aus 4 nach 1.
    assert target_level([1, 4], 1, 1) == 4
    assert target_level([1, 4], 4, -1) == 1
    assert target_level([1, 4], 1, 0) == 1 and target_level([1, 4], 4, 0) == 4
    # Aktiv [1, 2, 5]: Der Absteiger aus 2 geht nach 5, der Aufsteiger aus 5 nach 2.
    assert target_level([1, 2, 5], 2, 1) == 5
    assert target_level([1, 2, 5], 5, -1) == 2
    # Am Rand bleibt es bei der Zielstufe: ganz oben kein Aufstieg, ganz unten kein Abstieg.
    assert target_level([1, 2, 5], 1, -1) == 1 and target_level([1, 2, 5], 5, 1) == 5


# ---------------------------------------------------------------- Solo-Liga (#1629, P4, S9)

def test_entries_name_the_co_team_or_the_person():
    from services import league_participants as kinds

    assert kinds.entry_of({"squad_id": "s1", "user_id": "u9"}) == "s1"
    assert kinds.entry_of({"squad_id": None, "user_id": "u1"}) == "user:u1"
    assert kinds.entry_query("s1") == {"squad_id": "s1"}
    assert kinds.entry_query("user:u1") == {"user_id": "u1", "squad_id": None}
    assert kinds.entry_fields("user:u1") == {"squad_id": None, "user_id": "u1"} and kinds.entry_fields("s1") == {"squad_id": "s1"}


def test_the_relegation_names_its_outcome_per_person_in_a_solo_league():
    from services.league_postseason_final import relegation_rows

    registrations = [
        {"id": "r1", "user_id": "u1", "squad_id": None, "display_name": "Oben", "postseason": {"pair": 1, "side": "upper"}},
        {"id": "r2", "user_id": "u2", "squad_id": None, "display_name": "Unten", "postseason": {"pair": 1, "side": "lower"}},
        {"id": "r3", "user_id": None, "squad_id": "s3", "display_name": "Team", "postseason": {"pair": 2, "side": "upper"}},
    ]
    match = {"status": "completed", "slots": [{"registration_id": "r1"}, {"registration_id": "r2"}],
             "results": [{"registration_id": "r2", "rank": 1}, {"registration_id": "r1", "rank": 2}]}

    _rows, outcome = relegation_rows([match], registrations)

    # Die Person aus der unteren Liga gewinnt: Sie steigt auf, die obere ab - je Person, wie die Folge-Season sie führt.
    assert outcome == {"user:u1": "down", "user:u2": "up", "s3": "stay"}
