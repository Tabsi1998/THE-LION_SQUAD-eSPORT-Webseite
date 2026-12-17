"""Ein Wort je Sache auch am Server (#2477, Folge #1238).

Meldungen, Mails und Seitentexte des Servers nehmen dieselben Wörter wie Website und App: „Konto“ statt „Account“,
„anmelden“ statt „einloggen“. Die Liste steht in ``docs/words.json``. Geprüft werden alle Texte im Code (String-Konstanten
und f-Strings); Kommentare und Docstrings zählen nicht, sie sieht niemand.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
WORDS = json.loads((BACKEND.parent / "docs" / "words.json").read_text(encoding="utf-8"))
AVOID: dict[str, str] = WORDS["avoid"]
PATTERN = re.compile(r"\b(" + "|".join(re.escape(word) for word in AVOID) + r")\b")

SKIP_DIRS = {"tests", "__pycache__", "venv", ".venv"}

# Begründete Ausnahmen - je Datei ein Grund.
EXEMPT_FILES = {
    # Rechtstexte sind versioniert; eine neue Fassung braucht eine eigene Entscheidung und ggf. neue Zustimmung.
    "services/site_texts.py",
    # Erfolge liegen nach der Migration in der Datenbank und sind in der Verwaltung pflegbar; der Katalog ist nur der Ausgangsstand.
    "achievement_catalog/legacy.py",
    # Suchwörter: „login“ und „einloggen“ sollen die Anmeldeseite finden.
    "services/site_pages.py",
    # Fremde Produktnamen und Begriffe („Facebook Login“, „Login Kit“, Twitch- und GitHub-Login = Benutzername dort).
    "services/platform_links.py",
    # SMTP-Anmeldung in der Verwaltung, der Fachbegriff der Mailserver.
    "services/mail_queue.py",
    # Adresse einer fremden Schnittstelle („Core/Login“).
    "services/amp_client.py",
    # Englische Hilfe eines Kommandozeilen-Werkzeugs für den Betrieb.
    "login_diagnostics.py",
}


def _source_files() -> list[Path]:
    files = []
    for path in BACKEND.rglob("*.py"):
        relative = path.relative_to(BACKEND)
        if SKIP_DIRS.intersection(relative.parts[:-1]):
            continue
        files.append(path)
    return sorted(files)


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
                ids.add(id(body[0].value))
    return ids


def findings_in(source: str, name: str) -> list[str]:
    tree = ast.parse(source)
    docstrings = _docstring_nodes(tree)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            for match in PATTERN.finditer(node.value):
                found.append(f"{name}:{node.lineno} „{match.group(0)}“ -> {AVOID[match.group(0)]}")
    return found


def test_die_liste_kennt_die_vereinbarten_woerter():
    assert WORDS["words"]["account"] == "Konto"
    assert WORDS["words"]["signIn"] == "Anmelden"
    assert AVOID["Account"] == "Konto"
    assert AVOID["einloggen"] == "anmelden"


def test_der_waechter_findet_texte_aber_keine_kommentare_und_docstrings():
    source = '"""Account im Docstring."""\n# Login im Kommentar\nDETAIL = "Account gesperrt"\nMAIL = f"Bitte {1} einloggen"\n'
    assert findings_in(source, "probe.py") == [
        "probe.py:3 „Account“ -> Konto",
        "probe.py:4 „einloggen“ -> anmelden",
    ]


def test_meldungen_und_mails_nehmen_das_wort_aus_der_liste():
    findings = []
    for path in _source_files():
        relative = path.relative_to(BACKEND).as_posix()
        if relative in EXEMPT_FILES:
            continue
        findings.extend(findings_in(path.read_text(encoding="utf-8"), relative))
    assert findings == []


def test_ausnahmen_gibt_es_noch():
    missing = [name for name in EXEMPT_FILES if not (BACKEND / name).is_file()]
    assert missing == []
