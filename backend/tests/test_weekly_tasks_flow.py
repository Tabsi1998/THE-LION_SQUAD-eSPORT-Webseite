"""Wochen-Aufgaben (#1669): drei Aufgaben je Wiener Woche aus dem Vorrat, Fortschritt aus den XP-Ereignissen der
Woche, Extra-XP je Aufgabe und Woche genau einmal, der Wochenwechsel beginnt neu, die Redaktion pflegt den Vorrat."""
import pathlib
import re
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
    # Die eindeutigen Indizes wie im Betrieb - sie machen jede Gutschrift einmalig.
    await xp.ensure_indexes(instance.db)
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
async def test_erste_gutschrift_der_woche_zieht_sie_und_schreibt_die_extra_xp_gleich_gut(flow):
    # Wer als Erster in der Woche spielt und danach weder Home noch Profil öffnet, bekommt die Extra-XP trotzdem.
    user = await flow.add_user(name="Spieler")
    await _only(flow, {"id": "spiel", "title": "Ein Spiel", "source": "match_played", "target": 1, "bonus": 50})
    assert await flow.db.weekly_task_weeks.count_documents({}) == 0
    await xp.grant(user["id"], "match_played", "match-1")
    assert await flow.db.weekly_task_weeks.count_documents({}) == 1
    assert (await xp.state(user["id"]))["total"] == 20 + 50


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
async def test_verwaltung_sieht_die_woche_an_ohne_sie_zu_ziehen(flow):
    editor = await flow.add_staff()
    flow.act_as(editor)
    listing = (await flow.get("/api/admin/weekly-tasks")).json()
    assert listing["current"] is None
    assert await flow.db.weekly_task_weeks.count_documents({}) == 0


_GRANT_CALL = re.compile(r"\b(?:grant|_xp)\(\s*[^,()]+,\s*(?:\"(\w+)\"|([A-Z_]+)\b)")


def _granted_sources() -> set[str]:
    """Alle Quellen, für die der Code außerhalb der Tests wirklich ``xp.grant`` (oder ``badges._xp``) aufruft - als
    Text im Aufruf oder als Konstante derselben Datei."""
    root = pathlib.Path(__file__).resolve().parents[1]
    found: set[str] = set()
    for path in root.rglob("*.py"):
        if "tests" in path.parts or ".venv" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        for literal, constant in _GRANT_CALL.findall(text):
            if literal:
                found.add(literal)
            else:
                match = re.search(rf"^{constant}\s*=\s*\"(\w+)\"", text, re.M)
                if match:
                    found.add(match.group(1))
    return found


def test_jede_quelle_einer_aufgabe_hat_eine_echte_gutschrift():
    # Sonst böte die Verwaltung eine Aufgabe an, die eine ganze Woche lang niemand schaffen kann.
    granted = _granted_sources()
    assert {"match_played", "lap_valid", "event_attended"} <= granted  # die Probe findet die bekannten Aufrufer
    assert set(weekly_tasks.TASK_SOURCES) - granted == set()
    for task in weekly_tasks.DEFAULT_POOL:
        assert task["source"] in weekly_tasks.TASK_SOURCES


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


# ------------------------------------------------------------------ Startaufgaben über die echten Wege
# Kein direkt eingefügtes XP-Ereignis: Spiel, Runde und Event laufen über dieselben Routen wie im Betrieb.

async def _own_tasks(flow, user: dict) -> dict[str, dict]:
    flow.act_as(user)
    response = await flow.get("/api/me/weekly-tasks")
    assert response.status_code == 200, response.text
    return {task["id"]: task for task in response.json()["tasks"]}


@pytest.mark.asyncio
async def test_ein_spiel_spielen_zaehlt_mit_dem_bestaetigten_ergebnis(flow):
    from achievement_play import cup, decide, open_matches, sides

    staff, tournament, users, registrations = await cup(flow, 2)
    match = (await open_matches(flow, tournament))[0]
    winner_reg = sides(match)[0]
    await decide(flow, staff, match, winner_reg)
    by_reg = {reg["id"]: user for reg, user in zip(registrations, users)}
    winner, loser = by_reg[winner_reg], next(user for reg_id, user in by_reg.items() if reg_id != winner_reg)
    for person in (winner, loser):
        task = (await _own_tasks(flow, person))["wt-spiel"]
        assert task["done"] and task["awarded"] and task["awarded_xp"] >= 25, "auch wer verliert, hat gespielt"
    won = await flow.db.xp_events.count_documents({"source": "match_won", "ref": match["id"]})
    assert won == 1 and await flow.db.xp_events.count_documents({"user_id": winner["id"], "source": "match_won"}) == 1


@pytest.mark.asyncio
async def test_korrektur_verschiebt_den_sieg_und_kampflos_zaehlt_nur_fuer_wer_da_war(flow):
    from achievement_play import cup, decide, open_matches, sides, walkover

    staff, tournament, _users, _registrations = await cup(flow, 4)
    first, second = (await open_matches(flow, tournament))[:2]
    a, b = sides(first)
    await decide(flow, staff, first, a)
    flow.act_as(staff)
    corrected = await flow.post(f"/api/matches/{first['id']}/result?force=true", json={"reason": "Stand vertauscht", "results": [
        {"registration_id": a, "rank": 2}, {"registration_id": b, "rank": 1}]})
    assert corrected.status_code == 200, corrected.text
    won = [row["user_id"] async for row in flow.db.xp_events.find({"source": "match_won", "ref": first["id"]}, {"_id": 0})]
    regs = {reg["id"]: reg async for reg in flow.db.tournament_registrations.find({}, {"_id": 0})}
    assert won == [regs[b]["user_id"]], "nach der Korrektur trägt nur der neue Sieger die Sieg-XP"
    played = await flow.db.xp_events.count_documents({"source": "match_played", "ref": first["id"]})
    assert played == 2

    present, absent = sides(second)
    await walkover(flow, staff, second, absent)
    rows = {row["user_id"]: row async for row in flow.db.xp_events.find({"ref": second["id"]}, {"_id": 0})}
    assert regs[absent]["user_id"] not in rows, "wer nicht erschienen ist, bekommt kein Spiel"
    assert regs[present]["user_id"] in rows


async def _total(flow, user_id: str) -> int:
    return int((await xp.state(user_id))["total"])


@pytest.mark.asyncio
async def test_rueckgaengig_nimmt_spiel_xp_und_extra_xp_zurueck(flow):
    from achievement_play import cup, decide, open_matches, sides

    staff, tournament, users, registrations = await cup(flow, 2)
    match = (await open_matches(flow, tournament))[0]
    before = {user["id"]: await _total(flow, user["id"]) for user in users}
    await decide(flow, staff, match, sides(match)[0])
    for user in users:
        assert await _total(flow, user["id"]) > before[user["id"]]
    flow.act_as(staff)
    undone = await flow.post(f"/api/matches/{match['id']}/result/undo", json={})
    assert undone.status_code == 200, undone.text
    assert await flow.db.xp_events.count_documents({"ref": match["id"]}) == 0, "ohne Ergebnis kein gespieltes Spiel"
    assert await flow.db.xp_events.count_documents({"source": "weekly_task"}) == 0, "die Aufgabe ist nicht mehr erfüllt"
    for user in users:
        assert await _total(flow, user["id"]) == before[user["id"]]
    # Wird das Spiel danach gespielt, gibt es alles wieder - genau einmal.
    await decide(flow, staff, await flow.reload(match), sides(match)[1])
    assert await flow.db.xp_events.count_documents({"source": "match_played", "ref": match["id"]}) == 2
    assert await flow.db.xp_events.count_documents({"source": "weekly_task"}) == 2


@pytest.mark.asyncio
async def test_korrektur_die_ein_folgespiel_zuruecksetzt_nimmt_dessen_spiel_xp_zurueck(flow):
    from achievement_play import cup, decide, open_matches, sides

    staff, tournament, _users, _registrations = await cup(flow, 4)
    first, second = (await open_matches(flow, tournament))[:2]
    await decide(flow, staff, first, sides(first)[0])
    await decide(flow, staff, second, sides(second)[0])
    final = (await open_matches(flow, tournament))[0]
    await decide(flow, staff, final, sides(final)[0])
    assert await flow.db.xp_events.count_documents({"source": "match_played", "ref": final["id"]}) == 2
    a, b = sides(first)
    flow.act_as(staff)
    corrected = await flow.post(f"/api/matches/{first['id']}/result?force=true", json={"reason": "Stand vertauscht", "results": [
        {"registration_id": a, "rank": 2}, {"registration_id": b, "rank": 1}]})
    assert corrected.status_code == 200, corrected.text
    assert not (await flow.reload(final)).get("results"), "die Korrektur setzt das Finale zurück"
    assert await flow.db.xp_events.count_documents({"ref": final["id"]}) == 0, "das Finale ist nach der Korrektur offen"


@pytest.mark.asyncio
async def test_eine_zeit_einreichen_zaehlt_mit_der_runde_in_fast_lap(flow):
    from models import new_id

    lead = await flow.add_staff()
    cid, tid = new_id(), new_id()
    await flow.db.f1_challenges.insert_one({"id": cid, "slug": f"fl-{cid[:8]}", "title": "Fast Lap", "status": "live", "visibility": "public",
                                            "unlimited_attempts": True})
    await flow.db.f1_tracks.insert_one({"id": tid, "challenge_id": cid, "name": "Teststrecke"})
    driver = await flow.add_user(name="fahrerin")
    flow.act_as(lead)
    response = await flow.post(f"/api/f1/challenges/{cid}/times", json={"user_id": driver["id"], "track_id": tid, "time_ms": 81234})
    assert response.status_code == 200, response.text
    task = (await _own_tasks(flow, driver))["wt-zeit"]
    assert task["done"] and task["awarded"]


@pytest.mark.asyncio
async def test_ein_event_besuchen_zaehlt_mit_dem_checkin(flow):
    from datetime import timedelta

    from models import now_utc

    lead = await flow.add_user(role="tournament_admin", name="leitung")
    flow.act_as(lead)
    event = (await flow.post("/api/events", json={"name": "Herbst-LAN", "status": "registration_open", "visibility": "public", "has_registration": True,
                                                  "start_date": (now_utc() + timedelta(days=3)).isoformat()})).json()
    player = await flow.add_user(role="player", name="spielerin")
    flow.act_as(player)
    reg = (await flow.post(f"/api/events/{event['id']}/registrations", json={"companion_count": 0})).json()
    assert not (await _own_tasks(flow, player))["wt-event"]["done"]
    flow.act_as(lead)
    response = await flow.patch(f"/api/events/{event['id']}/registrations/{reg['id']}", json={"status": "checked_in"})
    assert response.status_code == 200, response.text
    task = (await _own_tasks(flow, player))["wt-event"]
    assert task["done"] and task["awarded"]
    # Check-in zurückgenommen: die Aufgabe ist offen, ihre Extra-XP gehen mit.
    flow.act_as(lead)
    await flow.patch(f"/api/events/{event['id']}/registrations/{reg['id']}", json={"status": "registered"})
    task = (await _own_tasks(flow, player))["wt-event"]
    assert not task["done"] and not task["awarded"]
