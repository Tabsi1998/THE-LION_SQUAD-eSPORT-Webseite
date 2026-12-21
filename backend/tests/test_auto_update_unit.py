"""Automatisches Website-Update (#3021): ``scripts/auto-update.sh`` installiert nur Release-Tags, wartet nie auf Docker
und rollt nach dem Umschalten bei einem Fehler zurück. Getestet wird mit einem echten Git-Verlauf in einem
Wegwerf-Ordner; ``docker``, ``curl`` und die beiden Deploy-Skripte sind Attrappen (kein Docker, kein Netz)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BASH = shutil.which("bash") if os.name != "nt" else r"C:\Program Files\Git\bin\bash.exe"
pytestmark = pytest.mark.skipif(
    os.name == "nt" or not BASH or not shutil.which("git") or not shutil.which("flock"),
    reason="braucht bash, git und flock (Linux)",
)

WEBHOOK = "https://discord.test/api/webhooks/geheim-123"

DEPLOY_STUB = r"""#!/usr/bin/env bash
set -euo pipefail
echo "deploy $1" >> "$STUB_LOG"
git switch -q --detach "$1"
case "${STUB_DEPLOY:-ok}" in
  fail_before) exit 1 ;;
  fail_offsite) printf '\033[1;31m==> BACKUP_REMOTE is empty in production: nur lokal\033[0m\n'; exit 1 ;;
  fail_after) echo "switch 100" >> "$UPDATE_PHASE_FILE"; touch .stub-unhealthy; exit 1 ;;
  *) echo "switch 100" >> "$UPDATE_PHASE_FILE"; echo "ready 112" >> "$UPDATE_PHASE_FILE" ;;
esac
"""
ROLLBACK_STUB = r"""#!/usr/bin/env bash
set -euo pipefail
echo "rollback $1" >> "$STUB_LOG"
[ "${ROLLBACK_CONFIRM:-}" = "$1" ] || { echo "ROLLBACK_CONFIRM fehlt" >&2; exit 9; }
[ "${STUB_ROLLBACK:-ok}" = "ok" ] || exit 1
git switch -q --detach "$1"
rm -f .stub-unhealthy
"""
CURL_STUB = r"""#!/usr/bin/env bash
for arg in "$@"; do
  case "$arg" in
    *discord.test*) printf '%s\n' "$*" >> "$STUB_WEBHOOK_LOG"; exit 0 ;;
  esac
done
[ -e "$PWD/.stub-unhealthy" ] && exit 22
exit 0
"""


def git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.test"}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


class Server:
    def __init__(self, tmp: Path):
        self.origin = tmp / "origin"
        self.dir = tmp / "server"
        self.bin = tmp / "bin"
        self.conf = tmp / "auto-update.conf"
        self.pause = tmp / "pause"
        self.webhook_file = tmp / "webhook"
        self.log = tmp / "stub.log"
        self.webhook_log = tmp / "webhook.log"
        self.webhook_file.write_text(WEBHOOK + "\n")
        for path in (self.log, self.webhook_log):
            path.write_text("")
        self.origin.mkdir()
        git(self.origin, "init", "-q", "-b", "main")
        (self.origin / ".gitignore").write_text(".deploy/\n.stub-unhealthy\n")
        (self.origin / "backend/services").mkdir(parents=True)
        (self.origin / "backend/services/migrations.py").write_text("MIGRATIONS = []\n")
        self.commit("start", "v1.0.0")
        git(tmp, "clone", "-q", str(self.origin), str(self.dir))
        (self.dir / "scripts").mkdir()
        shutil.copy(ROOT / "scripts" / "auto-update.sh", self.dir / "scripts" / "auto-update.sh")
        shutil.copy(ROOT / "scripts" / "auto-update-embed.py", self.dir / "scripts" / "auto-update-embed.py")
        (self.dir / "scripts" / "check-web-update.py").write_text("import sys\nsys.exit(0)\n")
        for name, body in (("deploy-release.sh", DEPLOY_STUB), ("rollback-release.sh", ROLLBACK_STUB)):
            (self.dir / "scripts" / name).write_text(body)
        # Skripte gehören nicht in den Verlauf des Servers, sonst wäre der Checkout "verändert".
        (self.dir / ".git" / "info" / "exclude").write_text("scripts/\n")
        self.bin.mkdir()
        for name, body in (("curl", CURL_STUB), ("docker", "#!/usr/bin/env bash\nexit 0\n"),
                           ("systemctl", "#!/usr/bin/env bash\nexit 3\n")):
            (self.bin / name).write_text(body)
            (self.bin / name).chmod(0o755)

    def commit(self, message: str, tag: str | None = None, migration: bool = False) -> str:
        marker = self.origin / "marker.txt"
        marker.write_text(message)
        if migration:
            (self.origin / "backend/services/migrations.py").write_text(f"MIGRATIONS = ['{message}']\n")
        git(self.origin, "add", "-A")
        git(self.origin, "commit", "-q", "-m", message)
        if tag:
            git(self.origin, "tag", tag)
        return git(self.origin, "rev-parse", "HEAD")

    def head(self) -> str:
        return git(self.dir, "rev-parse", "HEAD")

    def run(self, *args: str, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        env = {
            **os.environ,
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "AUTO_UPDATE_CONF": str(self.conf),
            "AUTO_UPDATE_PAUSE_FILE": str(self.pause),
            "AUTO_UPDATE_WEBHOOK_FILE": str(self.webhook_file),
            "AUTO_UPDATE_MIN_FREE_MB": "1",
            "BACKUP_DIR": str(self.dir / "backups"),
            "STUB_LOG": str(self.log),
            "STUB_WEBHOOK_LOG": str(self.webhook_log),
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.test",
            **(extra_env or {}),
        }
        return subprocess.run([BASH, "scripts/auto-update.sh", *args], cwd=self.dir, env=env,
                              capture_output=True, text=True, timeout=120)

    def calls(self) -> list[str]:
        return [line for line in self.log.read_text().splitlines() if line]

    def messages(self) -> str:
        """Der Text aller gesendeten Meldungen (der Webhook bekommt JSON, Umlaute und Symbole maskiert)."""
        texts = []
        for line in self.webhook_log.read_text().splitlines():
            payload = line.split(" -d ", 1)[1].rsplit(" https://", 1)[0]
            body = json.loads(payload)
            if "embeds" in body:  # Abbrüche kommen als Embed (#3121): Titel und alle Felder
                for embed in body["embeds"]:
                    texts.append(embed["title"] + "\n" + "\n".join(f"{f['name']}: {f['value']}" for f in embed["fields"]))
            else:
                texts.append(body["content"])
        return "\n".join(texts)


@pytest.fixture()
def server(tmp_path):
    return Server(tmp_path)


def test_installs_the_newest_release_tag_and_reports_version_and_duration(server):
    server.commit("zwei", "v1.1.0")
    server.commit("drei", "v1.2.0-rc1")  # Vorversion: nie installieren
    server.commit("nur main, ohne Tag")
    result = server.run()
    assert result.returncode == 0, result.stdout + result.stderr
    assert server.calls() == ["deploy v1.1.0"]
    assert server.head() == git(server.origin, "rev-parse", "v1.1.0^{commit}")
    message = server.messages()
    assert "v1.1.0 ist aktiv" in message and "vorher v1.0.0" in message
    assert "Umschaltung bis Seite wieder da: 12 s" in message
    assert WEBHOOK not in result.stdout + result.stderr  # die Adresse steht nie im Journal


def test_does_nothing_when_the_server_already_runs_the_newest_tag(server):
    result = server.run()
    assert result.returncode == 0
    assert server.calls() == []
    assert server.messages() == ""


def test_never_installs_a_tag_that_is_not_in_the_history_of_main(server):
    git(server.origin, "checkout", "-q", "-b", "fremd")
    server.commit("fremder Zweig", "v9.9.9")
    git(server.origin, "checkout", "-q", "main")
    assert server.run().returncode == 0
    assert server.calls() == []


def test_pause_file_stops_everything_and_reports_only_once(server):
    server.commit("zwei", "v1.1.0")
    server.pause.write_text("")
    assert server.run().returncode == 0
    assert server.run().returncode == 0
    assert server.calls() == []
    assert server.messages().count("pausiert") == 1
    server.pause.unlink()
    assert server.run().returncode == 0
    assert server.calls() == ["deploy v1.1.0"]


def test_check_only_changes_nothing(server):
    server.commit("zwei", "v1.1.0")
    before = server.head()
    result = server.run("--check")
    assert result.returncode == 0 and "v1.1.0" in result.stdout
    assert server.calls() == [] and server.head() == before


def vienna_weekday() -> int:
    """Der Wochentag, den das Skript sieht: ``date`` der Shell, nicht die Python-Uhr. Die Zeitreise-Probe (#775) stellt
    nur die Python-Uhr vor, ``date`` läuft weiter - ein Python-Wochentag stimmt dann nicht mehr mit dem des Skripts."""
    out = subprocess.run([BASH, "-c", "TZ=Europe/Vienna date +%u"], capture_output=True, text=True, check=True)
    return int(out.stdout.strip())


def test_weekly_mode_waits_for_its_weekday_and_now_overrides_it(server):
    server.commit("zwei", "v1.1.0")
    today = vienna_weekday()
    other = str(today % 7 + 1)
    env = {"AUTO_UPDATE_MODE": "weekly", "AUTO_UPDATE_WEEKDAY": other}
    assert server.run(extra_env=env).returncode == 0
    assert server.calls() == []
    assert server.run(extra_env={**env, "AUTO_UPDATE_WEEKDAY": str(today)}).returncode == 0
    assert server.calls() == ["deploy v1.1.0"]


def test_weekly_now_ignores_the_weekday(server):
    server.commit("zwei", "v1.1.0")
    today = vienna_weekday()
    env = {"AUTO_UPDATE_MODE": "weekly", "AUTO_UPDATE_WEEKDAY": str(today % 7 + 1)}
    assert server.run("--now", extra_env=env).returncode == 0
    assert server.calls() == ["deploy v1.1.0"]


def test_mode_off_does_nothing(server):
    server.commit("zwei", "v1.1.0")
    assert server.run(extra_env={"AUTO_UPDATE_MODE": "off"}).returncode == 0
    assert server.calls() == []


def test_release_with_migration_waits_for_hand_work_when_not_allowed(server):
    server.commit("migration", "v1.1.0", migration=True)
    env = {"AUTO_UPDATE_ALLOW_MIGRATIONS": "false"}
    assert server.run(extra_env=env).returncode == 0
    assert server.calls() == []
    assert "Migrationen" in server.messages()
    server.run(extra_env=env)
    assert server.messages().count("Migrationen") == 1  # nur einmal gemeldet
    assert server.run().returncode == 0  # erlaubt: jetzt installiert
    assert server.calls() == ["deploy v1.1.0"]
    assert "Migrationen: ja" in server.messages()


def test_unhealthy_site_is_not_touched(server):
    server.commit("zwei", "v1.1.0")
    (server.dir / ".stub-unhealthy").write_text("")
    result = server.run()
    assert result.returncode == 1
    assert server.calls() == []
    assert "VOR dem Update nicht gesund" in server.messages()


def test_dirty_checkout_is_not_touched(server):
    server.commit("zwei", "v1.1.0")
    (server.dir / "marker.txt").write_text("von Hand geändert")
    assert server.run().returncode == 1
    assert server.calls() == []
    assert "lokale Änderungen" in server.messages()


def test_failure_before_the_switch_restores_the_checkout_and_tries_a_tag_only_once(server):
    server.commit("zwei", "v1.1.0")
    before = server.head()
    result = server.run(extra_env={"STUB_DEPLOY": "fail_before"})
    assert result.returncode == 1
    assert server.calls() == ["deploy v1.1.0"]  # kein Rollback: die Seite wurde nie angefasst
    assert server.head() == before
    assert git(server.dir, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    message = server.messages()
    assert "abgebrochen" in message and "Grund:" in message and "Was tun:" in message and "Nächster Versuch:" in message
    assert server.run().returncode == 0  # nicht jede Nacht derselbe Fehlversuch
    assert server.calls() == ["deploy v1.1.0"]
    server.commit("drei", "v1.2.0")
    assert server.run().returncode == 0  # ein neuerer Tag bekommt wieder einen Versuch
    assert server.calls() == ["deploy v1.1.0", "deploy v1.2.0"]


def test_failure_before_the_switch_names_the_reason_for_an_empty_offsite_target(server):
    server.commit("zwei", "v1.1.0")
    result = server.run(extra_env={"STUB_DEPLOY": "fail_offsite"})
    assert result.returncode == 1
    messages = server.messages()
    assert "Grund: Sicherung: Offsite-Ziel fehlt" in messages
    assert "BACKUP_REMOTE_OPTIONAL=true" in messages
    assert "\x1b" not in messages


def test_failure_after_the_switch_rolls_back_to_the_previous_commit(server):
    server.commit("zwei", "v1.1.0")
    before = server.head()
    result = server.run(extra_env={"STUB_DEPLOY": "fail_after"})
    assert result.returncode == 1, result.stdout
    assert server.calls() == ["deploy v1.1.0", f"rollback {before}"]
    assert server.head() == before
    assert "zurückgerollt auf v1.0.0" in server.messages()
    assert server.run().returncode == 0 and len(server.calls()) == 2  # kein zweiter Versuch mit dem Tag


def test_failed_rollback_is_reported_loudly(server):
    server.commit("zwei", "v1.1.0")
    result = server.run(extra_env={"STUB_DEPLOY": "fail_after", "STUB_ROLLBACK": "fail"})
    assert result.returncode == 1
    assert "Rückweg" in server.messages() and "EVENTUELL AUS" in server.messages()


def test_healthy_site_after_a_failed_check_is_not_rolled_back(server):
    """Schlägt nur eine Prüfung im Update fehl (z. B. öffentlicher Cache), die Seite ist aber gesund: kein zweiter Ausfall."""
    server.commit("zwei", "v1.1.0")
    (server.dir / "scripts" / "deploy-release.sh").write_text(
        DEPLOY_STUB.replace("touch .stub-unhealthy; ", ""))
    result = server.run(extra_env={"STUB_DEPLOY": "fail_after"})
    assert result.returncode == 1
    assert server.calls() == ["deploy v1.1.0"]
    assert "kein rückweg" in server.messages().lower()


def test_systemd_units_run_at_four_vienna_time_and_never_catch_up_at_midday():
    timer = (ROOT / "deploy/systemd/tls-auto-update.timer").read_text(encoding="utf-8")
    service = (ROOT / "deploy/systemd/tls-auto-update.service").read_text(encoding="utf-8")
    assert "OnCalendar=*-*-* 04:00:00 Europe/Vienna" in timer
    assert "Persistent=false" in timer
    assert "scripts/auto-update.sh" in service and "Type=oneshot" in service


def test_update_sh_reports_its_phases_for_the_automation():
    text = (ROOT / "update.sh").read_text(encoding="utf-8")
    for phase in ("phase build", "phase switch", "phase ready"):
        assert phase in text
    assert text.index("phase build") < text.index("docker compose build") < text.index("phase switch") < text.index(
        "up -d --force-recreate")


def _embed(tmp_path, log_text, **kw):
    import importlib.util
    from datetime import datetime
    from zoneinfo import ZoneInfo
    spec = importlib.util.spec_from_file_location("auto_update_embed", ROOT / "scripts" / "auto-update-embed.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    log = tmp_path / "log"
    log.write_text(log_text)
    now = datetime(2026, 12, 16, 9, 0, tzinfo=ZoneInfo("Europe/Vienna"))
    body = mod.build([str(log), "v1.2.3", "v1.2.2", "42", kw.get("mode", "nightly"), "sun", "before"] + ([kw["last"]] if "last" in kw else []), now=now)
    return {f["name"]: f["value"] for f in body["embeds"][0]["fields"]}, body


@pytest.mark.parametrize("log_text,grund", [
    ("==> BACKUP_REMOTE is empty in production: x", "Offsite-Ziel fehlt"),
    ("==> Encrypted backups require readable BACKUP_ENCRYPTION_PASSWORD_FILE=/root/geheim.key", "Passwortdatei"),
    ("==> Write pause could not be started (exit 1: {})", "Schreibpause"),
    ("tar: write error: No space left on device", "Speicher"),
])
def test_embed_names_the_known_reasons_without_paths(tmp_path, log_text, grund):
    fields, body = _embed(tmp_path, log_text)
    assert grund in fields["Grund"]
    assert fields["Was tun"]
    assert "17.12.2026 um 04:00" in fields["Nächster Versuch"] and "(04:00)" not in fields["Nächster Versuch"]
    assert "/root" not in json.dumps(body) and "geheim" not in json.dumps(body)
    assert body["embeds"][0]["color"] == 0x23AAE1


def test_embed_falls_back_to_a_shortened_last_error_line_without_paths(tmp_path):
    last = "ERROR: kaputt bei /etc/tls/secret.key https://x.example/t " + "x" * 400
    fields, _ = _embed(tmp_path, "ok\n" + last, last=last)
    assert fields["Grund"].startswith("Unbekannter Fehler") and len(fields["Grund"]) < 260
    assert "/etc" not in fields["Grund"] and "https://" not in fields["Grund"]


def test_embed_weekly_mode_names_the_next_weekday(tmp_path):
    fields, _ = _embed(tmp_path, "x", mode="weekly")
    assert "20.12.2026" in fields["Nächster Versuch"]  # Sonntag


def test_embed_fallback_masks_secrets_and_never_shows_a_raw_log_line(tmp_path):
    line = "login failed: password hunter2 token=abc123 api_key: zzz"
    fields, body = _embed(tmp_path, "ok\n" + line, last=line)
    dump = json.dumps(body)
    assert "hunter2" not in dump and "abc123" not in dump and "zzz" not in dump and "***" in fields["Grund"]
    # ohne von der Shell gelieferte Zeile kommt nie eine rohe Logzeile ins Embed
    fields, body = _embed(tmp_path, "ok\n" + line)
    assert "hunter2" not in json.dumps(body)
