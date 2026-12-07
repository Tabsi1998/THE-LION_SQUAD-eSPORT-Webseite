#!/usr/bin/env bash
# LionsAPP-Flow im Android-Emulator gegen den Abnahme-Stand (docs/entwicklung/abnahme-lokal.md, „App-Flow mit Maestro“).
# Voraussetzung: Stand läuft, Emulator läuft, Debug-Build installiert, Metro zeigt auf den Stand.
# Frisch geseedet wird hier selbst; Zugang und Turniername kommen aus der Stand-Datei.
#
# Umgebung: ABNAHME_PROJECT, FRONTEND_PORT, ABNAHME_STATE wie beim Stand; APP_E2E_RESULTS (Bilder und Protokoll),
# PYTHON (Python 3.11). Braucht maestro und curl im PATH.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
export ABNAHME_PROJECT="${ABNAHME_PROJECT:-lsw-abnahme}"
export ABNAHME_STATE="${ABNAHME_STATE:-$ROOT/.local-testing/abnahme/state.json}"
WEB_URL="http://127.0.0.1:${FRONTEND_PORT:-23000}"
RESULTS="${APP_E2E_RESULTS:-$ROOT/.local-testing/abnahme/app-e2e}"

curl --fail --silent "$WEB_URL/health" >/dev/null || { echo "Kein Abnahme-Stand unter $WEB_URL" >&2; exit 2; }
"$PYTHON" "$ROOT/scripts/seed_abnahme.py"

read_state() {
  "$PYTHON" -c 'import json,sys; node=json.load(open(sys.argv[1], encoding="utf-8"))
for key in sys.argv[2].split("."): node=node[key]
print(node)' "$ABNAHME_STATE" "$1"
}

# Maestro liest Texte als regulären Ausdruck - die Klammern im Turniernamen maskieren.
CUP="$(curl --fail --silent "$WEB_URL/api/tournaments/$(read_state tournaments.calendar_cup)" \
  | "$PYTHON" -c 'import json,re,sys; print(".*" + re.escape(json.load(sys.stdin)["title"].split("Abnahme ", 1)[-1]).replace("\\ ", " "))')"

mkdir -p "$RESULTS"
maestro test --test-output-dir "$RESULTS" \
  -e EMAIL="$(read_state accounts.member.email)" -e PASSWORD="$(read_state accounts.member.password)" -e CUP="$CUP" \
  "$ROOT/mobile/e2e/start-anmeldung.yaml"
echo "Bilder und Protokoll: $RESULTS"
