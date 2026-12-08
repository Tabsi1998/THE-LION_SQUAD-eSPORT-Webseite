"""Wächter für den Vereinsnamen (#2773): überall exakt „THE LION SQUAD - eSPORTS“.

Regel 1 - in Backend, Web und App (ohne Tests) steht der Name mit Zusatz nur genau so: normaler Bindestrich,
„eSPORTS“ mit kleinem „e“. „THE LION SQUAD eSports“, „– eSports“ oder „ESPORTS“ fallen auf.
Regel 2 - im Backend ist „THE LION SQUAD“ nie die Vorgabe für den Vereinsnamen: dafür gibt es
``services.club_name.CLUB_NAME``. Erlaubte Ausnahmen (z. B. ein Teamname) tragen ``# vereinsname: ok``.
Regel 3 - kein ``.upper()`` auf den Vereinsnamen (aus „eSPORTS“ würde „ESPORTS“).
Regel 4 - Teilen-Bilder werden nie im Event-Loop gezeichnet: Routen nehmen ``draw_in_thread``, nie ``get_or_draw``.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from services.club_name import CLUB_NAME, club_name

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
SOURCES = [
    (BACKEND, ("*.py",)),
    (ROOT / "frontend" / "src", ("*.js", "*.jsx", "*.ts", "*.tsx")),
    (ROOT / "mobile" / "src", ("*.ts", "*.tsx")),
]
SINGLE_FILES = [ROOT / "frontend" / "index.html", ROOT / "mobile" / "App.tsx", ROOT / "mobile" / "app.json"]
TEST_FILE = re.compile(r"(^|/)(tests?|__tests__|e2e)/|\.test\.[jt]sx?$|\.spec\.[jt]sx?$")
# Der Name mit irgendeinem Zusatz „eSports“ - Groß-/Kleinschreibung und Trennzeichen egal.
WITH_SUFFIX = re.compile(r"THE LION SQUAD[\s\-–—·]*e-?sports?\b", re.IGNORECASE)
OK_MARK = "vereinsname: ok"


def _files():
    for base, patterns in SOURCES:
        for pattern in patterns:
            for path in base.rglob(pattern):
                rel = path.relative_to(ROOT).as_posix()
                if "node_modules" in rel or TEST_FILE.search(rel):
                    continue
                yield path
    yield from (path for path in SINGLE_FILES if path.exists())


def test_the_constant_is_the_exact_club_name():
    assert CLUB_NAME == "THE LION SQUAD - eSPORTS"
    assert club_name(None) == CLUB_NAME and club_name({"club_name": "  "}) == CLUB_NAME
    assert club_name({"club_name": "Anderer Verein"}) == "Anderer Verein"


def test_the_club_name_with_suffix_is_always_written_exactly():
    wrong = []
    for path in _files():
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if OK_MARK in line:
                continue
            for match in WITH_SUFFIX.finditer(line):
                if match.group(0) != CLUB_NAME:
                    wrong.append(f"{path.relative_to(ROOT).as_posix()}:{number}: {match.group(0)!r}")
    assert not wrong, "Vereinsname falsch geschrieben - richtig ist „THE LION SQUAD - eSPORTS“:\n" + "\n".join(wrong)


def _backend_python():
    for path in BACKEND.rglob("*.py"):
        rel = path.relative_to(ROOT).as_posix()
        if not TEST_FILE.search(rel):
            yield path, rel


def test_the_backend_never_falls_back_to_the_short_name():
    short = []
    for path, rel in _backend_python():
        source = path.read_text(encoding="utf-8")
        lines = source.splitlines()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Constant) and node.value == "THE LION SQUAD" and OK_MARK not in lines[node.lineno - 1]:
                short.append(f"{rel}:{node.lineno}")
    assert not short, "Kurzform als Vereinsname - services.club_name.CLUB_NAME nehmen:\n" + "\n".join(short)


def test_the_club_name_is_never_uppercased():
    pattern = re.compile(r"(club_name\W[^\n]{0,60}|CLUB_NAME\W{0,3})\)\s*\.upper\(\)")
    upper = [f"{rel}:{source[:m.start()].count(chr(10)) + 1}"
             for path, rel in _backend_python()
             for source in [path.read_text(encoding="utf-8")]
             for m in pattern.finditer(source)]
    assert not upper, "Vereinsname mit upper() - aus „eSPORTS“ würde „ESPORTS“:\n" + "\n".join(upper)


def test_share_image_routes_draw_off_the_event_loop():
    blocking = [path.relative_to(ROOT).as_posix() for path in (BACKEND / "routes").rglob("*.py")
                if "share_images.get_or_draw" in path.read_text(encoding="utf-8")]
    assert not blocking, "Teilen-Bild im Event-Loop gezeichnet - draw_in_thread nehmen:\n" + "\n".join(blocking)
