"""Admin-only routes: dashboard KPIs, audit logs, notifications."""
import os
import pathlib
import logging
import json
import re
from datetime import datetime, timezone, timedelta
from typing import Annotated
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field
from database import get_db
from auth import require_club_admin, get_current_user, get_optional_user, require_any_admin, require_area, require_dashboard
from models import new_id, now_utc
from services.competition_read import count_matches_by_status
from services.membership_service import ACTIVE_STATUSES as ACTIVE_MEMBER_STATUSES
from services.user_notifications import create_user_notification

from services.ops_monitor import errors_overview, ops_summary, set_error_resolved, slow_overview
from services.ops_alerts import ALERT_KINDS, alert_red_checks, load_alert_settings, recent_alerts, save_alert_settings, send_test_alert
from services.ops_checks import RUN_NOW_LIMIT_PER_MINUTE, checks_overview, run_checks
from services import ops_acks
from services.rate_limit import enforce_rate_limit
from services.ops_vitals import vitals_overview
from services import github_releases
from services.form_flags import form_flag
from services.log_safe import mask_addresses, mask_addresses_deep
from services.app_releases import delete_release, list_releases, public_release, set_updater_settings, store_release, update_release, updater_settings, upload_token_matches, upload_token_problem, upload_token_status
from services.date_text import as_utc

router = APIRouter(prefix="/api/admin", tags=["admin"])
logger = logging.getLogger("tls.admin")


class MobileLogPatch(BaseModel):
    status: str | None = Field(default=None, max_length=20)
    admin_note: str | None = Field(default=None, max_length=2000)


class MobilePushTestCreate(BaseModel):
    user_id: str | None = Field(default=None, max_length=80)
    title: str = Field(default="Push an dein Handy", max_length=120)
    body: str = Field(default="Wenn du diese Nachricht am Handy siehst, funktionieren Push-Benachrichtigungen.", max_length=240)


def _token_preview(token: str | None) -> str:
    value = str(token or "")
    return f"{value[:24]}..." if len(value) > 24 else value


def _safe_log_limit(limit: int | None, default: int = 80) -> int:
    try:
        value = int(limit or default)
    except (TypeError, ValueError):
        value = default
    return max(1, min(value, 200))


def _clip_log_text(value, limit: int = 900) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        try:
            value = json.dumps(value, ensure_ascii=False, default=str)
        except TypeError:
            value = str(value)
    text = str(value)
    return text if len(text) <= limit else f"{text[:limit - 1]}…"


def _log_time(row: dict, *keys: str) -> str:
    for key in keys:
        value = row.get(key)
        if not value:
            continue
        if hasattr(value, "isoformat"):
            return value.isoformat()
        return str(value)
    return ""


def _masked_log_text(value, limit: int) -> str:
    """Text für die Ereignis-Liste (#1505): jede Mail-Adresse darin gekürzt (``p***@gmail.com``, wie in der Mail-Warteschlange
    #1418) - erst kürzen, dann auf die Länge bringen, damit keine halbe Adresse stehen bleibt."""
    return _clip_log_text(mask_addresses(_clip_log_text(mask_addresses_deep(value), 100000)), limit)


def _log_item(source: str, label: str, href: str, row: dict, *, severity: str, title: str, subtitle: str = "", detail="", status: str = "", time_keys=("created_at",)) -> dict:
    """Ein Ereignis. Titel, Untertitel, Details und Status laufen durch die Adress-Kürzung: Ereignisse sind Betriebsprotokoll,
    die ganze Adresse gibt es nur über den protokollierten Weg der Mail-Warteschlange (``href``)."""
    safe_title = _masked_log_text(title, 180)
    return {
        "id": row.get("id") or f"{source}:{_log_time(row, *time_keys)}:{safe_title}",
        "source": source,
        "source_label": label,
        "href": href,
        "severity": severity,
        "status": _masked_log_text(status, 120),
        "time": _log_time(row, *time_keys),
        "title": safe_title,
        "subtitle": _masked_log_text(subtitle, 260),
        "detail": _masked_log_text(detail, 1200),
    }


def _source_summary(key: str, label: str, href: str, *, total: int, problem_count: int, items: list[dict], tone: str = "info") -> dict:
    latest_at = max((item.get("time") or "" for item in items), default="")
    return {
        "key": key,
        "label": label,
        "href": href,
        "total": total,
        "problem_count": problem_count,
        "latest_at": latest_at,
        "tone": tone,
        "items": items,
    }


@router.get("/growth-stats")
async def growth_stats(days: int = 30, me: dict = Depends(require_area("club", "system"))):
    """Logins, neue Konten und neue Vereinsmitglieder für den Kasten „Wachstum“ (letzte N Tage).

    `new_users`/`total_users` zählen Website-Konten. `new_members` (#1378) zählt Mitgliedschaften (aktiv oder
    Ehrenmitglied), die im Zeitraum begonnen haben - mit Beginn auf den Tag genau; ein nur als Jahr oder Monat
    bekannter Beginn wäre sonst ein Zufallstreffer."""
    days = max(7, min(int(days or 30), 90))
    db = get_db()
    now = datetime.now(timezone.utc)
    start = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    start_iso = start.isoformat()
    login_rows = await db.refresh_tokens.aggregate([
        {"$match": {"created_at": {"$gte": start, "$type": "date"}, "$expr": {"$eq": ["$family_id", "$jti"]}}},
        {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}}, "count": {"$sum": 1}}},
    ]).to_list(200)
    user_rows = await db.users.aggregate([
        {"$match": {"created_at": {"$gte": start_iso}}},
        {"$group": {"_id": {"$substrBytes": ["$created_at", 0, 10]}, "count": {"$sum": 1}}},
    ]).to_list(200)
    base_users = await db.users.count_documents({"created_at": {"$lt": start_iso}})
    new_members = await db.memberships.count_documents({
        "member_status": {"$in": sorted(ACTIVE_MEMBER_STATUSES)},
        "member_since": {"$gte": start.strftime("%Y-%m-%d")},
        "member_since_precision": {"$nin": ["year", "month"]},
    })
    logins_by_day = {row["_id"]: row["count"] for row in login_rows}
    users_by_day = {row["_id"]: row["count"] for row in user_rows}
    out = []
    total = base_users
    for i in range(days):
        day = (start + timedelta(days=i)).strftime("%Y-%m-%d")
        new_users = users_by_day.get(day, 0)
        total += new_users
        out.append({
            "date": day,
            "logins": logins_by_day.get(day, 0),
            "new_users": new_users,
            "total_users": total,
        })
    return {"days": out, "window_days": days, "new_members": new_members}


# Welcher Bereich welche Aufgabe der Tageszentrale sieht (#1353): dieselben Bereiche wie die Seiten dahinter.
DAILY_TASK_AREAS = {
    "reported_results": "tournaments",
    "schedule_deadlines": "tournaments",
    "moderation_reports": "moderation",
    "contact_messages": "club",
    "billing_cases": "finance",
    "sponsors_expiring": "content",
}


@router.get("/dashboard")
async def dashboard(me: dict = Depends(require_dashboard())):
    """Die Startseite der Verwaltung (#227, #1353): jeder Block nur für den Bereich, dem er gehört - der Kassier bekommt
    die Finanz-Blöcke, die Redaktion die der Redaktion, System den Betrieb. Fehlt ein Bereich, fehlt der Block ganz
    (nicht „0“). Der Wächter verlangt schon die bestätigte Zwei-Faktor-Anmeldung, daher reichen hier die Bereiche."""
    from services.permissions import areas_for
    db = get_db()
    from services.daily_center import dispute_counts
    from services.league_scope import without_league
    held = await areas_for(me, db)
    out: dict = {}
    # Streitfälle getrennt (Paket D, #2262): die der Turniere führen in die Turnierliste, die der Liga in den Leitstand.
    tournament_disputes, league_disputes = await dispute_counts(db) if {"tournaments", "leagues"} & set(held) else (0, None)

    if "tournaments" in held:
        # Turniere ohne Staffeln (Nr. 192): die Zahlen passen zur Turnierliste. „Spiele heute“ zählt weiter alle Spiele des Tages.
        out.update({
            "team_count": await db.teams.count_documents({}),
            "active_tournaments": await db.tournaments.count_documents(without_league({"status": {"$in": ["live", "check_in"]}})),
            "registration_open": await db.tournaments.count_documents(without_league({"status": "registration_open"})),
            "today_matches": await count_matches_by_status(db, {"ready", "in_progress"}),
            "open_disputes": tournament_disputes,
            "active_f1": await db.f1_challenges.count_documents({"status": "live"}),
            "total_tournaments": await db.tournaments.count_documents(without_league()),
            "total_f1_challenges": await db.f1_challenges.count_documents({}),
            "total_events": await db.events.count_documents({}),
            "prize_pickups": {
                "pending": await db.prize_pickups.count_documents({"status": "pending"}),
                "ready": await db.prize_pickups.count_documents({"status": "ready"}),
            },
            "tournament_registrations": {"pending": await db.tournament_registrations.count_documents({"status": "pending"})},
        })
        # Termine heute (#227): Matches, Check-ins und Events - die Seiten dahinter gehören der Turnierleitung.
        try:
            from services.daily_center import today_items
            out["today"] = await today_items(db)
        except Exception:  # noqa: BLE001 - die Tageszentrale darf daran nicht scheitern
            logger.warning("daily center today failed", exc_info=True)
            out["today"] = []
    if "leagues" in held:
        out["league_disputes"] = league_disputes
    if "club" in held:
        out["player_count"] = await db.users.count_documents({"is_active": True})
        out["membership_applications"] = {"pending": await db.membership_applications.count_documents({"status": "pending"})}
    # Tageszentrale (#227): je Aufgabe nur der Bereich, der sie erledigt.
    try:
        from services.daily_center import task_counts
        counts = await task_counts(db)
        out["daily_tasks"] = {key: value for key, value in counts.items() if DAILY_TASK_AREAS.get(key) in held}
    except Exception:  # noqa: BLE001 - die Tageszentrale darf daran nicht scheitern
        logger.warning("daily center failed", exc_info=True)
        out["daily_tasks"] = {}
    # Wo Belege hängen (#842): PDF fehlt, Entwurf älter als 7 Tage, überfällig - nur für den Bereich Finanzen.
    if "finance" in held:
        try:
            from services.billing_orders import attention_counts
            out["finance_attention"] = await attention_counts(db)
        except Exception:  # noqa: BLE001 - die Tageszentrale darf daran nicht scheitern
            logger.warning("finance attention failed", exc_info=True)
            out["finance_attention"] = None
        # Shop-Bestellungen (#1723): wartet auf Freigabe, Fehler, Prüffall, angehalten - die Schnellfilter der Übersicht.
        try:
            from services.shop_order_admin import quick_counts
            out["shop_orders"] = await quick_counts(db)
        except Exception:  # noqa: BLE001 - die Tageszentrale darf daran nicht scheitern
            logger.warning("shop order counts failed", exc_info=True)
            out["shop_orders"] = None
    if "system" in held:
        try:
            out["ops"] = await ops_summary(db)
        except Exception:  # noqa: BLE001 - die Tageszentrale darf daran nicht scheitern
            logger.warning("ops summary failed", exc_info=True)
            out["ops"] = None
        try:
            from services.push_notifications import mobile_push_health_summary
            out["mobile_push"] = await mobile_push_health_summary()
        except Exception:  # noqa: BLE001 - die Tageszentrale darf daran nicht scheitern
            logger.warning("mobile push summary failed", exc_info=True)
            out["mobile_push"] = {"active_tokens": 0, "users_with_tokens": 0, "ticket_errors": 0, "receipt_errors": 0, "error": "Push-Status konnte nicht geladen werden."}
        out["client_logs"] = {
            "open": await db.mobile_client_logs.count_documents({"status": "open"}),
            "critical_open": await db.mobile_client_logs.count_documents({"status": "open", "priority": "critical"}),
            "high_open": await db.mobile_client_logs.count_documents({"status": "open", "priority": "high"}),
        }
        # Discord-Kanal ohne Recht oder gelöscht (#303, #566): nur für den, der es in den Einstellungen beheben kann.
        try:
            from discord_service import broken_targets
            out["discord_broken"] = await broken_targets(db)
        except Exception:  # noqa: BLE001 - die Tageszentrale darf daran nicht scheitern
            logger.warning("discord status failed", exc_info=True)
            out["discord_broken"] = []
    # Letzte Adminaktionen: ganz nur für System; Turnierleitung, Redaktion und Vereinsverwaltung sehen wie bisher, was wann
    # geschah - der Kassier nicht (#1353).
    if held & {"tournaments", "content", "club", "system"}:
        out["recent_audit_logs"] = await _recent_audit_logs(db, full="system" in held)
    return out


async def _recent_audit_logs(db, full: bool) -> list[dict]:
    """Die letzten Adminaktionen auf der Startseite. Vollständige Einträge (mit Gerät und Adresse) liest nur, wer auch das
    Protokoll unter „Betrieb & Logs“ öffnen darf - alle anderen sehen, was wann geschah."""
    projection = {"_id": 0} if full else {"_id": 0, "action": 1, "created_at": 1}
    return await db.audit_logs.find({}, projection).sort("created_at", -1).to_list(20)


@router.get("/mobile-logs")
async def mobile_client_logs(
    limit: int = Query(default=100, ge=1, le=500),
    level: str = "",
    status: str = "",
    priority: str = "",
    platform: str = "",
    user_id: str = "",
    q: str = "",
    me: dict = Depends(require_club_admin()),
):
    db = get_db()
    query = {}
    if level:
        query["level"] = level.strip().lower()
    if status:
        query["status"] = status.strip().lower()
    if priority:
        query["priority"] = priority.strip().lower()
    if platform:
        query["platform"] = platform.strip().lower()
    if user_id:
        query["user_id"] = user_id.strip()
    search = re.escape(q.strip()[:80])
    if search:
        query["$or"] = [
            # Die Kennung von der Fehlerseite (#1230) - auch nur ihr Anfang findet den Eintrag.
            {"id": {"$regex": f"^{search}"}},
            {"message": {"$regex": search, "$options": "i"}},
            {"source": {"$regex": search, "$options": "i"}},
            {"screen": {"$regex": search, "$options": "i"}},
            {"username": {"$regex": search, "$options": "i"}},
            {"display_name": {"$regex": search, "$options": "i"}},
        ]
    return await db.mobile_client_logs.find(query, {"_id": 0}).sort([("priority_rank", 1), ("received_at", -1)]).to_list(limit)


# ---------------------------------------------------------------- Betrieb (#233)

@router.get("/ops/summary")
async def ops_overview(me: dict = Depends(require_club_admin())):
    return await ops_summary(get_db())


@router.get("/ops/errors")
async def ops_errors(
    status: str = Query(default="open", pattern="^(open|resolved|all)$"),
    limit: int = Query(default=100, ge=1, le=500),
    source: str = Query(default="all", pattern="^(all|server|web|app)$"),
    q: str = Query(default="", max_length=200),
    me: dict = Depends(require_club_admin()),
):
    return await errors_overview(get_db(), status=status, limit=limit, source=source, q=q)


async def _ops_audit(db, me: dict, action: str, target_id: str | None, data: dict) -> None:
    """Quittieren, Lösen, Wieder öffnen (#2447) stehen im Adminprotokoll - wer, wann, was."""
    await db.audit_logs.insert_one({"id": new_id(), "action": action, "actor_id": me.get("id"), "target_id": target_id,
                                    "data": data, "created_at": now_utc().isoformat()})


class OpsErrorsResolveBody(BaseModel):
    fingerprints: list[str] = Field(min_length=1, max_length=200)


@router.post("/ops/errors/resolve")
async def ops_errors_resolve_many(body: OpsErrorsResolveBody, me: dict = Depends(require_area("system"))):
    """„Ausgewählte als gelöst“ (#2447): mehrere Fehlergruppen auf einmal."""
    db = get_db()
    wanted = list(dict.fromkeys(str(value)[:64] for value in body.fingerprints if value))
    rows = []
    for fingerprint in wanted:
        row = await set_error_resolved(db, fingerprint, True, actor_id=me.get("id"))
        if row:
            rows.append(row)
    await _ops_audit(db, me, "ops.errors.resolve", None, {"fingerprints": [row["fingerprint"] for row in rows][:50], "count": len(rows)})
    return {"resolved": len(rows), "items": rows}


@router.post("/ops/errors/{fingerprint}/resolve")
async def ops_error_resolve(fingerprint: str, me: dict = Depends(require_area("system"))):
    db = get_db()
    row = await set_error_resolved(db, fingerprint, True, actor_id=me.get("id"))
    if not row:
        raise HTTPException(status_code=404, detail="Fehlergruppe nicht gefunden")
    await _ops_audit(db, me, "ops.errors.resolve", fingerprint, {"fingerprints": [fingerprint], "count": 1})
    return row


@router.post("/ops/errors/{fingerprint}/reopen")
async def ops_error_reopen(fingerprint: str, me: dict = Depends(require_area("system"))):
    db = get_db()
    row = await set_error_resolved(db, fingerprint, False)
    if not row:
        raise HTTPException(status_code=404, detail="Fehlergruppe nicht gefunden")
    await _ops_audit(db, me, "ops.errors.reopen", fingerprint, {"fingerprints": [fingerprint]})
    return row


@router.get("/ops/slow")
async def ops_slow(
    hours: int = Query(default=24, ge=1, le=720),
    limit: int = Query(default=50, ge=1, le=200),
    me: dict = Depends(require_club_admin()),
):
    return await slow_overview(get_db(), hours=hours, limit=limit)


# ---------------------------------------------------------------- Betrieb II (#265)

@router.get("/ops/vitals")
async def ops_vitals(days: int = Query(default=7, ge=1, le=30), me: dict = Depends(require_club_admin())):
    return await vitals_overview(get_db(), days=days)


@router.get("/ops/checks")
async def ops_checks(me: dict = Depends(require_club_admin())):
    return await checks_overview(get_db())


@router.post("/ops/checks/run")
async def ops_checks_run(request: Request, me: dict = Depends(require_club_admin())):
    """Jetzt neu prüfen - mit denselben Alarmen wie der Scheduler. Gedrosselt (#2447): höchstens
    ``RUN_NOW_LIMIT_PER_MINUTE`` Läufe je Minute und Person, die Seite sperrt den Knopf zusätzlich während des Laufs."""
    await enforce_rate_limit(request, "ops:checks-run", limit=RUN_NOW_LIMIT_PER_MINUTE, window_seconds=60, subject=str(me.get("id") or ""),
                             message="Gerade erst geprüft. Bitte warte noch {wait}.")
    db = get_db()
    run = await run_checks(db)
    await alert_red_checks(db, run)
    return run


# ---------------------------------------------------------------- Datei-Nacharbeit (#1046)

@router.get("/ops/file-cleanups")
async def ops_file_cleanups(me: dict = Depends(require_club_admin())):
    """Dateien, deren Löschung scheiterte - offen und aufgegeben, ohne Konto."""
    from services.account_erasure import file_cleanup_overview

    return await file_cleanup_overview(get_db())


@router.post("/ops/file-cleanups/retry")
async def ops_file_cleanups_retry(me: dict = Depends(require_club_admin())):
    """Nach dem Beheben am Server: aufgegebene Einträge bekommen eine neue Runde, alles Offene wird gleich versucht.
    Idempotent - was schon weg ist, gilt als gelöscht."""
    from services.account_erasure import file_cleanup_overview, requeue_file_cleanups, retry_file_cleanups

    db = get_db()
    requeued = await requeue_file_cleanups(db)
    removed = await retry_file_cleanups(db)
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "ops.file_cleanups.retry", "actor_id": me.get("id"), "target_id": None,
        "data": {"requeued": requeued, "removed": removed}, "created_at": now_utc().isoformat(),
    })
    return {"requeued": requeued, "removed": removed, **await file_cleanup_overview(db)}


# ---------------------------------------------------------------- Alarme (#517): Regeln je Ereignisart, Testalarm

class OpsAlertSettingsBody(BaseModel):
    emails: list[str] | str | None = None
    cooldown_minutes: int | None = None
    red_reminder_hours: int | None = None
    rules: dict[str, dict[str, bool]] | None = None
    retention_days: dict[str, int] | None = None
    # Upload-Routen (#2447): höchstens 40 Zeilen zu je 210 Zeichen - als Liste oder Text mit einer Route je Zeile.
    upload_routes: Annotated[list[Annotated[str, Field(max_length=210)]], Field(max_length=40)] | Annotated[str, Field(max_length=9000)] | None = None
    # Fehler-Sammler (#1657): Grenzen prüft ``save_alert_settings`` (Meldung auf Deutsch statt 422).
    spike_threshold: int | None = None
    spike_window_minutes: int | None = None
    daily_summary_hour: int | None = None
    reach_fail_threshold: int | None = None
    reach_recover_threshold: int | None = None
    dolibarr_fail_threshold: int | None = None
    client_group_cap: int | None = None
    alert_hourly_cap: int | None = None
    client_errors_enabled: bool | None = None


@router.get("/ops/alerts")
async def ops_alerts_view(me: dict = Depends(require_club_admin())):
    db = get_db()
    return {
        "settings": await load_alert_settings(db),
        "kinds": [{"key": key, "label": spec["label"], "hint": spec["hint"], "email_allowed": spec.get("email_allowed", True)} for key, spec in ALERT_KINDS.items()],
        "recent": await recent_alerts(db),
    }


@router.put("/ops/alerts")
async def ops_alerts_save(body: OpsAlertSettingsBody, me: dict = Depends(require_area("system"))):
    try:
        return await save_alert_settings(get_db(), body.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/ops/alerts/test")
async def ops_alerts_test(me: dict = Depends(require_area("system"))):
    """Geht alle Wege, die irgendeine Regel nutzt - ohne Sperrfrist."""
    return await send_test_alert(get_db())


HREFS = {
    "uploads": "/admin/media", "client": "/admin/ops?tab=app", "audit": "/admin/ops?tab=events&source=audit",
    "email": "/admin/ops?tab=events&source=email", "mail_queue": "/admin/settings/mail-queue", "server": "/admin/ops?tab=errors",
    "checks": "/admin/ops?tab=checks", "alerts": "/admin/ops?tab=alerts", "sync": "/admin/dolibarr", "bot": "/admin/integrations/discord",
}
SEVERITY_FILTERS = {"problem": {"error", "warn"}, "error": {"error"}, "warn": {"warn"}, "info": {"info"}, "success": {"success"}}
CLIENT_SOURCE_LABELS = {"web": "Website", "app": "App"}


def _error_title(row: dict) -> str:
    """Fehlergruppe in der Ereignisliste; Gruppen aus Website und App (#1657) tragen ihre Quelle vorn."""
    title = f"{row.get('error_type') or 'Fehler'} · {row.get('method') or ''} {row.get('route') or ''}".strip()
    label = CLIENT_SOURCE_LABELS.get(row.get("source") or "")
    return " ".join(f"{label} · {title}".split()) if label else title


def _error_subtitle(row: dict) -> str:
    if row.get("source") in CLIENT_SOURCE_LABELS:
        return f"{row.get('count') or 1}×"
    return f"{row.get('count') or 1}× · HTTP {row.get('status_code') or '?'} · {row.get('actor') or ''}".strip(" ·")


async def _discord_guild_names(db) -> dict[str, str]:
    """Servernamen für das Versand-Log (#627); der Hauptserver heißt so, auch wenn er umbenannt wurde."""
    names = {}
    async for row in db.discord_guilds.find({}, {"_id": 0, "guild_id": 1, "name": 1, "role": 1}):
        names[str(row["guild_id"])] = f"{row.get('name') or row['guild_id']}{' (Hauptserver)' if row.get('role') == 'main' else ''}"
    return names


def _discord_log_line(row: dict, names: dict[str, str]) -> str:
    """„Discord · Rocket League · Querverweis“ - der Server je Meldung (#627)."""
    parts = ["discord"]
    guild_id = str(row.get("guild_id") or "")
    if guild_id:
        parts.append(names.get(guild_id) or f"Server {guild_id}")
    if row.get("crossref"):
        parts.append("Querverweis")
    return " · ".join(parts)


def _vienna_short(value) -> str:
    """„27.10. 07:39“ in Wiener Zeit - für Texte, die auch in der CSV stehen."""
    from zoneinfo import ZoneInfo

    moment = as_utc(value)
    if moment is None:
        return str(value or "")
    return moment.astimezone(ZoneInfo("Europe/Vienna")).strftime("%d.%m. %H:%M")


def _episode_detail(row: dict) -> str:
    """Ein Zustand der Auto-Checks (#2080): seit wann, wie oft geprüft, zuletzt wann, und die Ampel-Zähler des letzten Laufs."""
    since, last = _vienna_short(row.get("since")), _vienna_short(row.get("last_at"))
    if since[:6] == last[:6]:
        last = last[7:]
    counts = row.get("counts") or {}
    return (f"seit {since} · {int(row.get('runs') or 1)}× geprüft · zuletzt {last}\n"
            f"{counts.get('crit', 0)} rot · {counts.get('warn', 0)} gelb · {counts.get('ok', 0)} grün")


def _since_iso_hours(hours: int) -> str:
    from datetime import timedelta
    return (now_utc() - timedelta(hours=int(hours))).isoformat() if hours else ""


def _with_state(item: dict, row: dict | None = None, *, ack_id: str = "", acknowledged: dict | None = None, resolved: tuple[str, str] | None = None,
                problem: bool | None = None, spec_source: str | None = None) -> dict:
    """Stand eines Eintrags (#2447): ``open`` (Problem, weder quittiert noch behoben), ``acknowledged_at``/``acknowledged_by``
    (die Kennung, ``_named`` macht daraus den Namen), ``resolved_at``/``resolved_label`` („behoben“, „abgelöst“ …) und
    ``ackable`` mit ``ack_id`` - dieser Wert geht an ``POST /ops/events/ack``."""
    if acknowledged is None and row is not None and spec_source:
        if ops_acks.ack_valid(row, ops_acks.SPECS[spec_source].time_keys):
            acknowledged = {"at": row.get("acknowledged_at"), "by": row.get("acknowledged_by")}
    is_problem = item.get("severity") in {"error", "warn"} if problem is None else problem
    item["ack_id"] = ack_id if is_problem else ""
    item["acknowledged_at"] = str((acknowledged or {}).get("at") or "")
    item["acknowledged_by"] = str((acknowledged or {}).get("by") or "")
    item["resolved_at"] = str((resolved or ("", ""))[0] or "")
    item["resolved_label"] = (resolved or ("", ""))[1]
    item["open"] = bool(is_problem and not acknowledged and not resolved)
    item["ackable"] = bool(item["open"] and item["ack_id"])
    return item


async def _named(db, sources: list[dict]) -> None:
    """Wer quittiert hat - der Name kommt erst beim Lesen aus der Kennung (gelöschtes Konto: „Gelöschter User“)."""
    items = [item for source in sources for item in source["items"] if item.get("acknowledged_by")]
    names = await ops_acks.actor_names(db, [item["acknowledged_by"] for item in items])
    for item in items:
        item["acknowledged_by"] = _masked_log_text(names.get(item["acknowledged_by"], ""), 120)


async def _rows(db, source: str, query: dict, sort, limit: int, open_only: bool, projection: dict | None = None) -> list[dict]:
    """Die Zeilen einer Quelle - mit ``open_only`` (#2447) gleich in der Datenbank nur die offenen Probleme."""
    if open_only:
        return await ops_acks.problem_rows(db, source, query, sort, limit, projection=projection)
    collection = getattr(db, ops_acks.SPECS[source].collection)
    return await collection.find(query, projection or {"_id": 0}).sort(sort).limit(limit).to_list(limit)


async def _log_sources(db, safe_limit: int, *, since_iso: str = "", open_only: bool = False) -> list[dict]:
    """Alle Ereignisquellen als eine Liste je Quelle (#517 Teil 2): Uploads, App-Logs, Adminaktionen,
    E-Mail-Versand, Mail-Warteschlange, Serverfehler, Auto-Checks, Alarme, Dolibarr-Abgleich, Discord-Bot.
    Ohne Namen, Adressen oder Tokens - so, wie die Quellen es selbst schon halten.

    Jeder Eintrag trägt seinen Stand (#2447, ``_with_state``); ``problem_count`` je Quelle zählt nur Offenes
    (``ops_acks.open_count``). ``open_only`` holt je Quelle nur offene Probleme - für „Neueste Probleme“."""
    def since(field: str) -> dict:
        return {field: {"$gte": since_iso}} if since_iso else {}

    upload_rows = await _rows(db, "uploads", since("created_at"), [("created_at", -1)], safe_limit, open_only)
    upload_items = [
        _with_state(_log_item("uploads", "Uploads", HREFS["uploads"], row,
                              severity="success" if row.get("status") == "success" else "warn" if row.get("status") == "client_failed" else "error",
                              status=row.get("status") or "", title=row.get("filename") or "Upload",
                              subtitle=" · ".join(filter(None, [row.get("kind"), row.get("media_scope"), row.get("mime")])),
                              detail=row.get("detail") or (row.get("result") or {}).get("url") or "", time_keys=("created_at",)),
                    row, ack_id=row.get("id") or "", spec_source="uploads", problem=row.get("status") in {"failed", "client_failed"})
        for row in upload_rows
    ]

    client_rows = await _rows(db, "client", since("received_at"), [("priority_rank", 1), ("received_at", -1)], safe_limit, open_only)
    client_items = []
    for row in client_rows:
        level = row.get("level") or "info"
        severity = "error" if level in {"fatal", "error"} else "warn" if level == "warn" else "info"
        status = row.get("status") or level
        # In den App-Logs gelöst oder ignoriert (Stand je Meldung) heißt hier: erledigt.
        done = {"resolved": "gelöst", "ignored": "ignoriert"}.get(status)
        client_items.append(_with_state(
            _log_item("client", "App-Logs", HREFS["client"], row, severity=severity, status=status,
                      title=row.get("message") or row.get("error_name") or "Client-Log",
                      subtitle=" · ".join(filter(None, [row.get("source"), row.get("screen"), row.get("display_name") or row.get("username"), row.get("platform")])),
                      detail=row.get("stack") or row.get("context") or "", time_keys=("received_at", "created_at")),
            row, ack_id=row.get("id") or "", spec_source="client", resolved=(row.get("resolved_at") or "", done) if done else None,
            problem=severity in {"error", "warn"} and status in {"open", "resolved", "ignored"}))

    audit_rows = [] if open_only else await db.audit_logs.find(since("created_at"), {"_id": 0}).sort("created_at", -1).limit(safe_limit).to_list(safe_limit)
    audit_items = [
        _with_state(_log_item("audit", "Adminaktionen", HREFS["audit"], row, severity="info", status="audit", title=row.get("action") or "Admin-Aktion",
                              subtitle=" · ".join(filter(None, [row.get("actor_display_name") or row.get("actor_username") or row.get("actor_id"), row.get("target_id")])),
                              detail=row.get("data") or "", time_keys=("created_at",)), problem=False)
        for row in audit_rows
    ] if not open_only else []

    email_rows = await _rows(db, "email", since("created_at"), [("created_at", -1)], safe_limit, open_only)
    guild_names = await _discord_guild_names(db) if any(row.get("channel") == "discord" for row in email_rows) else {}
    email_items = []
    for row in email_rows:
        status = row.get("status") or ""
        severity = "success" if status == "sent" else "error" if status == "failed" else "warn" if status == "skipped" else "info"
        discord = row.get("channel") == "discord"
        subtitle = _discord_log_line(row, guild_names) if discord else " · ".join(filter(None, [row.get("channel") or "email", row.get("to")]))
        item = _log_item("email", "E-Mail-Versand", HREFS["email"], row, severity=severity, status=status,
                         title=row.get("template_key") or row.get("event_key") or row.get("subject") or "Versand",
                         subtitle=subtitle, detail=row.get("error") or row.get("message_id") or "", time_keys=("created_at",))
        if discord:
            item["guild_id"] = str(row.get("guild_id") or "")
            # „Erneut senden“ (#2112): nur fehlgeschlagene Meldungen mit gespeichertem Inhalt - wie die Route es prüft.
            item["resendable"] = status == "failed" and bool(row.get("payload")) and bool(row.get("id"))
        email_items.append(_with_state(item, row, ack_id=row.get("id") or "", spec_source="email"))

    queue_rows = await _rows(db, "mail_queue", since("created_at"), [("created_at", -1)], safe_limit, open_only, projection={"_id": 0, "html": 0})
    queue_items = []
    for row in queue_rows:
        status = row.get("status") or ""
        severity = "success" if status == "sent" else "error" if status == "failed" else "warn" if status == "skipped" else "info"
        queue_items.append(_with_state(
            _log_item("mail_queue", "Mail-Warteschlange", HREFS["mail_queue"], row, severity=severity, status=status,
                      title=row.get("template_key") or row.get("subject") or "Mail-Job",
                      subtitle=" · ".join(filter(None, [row.get("to"), f"{row.get('attempts', 0)} Versuch(e)"])),
                      detail=row.get("last_error") or row.get("next_attempt_at") or row.get("message_id") or "", time_keys=("updated_at", "created_at")),
            row, ack_id=row.get("id") or "", spec_source="mail_queue", problem=status == "failed"))

    # Serverfehler (Gruppen), Auto-Checks, Alarme - bisher nur unter Betrieb, jetzt auch in der Liste. Quittieren heißt bei
    # einer Fehlergruppe „gelöst“ (#2447) - tritt sie wieder auf, ist sie wieder offen.
    error_query = {**since("last_seen_at"), **({"resolved_at": None} if open_only else {})}
    error_rows = await db.ops_errors.find(error_query, {"_id": 0, "stack": 0}).sort("last_seen_at", -1).limit(safe_limit).to_list(safe_limit)
    server_items = [
        _with_state(_log_item("server", "Fehler", HREFS["server"], row, severity="info" if row.get("resolved_at") else "error",
                              status="gelöst" if row.get("resolved_at") else "offen",
                              title=_error_title(row),
                              subtitle=_error_subtitle(row),
                              detail=row.get("message") or row.get("version") or "", time_keys=("last_seen_at", "first_seen_at")),
                    ack_id=row.get("fingerprint") or "", problem=True,
                    acknowledged={"at": row.get("resolved_at"), "by": row.get("resolved_by")} if row.get("resolved_at") else None)
        for row in error_rows
    ]

    # Auto-Checks (#2080): ein Eintrag je Zustand statt je Lauf - „seit … · 92× geprüft · zuletzt …“; ein laufender
    # Zustand zählt, solange sein letzter Lauf im Zeitraum liegt. Ein beendeter Zustand ist von selbst erledigt (#2447):
    # „behoben“, wenn danach alles grün war, sonst „abgelöst“ vom nächsten Stand.
    check_rows = await _rows(db, "checks", {**since("last_at"), "status": {"$ne": "ok"}}, [("since", -1), ("_id", -1)], safe_limit, open_only,
                             projection={"_id": 0, "expires_at": 0})
    check_items = [
        _with_state(_log_item("checks", "Auto-Checks", HREFS["checks"], row, severity="error" if row.get("status") == "crit" else "warn", status=row.get("status") or "",
                              title="Auto-Checks rot" if row.get("status") == "crit" else "Auto-Checks gelb",
                              subtitle=", ".join(row.get("failing") or []),
                              detail=_episode_detail(row),
                              time_keys=("since", "last_at")),
                    row, ack_id=row.get("id") or "", spec_source="checks", resolved=ops_acks.episode_resolution(row))
        for row in check_rows
    ]

    # Alarme (#2447): mit Gegenstück (Prüfung wieder grün, Fehlergruppe gelöst, Abgleich grün, Bot verbunden) von selbst behoben.
    alert_query = {**since("at"), **({"kind": {"$ne": "test"}, "resolved_at": None} if open_only else {})}
    alert_rows = await db.ops_alert_log.find(alert_query, {"_id": 0}).sort("at", -1).limit(safe_limit).to_list(safe_limit)
    alert_resolved = await ops_acks.alert_resolutions(db, [row for row in alert_rows if row.get("kind") != "test"])
    alert_items = [
        _with_state(_log_item("alerts", "Alarme", HREFS["alerts"], row, severity="warn" if row.get("kind") != "test" else "info", status=row.get("kind") or "",
                              title=row.get("title") or "Alarm",
                              subtitle=", ".join(row.get("channels") or []) or "kein Weg eingerichtet",
                              detail=row.get("description") or "", time_keys=("at",)),
                    row, ack_id=row.get("id") or "", spec_source="alerts",
                    resolved=(alert_resolved[row["id"]], "behoben") if row.get("id") in alert_resolved else None)
        for row in alert_rows
    ]

    sync_state = await db.settings.find_one({"id": "dolibarr_sync_state"}, {"_id": 0}) or {}
    sync_items = []
    last_error = sync_state.get("last_error") if isinstance(sync_state.get("last_error"), dict) else None
    if last_error:
        sync_ack = sync_state.get("ack") if not ops_acks.sync_open(sync_state) else None
        sync_items.append(_with_state(
            _log_item("sync", "Dolibarr-Abgleich", HREFS["sync"], {"at": sync_state.get("last_run_at") or last_error.get("at")}, severity="error", status="rot",
                      title="Dolibarr-Abgleich rot", subtitle=str(last_error.get("kind") or ""), detail=last_error.get("text") or "", time_keys=("at",)),
            ack_id="current", acknowledged=sync_ack))
    elif sync_state.get("last_ok_at") and not open_only:
        sync_items.append(_with_state(_log_item("sync", "Dolibarr-Abgleich", HREFS["sync"], {"at": sync_state.get("last_ok_at")}, severity="success", status="grün",
                                                title="Dolibarr-Abgleich grün", subtitle="", detail="", time_keys=("at",))))
    if since_iso:
        sync_items = [item for item in sync_items if (item.get("time") or "") >= since_iso]

    bot_state = await db.settings.find_one({"id": "discord_bot_state"}, {"_id": 0}) or {}
    bot_items = []
    if bot_state:
        bot_error = bot_state.get("last_error") or bot_state.get("error")
        status = str(bot_state.get("status") or ("online" if bot_state.get("running") else ""))
        if bot_error:
            bot_ack = bot_state.get("ack") if not ops_acks.bot_open(bot_state) else None
            bot_items.append(_with_state(
                _log_item("bot", "Discord-Bot", HREFS["bot"], bot_state, severity="error", status=status or "fehler", title="Discord-Bot: Fehler",
                          subtitle=str(bot_state.get("guild_name") or ""), detail=bot_error, time_keys=("updated_at",)),
                ack_id="current", acknowledged=bot_ack))
        elif status and not open_only:
            bot_items.append(_with_state(_log_item("bot", "Discord-Bot", HREFS["bot"], bot_state, severity="success" if status == "online" else "info", status=status,
                                                   title=f"Discord-Bot {status}", subtitle=str(bot_state.get("guild_name") or ""), detail="", time_keys=("updated_at",))))
    if since_iso:
        bot_items = [item for item in bot_items if (item.get("time") or "") >= since_iso]

    if open_only:
        server_items, check_items, alert_items, client_items, email_items, queue_items, upload_items, sync_items, bot_items = (
            [item for item in items if item["open"]]
            for items in (server_items, check_items, alert_items, client_items, email_items, queue_items, upload_items, sync_items, bot_items))

    sources = [
        _source_summary("server", "Fehler", HREFS["server"], total=await db.ops_errors.count_documents({}), problem_count=await ops_acks.open_count(db, "server"), items=server_items, tone="danger"),
        _source_summary("checks", "Auto-Checks", HREFS["checks"], total=await db.ops_check_episodes.count_documents({}), problem_count=await ops_acks.open_count(db, "checks"), items=check_items, tone="danger"),
        _source_summary("alerts", "Alarme", HREFS["alerts"], total=await db.ops_alert_log.count_documents({}), problem_count=await ops_acks.open_count(db, "alerts"), items=alert_items, tone="warn"),
        _source_summary("client", "App-Logs", HREFS["client"], total=await db.mobile_client_logs.count_documents({}), problem_count=await ops_acks.open_count(db, "client"), items=client_items, tone="danger"),
        _source_summary("email", "E-Mail-Versand", HREFS["email"], total=await db.email_logs.count_documents({}), problem_count=await ops_acks.open_count(db, "email"), items=email_items, tone="warn"),
        _source_summary("mail_queue", "Mail-Warteschlange", HREFS["mail_queue"], total=await db.mail_jobs.count_documents({}), problem_count=await ops_acks.open_count(db, "mail_queue"), items=queue_items, tone="warn"),
        _source_summary("audit", "Adminaktionen", HREFS["audit"], total=await db.audit_logs.count_documents({}), problem_count=0, items=audit_items, tone="info"),
        _source_summary("uploads", "Uploads", HREFS["uploads"], total=await db.upload_events.count_documents({}), problem_count=await ops_acks.open_count(db, "uploads"), items=upload_items, tone="warn"),
        _source_summary("sync", "Dolibarr-Abgleich", HREFS["sync"], total=len(sync_items), problem_count=await ops_acks.open_count(db, "sync"), items=sync_items, tone="danger"),
        _source_summary("bot", "Discord-Bot", HREFS["bot"], total=len(bot_items), problem_count=await ops_acks.open_count(db, "bot"), items=bot_items, tone="danger"),
    ]
    await _named(db, sources)
    return sources


@router.get("/logs")
async def admin_logs_overview(limit: int = Query(default=80, ge=1, le=200), me: dict = Depends(require_club_admin())):
    db = get_db()
    safe_limit = _safe_log_limit(limit)
    sources = await _log_sources(db, safe_limit)
    combined = sorted([item for source in sources for item in source["items"]], key=lambda item: item.get("time") or "", reverse=True)[:safe_limit * 2]
    return {
        "sources": sources,
        "combined": combined,
        "summary": {
            "total": sum(source["total"] for source in sources),
            "problem_count": sum(source["problem_count"] for source in sources),
            "latest_at": max((source["latest_at"] for source in sources), default=""),
        },
    }


@router.get("/ops/events")
async def ops_events(source: str = "all", severity: str = "all", hours: int = Query(default=168, ge=0, le=24 * 366), q: str = "",
                     limit: int = Query(default=200, ge=1, le=500), format: str = "json", guild: str = "",
                     state: str = Query(default="unacked", pattern="^(open|unacked|all)$"),
                     me: dict = Depends(require_area("system"))):
    """Ereignisse aller Quellen in einer Liste (#517 Teil 2): Filter nach Quelle, Schwere, Zeitraum und Text;
    `format=csv` liefert dieselbe Auswahl als Datei. Zustand und Zähler je Quelle kommen mit. ``guild`` (#627):
    nur Discord-Meldungen dieses Servers. ``state`` (#2447): ``unacked`` (Vorgabe) blendet Quittiertes aus, ``all``
    zeigt es („Quittierte zeigen“), ``open`` nur offene Probleme - weder quittiert noch von selbst behoben."""
    db = get_db()
    # Stand dieser Antwort (#2447): „Alle quittieren“ schickt ihn als ``until`` zurück.
    as_of = now_utc().isoformat()
    since_iso = _since_iso_hours(hours)
    sources = await _log_sources(db, _safe_log_limit(min(limit, 200)), since_iso=since_iso, open_only=state == "open")
    wanted = {part.strip() for part in str(source or "all").split(",") if part.strip()} - {"all", ""}
    severities = SEVERITY_FILTERS.get(str(severity or "all").lower())
    needle = str(q or "").strip().lower()
    items = []
    for entry in sources:
        if wanted and entry["key"] not in wanted:
            continue
        for item in entry["items"]:
            if severities and item.get("severity") not in severities:
                continue
            if needle and needle not in " ".join(str(item.get(key) or "") for key in ("source_label", "title", "subtitle", "detail", "status")).lower():
                continue
            if guild and item.get("guild_id") != guild:
                continue
            if state == "open" and not item.get("open"):
                continue
            if state == "unacked" and item.get("acknowledged_at"):
                continue
            items.append(item)
    items.sort(key=lambda item: item.get("time") or "", reverse=True)
    items = items[:limit]
    if str(format).lower() == "csv":
        import csv
        import io
        from fastapi.responses import Response
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(["Zeit", "Schwere", "Quelle", "Status", "Titel", "Details", "Weitere Angaben"])
        for item in items:
            # Nur aus den gekürzten Feldern, zur Sicherheit noch einmal gekürzt (#1505).
            writer.writerow([mask_addresses(item.get(key)) for key in ("time", "severity", "source_label", "status", "title", "subtitle", "detail")])
        return Response(content="﻿" + buffer.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="ereignisse.csv"'})
    return {
        "as_of": as_of,
        "items": items,
        "sources": [{key: value for key, value in entry.items() if key != "items"} for entry in sources],
        "summary": {
            "shown": len(items),
            "problem_count": sum(source["problem_count"] for source in sources),
            "latest_at": max((source["latest_at"] for source in sources), default=""),
        },
        "filters": {"source": sorted(wanted) or ["all"], "severity": severity, "hours": hours, "q": mask_addresses(q), "limit": limit, "guild": guild,
                    "state": state},
        # Server für den Filter (#627) - erst ab zwei Servern sinnvoll.
        "guilds": [{"guild_id": guild_id, "name": mask_addresses(name)} for guild_id, name in sorted((await _discord_guild_names(db)).items(), key=lambda pair: pair[1].lower())],
    }


class OpsAckBody(BaseModel):
    source: str = Field(max_length=40)
    id: str = Field(default="", max_length=200)


class OpsAckItem(BaseModel):
    source: str = Field(max_length=40)
    id: str = Field(max_length=200)


class OpsAckAllBody(BaseModel):
    """Ohne ``items``: alles Offene der ``sources`` (Überblick, ohne Filter). Mit ``items``: genau diese gezeigten
    Einträge (Ereignisse mit Filter). ``until``: der Stand beim Laden (``as_of``) - was danach auftrat, bleibt offen."""
    sources: list[str] | None = Field(default=None, max_length=20)
    items: list[OpsAckItem] | None = Field(default=None, max_length=500)
    until: str | None = Field(default=None, max_length=40)


@router.post("/ops/events/ack")
async def ops_event_ack(body: OpsAckBody, me: dict = Depends(require_area("system"))):
    """Einen Eintrag quittieren (#2447) - und alle offenen mit derselben Quelle, Art und demselben Schlüssel
    (``ops_acks.SPECS``). Er verschwindet aus „Neueste Probleme“ und den Zählern; tritt er wieder auf, ist er wieder offen."""
    if body.source not in ops_acks.ACKABLE_SOURCES:
        raise HTTPException(status_code=400, detail="Diese Quelle lässt sich nicht quittieren.")
    db = get_db()
    try:
        result = await ops_acks.acknowledge(db, body.source, body.id, me)
    except LookupError:
        raise HTTPException(status_code=404, detail="Eintrag nicht gefunden - vielleicht schon erledigt.")
    except ops_acks.NotOpen:
        raise HTTPException(status_code=409, detail="Kein offenes Problem - schon quittiert, erledigt oder gar kein Fehler.")
    await _ops_audit(db, me, "ops.event.ack", f"{body.source}:{body.id}"[:240], {"source": body.source, **result})
    return {"source": body.source, **result}


@router.post("/ops/events/ack-all")
async def ops_events_ack_all(body: OpsAckAllBody, me: dict = Depends(require_area("system"))):
    """„Alle quittieren“ (#2447): ohne Filter alles Offene der Quellen, mit Filter genau die gezeigten Einträge - jeweils
    nur, was bis zum Laden der Seite auftrat. Die Seite fragt vorher nach; die Antwort nennt die wirklich quittierten."""
    until = None
    if body.until:
        stamp = ops_acks.moment(body.until)
        if stamp is None:
            raise HTTPException(status_code=400, detail="Ungültiger Zeitpunkt.")
        until = stamp.astimezone(timezone.utc).isoformat()
    db = get_db()
    if body.items is not None:
        done = await ops_acks.acknowledge_items(db, [item.model_dump() for item in body.items], me, until=until)
        scope = sorted({item.source for item in body.items})
    else:
        wanted = [source for source in (body.sources or []) if source in ops_acks.ACKABLE_SOURCES]
        if body.sources and not wanted:
            raise HTTPException(status_code=400, detail="Diese Quellen lassen sich nicht quittieren.")
        done = await ops_acks.acknowledge_all(db, wanted or None, me, until=until)
        scope = wanted or ["all"]
    total = sum(done.values())
    if total:
        await _ops_audit(db, me, "ops.event.ack_all", None, {"sources": scope, "counts": done, "count": total, "until": until})
    return {"acknowledged": done, "total": total}


@router.patch("/mobile-logs/{log_id}")
async def update_mobile_client_log(log_id: str, body: MobileLogPatch, me: dict = Depends(require_club_admin())):
    db = get_db()
    update = {"updated_at": now_utc().isoformat()}
    if body.status is not None:
        status = body.status.strip().lower()
        if status not in {"open", "info", "resolved", "ignored"}:
            raise HTTPException(status_code=400, detail="Ungültiger Status")
        update["status"] = status
        if status == "resolved":
            update["resolved_at"] = now_utc().isoformat()
            update["resolved_by"] = me["id"]
    if body.admin_note is not None:
        update["admin_note"] = body.admin_note.strip()[:2000]
    result = await db.mobile_client_logs.update_one({"id": log_id}, {"$set": update})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Log nicht gefunden")
    return await db.mobile_client_logs.find_one({"id": log_id}, {"_id": 0})


@router.get("/mobile-push/users")
async def mobile_push_users(q: str = "", limit: int = Query(default=40, ge=1, le=100), me: dict = Depends(require_club_admin())):
    db = get_db()
    token_rows = await db.mobile_push_tokens.find(
        {},
        {
            "_id": 0,
            "user_id": 1,
            "token": 1,
            "platform": 1,
            "enabled": 1,
            "updated_at": 1,
            "last_sent_at": 1,
            "last_ticket_status": 1,
            "last_ticket_error": 1,
            "last_receipt_status": 1,
            "last_receipt_error": 1,
        },
    ).sort("updated_at", -1).to_list(500)
    user_ids = list({row.get("user_id") for row in token_rows if row.get("user_id")})
    users = await db.users.find(
        {"id": {"$in": user_ids}},
        {"_id": 0, "id": 1, "username": 1, "display_name": 1, "email": 1, "role": 1},
    ).to_list(500)
    user_by_id = {user["id"]: user for user in users if user.get("id")}
    needle = q.strip().lower()
    rows = []
    for user_id in user_ids:
        user = user_by_id.get(user_id) or {"id": user_id}
        haystack = " ".join(str(user.get(key) or "") for key in ("username", "display_name", "email", "id")).lower()
        if needle and needle not in haystack:
            continue
        tokens = [row for row in token_rows if row.get("user_id") == user_id]
        enabled_tokens = [row for row in tokens if row.get("enabled") is not False]
        latest = tokens[0] if tokens else {}
        # Rot nur bei einem Fehler an einem aktiven Gerät (#2467) - ein abgemeldetes altes Handy ist kein Problem.
        active_error = next((row.get("last_receipt_error") or row.get("last_ticket_error") for row in enabled_tokens
                             if row.get("last_receipt_error") or row.get("last_ticket_error")), None)
        rows.append({
            **user,
            "token_count": len(tokens),
            "enabled_token_count": len(enabled_tokens),
            "disabled_token_count": len(tokens) - len(enabled_tokens),
            "has_enabled_token": bool(enabled_tokens),
            "active_error": active_error,
            "platforms": sorted({row.get("platform") or "unknown" for row in tokens}),
            "latest_token_preview": _token_preview(latest.get("token")),
            "latest_updated_at": latest.get("updated_at"),
            "last_sent_at": latest.get("last_sent_at"),
            "last_ticket_status": latest.get("last_ticket_status"),
            "last_ticket_error": latest.get("last_ticket_error"),
            "last_receipt_status": latest.get("last_receipt_status"),
            "last_receipt_error": latest.get("last_receipt_error"),
        })
    return rows[:limit]


@router.get("/mobile-push/status/{user_id}")
async def mobile_push_status_for_user(user_id: str, me: dict = Depends(require_club_admin())):
    db = get_db()
    user = await db.users.find_one(
        {"id": user_id},
        {"_id": 0, "id": 1, "username": 1, "display_name": 1, "email": 1},
    )
    if not user:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")
    tokens = await db.mobile_push_tokens.find({"user_id": user_id}, {"_id": 0}).sort("updated_at", -1).to_list(20)
    for token in tokens:
        token["token_preview"] = _token_preview(token.get("token"))
        token.pop("token", None)
        # Die Installations-Kennung (#2467) ist so vertraulich wie der Token; die Verwaltung braucht sie nicht.
        token.pop("installation_id", None)
    return {
        "user": user,
        "tokens": tokens,
        "enabled_count": len([row for row in tokens if row.get("enabled") is not False]),
        # Alle abgemeldeten (#2467), auch über die 20 gezeigten hinaus - so viele entfernt „Alte Geräte entfernen“.
        "disabled_count": await db.mobile_push_tokens.count_documents({"user_id": user_id, "enabled": False}),
        "has_enabled_token": any(row.get("enabled") is not False for row in tokens),
    }


@router.delete("/mobile-push/old-devices/{user_id}")
async def mobile_push_remove_old_devices(user_id: str, me: dict = Depends(require_club_admin())):
    """Alte Geräte entfernen (#2467): nur abgemeldete Einträge der Person; aktive bleiben. Steht im Adminprotokoll."""
    db = get_db()
    if not await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1}):
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")
    result = await db.mobile_push_tokens.delete_many({"user_id": user_id, "enabled": False})
    removed = int(getattr(result, "deleted_count", 0) or 0)
    await _ops_audit(db, me, "mobile_push.old_devices.remove", user_id, {"removed": removed})
    return {"ok": True, "removed": removed}


@router.post("/mobile-push/test")
async def mobile_push_test(body: MobilePushTestCreate, me: dict = Depends(require_club_admin())):
    target_id = body.user_id or me["id"]
    # Der Test landet auch im Postfach der Person (#2119 ML8) - dort als Test erkennbar, nicht als normale Meldung.
    title = body.title.strip() or "Push an dein Handy"
    if not title.lower().startswith("test"):
        title = f"Test: {title}"
    notification = await create_user_notification(
        target_id,
        title=title,
        body=body.body.strip() or "Wenn du diese Nachricht am Handy siehst, funktionieren Push-Benachrichtigungen.",
        url="/profile?tab=inbox",
        kind="admin_push_test",
        meta={"admin_test": True, "sent_by": me["id"]},
    )
    if not notification:
        raise HTTPException(status_code=400, detail="Benachrichtigung konnte nicht erstellt werden")
    return {"ok": True, "notification": notification}


@router.post("/mobile-push/receipts/{user_id}")
async def mobile_push_receipts_for_user(user_id: str, me: dict = Depends(require_club_admin())):
    db = get_db()
    exists = await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1})
    if not exists:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")
    from services.push_notifications import check_mobile_push_receipts_for_user
    return await check_mobile_push_receipts_for_user(user_id)


@router.post("/mobile-push/receipts")
async def mobile_push_receipts_all(me: dict = Depends(require_club_admin())):
    from services.push_notifications import check_recent_mobile_push_receipts
    return await check_recent_mobile_push_receipts(limit=200)


def _upload_status() -> dict:
    upload_dir = pathlib.Path(os.environ.get("UPLOAD_DIR", "/app/backend/uploads"))
    public_dir = upload_dir / "public"
    doc_dir = upload_dir / "documents"
    checks = []
    for label, path in (("uploads", upload_dir), ("public", public_dir), ("documents", doc_dir)):
        error = ""
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe = path / ".tls-write-test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
        except Exception:
            logger.warning("upload directory write check failed for %s", label, exc_info=True)
            error = "Schreibtest fehlgeschlagen."
            try:
                (path / ".tls-write-test").unlink(missing_ok=True)
            except Exception:
                logger.debug("upload directory probe cleanup failed for %s", label, exc_info=True)
        exists = path.exists() and path.is_dir()
        writable = os.access(path, os.W_OK) if exists else False
        write_test = exists and not error
        checks.append({
            "label": label,
            "path": str(path),
            "exists": exists,
            "writable": writable,
            "write_test": write_test,
            "ok": exists and writable and write_test,
            "error": error,
        })
    return {"ok": all(c["ok"] for c in checks), "checks": checks}


def _system_status_summary(payload: dict) -> dict:
    """Für Admin-Bereiche ohne „System“: ob etwas läuft - ohne Server-Namen, Absender, Pfade und Fehlertexte."""
    smtp = payload.get("smtp") or {}
    discord = payload.get("discord") or {}
    scheduler = payload.get("scheduler") or {}
    push = payload.get("mobile_push") or {}
    queue = payload.get("mail_queue") or {}
    return {
        "database": {"ok": bool((payload.get("database") or {}).get("ok"))},
        "smtp": {"ok": bool(smtp.get("ok")), "provider": smtp.get("provider") or "", "host": "", "sender_email": "",
                 "latest_problem": None},
        "discord": {key: bool(discord.get(key)) for key in ("ok", "configured", "bot_enabled", "enabled")} | {"latest": None},
        "uploads": {"ok": bool((payload.get("uploads") or {}).get("ok"))},
        "scheduler": {"running": bool(scheduler.get("running")),
                      "jobs": [{"id": job.get("id")} for job in scheduler.get("jobs") or [] if isinstance(job, dict)]},
        "mobile_push": {key: push.get(key, 0) for key in ("active_tokens", "users_with_tokens", "ticket_errors", "receipt_errors")},
        "mail_queue": {key: queue.get(key, 0) for key in ("pending", "sending", "sent", "failed", "skipped")},
    }


def _change_bus_status() -> dict:
    from services import change_bus
    return change_bus.status()


def _leader_status() -> dict:
    """Leader-Sperre (#1803): Führt dieser Prozess Planer und Discord-Bot aus? Bei mehreren Workern antwortet ein
    beliebiger - steht hier „nicht Leader“, läuft der Planer in einem anderen Prozess."""
    try:
        from services import leader
        return leader.status()
    except Exception:
        logger.warning("leader status failed", exc_info=True)
        return {"election": False, "running": False, "leader": False}


@router.get("/system-status")
async def system_status(me: dict = Depends(require_any_admin())):
    db = get_db()
    mail = await db.settings.find_one({"id": "mail"}, {"_id": 0}) or {}
    discord = await db.settings.find_one({"id": "discord"}, {"_id": 0}) or {}
    latest_mail_error = await db.email_logs.find_one(
        {
            "status": {"$in": ["failed", "skipped"]},
            "$or": [{"channel": {"$exists": False}}, {"channel": {"$ne": "discord"}}],
        },
        {"_id": 0, "created_at": 1, "status": 1, "error": 1, "template_key": 1, "event_key": 1, "channel": 1},
        sort=[("created_at", -1)],
    )
    latest_discord = await db.email_logs.find_one(
        {"channel": "discord"},
        {"_id": 0, "created_at": 1, "status": 1, "error": 1, "event_key": 1},
        sort=[("created_at", -1)],
    )
    try:
        from services.mail_queue import mail_queue_stats
        queue_stats = await mail_queue_stats()
        queue_counts = queue_stats.get("counts", {})
    except Exception:
        queue_stats = {}
        queue_counts = {}
        for status in ("pending", "sending", "sent", "failed", "skipped"):
            queue_counts[status] = await db.mail_jobs.count_documents({"status": status})
    try:
        from services.scheduler_state import get_scheduler_status
        scheduler = get_scheduler_status()
    except Exception:
        logger.warning("scheduler status failed", exc_info=True)
        scheduler = {"running": False, "jobs": [], "error": "Scheduler-Status konnte nicht geladen werden."}
    try:
        from services.push_notifications import mobile_push_health_summary
        mobile_push = await mobile_push_health_summary()
    except Exception:
        logger.warning("mobile push health failed", exc_info=True)
        mobile_push = {"active_tokens": 0, "users_with_tokens": 0, "ticket_errors": 0, "receipt_errors": 0, "error": "Push-Status konnte nicht geladen werden."}
    try:
        await db.command("ping")
        database = {"ok": True}
    except Exception:
        logger.warning("database health check failed", exc_info=True)
        database = {"ok": False, "error": "Datenbankprüfung fehlgeschlagen."}
    uploads = _upload_status()
    smtp_ready = bool(mail.get("enabled", True)) and (
        mail.get("provider") == "smtp" and bool(mail.get("smtp_host"))
        or mail.get("provider") == "resend" and bool(mail.get("resend_api_key"))
        or bool(mail.get("smtp_host"))
    )
    # Discord III (#566): gesendet wird nur über den Bot - ohne Bot oder Kanal ist nichts „ok“.
    discord_channels = discord.get("channels") if isinstance(discord.get("channels"), dict) else {}
    discord_configured = any(str(value or "").strip() for value in discord_channels.values())
    discord_ready = bool(discord.get("enabled", True)) and bool(discord.get("bot_enabled")) and discord_configured
    payload = {
        "database": database,
        "smtp": {
            "ok": smtp_ready,
            "provider": mail.get("provider") or ("smtp" if mail.get("smtp_host") else "resend"),
            "host": mail.get("smtp_host") or "",
            "sender_email": mail.get("sender_email") or "",
            "latest_problem": latest_mail_error,
        },
        "discord": {
            "ok": discord_ready,
            "configured": discord_configured,
            "bot_enabled": bool(discord.get("bot_enabled")),
            "enabled": bool(discord.get("enabled", True)),
            "latest": latest_discord,
        },
        "uploads": uploads,
        "scheduler": {**scheduler, "leader": _leader_status()},
        "change_bus": _change_bus_status(),
        "mobile_push": mobile_push,
        "mail_queue": {**queue_counts, **{k: v for k, v in queue_stats.items() if k != "counts"}},
    }
    from services.permissions import areas_for
    if "system" in await areas_for(me):
        return payload
    # Turnierleitung, Inhalte und Verein sehen auf der Startseite, ob alles läuft - die Einzelheiten gehören zum Bereich System.
    return _system_status_summary(payload)


@router.get("/notifications")
async def my_notifications(me: dict = Depends(get_current_user)):
    db = get_db()
    from services.news_channels import inbox_query

    # Meldungen zu News nur für die App (#1532) stehen nicht in der Glocke der Website.
    notes = await db.notifications.find({"user_id": me["id"], "in_app_visible": {"$ne": False}, **inbox_query("web")}, {"_id": 0}).sort("created_at", -1).to_list(50)
    # Thema und Wichtigkeit (#1662) - die Glocke gliedert danach.
    from services.user_notifications import with_topic
    return [with_topic(note) for note in notes]


@router.post("/notifications/{nid}/read")
async def mark_read(nid: str, me: dict = Depends(get_current_user)):
    db = get_db()
    await db.notifications.update_one({"id": nid, "user_id": me["id"], "in_app_visible": {"$ne": False}}, {"$set": {"read": True}})
    return {"ok": True}


@router.post("/notifications/read-all")
async def mark_all_read(me: dict = Depends(get_current_user)):
    db = get_db()
    from services.news_channels import inbox_query

    # „Alle gelesen“ betrifft nur die Glocke - Meldungen nur für die App bleiben dort ungelesen (#1532).
    await db.notifications.update_many({"user_id": me["id"], "read": {"$ne": True}, "in_app_visible": {"$ne": False}, **inbox_query("web")},
                                       {"$set": {"read": True}})
    return {"ok": True}


@router.delete("/notifications/read")
async def delete_read_notifications(me: dict = Depends(get_current_user)):
    db = get_db()
    from services.news_channels import inbox_query

    # „Gelesene löschen“ nur in der Glocke - das Postfach der App behält seine Meldungen (#1532).
    result = await db.notifications.delete_many({"user_id": me["id"], "read": True, "in_app_visible": {"$ne": False}, **inbox_query("web")})
    return {"ok": True, "deleted": result.deleted_count}


@router.delete("/notifications/{nid}")
async def delete_notification(nid: str, me: dict = Depends(get_current_user)):
    db = get_db()
    result = await db.notifications.delete_one({"id": nid, "user_id": me["id"], "in_app_visible": {"$ne": False}})
    return {"ok": True, "deleted": result.deleted_count}


# ---------------------------------------------------------------- App-Releases (#250)

class AppReleaseUpdate(BaseModel):
    min_build: int | None = Field(default=None, ge=0)
    is_current: bool | None = None
    notes: str | None = Field(default=None, max_length=8000)


async def _release_uploader(request: Request, user: dict | None = Depends(get_optional_user)) -> str:
    """Wer darf hochladen: der Vereinsadmin (Sitzung) oder das Release-Skript (Token aus der Server-Umgebung)."""
    presented = request.headers.get("X-Release-Token")
    if upload_token_matches(presented):
        return "release-script"
    problem = upload_token_problem(presented)
    if problem:
        # Das Skript hat ein Token geschickt: sagen, woran es liegt (#307).
        raise HTTPException(status_code=401, detail=problem)
    if not user:
        raise HTTPException(status_code=401, detail="Nicht angemeldet")
    if user.get("role") not in {"club_admin", "superadmin"}:
        raise HTTPException(status_code=403, detail="Nur Vereinsadmins")
    from services.permissions import needs_mfa

    if needs_mfa(user):
        raise HTTPException(status_code=403, detail="Für den Adminbereich ist eine bestätigte Zwei-Faktor-Anmeldung erforderlich.")
    return f"admin:{user.get('id')}"


@router.get("/app-releases")
async def admin_app_releases(me: dict = Depends(require_club_admin())):
    return await list_releases(get_db())


@router.get("/app-releases/status")
async def admin_app_release_status(me: dict = Depends(require_club_admin())):
    """Ob das Release-Skript hochladen kann: Token am Server ja/nein (#307)."""
    return {"upload_token": upload_token_status()}


class AppReleaseSettingsUpdate(BaseModel):
    server_updater_enabled: bool


@router.get("/app-releases/settings")
async def admin_app_release_settings(me: dict = Depends(require_club_admin())):
    """Server-Updater an/aus (#421) - vor der {build}-Route, damit „settings“ keine Buildnummer ist."""
    return await updater_settings(get_db())


@router.patch("/app-releases/settings")
async def admin_app_release_settings_update(body: AppReleaseSettingsUpdate, me: dict = Depends(require_club_admin())):
    result = await set_updater_settings(get_db(), server_updater_enabled=body.server_updater_enabled, by=me["id"])
    await get_db().audit_logs.insert_one({
        "id": new_id(), "action": "app_release.settings", "actor": me["id"],
        "target": "server_updater", "details": result, "created_at": now_utc().isoformat(),
    })
    return result


class GithubReleaseSettingsUpdate(BaseModel):
    github_token: str | None = Field(default=None, max_length=400)
    clear_github_token: bool = False
    github_repo: str | None = Field(default=None, max_length=200)
    github_sync_enabled: bool | None = None
    github_rollout_betas: bool | None = None


@router.get("/app-releases/github")
async def admin_app_release_github(me: dict = Depends(require_club_admin())):
    """GitHub-Abgleich (#309): Stand und Schalter - das Token bleibt beim Server."""
    return await github_releases.settings(get_db())


@router.patch("/app-releases/github")
async def admin_app_release_github_update(body: GithubReleaseSettingsUpdate, me: dict = Depends(require_club_admin())):
    try:
        result = await github_releases.save_settings(
            get_db(), by=me["id"], github_token=body.github_token, clear_github_token=body.clear_github_token,
            github_repo=body.github_repo, github_sync_enabled=body.github_sync_enabled, github_rollout_betas=body.github_rollout_betas,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await get_db().audit_logs.insert_one({
        "id": new_id(), "action": "app_release.github_settings", "actor": me["id"], "target": "github",
        "details": {key: value for key, value in result.items() if key.startswith("github_") and "token" not in key},
        "created_at": now_utc().isoformat(),
    })
    return result


@router.post("/app-releases/github/sync")
async def admin_app_release_github_sync(me: dict = Depends(require_club_admin())):
    """„Jetzt abgleichen“ - auch, wenn der Hintergrundjob aus ist."""
    result = await github_releases.sync(get_db(), force=True)
    await get_db().audit_logs.insert_one({
        "id": new_id(), "action": "app_release.github_sync", "actor": me["id"], "target": "github",
        "details": {"imported": [row["build"] for row in result.get("imported", [])], "errors": result.get("errors", []), "skipped": result.get("skipped")},
        "created_at": now_utc().isoformat(),
    })
    return {**result, "settings": await github_releases.settings(get_db())}


@router.post("/app-releases")
async def admin_app_release_upload(
    file: UploadFile = File(...),
    version: str = Form(...),
    build: int = Form(...),
    notes: str = Form(default=""),
    min_build: int | None = Form(default=None),
    # Text statt bool: ohne Feld gilt „ja“ in jeder FastAPI-Version (services/form_flags.py).
    set_current: str | None = Form(default=None),
    source: str = Depends(_release_uploader),
):

    async def chunks():
        while True:
            piece = await file.read(1024 * 1024)
            if not piece:
                break
            yield piece

    try:
        stored = await store_release(
            get_db(), build=build, version=version, notes=notes, chunks=chunks(),
            min_build=min_build, set_current=form_flag(set_current, default=True), source=source,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await get_db().audit_logs.insert_one({
        "id": new_id(), "action": "app_release.upload", "actor": source,
        "target": f"build {int(build)}", "details": {"version": version, "size": stored.get("size"), "sha256": stored.get("sha256")},
        "created_at": now_utc().isoformat(),
    })
    return public_release(stored)


@router.patch("/app-releases/{build}")
async def admin_app_release_update(build: int, body: AppReleaseUpdate, me: dict = Depends(require_club_admin())):
    doc = await update_release(get_db(), build, min_build=body.min_build, is_current=body.is_current, notes=body.notes)
    if not doc:
        raise HTTPException(status_code=404, detail="Release nicht gefunden")
    return public_release(doc)


@router.delete("/app-releases/{build}")
async def admin_app_release_delete(build: int, me: dict = Depends(require_club_admin())):
    if not await delete_release(get_db(), build):
        raise HTTPException(status_code=404, detail="Release nicht gefunden")
    return {"ok": True}
