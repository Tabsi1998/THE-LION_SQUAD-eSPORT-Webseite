"""Hilfsprozess für ``test_mongo_processes_integration.py`` (#1012): läuft als eigener Prozess gegen die Wegwerf-Datenbank.

Aufruf: ``python mongo_process_worker.py <Modus> <Mongo-Adresse> <Datenbank>``. Die Adresse prüft der Aufrufer
(``flow_mongo.check_url``); hier wird nur gearbeitet. Ergebnis: eine JSON-Zeile auf stdout."""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, BACKEND)
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("MONGO_URL", "mongodb://127.0.0.1:27017")
os.environ.setdefault("DB_NAME", "tls_ci")
os.environ.setdefault("DISABLE_SCHEDULER", "true")

LEASE = 1.5
RENEW = 0.4


async def main(mode: str, url: str, name: str) -> dict:
    from motor.motor_asyncio import AsyncIOMotorClient

    from services import migrations

    client = AsyncIOMotorClient(url, directConnection=True, serverSelectionTimeoutMS=5000)
    db = client[name]
    migrations.lease_seconds = lambda: LEASE
    migrations.renew_seconds = lambda: RENEW
    migrations.wait_seconds = lambda: 20.0
    migrations.WAIT_POLL_SECONDS = 0.05
    try:
        if mode == "migrate":
            async def work(database):
                await database.marks.insert_one({"pid": os.getpid(), "at": time.time()})
                await asyncio.sleep(0.6)
                return "ok"
            migrations.MIGRATIONS = ((1, "ein_lauf", work),)
            applied = await migrations.ensure_migrations(db)
            return {"applied": len(applied)}
        if mode == "hold":
            # Sperre holen und festhalten, bis der Aufrufer den Prozess hart beendet (SIGKILL).
            lease = await migrations._acquire_lease(db)
            print(json.dumps({"held": lease is not None}), flush=True)
            await asyncio.sleep(60)
            return {}
        if mode == "recovery":
            from routes.auth_routes import _verify_mfa_code
            user = await db.users.find_one({"id": "u1"})
            return {"ok": [await _verify_mfa_code(db, user, sys.argv[4])]}
        raise SystemExit(f"unbekannter Modus {mode}")
    finally:
        client.close()


if __name__ == "__main__":
    print(json.dumps(asyncio.run(main(sys.argv[1], sys.argv[2], sys.argv[3]))))
