"""Abnahme der Wochen-Aufgaben (#1669) gegen einen echten lokalen Server: Aufgabe erfüllen, Punkte prüfen, Bilder.

Nur für einen lokalen Abnahme-Stand (docs/entwicklung/abnahme-lokal.md) - Testkonto mit Testwerten, keine echten
Personen, nie Produktion. Das Skript bricht ab, wenn Datenbank, Mongo-Adresse oder Webadressen nicht lokal sind.

Ablauf:
  1. Testkonto „Wochen Abnahme“ anlegen (Passwort zufällig, nur in der Stand-Datei), seine XP auf null stellen.
  2. Die Aufgaben der laufenden Woche ziehen und Bilder „vorher“ (Home, Profil) aufnehmen.
  3. „Ein Spiel spielen“ erfüllen, über den echten Haken: ein Testturnier mit einem zweiten Testkonto als Gegner, das
     Ergebnis geht durch ``notify_match_result_confirmed`` - dieselbe Folge wie nach ``POST /api/matches/{id}/result``
     (Spiel-XP, Sieg-XP, Prüfung der Wochen-Aufgaben). Ohne Spiel-Aufgabe in der Woche die Runde in Fast Lap über
     ``badges.on_lap_submitted``. Danach Bilder „Abschluss“, wenn Haken und Hochzählen gerade spielen.
  4. Prüfen: die Extra-XP stehen genau einmal im Rang, der erste Abruf feiert, der zweite nicht mehr; Bild „später“
     und eins mit „Bewegung reduzieren“.

Aufruf im Backend-Ordner, mit der Umgebung des Abnahme-Backends (DB_NAME, MONGO_URL, FRONTEND_URL …):

    python ../scripts/abnahme_wochen_aufgaben.py --web http://127.0.0.1:23000 --api http://127.0.0.1:28001 \\
        --bilder ../.local-testing/abnahme/wochen-aufgaben

Das Backend-Bild ist schreibgeschützt; dann in einem Hilfs-Container im Netz des Abnahme-Backends, mit dessen Umgebung
und dem Repo als Laufwerk (``docker run --network container:lsw-abnahme-backend --env-file … -v <repo>:/src:ro
-v <repo>/.local-testing:/src/.local-testing -w /src/backend --entrypoint python lsw-abnahme-backend
../scripts/abnahme_wochen_aufgaben.py --api http://127.0.0.1:8001``).

Ohne ``--bilder`` nur die Prüfungen. Bilder brauchen Playwright für Python (``pip install playwright``,
``playwright install chromium``). Schreibt den Zugang nach ``.local-testing/abnahme/state-wochen.json`` (nicht im Repo).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import pathlib
import secrets
import sys
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

EMAIL = "wochen-abnahme@abnahme.lionsquad.at"
USER_ID = "abnahme-wochen-aufgaben"
OPPONENT_ID = "abnahme-wochen-gegner"
TOURNAMENT_ID = "abnahme-wochen-turnier"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
MONGO_HOSTS = LOCAL_HOSTS | {"mongodb"}
VIEWPORTS = {"desktop": {"width": 1280, "height": 900}, "handy": {"width": 390, "height": 844}}


def target_problems(env, urls: list[str]) -> list[str]:
    """Was dagegen spricht, hier zu schreiben - leer heißt: lokaler Abnahme-Stand."""
    problems = []
    if not str(env.get("DB_NAME") or "").startswith("tls_abnahme"):
        problems.append(f"Datenbank {env.get('DB_NAME')!r} ist nicht die der Abnahme (tls_abnahme…)")
    if str(env.get("APP_ENV") or "").strip().lower() in {"production", "prod"}:
        problems.append("Umgebung ist Produktion")
    mongo = str(env.get("MONGO_URL") or "")
    hosts = mongo[len("mongodb://"):].split("/", 1)[0].rsplit("@", 1)[-1].split(",") if mongo.startswith("mongodb://") else []
    if not hosts or any(host.split(":", 1)[0] not in MONGO_HOSTS for host in hosts):
        problems.append("MONGO_URL zeigt nicht auf diesen Rechner oder den Abnahme-Stack")
    for url in [str(env.get("FRONTEND_URL") or ""), *urls]:
        if urlsplit(url).hostname not in LOCAL_HOSTS:
            problems.append(f"{url or '(leer)'} ist keine lokale Adresse")
    return problems


async def prepare_account(db, password: str) -> dict:
    from auth import password_fields
    from models import now_utc

    stamp = now_utc().isoformat()
    doc = {
        "id": USER_ID, "email": EMAIL, "username": "wochen-abnahme", "display_name": "Wochen Abnahme", "role": "player",
        "is_active": True, "email_verified": True, "privacy_policy_version": "2026-08-26", "terms_version": "2026-08-26",
        "accepted_privacy": True, "accepted_terms": True,
        # Öffentlich, sonst zeigt das eigene Profil statt der Reiter nur den Hinweis „Dein Profil ist privat“.
        "privacy_public_profile": True, "consent_required": False, "consent_updated_at": stamp,
        "created_at": stamp, "updated_at": stamp, **password_fields(password),
    }
    await db.users.update_one({"email": EMAIL}, {"$set": doc}, upsert=True)
    # Wiederholbar: das Testkonto beginnt jedes Mal ohne XP (nur dieses Konto, nur in der Abnahme-Datenbank).
    await db.xp_events.delete_many({"user_id": {"$in": [USER_ID, OPPONENT_ID]}})
    await db.user_xp.delete_many({"user_id": {"$in": [USER_ID, OPPONENT_ID]}})
    await db.matches_v2.delete_many({"tournament_id": TOURNAMENT_ID})
    # Die Erstberechnung (xp.rebuild) gleich als erledigt anlegen - sonst läuft sie nach der Anmeldung nebenher und
    # setzt den Stand auf die Historie (0) zurück, während die Gutschriften der Abnahme schon dastehen.
    await db.user_xp.insert_one({"user_id": USER_ID, "total": 0, "prestige": 0, "level": 1, "baseline_at": stamp, "updated_at": stamp})
    return doc


async def play_match(db, week: str) -> str:
    """Ein bestätigtes Spiel des Testkontos gegen das Gegner-Testkonto - nur Testdaten mit eigenen Kennungen."""
    from models import now_utc
    from services.match_notifications import notify_match_result_confirmed

    stamp = now_utc().isoformat()
    await db.users.update_one({"id": OPPONENT_ID}, {"$set": {"id": OPPONENT_ID, "username": "wochen-gegner", "display_name": "Wochen Gegner",
                                                           "email": "wochen-gegner@abnahme.lionsquad.at", "role": "player", "is_active": True,
                                                           "created_at": stamp}}, upsert=True)
    await db.tournaments.update_one({"id": TOURNAMENT_ID}, {"$set": {"id": TOURNAMENT_ID, "slug": TOURNAMENT_ID, "title": "Wochen-Abnahme-Cup",
                                                                  "status": "draft", "created_at": stamp}}, upsert=True)
    regs = [{"id": f"{TOURNAMENT_ID}-{user}", "tournament_id": TOURNAMENT_ID, "user_id": user, "status": "checked_in", "display_name": name}
            for user, name in ((USER_ID, "Wochen Abnahme"), (OPPONENT_ID, "Wochen Gegner"))]
    for reg in regs:
        await db.tournament_registrations.update_one({"id": reg["id"]}, {"$set": reg}, upsert=True)
    match_id = f"{TOURNAMENT_ID}-{week}"
    match = {"id": match_id, "tournament_id": TOURNAMENT_ID, "match_type": "duel", "status": "completed", "completed_at": stamp, "updated_at": stamp,
             "slots": [{"slot": index, "registration_id": reg["id"]} for index, reg in enumerate(regs, start=1)],
             "results": [{"registration_id": regs[0]["id"], "rank": 1, "score": 2}, {"registration_id": regs[1]["id"], "rank": 2, "score": 1}]}
    await db.matches_v2.update_one({"id": match_id}, {"$set": match}, upsert=True)
    await notify_match_result_confirmed(db, match, "matches_v2")
    return match_id


async def api_session(api: str, password: str):
    import httpx

    client = httpx.AsyncClient(base_url=api, timeout=30)
    response = await client.post("/api/auth/login", json={"email": EMAIL, "password": password, "remember": True})
    assert response.status_code == 200, f"Anmeldung: {response.status_code} {response.text[:200]}"
    return client


async def shots(web: str, cookies: list[dict], folder: pathlib.Path | None, stage: str, *, reduced: bool = False, wait_ms: int = 0) -> None:
    """Home und Profil (Reiter Erfolge) in beiden Breiten. ``wait_ms`` hält mitten im Abschluss an."""
    if folder is None:
        return
    from playwright.async_api import async_playwright

    folder.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as play:
        browser = await play.chromium.launch()
        try:
            for name, viewport in VIEWPORTS.items():
                context = await browser.new_context(viewport=viewport, reduced_motion="reduce" if reduced else "no-preference", locale="de-AT")
                await context.add_cookies(cookies)
                page = await context.new_page()
                for view, path in (("home", "/dashboard"), ("profil", "/u/me?tab=achievements")):
                    await page.goto(web + path, wait_until="load")
                    box = page.get_by_test_id("weekly-tasks").first
                    await box.wait_for(timeout=45000)
                    await box.scroll_into_view_if_needed()
                    await page.wait_for_timeout(wait_ms or 1800)
                    await page.screenshot(path=str(folder / f"{stage}-{view}-{name}.png"))
                await context.close()
        finally:
            await browser.close()


def browser_cookies(client, web: str) -> list[dict]:
    host = urlsplit(web).hostname
    return [{"name": cookie.name, "value": cookie.value, "domain": host, "path": "/"} for cookie in client.cookies.jar]


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--web", default="http://127.0.0.1:23000")
    parser.add_argument("--api", default="http://127.0.0.1:28001")
    parser.add_argument("--bilder", type=pathlib.Path, default=None, help="Ordner für die Bilder (ohne: keine Bilder)")
    args = parser.parse_args()
    problems = target_problems(os.environ, [args.web, args.api])
    if problems:
        raise SystemExit("Abgebrochen, das ist kein lokaler Abnahme-Stand: " + "; ".join(problems))

    from database import get_db
    from services import weekly_tasks, xp

    db = get_db()
    password = secrets.token_urlsafe(18)
    await prepare_account(db, password)
    state_file = ROOT / ".local-testing" / "abnahme" / "state-wochen.json"
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps({"email": EMAIL, "password": password, "web": args.web}, indent=2), encoding="utf-8")

    chosen = await weekly_tasks.selection(db)
    assert chosen and len(chosen["tasks"]) == 3, f"drei Aufgaben erwartet, gezogen: {chosen}"
    # Ein Spiel spielen, wenn es diese Woche ansteht - sonst die Runde in Fast Lap.
    task = next((row for row in chosen["tasks"] if row.get("source") == "match_played"),
                next((row for row in chosen["tasks"] if row.get("source") == "lap_valid"), None))
    assert task, "weder „Ein Spiel spielen“ noch „Eine Zeit einreichen“ steht diese Woche an"
    print(f"Woche {chosen['week']}: " + " · ".join(f"{row['title']} (+{row['bonus']} XP)" for row in chosen["tasks"]))

    client = await api_session(args.api, password)
    try:
        before = (await client.get("/api/me/weekly-tasks")).json()
        assert not any(row["awarded"] for row in before["tasks"]), "Testkonto beginnt ohne erledigte Aufgabe"
        await shots(args.web, browser_cookies(client, args.web), args.bilder, "1-vorher")

        # Aufgabe erfüllen über den echten Haken - er schreibt die XP gut, und xp.grant prüft die Wochen-Aufgaben gleich mit.
        target = int(task.get("target") or 1)
        assert target == 1, "die Abnahme erfüllt eine Aufgabe mit Ziel 1 (Startvorrat)"
        if task["source"] == "match_played":
            match_id = await play_match(db, chosen["week"])
            played = await db.xp_events.count_documents({"user_id": USER_ID, "source": "match_played", "ref": match_id})
            assert played == 1, "das bestätigte Spiel bringt dem Testkonto Spiel-XP"
        else:
            from badges import on_lap_submitted
            await on_lap_submitted(USER_ID, "abnahme-wochen-fastlap", chosen["week"], False, False)
        state = await xp.state(USER_ID)
        bonus_events = [row async for row in db.xp_events.find({"user_id": USER_ID, "source": "weekly_task"}, {"_id": 0})]
        assert len(bonus_events) == 1, f"genau eine Extra-Gutschrift erwartet, gefunden {len(bonus_events)}"
        assert bonus_events[0]["amount"] == int(task["bonus"]), "Extra-XP mit dem Betrag der Aufgabe"
        print(f"Erfüllt: {task['title']} ({target}×) - XP gesamt {state['total']}, davon Extra {bonus_events[0]['amount']}")

        # Bilder mitten im Abschluss: Haken setzt sich, Extra-XP und Rang zählen hoch. Der erste Abruf je Seite feiert,
        # deshalb die Markierung „gezeigt“ vor jedem Bild wieder lösen (nur im Abnahme-Stand).
        if args.bilder:
            for stage, wait in (("2-abschluss", 450), ("3-fertig", 2600)):
                await db.xp_events.update_many({"user_id": USER_ID, "source": "weekly_task"}, {"$unset": {"celebrated_at": ""}})
                await shots(args.web, browser_cookies(client, args.web), args.bilder, stage, wait_ms=wait)
            await db.xp_events.update_many({"user_id": USER_ID, "source": "weekly_task"}, {"$unset": {"celebrated_at": ""}})

        first = (await client.get("/api/me/weekly-tasks")).json()
        row = next(item for item in first["tasks"] if item["id"] == task["id"])
        assert row["done"] and row["awarded"] and row["just_awarded"], f"erster Abruf feiert den Abschluss: {row}"
        second = (await client.get("/api/me/weekly-tasks")).json()
        row2 = next(item for item in second["tasks"] if item["id"] == task["id"])
        assert row2["awarded"] and not row2["just_awarded"], "zweiter Abruf feiert nicht mehr"
        summary = (await client.get("/api/achievements/me/summary")).json()
        assert int(summary["level"]["xp"]) == int(state["total"]), "der Rang zeigt die XP samt Extra-XP"
        again = await weekly_tasks.check(USER_ID)
        assert sum(1 for item in again["tasks"] if item["awarded"]) == 1
        assert await db.xp_events.count_documents({"user_id": USER_ID, "source": "weekly_task"}) == 1, "Extra-XP nur einmal"
        print(f"Rang: Level {summary['level']['level']}, {summary['level']['xp']} XP - Extra-XP einmal gutgeschrieben, Abschluss einmal gefeiert.")

        await shots(args.web, browser_cookies(client, args.web), args.bilder, "4-spaeter")
        await shots(args.web, browser_cookies(client, args.web), args.bilder, "5-ruhig", reduced=True)
    finally:
        await client.aclose()
    if args.bilder:
        print(f"Bilder: {args.bilder}")
    print("Abnahme Wochen-Aufgaben: alles in Ordnung.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
