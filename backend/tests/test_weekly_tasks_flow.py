"""Wochen-Aufgaben (#1669): drei Aufgaben je Wiener Woche aus dem Vorrat, Fortschritt aus den XP-Ereignissen der
Woche, Extra-XP je Aufgabe und Woche genau einmal, der Wochenwechsel beginnt neu, die Redaktion pflegt den Vorrat."""
import pathlib
import sys
from datetime import datetime, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import weekly_tasks, xp  # noqa: E402

# Ein fester Mittwoch - und der Sonntagabend, der in Wien schon Montag ist.
WEDNESDAY = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
SUNDAY_LATE_UTC = datetime(2026, 12, 27, 23, 30, tzinfo=timezone.utc)


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        xp._daily_seen.clear()
        yield instance
    finally:
        await shutdown()


async def _only(flow, *tasks: dict) -> None:
    """Den Vorrat auf genau diese Aufgaben stellen, damit die Ziehung feststeht."""
    await flow.db.weekly_tasks.insert_many([{**task, "active": True} for task in tasks])


async def _event(flow, user_id: str, source: str, ref: str, day: str) -> None:
    await flow.db.xp_events.insert_one({"id": ref, "user_id": user_id, "source": source, "ref": ref, "amount": 20, "bonus": 0, "day": day, "at": f"{day}T12:00:00+00:00"})


def test_wiener_woche_und_feste_ziehung():
    assert weekly_tasks.week_key(WEDNESDAY) == "2026-W52"
    assert weekly_tasks.week_bounds(WEDNESDAY) == ("2026-12-21", "2026-12-27")
    # Sonntag 23:30 UTC ist in Wien Montag 00:30 - schon die nächste Woche.
    assert weekly_tasks.week_key(SUNDAY_LATE_UTC) == "2026-W53"
    pool = [{"id": f"t{i}", "source": src} for i, src in enumerate(["match_played", "match_played", "vote", "friend", "lap_valid"])]
    first = weekly_tasks.pick(pool, "2026-W52")
    assert first == weekly_tasks.pick(list(reversed(pool)), "2026-W52"), "dieselbe Woche zieht dieselben Aufgaben"
    assert len(first) == 3 and len({task["source"] for task in first}) == 3, "je Quelle höchstens eine Aufgabe"


@pytest.mark.asyncio
async def test_anfangsvorrat_wird_einmal_angelegt(flow):
    chosen = await weekly_tasks.selection(flow.db, WEDNESDAY)
    # Entscheidung des Obmanns: ein Spiel, eine Zeit, ein Event - je einmal, je 25 XP.
    assert sorted((task["source"], task["target"], task["bonus"]) for task in chosen["tasks"]) == [
        ("event_attended", 1, 25), ("lap_valid", 1, 25), ("match_played", 1, 25)]
    count = await flow.db.weekly_tasks.count_documents({})
    assert count == len(weekly_tasks.DEFAULT_POOL)
    await weekly_tasks.seed_defaults(flow.db)
    assert await flow.db.weekly_tasks.count_documents({}) == count


@pytest.mark.asyncio
async def test_extra_xp_einmal_je_aufgabe_und_woche(flow):
    user = await flow.add_user(name="Spielerin")
    await _only(flow, {"id": "spiele", "title": "Zwei Spiele", "source": "match_played", "target": 2, "bonus": 100})
    view = await weekly_tasks.check(user["id"], WEDNESDAY)
    assert view["tasks"][0]["progress"] == 0 and not view["tasks"][0]["done"] and view["bonus_open"] == 100
    await _event(flow, user["id"], "match_played", "m1", "2026-12-21")
    await _event(flow, user["id"], "match_played", "m0", "2026-12-20")  # Vorwoche zählt nicht
    view = await weekly_tasks.check(user["id"], WEDNESDAY)
    assert view["tasks"][0]["progress"] == 1 and not view["tasks"][0]["awarded"]
    await _event(flow, user["id"], "match_played", "m2", "2026-12-23")
    await _event(flow, user["id"], "match_played", "m3", "2026-12-23")
    view = await weekly_tasks.check(user["id"], WEDNESDAY)
    task = view["tasks"][0]
    assert task["done"] and task["awarded"] and task["just_awarded"] and task["progress"] == 2 and task["awarded_xp"] == 100
    again = await weekly_tasks.check(user["id"], WEDNESDAY)
    assert again["tasks"][0]["awarded"] and not again["tasks"][0]["just_awarded"]
    awards = await flow.db.xp_events.count_documents({"user_id": user["id"], "source": "weekly_task"})
    assert awards == 1, "die Extra-XP kommen genau einmal"
    state = await xp.state(user["id"])
    assert state["total"] == 100


@pytest.mark.asyncio
async def test_wochenwechsel_beginnt_neu_ohne_strafe(flow):
    user = await flow.add_user(name="Fahrer")
    await _only(flow, {"id": "runde", "title": "Eine Runde", "source": "lap_valid", "target": 1, "bonus": 80})
    await _event(flow, user["id"], "lap_valid", "l1", "2026-12-23")
    await weekly_tasks.check(user["id"], WEDNESDAY)
    next_week = await weekly_tasks.check(user["id"], SUNDAY_LATE_UTC)
    assert next_week["week"] == "2026-W53" and next_week["tasks"][0]["progress"] == 0 and not next_week["tasks"][0]["awarded"]
    await _event(flow, user["id"], "lap_valid", "l2", "2026-12-28")
    next_week = await weekly_tasks.check(user["id"], SUNDAY_LATE_UTC)
    assert next_week["tasks"][0]["awarded"]
    refs = sorted([row["ref"] async for row in flow.db.xp_events.find({"user_id": user["id"], "source": "weekly_task"}, {"_id": 0, "ref": 1})])
    assert refs == ["2026-W52:runde", "2026-W53:runde"]
    assert (await xp.state(user["id"]))["total"] == 160


@pytest.mark.asyncio
async def test_gutschrift_prueft_gleich_mit_und_vorrat_aendert_laufende_woche_nicht(flow):
    user = await flow.add_user(name="Spieler")
    await _only(flow, {"id": "spiel", "title": "Ein Spiel", "source": "match_played", "target": 1, "bonus": 50})
    await weekly_tasks.selection(flow.db)  # die laufende Woche ist gezogen
    await flow.db.weekly_tasks.update_one({"id": "spiel"}, {"$set": {"bonus": 500}})
    await xp.grant(user["id"], "match_played", "match-1")
    state = await xp.state(user["id"])
    assert state["total"] == 20 + 50, "Spiel-XP plus die Extra-XP der Woche, mit dem Betrag vom Wochenbeginn"


@pytest.mark.asyncio
async def test_ohne_gezogene_woche_vergibt_die_gutschrift_nichts_extra(flow):
    user = await flow.add_user(name="Spieler")
    await xp.grant(user["id"], "match_played", "match-1")
    assert await flow.db.weekly_task_weeks.count_documents({}) == 0
    assert (await xp.state(user["id"]))["total"] == 20


@pytest.mark.asyncio
async def test_api_und_pflege_des_vorrats(flow):
    user = await flow.add_user(name="Mitglied")
    flow.act_as(user)
    response = await flow.get("/api/me/weekly-tasks")
    assert response.status_code == 200 and len(response.json()["tasks"]) == 3
    assert response.headers["cache-control"] == "private, no-store"
    assert (await flow.get("/api/admin/weekly-tasks")).status_code == 403

    editor = await flow.add_staff()
    flow.act_as(editor)
    listing = (await flow.get("/api/admin/weekly-tasks")).json()
    assert {row["value"] for row in listing["sources"]} == set(weekly_tasks.TASK_SOURCES)
    created = await flow.post("/api/admin/weekly-tasks", json={"title": "Zwei Siege", "source": "match_won", "target": 2, "bonus": 120})
    assert created.status_code == 200
    task = created.json()
    assert await flow.db.audit_logs.find_one({"action": "weekly_task.create", "target_id": task["id"]})
    bad = await flow.post("/api/admin/weekly-tasks", json={"title": "Erfolge", "source": "achievement", "target": 1, "bonus": 100})
    assert bad.status_code == 400
    paused = await flow.put(f"/api/admin/weekly-tasks/{task['id']}", json={**task, "active": False})
    assert paused.status_code == 200 and paused.json()["active"] is False
    missing = await flow.put("/api/admin/weekly-tasks/gibt-es-nicht", json={**task})
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_ruecknahme_nimmt_die_extra_xp_mit_und_neues_erfuellen_gibt_sie_wieder(flow):
    """Anmelden und wieder Abmelden erfüllt keine Aufgabe: fällt sie unter ihr Ziel, gehen die Extra-XP zurück."""
    user = await flow.add_user(name="Spielerin")
    await _only(flow, {"id": "turnier", "title": "Bei einem Turnier anmelden", "source": "tournament_registered", "target": 1, "bonus": 80})
    await weekly_tasks.selection(flow.db)  # die laufende Woche ist gezogen
    await xp.grant(user["id"], "tournament_registered", "cup-1")
    awarded = await flow.db.xp_events.count_documents({"user_id": user["id"], "source": "weekly_task"})
    assert awarded == 1
    await xp.revoke(user["id"], "tournament_registered", "cup-1")
    remaining = await flow.db.xp_events.count_documents({"user_id": user["id"], "source": "weekly_task"})
    assert remaining == 0
    assert (await xp.state(user["id"]))["total"] == 0, "weder Anmelde- noch Extra-XP bleiben"
    await xp.grant(user["id"], "tournament_registered", "cup-2")
    view = await weekly_tasks.check(user["id"])
    assert view["tasks"][0]["awarded"] and view["bonus_earned"] == 80


@pytest.mark.asyncio
async def test_ruecknahme_mit_weiterem_fortschritt_laesst_die_extra_xp(flow):
    user = await flow.add_user(name="Spieler")
    await _only(flow, {"id": "spiel", "title": "Ein Spiel", "source": "match_played", "target": 1, "bonus": 50})
    await weekly_tasks.selection(flow.db)
    await xp.grant(user["id"], "match_played", "match-1")
    await xp.grant(user["id"], "match_played", "match-2")
    await xp.revoke(user["id"], "match_played", "match-1")
    kept = await flow.db.xp_events.count_documents({"user_id": user["id"], "source": "weekly_task"})
    assert kept == 1, "ein Spiel bleibt - die Aufgabe ist weiter erfüllt"


@pytest.mark.asyncio
async def test_abschluss_wird_einmal_gefeiert_auch_wenn_schon_die_gutschrift_ihn_schrieb(flow):
    """``xp.grant`` schreibt die Extra-XP gleich gut - der erste eigene Abruf zeigt den Abschluss trotzdem als neu, danach nicht mehr."""
    user = await flow.add_user(name="Spieler")
    await _only(flow, {"id": "spiel", "title": "Ein Spiel", "source": "match_played", "target": 1, "bonus": 50})
    await weekly_tasks.selection(flow.db)
    await xp.grant(user["id"], "match_played", "match-1")
    flow.act_as(user)
    first = (await flow.get("/api/me/weekly-tasks")).json()
    assert first["tasks"][0]["awarded"] and first["tasks"][0]["just_awarded"]
    second = (await flow.get("/api/me/weekly-tasks")).json()
    assert second["tasks"][0]["awarded"] and not second["tasks"][0]["just_awarded"]
