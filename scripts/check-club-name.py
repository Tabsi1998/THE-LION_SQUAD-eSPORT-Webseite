#!/usr/bin/env python3
"""Vereinsname überall exakt (#2773): mit Zusatz steht er in Backend, Web und App (ohne Tests) nur als
„THE LION SQUAD - eSPORTS“ – normaler Bindestrich, „eSPORTS“ mit kleinem „e“. „THE LION SQUAD eSports“,
„– eSports“, „ESPORTS“ oder ein doppelter Zusatz („THE LION SQUAD - eSPORTS - eSPORTS“) fallen auf. Erlaubte Ausnahmen tragen in der Zeile ``vereinsname: ok``.

Läuft in der CI bei jeder Änderung (Job „Bereiche und Geheimnis-Scan“) und lokal in der Gruppe ``repository`` –
so prüft auch ein PR, der nur ``frontend/src`` oder ``mobile/src`` ändert, die Schreibweise, ohne die
Backend-Tests zu starten. Nur Python ohne Pakete, läuft in Sekunden.

    python scripts/check-club-name.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLUB_NAME = "THE LION SQUAD - eSPORTS"  # wie services.club_name.CLUB_NAME, der Backend-Test hält beide gleich
SOURCES = [
    ("backend", ("*.py",)),
    ("frontend/src", ("*.js", "*.jsx", "*.ts", "*.tsx")),
    ("mobile/src", ("*.ts", "*.tsx")),
]
SINGLE_FILES = ["frontend/index.html", "mobile/App.tsx", "mobile/app.json"]
TEST_FILE = re.compile(r"(^|/)(tests?|__tests__|e2e)/|\.test\.[jt]sx?$|\.spec\.[jt]sx?$")
# Der Name mit einem oder mehreren Zusätzen „eSports“ - Groß-/Kleinschreibung und Trennzeichen egal. Ein doppelter
# Zusatz (etwa nach einem Ersetzen über schon richtige Stellen) ist so ebenfalls nicht exakt.
WITH_SUFFIX = re.compile(r"THE LION SQUAD(?:[\s\-–—·]*e-?sports?\b)+", re.IGNORECASE)
OK_MARK = "vereinsname: ok"


def files(root: Path = ROOT):
    for folder, patterns in SOURCES:
        for pattern in patterns:
            for path in sorted((root / folder).rglob(pattern)):
                rel = path.relative_to(root).as_posix()
                if "node_modules" in rel or TEST_FILE.search(rel):
                    continue
                yield path
    yield from (root / rel for rel in SINGLE_FILES if (root / rel).is_file())


def wrong_spellings(text: str) -> list[tuple[int, str]]:
    """(Zeile, Fundstelle) für jeden Vereinsnamen mit Zusatz, der nicht exakt geschrieben ist."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        if OK_MARK in line:
            continue
        found += [(number, m.group(0)) for m in WITH_SUFFIX.finditer(line) if m.group(0) != CLUB_NAME]
    return found


def main() -> int:
    wrong = [f"{path.relative_to(ROOT).as_posix()}:{number}: {match!r}"
             for path in files()
             for number, match in wrong_spellings(path.read_text(encoding="utf-8"))]
    if wrong:
        print(f"Vereinsname falsch geschrieben - richtig ist „{CLUB_NAME}“:", *wrong, sep="\n", file=sys.stderr)
        return 1
    print(f"Vereinsname überall exakt „{CLUB_NAME}“")
    return 0


if __name__ == "__main__":
    sys.exit(main())
