"""Vorgaben für 1 gegen 1 und Regeln je Person (#1629, P3, S8/S11) - ohne Datenbank.

S11: Die Vorgaben einer neuen Season folgen der Teamgröße statt eines festen Mindestkaders 3 - nie mehr Pflicht-Spieler als die Teamgröße.
Bei 4 gegen 4 (die Vorgabe) bleibt alles wie vorher. S8: In einer Solo-Staffel ist der Kader die Person selbst - Check-in, Teilnehmerliste
und Spielbereitschaft rechnen dort immer mit einer Person, egal was an der Staffel steht.
"""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from services import checkin_rules, league_eligibility, league_participants as lp, league_service  # noqa: E402

SOLO = {"participant_kind": "solo"}
CONTEXT = {"league_id": "liga", "season_id": "season", "division_id": "liga-1", "staffel": "A"}


def staffel(mode: str, **fields) -> dict:
    return {"id": "staffel", "format": "league", "team_mode": mode, "league_context": dict(CONTEXT), **fields}


# ---------------------------------------------------------------- S11: Vorgaben aus der Teamgröße

def test_the_default_season_stays_as_before():
    """Gegenprobe: 4 gegen 4 mit Teilnehmerliste - Mindestkader 3, mindestens 3 auf der Liste, Check-in mit 3 (Regelwerk Nr. 46)."""
    settings = league_service.new_season_settings({})
    assert (settings["team_size"], settings["lineup_min_players"], settings["min_squad_size"]) == (4, 3, 3)
    assert checkin_rules.defaults_for_season(settings)["min_present"] == 3


@pytest.mark.parametrize("team_size, listed, squad", [(1, 1, 1), (2, 2, 2), (3, 3, 3), (4, 3, 3), (5, 3, 3), (6, 3, 3)])
def test_the_list_never_asks_for_more_players_than_the_team_size(team_size, listed, squad):
    settings = league_service.new_season_settings({"team_size": team_size})
    assert settings["lineup_min_players"] == listed
    assert settings["min_squad_size"] == squad
    assert checkin_rules.defaults_for_season(settings)["min_present"] == listed


def test_what_the_lead_sends_wins_over_the_defaults():
    settings = league_service.new_season_settings({"team_size": 2, "lineup_min_players": 1})
    assert (settings["lineup_min_players"], settings["min_squad_size"]) == (1, 2)
    settings = league_service.new_season_settings({"team_size": 2, "lineup_min_players": 2, "min_squad_size": 5})
    assert settings["min_squad_size"] == 5
    # Aufstellung je Map: wie vorher der Mindestkader aus der Teamgröße.
    assert league_service.new_season_settings({"team_size": 5, "lineup_mode": "per_map"})["min_squad_size"] == 5


def test_a_staffel_without_list_minimum_follows_the_team_size():
    """Ältere Season mit Teilnehmerliste, aber ohne ``lineup_min_players``: Die Staffel bekommt die Vorgabe aus der Teamgröße."""
    season = {"id": "season", "lineup_mode": "series", "team_size": 2}
    fields = league_service.staffel_fields({"game_id": "spiel"}, season, {"id": "liga-1", "level": 1})
    assert fields["lineup_min_players"] == 2
    four = league_service.staffel_fields({"game_id": "spiel"}, {**season, "team_size": 4}, {"id": "liga-1", "level": 1})
    assert four["lineup_min_players"] == 3, "Gegenprobe 4 gegen 4"


def test_solo_season_defaults_switch_off_the_squad_rules():
    defaults = lp.season_defaults(SOLO)
    assert defaults["team_size"] == defaults["min_squad_size"] == defaults["max_squad_size"] == defaults["lineup_min_players"] == 1
    assert defaults["one_team_per_season"] is False and defaults["new_player_wait_days"] == 0 and defaults["transfer_windows"] == []
    assert lp.season_defaults({}) == {}, "Team-Ligen legen nichts darüber"


def test_a_solo_season_lists_exactly_the_person():
    assert lp.season_problem(SOLO, {"lineup_min_players": 1}) is None
    assert lp.season_problem(SOLO, {"lineup_min_players": 2}) == lp.LIST_SIZE_SOLO
    assert lp.season_problem({}, {"lineup_min_players": 5}) is None


# ---------------------------------------------------------------- S8: die Person ist der Kader

def test_check_in_of_a_solo_staffel_needs_the_person_only():
    solo = staffel("solo", checkin_rules={**checkin_rules.DEFAULTS, "min_present": 3})
    team = staffel("team", checkin_rules={**checkin_rules.DEFAULTS, "min_present": 3})
    assert checkin_rules.rules_of(solo)["min_present"] == 1
    assert checkin_rules.rules_of(team)["min_present"] == 3, "Gegenprobe Team-Staffel"
    assert checkin_rules.rules_of(staffel("solo")) is None, "ohne Regeln kein Check-in - wie bei Co-Teams"


def test_a_person_is_ready_alone():
    assert league_eligibility.ready_minimum(staffel("solo", team_size=1, min_squad_size=3)) == 1
    assert league_eligibility.ready_minimum(staffel("solo", checkin_rules={**checkin_rules.DEFAULTS, "min_present": 3})) == 1
    assert league_eligibility.ready_minimum(staffel("team", team_size=4, min_squad_size=5)) == 5, "Gegenprobe ohne Check-in-Regeln"


TEAM_RULEBOOK = (
    "- Zulassung: nur Vereinsmitglieder.\n- Annahme: Die Liga-Leitung prüft jede Anmeldung.\n"
    "- Mindestalter: 18 Jahre am Prüftag, laut Geburtsdatum im Profil.\n"
    "- Spiel-IDs: Jeder Spieler hinterlegt im Profil Activision-ID. Jede Spiel-ID gilt nur einmal je Season.\n"
    "- Ein Co-Team je Season: Eine Person steht in dieser Season nur in einem Co-Team; ein Wechsel geht nur als Transfer.\n"
    "- Wartezeit: Neuzugänge nach dem Ende von Spielwoche 1 warten 7 Tage ab der Aufnahme, nach einem Transfer immer.\n"
    "- Stichtag für den Kader: 06.11.2026 - danach warten Neue auf die Freigabe der Liga-Leitung.\n"
    "- Transferfenster: Winterfenster 01.12.2026–07.12.2026.")


def test_the_rulebook_of_a_solo_season_names_no_squad_rules():
    """Regelwerkstext (#2269): In der Solo-Liga keine Zeilen zu Co-Team je Season, Wartezeit, Stichtag und Transfers. Team-Seasons:
    derselbe Text wie vorher, Zeichen für Zeichen - und dieselben Daten, damit keine Team-Fassung als „neu nötig“ gilt."""
    from services import league_rule_facts as facts
    from test_league_rule_facts_unit import SEASON

    team = facts.eligibility_data(SEASON, ["Activision-ID"])
    assert facts.render_eligibility(team) == TEAM_RULEBOOK
    assert "participant_kind" not in team
    solo = facts.eligibility_data(SEASON, ["Activision-ID"], solo=True)
    text = facts.render_eligibility(solo)
    assert solo["participant_kind"] == "solo" and solo["one_team_per_season"] is False and solo["roster_deadline"] is None
    for gone in ("Co-Team", "Wartezeit", "Stichtag", "Transferfenster", "- Transfers:"):
        assert gone not in text, gone
    assert "- Mindestalter: 18 Jahre" in text and "Jede Spiel-ID gilt nur einmal je Season." in text
    assert "- Kader: Jede Person spielt für sich – Kaderregeln und Transfers gibt es in dieser Liga nicht." in text


def test_the_rules_of_a_solo_season_show_no_squad_rules():
    season = {"min_squad_size": 1, "max_squad_size": 1, "one_team_per_season": True, "new_player_wait_days": 7, "min_age": 16,
              "roster_deadline": "2020-01-01", "unique_game_ids": True, "lineup_mode": "series", "lineup_min_players": 1,
              "transfer_windows": [{"start_date": "2020-01-01", "end_date": "2099-12-31"}]}
    solo = league_eligibility.rules_view(season, solo=True)
    assert solo["participant_kind"] == "solo"
    assert solo["min_squad_size"] is None and solo["max_squad_size"] is None
    assert solo["one_team_per_season"] is False and solo["new_player_wait_days"] == 0 and solo["roster_deadline"] is None
    assert solo["transfer_windows"] == [] and solo["transfer_open"] is False and solo["lineup_mode"] == "auto"
    assert solo["min_age"] == 16 and solo["unique_game_ids"] is True, "Personenregeln bleiben"
    team = league_eligibility.rules_view(season)
    assert "participant_kind" not in team, "Gegenprobe: Team-Antwort wie vorher"
    assert team["one_team_per_season"] is True and team["new_player_wait_days"] == 7 and team["transfer_open"] is True
    assert team["max_squad_size"] == 1 and team["lineup_mode"] == "series"


# ---------------------------------------------------------------- S12: Regelwerk-Baustein Check-in je Teilnehmerart (#1629, P4)

@pytest.mark.asyncio
async def test_the_checkin_block_speaks_of_players_only_in_a_solo_league():
    from services import league_rule_blocks as blocks

    season = {"checkin_rules": {"opens_minutes_before": 30, "closes_minutes_after": 15, "min_present": 3}}
    solo = await blocks._checkin(None, SOLO, season)
    team = await blocks._checkin(None, {"participant_kind": "team"}, season)

    solo_text = blocks._checkin_text(solo["data"])
    team_text = blocks._checkin_text(team["data"])
    assert "Sobald beide Spieler eingecheckt sind" in solo_text and "Fehlt ein Spieler" in solo_text and "je Team" not in solo_text
    # Gegenprobe: Team-Ligen behalten Daten und Text wie vorher - keine Fassung wird dadurch veraltet.
    assert "participant_kind" not in team["data"] and "participant_kind" not in team["source"]
    assert "Spielern je Team" in team_text and "Sobald beide Teams eingecheckt sind" in team_text