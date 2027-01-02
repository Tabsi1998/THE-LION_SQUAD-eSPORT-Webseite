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
import json
import subprocess
import sys

# ``prueftor`` (#2556): nur der Job „Prüftor“. Jede Frontend-Änderung startet ihn ohnehin über ``frontend``; der eigene
# Bereich gilt für Dateien, die nur das Tor liest.
# ``frontend_unit`` (#2668): nur „Frontend-Unit-Tests“ und „Frontend-Coverage“, für Dateien anderer Bereiche, die
# Vitest-Tests lesen (WEB_UNIT_READS) - ohne Browser-Tests, Bau und Tor.
# ``frontend_build`` (#2668): nur der Job „Frontend“ (Konfiguration, Audit, Lint, Bau) - für Release-PRs von
# release-please, die nur die Version ändern (release_only, Aufruf mit --release-pr).
AREAS = ("backend", "frontend", "frontend_unit", "frontend_build", "mobile", "container", "prueftor")

# Was release-please im Release-PR ändert (release-please-config.json: Manifest, CHANGELOG.md und als extra-file
# die Version in frontend/package.json).
RELEASE_FILES = {".release-please-manifest.json", "CHANGELOG.md", "frontend/package.json"}

BADGE_ART = "frontend/src/components/achievements/motifs/"
# Was sync-badge-art.js und medalParity.test.ts der App aus dem Web lesen (#2742): eine Änderung prüft auch die App.
BADGE_ART_FILES = {
    "frontend/src/components/achievements/badgeArt.jsx",
    "frontend/src/components/achievements/materials.js",
    "frontend/src/components/achievements/Medal.jsx",
    "frontend/src/components/achievements/medalBurst.js",
    "frontend/src/components/achievements/ceremony/select.js",
    "frontend/src/components/achievements/tap.js",
    "frontend/src/components/achievements/stage.js",
    # Teil B (#2742): scene-art.js übersetzt Wappen und Bewegungen der Szenen; die Verläufe stehen in index.css.
    "frontend/src/index.css",
}
# Teil B (#2742): Bausteine der Szenen und Wappen (SceneArt.jsx, sets/, geometry, parts, glyphs, scenes.css …).
BADGE_SCENES = "frontend/src/components/achievements/scenes/"
SHARED_CASES = "frontend/src/lib/"
WEB_FAQ = "frontend/src/hilfe/"
# Gemeinsamer Auswerter der Paket-Audits (#1055): Website- und App-Job rufen ihn samt Selbsttest auf.
AUDIT_GATE = {"scripts/dependency-audit-gate.cjs", "scripts/dependency-audit-gate.test.mjs"}

# Markdown prüft der Job „Doku-Links“ bei jeder Änderung (Linkziele, Größe von CLAUDE.md, #2668). Einen Test-Job
# braucht Markdown nur, wo Code oder Tests die Datei lesen:
# - PERFORMANCE_BUDGETS.md: Ziele und Grenzen des Prüftors (#1660). Die Grenzen liest sonst nur ``check:bundle``
#   (Selbsttest check-bundle-budget.test.mjs) - den lässt das Tor mitlaufen (#2556), deshalb reicht ``prueftor``.
# - docs/BETRIEB.md: test_deploy_migration_wait_unit.py prüft den Text.
# - docs/SHOP.md: test_shop_security_flow.py prüft die Nachweise des Bedrohungsmodells (#1729).
# - mobile/*.md: Release-Vorprüfung, „Was ist neu“ und Play-Hinweis lesen CHANGELOG.md, RELEASES.md, PLAY_NOTES.md.
MARKDOWN_READERS = {
    "frontend/PERFORMANCE_BUDGETS.md": {"prueftor"},
    "docs/BETRIEB.md": {"backend"},
    "docs/SHOP.md": {"backend"},
    # screenMatrix.test.ts (#1021) gleicht das Inventar der Screens mit der Registry der App ab.
    "docs/entwicklung/app-screenmatrix.md": {"mobile"},
}

# Querverweise (#2668): Tests eines Bereichs lesen Dateien eines anderen, damit beide Seiten gleich bleiben. Ändert
# sich so eine Datei, läuft auch der lesende Bereich. Ein Wächter (test_ci_changed_areas_unit.py) sucht die Pfade in
# den Tests und meldet neue, die hier fehlen.
# Backend-Tests (pytest) lesen aus dem Web und der App:
BACKEND_READS_PREFIXES = (
    "frontend/public/assets/flags/",  # test_flag_files_unit.py, test_round_countries_unit.py
    "frontend/public/assets/brand/",  # pdf_service.py und brand_favicon.py laden das Logo daraus
    "frontend/public/.well-known/",  # test_passkeys_mobile_unit.py
    # test_achievement_scenes_flow.py (#2741): je Szene eine Datei unter scenes/sets, benannt nach scene_id.
    "frontend/src/components/achievements/scenes/sets/",
    # test_uptime_kuma_config_unit.py (#3058): Prüfpunkte (monitors.json) und docker-compose.yml des Wächters. Die
    # Compose-Datei löst sonst nur Frontend und Container aus, nicht den Backend-Test, der sie liest.
    "deploy/uptime-kuma/",
)
BACKEND_READS = {
    "frontend/src/App.jsx", "frontend/src/lib/meinBereich.js", "frontend/src/pages/public/ContactPage.jsx",  # Seiten
    "frontend/src/components/tls/AchievementIcon.jsx", "frontend/src/lib/tournamentLabels.js",
    "frontend/src/lib/platforms.js",  # test_gaming_platforms_unit.py: dieselbe Plattform-Liste wie am Server (#1282)
    "frontend/src/index.css", "frontend/playwright.config.js",
    "frontend/Dockerfile", "frontend/.dockerignore", "frontend/csp-connect-origins.sh",  # test_csp_connect_origins
    "mobile/src/notifications/channels.ts",  # test_push_channels_unit.py
    "mobile/app.json",  # test_passkeys_mobile_unit.py: Universal Links unter iOS wie die App-Links unter Android
    ".env.example",  # test_runtime_security_unit.py: jede Web-Push-Einstellung erreicht das Backend
    # Nachgestellte Server-Stände im Browser-Test, gegen den Server geprüft (#2635): test_duty_checks_unit.py,
    # test_notification_levels_unit.py.
    "frontend/e2e/dienstplan.spec.js", "frontend/e2e/hilfe/daten.js",
    "frontend/e2e/notification-center.spec.js", "frontend/e2e/notification-settings.spec.js",
    "frontend/src/lib/dutyRoster.js",  # test_duty_checks_unit.py: jeder Hinweis des Servers hat im Web einen Namen
    # test_achievement_scenes_flow.py (#2741): jede geheime und legendäre Gruppe hat im Web eine eigene Szene.
    "frontend/src/components/achievements/scenes/sceneCodes.json",
    # test_loewen_sprung_unit.py (#3018): die Spielwerte der Prüfung am Server sind dieselben wie im Spiel.
    "frontend/public/spiel/loewen-sprung.js",
}
# Vitest-Tests des Webs lesen aus App und Backend:
WEB_UNIT_READS = {
    "mobile/src/theme.ts", "mobile/src/components/ImagePickField.tsx", "mobile/src/components/LionArt.tsx",
    "mobile/src/lib/teamColors.ts",
    # gamePlaque.parity.test.js (#1317): die Plakette der App rechnet wie die im Web.
    "mobile/src/lib/gamePlaque.ts",
    # avatarPlaceholder.test.js (#1319): die Platzhalter-Farben der App sind dieselben wie im Web.
    "mobile/src/lib/avatarPlaceholder.ts", "mobile/src/lib/avatarPlaceholder.examples.json",
    "backend/models.py", "backend/services/round_labels.py", "backend/services/levels.py",
    "backend/services/public_phase.py", "backend/services/team_colors.py",
    # gamePlaque.test.js (#1317): dieselben Ersatzfarben wie der Server.
    "backend/services/game_plaque.py",
    # permissions.parity.test.js: Bereiche, Rollen und die Schutz-Abfragen der Shop-Routen wie im Server.
    "backend/auth.py", "backend/services/permissions.py", "backend/services/league_permissions.py",
    "backend/routes/shop_admin_routes.py", "backend/routes/shop_design_routes.py",
    "backend/routes/shop_product_routes.py", "backend/routes/shop_test_draft_routes.py",
    # achievementArt.test.jsx (#2743): die Medaillen fürs Teilen-Bild passen zu den Bausteinen im Web.
    "backend/assets/achievement_art/manifest.json",
    # JerseyNumbersBox.test.jsx (#1377): jede Aktion, die der Server in den Trikotnummern-Verlauf schreibt, hat ein Wort.
    "backend/services/jersey_numbers.py",
}
# Jest-Tests und Abgleich-Skripte der App lesen aus Web und Backend (dazu Abzeichen-Kunst, Fälle und FAQ unten):
APP_READS = {
    "frontend/src/lib/motion.js", "frontend/src/lib/eventCompanions.js", "frontend/src/lib/meinBereich.js",
    "frontend/src/styles/system.css",
    "backend/services/levels.py",  # loewenRang.test.ts
    "backend/services/push_notifications.py",  # notifications/channels.test.ts
    "backend/services/game_plaque.py",  # lib/gamePlaque.test.ts (#1317): dieselben Ersatzfarben wie der Server
}
APP_READS_PREFIXES = ("frontend/e2e/fixtures/",)  # Turnierbäume (ffaGenerated.json, bracketLines.json …)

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
            or path in {"install.sh", "update.sh", "frontend/nginx.conf", ".flake8", "docker-compose.yml",
                "docker-compose.staging.yml"}):  # Staging-Sperre (#1684) wird von test_staging_mode_unit.py gelesen
        hits.add("backend")
    if (path.startswith("frontend/") or compose or env_example
            or path in {"scripts/check-public-routes.sh", "scripts/compose-backup-target.py"} or path in AUDIT_GATE
            # Der Bundle-Wächter (#2741) liest Codes und Namen der geheimen Erfolge aus dem Katalog.
            or path in {"backend/achievement_catalog/catalog_d.py", "backend/achievement_catalog/female_names.py"}):
        hits.add("frontend")
    if path.startswith("mobile/") or path in AUDIT_GATE:
        hits.add("mobile")
    # Die Abzeichen-Kunst der App wird aus dem Web erzeugt (E13, #623): ändert sich dort ein Motiv oder ein
    # Material, prüft der App-Job, ob die erzeugten Daten der App noch passen.
    if path.startswith((BADGE_ART, BADGE_SCENES)) or path in BADGE_ART_FILES:
        hits.add("mobile")
    # Gemeinsame Daten und Testfälle in frontend/src/lib (*.cases.json, bracketSections.json, countries.json,
    # staffRoleRights.json …, etwa #1132, #1140): Web, App und Server lesen sie, eine Änderung prüft alle drei.
    # *.cases.json an anderer Stelle (seasons/stillness.cases.json) liest die App.
    if path.startswith(SHARED_CASES) and path.endswith(".json"):
        hits |= {"backend", "mobile"}
    if path.startswith("frontend/src/") and path.endswith(".cases.json"):
        hits.add("mobile")
    # Querverweise (#2668), siehe oben.
    if path in BACKEND_READS or path.startswith(BACKEND_READS_PREFIXES) or path.startswith(BADGE_ART) \
            or path == "frontend/src/components/achievements/badgeArt.jsx":
        hits.add("backend")
    if path in WEB_UNIT_READS:
        hits.add("frontend_unit")
    if path in APP_READS or path.startswith(APP_READS_PREFIXES):
        hits.add("mobile")
    # Die App bündelt die öffentliche FAQ als Kopie und übernimmt die Sichtbarkeitsregeln aus index.js (#2449):
    # ändert sich das im Web, prüft der App-Job den Abgleich. Danach im Ordner mobile: node scripts/sync-faq.js
    # Der Server liest dieselben Dateien (test_faq_visibility_flow.py, test_help_topics.py).
    if path.startswith(WEB_FAQ) and (path.endswith(".json") or path == WEB_FAQ + "index.js"):
        hits |= {"backend", "mobile"}
    if (path.startswith(("backend/", "frontend/")) or compose or env_example
            or name.startswith("Dockerfile") or name == ".dockerignore"
            or path in {"scripts/staging-preflight.py", "scripts/check-web-update.py"}):
        hits.add("container")
    return hits or set(AREAS)


def git_lines(*args: str) -> list[str]:
    result = subprocess.run(["git", *args], capture_output=True, text=True, check=True)
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def git_text(revision: str, path: str) -> str:
    result = subprocess.run(["git", "show", f"{revision}:{path}"], capture_output=True, text=True, encoding="utf-8",
                            check=True)
    return result.stdout


def release_only(files: list[str], base: str, head: str) -> bool:
    """Ändert ein Release-PR nur die Version (#2668)? Nur die Dateien von release-please, in frontend/package.json nur
    das Feld ``version``, und Manifest und package.json nennen dieselbe Version. Sonst ist es kein reiner Release-PR."""
    if not files or not set(files) <= RELEASE_FILES:
        return False
    try:
        start = git_lines("merge-base", base, head)[0]
        manifest = json.loads(git_text(head, ".release-please-manifest.json"))
        package = json.loads(git_text(head, "frontend/package.json"))
        before = json.loads(git_text(start, "frontend/package.json"))
    except (subprocess.CalledProcessError, ValueError, IndexError):
        return False
    if not isinstance(manifest, dict) or manifest.get(".") != package.get("version"):
        return False
    return {k: v for k, v in package.items() if k != "version"} == {k: v for k, v in before.items() if k != "version"}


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
    parser.add_argument("--release-pr", action="store_true",
                        help="Zweig von release-please: ändert er nur die Version, nur den Bau des Webs prüfen")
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
            if args.release_pr and release_only(files, args.base, args.head):
                print("Release-PR, der nur die Version ändert: nur der Bau des Webs.", file=sys.stderr)
                needed = {"frontend_build"}
            else:
                needed = set().union(*(areas_for(path) for path in files)) if files else set()

    for area in AREAS:
        print(f"{area}={'true' if area in needed else 'false'}")
    print(f"{len(files)} geänderte Datei(en) -> Jobs: {', '.join(a for a in AREAS if a in needed) or 'keine'}",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
