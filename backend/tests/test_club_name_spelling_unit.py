"""Wächter für den Vereinsnamen (#2773): überall exakt „THE LION SQUAD - eSPORTS“.

Regel 1 - in Backend, Web und App (ohne Tests) steht der Name mit Zusatz nur genau so. Das prüft
``scripts/check-club-name.py`` bei jeder Änderung (CI-Job „Bereiche und Geheimnis-Scan“, lokal ``repository``);
hier nur der Selbsttest des Skripts.
Regel 2 - im Backend ist „THE LION SQUAD“ nie die Vorgabe für den Vereinsnamen: dafür gibt es
``services.club_name.CLUB_NAME``. Erlaubte Ausnahmen (z. B. ein Teamname) tragen ``# vereinsname: ok``.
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
    ])
    assert check.wrong_spellings(text) == [(2, "THE LION SQUAD eSports"), (3, "THE LION SQUAD – eSports"),
                                           (4, "THE LION SQUAD - ESPORTS"), (5, "THE LION SQUAD e-Sport")]


def test_the_spelling_check_skips_tests_and_sees_web_and_app(tmp_path):
    for rel in ["backend/a.py", "backend/tests/test_a.py", "frontend/src/A.jsx", "frontend/src/A.test.jsx",
                "frontend/src/e2e/x.js", "mobile/src/B.tsx", "mobile/app.json", "frontend/node_modules/x.js"]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("", encoding="utf-8")
    seen = sorted(path.relative_to(tmp_path).as_posix() for path in check.files(tmp_path))
    assert seen == ["backend/a.py", "frontend/src/A.jsx", "mobile/app.json", "mobile/src/B.tsx"]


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
