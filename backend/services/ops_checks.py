"""Auto-Checks für den Betrieb (#265).

Alle fünf Minuten prüft der Scheduler, was im Betrieb still kaputtgehen
kann: Datenbank-Latenz, freier Speicher, Upload-Volume, Mail-Warteschlange,
Änderungsstrom, fehlende Bildvarianten, offene Fehlergruppen, Scheduler,
eindeutige Indizes (#1043) und die Nacharbeit gescheiterter Dateilöschungen (#1046).
Jede Prüfung ergibt eine Ampel (ok, warn, crit) mit einem Wert und einem
Satz; ein Lauf wird sieben Tage aufgehoben. Die Tageszentrale zeigt die
schlechteste Ampel, Admin → Betrieb → Checks die Einzelheiten.

Die Bewertung ist von der Messung getrennt (``rate_*``), damit Tests die
Schwellen prüfen können, ohne eine Platte vollzuschreiben.
"""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

from models import new_id, now_utc
from services.image_variants import VARIANT_DIR_NAME, is_resizable
from storage import PUBLIC_UPLOAD_DIR, UPLOAD_DIR

logger = logging.getLogger(__name__)

STATUS_ORDER = {"ok": 0, "warn": 1, "crit": 2}
HISTORY_DAYS = 7
CHECK_INTERVAL_MINUTES = 5
# „Jetzt neu prüfen“ (#2447): höchstens so oft je Minute und Person - ein Lauf prüft Platte, Uploads und Bilder.
RUN_NOW_LIMIT_PER_MINUTE = 3

DB_WARN_MS = 250
DB_CRIT_MS = 1000
DISK_WARN_PCT = 15.0
DISK_CRIT_PCT = 5.0
MAIL_CRIT_BACKLOG = 20
STREAM_WARN_HOURS = 48.0
TWITCH_STALE_MINUTES = 15.0
DOLIBARR_STALE_MINUTES = 60.0
VARIANTS_WARN_MISSING = 50
VARIANT_SCAN_LIMIT = 5000
VARIANT_PROBE_WIDTH = 400
# Handlungsanweisungen (#2080): Was gelb bzw. rot heißt und was hilft - so, wie es in docs/BETRIEB.md steht.
DISK_ACTION = ("Platz schaffen am Server: alte Docker-Images und Build-Cache löschen (docker image prune -a und docker builder prune "
               "- entfernt nur, was kein Container nutzt), alte Backups und Logs prüfen; verwaiste Uploads zeigt "
               "docker compose exec backend python3 scripts/uploads-inventory.py (liest nur), große Dateien Admin → Medien. "
               "Nie docker compose down -v.")
DISK_ACTION_CRIT = "Sofort handeln: unter 5 % frei scheitern Uploads, Backups und Datenbank."
VARIANTS_ACTION = ("Breite Bilder ohne 400er-Fassung. Die Website baut eine fehlende Fassung beim ersten Aufruf des Bildes selbst; "
                   "ein Knopf zum Nacherzeugen fehlt noch. Bleibt die Zahl hoch: die Checks Upload-Volume (beschreibbar?) und "
                   "Freier Speicher ansehen und im Backend-Log nach [media] suchen; Überblick mit "
                   "docker compose exec backend python3 scripts/media-report.py (liest nur).")
UPLOAD_SCAN_LIMIT = 200_000
# Besucher-Adresse (#941): unter so vielen Sitzungen am Tag sagt eine gemeinsame Adresse nichts.
CLIENT_IP_MIN_SESSIONS = 5
# Die Netze von Cloudflare (cloudflare.com/ips, Stand Oktober 2026) - eine Sitzung von dort ist der Proxy, kein Besucher.
CLOUDFLARE_NETS = tuple(ipaddress.ip_network(net) for net in (
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18", "108.162.192.0/18",
    "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17", "162.158.0.0/15", "104.16.0.0/13",
    "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
    "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32", "2405:8100::/32", "2a06:98c0::/29", "2c0f:f248::/32",
))


# ---------------------------------------------------------------- Bewertung

def worst_status(statuses: list[str] | tuple[str, ...]) -> str:
    worst = "ok"
    for status in statuses:
        if STATUS_ORDER.get(status, 0) > STATUS_ORDER[worst]:
            worst = status
    return worst


def rate_database(latency_ms: float | None) -> str:
    if latency_ms is None:
        return "crit"
    if latency_ms >= DB_CRIT_MS:
        return "crit"
    if latency_ms >= DB_WARN_MS:
        return "warn"
    return "ok"


def rate_disk(free_pct: float | None) -> str:
    if free_pct is None:
        return "crit"
    if free_pct < DISK_CRIT_PCT:
        return "crit"
    if free_pct < DISK_WARN_PCT:
        return "warn"
    return "ok"


def rate_mail(counts: dict | None, due_pending: int = 0, stale_sending: int = 0) -> str:
    counts = counts or {}
    if int(stale_sending or 0) > 0 or int(due_pending or 0) >= MAIL_CRIT_BACKLOG:
        return "crit"
    if int(counts.get("failed") or 0) > 0:
        return "warn"
    return "ok"


def rate_stream(age_hours: float | None) -> str:
    # Kein Ereignis ist kein Fehler - nachts passiert nichts. Erst nach zwei
    # Tagen Stille lohnt ein Blick, ob der Strom überhaupt noch läuft.
    if age_hours is None:
        return "ok"
    return "warn" if age_hours > STREAM_WARN_HOURS else "ok"


def rate_twitch(state: dict | None, age_minutes: float | None) -> str:
    # Nie eingerichtet oder bewusst aus ist kein Alarm. Eingerichtet und
    # trotzdem ohne Ergebnis heißt: die Startseite zeigt keine Streams (#310).
    state = state or {}
    if state.get("reason") in ("not_configured", "disabled"):
        return "ok"
    if not state:
        return "ok"
    if not state.get("ok"):
        return "warn"
    if age_minutes is None or age_minutes > TWITCH_STALE_MINUTES:
        return "warn"
    return "ok"


def rate_dolibarr(mode: str, state: dict | None, age_minutes: float | None) -> str:
    # Aus ist kein Alarm. Live ohne frischen Stand heißt: Mitgliedschaften und
    # Vereinsrechte laufen auf altem Wissen - nach 48 h ruhen die Rechte ganz.
    if mode == "off" or not state:
        return "ok"
    if not state.get("ok"):
        return "crit" if mode == "live" and (age_minutes is None or age_minutes > 24 * 60) else "warn"
    if age_minutes is None or age_minutes > DOLIBARR_STALE_MINUTES:
        return "warn"
    return "ok"


def rate_variants(missing: int) -> str:
    return "warn" if int(missing or 0) > VARIANTS_WARN_MISSING else "ok"


def rate_error_groups(open_groups: int, new_5xx_last_hour: int) -> str:
    if int(new_5xx_last_hour or 0) > 0:
        return "crit"
    if int(open_groups or 0) > 0:
        return "warn"
    return "ok"


def rate_client_ip(sessions: int, addresses: int, proxied: int) -> str:
    """Gelb, wenn der Server statt der Besucher den Proxy sieht (#941): alle Sitzungen eines Tages von einer einzigen
    Adresse oder ausschließlich aus privaten Netzen bzw. denen von Cloudflare. Dann gilt jede Bremse je Adresse
    (Registrierung, Passwort vergessen, Zwei-Faktor) für alle gemeinsam."""
    sessions = int(sessions or 0)
    if sessions < CLIENT_IP_MIN_SESSIONS:
        return "ok"
    if int(addresses or 0) <= 1 or int(proxied or 0) >= sessions:
        return "warn"
    return "ok"


def behind_proxy(address: str | None) -> bool:
    """Eine Adresse, die kein Besucher hat: privat (Proxy im eigenen Netz, Docker) oder aus den Netzen von Cloudflare."""
    try:
        ip = ipaddress.ip_address(str(address or "").strip())
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or any(ip.version == net.version and ip in net for net in CLOUDFLARE_NETS)


def result(key: str, label: str, status: str, value: str, detail: str = "") -> dict:
    return {"key": key, "label": label, "status": status if status in STATUS_ORDER else "crit", "value": value, "detail": detail}


def failed(key: str, label: str, exc: BaseException) -> dict:
    logger.warning("[ops] check %s failed: %s", key, exc)
    return result(key, label, "crit", "Prüfung fehlgeschlagen", type(exc).__name__)


# ---------------------------------------------------------------- Messungen

async def check_database(db) -> dict:
    label = "Datenbank"
    started = time.perf_counter()
    try:
        try:
            await db.command("ping")
        except (NotImplementedError, TypeError, AttributeError):
            # Die In-Memory-Datenbank der Tests kennt kein ping; ein Lesen tut es auch.
            await db.list_collection_names()
        latency = (time.perf_counter() - started) * 1000
    except Exception as exc:  # noqa: BLE001 - jede Ursache ist rot
        return result("database", label, "crit", "nicht erreichbar", str(exc)[:160])
    return result("database", label, rate_database(latency), f"{latency:.0f} ms", "Antwortzeit auf ping")


def _disk_usage(path: Path) -> tuple[int, int]:
    target = path if path.exists() else Path.cwd()
    usage = shutil.disk_usage(target)
    return usage.total, usage.free


async def check_disk() -> dict:
    label = "Freier Speicher"
    try:
        total, free = await asyncio.to_thread(_disk_usage, UPLOAD_DIR)
    except Exception as exc:  # noqa: BLE001
        return failed("disk", label, exc)
    free_pct = (free / total * 100) if total else None
    value = f"{free / 1e9:.1f} GB frei" + (f" ({free_pct:.0f} %)" if free_pct is not None else "")
    status = rate_disk(free_pct)
    detail = f"Datenträger von {UPLOAD_DIR}"
    if status == "crit":
        detail = f"{DISK_ACTION_CRIT} {DISK_ACTION}"
    elif status == "warn":
        detail = DISK_ACTION
    return result("disk", label, status, value, detail)


def _walk_size(path: Path, limit: int = UPLOAD_SCAN_LIMIT) -> tuple[int, int, bool]:
    files = 0
    total = 0
    truncated = False
    for root, _dirs, names in os.walk(path):
        for name in names:
            files += 1
            if files > limit:
                truncated = True
                return files - 1, total, truncated
            try:
                total += (Path(root) / name).stat().st_size
            except OSError:
                continue
    return files, total, truncated


async def check_uploads() -> dict:
    label = "Upload-Volume"
    if not UPLOAD_DIR.exists():
        return result("uploads", label, "crit", "fehlt", f"{UPLOAD_DIR} gibt es nicht")
    try:
        files, total, truncated = await asyncio.to_thread(_walk_size, UPLOAD_DIR)
    except Exception as exc:  # noqa: BLE001
        return failed("uploads", label, exc)
    value = f"{total / 1e9:.2f} GB, {files:,}".replace(",", " ") + (" +" if truncated else "") + " Dateien"
    writable = os.access(UPLOAD_DIR, os.W_OK)
    return result("uploads", label, "ok" if writable else "crit", value, "beschreibbar" if writable else "nicht beschreibbar")


async def check_mail_queue() -> dict:
    label = "Mail-Warteschlange"
    try:
        from services.mail_queue import mail_queue_stats

        stats = await mail_queue_stats()
    except Exception as exc:  # noqa: BLE001
        return failed("mail_queue", label, exc)
    counts = stats.get("counts") or {}
    due_pending = int(stats.get("due_pending") or 0)
    stale = int(stats.get("stale_sending") or 0)
    status = rate_mail(counts, due_pending, stale)
    value = f"{int(counts.get('pending') or 0)} wartend, {int(counts.get('failed') or 0)} fehlgeschlagen"
    detail = f"{due_pending} fällig, {stale} hängen im Versand" if (due_pending or stale) else "nichts fällig"
    return result("mail_queue", label, status, value, detail)


def _hours_since(value: str | None) -> float | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return max(0.0, (now_utc() - parsed).total_seconds() / 3600)


async def check_change_stream() -> dict:
    label = "Änderungsstrom"
    try:
        from services.change_events import last_event_occurred_at

        last = last_event_occurred_at()
    except Exception as exc:  # noqa: BLE001
        return failed("change_stream", label, exc)
    age = _hours_since(last)
    if age is None:
        return result("change_stream", label, "ok", "kein Ereignis seit dem Start", "der Puffer füllt sich mit der ersten Änderung")
    if age < 1:
        value = f"vor {age * 60:.0f} min"
    else:
        value = f"vor {age:.1f} h"
    return result("change_stream", label, rate_stream(age), value, "letztes Ereignis")


async def check_twitch_poll(db) -> dict:
    label = "Twitch-Abfrage"
    try:
        state = await db.settings.find_one({"id": "twitch_poll_state"}, {"_id": 0}) or {}
    except Exception as exc:  # noqa: BLE001
        return failed("twitch_poll", label, exc)
    if not state:
        return result("twitch_poll", label, "ok", "noch kein Lauf", "die Abfrage läuft alle 90 s, sobald Zugangsdaten gespeichert sind")
    hours = _hours_since(state.get("last_run_at"))
    age_minutes = None if hours is None else hours * 60
    status = rate_twitch(state, age_minutes)
    reason = state.get("reason_text") or state.get("reason") or ""
    if state.get("reason") in ("not_configured", "disabled"):
        return result("twitch_poll", label, status, "aus", reason)
    if not state.get("ok"):
        detail = f"{reason} ({state.get('detail')})" if state.get("detail") else reason
        return result("twitch_poll", label, status, "liefert nichts", detail + " – Einstellungen → Twitch")
    if status == "warn":
        return result("twitch_poll", label, status, f"steht seit {age_minutes:.0f} min" if age_minutes is not None else "steht", "der letzte Lauf ist zu lange her")
    return result("twitch_poll", label, status, f"{state.get('live', 0)} live von {state.get('checked', 0)} Kanälen", "letzter Lauf in Ordnung")


async def check_dolibarr_sync(db) -> dict:
    label = "Dolibarr-Abgleich"
    try:
        settings = await db.settings.find_one({"id": "dolibarr"}, {"_id": 0, "mode": 1}) or {}
        state = await db.settings.find_one({"id": "dolibarr_sync_state"}, {"_id": 0}) or {}
    except Exception as exc:  # noqa: BLE001
        return failed("dolibarr_sync", label, exc)
    mode = settings.get("mode") or "off"
    if mode == "off":
        return result("dolibarr_sync", label, "ok", "aus", "die Mitgliederverwaltung ist nicht angebunden")
    if not state:
        return result("dolibarr_sync", label, "ok", "noch kein Lauf", "der Abgleich läuft alle 10 min")
    ok_hours = _hours_since(state.get("last_ok_at"))
    age_minutes = None if ok_hours is None else ok_hours * 60
    status = rate_dolibarr(mode, state, age_minutes)
    where = "Vorschau" if mode == "preview" else "Live"
    if not state.get("ok"):
        error = state.get("last_error") or {}
        since = f", letzter Erfolg vor {ok_hours:.1f} h" if ok_hours is not None else ", noch nie gelungen"
        return result("dolibarr_sync", label, status, "liefert nichts", f"{error.get('text') or 'Fehler'}{since} – Admin → Dolibarr")
    if status == "warn":
        return result("dolibarr_sync", label, status, f"steht seit {age_minutes:.0f} min" if age_minutes is not None else "steht", "der letzte gelungene Lauf ist zu lange her")
    counts = state.get("counts") or {}
    return result("dolibarr_sync", label, status, f"{where}: {counts.get('seen', 0)} gelesen, {counts.get('applied', 0)} übernommen", "letzter Lauf in Ordnung")


async def check_dolibarr_webhook(db) -> dict:
    """Signierte Webhooks (#1540): gelb, solange der ältere Webhook-Weg noch angenommen wird."""
    from services import vereine_webhooks
    from services.secret_store import secret_is_configured

    label = "Dolibarr-Webhook"
    try:
        settings = await db.settings.find_one({"id": "dolibarr"}, {"_id": 0}) or {}
    except Exception as exc:  # noqa: BLE001
        return failed("dolibarr_webhook", label, exc)
    if (settings.get("mode") or "off") == "off":
        return result("dolibarr_webhook", label, "ok", "aus", "die Mitgliederverwaltung ist nicht angebunden")
    signed = vereine_webhooks.secret_source(settings) is not None
    if vereine_webhooks.legacy_enabled(settings) and secret_is_configured(settings.get("webhook_token")):
        step = "den alten Weg" if signed else "im Vereinsmodul den signierten Webhook einrichten, dann den alten Weg"
        return result("dolibarr_webhook", label, "warn", "alter Webhook-Weg aktiv",
                      f"Auf signierte Webhooks umstellen: {step} unter Admin → Dolibarr → Funktionen abschalten")
    if signed:
        return result("dolibarr_webhook", label, "ok", "signiert", "Hinweise aus dem Vereinsmodul werden geprüft angenommen")
    return result("dolibarr_webhook", label, "ok", "noch nicht eingerichtet", "ohne Webhook holt der Abgleich alle 10 min auf")


def _missing_variants(path: Path, limit: int = VARIANT_SCAN_LIMIT) -> tuple[int, int, bool]:
    scanned = 0
    missing = 0
    truncated = False
    if not path.exists():
        return 0, 0, False
    variants = path / VARIANT_DIR_NAME
    for entry in path.iterdir():
        if not entry.is_file() or not is_resizable(entry):
            continue
        scanned += 1
        if scanned > limit:
            truncated = True
            scanned -= 1
            break
        if not (variants / f"{entry.stem}-{VARIANT_PROBE_WIDTH}.webp").exists() and _wants_variant(entry):
            missing += 1
    return scanned, missing, truncated


def _wants_variant(path: Path) -> bool:
    """Bekäme das Bild eine 400er-Fassung? Nicht, wenn es höchstens so breit ist oder animiert (#2080) - dann wird
    das Original ausgeliefert, und es fehlt nichts. Gelesen wird nur der Kopf der Datei."""
    from PIL import Image

    try:
        with Image.open(path) as image:
            # EXIF-Ausrichtung 5 bis 8 dreht um 90 Grad - die Fassung misst die aufgerichtete Breite.
            width = image.height if image.getexif().get(0x0112, 1) in (5, 6, 7, 8) else image.width
            return width > VARIANT_PROBE_WIDTH and not getattr(image, "is_animated", False)
    except Exception:  # noqa: BLE001 - unlesbar bekommt auch keine Fassung
        return False


async def check_image_variants() -> dict:
    label = "Bildvarianten"
    try:
        scanned, missing, truncated = await asyncio.to_thread(_missing_variants, PUBLIC_UPLOAD_DIR)
    except Exception as exc:  # noqa: BLE001
        return failed("image_variants", label, exc)
    value = f"{missing} von {scanned}{' +' if truncated else ''} ohne kleine Fassung"
    status = rate_variants(missing)
    return result("image_variants", label, status, value, VARIANTS_ACTION if status != "ok" else "Bilder unter uploads/public, geprüft auf die 400er-Fassung")


async def check_error_groups(db) -> dict:
    label = "Fehlergruppen"
    try:
        # Nur Gruppen des Servers (#1657): Website und App melden in dieselbe Liste, Browser-Fehler (Erweiterungen,
        # alte Browser) sollen die Server-Ampel aber nicht dauerhaft gelb halten - ihre Häufungen stehen in der
        # Tageszusammenfassung.
        open_groups = await db.ops_errors.count_documents({"resolved_at": None, "source": {"$nin": ["web", "app"]}})
        since = (now_utc() - timedelta(hours=1)).isoformat()
        new_5xx = await db.ops_errors.count_documents({"first_seen_at": {"$gte": since}, "status_code": {"$gte": 500}})
    except Exception as exc:  # noqa: BLE001
        return failed("error_groups", label, exc)
    value = f"{open_groups} offen vom Server, {new_5xx} neue 5xx in 1 h"
    return result("error_groups", label, rate_error_groups(open_groups, new_5xx), value,
                  "Nur Gruppen des Servers - Website und App stehen unter Betrieb → Fehler, zählen hier aber nicht")


async def check_scheduler() -> dict:
    label = "Scheduler"
    try:
        from services.scheduler_state import get_scheduler_status

        status = get_scheduler_status()
    except Exception as exc:  # noqa: BLE001
        return failed("scheduler", label, exc)
    running = bool(status.get("running"))
    jobs = len(status.get("jobs") or [])
    return result("scheduler", label, "ok" if running else "crit", f"{jobs} Jobs" if running else "steht", "läuft" if running else "kein Scheduler aktiv")


async def check_image_reading() -> dict:
    """Bild-Erkennung für Ergebnis- und Tabellen-Bilder (#1756, #2018): Tesseract und der zweite Leser. Fehlt der zweite
    Leser, liest der Server weiter, aber Namen und Teams sind dann nur mit bekannten Teilnehmern grün - eine Warnung.
    Geprüft wird, ohne das Modell zu laden."""
    label = "Bild-Erkennung"
    try:
        from services import result_image_ocr, result_image_second

        tesseract = await asyncio.to_thread(result_image_ocr.available)
        second = result_image_second.presence()
    except Exception as exc:  # noqa: BLE001
        return failed("image_reading", label, exc)
    if not tesseract:
        return result("image_reading", label, "warn", "Tesseract fehlt",
                      "Ergebnis- und Tabellen-Bilder lassen sich nicht lesen - Backend-Image prüfen (backend/Dockerfile).")
    if second["status"] == "ok":
        return result("image_reading", label, "ok", f"Tesseract und zweiter Leser ({second['model']})",
                      "Namen und Teams lesen zwei Leser")
    if second["status"] == "off":
        return result("image_reading", label, "ok", "zweiter Leser abgeschaltet",
                      "RESULT_IMAGE_SECOND_READER=off - Namen und Teams sind nur mit bekannten Teilnehmern grün")
    return result("image_reading", label, "warn", f"zweiter Leser fehlt ({second['reason']})",
                  "Bilder werden weiter gelesen, aber Namen und Teams sind nur mit bekannten Teilnehmern grün. Das "
                  "Backend-Image neu bauen - backend/Dockerfile lädt das Modell (docs/BETRIEB.md, „Bild-Erkennung“).")


async def check_client_ip(db) -> dict:
    label = "Besucher-Adresse"
    try:
        since = now_utc() - timedelta(hours=24)
        rows = await db.auth_sessions.find({"last_active": {"$gte": since}}, {"_id": 0, "ip": 1}).to_list(5000)
    except Exception as exc:  # noqa: BLE001
        return failed("client_ip", label, exc)
    addresses = [str(row["ip"]) for row in rows if row.get("ip")]
    distinct = len(set(addresses))
    status = rate_client_ip(len(addresses), distinct, sum(1 for address in addresses if behind_proxy(address)))
    value = f"{len(addresses)} Sitzungen in 24 h von {distinct} Adressen" if addresses else "keine Sitzung in 24 h"
    if status == "ok":
        return result("client_ip", label, status, value, "Besucher kommen mit ihrer eigenen Adresse an")
    return result("client_ip", label, status, value,
                  "Der Server sieht den Proxy statt der Besucher - jede Bremse je Adresse gilt dann für alle gemeinsam. "
                  "TRUSTED_PROXY_CIDRS in der Server-.env prüfen, hinter Cloudflare zusätzlich den Proxy (docs/BETRIEB.md, "
                  "„Besucher-Adresse“). Kein Fehler, wenn an dem Tag wirklich alle im selben Netz waren, etwa am Vereinsabend.")


async def check_unique_indexes(db) -> dict:
    """Eindeutige Indizes, die beim Start an Altdubletten gescheitert sind (#930, #1043). Statt ihrer steht ein
    gewöhnlicher Index; „einmal je …“ ist dann wieder nur im Code geprüft. Bereinigt wird nur mit dem Werkzeug."""
    label = "Eindeutige Indizes"
    try:
        from database import AUDIT_UNIQUE_INDEXES, blocked_unique_indexes

        blocked = await blocked_unique_indexes(db)
    except Exception as exc:  # noqa: BLE001
        return failed("unique_indexes", label, exc)
    total = len(AUDIT_UNIQUE_INDEXES)
    if not blocked:
        return result("unique_indexes", label, "ok", f"{total} von {total} aktiv", "Doppelte Zeilen sind ausgeschlossen")
    return result("unique_indexes", label, "warn", f"{len(blocked)} von {total} nicht eindeutig",
                  f"{', '.join(blocked)}. Erst Trockenlauf: docker compose exec backend python scripts/unique_index_duplicates.py "
                  "- dann bewusst bereinigen (docs/BETRIEB.md, „Altdubletten“). Gelöscht wird nie automatisch.")


async def check_file_cleanups(db) -> dict:
    """Dateien, deren Löschung scheiterte (Kontolöschung, Mediathek; #1046). Offen heißt: der Aufräum-Job versucht es
    noch; aufgegeben heißt: nach der Grenze braucht es jemanden am Server."""
    label = "Datei-Nacharbeit"
    try:
        from services.account_erasure import RETRY_LIMIT, file_cleanup_counts

        counts = await file_cleanup_counts(db)
    except Exception as exc:  # noqa: BLE001
        return failed("file_cleanups", label, exc)
    pending, given_up = counts["pending"], counts["failed"]
    if not pending and not given_up:
        return result("file_cleanups", label, "ok", "nichts offen", "Keine Datei wartet auf ihre Löschung")
    return result("file_cleanups", label, "crit" if given_up else "warn", f"{pending} offen, {given_up} aufgegeben",
                  "Löschung gescheitert (Rechte, Sperre). Der Aufräum-Job versucht es stündlich mit wachsendem Abstand, "
                  f"nach {RETRY_LIMIT} Versuchen gibt er auf. Rechte am Upload-Volume prüfen, dann unten „Erneut versuchen“.")


async def check_shop(db) -> dict:
    """Shop (#1706): Stufe, Notschalter, ob der Printful-Schlüssel hinterlegt und lesbar ist, und die Ursache, wenn der
    letzte Verbindungstest scheiterte. Rot nur, wenn Bestellungen hinausgehen sollen, ohne dass es gehen kann."""
    label = "Shop"
    try:
        from services import shop_config

        config = await shop_config.load(db)
    except Exception as exc:  # noqa: BLE001
        return failed("shop", label, exc)
    state = shop_config.key_state(config)
    sending = config["orders_to_printful"]
    value = " · ".join((shop_config.STAGE_LABELS[shop_config.effective_stage(config)],
                        "Bestellungen an Printful an" if sending else "Notschalter aus",
                        {"ok": "Schlüssel hinterlegt", "missing": "kein Schlüssel",
                         "unreadable": "Schlüssel nicht lesbar"}[state]))
    where = "Verwaltung → Finanzen → Shop"
    if state == "unreadable":
        return result("shop", label, "crit" if sending else "warn", value,
                      f"Printful-Schlüssel {shop_config.UNREADABLE_KEY} – oder neu hinterlegen ({where}).")
    if sending and state == "missing":
        return result("shop", label, "crit", value, f"Bestellungen sollen hinausgehen, aber es fehlt der Schlüssel ({where}).")
    last = config.get("printful_last_test") or {}
    if state == "ok" and last and not last.get("ok"):
        return result("shop", label, "warn", value, f"Letzter Verbindungstest: {last.get('detail') or 'fehlgeschlagen'} ({where})")
    return result("shop", label, "ok", value, where)


async def _shop_in_use(db) -> bool:
    """Shop aus und nie bestellt: die Shop-Checks bleiben still grün."""
    from services import shop_config

    config = await shop_config.load(db)
    return shop_config.effective_stage(config) != "off" or bool(await db.shop_orders.find_one({}, {"_id": 1}))


async def check_shop_orders(db) -> dict:
    """Shop-Bestellungen (#1730): Sperre nach einer Wiederherstellung, hängende Bestellungen (Rot, Alarm) und offene
    Freigaben. Nur Zahlen je Stand - keine Namen, keine Kennungen."""
    label = "Shop-Bestellungen"
    try:
        from services import shop_config, shop_operations
        from services import shop_order_status as status_machine

        guard = await shop_operations.restore_guard(db)
        if not guard and not await _shop_in_use(db):
            return result("shop_orders", label, "ok", "Shop aus", "Keine Bestellungen")
        health = await shop_operations.order_health(db)
        sending = (await shop_config.load(db))["orders_to_printful"]
    except Exception as exc:  # noqa: BLE001
        return failed("shop_orders", label, exc)
    stuck = health["stuck"]
    value = f"{health['open_approvals']} offene Freigaben · {sum(stuck.values())} hängend"
    where = "Verwaltung → Finanzen → Shop → Bestellungen"
    if guard:
        return result("shop_orders", label, "crit" if sending else "warn", f"Sperre nach Wiederherstellung · {value}",
                      "Es wird nichts bei Printful bestätigt, bis der Abgleich gelaufen ist: docker compose exec -T backend "
                      "python -m services.shop_operations reconcile (sonst der tägliche Job). docs/SHOP.md, "
                      "„Betrieb und Wiederherstellung“.")
    if stuck:
        parts = ", ".join(f"{count}× {status_machine.label(state)} (ab {shop_operations.STUCK_AFTER_HOURS[state]} h)"
                          for state, count in sorted(stuck.items()))
        return result("shop_orders", label, "crit", value, f"Hängende Bestellungen: {parts}. Stand bei Printful und "
                      f"Rechnung prüfen ({where}).")
    if health["open_approvals"]:
        return result("shop_orders", label, "ok", value, f"Freigaben warten auf die Leitung ({where})")
    return result("shop_orders", label, "ok", value, where)


async def check_shop_printful_sync(db) -> dict:
    """Printful-Meldungen (#1730): letzter Webhook-Eingang und letzter Reserveabgleich. Gelb, wenn Aufträge bei Printful
    offen sind und Printful zu lange schweigt oder der Abgleich steht bzw. scheiterte. Das Guthaben bei Printful lässt
    sich über die Schnittstelle nicht abfragen - es fehlt hier bewusst."""
    label = "Printful-Meldungen"
    try:
        from services import shop_config, shop_operations

        if not await _shop_in_use(db):
            return result("shop_printful_sync", label, "ok", "Shop aus", "Nichts abzugleichen")
        config = await shop_config.load(db)
        health = await shop_operations.sync_health(db)
        orders = await shop_operations.order_health(db)
    except Exception as exc:  # noqa: BLE001
        return failed("shop_printful_sync", label, exc)

    def ago(hours: float | None) -> str:
        if hours is None:
            return "nie"
        return f"vor {round(hours)} h" if hours >= 1 else "vor < 1 h"

    value = f"Webhook {ago(health['webhook_hours'])} · Abgleich {ago(health['reconcile_hours'])}"
    if not orders["at_printful"]:
        return result("shop_printful_sync", label, "ok", value, "Keine offenen Aufträge bei Printful")
    problems = []
    if shop_config.webhook_state(config) == "ok" and (health["webhook_hours"] is None
                                                      or health["webhook_hours"] > shop_operations.WEBHOOK_QUIET_HOURS):
        problems.append(f"seit über {shop_operations.WEBHOOK_QUIET_HOURS} h keine Meldung von Printful – Webhook bei "
                        "Printful und das Geheimnis prüfen")
    if shop_config.webhook_state(config) != "ok":
        problems.append("Webhook nicht eingerichtet – Stände kommen nur über den täglichen Abgleich")
    if health["reconcile_hours"] is None or health["reconcile_hours"] > shop_operations.RECONCILE_STALE_HOURS:
        problems.append("der tägliche Abgleich lief nicht (Job ops_retention, Printful-Schlüssel)")
    elif health["reconcile_failed"]:
        problems.append(f"letzter Abgleich: {health['reconcile_failed']} Abfragen gescheitert")
    if problems:
        return result("shop_printful_sync", label, "warn", value, "; ".join(problems) + ".")
    return result("shop_printful_sync", label, "ok", value, f"{orders['at_printful']} offene Aufträge bei Printful")


async def check_shop_mockups(db) -> dict:
    """Mockup-Warteschlange (#1730): wartend und bei Printful; Gelb, wenn ein Auftrag über eine Stunde offen ist oder
    in 24 Stunden welche scheiterten."""
    label = "Mockup-Warteschlange"
    try:
        from services import shop_operations

        if not await _shop_in_use(db):
            return result("shop_mockups", label, "ok", "Shop aus", "Keine Mockups")
        health = await shop_operations.mockup_health(db)
    except Exception as exc:  # noqa: BLE001
        return failed("shop_mockups", label, exc)
    value = f"{health['queued']} wartend · {health['submitted']} bei Printful · {health['failed_24h']} gescheitert (24 h)"
    where = "Verwaltung → Finanzen → Shop → Produkte"
    problems = []
    if health["oldest_minutes"] is not None and health["oldest_minutes"] > shop_operations.MOCKUP_WAIT_WARN_MINUTES:
        problems.append(f"ältester Auftrag seit {health['oldest_minutes']} Minuten offen – Drosselung (429) oder "
                        "Printful langsam; im Backend-Log nach [shop-mockups] suchen")
    if health["failed_24h"]:
        problems.append("gescheiterte Aufträge beim Produkt neu anstoßen")
    if problems:
        return result("shop_mockups", label, "warn", value, "; ".join(problems) + f" ({where}).")
    return result("shop_mockups", label, "ok", value, where)


async def check_spam_guard(db) -> dict:
    """Spamschutz (#2067): abgefangen heute, Spam-Quote der letzten 7 Tage und die stärkste Stunde der letzten 24
    Stunden. Gelb bei einer Spitze über der Schwelle, bei Turnstile-Ausfällen und bei einem unlesbaren Secret Key."""
    label = "Spamschutz"
    try:
        from services import spam_guard

        config = await spam_guard.load(db)
        stats = await spam_guard.stats_view(db)
    except Exception as exc:  # noqa: BLE001
        return failed("spam_guard", label, exc)
    where = "Verwaltung → Kontakt-Inbox, Einstellungen → Spamschutz"
    quote = stats["quote_week"]
    value = f"{stats['today']['caught']} abgefangen heute · Quote {quote if quote is not None else '–'} % (7 Tage)"
    if not config["enabled"]:
        return result("spam_guard", label, "warn", "aus", f"Der Spamschutz ist ausgeschaltet – nur die Limits wirken ({where}).")
    problems = []
    peak = stats["peak_24h"]
    if peak["count"] >= config["peak_per_hour"]:
        problems.append(f"Spitze: {peak['count']} abgefangen in einer Stunde ({peak['hour']}), Schwelle {config['peak_per_hour']}")
    app = stats["app_register_peak_24h"]
    if app["global_limit_hits"] or app["count"] >= config["app_register_peak_per_hour"]:
        # Die App-Registrierung hat kein Formular-Token - eine Spitze dort ist der wahrscheinlichste Umweg für Bots.
        problems.append(f"Spitze bei App-Registrierungen: {app['count']} in einer Stunde ({app['hour']})"
                        + (f", globales Limit {app['global_limit_hits']}× erreicht" if app["global_limit_hits"] else ""))
    if stats["turnstile_unavailable_24h"]:
        problems.append(f"Turnstile {stats['turnstile_unavailable_24h']}× nicht erreichbar in 24 h – es wirkten nur die eigenen Stufen")
    if config["turnstile"]["enabled"] and spam_guard.secret_state(config) != "ok":
        problems.append("Turnstile ist an, aber der Secret Key fehlt oder ist nicht lesbar")
    if problems:
        return result("spam_guard", label, "warn", value, "; ".join(problems) + f" ({where}).")
    return result("spam_guard", label, "ok", value, where)


CheckRunner = Callable[[Any], Awaitable[dict]]


def default_checks(db) -> list[tuple[str, str, Callable[[], Awaitable[dict]]]]:
    return [
        ("database", "Datenbank", lambda: check_database(db)),
        ("disk", "Freier Speicher", check_disk),
        ("uploads", "Upload-Volume", check_uploads),
        ("mail_queue", "Mail-Warteschlange", check_mail_queue),
        ("change_stream", "Änderungsstrom", check_change_stream),
        ("image_variants", "Bildvarianten", check_image_variants),
        ("error_groups", "Fehlergruppen", lambda: check_error_groups(db)),
        ("scheduler", "Scheduler", check_scheduler),
        ("twitch_poll", "Twitch-Abfrage", lambda: check_twitch_poll(db)),
        ("dolibarr_sync", "Dolibarr-Abgleich", lambda: check_dolibarr_sync(db)),
        ("dolibarr_webhook", "Dolibarr-Webhook", lambda: check_dolibarr_webhook(db)),
        ("client_ip", "Besucher-Adresse", lambda: check_client_ip(db)),
        ("unique_indexes", "Eindeutige Indizes", lambda: check_unique_indexes(db)),
        ("file_cleanups", "Datei-Nacharbeit", lambda: check_file_cleanups(db)),
        ("image_reading", "Bild-Erkennung", check_image_reading),
        ("shop", "Shop", lambda: check_shop(db)),
        ("shop_orders", "Shop-Bestellungen", lambda: check_shop_orders(db)),
        ("shop_printful_sync", "Printful-Meldungen", lambda: check_shop_printful_sync(db)),
        ("shop_mockups", "Mockup-Warteschlange", lambda: check_shop_mockups(db)),
        ("spam_guard", "Spamschutz", lambda: check_spam_guard(db)),
    ]


# ---------------------------------------------------------------- Lauf und Verlauf

def summarize_run(checks: list[dict], at: str | None = None) -> dict:
    counts = {"ok": 0, "warn": 0, "crit": 0}
    for check in checks:
        counts[check.get("status") if check.get("status") in counts else "crit"] += 1
    return {
        "at": at or now_utc().isoformat(),
        "status": worst_status([c.get("status", "crit") for c in checks]),
        "counts": counts,
        "failing": [c["key"] for c in checks if c.get("status") != "ok"],
    }


async def run_checks(db, checks: list[tuple[str, str, Callable[[], Awaitable[dict]]]] | None = None) -> dict:
    """Alle Prüfungen ausführen, den Lauf speichern und zurückgeben."""
    results: list[dict] = []
    for key, label, runner in (checks if checks is not None else default_checks(db)):
        try:
            results.append(await runner())
        except Exception as exc:  # noqa: BLE001 - eine kaputte Prüfung reißt die anderen nicht mit
            results.append(failed(key, label, exc))
    now = now_utc()
    run = {"id": new_id(), **summarize_run(results, now.isoformat()), "checks": results, "expires_at": now + timedelta(days=HISTORY_DAYS)}
    try:
        await db.ops_check_runs.insert_one(dict(run))
    except Exception:  # noqa: BLE001
        logger.warning("[ops] could not store check run", exc_info=True)
    run.pop("_id", None)
    try:
        await record_episode(db, run)
    except Exception:  # noqa: BLE001 - der Lauf zählt, auch wenn die Zusammenfassung hakt
        logger.warning("[ops] could not store check episode", exc_info=True)
    return run


def episode_signature(status: str | None, failing: list[str] | None) -> str:
    """Gleicher Stand heißt: gleiche Ampel und dieselben betroffenen Prüfungen (Reihenfolge egal)."""
    return f"{status or 'crit'}:{','.join(sorted(failing or []))}"


EPISODE_ATTEMPTS = 3
BACKFILL_MARKER = "ops_check_episodes_backfill"


async def record_episode(db, run: dict) -> dict | None:
    """Zustände statt Läufe (#2080): Solange Ampel und betroffene Prüfungen gleich bleiben, zählt der offene Abschnitt
    nur hoch („seit … · 92× geprüft · zuletzt …“); erst ein Wechsel schließt ihn und beginnt einen neuen. Grüne
    Abschnitte zählen mit, damit gelb - grün - gelb zwei Einträge ergibt; die Ereignisliste zeigt nur die auffälligen.

    Atomar auch bei zwei Läufen zugleich (Codex): Hochzählen ist ein bedingtes ``find_one_and_update`` auf den offenen
    Abschnitt mit derselben Signatur. Höchstens ein Abschnitt trägt ``open: true`` (eindeutiger, lückenhafter Index,
    ``database.ensure_ops_check_indexes``); legen zwei Läufe zugleich einen neuen an, scheitert der zweite am Index und
    zählt beim nächsten Versuch beim ersten mit."""
    from pymongo import ReturnDocument
    from pymongo.errors import DuplicateKeyError

    at = run.get("at") or now_utc().isoformat()
    status = run.get("status") or "crit"
    signature = episode_signature(status, run.get("failing"))
    expires_at = now_utc() + timedelta(days=HISTORY_DAYS)
    counts = run.get("counts") or {}
    for _attempt in range(EPISODE_ATTEMPTS):
        extended = await db.ops_check_episodes.find_one_and_update(
            {"open": True, "signature": signature},
            {"$max": {"last_at": at}, "$set": {"counts": counts, "expires_at": expires_at}, "$inc": {"runs": 1}},
            projection={"_id": 0}, return_document=ReturnDocument.AFTER,
        )
        if extended:
            return {**extended, "changed": False}
        # Ein anderer Stand war offen: zu - nur, solange er noch offen ist und nicht dieser Stand ist. ``closed_by_status``
        # (#2447): wurde es danach grün, ist eine Warnung „behoben“, sonst von einem anderen Stand „abgelöst“.
        await db.ops_check_episodes.update_many({"open": True, "signature": {"$ne": signature}},
                                                {"$unset": {"open": ""}, "$set": {"closed_at": at, "closed_by_status": status}})
        episode = {"id": new_id(), "since": at, "last_at": at, "runs": 1, "status": status, "signature": signature, "open": True,
                   "failing": list(run.get("failing") or []), "counts": counts, "expires_at": expires_at}
        try:
            await db.ops_check_episodes.insert_one(dict(episode))
        except DuplicateKeyError:
            continue  # ein gleichzeitiger Lauf war schneller - beim nächsten Versuch bei ihm mitzählen
        return {**episode, "changed": True}
    logger.warning("[ops] check episode not recorded after %s attempts", EPISODE_ATTEMPTS)
    return None


def _episodes_from_runs(rows: list[dict]) -> list[dict]:
    """Aufeinanderfolgende gleiche Läufe (älteste zuerst) als Abschnitte."""
    episodes: list[dict] = []
    for row in rows:
        signature = episode_signature(row.get("status"), row.get("failing"))
        at = str(row.get("at") or "")
        if episodes and episodes[-1]["signature"] == signature:
            episodes[-1].update(last_at=at, runs=episodes[-1]["runs"] + 1, counts=row.get("counts") or {})
            continue
        episodes.append({"id": new_id(), "since": at, "last_at": at, "runs": 1, "status": row.get("status") or "crit",
                         "signature": signature, "failing": list(row.get("failing") or []), "counts": row.get("counts") or {}})
    return episodes


def _expiry_after(last_at: str) -> datetime:
    try:
        moment = datetime.fromisoformat(str(last_at).replace("Z", "+00:00"))
    except ValueError:
        moment = now_utc()
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment + timedelta(days=HISTORY_DAYS)


async def backfill_check_episodes(db) -> int:
    """Einmaliger Nachtrag beim Start nach dem Update (#2080, Codex): die gespeicherten Läufe (bis 7 Tage) als Abschnitte,
    damit die Ereignisliste nichts verliert. Nur Läufe vor dem ältesten schon vorhandenen Abschnitt zählen, der Nachtrag
    ist also wiederholbar; der Merker in ``settings`` (``ops_check_episodes_backfill``) lässt ihn nur einmal laufen.
    Der jüngste nachgetragene Abschnitt bleibt offen, wenn es noch keinen offenen gibt. Rückweg: die Sammlung
    ``ops_check_episodes`` leeren und den Merker löschen. Gibt die Zahl der angelegten Abschnitte zurück.

    Der Merker ist zugleich eine Sperre mit Frist (Codex): ``running`` mit ``started_at``. Bricht ein Worker mitten im
    Nachtrag ab, gilt der Merker nach ``BACKFILL_LEASE_MINUTES`` als verwaist und wird atomar übernommen. Nachgetragene
    Abschnitte haben eine feste Kennung je Beginn (``bf-…``) und werden per Upsert geschrieben - ein zweiter Anlauf
    legt nichts doppelt an."""
    if not await _claim_backfill(db):
        return 0
    live = await db.ops_check_episodes.find_one({"backfilled": {"$ne": True}}, {"_id": 0, "since": 1}, sort=[("since", 1)])
    query = {"at": {"$lt": live["since"]}} if live and live.get("since") else {}
    rows = await db.ops_check_runs.find(query, {"_id": 0, "at": 1, "status": 1, "failing": 1, "counts": 1}).sort("at", 1).to_list(
        HISTORY_DAYS * 24 * 60 // CHECK_INTERVAL_MINUTES + 100)
    episodes = _episodes_from_runs(rows)
    added = 0
    from pymongo.errors import DuplicateKeyError

    for episode in episodes:
        episode.update(id=f"bf-{episode['since']}", backfilled=True, expires_at=_expiry_after(episode["last_at"]))
        try:
            result = await db.ops_check_episodes.update_one({"id": episode["id"]}, {"$setOnInsert": episode}, upsert=True)
        except DuplicateKeyError:
            continue  # ein gleichzeitiger Anlauf hat ihn eben geschrieben (``id`` ist eindeutig) - schon da
        added += int(bool(getattr(result, "upserted_id", None)))
    if episodes and not live:
        # Offen nur, wenn es noch keinen Abschnitt eines Laufs gibt; hat inzwischen einer einen offenen angelegt, bleibt
        # der nachgetragene zu (der eindeutige Index lässt nur einen offenen zu).
        try:
            await db.ops_check_episodes.update_one({"id": episodes[-1]["id"]}, {"$set": {"open": True}})
        except DuplicateKeyError:
            pass
    await db.settings.update_one({"id": BACKFILL_MARKER},
                                 {"$set": {"state": "done", "episodes": len(episodes), "at": now_utc().isoformat()}})
    return added


BACKFILL_LEASE_MINUTES = 10


async def _claim_backfill(db) -> bool:
    """Den Nachtrag für diesen Worker holen: neu anlegen oder einen verwaisten ``running``-Merker übernehmen."""
    from pymongo.errors import DuplicateKeyError

    now = now_utc()
    if not await db.settings.find_one({"id": BACKFILL_MARKER}, {"_id": 1}):
        try:
            # ``settings.id`` ist eindeutig: legen zwei Worker zugleich an, bekommt nur einer den Merker.
            await db.settings.insert_one({"id": BACKFILL_MARKER, "state": "running", "started_at": now.isoformat()})
            return True
        except DuplicateKeyError:
            return False
    stale = (now - timedelta(minutes=BACKFILL_LEASE_MINUTES)).isoformat()
    taken = await db.settings.find_one_and_update(
        {"id": BACKFILL_MARKER, "state": "running", "$or": [{"started_at": {"$lt": stale}}, {"started_at": {"$exists": False}}]},
        {"$set": {"started_at": now.isoformat(), "taken_over": True}},
    )
    return taken is not None


async def safe_backfill_check_episodes(db) -> None:
    """Für den Start: ein Fehler im Nachtrag hält den Server nicht auf."""
    try:
        added = await backfill_check_episodes(db)
        if added:
            logger.info("[ops] %s check episodes backfilled from stored runs", added)
    except Exception:  # noqa: BLE001
        logger.warning("[ops] check episode backfill failed", exc_info=True)


def _day(value: str) -> str:
    return str(value)[:10]


async def checks_overview(db) -> dict:
    """Der letzte Lauf mit allen Prüfungen, dazu sieben Tage Verlauf je Tag."""
    latest = await db.ops_check_runs.find_one({}, {"_id": 0}, sort=[("at", -1)])
    since = (now_utc() - timedelta(days=HISTORY_DAYS)).isoformat()
    rows = await db.ops_check_runs.find(
        {"at": {"$gte": since}}, {"_id": 0, "at": 1, "status": 1, "failing": 1}
    ).sort("at", -1).to_list(HISTORY_DAYS * 24 * 60 // CHECK_INTERVAL_MINUTES + 10)
    days: dict[str, dict] = {}
    for row in rows:
        bucket = days.setdefault(_day(row.get("at", "")), {"day": _day(row.get("at", "")), "runs": 0, "warn": 0, "crit": 0})
        bucket["runs"] += 1
        if row.get("status") == "crit":
            bucket["crit"] += 1
        elif row.get("status") == "warn":
            bucket["warn"] += 1
    history = sorted(days.values(), key=lambda item: item["day"])
    recent_bad = [row for row in rows if row.get("status") != "ok"][:20]
    if latest:
        latest.pop("expires_at", None)
    return {"latest": latest, "history": history, "recent_bad": recent_bad, "interval_minutes": CHECK_INTERVAL_MINUTES, "history_days": HISTORY_DAYS}


async def latest_checks_summary(db) -> dict | None:
    """Für die Tageszentrale: nur Ampel, Zähler und Zeitpunkt."""
    latest = await db.ops_check_runs.find_one({}, {"_id": 0, "at": 1, "status": 1, "counts": 1, "failing": 1}, sort=[("at", -1)])
    if not latest:
        return None
    return {"at": latest.get("at"), "status": latest.get("status"), "counts": latest.get("counts") or {}, "failing": latest.get("failing") or []}
