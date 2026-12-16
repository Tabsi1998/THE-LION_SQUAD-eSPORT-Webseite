"""Echte Prozesse gegen echtes MongoDB (#1012): Sperre, Prozessende und einmal einlösbare Codes.

Die Abläufe in ``*_flow.py`` laufen als Aufgaben in einem Prozess. Hier sind es eigene Betriebssystem-Prozesse mit eigener
Verbindung - so wie mehrere Worker oder zwei Container beim Start. Gebraucht wird ``FLOW_MONGO_URL`` (siehe
``flow_mongo.py``: nur lokal, nur Datenbanken mit dem Präfix ``flowtest_``); ohne sie werden die Tests übersprungen. Nie gegen
die Produktion."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

import flow_mongo

URL = flow_mongo.configured_url()
pytestmark = pytest.mark.skipif(not URL, reason="FLOW_MONGO_URL fehlt - kein echtes MongoDB")
WORKER = str(Path(__file__).with_name("mongo_process_worker.py"))


@pytest.fixture
def db_name():
    name = flow_mongo.check_db_name(f"{flow_mongo.DB_PREFIX}proc_{uuid.uuid4().hex[:8]}")
    yield name
    from pymongo import MongoClient
    sync = MongoClient(URL, directConnection=True, serverSelectionTimeoutMS=5000)
    sync.drop_database(flow_mongo.check_db_name(name))
    sync.close()


def _sync(db_name):
    from pymongo import MongoClient
    return MongoClient(URL, directConnection=True, serverSelectionTimeoutMS=5000)[db_name]


def _spawn(mode, db_name, *extra):
    return subprocess.Popen(
        [sys.executable, WORKER, mode, URL, db_name, *extra],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )


def _result(proc, timeout=60):
    out, err = proc.communicate(timeout=timeout)
    assert proc.returncode == 0, err[-2000:]
    return json.loads(out.strip().splitlines()[-1])


def test_six_processes_start_together_and_exactly_one_migrates(db_name):
    procs = [_spawn("migrate", db_name) for _ in range(6)]
    results = [_result(p) for p in procs]
    db = _sync(db_name)
    assert db.marks.count_documents({}) == 1, "die Migration lief genau einmal"
    assert sorted(r["applied"] for r in results) == [0, 0, 0, 0, 0, 1]
    assert db.schema_migrations.count_documents({"version": 1}) == 1
    assert "owner" not in db.schema_migration_lock.find_one({"_id": "global"})


def test_killed_holder_loses_the_lease_and_the_next_start_migrates(db_name):
    holder = _spawn("hold", db_name)
    assert json.loads(holder.stdout.readline())["held"] is True
    # Läuft die Sperre noch, kommt kein zweiter Start hinein ...
    db = _sync(db_name)
    assert db.schema_migration_lock.find_one({"_id": "global"})["locked_until"] is not None
    holder.send_signal(signal.SIGKILL)  # ... und stirbt der Halter hart, wird sie nie verlängert.
    holder.wait(timeout=10)
    started = time.monotonic()
    result = _result(_spawn("migrate", db_name))
    assert result["applied"] == 1
    assert db.marks.count_documents({}) == 1
    assert time.monotonic() - started < 15, "der Neustart wartete höchstens bis zum Ablauf der Sperre"


def test_the_same_recovery_code_in_eight_processes_counts_once(db_name):
    from auth import hash_token
    db = _sync(db_name)
    codes = ["AAAA1111", "BBBB2222", "CCCC3333"]
    db.users.insert_one({"id": "u1", "mfa_recovery_code_hashes": [hash_token(c) for c in codes]})
    procs = [_spawn("recovery", db_name, "AAAA-1111") for _ in range(8)]
    wins = [_result(p)["ok"][0] for p in procs]
    assert wins.count(True) == 1, "genau eine Anmeldung bekommt den Code"
    left = db.users.find_one({"id": "u1"})["mfa_recovery_code_hashes"]
    assert left == [hash_token("BBBB2222"), hash_token("CCCC3333")]
