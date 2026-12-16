#!/usr/bin/env python3
"""Muster, für die GitHubs Code-Scanning (CodeQL) einen Pull Request rot färbt - schon vor dem Push finden (#1408).

Regel 1 - Aufruf mit Wirkung in einem assert (CodeQL „py/side-effect-in-assert“, Stufe Fehler), im ganzen
Backend, Tests eingeschlossen. Python lässt assert weg, sobald es mit -O läuft; der Aufruf fiele dann mit weg.
Es zählen die Namen, die CodeQL als Wirkung liest (delete, open, write, append, pop, remove, discard, close,
print, exit, subprocess.call/check_call/check_output, yield), dazu Schreibzugriffe auf die Datenbank. Anfragen
wie post, put, patch oder get liest CodeQL nicht als Wirkung - so geprüfte Tests bleiben erlaubt.

Regel 2 - unbenutzte Importe und Variablen (flake8 F401/F841), nur in Python-Dateien, die gegenüber origin/main
geändert oder neu sind, und nur, was dort neu dazukommt: was eine Datei schon vorher hatte, hält niemanden auf.
Ohne flake8 oder ohne origin/main (flacher Checkout) wird Regel 2 übersprungen.

Regel 3 - Shop-Routen (#1704): jede Route mit „shop“ als Pfadteil liegt unter /api/admin/shop und hängt an
require_area("finance"). Öffentlich ist nur, was in PUBLIC_SHOP_ROUTES mit Begründung steht - bisher allein die
Druckdateien für Printful (#1708). Käufer-Routen (#1714) stehen einzeln in BUYER_SHOP_ROUTES unter /api/shop/ und
hängen an der Anmeldung (get_current_user) und am Shop-Zugang (shop_access.require_shop_viewer). Die Shop-Seiten
(#1712, Liste und Produkt) stehen einzeln in CATALOG_SHOP_ROUTES und hängen nur am Shop-Zugang - Gäste bei „Öffentlich“.

    python scripts/check-code-patterns.py [--python PFAD-ZU-PYTHON-MIT-FLAKE8] [--base origin/main]
"""
from __future__ import annotations

import argparse
import ast
import collections
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
IGNORED = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache"}
# Was CodeQL in einem assert als Wirkung liest (py/side-effect-in-assert) ...
CODEQL_EFFECTS = {"print", "write", "append", "pop", "remove", "discard", "delete", "close", "open", "exit"}
# ... und Schreibzugriffe auf die Datenbank, die ebenso mit dem assert wegfielen.
DATABASE_WRITES = {"insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one",
                   "delete_many", "save"}
EFFECTS = CODEQL_EFFECTS | DATABASE_WRITES
SUBPROCESS_CALLS = {"call", "check_call", "check_output"}
LINT_RULES = {"F401": "Import wird nicht benutzt - den Import entfernen",
              "F841": "Variable wird gesetzt, aber nie benutzt - die Zuweisung entfernen oder den Wert benutzen"}
Lint = tuple[str, int, str, str]  # Datei, Zeile, Regel, Text


class Finding(NamedTuple):
    path: str
    line: int
    name: str


def effect_of(node: ast.AST) -> str | None:
    """Der Name, unter dem ein Ausdruck als Wirkung zählt - sonst None."""
    if isinstance(node, (ast.Yield, ast.YieldFrom)):
        return "yield"
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    if isinstance(func, ast.Attribute):
        if isinstance(func.value, ast.Name) and func.value.id == "subprocess" and func.attr in SUBPROCESS_CALLS:
            return f"subprocess.{func.attr}"
        return func.attr if func.attr in EFFECTS else None
    if isinstance(func, ast.Name) and func.id in EFFECTS:
        return func.id
    return None


def first_effect(node: ast.Assert) -> str | None:
    """Die erste Wirkung irgendwo im assert - in der Bedingung wie in der Meldung."""
    for inner in ast.walk(node):
        effect = effect_of(inner)
        if effect:
            return effect
    return None


def python_files(root: Path, folder: str = "backend"):
    for path in sorted((root / folder).rglob("*.py")):
        if not IGNORED.intersection(path.relative_to(root).parts):
            yield path


def side_effect_asserts(root: Path = ROOT) -> list[Finding]:
    """Regel 1: jedes assert im Backend, das einen Aufruf mit Wirkung enthält - einmal je assert."""
    found = []
    for path in python_files(root):
        name = path.relative_to(root).as_posix()
        try:
            tree = ast.parse(path.read_bytes(), filename=name)
        except SyntaxError as error:
            found.append(Finding(name, error.lineno or 0, "Syntaxfehler"))
            continue
        for node in ast.walk(tree):
            effect = first_effect(node) if isinstance(node, ast.Assert) else None
            if effect:
                found.append(Finding(name, node.lineno, effect))
    return sorted(found, key=lambda item: (item.path, item.line))


HTTP_METHODS = {"get", "head", "post", "put", "patch", "delete"}
SHOP_ADMIN_PREFIX = "/api/admin/shop"
SHOP_SEGMENT = re.compile(r"(^|/)shop(/|$)")
# Bewusst öffentliche Shop-Routen - je Methode, genauer Pfad und Datei, mit Begründung. Alles andere mit „shop“ im Pfad
# bleibt Finanzen unter /api/admin/shop. Eine neue Ausnahme braucht einen Eintrag hier und einen Test.
PUBLIC_SHOP_ROUTES: dict[tuple[str, str, str], str] = {
    ("GET", "/api/shop/print-files/{public_id}/{filename}", "backend/routes/shop_print_file_routes.py"):
        "Druckdateien für Printful (#1708): Printful holt sie ohne Anmeldung. Schutz: 256-Bit-Zufallsschlüssel je "
        "Version, Name muss genau passen, nur die neu kodierte Druckdatei, keine Liste - alles andere ist 404.",
    ("HEAD", "/api/shop/print-files/{public_id}/{filename}", "backend/routes/shop_print_file_routes.py"):
        "Dieselbe Druckdatei nur mit Kopfzeilen (#2196): Abrufdienste fragen oft erst mit HEAD - sonst 405. Gleicher "
        "Schutz wie GET, dieselbe Funktion, kein Inhalt.",
    ("POST", "/api/shop/printful/webhook", "backend/routes/shop_webhook_routes.py"):
        "Webhooks von Printful (#1720): Printful ruft ohne Anmeldung auf. Schutz: HMAC-Signatur mit dem verschlüsselt "
        "gespeicherten Geheimnis, ohne Geheimnis 503, höchstens 64 KB, gedrosselt; die Antwort nennt keine Daten.",
}

SHOP_BUYER_PREFIX = "/api/shop/"
# Käufer-Routen (#1714, Absprache mit dem Lead Developer): angemeldet UND mit Shop-Zugang (Stufe), nie Finanzen. Je
# Methode, genauer Pfad und Datei, mit Begründung - eine neue braucht einen Eintrag hier und einen Test.
# ``require_shop_viewer`` ist eine Fabrik: nur ``Depends(require_shop_viewer())`` schützt - ohne Klammern wäre die Fabrik
# selbst die Abhängigkeit und prüfte nichts. Darum zählt sie nur aufgerufen (Name mit „()“).
BUYER_GUARDS = ("get_current_user", "require_shop_viewer()")
_BUYER_FILE = "backend/routes/shop_buyer_routes.py"
BUYER_SHOP_ROUTES: dict[tuple[str, str, str], str] = {
    ("GET", "/api/shop/cart", _BUYER_FILE): "Eigener Warenkorb (#1713) - nur das Konto selbst, Preise vom Server.",
    ("PUT", "/api/shop/cart", _BUYER_FILE): "Eigenen Warenkorb speichern (#1713) - jede Position geprüft, nie ein Preis.",
    ("GET", "/api/shop/checkout", _BUYER_FILE): "Kasse (#1714): Warenkorb, Bedingungen, ob eine Vorschau zu bestätigen ist.",
    ("POST", "/api/shop/checkout/quote", _BUYER_FILE): "Betrag mit Versand für eine Lieferanschrift (#1714) - keine Datei.",
    ("POST", "/api/shop/checkout/orders", _BUYER_FILE):
        "Bestellen (#1714): Positionen nur aus dem eigenen Warenkorb, Schlüssel je Konto, Ratenlimit.",
    ("GET", "/api/shop/orders/mine/{order_id}", _BUYER_FILE):
        "Zusammenfassung der eigenen Bestellung (#1714) - fremde Bestellungen sind 404.",
    ("GET", "/api/shop/checkout/mockups", _BUYER_FILE): "Stand der eigenen Gamertag-Mockups der Kasse (#1710).",
    ("POST", "/api/shop/checkout/mockups", _BUYER_FILE):
        "Gamertag-Mockups für den eigenen Warenkorb anfordern (#1710) - je Konto gedrosselt und gedeckelt.",
    ("GET", "/api/shop/checkout/mockups/{mockup_id}/{view}/{name}", _BUYER_FILE):
        "Bild des eigenen Gamertag-Mockups (#1710) - fremde sind 404.",
    ("POST", "/api/shop/products/{slug}/preview", _BUYER_FILE):
        "Druckbild mit dem eigenen Gamertag (#1712) - nur Mitglieder, nichts wird abgelegt, Ratenlimit.",
}

# Shop-Seiten (#1712): Liste und Produktseite - nur lesend, am Shop-Zugang je Stufe (bei „Öffentlich“ auch Gäste), ohne
# Anmeldung. Welche Produkte und Preise, entscheidet der Server aus der Mitgliedschaft (``services/shop_storefront.py``).
CATALOG_GUARDS = ("require_shop_viewer()",)
_CATALOG_FILE = "backend/routes/shop_catalog_routes.py"
CATALOG_SHOP_ROUTES: dict[tuple[str, str, str], str] = {
    ("GET", "/api/shop/products", _CATALOG_FILE):
        "Shop-Liste (#1712): veröffentlichte Produkte, die die Person sehen darf - Mitgliederprodukte nur für Mitglieder.",
    ("GET", "/api/shop/products/{slug}", _CATALOG_FILE):
        "Produktseite (#1712): nicht sichtbare Produkte sind 404, Preise vom Server, keine Einkaufsdaten.",
    ("GET", "/api/shop/products/{slug}/images/{image_id}/{name}", _CATALOG_FILE):
        "Produktbild (#1710): nur freigegebene Bilder sichtbarer Produkte - sonst 404 wie die Produktseite.",
}


class Route(NamedTuple):
    path: str
    line: int
    method: str
    url: str
    areas: tuple[tuple[str, ...], ...]  # je Depends(require_area(...)) die Bereiche
    guards: tuple[str, ...] = ()  # je Depends(name) bzw. Depends(...name(...)) der Name


def _router_prefixes(tree: ast.Module) -> dict[str, str]:
    """``name = APIRouter(prefix="...")`` auf Modulebene - Name -> Präfix; ``app`` ohne Präfix."""
    prefixes = {"app": ""}
    for node in tree.body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                and isinstance(node.value, ast.Call) and getattr(node.value.func, "id", None) == "APIRouter"):
            prefix = next((keyword.value.value for keyword in node.value.keywords
                           if keyword.arg == "prefix" and isinstance(keyword.value, ast.Constant)), "")
            prefixes[node.targets[0].id] = str(prefix)
    return prefixes


def _required_areas(function: ast.AST) -> tuple[tuple[str, ...], ...]:
    """Die Bereiche jedes ``Depends(require_area(...))`` unter den Vorgaben der Parameter."""
    found = []
    arguments = function.args
    for default in [*arguments.defaults, *[value for value in arguments.kw_defaults if value is not None]]:
        inner = default.args[0] if isinstance(default, ast.Call) and default.args else None
        if (getattr(getattr(default, "func", None), "id", None) == "Depends" and isinstance(inner, ast.Call)
                and getattr(inner.func, "id", None) == "require_area"):
            found.append(tuple(arg.value for arg in inner.args if isinstance(arg, ast.Constant)))
    return tuple(found)


def _dependency_names(function: ast.AST) -> tuple[str, ...]:
    """Die Namen hinter jedem ``Depends(...)`` der Parameter: ``Depends(get_current_user)`` -> ``get_current_user``,
    ``Depends(shop_access.require_shop_viewer())`` -> ``require_shop_viewer()`` (aufgerufen mit „()“)."""
    found = []
    arguments = function.args
    for default in [*arguments.defaults, *[value for value in arguments.kw_defaults if value is not None]]:
        if getattr(getattr(default, "func", None), "id", None) != "Depends" or not default.args:
            continue
        inner = default.args[0]
        called = isinstance(inner, ast.Call)
        if called:
            inner = inner.func
        name = inner.id if isinstance(inner, ast.Name) else inner.attr if isinstance(inner, ast.Attribute) else None
        if name:
            found.append(f"{name}()" if called else name)
    return tuple(found)


def shop_routes(root: Path = ROOT) -> list[Route]:
    """Alle Routen mit „shop“ als Pfadteil in ``backend/routes`` und ``backend/server.py``."""
    files = [path for path in python_files(root, "backend/routes")] if (root / "backend" / "routes").is_dir() else []
    if (root / "backend" / "server.py").is_file():
        files.append(root / "backend" / "server.py")
    found = []
    for path in files:
        name = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_bytes(), filename=name)
        prefixes = _router_prefixes(tree)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in node.decorator_list:
                call = decorator if isinstance(decorator, ast.Call) else None
                func = getattr(call, "func", None)
                if (not isinstance(func, ast.Attribute) or func.attr not in HTTP_METHODS
                        or not isinstance(func.value, ast.Name) or func.value.id not in prefixes or not call.args
                        or not isinstance(call.args[0], ast.Constant)):
                    continue
                url = prefixes[func.value.id] + str(call.args[0].value)
                if SHOP_SEGMENT.search(url):
                    found.append(Route(name, decorator.lineno, func.attr.upper(), url, _required_areas(node),
                                       _dependency_names(node)))
    return sorted(found, key=lambda item: (item.path, item.line))


def shop_route_guards(root: Path = ROOT) -> list[Finding]:
    """Regel 3 (#1704): jede Shop-Route liegt unter /api/admin/shop und hängt an ``require_area("finance")`` - nur
    Finanzen, kein weiterer Bereich. Eine öffentliche Shop-Route gibt es erst mit Betriebsarten und Shop-Seiten
    (#1706, #1712); dann wird diese Regel bewusst erweitert. Ausnahmen stehen einzeln in ``PUBLIC_SHOP_ROUTES``
    (Methode, Pfad und Datei müssen genau passen) - bisher nur die Druckdateien für Printful (#1708). Käufer-Routen
    (#1714) stehen einzeln in ``BUYER_SHOP_ROUTES``, liegen unter /api/shop/ und hängen an Anmeldung und Shop-Zugang;
    die Shop-Seiten (#1712) einzeln in ``CATALOG_SHOP_ROUTES``, nur am Shop-Zugang (Gäste bei „Öffentlich“)."""
    findings = []
    for route in shop_routes(root):
        if (route.method, route.url, route.path) in PUBLIC_SHOP_ROUTES:
            continue
        listed = (route.method, route.url, route.path)
        if listed in BUYER_SHOP_ROUTES or listed in CATALOG_SHOP_ROUTES:
            needed = BUYER_GUARDS if listed in BUYER_SHOP_ROUTES else CATALOG_GUARDS
            missing = [guard for guard in needed if guard not in route.guards]
            if not route.url.startswith(SHOP_BUYER_PREFIX) or route.url.startswith(SHOP_ADMIN_PREFIX):
                findings.append(Finding(route.path, route.line, f"{route.method} {route.url} liegt nicht unter "
                                                                f"{SHOP_BUYER_PREFIX}"))
            elif missing:
                findings.append(Finding(route.path, route.line,
                                        f"{route.method} {route.url} ohne {' und '.join(missing)}"))
            continue
        if not (route.url == SHOP_ADMIN_PREFIX or route.url.startswith(SHOP_ADMIN_PREFIX + "/")):
            findings.append(Finding(route.path, route.line, f"{route.method} {route.url} ist öffentlich"))
        elif ("finance",) not in route.areas:
            missing = f"{route.method} {route.url} ohne require_area(\"finance\")"
            findings.append(Finding(route.path, route.line, missing))
    return findings


def git(root: Path, *arguments: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, check=False, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None


def changed_python_files(root: Path, base: str) -> tuple[str | None, list[str]]:
    """Der gemeinsame Stand mit ``base`` und die Python-Dateien, die seitdem geändert oder neu sind - committet,
    vorgemerkt, offen oder noch nicht versioniert. (None, []), wenn es ``base`` hier nicht gibt."""
    merge_base = git(root, "merge-base", base, "HEAD")
    if not merge_base or merge_base.returncode != 0:
        return None, []
    commit = merge_base.stdout.decode().strip()
    names = set()
    for arguments in (("diff", "--name-only", "--no-renames", "--diff-filter=AM", commit, "--", "*.py"),
                      ("ls-files", "--others", "--exclude-standard", "--", "*.py")):
        listed = git(root, *arguments)
        if listed and listed.returncode == 0:
            names.update(line.strip() for line in listed.stdout.decode("utf-8", "replace").splitlines() if line.strip())
    return commit, sorted(name for name in names if (root / name).is_file())


def flake8_available(python: str) -> bool:
    try:
        return subprocess.run([python, "-c", "import flake8"], capture_output=True, check=False,
                              timeout=120).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def lint(python: str, folder: Path, files: list[str]) -> list[Lint]:
    """flake8 F401/F841 über ``files`` (relativ zu ``folder``): (Datei, Zeile, Regel, Text) je Fund."""
    if not files:
        return []
    completed = subprocess.run(
        [python, "-m", "flake8", "--select=F401,F841", "--format=%(path)s|%(row)d|%(code)s|%(text)s", *files],
        cwd=folder, env={**os.environ, "PYTHONUTF8": "1"}, capture_output=True, text=True, encoding="utf-8",
        errors="replace", check=False, timeout=900)
    if completed.returncode not in (0, 1):
        raise RuntimeError(f"flake8 lief nicht: {completed.stderr.strip()[-500:]}")
    findings = []
    for line in completed.stdout.splitlines():
        parts = line.split("|", 3)
        if len(parts) == 4 and parts[1].isdigit():
            findings.append((Path(parts[0]).as_posix().removeprefix("./"), int(parts[1]), parts[2], parts[3]))
    return findings


def new_findings(now: list[Lint], before: list[Lint]) -> list[Lint]:
    """Was ``now`` mehr hat als ``before`` - verglichen ohne Zeilennummer, weil sich Zeilen verschieben."""
    known = collections.Counter((path, code, text) for path, _, code, text in before)
    fresh = []
    for path, line, code, text in now:
        if known[(path, code, text)]:
            known[(path, code, text)] -= 1
        else:
            fresh.append((path, line, code, text))
    return fresh


def new_unused_names(root: Path, python: str, base: str) -> tuple[list[Lint], str]:
    """Regel 2: neue unbenutzte Importe und Variablen in geänderten Dateien - dazu, was geprüft wurde."""
    if not flake8_available(python):
        return [], "Regel 2 übersprungen: flake8 fehlt (--python mit der Backend-Umgebung angeben)"
    commit, files = changed_python_files(root, base)
    if commit is None:
        return [], f"Regel 2 übersprungen: {base} gibt es hier nicht"
    if not files:
        return [], "keine geänderten Python-Dateien"
    now = lint(python, root, files)
    with tempfile.TemporaryDirectory(prefix="code-patterns-") as folder:
        older = []
        for name in files:
            shown = git(root, "show", f"{commit}:{name}")
            if shown and shown.returncode == 0:
                target = Path(folder) / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(shown.stdout)
                older.append(name)
        before = lint(python, Path(folder), older)
    return new_findings(now, before), f"{len(files)} geänderte Python-Datei(en)"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--python", default=sys.executable, help="Python mit flake8 (Standard: dieses)")
    parser.add_argument("--base", default="origin/main", help="Vergleichsstand für Regel 2")
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    parser.add_argument("--skip-lint", action="store_true", help="nur Regel 1")
    arguments = parser.parse_args(argv)
    root = arguments.root.resolve()
    # Umlaute auch dann lesbar, wenn die Ausgabe in eine Datei oder ein anderes Programm geht.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower().replace("-", "") != "utf8":
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    asserts = side_effect_asserts(root)
    guards = shop_route_guards(root)
    if arguments.skip_lint:
        unused, checked = [], "Regel 2 übersprungen"
    else:
        unused, checked = new_unused_names(root, arguments.python, arguments.base)
    for item in asserts:
        what = "Datei lässt sich nicht lesen" if item.name == "Syntaxfehler" else f"assert mit Wirkung („{item.name}“)"
        print(f"{item.path}:{item.line}: {what} - CodeQL py/side-effect-in-assert")
    if asserts:
        print("  So geht's: zuerst aufrufen, dann prüfen - z. B. antwort = await flow.delete(...) und danach "
              "assert antwort.status_code == 200. Python lässt assert mit -O weg, der Aufruf fiele mit weg.")
    for path, line, code, text in unused:
        print(f"{path}:{line}: {LINT_RULES.get(code, code)} ({code}: {text})")
    for item in guards:
        print(f"{item.path}:{item.line}: Shop-Route {item.name} - nur Finanzen unter /api/admin/shop (#1704)")
    if asserts or unused or guards:
        print(f"Code-Muster: {len(asserts)} assert mit Wirkung, {len(unused)} neue unbenutzte Namen, "
              f"{len(guards)} ungeschützte Shop-Routen ({checked}).")
        return 1
    print(f"Code-Muster: kein assert mit Wirkung im Backend, keine neuen unbenutzten Namen, Shop-Routen nur für "
          f"Finanzen oder freigegebene Käufer ({checked}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
