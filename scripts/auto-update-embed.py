#!/usr/bin/env python3
"""Discord-Embed für eine Fehlermeldung des Auto-Updates (#3121).

Aufruf (durch scripts/auto-update.sh): auto-update-embed.py <Protokolldatei> <Ziel> <vorher> <Dauer-s> <Modus> <Wochentag> <Phase> [<letzte Fehlerzeile>]
Gibt den JSON-Körper für den Discord-Webhook aus. Der Grund wird aus den bekannten Fehlertexten von backup.sh,
backup-offsite-policy.sh, update.sh und docker abgeleitet, sonst aus der letzten Fehlerzeile (gekürzt, Pfade und
Adressen entfernt). Es steht nie ein Pfad zu einem Schlüssel oder ein Geheimnis im Text.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

BRAND = 0x23AAE1
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

# (Muster im Protokoll, Grund, Was tun) - die erste Übereinstimmung gewinnt.
KNOWN = [
    (r"BACKUP_REMOTE is empty",
     "Sicherung: Offsite-Ziel fehlt (BACKUP_REMOTE ist leer).",
     "BACKUP_REMOTE in der .env auf ein rclone-Ziel setzen (siehe BACKUP_RESTORE.md) oder bewusst BACKUP_REMOTE_OPTIONAL=true setzen."),
    (r"BACKUP_ENCRYPTION_PASSWORD_FILE",
     "Sicherung: Passwortdatei für die Verschlüsselung fehlt oder ist nicht lesbar.",
     "Passwortdatei anlegen bzw. Lesezugriff für root prüfen (BACKUP_ENCRYPTION_PASSWORD_FILE in der .env, siehe BACKUP_RESTORE.md)."),
    (r"Write pause (could not be started|did not return)|write pause|Schreibpause",
     "Sicherung: Die Schreibpause konnte nicht gestartet werden (Backend nicht bereit oder Pause läuft noch).",
     "Mit `docker compose ps` prüfen, ob das Backend läuft, kurz warten und das Update erneut starten."),
    (r"No space left|nicht genug Speicher|no space",
     "Zu wenig freier Speicher auf dem Server.",
     "Alte Docker-Images und Sicherungen aufräumen (docs/BETRIEB.md, „Freier Speicher“), dann erneut starten."),
    (r"Inventory (before|after) the dump failed",
     "Sicherung: Die Bestandsprüfung vor oder nach dem Dump ist fehlgeschlagen.",
     "Backend-Protokoll ansehen (`docker compose logs --tail 100 backend`), dann erneut starten."),
    (r"MongoDB service is not available",
     "Sicherung: Die Datenbank ist nicht erreichbar.",
     "Mit `docker compose ps` prüfen, ob `tls-mongodb` läuft, dann erneut starten."),
    (r"Uploads volume not found",
     "Sicherung: Das Upload-Volume wurde nicht gefunden.",
     "Compose-Projekt prüfen (`docker volume ls`), dann erneut starten."),
    (r"Missing required command",
     "Ein benötigtes Programm fehlt auf dem Server.",
     "Das fehlende Programm aus dem Protokoll nachinstallieren, dann erneut starten."),
]
GENERIC_ACTION = "Protokoll ansehen (letzte Zeilen unten im Journal: `journalctl -u tls-auto-update -n 50`), Ursache beheben, dann erneut starten."
RETRY = "`rm .deploy/failed-tag && scripts/auto-update.sh --now`"


def clean(text: str) -> str:
    text = ANSI.sub("", text)
    text = re.sub(r"https?://\S+", "<Adresse>", text)
    text = re.sub(r"(?<![\w<])/[^\s,;:)\"']+", "<Pfad>", text)  # nie Pfade (Schlüssel, Passwortdateien) zeigen
    return re.sub(r"\s+", " ", text).strip()


SECRET = re.compile(r"((?:pass(?:word|wd)?|token|secret|api[_-]?key|key)\s*[=:]?\s*)\S+", re.IGNORECASE)


def mask(text: str) -> str:
    return SECRET.sub(r"\1***", text)


def reason_for(log_text: str, last_line: str = "") -> tuple[str, str]:
    text = ANSI.sub("", log_text)
    for pattern, reason, action in KNOWN:
        if re.search(pattern, text, re.IGNORECASE):
            return reason, action
    # Fallback: die von failure_reason() in auto-update.sh gelieferte letzte Zeile (schon maskiert), nie eine rohe Logzeile.
    last = mask(clean(last_line))
    if last:
        return f"Unbekannter Fehler. Letzte Fehlerzeile: {last[:200]}", GENERIC_ACTION
    return "Unbekannter Fehler (das Protokoll nennt keine Fehlerzeile).", GENERIC_ACTION


def next_run(mode: str, weekday: str, now: datetime) -> str:
    """Nächster Lauf des Timers (04:00 Wien); weekly: nächster passender Tag."""
    names = {"mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6, "sun": 7}
    want = names.get(weekday.lower()[:3]) or (int(weekday) if weekday.isdigit() else None)
    for add in range(0, 9):
        day = (now + timedelta(days=add)).replace(hour=4, minute=0, second=0, microsecond=0)
        if day <= now:
            continue
        if mode == "weekly" and want and day.isoweekday() != want:
            continue
        return day.strftime("%d.%m.%Y um %H:%M")
    return "unbekannt"


def build(argv: list[str], now: datetime | None = None) -> dict:
    log_file, target, previous, duration, mode, weekday, phase = argv[:7]
    last_line = argv[7] if len(argv) > 7 else ""
    now = now or datetime.now(ZoneInfo("Europe/Vienna"))
    try:
        log_text = Path(log_file).read_text(encoding="utf-8", errors="replace")[-20000:]
    except OSError:
        log_text = ""
    reason, action = reason_for(log_text, last_line)
    secs = int(duration) if duration.isdigit() else 0
    dauer = f"{secs // 60} min {secs % 60} s" if secs >= 60 else f"{secs} s"
    state = "Die Seite lief unverändert weiter." if phase == "before" else "Die Seite wurde umgeschaltet."
    fields = [
        {"name": "Grund", "value": reason[:1000], "inline": False},
        {"name": "Was tun", "value": action[:1000], "inline": False},
        {"name": "Stand", "value": f"vorher `{previous}` → Ziel `{target}`\n{state}", "inline": True},
        {"name": "Dauer", "value": dauer, "inline": True},
        {"name": "Nächster Versuch",
         "value": f"Der Timer läuft wieder am {next_run(mode, weekday, now)}, probiert `{target}` aber erst nach "
                  f"einem neuen Release-Tag erneut. Sofort nach der Behebung: {RETRY}",
         "inline": False},
    ]
    return {
        "embeds": [{"title": f"🚨 Website-Update auf {target} abgebrochen", "color": BRAND, "fields": fields,
                    "footer": {"text": "THE LION SQUAD · Auto-Update"}}],
        "allowed_mentions": {"parse": []},
    }


if __name__ == "__main__":
    if len(sys.argv) < 8:
        sys.exit("Aufruf: auto-update-embed.py <Protokoll> <Ziel> <vorher> <Dauer> <Modus> <Wochentag> <before|after>")
    print(json.dumps(build(sys.argv[1:])))
