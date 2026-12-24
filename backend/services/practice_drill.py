"""Übungsmodus für Helfer (#1685): ein Übungsturnier je Konto, ohne echte Daten.

Das Übungsturnier lebt nur in der eigenen Sammlung ``practice_drills`` (ein Dokument je Konto). Es berührt keine
Turniere, Spiele, Meldungen, Benachrichtigungen, Wertungen, Fast-Lap-Zeiten oder den TV - deshalb taucht davon
nichts öffentlich auf.

Ablauf wie am Turniertag, nur kleiner: acht Testspieler, zwei Stationen, Runde 1 mit vier Spielen (zwei sind schon
fertig). Geübt wird **Aufrufen** und **Starten**, **Ergebnis eintragen**, die **Fast-Lap-Eingabe** und die
**Auslosung**: Sind alle Spiele der Runde 1 fertig, steht „Auslosung bereit“; „Jetzt auslosen“ verteilt die vier
Sieger zufällig auf Runde 2. „Auf Anfang“ stellt den Ausgangszustand wieder her.

Die Logik hier ist rein (Zustand rein, Zustand raus); Laden und Speichern machen die Routen
(``routes/practice_routes.py``)."""

from __future__ import annotations

import copy
import random
import re

PLAYERS = [
    ("p1", "Testspieler Adler"),
    ("p2", "Testspieler Biber"),
    ("p3", "Testspieler Dachs"),
    ("p4", "Testspieler Elch"),
    ("p5", "Testspieler Fuchs"),
    ("p6", "Testspieler Igel"),
    ("p7", "Testspieler Luchs"),
    ("p8", "Testspieler Otter"),
]
STATIONS = [("s1", "Station 1"), ("s2", "Station 2")]
DRIVERS = [
    ("d1", "Testfahrerin Mira"),
    ("d2", "Testfahrer Nico"),
    ("d3", "Testfahrerin Pia"),
]

# Höchstens so viele Fast-Lap-Versuche je Übung - die Übung bleibt klein, das Dokument auch.
MAX_LAPS = 60
# Zeiten von 10 Sekunden bis unter 10 Minuten, wie in der echten Schnelleingabe üblich.
MIN_LAP_MS = 10_000
MAX_LAP_MS = 600_000

_LAP = re.compile(r"^\s*(?:(\d{1,2}):)?(\d{1,2})[,.](\d{1,3})\s*$")


class DrillError(ValueError):
    """Ein Schritt passt nicht zum Stand der Übung - die Route macht daraus 409 bzw. 422."""

    def __init__(self, message: str, *, status: int = 409):
        super().__init__(message)
        self.status = status


def _match(
    match_id: str,
    round_no: int,
    a: str,
    b: str,
    station: str,
    status: str,
    winner: str | None = None,
) -> dict:
    return {
        "id": match_id,
        "round": round_no,
        "players": [a, b],
        "station_id": station,
        "status": status,
        "winner_id": winner,
    }


def initial_state() -> dict:
    """Der Ausgangszustand - immer gleich, damit „Auf Anfang“ genau ihn wiederherstellt."""
    return {
        "version": 0,
        "players": [{"id": pid, "name": name} for pid, name in PLAYERS],
        "stations": [{"id": sid, "name": name} for sid, name in STATIONS],
        "drivers": [{"id": did, "name": name} for did, name in DRIVERS],
        "matches": [
            _match("m1", 1, "p1", "p2", "s1", "done", "p1"),
            _match("m2", 1, "p3", "p4", "s2", "done", "p4"),
            _match("m3", 1, "p5", "p6", "s1", "next"),
            _match("m4", 1, "p7", "p8", "s2", "next"),
        ],
        "drawn": False,
        "laps": [],
    }


def public_view(state: dict) -> dict:
    """Was die Seite bekommt: der Stand plus abgeleitete Angaben (Auslosung bereit, Bestzeiten, fertig)."""
    view = {
        key: copy.deepcopy(state.get(key))
        for key in (
            "version",
            "players",
            "stations",
            "drivers",
            "matches",
            "drawn",
            "laps",
        )
    }
    view["practice"] = True
    view["draw_ready"] = draw_ready(state)
    view["pot"] = _winners(state, 1) if view["draw_ready"] else []
    view["finished"] = bool(state.get("drawn")) and all(
        m["status"] == "done" for m in state.get("matches", [])
    )
    view["fastlap_board"] = fastlap_board(state)
    return view


def _find(state: dict, match_id: str) -> dict:
    for match in state.get("matches", []):
        if match["id"] == match_id:
            return match
    raise DrillError("Dieses Übungsspiel gibt es nicht.", status=404)


def _station_busy(state: dict, station_id: str, except_id: str) -> bool:
    return any(
        m["station_id"] == station_id
        and m["id"] != except_id
        and m["status"] in {"called", "running"}
        for m in state.get("matches", [])
    )


def call(state: dict, match_id: str) -> dict:
    match = _find(state, match_id)
    if match["status"] != "next":
        raise DrillError("Dieses Spiel ist schon aufgerufen oder fertig.")
    if _station_busy(state, match["station_id"], match_id):
        raise DrillError(
            "Die Station ist noch belegt - erst das laufende Spiel abschließen."
        )
    match["status"] = "called"
    return state


def release(state: dict, match_id: str) -> dict:
    """„Freigeben“: den Aufruf zurücknehmen - das Spiel steht wieder als Nächstes."""
    match = _find(state, match_id)
    if match["status"] != "called":
        raise DrillError("Nur ein aufgerufenes Spiel lässt sich freigeben.")
    match["status"] = "next"
    return state


def start(state: dict, match_id: str) -> dict:
    match = _find(state, match_id)
    if match["status"] != "called":
        raise DrillError("Erst aufrufen, dann starten.")
    match["status"] = "running"
    return state


def result(state: dict, match_id: str, winner_id: str) -> dict:
    match = _find(state, match_id)
    if match["status"] not in {"called", "running"}:
        raise DrillError(
            "Ein Ergebnis gibt es erst für ein aufgerufenes oder laufendes Spiel."
        )
    if winner_id not in match["players"]:
        raise DrillError("Der Sieger muss in diesem Spiel antreten.", status=422)
    match["status"] = "done"
    match["winner_id"] = winner_id
    return state


def _winners(state: dict, round_no: int) -> list[str]:
    return [
        m["winner_id"]
        for m in state.get("matches", [])
        if m["round"] == round_no and m.get("winner_id")
    ]


def draw_ready(state: dict) -> bool:
    first = [m for m in state.get("matches", []) if m["round"] == 1]
    return (
        not state.get("drawn")
        and bool(first)
        and all(m["status"] == "done" for m in first)
    )


def draw(state: dict, rng: random.Random | None = None) -> dict:
    """„Jetzt auslosen“: die Sieger der Runde 1 zufällig auf die zwei Spiele der Runde 2."""
    if not draw_ready(state):
        raise DrillError(
            "Die Auslosung ist erst bereit, wenn alle Spiele der Runde 1 fertig sind."
        )
    pot = _winners(state, 1)
    (rng or random.SystemRandom()).shuffle(pot)
    stations = [s["id"] for s in state["stations"]]
    for index in range(0, len(pot) - 1, 2):
        number = index // 2
        state["matches"].append(
            _match(
                f"r2-{number + 1}",
                2,
                pot[index],
                pot[index + 1],
                stations[number % len(stations)],
                "next",
            )
        )
    state["drawn"] = True
    return state


def parse_lap(text: str) -> int:
    """„1:24,587“, „84,587“ oder „1:24.5“ in Millisekunden."""
    found = _LAP.match(text or "")
    if not found:
        raise DrillError(
            "Zeit bitte als Minuten:Sekunden,Tausendstel eingeben, z. B. 1:24,587.",
            status=422,
        )
    minutes, seconds, fraction = found.groups()
    if int(seconds) > 59 and minutes:
        raise DrillError("Sekunden bitte unter 60.", status=422)
    total = (int(minutes or 0) * 60 + int(seconds)) * 1000 + int(fraction.ljust(3, "0"))
    if not MIN_LAP_MS <= total < MAX_LAP_MS:
        raise DrillError(
            "Diese Zeit passt nicht zu einer Runde (10 Sekunden bis 10 Minuten).",
            status=422,
        )
    return total


def add_lap(state: dict, driver_id: str, time_text: str) -> dict:
    if driver_id not in {d["id"] for d in state["drivers"]}:
        raise DrillError("Diesen Testfahrer gibt es nicht.", status=422)
    if len(state.get("laps", [])) >= MAX_LAPS:
        raise DrillError("Genug geübt - setz die Übung auf Anfang, um weiterzumachen.")
    millis = parse_lap(time_text)
    attempt = sum(1 for lap in state["laps"] if lap["driver_id"] == driver_id) + 1
    state["laps"].append(
        {"driver_id": driver_id, "time_ms": millis, "attempt": attempt}
    )
    return state


def fastlap_board(state: dict) -> list[dict]:
    """Bestzeit je Testfahrer, schnellste zuerst - nur für die Übungsseite."""
    best: dict[str, dict] = {}
    for lap in state.get("laps", []):
        row = best.setdefault(
            lap["driver_id"],
            {"driver_id": lap["driver_id"], "best_ms": lap["time_ms"], "attempts": 0},
        )
        row["attempts"] += 1
        row["best_ms"] = min(row["best_ms"], lap["time_ms"])
    return sorted(best.values(), key=lambda row: (row["best_ms"], row["driver_id"]))
