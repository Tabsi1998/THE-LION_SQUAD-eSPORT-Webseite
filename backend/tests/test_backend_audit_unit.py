"""Backend-Audit: Eine Ausnahme gilt nur befristet und nur, solange es keine korrigierte Version gibt."""
import importlib.util
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("backend_audit", ROOT / "scripts/backend-audit.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

EXCEPTIONS = {"GHSA-aaaa-bbbb-cccc": {"package": "pillow", "until": "2027-02-28", "reason": "Grund"}}
DAY = date(2027, 1, 1)


def report(name="pillow", vuln="GHSA-aaaa-bbbb-cccc", fixes=(), aliases=()):
    return {"dependencies": [
        {"name": "fastapi", "version": "1", "vulns": []},
        {"name": name, "version": "13.0.0", "vulns": [{"id": vuln, "fix_versions": list(fixes), "aliases": list(aliases)}]},
    ]}


def errors(data, day=DAY):
    return audit.judge(data, day, EXCEPTIONS)[0]


def test_exception_covers_only_its_finding():
    assert errors(report()) == []
    assert errors(report(vuln="CVE-1", aliases=["GHSA-aaaa-bbbb-cccc"])) == []
    assert any("GHSA-xxxx" in e for e in errors(report(vuln="GHSA-xxxx-xxxx-xxxx")))
    assert any("reportlab" in e for e in errors(report(name="reportlab")))


def test_exception_ends_with_the_fix_and_with_its_date():
    assert any("behoben in 13.0.1" in e for e in errors(report(fixes=["13.0.1"])))
    assert errors(report(), date(2027, 2, 28)) == []
    assert any("abgelaufen" in e for e in errors(report(), date(2027, 3, 1)))


def test_unused_exception_must_go():
    clean = {"dependencies": [{"name": "pillow", "version": "13.0.1", "vulns": []}]}
    assert any("nicht mehr gebraucht" in e for e in errors(clean))


@pytest.mark.parametrize("data", [None, {}, {"dependencies": []}, [], {"dependencies": [{"name": "x", "skip_reason": "weg"}]}])
def test_incomplete_report_is_never_green(data):
    assert audit.judge(data, DAY, {})[0]


def test_ci_and_local_check_use_the_same_audit():
    assert "python scripts/backend-audit.py" in (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "backend-audit.py" in (ROOT / "scripts/local_check.py").read_text(encoding="utf-8")
