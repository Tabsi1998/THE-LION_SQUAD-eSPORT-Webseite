"""Erinnerung an die Show-Auslosung (#1942, F7): der Text nennt Baumteil und Spiele wie die Karte - stehen Winner und
Loser zugleich an, sind die beiden Meldungen zu unterscheiden."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services.draw_show import reminder_text  # noqa: E402


def _match(key: str, section: str, number: int, group: str) -> dict:
    return {"id": key, "match_key": key, "stage_id": "s1", "section": section, "round": number, "order": number,
            "round_name": f"Round {number}", "match_type": "ffa", "settings": {"draw_group": group},
            "slots": [{"slot": 1, "source": {"draw": {"label": "Runde 1"}}}]}


def _bracket() -> list[dict]:
    rows = [_match(key, "WB", 1, "") for key in ("A", "B", "C", "D")]
    rows += [_match(key, "WB", 2, "W2") for key in ("WA", "WB2")] + [_match("WF", "WB", 3, "")]
    rows += [_match(key, "LB", 1, "L1") for key in ("LA", "LB1")]
    rows += [_match(key, "LB", 2, "L2") for key in ("LC", "LD")]
    return rows


def test_reminder_names_the_side_and_the_matches():
    matches = _bracket()
    tournament = {"title": "Herbst-Cup", "format": "double_elimination"}
    loser = reminder_text({"targets": [m for m in matches if m["match_key"] in {"LD", "LC"}]}, matches, tournament, None, 4)
    winner = reminder_text({"targets": [m for m in matches if m["match_key"] in {"WA", "WB2"}]}, matches, tournament, None, 4)
    assert "Loser Runde 2 (LC, LD)" in loser
    assert "Winner Runde 2 (WA, WB2)" in winner
    assert loser != winner
    assert "4 Namen im Topf" in loser


def test_reminder_counts_one_name_in_the_singular():
    matches = _bracket()
    text = reminder_text({"targets": [matches[-1]]}, matches, {"title": "Cup"}, None, 1)
    assert "1 Name im Topf" in text and "(LD)" in text
