"""Sicherheits-Audit der Backend-Pakete: pip-audit mit befristeten, begründeten Ausnahmen.

Grün gibt es nur für einen vollständig gelesenen Bericht. Eine Ausnahme braucht Paket, Ablaufdatum und Begründung
wie bei Website und App (scripts/dependency-audit-gate.cjs). Sie gilt nur, solange es keine korrigierte Version gibt:
Erscheint eine, ist das Audit wieder rot, und das Paket wird angehoben statt weiter ausgenommen.
"""
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

REQUIREMENTS = Path(__file__).resolve().parents[1] / "backend" / "requirements.txt"
EXCEPTIONS = {
    "GHSA-rr9w-vmjp-9cg9": {
        "package": "pillow",
        "until": "2027-02-28",
        "reason": "Absturz nur bei ImageMath-Division ganzer 32-Bit-Zahlen durch -1. Wir rechnen damit nur in "
                  "services/print_kit.py, mit Gleitkommazahlen aus 8-Bit-Farbkanälen.",
    },
}


def judge(report, today: date, exceptions=None):
    """Liefert (Fehler, Hinweise). Ein Bericht ohne erwarteten Aufbau ist ein Fehler, nie „keine Funde“."""
    exceptions = EXCEPTIONS if exceptions is None else exceptions
    dependencies = report.get("dependencies") if isinstance(report, dict) else None
    if not isinstance(dependencies, list) or not dependencies:
        return ["pip-audit lieferte keinen vollständigen Bericht"], []
    errors, notes, used = [], [], set()
    for dependency in dependencies:
        name = dependency.get("name")
        if "skip_reason" in dependency or not isinstance(dependency.get("vulns"), list):
            errors.append(f"{name}: nicht geprüft ({dependency.get('skip_reason', 'Bericht unvollständig')})")
            continue
        for vuln in dependency["vulns"]:
            ids = {vuln["id"], *vuln.get("aliases", [])}
            key = next((k for k in exceptions if k in ids and exceptions[k]["package"] == name.lower()), None)
            finding = f"{name} {dependency.get('version')}: {vuln['id']}"
            fixes = vuln.get("fix_versions") or []
            if key is None:
                errors.append(f"{finding}, behoben in: {', '.join(fixes) or 'noch keiner Version'}")
                continue
            used.add(key)
            if fixes:
                errors.append(f"{finding}: Ausnahme gilt nicht mehr, behoben in {', '.join(fixes)}")
            elif today > date.fromisoformat(exceptions[key]["until"]):
                errors.append(f"{finding}: Ausnahme ist am {exceptions[key]['until']} abgelaufen")
            else:
                notes.append(f"{finding}: ausgenommen bis {exceptions[key]['until']}. {exceptions[key]['reason']}")
    errors += [f"Ausnahme {key} wird nicht mehr gebraucht, bitte entfernen" for key in exceptions if key not in used]
    return errors, notes


def main() -> int:
    completed = subprocess.run([sys.executable, "-m", "pip_audit", "-r", str(REQUIREMENTS), "--format", "json"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        report = json.loads(completed.stdout)
    except ValueError:
        print(completed.stdout + completed.stderr)
        report = None
    errors, notes = judge(report, date.today())
    for line in notes:
        print("Hinweis:", line)
    for line in errors:
        print("Fehler:", line)
    if not errors:
        print("Backend-Audit bestanden")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
