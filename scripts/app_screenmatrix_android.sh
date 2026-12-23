#!/usr/bin/env bash
# Screenmatrix der LionsAPP (#1021, docs/entwicklung/app-screenmatrix.md): spielt mobile/e2e/screenmatrix.yaml im
# Android-Emulator je Geräteprofil einmal durch - kleines und mittleres Telefon, Tablet, quer, Schrift 1,5 und 2,
# Kerbe mit Gestenleiste. Danach stellt es den Emulator zurück. Voraussetzung wie bei scripts/app_e2e_android.sh:
# Abnahme-Stand läuft, Emulator läuft, Debug-Build installiert, Metro zeigt auf den Stand. Nie gegen Produktion.
#
# Umgebung: ABNAHME_PROJECT, FRONTEND_PORT, ABNAHME_STATE wie beim Stand; APP_MATRIX_RESULTS (Bilder und Protokoll),
# APP_MATRIX_PROFILES (Auswahl, z. B. "telefon-360 schrift-2"), PYTHON (Python 3.11). Braucht maestro, adb und curl.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
export ABNAHME_PROJECT="${ABNAHME_PROJECT:-lsw-abnahme}"
export ABNAHME_STATE="${ABNAHME_STATE:-$ROOT/.local-testing/abnahme/state.json}"
WEB_URL="http://127.0.0.1:${FRONTEND_PORT:-23000}"
RESULTS="${APP_MATRIX_RESULTS:-$ROOT/.local-testing/abnahme/app-screenmatrix}"
PROFILES="${APP_MATRIX_PROFILES:-klein-320 telefon-360 tablet quer schrift-1_5 schrift-2 kerbe-gesten}"
CUTOUT="com.android.internal.display.cutout.emulation.tall"
GESTURES="com.android.internal.systemui.navbar.gestural"

curl --fail --silent "$WEB_URL/health" >/dev/null || { echo "Kein Abnahme-Stand unter $WEB_URL" >&2; exit 2; }
adb get-state >/dev/null || { echo "Kein Emulator verbunden (adb)" >&2; exit 2; }
"$PYTHON" "$ROOT/scripts/seed_abnahme.py"

read_state() {
  "$PYTHON" -c 'import json,sys; node=json.load(open(sys.argv[1], encoding="utf-8"))
for key in sys.argv[2].split("."): node=node[key]
print(node)' "$ABNAHME_STATE" "$1"
}
EMAIL="$(read_state accounts.member.email)"
PASSWORD="$(read_state accounts.member.password)"

# Alles zurück auf den Grundzustand des Emulators - nach jedem Profil und beim Abbruch.
reset_device() {
  adb shell wm size reset >/dev/null
  adb shell wm density reset >/dev/null
  adb shell settings put system font_scale 1.0 >/dev/null
  adb shell settings put system user_rotation 0 >/dev/null
  adb shell settings put system accelerometer_rotation 1 >/dev/null
  adb shell cmd overlay disable "$CUTOUT" >/dev/null 2>&1 || true
  adb shell cmd overlay disable "$GESTURES" >/dev/null 2>&1 || true
}
trap reset_device EXIT

# 360 dp = 1080 px bei Dichte 480; 320 dp = 720 px bei 360; Tablet 800 dp = 1600 px bei 320.
apply_profile() {
  case "$1" in
    klein-320) adb shell wm size 720x1280 && adb shell wm density 360 ;;
    telefon-360) adb shell wm size 1080x2280 && adb shell wm density 480 ;;
    tablet) adb shell wm size 1600x2560 && adb shell wm density 320 ;;
    quer)
      adb shell wm size 1080x2280 && adb shell wm density 480
      adb shell settings put system accelerometer_rotation 0
      adb shell settings put system user_rotation 1
      ;;
    schrift-1_5) adb shell wm size 1080x2280 && adb shell wm density 480 && adb shell settings put system font_scale 1.5 ;;
    schrift-2) adb shell wm size 1080x2280 && adb shell wm density 480 && adb shell settings put system font_scale 2.0 ;;
    kerbe-gesten)
      adb shell wm size 1080x2280 && adb shell wm density 480
      adb shell cmd overlay enable "$CUTOUT" || echo "Kerbe lässt sich in diesem Emulator nicht nachstellen" >&2
      adb shell cmd overlay enable "$GESTURES" || echo "Gestenleiste lässt sich in diesem Emulator nicht einschalten" >&2
      ;;
    *) echo "Unbekanntes Profil: $1" >&2; return 2 ;;
  esac
}

mkdir -p "$RESULTS"
{
  echo "Gerät: $(adb shell getprop ro.product.model | tr -d '\r'), Android $(adb shell getprop ro.build.version.release | tr -d '\r')"
  echo "App: $(adb shell dumpsys package at.lionsquad.app | grep -m1 versionName | tr -d ' \r')"
  echo "Stand: $(git -C "$ROOT" rev-parse --short HEAD)"
} >"$RESULTS/geraet.txt"

failed=()
for profile in $PROFILES; do
  reset_device
  apply_profile "$profile"
  sleep 3
  if ! maestro test --test-output-dir "$RESULTS/$profile" \
    -e PROFIL="$profile" -e EMAIL="$EMAIL" -e PASSWORD="$PASSWORD" \
    "$ROOT/mobile/e2e/screenmatrix.yaml"; then
    failed+=("$profile")
  fi
done

cat "$RESULTS/geraet.txt"
echo "Bilder und Protokoll: $RESULTS"
if [ "${#failed[@]}" -gt 0 ]; then
  echo "Nicht durchgelaufen: ${failed[*]}" >&2
  exit 1
fi
