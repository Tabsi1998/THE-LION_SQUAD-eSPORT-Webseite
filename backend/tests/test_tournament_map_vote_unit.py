"""Map-Voting und Veto für Turniere (#2285, Teil 1) ohne Datenbank: Form der Vorlage, Vorlage je Phase, Prüfung gegen Pool und
Teilnehmerzahl, eine Stimme je Entry, Gleichstand nach Regel, verdeckte Abstimmung ohne Leck. Erfundene Modi, Maps und Entries."""
import json
import pathlib
import random
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services import league_veto_rules as veto  # noqa: E402
from services import tournament_map_vote as mv  # noqa: E402

HP, SND = "stellung", "suchen"


def pool(hp=3, snd=3):
    def maps(prefix, count):
        return [{"map_id": f"{prefix}-{index}", "name": f"{prefix.title()} {index}"} for index in range(1, count + 1)]
    return {"id": "pool-1", "modes": [{"mode": HP, "label": "Stellung", "maps": maps("hp", hp)},
                                      {"mode": SND, "label": "Suchen", "maps": maps("snd", snd)}]}


def vote_template(**extra):
    return mv.normalize({"enabled": True, "rounds": [{"mode": HP, "position": 1}, {"mode": SND, "position": 2},
                                                     {"mode": HP, "position": 3}], **extra})


ENTRIES = ["reg-a", "reg-b", "reg-c", "reg-d"]


# ---------------------------------------------------------------- Form

def test_defaults_are_off_and_normalize_round_trips():
    assert mv.normalize(mv.defaults()) == mv.defaults()
    assert mv.defaults()["enabled"] is False


@pytest.mark.parametrize("raw, words", [
    ({"unknown": 1}, "unbekanntes Feld"),
    ({"enabled": "ja"}, "ja oder nein"),
    ({"method": "würfeln"}, "Voting"),
    ({"visibility": "halb"}, "verdeckt"),
    ({"tie_rule": "münze"}, "Gleichstand"),
    ({"rounds": [{"mode": HP, "position": 0}]}, "Position"),
    ({"rounds": [{"mode": "", "position": 1}]}, "Modus"),
    ({"rounds": [{"mode": HP, "position": 1, "team": "A"}]}, "unbekannte"),
    ({"steps": [{"kind": "preset", "mode": HP, "position": 1}]}, "nur in der Liga"),
    ({"step_seconds": 5}, "Sekunden"),
])
def test_normalize_rejects_bad_input(raw, words):
    with pytest.raises(mv.VetoProblem) as caught:
        mv.normalize(raw)
    assert words in caught.value.detail


def test_veto_steps_use_the_league_form():
    template = mv.normalize({"enabled": True, "method": "veto", "steps": [{"kind": "ban", "mode": HP, "team": "A"}]})
    assert template["steps"] == [{"kind": "ban", "mode": HP, "team": "A", "position": None}]


# ---------------------------------------------------------------- Vorlage je Phase

def test_template_for_phase_falls_back_to_default():
    config = {"default": {"enabled": True, "rounds": [{"mode": HP, "position": 1}]},
              "phases": {"grand_final": {"enabled": True, "method": "veto",
                                         "steps": [{"kind": "ban", "mode": HP, "team": "A"},
                                                   {"kind": "decider", "mode": HP, "position": 1}]}}}
    assert mv.template_for(config, "grand_final")["method"] == mv.VETO
    assert mv.template_for(config, "loser")["method"] == mv.VOTE
    assert mv.template_for(config, None)["method"] == mv.VOTE


def test_template_for_is_off_without_config_disabled_empty_or_broken():
    assert mv.template_for(None, "main") is None
    assert mv.template_for({"default": {"enabled": False, "rounds": [{"mode": HP, "position": 1}]}}, "main") is None
    assert mv.template_for({"default": {"enabled": True}}, "main") is None
    assert mv.template_for({"default": {"enabled": True, "method": "veto", "rounds": [{"mode": HP, "position": 1}]}}, "main") is None
    assert mv.template_for({"phases": {"Grand Final!": {}}}, "main") is None
    assert mv.template_for("kaputt", "main") is None


def test_phase_can_switch_off_voting():
    config = {"default": {"enabled": True, "rounds": [{"mode": HP, "position": 1}]}, "phases": {"loser": {"enabled": False}}}
    assert mv.template_for(config, "loser") is None


# ---------------------------------------------------------------- Prüfung

def test_vote_template_fits_pool_and_order():
    assert mv.template_problems(vote_template(), pool=pool(), best_of=3, order=[HP, SND], repeat=veto.OTHER_MODE, entries=4) == []


def test_vote_template_problems_speak_of_rounds():
    problems = mv.template_problems(vote_template(), pool=pool(hp=1), best_of=3, order=[HP, SND], repeat=veto.OTHER_MODE, entries=4)
    assert problems and all("Schritt" not in line for line in problems)
    assert any("Stellung" in line and "Pool hat 1" in line for line in problems)
    missing = mv.template_problems(vote_template(), pool=pool(), best_of=5, order=None, repeat=veto.OTHER_MODE)
    assert "Position 4 ist nicht belegt – ohne Wahl oder Decider bleibt sie offen." in missing


def test_entries_count_matters():
    template = mv.normalize({"enabled": True, "method": "veto", "steps": [
        {"kind": "ban", "mode": HP, "team": "A"}, {"kind": "ban", "mode": HP, "team": "B"},
        {"kind": "decider", "mode": HP, "position": 1}]})
    assert mv.template_problems(template, pool=pool(), best_of=1, order=None, repeat=veto.OTHER_MODE, entries=2) == []
    assert "genau zwei" in mv.fits_problem(template, pool=pool(), best_of=1, order=None, repeat=veto.OTHER_MODE, entries=4)
    assert "mindestens zwei" in mv.fits_problem(vote_template(), pool=pool(), best_of=3, order=None, repeat=veto.OTHER_MODE, entries=1)
    assert mv.fits_problem(vote_template(), pool=None, best_of=3, order=None, repeat=veto.OTHER_MODE, entries=4) == \
        "Für dieses Spiel gilt kein Map-Pool."


def test_entries_of_treats_solo_and_team_alike():
    match = {"slots": [{"registration_id": "solo-1"}, {"registration_id": None}, {"registration_id": "team-2"},
                       {"registration_id": "solo-1"}]}
    assert mv.entries_of(match) == ["solo-1", "team-2"]
    assert mv.entries_of(None) == []


# ---------------------------------------------------------------- Abstimmung

def first_round(template=None, hp=3):
    return mv.open_round(veto.pool_ids(pool(hp=hp)), template or vote_template(), 0, veto.OTHER_MODE)


def test_open_round_offers_maps_of_the_mode():
    current = first_round()
    assert (current["mode"], current["position"], current["options"], current["votes"]) == (HP, 1, ["hp-1", "hp-2", "hp-3"], {})


def test_open_round_keeps_the_series_completable():
    # „Jede Map nur einmal je Serie“: Runde 1 und 3 brauchen je eine eigene Stellung-Map, beide bleiben wählbar - nur mit genug Maps.
    remaining = veto.pool_ids(pool(hp=2))
    template = vote_template()
    current = mv.open_round(remaining, template, 0, veto.NEVER)
    assert current["options"] == ["hp-1", "hp-2"]
    after = veto.apply_step(remaining, {"kind": "pick", "mode": HP}, "hp-1", veto.NEVER)
    assert mv.open_round(after, template, 2, veto.NEVER)["options"] == ["hp-2"]
    with pytest.raises(mv.VetoProblem):
        mv.open_round(after, template, 3, veto.NEVER)


def test_one_vote_per_entry_and_only_participants():
    current = mv.cast(first_round(), "reg-a", "hp-2", entries=ENTRIES)
    assert current["votes"] == {"reg-a": "hp-2"}
    with pytest.raises(mv.VetoProblem) as again:
        mv.cast(current, "reg-a", "hp-1", entries=ENTRIES)
    assert again.value.status_code == 409
    with pytest.raises(mv.VetoProblem) as stranger:
        mv.cast(current, "reg-x", "hp-1", entries=ENTRIES)
    assert stranger.value.status_code == 403
    with pytest.raises(mv.VetoProblem):
        mv.cast(current, "reg-b", "snd-1", entries=ENTRIES)
    assert not mv.complete(current, ENTRIES)


def vote_all(choices):
    current = first_round()
    for entry, map_id in choices.items():
        current = mv.cast(current, entry, map_id, entries=ENTRIES)
    return current


def test_majority_wins():
    result = mv.tally(vote_all({"reg-a": "hp-3", "reg-b": "hp-3", "reg-c": "hp-1"}), mv.TIE_POOL_ORDER)
    assert result == {"map_id": "hp-3", "counts": {"hp-1": 1, "hp-2": 0, "hp-3": 2}, "tied": [], "by": "votes"}


def test_tie_by_pool_order():
    result = mv.tally(vote_all({"reg-a": "hp-3", "reg-b": "hp-2"}), mv.TIE_POOL_ORDER)
    assert (result["map_id"], result["tied"], result["by"]) == ("hp-2", ["hp-2", "hp-3"], "pool_order")


def test_tie_by_seed_takes_the_best_seeded_vote_among_the_tied():
    current = vote_all({"reg-a": "hp-3", "reg-b": "hp-2", "reg-c": "hp-3", "reg-d": "hp-2"})
    seeds = {"reg-a": 4, "reg-b": 2, "reg-c": 3, "reg-d": None}
    assert mv.tally(current, mv.TIE_SEED, seeds=seeds)["map_id"] == "hp-2"
    assert mv.tally(current, mv.TIE_SEED, seeds={})["map_id"] == "hp-2"  # ohne Setzliste: Pool-Reihenfolge
    # Ein besser gesetzter Entry, der für keine der gleichauf liegenden Maps gestimmt hat, entscheidet nicht.
    five = [*ENTRIES, "reg-e"]
    current = first_round()
    for entry, map_id in {"reg-a": "hp-3", "reg-b": "hp-1", "reg-c": "hp-3", "reg-d": "hp-2", "reg-e": "hp-2"}.items():
        current = mv.cast(current, entry, map_id, entries=five)
    seeds = {"reg-b": 1, "reg-a": 2, "reg-c": 6, "reg-d": 7, "reg-e": 8}
    assert mv.tally(current, mv.TIE_SEED, seeds=seeds)["map_id"] == "hp-3"  # Pool-Reihenfolge gäbe hp-2


def test_tie_by_lot_only_among_the_tied():
    current = vote_all({"reg-a": "hp-3", "reg-b": "hp-2", "reg-c": "hp-1", "reg-d": "hp-1"})
    seen = {mv.tally(current, mv.TIE_RANDOM, rng=random.Random(seed))["map_id"] for seed in range(30)}
    assert seen == {"hp-1"}
    tied = vote_all({"reg-a": "hp-3", "reg-b": "hp-2"})
    seen = {mv.tally(tied, mv.TIE_RANDOM, rng=random.Random(seed))["map_id"] for seed in range(30)}
    assert seen == {"hp-2", "hp-3"}


def test_no_votes_means_all_options_tie():
    result = mv.tally(first_round(), mv.TIE_POOL_ORDER)
    assert (result["map_id"], result["tied"]) == ("hp-1", ["hp-1", "hp-2", "hp-3"])


# ---------------------------------------------------------------- Kein Leck bei verdeckter Abstimmung

def test_open_view_shows_everything():
    current = vote_all({"reg-a": "hp-3", "reg-b": "hp-2"})
    shown = mv.view(current, mv.OPEN, viewer=None, closed=False)
    assert shown["votes"] == {"reg-a": "hp-3", "reg-b": "hp-2"}
    assert shown["counts"]["hp-3"] == 1


def test_hidden_view_leaks_no_foreign_vote_while_open_or_after():
    current = vote_all({"reg-a": "hp-3", "reg-b": "hp-2", "reg-c": "hp-2"})
    during = mv.view(current, mv.HIDDEN, viewer="reg-a", closed=False)
    assert during == {"mode": HP, "position": 1, "options": ["hp-1", "hp-2", "hp-3"], "voted": ["reg-a", "reg-b", "reg-c"],
                      "own": "hp-3"}
    spectator = mv.view(current, mv.HIDDEN, viewer=None, closed=False)
    assert "hp-2" not in json.dumps({key: value for key, value in spectator.items() if key != "options"})
    after = mv.view(current, mv.HIDDEN, viewer="reg-d", closed=True)
    assert "votes" not in after and "own" not in after
    assert after["counts"] == {"hp-1": 0, "hp-2": 2, "hp-3": 1}


def test_audit_entry_hides_the_map_when_hidden():
    current = vote_all({"reg-a": "hp-3"})
    assert mv.audit_entry(current, "reg-a", mv.HIDDEN) == {"mode": HP, "position": 1, "entry": "reg-a"}
    assert mv.audit_entry(current, "reg-a", mv.OPEN)["map_id"] == "hp-3"
