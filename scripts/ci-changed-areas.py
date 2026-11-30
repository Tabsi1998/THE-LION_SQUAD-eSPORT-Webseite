#!/usr/bin/env python3
"""Ordnet geänderte Dateien den CI-Jobs zu.

GitHub-CI und der lokale CI-Spiegel benutzen dieselben Regeln. Im Zweifel läuft
ein Job lieber einmal zu viel: ein Pfad, den keine Regel kennt, löst alle Jobs aus.
Geheimnis-Scan und Doku-Links hängen nicht davon ab, sie laufen bei jeder Änderung.

Ausgabe auf stdout im Format von $GITHUB_OUTPUT (backend=true ...),
eine lesbare Zusammenfassung auf stderr.

  ci-changed-areas.py --base <sha> --head <sha>   Pull Request auf GitHub
  ci-changed-areas.py --local [--base origin/main] Commits plus nicht committete Änderungen
  ci-changed-areas.py --all                        alle Jobs (manueller Lauf)
"""
from __future__ import annotations

import argparse
import subprocess
import sys

# ``prueftor`` (#2556): nur der Job „Prüftor“. Jede Frontend-Änderung startet ihn ohnehin über ``frontend``; der eigene
# Bereich gilt für Dateien, die nur das Tor liest.
AREAS = ("backend", "frontend", "mobile", "container", "prueftor")

BADGE_ART = "frontend/src/components/achievements/motifs/"
BADGE_ART_FILES = {"frontend/src/components/achievements/badgeArt.jsx", "frontend/src/components/achievements/materials.js"}
SHARED_CASES = "frontend/src/lib/"
WEB_FAQ = "frontend/src/hilfe/"
# Gemeinsamer Auswerter der Paket-Audits (#1055): Website- und App-Job rufen ihn samt Selbsttest auf.
AUDIT_GATE = {"scripts/dependency-audit-gate.cjs", "scripts/dependency-audit-gate.test.mjs"}

# Markdown prüft der Job „Doku-Links“ bei jeder Änderung (Linkziele, Größe von CLAUDE.md, #2668). Einen Test-Job
# braucht Markdown nur, wo Code oder Tests die Datei lesen:
# - PERFORMANCE_BUDGETS.md: Ziele und Grenzen des Prüftors (#1660). Die Grenzen liest sonst nur ``check:bundle``
#   (Selbsttest check-bundle-budget.test.mjs) - den lässt das Tor mitlaufen (#2556), deshalb reicht ``prueftor``.
# - docs/BETRIEB.md: test_deploy_migration_wait_unit.py prüft den Text.
# - mobile/*.md: Release-Vorprüfung, „Was ist neu“ und Play-Hinweis lesen CHANGELOG.md, RELEASES.md, PLAY_NOTES.md.
MARKDOWN_READERS = {
    "frontend/PERFORMANCE_BUDGETS.md": {"prueftor"},
    "docs/BETRIEB.md": {"backend"},
}

# Dateien, die keinen Job brauchen. Der Geheimnis-Scan läuft trotzdem.
NO_JOB = {".gitignore", "LICENSE", ".editorconfig"}


def areas_for(path: str) -> set[str]:
    name = path.rsplit("/", 1)[-1]
    if path.startswith(".github/") or path == "scripts/ci-changed-areas.py":
        return set(AREAS)
    if path in NO_JOB:
        return set()
    if path.endswith(".md"):
        return set(MARKDOWN_READERS.get(path, set())) | ({"mobile"} if path.startswith("mobile/") else set())

    hits: set[str] = set()
    compose = name.startswith("docker-compose") and name.endswith((".yml", ".yaml"))
    env_example = name in {".env.example", ".env.staging.example"}

    # docker-compose.yml nennt das Mongo-Image: ein Update muss den Job „Backend-Abläufe auf MongoDB“ auslösen (#2200).
    if (path.startswith(("backend/", "scripts/"))
            or path in {"install.sh", "update.sh", "frontend/nginx.conf", ".flake8", "docker-compose.yml"}):
        hits.add("backend")
    if (path.startswith("frontend/") or compose or env_example
            or path in {"scripts/check-public-routes.sh", "scripts/compose-backup-target.py"} or path in AUDIT_GATE):
        hits.add("frontend")
    if path.startswith("mobile/") or path in AUDIT_GATE:
        hits.add("mobile")
    # Die Abzeichen-Kunst der App wird aus dem Web erzeugt (E13, #623): ändert sich dort ein Motiv oder ein
    # Material, prüft der App-Job, ob die erzeugten Daten der App noch passen.
    if path.startswith(BADGE_ART) or path in BADGE_ART_FILES:
        hits.add("mobile")
    # Gemeinsame Testfälle von Website und App (*.cases.json in frontend/src/lib, etwa #1132, #1140): beide Jobs lesen
    # sie, eine Änderung prüft deshalb auch die App.
    if path.startswith(SHARED_CASES) and path.endswith(".cases.json"):
        hits.add("mobile")
    # Die App bündelt die öffentliche FAQ als Kopie und übernimmt die Sichtbarkeitsregeln aus index.js (#2449):
    # ändert sich das im Web, prüft der App-Job den Abgleich. Danach im Ordner mobile: node scripts/sync-faq.js
    if path.startswith(WEB_FAQ) and (path.endswith(".json") or path == WEB_FAQ + "index.js"):
        hits.add("mobile")
    if (path.startswith(("backend/", "frontend/")) or compose or env_example
            or name.startswith("Dockerfile") or name == ".dockerignore"
            or path in {"scripts/staging-preflight.py", "scripts/check-web-update.py"}):
        hits.add("container")
    return hits or set(AREAS)


def git_lines(*args: str) -> list[str]:
    result = subprocess.run(["git", *args], capture_output=True, text=True, check=True)
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def changed_files(args: argparse.Namespace) -> list[str]:
    if args.local:
        files = set(git_lines("diff", "--name-only", f"{args.base}...HEAD"))
        files |= set(git_lines("diff", "--name-only", "HEAD"))
        files |= set(git_lines("ls-files", "--others", "--exclude-standard"))
        return sorted(files)
    return git_lines("diff", "--name-only", f"{args.base}...{args.head}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Welche CI-Jobs braucht dieser Änderungsstand?")
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()

    if args.all:
        needed, files = set(AREAS), []
    else:
        try:
            files = changed_files(args)
        except subprocess.CalledProcessError as error:
            print(f"Änderungen nicht ermittelbar ({error.stderr.strip()}); alle Jobs laufen.", file=sys.stderr)
            needed, files = set(AREAS), []
        else:
            needed = set().union(*(areas_for(path) for path in files)) if files else set()

    for area in AREAS:
        print(f"{area}={'true' if area in needed else 'false'}")
    print(f"{len(files)} geänderte Datei(en) -> Jobs: {', '.join(a for a in AREAS if a in needed) or 'keine'}",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
