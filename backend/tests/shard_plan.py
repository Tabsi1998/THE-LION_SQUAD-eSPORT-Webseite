"""Die Backend-Suite in gleich lange Teile schneiden (#2054).

Die CI lässt die Suite in mehreren Teilen gleichzeitig laufen (``TEST_SHARD=2/3``). Jede Testdatei bleibt ganz in
einem Teil; verteilt wird nach der gemessenen Dauer je Datei (``shard-durations.json``), die längsten zuerst auf den
Teil mit der wenigsten Arbeit. Neue Dateien ohne Messwert zählen mit der mittleren Dauer je Test ihrer Art (Ablauf
oder Unit). Die Messwerte veralten, wenn Tests wachsen: läuft ein Teil deutlich länger als die anderen, mit
``scripts/test-shards.py durations`` aus den JUnit-Berichten eines grünen main-Laufs auffrischen. Jeder Teil rechnet
denselben Plan aus derselben Sammlung, so läuft jede Datei in genau einem Teil; ``scripts/check-test-shards.py``
prüft das nach dem Lauf anhand der Berichte, die hier geschrieben werden (``TEST_SHARD_REPORT``).

Die Abläufe auf echtem MongoDB (``FLOW_MONGO_URL``) haben eigene Messwerte (``shard-durations-mongo.json``): Dort kostet
jeder Test einen festen Aufschlag für Datenbank und Indizes, die Dauern von mongomock passen nicht. Mit ihnen landeten
Dateien mit vielen kurzen Tests in einem Teil, der über das Zeitlimit lief (#3257).

Ohne ``TEST_SHARD`` ändert sich nichts: lokal läuft wie bisher die ganze Suite.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

import pytest

DURATIONS_FILE = Path(__file__).with_name("shard-durations.json")
MONGO_DURATIONS_FILE = Path(__file__).with_name("shard-durations-mongo.json")


def durations_file(env=None) -> Path:
    """Die Messwerte zum Lauf: auf echtem MongoDB (``FLOW_MONGO_URL`` gesetzt) die eigenen, sonst die von mongomock."""
    env = os.environ if env is None else env
    if str(env.get("FLOW_MONGO_URL") or "").strip() and MONGO_DURATIONS_FILE.is_file():
        return MONGO_DURATIONS_FILE
    return DURATIONS_FILE


def parse_shard(value: str) -> tuple[int, int]:
    match = re.fullmatch(r"\s*(\d+)\s*/\s*(\d+)\s*", value or "")
    if not match or not 1 <= int(match.group(1)) <= int(match.group(2)):
        raise pytest.UsageError(f'TEST_SHARD als "n/gesamt" angeben, nicht "{value}"')
    return int(match.group(1)), int(match.group(2))


def kind_of(name: str) -> str:
    return "flow" if name.endswith("_flow.py") else "other"


def estimates(counts: dict[str, int], durations: dict[str, float]) -> dict[str, float]:
    """Sekunden je Datei: gemessen, sonst Testzahl mal mittlere Dauer je Test ihrer Art."""
    known = [name for name in counts if isinstance(durations.get(name), (int, float))]

    def average(names: list[str]) -> float | None:
        tests = sum(counts[name] for name in names)
        return sum(durations[name] for name in names) / tests if tests else None

    # Neue Dateien ohne Messwert: mittlere Dauer je Test ihrer Art. Ablauf-Tests (*_flow.py) starten die App und
    # brauchen je Test ein Vielfaches eines Unit-Tests; mit dem Gesamtmittel landeten neue Abläufe zu billig im Plan.
    overall = average(known) or 1.0
    per_kind = {
        kind: average([name for name in known if kind_of(name) == kind]) or overall
        for kind in ("flow", "other")
    }

    return {
        name: (
            float(durations[name])
            if name in known
            else counts[name] * per_kind[kind_of(name)]
        )
        for name in counts
    }


def plan(
    counts: dict[str, int], total: int, durations: dict[str, float]
) -> list[list[str]]:
    """Dateien (mit ihrer Testzahl) auf ``total`` Teile verteilen, die längsten zuerst auf den freiesten Teil."""
    estimate = estimates(counts, durations)
    loads = [0.0] * total
    shards: list[list[str]] = [[] for _ in range(total)]
    for name in sorted(counts, key=lambda name: (-estimate[name], name)):
        target = min(range(total), key=lambda index: (loads[index], index))
        loads[target] += estimate[name]
        shards[target].append(name)
    return shards


class ShardPlugin:
    def __init__(self, current: int, total: int, report: str | None):
        self.current = current
        self.total = total
        self.report = report

    # Nach allen anderen: erst wenn "-m 'not live'" & Co. ausgewählt haben, wird geschnitten.
    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, config, items):
        def name(item) -> str:
            return item.path.relative_to(config.rootpath).as_posix()

        counts: dict[str, int] = {}
        for item in items:
            counts[name(item)] = counts.get(name(item), 0) + 1
        source = durations_file()
        durations = (
            json.loads(source.read_text(encoding="utf-8")) if source.is_file() else {}
        )
        mine = set(plan(counts, self.total, durations)[self.current - 1])

        selected = [item for item in items if name(item) in mine]
        deselected = [item for item in items if name(item) not in mine]
        if deselected:
            config.hook.pytest_deselected(items=deselected)
        items[:] = selected

        # Mit pytest-xdist sammelt jeder Worker selbst; der Bericht kommt einmal (vom ersten Worker oder ohne xdist).
        if self.report and os.environ.get("PYTEST_XDIST_WORKER", "gw0") == "gw0":
            every_id = sorted(item.nodeid for item in selected + deselected)
            Path(self.report).parent.mkdir(parents=True, exist_ok=True)
            Path(self.report).write_text(
                json.dumps(
                    {
                        "shard": self.current,
                        "total": self.total,
                        "collected": len(every_id),
                        "collection_sha256": hashlib.sha256(
                            "\n".join(every_id).encode()
                        ).hexdigest(),
                        "selected": len(selected),
                        "files": sorted(mine),
                        "all_files": sorted(counts),
                    },
                    indent=1,
                )
                + "\n",
                encoding="utf-8",
            )


def configure(config) -> None:
    value = os.environ.get("TEST_SHARD", "").strip()
    if value:
        current, total = parse_shard(value)
        config.pluginmanager.register(
            ShardPlugin(current, total, os.environ.get("TEST_SHARD_REPORT")),
            "tls-shard",
        )
