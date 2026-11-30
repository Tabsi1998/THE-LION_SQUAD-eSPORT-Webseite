import importlib.util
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
        ("frontend/Dockerfile", {"frontend", "container"}),
        ("mobile/app/index.tsx", {"mobile"}),
        # Aus der Web-Abzeichenkunst erzeugt die App ihre Motive - der App-Job prüft den Abgleich.
        ("frontend/src/components/achievements/motifs/play.jsx", {"frontend", "mobile", "container"}),
        ("frontend/src/components/achievements/materials.js", {"frontend", "mobile", "container"}),
        ("frontend/src/components/achievements/Badge.jsx", {"frontend", "container"}),
        # Gemeinsame Testfälle von Website und App (#1132, #1140) prüft auch der App-Job.
        ("frontend/src/lib/matchReport.cases.json", {"frontend", "mobile", "container"}),
        ("frontend/src/lib/matchReport.js", {"frontend", "container"}),
        # Die App bündelt die öffentliche FAQ samt Regeln (#2449) - der App-Job prüft den Abgleich.
        ("frontend/src/hilfe/fragen.json", {"frontend", "mobile", "container"}),
        ("frontend/src/hilfe/themen/turniere.json", {"frontend", "mobile", "container"}),
        ("frontend/src/hilfe/index.js", {"frontend", "mobile", "container"}),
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
        ("docker-compose.staging.yml", {"frontend", "container"}),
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


def test_markdown_starts_a_test_job_only_where_code_reads_it():
    """Jede Markdown-Datei, die ein Test oder Skript liest, steht in MARKDOWN_READERS oder liegt unter mobile/."""
    for path in areas.MARKDOWN_READERS:
        assert (REPO / path).is_file(), path
    assert areas.areas_for("docs/LIGA.md") == set()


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
