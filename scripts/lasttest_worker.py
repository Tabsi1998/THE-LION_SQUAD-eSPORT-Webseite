#!/usr/bin/env python3
"""Lasttest für mehrere Backend-Prozesse (#1803, Teil 3): 150 SSE-Zuschauer, Last-Event-ID, Leader-Sperre.

Startet das Backend selbst gegen eine **lokale, leere Test-Datenbank** (nie Produktion, nie der Abnahme-Stand) und
prüft in zwei Läufen:

  A. `BACKEND_WORKERS=N` - die echte Startzeile aus `backend/docker-entrypoint.py` (ein Port, N Prozesse).
     150 Zuschauer (100 Gäste, 50 mit echter Anmeldung als Personal) hören `/api/changes/stream`; dann schreibt ein
     angemeldeter Admin viele Änderungen. Alle Zuschauer müssen jede Meldung bekommen (Zahlen und Verzögerung im Bericht).
  B. N einzelne Prozesse auf eigenen Ports an derselben Datenbank - so lässt sich ein Prozess gezielt ansprechen:
     Anmeldung an Prozess 1, Strom an Prozess 3 (echte Anmeldung am anderen Prozess); `Last-Event-ID` an einem anderen
     Prozess als dem, der die Meldung zuerst ausgeliefert hat; genau ein Leader für Planer und Discord-Bot.

    python scripts/lasttest_worker.py --python /pfad/zu/venv/bin/python --mongo-url mongodb://127.0.0.1:27017

Exit 0 grün, 1 rot. Die Datenbank (`tls_lasttest_<zufall>`) wird am Ende gelöscht. Zugänge entstehen nur für diesen
Lauf und stehen weder im Bericht noch in der Ausgabe.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
JWT_SECRET = secrets.token_urlsafe(48)  # je Lauf neu, für alle Prozesse gleich
LEADER_LINE = "[leader] Dieser Prozess führt die Einzelläufer aus"
LOST_LINE = "[leader] Leader-Sperre verloren"
LOCAL_HOSTS = ("127.0.0.1", "localhost", "[::1]")


class Check:
    def __init__(self) -> None:
        self.rows: list[tuple[bool, str]] = []

    def ok(self, condition: bool, text: str) -> bool:
        self.rows.append((bool(condition), text))
        print(("  ok   " if condition else "  FAIL ") + text, flush=True)
        return bool(condition)

    @property
    def green(self) -> bool:
        return all(flag for flag, _ in self.rows)


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(pct / 100 * (len(ordered) - 1))))]


# ------------------------------------------------------------------ Prozesse
class Backend:
    """Ein gestartetes Backend (ein oder mehrere Prozesse) mit Protokolldatei."""

    def __init__(self, args: list[str], port: int, env: dict, log: Path):
        self.port, self.log = port, log
        self._fh = open(log, "wb")
        self.proc = subprocess.Popen(args, cwd=BACKEND, env=env, stdout=self._fh, stderr=subprocess.STDOUT,
                                     start_new_session=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def text(self) -> str:
        return self.log.read_text(encoding="utf-8", errors="replace")

    def leader_count(self) -> int:
        """Übernahmen abzüglich verlorener Sperren = Prozesse, die jetzt führen (muss 1 sein)."""
        text = self.text()
        return text.count(LEADER_LINE) - text.count(LOST_LINE)

    def lost_count(self) -> int:
        return self.text().count(LOST_LINE)

    def stop(self) -> None:
        if self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
                self.proc.wait(timeout=30)
            except Exception:
                try:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                except Exception:
                    pass
        self._fh.close()


def backend_env(args, db_name: str, upload: Path, **extra) -> dict:
    env = dict(os.environ)
    for name in ("WEB_CONCURRENCY", "BACKEND_WORKERS", "CHANGE_EVENT_BUS", "DISABLE_SCHEDULER"):
        env.pop(name, None)
    env.update({
        "APP_ENV": "test", "MONGO_URL": args.mongo_url, "DB_NAME": db_name, "UPLOAD_DIR": str(upload),
        "DISABLE_SCHEDULER": "false", "JWT_SECRET": JWT_SECRET, "PYTHONUNBUFFERED": "1", "TZ": "UTC",
    })
    env.update({k: str(v) for k, v in extra.items()})
    return env


def entrypoint_args(args, workers: int, port: int) -> list[str]:
    """Die Startzeile aus docker-entrypoint.py - mit BACKEND_WORKERS, nur an 127.0.0.1."""
    code = ("import json,runpy,sys; sys.path.insert(0, '.'); "
            "print(json.dumps(runpy.run_path('docker-entrypoint.py')['build_uvicorn_args']()))")
    env = dict(os.environ, BACKEND_WORKERS=str(workers), PORT=str(port), APP_ENV="test", UPLOAD_DIR="/tmp",
               PYTHONPATH=str(BACKEND))
    env.pop("TRUST_PROXY_HEADERS", None)
    out = subprocess.run([args.python, "-c", code], cwd=BACKEND, env=env, check=True, capture_output=True, text=True)
    line = json.loads(out.stdout.strip().splitlines()[-1])
    line[line.index("--host") + 1] = "127.0.0.1"
    line[0:1] = [args.python, "-m", "uvicorn"]
    return line


async def wait_ready(client, base: str, timeout: float = 150.0) -> float:
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        try:
            if (await client.get(f"{base}/api/health/ready", timeout=3)).status_code == 200:
                return time.monotonic() - start
        except Exception:
            pass
        await asyncio.sleep(1)
    raise RuntimeError(f"{base} wurde nicht bereit")


# ------------------------------------------------------------------ Daten
SEED = """
import asyncio, json, os, sys, uuid
sys.path.insert(0, '.')
from motor.motor_asyncio import AsyncIOMotorClient
from auth import hash_password
async def main():
    db = AsyncIOMotorClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
    email, pw = sys.argv[1], sys.argv[2]
    await db.users.insert_one({
        'id': str(uuid.uuid4()), 'username': 'lasttest-admin', 'display_name': 'Lasttest', 'email': email,
        'password_hash': hash_password(pw), 'role': 'superadmin', 'is_active': True, 'email_verified': True,
        'privacy_policy_version': '2026-08-26', 'terms_accepted': True})
    tid = str(uuid.uuid4())
    await db.tournaments.insert_one({'id': tid, 'name': 'Lasttest-Turnier', 'status': 'open', 'is_public': True})
    print(json.dumps({'tournament_id': tid}))
asyncio.run(main())
"""

DROP = """
import asyncio, os
from motor.motor_asyncio import AsyncIOMotorClient
async def main():
    client = AsyncIOMotorClient(os.environ['MONGO_URL'])
    name = os.environ['DB_NAME']
    assert name.startswith('tls_lasttest_')
    await client.drop_database(name)
    print('ok')
asyncio.run(main())
"""


def run_py(args, code: str, env: dict, *argv: str) -> str:
    return subprocess.run([args.python, "-c", code, *argv], cwd=BACKEND, env=dict(env, PYTHONPATH=str(BACKEND)),
                          check=True, capture_output=True, text=True).stdout.strip().splitlines()[-1]


# ------------------------------------------------------------------ SSE
class Viewer:
    """Ein Zuschauer: liest den Strom, merkt sich Meldungen mit Empfangszeit."""

    def __init__(self, name: str, url: str, token: str | None = None, last_event_id: str | None = None):
        self.name, self.url, self.token, self.last_event_id = name, url, token, last_event_id
        self.events: list[tuple[float, str, dict]] = []   # (Empfang ms, SSE-id, Daten)
        self.connected = asyncio.Event()
        self.replayed = 0
        self.resets = 0
        self.reconnects = 0
        self.error: str | None = None
        self.task: asyncio.Task | None = None

    def start(self, client) -> None:
        self.task = asyncio.create_task(self._run(client))

    async def _run(self, client) -> None:
        """Wie ein Browser (EventSource): reißt die Verbindung ab, verbindet er sich mit der letzten Nummer neu."""
        while True:
            try:
                await self._once(client)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # Verbindung weg - zählt als Wiederverbindung
                self.error = type(exc).__name__
            if self.error and self.error.startswith("HTTP"):
                return
            self.reconnects += 1
            self.error = None
            if self.events:
                self.last_event_id = self.events[-1][1] or self.last_event_id
            await asyncio.sleep(1.0)

    async def _once(self, client) -> None:
        headers = {"Accept": "text/event-stream"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if self.last_event_id:
            headers["Last-Event-ID"] = self.last_event_id
        async with client.stream("GET", f"{self.url}/api/changes/stream", headers=headers, timeout=None) as resp:
            if resp.status_code != 200:
                self.error = f"HTTP {resp.status_code}"
                return
            name, data, eid = "", "", ""
            async for line in resp.aiter_lines():
                if line.startswith("event:"):
                    name = line[6:].strip()
                elif line.startswith("data:"):
                    data = line[5:].strip()
                elif line.startswith("id:"):
                    eid = line[3:].strip()
                elif line == "":
                    if name == "connected":
                        self.replayed += json.loads(data).get("replayed", 0)
                        self.connected.set()
                    elif name == "reset":
                        self.resets += 1
                    elif name == "change":
                        self.events.append((time.time() * 1000, eid, json.loads(data)))
                    name, data, eid = "", "", ""

    async def stop(self) -> None:
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except BaseException:
                pass

    def count(self, resource: str) -> int:
        return sum(1 for _, _, ev in self.events if ev.get("resource") == resource)


async def login(client, base: str, email: str, password: str) -> str:
    resp = await client.post(f"{base}/api/auth/login", json={"email": email, "password": password}, timeout=30)
    resp.raise_for_status()
    # Web-Anmeldung: das Token kommt als Cookie `access_token` (die App-Anmeldung liefert es im Körper).
    token = resp.cookies.get("access_token")
    client.cookies.clear()  # nur das Token zählt (Bearer), kein Cookie-Glas mit CSRF-Pflicht
    return token or resp.json()["access_token"]


async def write_public(client, base: str, token: str, tournament_id: str, count: int, pause: float = 0.25) -> int:
    """`count` echte Schreibzugriffe auf eine öffentliche Ressource (TV-Schlüssel anlegen) -> je eine Meldung."""
    done = 0
    for i in range(count):
        resp = await client.post(f"{base}/api/tv/keys", json={"tournament_id": tournament_id, "label": f"lt-{i}"},
                                 headers={"Authorization": f"Bearer {token}"}, timeout=30)
        done += resp.status_code < 400
        if resp.status_code >= 400 and not done:
            print(f"  Schreibzugriff abgelehnt: HTTP {resp.status_code} {resp.text[:200]}", flush=True)
        await asyncio.sleep(pause)
    return done


async def settle(viewers: list[Viewer], resource: str, expected: int, timeout: float = 30.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if all(v.count(resource) >= expected for v in viewers):
            return True
        await asyncio.sleep(0.2)
    return False


def latency_ms(viewers: list[Viewer], resource: str) -> list[float]:
    return [max(0.0, at - ev.get("ts", at)) for v in viewers for at, _, ev in v.events if ev.get("resource") == resource]


# ------------------------------------------------------------------ Läufe
async def run_a(args, client, check: Check, report: dict, seed: dict, db_name: str, upload: Path, logdir: Path) -> None:
    print(f"\nLauf A: BACKEND_WORKERS={args.workers}, {args.viewers} Zuschauer", flush=True)
    port = args.port
    proc = Backend(entrypoint_args(args, args.workers, port), port, backend_env(args, db_name, upload, BACKEND_WORKERS=args.workers),
                   logdir / "lauf-a.log")
    viewers: list[Viewer] = []
    try:
        report["a_start_s"] = round(await wait_ready(client, proc.url), 1)
        await asyncio.sleep(args.leader_wait)  # Wahl abwarten
        check.ok(proc.text().count("Started server process") == args.workers, f"A: {args.workers} Prozesse gestartet")
        check.ok(proc.leader_count() == 1, f"A: genau ein Leader (Planer und Discord-Bot) - führende Prozesse: {proc.leader_count()}, verlorene Sperren beim Start: {proc.lost_count()}")
        token = await login(client, proc.url, seed["email"], seed["password"])
        staff_n = args.viewers // 3
        for i in range(args.viewers):
            viewers.append(Viewer(f"v{i}", proc.url, token if i < staff_n else None))
        for v in viewers:
            v.start(client)
        await asyncio.wait_for(asyncio.gather(*(v.connected.wait() for v in viewers)), 60)
        check.ok(all(v.error is None for v in viewers), f"A: alle {args.viewers} Zuschauer verbunden")
        t0 = time.monotonic()
        written = await write_public(client, proc.url, token, seed["tournament_id"], args.events)
        arrived = await settle(viewers, "tv", args.events, args.settle)
        report["a_write_s"] = round(time.monotonic() - t0, 1)
        counts = [v.count("tv") for v in viewers]
        check.ok(written == args.events, f"A: {written}/{args.events} Schreibzugriffe angenommen")
        check.ok(arrived and min(counts) == args.events == max(counts),
                 f"A: jeder Zuschauer bekam jede Meldung (min {min(counts)}, max {max(counts)}, erwartet {args.events})")
        lat = latency_ms(viewers, "tv")
        report["a_latency_ms"] = {"p50": round(percentile(lat, 50)), "p95": round(percentile(lat, 95)),
                                  "p99": round(percentile(lat, 99)), "max": round(max(lat or [0]))}
        report["a_received_total"] = sum(counts)
        report["a_reconnects"] = sum(v.reconnects for v in viewers)
        report["a_replayed_after_reconnect"] = sum(v.replayed for v in viewers)
        check.ok(sum(v.resets for v in viewers) == 0, "A: kein `reset` an irgendeinen Zuschauer")
        # Reihenfolge: Alle Zuschauer sehen dieselben Meldungen in derselben Reihenfolge.
        orders = {tuple(eid for _, eid, ev in v.events if ev.get("resource") == "tv") for v in viewers}
        check.ok(len(orders) == 1, f"A: alle Zuschauer sehen dieselbe Reihenfolge ({len(orders)} verschiedene)")
        # Personal-Strom: Gäste sehen die geschwärzte Meldung, Personal den echten Pfad.
        guest = next(v for v in viewers if v.token is None)
        staff = next(v for v in viewers if v.token)
        check.ok(guest.events[-1][2].get("path") == "/api/tv" and staff.events[-1][2].get("path") == "/api/tv/keys",
                 "A: Gäste bekommen geschwärzte, Personal volle Pfade")
        report["a_workers_log"] = proc.text().count("Started server process")
        report["a_leader_lost_events"] = proc.lost_count()
        check.ok(proc.leader_count() == 1, f"A: am Ende weiterhin genau ein Leader (führende Prozesse: {proc.leader_count()})")
    finally:
        for v in viewers:
            await v.stop()
        proc.stop()


async def run_b(args, client, check: Check, report: dict, seed: dict, db_name: str, upload: Path, logdir: Path) -> None:
    n = args.workers
    print(f"\nLauf B: {n} einzelne Prozesse an einer Datenbank", flush=True)
    procs = [Backend([args.python, "-m", "uvicorn", "server:app", "--host", "127.0.0.1", "--port", str(args.port + 1 + i)],
                     args.port + 1 + i, backend_env(args, db_name, upload), logdir / f"lauf-b{i + 1}.log") for i in range(n)]
    viewers: list[Viewer] = []
    try:
        for p in procs:   # nacheinander bereit werden lassen: die erste migriert, die anderen warten
            await wait_ready(client, p.url)
        await asyncio.sleep(args.leader_wait)
        leaders = [p.leader_count() for p in procs]
        check.ok(sum(leaders) == 1, f"B: genau ein Prozess führt Planer und Discord-Bot (Leader je Prozess: {leaders})")
        # Anmeldung an Prozess 1 ...
        token = await login(client, procs[0].url, seed["email"], seed["password"])
        # ... und gleich am anderen Prozess gültig: Personal-Strom an Prozess N
        status = [(await client.get(f"{p.url}/api/admin/system-status", headers={"Authorization": f"Bearer {token}"},
                                    timeout=30)) for p in procs]
        check.ok(all(r.status_code == 200 for r in status), "B: Anmeldung von Prozess 1 gilt an allen Prozessen")
        flags = [(r.json().get("scheduler") or {}).get("leader", {}).get("leader") for r in status if r.status_code == 200]
        check.ok(flags.count(True) == 1, f"B: system-status meldet genau einen Leader ({flags})")
        report["b_leader_flags"] = flags
        last = procs[-1]
        staff = Viewer("staff-last", last.url, token)
        guest_first = Viewer("guest-first", procs[0].url)
        guest_mid = Viewer("guest-mid", procs[len(procs) // 2].url)
        viewers = [staff, guest_first, guest_mid]
        for v in viewers:
            v.start(client)
        await asyncio.wait_for(asyncio.gather(*(v.connected.wait() for v in viewers)), 30)
        check.ok(await write_public(client, procs[0].url, token, seed["tournament_id"], 5) == 5, "B: 5 Änderungen an Prozess 1")
        ok = await settle(viewers, "tv", 5, 15)
        check.ok(ok, "B: Zuschauer an Prozess 1, mittlerem und letztem Prozess bekommen alle 5 Meldungen")
        check.ok(staff.events and staff.events[-1][2].get("path") == "/api/tv/keys",
                 "B: Personal-Strom (echte Anmeldung) an Prozess N zeigt den vollen Pfad der Änderung von Prozess 1")
        check.ok(guest_first.events and guest_first.events[-1][2].get("path") == "/api/tv",
                 "B: Gast-Strom zeigt nur die geschwärzte Meldung")
        # Last-Event-ID: Zuschauer an Prozess 1 merkt sich die Nummer, verbindet sich neu am letzten Prozess
        seen = [eid for _, eid, ev in guest_first.events if ev.get("resource") == "tv"]
        resume_from = seen[1]            # nach der 2. Meldung abgerissen -> 3 verpasste
        await write_public(client, procs[0].url, token, seed["tournament_id"], 4)
        await settle([guest_first], "tv", 9, 15)
        want = [eid for _, eid, ev in guest_first.events if ev.get("resource") == "tv"][2:]
        resumed = Viewer("resume", last.url, None, last_event_id=resume_from)
        resumed.start(client)
        await asyncio.wait_for(resumed.connected.wait(), 30)
        await asyncio.sleep(1.0)
        got = [eid for _, eid, ev in resumed.events if ev.get("resource") == "tv"]
        viewers.append(resumed)
        check.ok(got == want and len(want) == 7 and resumed.resets == 0,
                 f"B: Last-Event-ID an anderem Prozess spielt genau die {len(want)} verpassten Meldungen nach "
                 f"(bekommen {len(got)}, gleiche Reihenfolge: {got == want}, reset: {resumed.resets})")
        # Unbekannte Nummer -> reset, kein Hängen
        bogus = Viewer("bogus", procs[1].url, None, last_event_id="gibt-es-nicht")
        viewers.append(bogus)
        bogus.start(client)
        await asyncio.wait_for(bogus.connected.wait(), 30)
        await asyncio.sleep(0.5)
        check.ok(bogus.resets == 1, "B: unbekannte Last-Event-ID -> genau ein `reset` (Neuabruf)")
        report["b_workers"] = n
    finally:
        for v in viewers:
            await v.stop()
        for p in procs:
            p.stop()


async def main_async(args) -> int:
    import httpx

    if not any(args.mongo_url.startswith(f"mongodb://{h}") for h in LOCAL_HOSTS):
        print("Abbruch: --mongo-url muss auf diesen Rechner zeigen (kein Test gegen fremde Datenbanken).", file=sys.stderr)
        return 2
    db_name = f"tls_lasttest_{secrets.token_hex(4)}"
    upload = Path(tempfile.mkdtemp(prefix="tls-lasttest-up-"))
    logdir = Path(args.out or tempfile.mkdtemp(prefix="tls-lasttest-"))
    logdir.mkdir(parents=True, exist_ok=True)
    env = backend_env(args, db_name, upload)
    seed = {"email": f"lasttest-{secrets.token_hex(3)}@example.com", "password": "Lt-" + secrets.token_urlsafe(18)}
    seed.update(json.loads(run_py(args, SEED, env, seed["email"], seed["password"])))
    check, report = Check(), {"workers": args.workers, "viewers": args.viewers, "events": args.events}
    limits = httpx.Limits(max_connections=args.viewers + 50, max_keepalive_connections=20)
    try:
        async with httpx.AsyncClient(limits=limits, timeout=30) as client:
            await run_a(args, client, check, report, seed, db_name, upload, logdir)
            await run_b(args, client, check, report, seed, db_name, upload, logdir)
    finally:
        try:
            run_py(args, DROP, env)
        except Exception as exc:
            print(f"Datenbank {db_name} nicht gelöscht: {exc}", file=sys.stderr)
        shutil.rmtree(upload, ignore_errors=True)
    report["checks"] = [{"ok": ok, "text": text} for ok, text in check.rows]
    report["green"] = check.green
    (logdir / "bericht.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n" + json.dumps({k: v for k, v in report.items() if k != "checks"}, ensure_ascii=False), flush=True)
    print(f"Bericht und Protokolle: {logdir}")
    return 0 if check.green else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--python", default=sys.executable, help="Python mit den Backend-Abhängigkeiten")
    ap.add_argument("--mongo-url", default="mongodb://127.0.0.1:27017")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--viewers", type=int, default=150)
    ap.add_argument("--events", type=int, default=60, help="Änderungen in Lauf A")
    ap.add_argument("--port", type=int, default=18700, help="erster Port (Lauf A; Lauf B: folgende)")
    ap.add_argument("--leader-wait", type=float, default=15.0, help="Sekunden bis die Leader-Wahl sicher durch ist")
    ap.add_argument("--settle", type=float, default=120.0, help="Sekunden, die Zuschauer für alle Meldungen Zeit haben")
    ap.add_argument("--out", help="Ordner für Bericht und Protokolle")
    return asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
