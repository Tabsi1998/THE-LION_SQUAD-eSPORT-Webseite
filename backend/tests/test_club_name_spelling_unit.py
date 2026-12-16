"""Wächter für den Vereinsnamen (#2773): überall exakt „THE LION SQUAD - eSPORTS“.

Regel 1 - in Backend, Web und App (ohne Tests) steht der Name mit Zusatz nur genau so. Das prüft
``scripts/check-club-name.py`` bei jeder Änderung (CI-Job „Bereiche und Geheimnis-Scan“, lokal ``repository``);
hier nur der Selbsttest des Skripts. In Web und App findet das Skript auch die bloße Kurzform (Teil 3).
Regel 2 - im Backend ist „THE LION SQUAD“ nie die Vorgabe für den Vereinsnamen: dafür gibt es
``services.club_name.CLUB_NAME``. Auch in Texten (Mails, SEO, Kalender, Grüße) steht nie die bloße Kurzform
(Teil 2). Erlaubte Ausnahmen (z. B. ein Teamname oder eine feste Kennung) tragen ``# vereinsname: ok``; Docstrings
zählen nicht.
Regel 3 - kein ``.upper()`` auf den Vereinsnamen (aus „eSPORTS“ würde „ESPORTS“).
Regel 4 - Teilen-Bilder werden nie im Event-Loop gezeichnet: Routen nehmen ``draw_in_thread``, nie ``get_or_draw``.
"""
from __future__ import annotations

import ast
import importlib.util
import re
from pathlib import Path

from services.club_name import CLUB_NAME, club_name

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
TEST_FILE = re.compile(r"(^|/)(tests?|__tests__|e2e)/|\.test\.[jt]sx?$|\.spec\.[jt]sx?$")
OK_MARK = "vereinsname: ok"

_spec = importlib.util.spec_from_file_location("check_club_name", ROOT / "scripts" / "check-club-name.py")
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)


def test_the_constant_is_the_exact_club_name():
    assert CLUB_NAME == "THE LION SQUAD - eSPORTS"
    assert club_name(None) == CLUB_NAME and club_name({"club_name": "  "}) == CLUB_NAME
    assert club_name({"club_name": "Anderer Verein"}) == "Anderer Verein"


def test_the_spelling_check_knows_the_same_name_as_the_backend():
    assert check.CLUB_NAME == CLUB_NAME


def test_the_spelling_check_finds_every_wrong_variant():
    text = "\n".join([
        f"title = '{CLUB_NAME}'",
        "a = 'THE LION SQUAD eSports'",
        "b = 'THE LION SQUAD – eSports'",
        "c = 'THE LION SQUAD - ESPORTS'",
        "d = 'THE LION SQUAD e-Sport'",
        "e = 'THE LION SQUAD eSports'  # vereinsname: ok",
        "f = 'THE LION SQUAD'",
        f"g = '{CLUB_NAME} - eSPORTS'",
        f"h = '{CLUB_NAME} eSports-Turniere'",
        f"i = '{CLUB_NAME}: eSports-Turniere'",
    ])
    assert check.wrong_spellings(text) == [(2, "THE LION SQUAD eSports"), (3, "THE LION SQUAD – eSports"),
                                           (4, "THE LION SQUAD - ESPORTS"), (5, "THE LION SQUAD e-Sport"),
                                           (8, "THE LION SQUAD - eSPORTS - eSPORTS"),
                                           (9, "THE LION SQUAD - eSPORTS eSports")]


def test_the_spelling_check_skips_tests_and_sees_web_and_app(tmp_path):
    for rel in ["backend/a.py", "backend/tests/test_a.py", "frontend/src/A.jsx", "frontend/src/A.test.jsx",
                "frontend/src/e2e/x.js", "mobile/src/B.tsx", "mobile/app.json", "frontend/node_modules/x.js",
                "frontend/public/service-worker.js"]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("", encoding="utf-8")
    seen = sorted(path.relative_to(tmp_path).as_posix() for path in check.files(tmp_path))
    assert seen == ["backend/a.py", "frontend/public/service-worker.js", "frontend/src/A.jsx", "mobile/app.json",
                    "mobile/src/B.tsx"]


def test_the_spelling_check_finds_the_short_name_in_web_and_app_code():
    text = "\n".join([
        f'const a = "{CLUB_NAME}";',
        'const b = "Willkommen bei THE LION SQUAD.";',
        '<span>THE LION SQUAD</span>',
        '// Kommentar über THE LION SQUAD',
        ' * Doku-Kommentar mit THE LION SQUAD',
        '{/* JSX-Kommentar: THE LION SQUAD */}',
        'const team = "THE LION SQUAD"; // vereinsname: ok – Teamname',
        'kicker="THE LION SQUAD · LIVE"',
    ])
    assert check.short_names(text) == [2, 3, 8]


def _backend_python():
    for path in BACKEND.rglob("*.py"):
        rel = path.relative_to(ROOT).as_posix()
        if not TEST_FILE.search(rel):
            yield path, rel


SHORT_NAME = re.compile(r"THE LION SQUAD(?! - eSPORTS)")


def _docstrings(tree: ast.AST) -> set[int]:
    nodes = [tree, *(node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))]
    return {id(node.body[0].value) for node in nodes
            if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}


def short_names(source: str) -> list[int]:
    """Zeilen, in denen ein Text die bloße Kurzform „THE LION SQUAD“ trägt - ohne Docstrings und ohne ``vereinsname: ok``."""
    lines = source.splitlines()
    tree = ast.parse(source)
    docstrings = _docstrings(tree)
    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str)) or id(node) in docstrings:
            continue
        if SHORT_NAME.search(node.value) and not any(OK_MARK in line for line in lines[node.lineno - 1:node.end_lineno]):
            found.append(node.lineno)
    return found


def test_the_short_name_check_finds_texts_and_skips_docstrings_and_marked_lines():
    source = '\n'.join([
        '"""Modul über THE LION SQUAD."""',
        f'a = "{CLUB_NAME} ist ein Verein"',
        'b = "Willkommen bei THE LION SQUAD"',
        'c = f"THE LION SQUAD – {1}"',
        'd = "THE LION SQUAD"  # vereinsname: ok',
        'def f():',
        '    """Docstring mit THE LION SQUAD."""',
        '    return "Grüße von THE LION SQUAD - ESPORTS"',
    ])
    assert short_names(source) == [3, 4, 8]


def test_the_backend_never_uses_the_short_name():
    short = [f"{rel}:{number}" for path, rel in _backend_python() for number in short_names(path.read_text(encoding="utf-8"))]
    assert not short, f"Kurzform „THE LION SQUAD“ - „{CLUB_NAME}“ oder services.club_name.CLUB_NAME nehmen:\n" + "\n".join(short)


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
