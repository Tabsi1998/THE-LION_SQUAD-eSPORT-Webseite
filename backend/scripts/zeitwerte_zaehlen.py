#!/usr/bin/env python3
"""Gespeicherte Zeitwerte zählen (#1568): Wie viele Altwerte ohne Zone liegen noch in der Datenbank?

Liest nur - kein Schreibzugriff, keine Migration, kein Index. Je Sammlung und Feld zählt das Werkzeug, in welcher Form
die Werte vorliegen (mit Zone, Text ohne Zone, reiner Tag, BSON-Datum, leer, unlesbar). Die Tabelle geht auf stderr,
der JSON-Bericht auf stdout. Beispiele nennen nur Dokument-``id``s, nie Namen oder Titel. Feldliste und Regeln:
``services/zeitwerte_zaehlen.py``.

Am Server, im Backend-Container:
    docker compose exec backend python scripts/zeitwerte_zaehlen.py
    docker compose exec -T backend python scripts/zeitwerte_zaehlen.py > /tmp/zeitwerte-bericht.json

Umgebung: dieselben MONGO_URL und DB_NAME wie das Backend.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from services import zeitwerte_zaehlen  # noqa: E402


def parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Gespeicherte Zeitwerte nach Form zählen (#1568). Liest nur: Tabelle auf stderr, JSON auf stdout.")
    return parser.parse_args(argv)


def _connect():
    import os

    from dotenv import load_dotenv
    from motor.motor_asyncio import AsyncIOMotorClient

    load_dotenv(BACKEND / ".env")
    return AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


async def main(argv: list[str] | None = None, *, db=None, out=None, err=None) -> int:
    parse(sys.argv[1:] if argv is None else argv)
    out, err = out or sys.stdout, err or sys.stderr
    db = db if db is not None else _connect()
    report = await zeitwerte_zaehlen.count(db)
    err.write(zeitwerte_zaehlen.render_table(report))
    out.write(zeitwerte_zaehlen.report_json(report) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
