#!/usr/bin/env bash
# THE LION SQUAD - automatisches Website-Update aus Release-Tags (#3021).
#
# Läuft als root über tls-auto-update.timer (täglich 04:00 Wien) und installiert NUR einen neueren Release-Tag
# vX.Y.Z aus dem Verlauf von origin/main - nie einen beliebigen Stand von main. Ablauf:
#   Prüfen (alte Version läuft) -> Backup -> Bauen (alte Version läuft) -> Umschalten -> Health-Check
#   -> bei Fehler nach dem Umschalten automatisch zurück (scripts/rollback-release.sh) -> Meldung.
# Anleitung, Schalter und Rückweg: UPDATE.md ("Automatische Updates") und docs/BETRIEB.md.
#
# Aufruf:  scripts/auto-update.sh            normaler Lauf (so ruft ihn der Timer)
#          scripts/auto-update.sh --check    nur anzeigen, was passieren würde; ändert nichts
#          scripts/auto-update.sh --now      Zeitplan (Tag der Woche) ignorieren; Pause gilt weiter
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

CHECK_ONLY=false
IGNORE_SCHEDULE=false
for arg in "$@"; do
  case "$arg" in
    --check) CHECK_ONLY=true ;;
    --now) IGNORE_SCHEDULE=true ;;
    *) echo "Unbekannte Option: $arg (erlaubt: --check, --now)" >&2; exit 2 ;;
  esac
done

log() { printf '%s auto-update: %s\n' "$(date '+%F %T')" "$*"; }

# Einstellungen: Datei des Betreibers (nur root schreibbar); ein Wert dort gilt sofort beim nächsten Lauf.
# Jeder Wert hat eine sichere Vorgabe.
CONF="${AUTO_UPDATE_CONF:-/etc/tls-arena/auto-update.conf}"
if [ -r "$CONF" ]; then
  set -a
  # shellcheck disable=SC1090
  . "$CONF"
  set +a
fi
MODE="${AUTO_UPDATE_MODE:-nightly}"                          # nightly | weekly | off
WEEKDAY="${AUTO_UPDATE_WEEKDAY:-sun}"                        # nur bei weekly: mon..sun oder 1..7
PAUSE_FILE="${AUTO_UPDATE_PAUSE_FILE:-/etc/tls-arena/auto-update.pause}"
WEBHOOK_FILE="${AUTO_UPDATE_WEBHOOK_FILE:-/etc/tls-arena/auto-update-webhook}"
ALLOW_MIGRATIONS="${AUTO_UPDATE_ALLOW_MIGRATIONS:-true}"     # false: Releases mit Migration nicht von selbst
MIN_FREE_MB="${AUTO_UPDATE_MIN_FREE_MB:-4096}"
BACKUP_WAIT_SECONDS="${AUTO_UPDATE_BACKUP_WAIT_SECONDS:-1800}"
BACKUP_DIR="${BACKUP_DIR:-/opt/tls-arena/backups}"
STATE_DIR="$ROOT/.deploy"
LOG_FILE="$STATE_DIR/auto-update.log"
PHASE_FILE="$STATE_DIR/update-phase"
mkdir -p "$STATE_DIR"

# Nur ein Lauf gleichzeitig (Timer und Handstart).
exec 9>"$STATE_DIR/auto-update.lock"
if ! flock -n 9; then
  log "Ein anderer Lauf ist aktiv - beende ohne Änderung."
  exit 0
fi

# ---------------------------------------------------------------------------------------------------------------
# Meldung: Journal immer, Discord-Webhook wenn die Datei da ist. Die Adresse steht nie in einer Ausgabe;
# ein Fehler beim Melden lässt den Lauf nie scheitern.
notify() {
  local level="$1" text="$2" icon
  case "$level" in
    ok) icon="✅" ;; warn) icon="⚠️" ;; *) icon="🚨" ;;
  esac
  log "[$level] $text"
  [ -r "$WEBHOOK_FILE" ] || return 0
  local url payload
  url="$(head -n1 "$WEBHOOK_FILE" | tr -d '[:space:]')"
  [ -n "$url" ] || return 0
  payload="$(python3 -c 'import json,sys; print(json.dumps({"content": sys.argv[1][:1900], "allowed_mentions": {"parse": []}}))' "${icon} Website-Update: ${text}")" || return 0
  curl -fsS -m 15 -H 'Content-Type: application/json' -d "$payload" "$url" >/dev/null 2>&1 || log "Meldung per Webhook fehlgeschlagen (nicht schlimm)."
}

# Grund eines Abbruchs für die Meldung: letzte Ausgabezeile des Protokolls ohne Farbcodes, gekürzt, Geheimnisse
# (password/token/secret/key=...) maskiert. Gilt für die Textmeldung und für das Embed.
failure_last_line() {
  sed 's/\x1b\[[0-9;]*m//g; s/^==> //' "$LOG_FILE" 2>/dev/null | grep -v '^[[:space:]]*$' | tail -n1 \
    | sed -E 's/((pass(word|wd)?|token|secret|api[_-]?key|key)[[:space:]]*[=:]?[[:space:]]*)[^[:space:]]+/\1***/Ig' \
    | cut -c1-300 || true
}

# Ein leeres BACKUP_REMOTE (Backup ohne Kopie außer Haus) bekommt zusätzlich den Weg zur Lösung.
failure_reason() {
  local last hint=""
  last="$(failure_last_line)"
  case "$last" in
    *BACKUP_REMOTE*) hint=" Das Backup wird absichtlich nicht ohne Kopie außer Haus gemacht, deshalb wurde NICHTS installiert. Lösung: Offsite-Ziel einrichten (BACKUP_RESTORE.md, \"Offsite-Kopie mit Nextcloud\") oder bewusst BACKUP_REMOTE_OPTIONAL=true setzen." ;;
  esac
  [ -n "$last" ] && printf ' Grund: %s%s' "$last" "$hint"
  return 0
}

# Abbruch als Embed mit Grund, Was tun und nächstem Versuch (#3121); der Webhook-Weg ist derselbe wie bei notify.
notify_failure_embed() {
  local text="$1" phase="$2" url payload
  log "[error] $text"
  [ -r "$WEBHOOK_FILE" ] || return 0
  url="$(head -n1 "$WEBHOOK_FILE" | tr -d '[:space:]')"
  [ -n "$url" ] || return 0
  payload="$(python3 scripts/auto-update-embed.py "$LOG_FILE" "$target_tag" "$previous_label" "$duration" "$MODE" "$WEEKDAY" "$phase" "$(failure_last_line)")" || { notify error "$text$(failure_reason)"; return 0; }
  curl -fsS -m 15 -H 'Content-Type: application/json' -d "$payload" "$url" >/dev/null 2>&1 || log "Meldung per Webhook fehlgeschlagen (nicht schlimm)."
}

# Einmal je Anlass melden (sonst jede Nacht dieselbe Nachricht): Marker in .deploy/.
notify_once() {
  local key="$1" level="$2" text="$3"
  [ -e "$STATE_DIR/notified-$key" ] && { log "$text"; return 0; }
  notify "$level" "$text"
  : > "$STATE_DIR/notified-$key"
}

env_val() {
  local key="$1" fallback="$2" value
  value="${!key:-}"
  [ -n "$value" ] || value="$(grep -E "^${key}=" .env 2>/dev/null | tail -n1 | cut -d= -f2- || true)"
  printf '%s' "${value:-$fallback}"
}
BACKEND_PORT="$(env_val BACKEND_PORT 8001)"
FRONTEND_PORT="$(env_val FRONTEND_PORT 3000)"

# Ist die laufende Seite gesund? Backend bereit, Frontend da, API über das Frontend erreichbar, Release-Prüfung.
healthy() {
  curl -fsS -m 10 "http://localhost:${BACKEND_PORT}/api/health/ready" >/dev/null 2>&1 || return 1
  curl -fsS -m 10 "http://localhost:${FRONTEND_PORT}/health" >/dev/null 2>&1 || return 1
  curl -fsS -m 10 "http://localhost:${FRONTEND_PORT}/api/health/ready" >/dev/null 2>&1 || return 1
  python3 scripts/check-web-update.py "http://localhost:${FRONTEND_PORT}" >/dev/null 2>&1 || return 1
}

human_duration() {
  local s="$1"
  if [ "$s" -ge 60 ]; then printf '%d min %d s' $((s / 60)) $((s % 60)); else printf '%d s' "$s"; fi
}

# ---------------------------------------------------------------------------------------------------------------
# 1. Schalter: Pause und Zeitplan.
if [ -e "$PAUSE_FILE" ]; then
  notify_once pause warn "Automatik pausiert (Datei ${PAUSE_FILE}). Es wird nichts installiert, bis die Datei gelöscht ist."
  exit 0
fi
rm -f "$STATE_DIR/notified-pause"

case "$MODE" in
  nightly) ;;
  weekly)
    if [ "$IGNORE_SCHEDULE" != "true" ]; then
      want="$(printf '%s' "$WEEKDAY" | tr '[:upper:]' '[:lower:]')"
      case "$want" in
        mon|1) want=1 ;; tue|2) want=2 ;; wed|3) want=3 ;; thu|4) want=4 ;; fri|5) want=5 ;; sat|6) want=6 ;; sun|7) want=7 ;;
        *) notify_once weekday warn "AUTO_UPDATE_WEEKDAY='${WEEKDAY}' ist ungültig (erlaubt: mon..sun oder 1..7). Nichts installiert."; exit 0 ;;
      esac
      today="$(TZ=Europe/Vienna date +%u)"
      if [ "$today" != "$want" ]; then
        log "Wöchentlicher Modus: heute (Tag ${today}) ist nicht der Update-Tag (${want}) - nichts zu tun."
        exit 0
      fi
    fi
    ;;
  off) log "AUTO_UPDATE_MODE=off - nichts zu tun."; exit 0 ;;
  *) notify_once mode warn "AUTO_UPDATE_MODE='${MODE}' ist ungültig (erlaubt: nightly, weekly, off). Nichts installiert."; exit 0 ;;
esac

# ---------------------------------------------------------------------------------------------------------------
# 2. Zielversion: der höchste Release-Tag vX.Y.Z (keine Vorversionen), der im Verlauf von origin/main liegt.
if [ -n "$(git status --porcelain)" ]; then
  notify_once dirty error "Der Checkout hat lokale Änderungen oder nicht versionierte Dateien - Update abgebrochen, Seite unverändert. Bitte prüfen: git status"
  exit 1
fi
git fetch --prune --force --tags origin main >/dev/null 2>&1 || { notify_once fetch warn "Konnte GitHub nicht erreichen (git fetch) - heute kein Update, Seite unverändert."; exit 0; }
rm -f "$STATE_DIR/notified-fetch" "$STATE_DIR/notified-dirty"

target_tag=""
while IFS= read -r candidate; do
  if git merge-base --is-ancestor "$candidate" origin/main 2>/dev/null; then
    target_tag="$candidate"
    break
  fi
done < <(git tag --list 'v*' | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | sort -Vr)
[ -n "$target_tag" ] || { log "Kein Release-Tag vX.Y.Z im Verlauf von origin/main gefunden - nichts zu tun."; exit 0; }

target_commit="$(git rev-parse --verify "${target_tag}^{commit}")"
previous_commit="$(git rev-parse HEAD)"
previous_branch="$(git rev-parse --abbrev-ref HEAD)"
previous_label="$(git describe --tags --exact-match HEAD 2>/dev/null || git rev-parse --short HEAD)"

if [ "$target_commit" = "$previous_commit" ]; then
  log "Aktuell: ${target_tag} läuft bereits."
  exit 0
fi
if git merge-base --is-ancestor "$target_commit" "$previous_commit"; then
  log "Der Server steht auf ${previous_label}, das ist neuer als ${target_tag} - nichts zu tun."
  exit 0
fi
if ! git merge-base --is-ancestor "$previous_commit" "$target_commit"; then
  notify_once "diverged-${target_tag}" warn "Der Server steht auf ${previous_label}, das nicht im Verlauf von ${target_tag} liegt. Die Automatik installiert nicht darüber - bitte von Hand entscheiden."
  exit 0
fi

if [ -e "$STATE_DIR/failed-tag" ] && [ "$(cat "$STATE_DIR/failed-tag")" = "$target_tag" ]; then
  log "${target_tag} ist schon einmal fehlgeschlagen und zurückgerollt worden - kein neuer Versuch, bis ein neuerer Tag erscheint (oder .deploy/failed-tag gelöscht wird)."
  exit 0
fi

migrations=false
if ! git diff --quiet "$previous_commit" "$target_commit" -- backend/services/migrations.py; then
  migrations=true
fi
if [ "$migrations" = "true" ] && [ "$ALLOW_MIGRATIONS" != "true" ]; then
  notify_once "migration-${target_tag}" warn "${target_tag} enthält Datenbank-Migrationen (AUTO_UPDATE_ALLOW_MIGRATIONS=false) - wird nicht von selbst installiert. Von Hand: scripts/deploy-release.sh ${target_tag}"
  exit 0
fi

log "Ziel: ${target_tag} (aktuell ${previous_label}), Migrationen: ${migrations}."
if [ "$CHECK_ONLY" = "true" ]; then
  log "--check: würde ${target_tag} installieren. Es wurde nichts verändert."
  exit 0
fi

# ---------------------------------------------------------------------------------------------------------------
# 3. Vorabprüfung - bei Fehlern bleibt alles unverändert und läuft weiter.
if ! command -v docker >/dev/null 2>&1; then
  notify_once docker error "Docker fehlt oder ist nicht erreichbar - Update ${target_tag} nicht gestartet."
  exit 1
fi
free_mb="$(df -Pm "$ROOT" | awk 'NR==2 {print $4}')"
if [ "${free_mb:-0}" -lt "$MIN_FREE_MB" ]; then
  notify_once "disk-${target_tag}" error "Zu wenig freier Speicher (${free_mb} MB, nötig ${MIN_FREE_MB} MB) - Update ${target_tag} nicht gestartet. Alte Docker-Images aufräumen: docs/BETRIEB.md, \"Freier Speicher\"."
  exit 1
fi
if command -v systemctl >/dev/null 2>&1; then
  waited=0
  while systemctl is-active --quiet tls-backup.service 2>/dev/null; do
    if [ "$waited" -ge "$BACKUP_WAIT_SECONDS" ]; then
      notify_once "backupwait-${target_tag}" warn "Das nächtliche Backup läuft noch - Update ${target_tag} auf morgen verschoben."
      exit 0
    fi
    sleep 30
    waited=$((waited + 30))
  done
fi
if ! healthy; then
  notify_once "unhealthy-${target_tag}" error "Die Seite ist schon VOR dem Update nicht gesund - ${target_tag} wird nicht installiert, nichts verändert. Bitte nachsehen: docker compose ps"
  exit 1
fi

# ---------------------------------------------------------------------------------------------------------------
# 4. Installieren: Backup, Bauen bei laufender alter Version, Umschalten, Prüfung (alles in scripts/deploy-release.sh
#    und update.sh). update.sh vermerkt in PHASE_FILE, wann es umschaltet - daran erkennt dieses Skript, ob die Seite
#    schon angefasst wurde.
started="$(date +%s)"
: > "$PHASE_FILE"
: > "$LOG_FILE"
chmod 600 "$LOG_FILE" "$PHASE_FILE" 2>/dev/null || true
log "Starte Update auf ${target_tag} (Protokoll: ${LOG_FILE})."
set +e
UPDATE_PHASE_FILE="$PHASE_FILE" bash scripts/deploy-release.sh "$target_tag" >>"$LOG_FILE" 2>&1
rc=$?
set -e
finished="$(date +%s)"
duration=$((finished - started))

phase_time() { awk -v p="$1" '$1 == p {print $2}' "$PHASE_FILE" | tail -n1; }
switched_at="$(phase_time switch)"
ready_at="$(phase_time ready)"
backup_file="$(find "$BACKUP_DIR" -maxdepth 1 -name 'tls_*.archive.gz.enc' -newermt "@${started}" 2>/dev/null | sort | tail -n1 | xargs -r basename || true)"
backup_note="${backup_file:+ Backup: ${backup_file}.}"

if [ "$rc" -eq 0 ] && healthy; then
  rm -f "$STATE_DIR/failed-tag"
  ab=""
  if [ -n "$switched_at" ] && [ -n "$ready_at" ]; then ab=" Umschaltung bis Seite wieder da: $(human_duration $((ready_at - switched_at)))."; fi
  notify ok "${target_tag} ist aktiv (vorher ${previous_label}). Gesamtdauer $(human_duration "$duration").${ab} Migrationen: $([ "$migrations" = "true" ] && echo ja || echo nein).${backup_note}"
  exit 0
fi

# ---------------------------------------------------------------------------------------------------------------
# 5. Fehler. Noch nicht umgeschaltet: nur den Checkout zurückstellen, die Seite lief die ganze Zeit.
log "Update auf ${target_tag} fehlgeschlagen (Code ${rc}). Letzte Zeilen des Protokolls:"
tail -n 15 "$LOG_FILE" | sed 's/^/    /' || true
printf '%s\n' "$target_tag" > "$STATE_DIR/failed-tag"

restore_checkout() {
  if [ "$previous_branch" != "HEAD" ] && git show-ref --verify --quiet "refs/heads/${previous_branch}"; then
    git switch -q "$previous_branch" 2>/dev/null || git switch -q --detach "$previous_commit"
  else
    git switch -q --detach "$previous_commit"
  fi
}

if [ -z "$switched_at" ]; then
  restore_checkout || true
  notify_failure_embed "Update auf ${target_tag} abgebrochen BEVOR umgeschaltet wurde (nach ${duration} s). Die Seite lief unverändert weiter, Stand: ${previous_label}. Kein weiterer Versuch für diesen Tag. Protokoll: ${LOG_FILE}." before
  exit 1
fi

# Umgeschaltet, aber die Prüfung schlug fehl. Ist die Seite lokal gesund (z. B. nur die öffentliche Cache-Prüfung
# meckert), hilft ein Rückweg nicht - er würde nur einen zweiten Ausfall verursachen.
if [ "$rc" -ne 0 ] && healthy; then
  notify warn "${target_tag} läuft und ist lokal gesund, aber eine Prüfung im Update schlug fehl (öffentlicher Cache/Proxy?). Kein Rückweg. Bitte ansehen: python3 scripts/check-web-update.py http://localhost:${FRONTEND_PORT} https://lionsquad.at"
  exit 1
fi

log "Seite nach dem Umschalten nicht gesund - Rückweg auf ${previous_label}."
rollback_started="$(date +%s)"
set +e
ROLLBACK_CONFIRM="$previous_commit" bash scripts/rollback-release.sh "$previous_commit" >>"$LOG_FILE" 2>&1
rb=$?
set -e
rollback_seconds=$(($(date +%s) - rollback_started))
if [ "$rb" -eq 0 ] && healthy; then
  notify warn "Update auf ${target_tag} FEHLGESCHLAGEN und automatisch zurückgerollt auf ${previous_label} (Rückweg $(human_duration "$rollback_seconds")). Die Seite läuft wieder. Datenbank-Migrationen werden nicht zurückgedreht: Migrationen im Release: $([ "$migrations" = "true" ] && echo ja || echo nein).${backup_note} Kein weiterer Versuch für diesen Tag. Protokoll: ${LOG_FILE}."
  exit 1
fi
notify error "Update auf ${target_tag} fehlgeschlagen UND der Rückweg auf ${previous_label} auch. DIE SEITE IST EVENTUELL AUS - bitte sofort von Hand eingreifen (UPDATE.md, \"Wenn nichts mehr geht\").${backup_note} Protokoll: ${LOG_FILE}."
exit 1
