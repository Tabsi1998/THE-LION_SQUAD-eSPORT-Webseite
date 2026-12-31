"""Die CI schneidet die Backend-Suite in Teile (#2054): jede Datei genau einmal, gleich lange Teile, und die
Gegenprobe nach dem Lauf erkennt eine fehlende oder doppelte Datei."""

import importlib.util
import json
from pathlib import Path

import pytest
import shard_plan

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "test_shards_script", ROOT / "scripts" / "test-shards.py"
)
test_shards = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(test_shards)

COUNTS = {"a.py": 10, "b.py": 4, "c.py": 30, "d.py": 1, "e.py": 7, "neu.py": 5}
DURATIONS = {"a.py": 100.0, "b.py": 20.0, "c.py": 60.0, "d.py": 50.0, "e.py": 5.0}


@pytest.mark.parametrize("total", [1, 2, 3, 4, 8])
def test_every_file_lands_in_exactly_one_shard(total):
    shards = shard_plan.plan(COUNTS, total, DURATIONS)
    placed = [name for shard in shards for name in shard]
    assert sorted(placed) == sorted(COUNTS)
    assert len(shards) == total


def test_the_plan_is_balanced_and_deterministic():
    shards = shard_plan.plan(COUNTS, 2, DURATIONS)
    assert shards == shard_plan.plan(dict(reversed(list(COUNTS.items()))), 2, DURATIONS)
    # neu.py ohne Messwert: 5 Tests mal (235 s / 52 Tests).
    estimate = {**DURATIONS, "neu.py": 5 * 235 / 52}
    loads = [sum(estimate[name] for name in shard) for shard in shards]
    assert abs(loads[0] - loads[1]) <= max(estimate.values())


def test_a_new_flow_file_is_estimated_like_other_flows_not_like_units():
    # Ein Ablauf-Test kostet ein Vielfaches eines Unit-Tests. Mit dem Gesamtmittel landete eine neue Ablauf-Datei
    # viel zu billig im Plan und schob den Teil über die Zeitgrenze (#2759).
    counts = {"a_unit.py": 100, "b_flow.py": 10, "neu_flow.py": 10, "neu_unit.py": 10}
    durations = {"a_unit.py": 10.0, "b_flow.py": 100.0}
    estimate = shard_plan.estimates(counts, durations)
    # neu_flow.py zählt wie b_flow.py (10 s je Test), nicht mit dem Gesamtmittel (110 s / 110 Tests = 1 s je Test).
    assert estimate["neu_flow.py"] == 100.0
    assert estimate["neu_unit.py"] == 1.0
    assert estimate["b_flow.py"] == 100.0
    assert shard_plan.kind_of("backend/tests/test_x_flow.py") == "flow"
    assert shard_plan.kind_of("backend/tests/test_x_unit.py") == "other"


def test_the_mongo_flows_use_their_own_durations():
    # Auf echtem MongoDB kostet jeder Test einen festen Aufschlag; mit den Dauern von mongomock lief ein Teil über
    # das Zeitlimit (#3257). Ohne FLOW_MONGO_URL (oder leer) bleibt es bei den Messwerten von mongomock.
    assert shard_plan.MONGO_DURATIONS_FILE.is_file()
    mongo = {"FLOW_MONGO_URL": "mongodb://127.0.0.1:27217"}
    assert shard_plan.durations_file(mongo) == shard_plan.MONGO_DURATIONS_FILE
    assert shard_plan.durations_file({}) == shard_plan.DURATIONS_FILE
    assert (
        shard_plan.durations_file({"FLOW_MONGO_URL": " "}) == shard_plan.DURATIONS_FILE
    )


def test_the_mongo_durations_cover_nearly_every_mongo_flow_file():
    # Fehlt eine Datei, zählt sie mit dem Mittel ihrer Art; bei vielen fehlenden ist der Plan wieder schief.
    spec = importlib.util.spec_from_file_location(
        "flow_mongo_tests_script", ROOT / "scripts" / "flow_mongo_tests.py"
    )
    flow_mongo_tests = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(flow_mongo_tests)
    measured = json.loads(shard_plan.MONGO_DURATIONS_FILE.read_text(encoding="utf-8"))
    assert all(isinstance(value, (int, float)) for value in measured.values())
    missing = sorted(set(flow_mongo_tests.selected_files()) - set(measured))
    # Ein paar neue Dateien ohne Messwert sind in Ordnung; dann mit „Dauern auffrischen“ nachmessen.
    assert len(missing) <= 10, missing


@pytest.mark.parametrize("value", ["", "0/3", "4/3", "eins/zwei", "1-3"])
def test_a_wrong_shard_value_stops_the_run(value):
    with pytest.raises(pytest.UsageError):
        shard_plan.parse_shard(value)


def _reports(tmp_path, shards):
    every = sorted({name for files in shards for name in files})
    paths = []
    for index, files in enumerate(shards, start=1):
        path = tmp_path / f"shard-{index}.json"
        path.write_text(
            json.dumps(
                {
                    "shard": index,
                    "total": len(shards),
                    "collected": 3,
                    "collection_sha256": "x",
                    "selected": len(files),
                    "files": files,
                    "all_files": every,
                }
            ),
            encoding="utf-8",
        )
        paths.append(str(path))
    return paths


def test_the_check_passes_a_clean_split(tmp_path, capsys):
    assert test_shards.check(_reports(tmp_path, [["a.py", "b.py"], ["c.py"]])) == 0
    assert "Alle 3 Tests liefen in genau einem Teil" in capsys.readouterr().out


def test_the_check_finds_a_file_in_two_shards(tmp_path, capsys):
    assert test_shards.check(_reports(tmp_path, [["a.py", "b.py"], ["b.py"]])) == 1
    assert "b.py lief in Teil 1 und in Teil 2" in capsys.readouterr().out


def test_the_check_finds_a_missing_shard(tmp_path, capsys):
    paths = _reports(tmp_path, [["a.py"], ["b.py"], ["c.py"]])
    assert test_shards.check(paths[:2]) == 1
    assert "erwartet Teile 1..3" in capsys.readouterr().out
