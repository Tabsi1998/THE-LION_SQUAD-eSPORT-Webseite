#!/usr/bin/env python3
"""Vereinsname überall exakt (#2773): mit Zusatz steht er in Backend, Web und App (ohne Tests) nur als
„THE LION SQUAD - eSPORTS“ – normaler Bindestrich, „eSPORTS“ mit kleinem „e“. „THE LION SQUAD eSports“,
„– eSports“, „ESPORTS“ oder ein doppelter Zusatz („THE LION SQUAD - eSPORTS - eSPORTS“) fallen auf. In Web und App fällt
auch die bloße Kurzform „THE LION SQUAD“ auf (Teil 3); reine Kommentarzeilen zählen nicht. Im Backend prüft das
``backend/tests/test_club_name_spelling_unit.py`` über den Syntaxbaum, dort zählen Docstrings nicht. Erlaubte Ausnahmen
(etwa ein Teamname oder eine feste Kennung) tragen in der Zeile ``vereinsname: ok``.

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
SINGLE_FILES = ["frontend/index.html", "frontend/public/service-worker.js", "mobile/App.tsx", "mobile/app.json"]
TEST_FILE = re.compile(r"(^|/)(tests?|__tests__|e2e)/|\.test\.[jt]sx?$|\.spec\.[jt]sx?$")
# Der Name mit einem oder mehreren Zusätzen „eSports“ - Groß-/Kleinschreibung und Trennzeichen egal. Ein doppelter
# Zusatz (etwa nach einem Ersetzen über schon richtige Stellen) ist so ebenfalls nicht exakt.
WITH_SUFFIX = re.compile(r"THE LION SQUAD(?:[\s\-–—·]*e-?sports?\b)+", re.IGNORECASE)
OK_MARK = "vereinsname: ok"
# Die bloße Kurzform (Teil 3): in Web und App nie, im Backend prüft das der Test über den Syntaxbaum.
SHORT_NAME = re.compile(r"THE LION SQUAD(?! - eSPORTS)")
COMMENT_LINE = re.compile(r"^\s*(//|/\*|\*|\{/\*|<!--)")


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


def short_names(text: str) -> list[int]:
    """Zeilen mit der bloßen Kurzform „THE LION SQUAD“ - ohne reine Kommentarzeilen und ohne ``vereinsname: ok``."""
    return [number for number, line in enumerate(text.splitlines(), 1)
            if OK_MARK not in line and not COMMENT_LINE.match(line) and SHORT_NAME.search(line)]


def main() -> int:
    wrong = []
    for path in files():
        rel, text = path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8")
        wrong += [f"{rel}:{number}: {match!r}" for number, match in wrong_spellings(text)]
        if not rel.startswith("backend/"):
            wrong += [f"{rel}:{number}: Kurzform" for number in short_names(text)]
    if wrong:
        print(f"Vereinsname falsch geschrieben - richtig ist „{CLUB_NAME}“:", *wrong, sep="\n", file=sys.stderr)
        return 1
    print(f"Vereinsname überall exakt „{CLUB_NAME}“")
    return 0


if __name__ == "__main__":
    sys.exit(main())
