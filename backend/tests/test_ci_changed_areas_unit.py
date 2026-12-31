import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "ci_changed_areas", Path(__file__).resolve().parents[2] / "scripts/ci-changed-areas.py"
)
areas = importlib.util.module_from_spec(spec)
spec.loader.exec_module(areas)

ALL = set(areas.AREAS)


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("backend/routes/tournament_crud_routes.py", {"backend", "container"}),
        ("backend/requirements.txt", {"backend", "container"}),
        ("frontend/src/pages/HomePage.jsx", {"frontend", "container"}),
        # test_security_hardening_unit.py liest die nginx-Konfiguration.
        ("frontend/nginx.conf", {"backend", "frontend", "container"}),
        # test_csp_connect_origins_unit.py prüft, dass das Image das CSP-Skript mitnimmt.
        ("frontend/Dockerfile", {"backend", "frontend", "container"}),
        ("mobile/app/index.tsx", {"mobile"}),
        # Aus der Web-Abzeichenkunst erzeugt die App ihre Motive - der App-Job prüft den Abgleich. Motive und
        # badgeArt.jsx liest auch test_badge_art_keys.py.
        ("frontend/src/components/achievements/motifs/play.jsx", {"backend", "frontend", "mobile", "container"}),
        ("frontend/src/components/achievements/badgeArt.jsx", {"backend", "frontend", "mobile", "container"}),
        ("frontend/src/components/achievements/materials.js", {"frontend", "mobile", "container"}),
        # Was die App per sync-badge-art.js bzw. medalParity.test.ts aus dem Web liest (#2742), prüft auch die App.
        ("frontend/src/components/achievements/Medal.jsx", {"frontend", "mobile", "container"}),
        ("frontend/src/components/achievements/medalBurst.js", {"frontend", "mobile", "container"}),
        ("frontend/src/components/achievements/ceremony/select.js", {"frontend", "mobile", "container"}),
        ("frontend/src/components/achievements/tap.js", {"frontend", "mobile", "container"}),
        ("frontend/src/components/achievements/stage.js", {"frontend", "mobile", "container"}),
        # Teil B (#2742): die App übersetzt Wappen und Bewegungen der Szenen aus dem Web (scene-art.js).
        ("frontend/src/components/achievements/scenes/SceneArt.jsx", {"frontend", "mobile", "container"}),
        ("frontend/src/components/achievements/scenes/scenes.css", {"frontend", "mobile", "container"}),
        ("frontend/src/components/achievements/scenes/sets/sbee44c.jsx", {"backend", "frontend", "mobile", "container"}),
        ("frontend/src/components/achievements/scenes/sceneCodes.json", {"backend", "frontend", "mobile", "container"}),
        ("frontend/src/index.css", {"backend", "frontend", "mobile", "container"}),
        ("frontend/src/components/achievements/Badge.jsx", {"frontend", "container"}),
        # Gemeinsame Daten und Testfälle von Website, App und Server (#1132, #1140, #2668) prüfen alle drei.
        ("frontend/src/lib/matchReport.cases.json", {"backend", "frontend", "mobile", "container"}),
        ("frontend/src/lib/countries.json", {"backend", "frontend", "mobile", "container"}),
        ("frontend/src/seasons/stillness.cases.json", {"frontend", "mobile", "container"}),
        ("frontend/src/lib/matchReport.js", {"frontend", "container"}),
        # Querverweise (#2668): Backend-Tests lesen Seiten, Stile und Bilder des Webs und die Kanäle der App ...
        ("frontend/src/App.jsx", {"backend", "frontend", "container"}),
        ("frontend/src/pages/public/ContactPage.jsx", {"backend", "frontend", "container"}),
        ("frontend/src/lib/meinBereich.js", {"backend", "frontend", "mobile", "container"}),
        ("frontend/csp-connect-origins.sh", {"backend", "frontend", "container"}),
        ("frontend/public/assets/flags/at.svg", {"backend", "frontend", "container"}),
        ("frontend/public/assets/brand/logo.png", {"backend", "frontend", "container"}),
        ("mobile/src/notifications/channels.ts", {"backend", "mobile"}),
        # ... Vitest-Tests lesen Farben und Bilder der App und Namen des Servers - dafür nur die Unit-Tests ...
        ("mobile/src/theme.ts", {"frontend_unit", "mobile"}),
        ("mobile/src/components/LionArt.tsx", {"frontend_unit", "mobile"}),
        ("backend/models.py", {"backend", "frontend_unit", "container"}),
        ("backend/services/round_labels.py", {"backend", "frontend_unit", "container"}),
        # permissions.parity.test.js setzt die Namen der Shop-Routen zusammen - der Wächter sieht sie nicht.
        ("backend/routes/shop_admin_routes.py", {"backend", "frontend_unit", "container"}),
        ("backend/routes/shop_design_routes.py", {"backend", "frontend_unit", "container"}),
        ("backend/routes/shop_product_routes.py", {"backend", "frontend_unit", "container"}),
        ("backend/routes/shop_test_draft_routes.py", {"backend", "frontend_unit", "container"}),
        ("backend/services/permissions.py", {"backend", "frontend_unit", "container"}),
        ("mobile/src/lib/teamColors.ts", {"frontend_unit", "mobile"}),
        # Jest liest Stufen und Push-Kanäle des Servers; levels.py liest auch Vitest.
        ("backend/services/levels.py", {"backend", "frontend_unit", "mobile", "container"}),
        ("backend/services/push_notifications.py", {"backend", "mobile", "container"}),
        # Spiel-Plakette (#1317): Server, Web und App rechnen dieselbe Ersatzfarbe.
        ("backend/services/game_plaque.py", {"backend", "frontend_unit", "mobile", "container"}),
        ("mobile/src/lib/gamePlaque.ts", {"frontend_unit", "mobile"}),
        # test_runtime_security_unit.py liest die Web-Push-Einstellungen aus .env.example.
        (".env.example", {"backend", "frontend", "container"}),
        # Keine Regel kennt die Abnahme-Vorlage: alles.
        (".env.abnahme.example", ALL),
        # ... und Jest-Tests der App lesen Bewegung, Stile und Turnierbäume des Webs.
        ("frontend/src/lib/motion.js", {"frontend", "mobile", "container"}),
        ("frontend/src/styles/system.css", {"frontend", "mobile", "container"}),
        ("frontend/e2e/fixtures/ffaGenerated.json", {"frontend", "mobile", "container"}),
        # Reine App- und Backend-Änderungen ohne Querverweis bleiben in ihrem Bereich (Ziel von #2668).
        ("mobile/src/screens/main/HomeScreen.tsx", {"mobile"}),
        ("mobile/src/faq/webFaq.generated.json", {"mobile"}),
        ("backend/services/league_table.py", {"backend", "container"}),
        # Die App bündelt die öffentliche FAQ samt Regeln (#2449) - der App-Job prüft den Abgleich.
        # Der Server liest dieselben Fragen und Themen (test_faq_visibility_flow.py, test_help_topics.py, #2668).
        ("frontend/src/hilfe/fragen.json", {"backend", "frontend", "mobile", "container"}),
        ("frontend/src/hilfe/themen/turniere.json", {"backend", "frontend", "mobile", "container"}),
        ("frontend/src/hilfe/index.js", {"backend", "frontend", "mobile", "container"}),
        ("frontend/src/hilfe/FaqClip.jsx", {"frontend", "container"}),
        ("scripts/check-secrets.py", {"backend"}),
        # Beide Skripte ruft der Frontend-Job auf.
        ("scripts/check-public-routes.sh", {"backend", "frontend"}),
        ("scripts/compose-backup-target.py", {"backend", "frontend"}),
        # Den gemeinsamen Audit-Auswerter samt Selbsttest rufen Website- und App-Job auf (#1055).
        ("scripts/dependency-audit-gate.cjs", {"backend", "frontend", "mobile"}),
        ("scripts/dependency-audit-gate.test.mjs", {"backend", "frontend", "mobile"}),
        ("scripts/check-web-update.py", {"backend", "container"}),
        # Das Mongo-Image steht hier - der Job „Backend-Abläufe auf MongoDB“ liest es (#2200).
        ("docker-compose.yml", {"backend", "frontend", "container"}),
        ("docker-compose.staging.yml", {"backend", "frontend", "container"}),
        (".env.staging.example", {"frontend", "container"}),
        ("install.sh", {"backend"}),
        (".flake8", {"backend"}),
        # Dokumentation prüft der Job „Doku-Links“ bei jeder Änderung - Test-Jobs braucht sie nicht (#2668).
        ("README.md", set()),
        ("CLAUDE.md", set()),
        ("docs/handbuch/admin.md", set()),
        ("backend/README.md", set()),
        ("frontend/README.md", set()),
        # Markdown, das Tests lesen: test_deploy_migration_wait_unit.py liest die Betriebsanleitung, die Release-Skripte
        # der App lesen Changelog, Release-Anleitung und Play-Hinweis.
        ("docs/BETRIEB.md", {"backend"}),
        ("mobile/RELEASES.md", {"mobile"}),
        ("mobile/CHANGELOG.md", {"mobile"}),
        ("mobile/PLAY_NOTES.md", {"mobile"}),
        # Das Prüftor (#1660) liest seine Grenzen aus dieser Datei: Wer nur sie ändert, muss durchs Tor - aber nur
        # durchs Tor, nicht durch den ganzen Frontend-Bereich (#2556).
        ("frontend/PERFORMANCE_BUDGETS.md", {"prueftor"}),
        ("frontend/motion-rules-allowlist.json", {"frontend", "container"}),
        ("frontend/e2e/prueftor-bekannt.json", {"frontend", "container"}),
        (".gitignore", set()),
    ],
)
def test_paths_start_only_the_jobs_they_can_break(path, expected):
    assert areas.areas_for(path) == expected


@pytest.mark.parametrize(
    "path",
    [
        ".github/workflows/ci.yml",
        ".github/dependabot.yml",
        "scripts/ci-changed-areas.py",
        # Unbekannte Pfade lieber zu oft prüfen als gar nicht.
        "tools/new-generator.py",
        ".gitattributes",
    ],
)
def test_workflow_changes_and_unknown_paths_start_every_job(path):
    assert areas.areas_for(path) == ALL


def test_output_lists_every_area_for_github_outputs(monkeypatch, capsys):
    monkeypatch.setattr(areas.sys, "argv", ["ci-changed-areas.py", "--all"])
    assert areas.main() == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines == [f"{area}=true" for area in areas.AREAS]


def test_unreadable_history_falls_back_to_every_job(monkeypatch, capsys):
    def broken(*_args):
        raise areas.subprocess.CalledProcessError(128, ["git"], stderr="bad revision")

    monkeypatch.setattr(areas, "git_lines", broken)
    monkeypatch.setattr(areas.sys, "argv", ["ci-changed-areas.py", "--base", "missing", "--head", "HEAD"])
    assert areas.main() == 0
    assert capsys.readouterr().out.splitlines() == [f"{area}=true" for area in areas.AREAS]


# ---------------------------------------------------------------- Eigener Bereich fürs Prüftor (#2556)

REPO = Path(__file__).resolve().parents[2]
CI_YML = REPO / ".github/workflows/ci.yml"


def _job_block(text: str, job: str) -> str:
    """Der Text eines Jobs in ci.yml: von ``  <job>:`` bis zum nächsten Job auf derselben Ebene."""
    lines = text.splitlines()
    start = lines.index(f"  {job}:")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("  ") and not lines[i].startswith("   ")
                and lines[i].strip() and not lines[i].lstrip().startswith("#")), len(lines))
    return "\n".join(lines[start:end])


def test_prueftor_area_reaches_the_gate_job():
    """Der Bereich ``prueftor`` steht in den Ausgaben von „changes“ und startet den Job „Prüftor“ - der Frontend-Bereich
    weiterhin auch."""
    assert "prueftor" in areas.AREAS
    text = CI_YML.read_text(encoding="utf-8")
    assert "prueftor: ${{ steps.areas.outputs.prueftor }}" in _job_block(text, "changes")
    gate = _job_block(text, "prueftor")
    assert "needs.changes.outputs.frontend == 'true'" in gate
    assert "needs.changes.outputs.prueftor == 'true'" in gate


def test_prueftor_runs_the_budget_self_test():
    """``check:bundle`` im Frontend-Job prüft die echten Werte aus PERFORMANCE_BUDGETS.md (check-bundle-budget.test.mjs).
    Startet eine Änderung nur an der Datei nur das Tor, muss das Tor diesen Selbsttest mitlaufen lassen."""
    gate = _job_block(CI_YML.read_text(encoding="utf-8"), "prueftor")
    assert "node --test --test-reporter=dot scripts/check-bundle-budget.test.mjs" in gate


def test_doc_links_run_on_every_change_in_their_own_job():
    """Reine Doku startet keine Test-Jobs mehr (#2668). Dafür prüft der Job „Doku-Links“ bei jeder Änderung die
    Linkziele - auch Code-Dateien, die ein Web- oder App-PR umbenennt - und CI-Ergebnis wartet auf ihn."""
    text = CI_YML.read_text(encoding="utf-8")
    docs = _job_block(text, "docs")
    assert "python3 scripts/check-doc-links.py" in docs
    assert "needs:" not in docs and "needs.changes" not in docs
    assert "check-doc-links.py" not in _job_block(text, "backend-checks")
    result = _job_block(text, "ci-result")
    assert " docs," in result[result.index("needs:"):result.index("if:")]


def test_main_runs_the_changed_areas_and_everything_at_night():
    """Auf main laufen nach dem Merge die Bereiche wie im PR (Basis: voriger Stand von main). Nachts, von Hand und nach
    einem Force-Push läuft alles (#2668); der Nachtlauf verdrängt keinen wartenden Merge-Lauf."""
    text = CI_YML.read_text(encoding="utf-8")
    trigger = text[text.index("\non:"):text.index("\npermissions:")]
    assert 'cron: "30 1 * * *"' in trigger and "workflow_dispatch:" in trigger
    assert "github.event_name == 'schedule' && 'nacht' || github.ref" in text
    step = _job_block(text, "changes")
    assert "BASE_SHA: ${{ github.event.pull_request.base.sha || github.event.before }}" in step
    full = step[step.index("run: |"):step.index("--all")]
    for condition in ('"$EVENT_NAME" = "schedule"', '"$EVENT_NAME" = "workflow_dispatch"', '"$FORCED" = "true"',
                      '-z "$BASE_SHA"', '"0000000000000000000000000000000000000000"'):
        assert condition in full


def test_gate_keeps_the_comparison_of_main_fresh_on_every_main_run():
    """Das Prüftor vergleicht PRs mit dem letzten Ergebnis von main. Läuft es auf main nur bei Web-Änderungen, hält der
    Nachtlauf den Wert frisch - deshalb lädt jeder Lauf auf main ihn hoch, nicht nur ein Push."""
    gate = _job_block(CI_YML.read_text(encoding="utf-8"), "prueftor")
    upload = gate[gate.index("Upload the gate result of main"):]
    assert "github.event_name != 'pull_request' && github.ref == 'refs/heads/main'" in upload
    assert "name: prueftor-main" in upload


# ---------------------------------------------------------------- Release-PRs von release-please (#2668)

PACKAGE = {"name": "frontend", "version": "1.107.0", "private": True, "dependencies": {"react": "19.2.0"}}


def _git(repo, *args):
    subprocess.run(["git", "-c", "user.name=ci", "-c", "user.email=ci@example.test", "-c", "commit.gpgsign=false",
                    *args], cwd=repo, check=True, capture_output=True)


def _release_repo(tmp_path, *, version="1.108.0", manifest_version=None, package_change=None, extra=None):
    """Ein kleines Repo: main mit 1.107.0, darauf ein Zweig wie ein Release-PR. Gibt (base, head) zurück."""
    def write(path, text):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")

    _git(tmp_path, "init", "-q", "-b", "main")
    write(".release-please-manifest.json", json.dumps({".": "1.107.0"}))
    write("CHANGELOG.md", "# Changelog\n")
    write("frontend/package.json", json.dumps(PACKAGE, indent=2))
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "main")
    _git(tmp_path, "checkout", "-q", "-b", "release-please--branches--main--components--lionsquad-website")
    write(".release-please-manifest.json", json.dumps({".": manifest_version or version}))
    write("CHANGELOG.md", f"# Changelog\n\n## {version}\n\n- Neu\n")
    write("frontend/package.json", json.dumps({**PACKAGE, "version": version, **(package_change or {})}, indent=2))
    for path in extra or []:
        write(path, "x = 1\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", f"chore: Website {version} veröffentlichen")
    return "main", "HEAD"


def _areas_of_run(monkeypatch, capsys, repo, *extra_args):
    monkeypatch.chdir(repo)
    monkeypatch.setattr(areas.sys, "argv", ["ci-changed-areas.py", "--base", "main", "--head", "HEAD", *extra_args])
    assert areas.main() == 0
    return {line.split("=")[0] for line in capsys.readouterr().out.splitlines() if line.endswith("=true")}


def test_a_release_pr_that_only_changes_the_version_only_builds_the_web(tmp_path, monkeypatch, capsys):
    """Manifest, Changelog und die Versionszeile in frontend/package.json: nur der Job „Frontend“ (Bau mit der neuen
    Version). Doku-Links und Geheimnis-Scan laufen ohnehin; CI-Ergebnis wird grün."""
    _release_repo(tmp_path)
    assert _areas_of_run(monkeypatch, capsys, tmp_path, "--release-pr") == {"frontend_build"}


@pytest.mark.parametrize(
    "kwargs",
    [
        # Eine echte Paketänderung in derselben Datei: alles wie bei jedem PR.
        {"package_change": {"dependencies": {"react": "19.3.0"}}},
        {"package_change": {"scripts": {"build": "vite build --mode x"}}},
        # Eine Datei, die release-please nicht schreibt.
        {"extra": ["backend/server_extra.py"]},
        {"extra": ["frontend/src/App.jsx"]},
        # Manifest und package.json nennen verschiedene Versionen.
        {"manifest_version": "1.109.0"},
    ],
)
def test_a_release_pr_with_anything_else_runs_by_the_normal_rules(tmp_path, monkeypatch, capsys, kwargs):
    _release_repo(tmp_path, **kwargs)
    needed = _areas_of_run(monkeypatch, capsys, tmp_path, "--release-pr")
    assert needed == _areas_of_run(monkeypatch, capsys, tmp_path)
    # Das Manifest kennt keine Regel: wie bisher läuft dann alles.
    assert needed == ALL


def test_without_the_release_flag_the_same_change_runs_everything(tmp_path, monkeypatch, capsys):
    """Nur der Zweig von release-please aus diesem Repo bekommt --release-pr; jeder andere PR mit denselben Dateien
    läuft wie bisher ganz."""
    _release_repo(tmp_path)
    assert _areas_of_run(monkeypatch, capsys, tmp_path) == ALL


def test_ci_passes_the_release_flag_only_for_release_please_branches_of_this_repo():
    text = CI_YML.read_text(encoding="utf-8")
    step = _job_block(text, "changes")
    assert "HEAD_REF: ${{ github.head_ref }}" in step
    assert "SAME_REPO: ${{ github.event.pull_request.head.repo.full_name == github.repository }}" in step
    assert ('[ "$EVENT_NAME" = "pull_request" ] && [ "$SAME_REPO" = "true" ] && [[ "$HEAD_REF" == release-please--* ]]'
            in step)
    assert "frontend_build: ${{ steps.areas.outputs.frontend_build }}" in step
    assert "needs.changes.outputs.frontend_build == 'true'" in _job_block(text, "frontend")
    # Nur der Job „Frontend“ hängt an frontend_build - Tests, Browser und Tor laufen im Release-PR nicht.
    assert text.count("needs.changes.outputs.frontend_build") == 1


def test_markdown_starts_a_test_job_only_where_code_reads_it():
    """Jede Markdown-Datei, die ein Test oder Skript liest, steht in MARKDOWN_READERS oder liegt unter mobile/."""
    for path in areas.MARKDOWN_READERS:
        assert (REPO / path).is_file(), path
    assert areas.areas_for("docs/LIGA.md") == set()


# ---------------------------------------------------------------- Querverweise zwischen den Bereichen (#2668)

# Relative Pfade in JS/TS-Tests: Vitest liest von frontend/ aus ("../mobile/src/theme.ts"), Jest vom Testordner aus
# ("../../../frontend/src/lib/motion.js"). Ab dem Bereichsnamen ist der Pfad in beiden Fällen der Pfad im Repo.
JS_CROSS_PATH = re.compile(r"(?:\.\./)+((?:frontend|mobile|backend|docs)/[\w./-]+)")
# Pfade ab dem Repo-Stamm als ganzes Literal: path.join(repo, "backend/services/permissions.py").
JS_REPO_PATH = re.compile(r"""["'`]((?:frontend|mobile|backend|docs)/[\w./-]+)["'`]""")
# In Python-Tests: REPO / "frontend/src/lib/countries.json" oder parents[2] / "frontend" / "src" / "lib" / "x.json".
PY_CROSS_PATH = re.compile(r'/\s*"(frontend|mobile|docs)((?:/[^"{}\n]+)?)"((?:\s*/\s*"[^"{}\n]+")*)')
# Dateien im Repo-Stamm ab einem Namen für den Stamm: root / ".env.example", REPO / "docker-compose.yml".
PY_ROOT_PATH = re.compile(r'(?:\b(?:REPO|ROOT|REPO_ROOT|root|repo)\b|parents\[2\]\)?|BACKEND\.parent)'
                          r'\s*/\s*"([^"{}\n]+)"((?:\s*/\s*"[^"{}\n]+")*)')


def _readers():
    """(lesender Bereich, Testdatei) für alle Tests und Abgleich-Skripte, die Dateien anderer Bereiche lesen können."""
    for path in sorted((REPO / "frontend" / "src").rglob("*.test.*")):
        yield "frontend_unit", path
    for path in sorted((REPO / "mobile" / "src").rglob("*.test.*")):
        yield "mobile", path
    for path in sorted((REPO / "mobile" / "scripts").glob("*.*js")):
        yield "mobile", path
    for path in sorted((REPO / "backend" / "tests").rglob("*.py")):
        yield "backend", path


OWN_FOLDER = {"backend": "backend/", "frontend_unit": "frontend/", "mobile": "mobile/"}


def _cross_reads():
    found = set()
    for area, source in _readers():
        # Ohne Kommentarzeilen: Dort steht oft nur, wo das Gegenstück liegt („derselbe Fingerabdruck in …“).
        comment = "#" if area == "backend" else ("//", "*", "/*")
        text = "\n".join(line for line in source.read_text(encoding="utf-8").splitlines()
                         if not line.lstrip().startswith(comment))
        if area == "backend":
            targets = ["/".join([m.group(1) + m.group(2), *re.findall(r'"([^"]+)"', m.group(3))])
                       for m in PY_CROSS_PATH.finditer(text)]
            targets += ["/".join([m.group(1), *re.findall(r'"([^"]+)"', m.group(2))])
                        for m in PY_ROOT_PATH.finditer(text)]
        else:
            targets = JS_CROSS_PATH.findall(text) + JS_REPO_PATH.findall(text)
        for target in targets:
            # Nur echte Dateien: Ordner (rglob, Abgleich-Skripte) und zusammengesetzte Namen stehen oben als Fälle.
            if (REPO / target).is_file() and not target.startswith(OWN_FOLDER[area]):
                found.add((area, target, source.relative_to(REPO).as_posix()))
    return sorted(found)


def test_the_cross_read_scan_finds_the_known_references():
    """Der Wächter unten sieht die Querverweise, die es heute gibt - sonst prüfte er nichts."""
    reads = {(area, target) for area, target, _ in _cross_reads()}
    assert ("frontend_unit", "mobile/src/theme.ts") in reads
    assert ("frontend_unit", "backend/services/round_labels.py") in reads
    assert ("mobile", "frontend/src/lib/motion.js") in reads
    assert ("mobile", "frontend/e2e/fixtures/ffaGenerated.json") in reads
    assert ("backend", "frontend/src/lib/raceWeekendLeagues.json") in reads
    assert ("backend", "mobile/src/notifications/channels.ts") in reads
    assert ("backend", "frontend/nginx.conf") in reads
    # Ganze Pfade ab dem Repo-Stamm (path.join(repo, "backend/…")) und Dateien im Stamm (root / ".env.example").
    assert ("frontend_unit", "backend/services/permissions.py") in reads
    assert ("mobile", "backend/services/push_notifications.py") in reads
    assert ("backend", ".env.example") in reads
    # Kommentare zählen nicht: flakes.test.js nennt das Gegenstück der App nur.
    assert ("frontend_unit", "mobile/src/seasons/snow/flakes.test.ts") not in reads


def test_every_file_a_test_reads_from_another_area_starts_that_test():
    """Liest ein Test eine Datei eines anderen Bereichs, muss eine Änderung an ihr auch den Job des Tests starten -
    sonst bleibt ein Bruch bis zum nächsten PR im anderen Bereich unbemerkt. Fehlt einer: BACKEND_READS,
    WEB_UNIT_READS oder APP_READS in scripts/ci-changed-areas.py ergänzen."""
    missing = [f"{target} (gelesen von {source}) startet {area} nicht"
               for area, target, source in _cross_reads() if area not in areas.areas_for(target)]
    assert missing == []


def test_frontend_files_still_start_the_gate_through_the_frontend_area():
    assert "prueftor" not in areas.areas_for("frontend/src/pages/HomePage.jsx")
    assert "frontend" in areas.areas_for("frontend/motion-rules-allowlist.json")


def test_gate_comment_reports_not_run_when_the_result_is_missing():
    """Bricht das Tor per Zeitlimit ab, fehlt das Ergebnis-Artefakt (#2556). Der Kommentar-Job scheitert dann nicht am
    Herunterladen, sondern ersetzt den alten Kommentar (alte SHA) durch „nicht gelaufen“ mit dem aktuellen Stand."""
    job = _job_block(CI_YML.read_text(encoding="utf-8"), "prueftor-kommentar")
    download = job[job.index("actions/download-artifact"):job.index("- name: Create or update the gate comment")]
    assert "continue-on-error: true" in download
    assert "HEAD_SHA: ${{ github.event.pull_request.head.sha }}" in job
    assert "GATE_RESULT: ${{ needs.prueftor.result }}" in job
    assert "**Ergebnis: nicht gelaufen**" in job
    # Nur ein Artefakt mit der Marke in der ersten Zeile wird gepostet - sonst die Meldung „nicht gelaufen“.
    assert "grep -qx \"$marker\"" in job


# ---------------------------------------------------------------- Nachtlauf als Issue (#2668)

# Nachgestelltes gh als Shell-Funktion: schreibt jeden Aufruf mit, liefert das offene Issue und den letzten Kommentar.
FAKE_GH = r"""
gh() {
  printf '%s\n' "$*" >> "$GH_LOG"
  case "$1 $2" in
    "issue list") printf '%s' "$FAKE_OPEN" ;;
    "api "*) printf '%s' "$FAKE_LAST" ;;
    "issue view") printf '' ;;
    "issue create") case "$*" in *--milestone*) [ -z "$FAKE_NO_MILESTONE" ] || return 1 ;; esac ;;
  esac
}
"""


def _bash():
    """Bash zum Ausführen des Schritts - unter Windows Git Bash, nie die WSL-Bash aus System32."""
    git_bash = Path(r"C:\Program Files\Git\bin\bash.exe")
    if git_bash.is_file():
        return str(git_bash)
    found = shutil.which("bash")
    return None if not found or "system32" in found.lower() else found


def _night_script() -> str:
    job = _job_block(CI_YML.read_text(encoding="utf-8"), "nacht-meldung")
    lines = job.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "run: |") + 1
    return "\n".join(line[10:] for line in lines[start:])


def _night(tmp_path, result, open_issue="", last="", no_milestone="", ref="refs/heads/main"):
    bash = _bash()
    if bash is None:
        pytest.skip("keine Bash")
    log = tmp_path / "gh.log"
    log.write_text("", encoding="utf-8")
    script = tmp_path / "meldung.sh"
    script.write_text("set -e\n" + FAKE_GH + _night_script() + "\n", encoding="utf-8", newline="\n")
    env = {**os.environ, "GH_LOG": log.as_posix(), "FAKE_OPEN": open_issue, "FAKE_LAST": last,
           "FAKE_NO_MILESTONE": no_milestone, "RESULT": result, "RUN_URL": "https://example.test/lauf/1",
           "SHA": "abcdef1234567890", "REF": ref, "GH_REPO": "o/r", "MILESTONE": "Qualität: Performance, Tests und CI"}
    subprocess.run([bash, script.as_posix()], env=env, check=True, capture_output=True)
    return [line for line in log.read_text(encoding="utf-8").splitlines() if not line.startswith("issue list")]


def test_night_report_job_runs_only_for_the_nightly_run_and_is_not_required():
    text = CI_YML.read_text(encoding="utf-8")
    job = _job_block(text, "nacht-meldung")
    assert "needs: ci-result" in job
    assert "if: ${{ !cancelled() && github.event_name == 'schedule' }}" in job
    assert "issues: write" in job and "actions/checkout" not in job
    result = _job_block(text, "ci-result")
    assert "nacht-meldung" not in result
    # Dasselbe Muster wie die Liga-Abnahme: Labels, offenes Issue mit genau diesem Titel suchen.
    assert '--label testing --label bug --label "priority:P1"' in job
    assert 'gh issue list --state open --label testing --search "in:title \\"$title\\""' in job


def test_red_night_without_open_issue_creates_one(tmp_path):
    calls = _night(tmp_path, "failure")
    assert len(calls) == 1 and calls[0].startswith("issue create --title Nächtliche CI rot --label testing")
    assert "--milestone Qualität: Performance, Tests und CI" in calls[0] and "Commit abcdef123" in calls[0]


def test_red_night_creates_the_issue_without_milestone_when_it_is_missing(tmp_path):
    calls = _night(tmp_path, "failure", no_milestone="1")
    assert len(calls) == 2 and "--milestone" not in calls[1] and calls[1].startswith("issue create")


def test_red_night_comments_on_the_open_issue_once_per_commit(tmp_path):
    calls = _night(tmp_path, "failure", open_issue="42", last="rot (Commit 111111111)")
    assert calls[-1].startswith("issue comment 42 --body Der nächtliche volle CI-Lauf")
    assert not any(call.startswith("issue create") for call in calls)
    same = _night(tmp_path, "failure", open_issue="42", last="… Commit abcdef123 …")
    assert not any(call.startswith(("issue comment", "issue create")) for call in same)


def test_green_night_closes_the_open_issue_and_otherwise_does_nothing(tmp_path):
    calls = _night(tmp_path, "success", open_issue="42")
    assert calls == ["issue comment 42 --body Wieder grün am " + calls[0].split("am ", 1)[1], "issue close 42"]
    assert _night(tmp_path, "success") == []
