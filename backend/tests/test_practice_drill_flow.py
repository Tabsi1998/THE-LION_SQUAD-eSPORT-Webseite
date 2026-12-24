"""Übungsmodus für Helfer (#1685): Das Übungsturnier läuft ganz durch - Aufrufen, Starten, Ergebnis, Auslosung, Fast
Lap -, ohne dass außerhalb von ``practice_drills`` etwas entsteht (keine Meldung, keine Benachrichtigung, keine
Wertung, kein TV). „Auf Anfang“ stellt den Ausgangszustand her. Jedes Konto übt für sich; Gäste nicht. Alle Namen
sind erfunden."""

import pathlib
import random
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402

from services import practice_drill  # noqa: E402

# Sammlungen, die das Üben anfassen darf: die eigene und die Konten der Prüfung.
OWN = {"practice_drills", "users"}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def ok(response, status: int = 200) -> dict:
    assert response.status_code == status, response.text
    return response.json()


async def snapshot(db) -> dict:
    """Anzahl der Zeilen je Sammlung außer den eigenen - vor und nach dem Üben muss sie gleich sein."""
    counts = {}
    for name in await db.list_collection_names():
        if name not in OWN:
            counts[name] = await db[name].count_documents({})
    return counts


async def play_through(flow) -> dict:
    view = await ok(await flow.get("/api/practice"))
    for match_id in ("m3", "m4"):
        view = await ok(
            await flow.post(
                f"/api/practice/matches/{match_id}/call",
                json={"version": view["version"]},
            )
        )
        view = await ok(
            await flow.post(
                f"/api/practice/matches/{match_id}/start",
                json={"version": view["version"]},
            )
        )
        match = next(m for m in view["matches"] if m["id"] == match_id)
        view = await ok(
            await flow.post(
                f"/api/practice/matches/{match_id}/result",
                json={"version": view["version"], "winner_id": match["players"][0]},
            )
        )
    assert view["draw_ready"] is True
    assert sorted(view["pot"]) == ["p1", "p4", "p5", "p7"]
    view = await ok(
        await flow.post("/api/practice/draw", json={"version": view["version"]})
    )
    view = await ok(
        await flow.post(
            "/api/practice/fastlap",
            json={"version": view["version"], "driver_id": "d1", "time": "1:24,587"},
        )
    )
    view = await ok(
        await flow.post(
            "/api/practice/fastlap",
            json={"version": view["version"], "driver_id": "d1", "time": "1:23,9"},
        )
    )
    return view


@pytest.mark.asyncio
async def test_practice_creates_no_real_records_and_reset_restores_start(flow):
    helper = await flow.add_user(role="user", name="uebung-hilfe")
    await flow.db.notifications.insert_one(
        {"id": "vorher", "user_id": "jemand", "title": "Schon da"}
    )
    before = await snapshot(flow.db)
    flow.act_as(helper)

    view = await play_through(flow)
    assert view["practice"] is True and view["drawn"] is True
    second_round = [m for m in view["matches"] if m["round"] == 2]
    assert len(second_round) == 2 and sorted(
        p for m in second_round for p in m["players"]
    ) == ["p1", "p4", "p5", "p7"]
    assert view["fastlap_board"] == [
        {"driver_id": "d1", "best_ms": 83_900, "attempts": 2}
    ]
    assert [lap["attempt"] for lap in view["laps"]] == [1, 2]

    # Nichts außerhalb der Übung: keine Meldungen, Benachrichtigungen, Spiele, Zeiten, Wertungen oder Protokolle.
    assert await snapshot(flow.db) == before
    for name in (
        "tournaments",
        "matches_v2",
        "tournament_registrations",
        "f1_lap_times",
        "notifications",
        "audit_logs",
        "tv_messages",
        "match_reports_v2",
        "user_xp",
        "xp_events",
    ):
        assert await flow.db[name].count_documents({"user_id": helper["id"]}) == 0

    reset = await ok(await flow.post("/api/practice/reset"))
    fresh = practice_drill.initial_state()
    for key in ("players", "stations", "drivers", "matches", "drawn", "laps"):
        assert reset[key] == fresh[key], key
    assert (
        reset["draw_ready"] is False
        and reset["fastlap_board"] == []
        and reset["finished"] is False
    )
    stored = await flow.db.practice_drills.find_one(
        {"user_id": helper["id"]}, {"_id": 0}
    )
    for key in ("matches", "drawn", "laps"):
        assert stored[key] == fresh[key], key
    assert await snapshot(flow.db) == before
    # Danach geht die Übung wieder von vorn.
    again = await ok(await flow.get("/api/practice"))
    assert next(m for m in again["matches"] if m["id"] == "m3")["status"] == "next"


@pytest.mark.asyncio
async def test_each_account_practices_alone_and_guests_not(flow):
    anna = await flow.add_user(role="user", name="uebung-anna")
    ben = await flow.add_user(role="user", name="uebung-ben")
    flow.act_as(anna)
    view = await ok(await flow.get("/api/practice"))
    await ok(
        await flow.post(
            "/api/practice/matches/m3/call", json={"version": view["version"]}
        )
    )
    flow.act_as(ben)
    other = await ok(await flow.get("/api/practice"))
    assert next(m for m in other["matches"] if m["id"] == "m3")["status"] == "next"
    flow.act_as(None)
    response = await flow.get("/api/practice")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_steps_check_order_version_and_input(flow):
    helper = await flow.add_user(role="user", name="uebung-pruef")
    flow.act_as(helper)
    view = await ok(await flow.get("/api/practice"))
    version = view["version"]
    # Erst aufrufen, dann starten; Auslosung erst nach Runde 1; fremder Sieger; unbekanntes Spiel.
    assert (
        await flow.post("/api/practice/matches/m3/start", json={"version": version})
    ).status_code == 409
    assert (
        await flow.post("/api/practice/draw", json={"version": version})
    ).status_code == 409
    assert (
        await flow.post("/api/practice/matches/m9/call", json={"version": version})
    ).status_code == 404
    called = await ok(
        await flow.post("/api/practice/matches/m3/call", json={"version": version})
    )
    response = await flow.post(
        "/api/practice/matches/m3/result",
        json={"version": called["version"], "winner_id": "p1"},
    )
    assert response.status_code == 422
    # Veralteter Stand (zweiter Tab): 409, nichts geändert.
    stale = await flow.post(
        "/api/practice/matches/m3/release", json={"version": version}
    )
    assert stale.status_code == 409
    released = await ok(
        await flow.post(
            "/api/practice/matches/m3/release", json={"version": called["version"]}
        )
    )
    assert next(m for m in released["matches"] if m["id"] == "m3")["status"] == "next"
    bad_lap = await flow.post(
        "/api/practice/fastlap",
        json={"version": released["version"], "driver_id": "d2", "time": "schnell"},
    )
    assert bad_lap.status_code == 422


def test_lap_times_and_draw_logic():
    assert practice_drill.parse_lap("1:24,587") == 84_587
    assert practice_drill.parse_lap("84.5") == 84_500
    for wrong in ("", "1:75,000", "0:05,000", "12:00,000", "abc"):
        with pytest.raises(practice_drill.DrillError):
            practice_drill.parse_lap(wrong)
    state = practice_drill.initial_state()
    for match_id, winner in (("m3", "p6"), ("m4", "p8")):
        practice_drill.call(state, match_id)
        practice_drill.result(state, match_id, winner)
    practice_drill.draw(state, random.Random(7))
    pairs = [m["players"] for m in state["matches"] if m["round"] == 2]
    assert sorted(p for pair in pairs for p in pair) == ["p1", "p4", "p6", "p8"]
    assert [m["station_id"] for m in state["matches"] if m["round"] == 2] == [
        "s1",
        "s2",
    ]
    # Schon ausgelost: ein zweites Auslosen geht nicht.
    with pytest.raises(practice_drill.DrillError):
        practice_drill.draw(state)
    # Station belegt: das nächste Spiel dort wartet, bis das laufende fertig ist.
    busy = practice_drill.initial_state()
    for m in busy["matches"]:
        if m["id"] == "m4":
            m["station_id"] = "s1"
    practice_drill.call(busy, "m3")
    with pytest.raises(practice_drill.DrillError):
        practice_drill.call(busy, "m4")
    practice_drill.result(busy, "m3", "p5")
    practice_drill.call(busy, "m4")
    assert practice_drill.initial_state() != state
