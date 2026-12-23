"""Mobile app aggregation routes."""
from __future__ import annotations

import json
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from auth import get_current_user, get_optional_user
from database import get_db
from services import game_plaque
from services.permissions import is_confirmed_tournament_lead
from models import new_id, now_utc
from services.match_audience import acting_registration_ids
from services.tournament_rules import self_checkin_allowed, tournament_event_mode
from services.match_overview import operational_match_overviews, own_match_overviews, own_match_tasks, own_squad_tasks
from services.profile_references import personal_profile_references
from services import event_days, news_channels
from services.public_phase import derive_public_phase
from services.tournament_permissions import is_staffel, leads_tournament
from services.news_publish import pin_active
from services.visibility import user_can_see
from services.visibility import lead_can_see
from services.app_releases import app_version_release, current_release, next_check_after, public_release, release_file, update_decision
from services.rate_limit import enforce_rate_limit
from services.date_text import as_utc

PLAY_STORE_URL = "https://play.google.com/store/apps/details?id=at.lionsquad.app"

router = APIRouter(prefix="/api/mobile", tags=["mobile"])

# Entwürfe und nicht öffentliche Turniere/Events in der App: nur die Turnierleitung.
STAFF_ROLES = {"tournament_admin", "club_admin", "superadmin"}
ACTIVE_TOURNAMENT_REGISTRATION_STATUSES = {"pending", "registered", "approved", "checked_in", "waitlist"}
ACTIVE_EVENT_REGISTRATION_STATUSES = {"registered", "checked_in", "waitlist"}
HIDDEN_PUBLIC_STATUSES = {"draft", "completed", "results_published", "archived", "cancelled"}
DONE_STATUSES = {"completed", "results_published", "archived", "cancelled"}
try:
    LOCAL_TZ = ZoneInfo("Europe/Vienna")
except ZoneInfoNotFoundError:  # pragma: no cover - Container ohne Zeitzonendaten
    LOCAL_TZ = timezone(timedelta(hours=1), "Europe/Vienna")
SEASON_CACHE_SECONDS = 60


class MobilePushTokenCreate(BaseModel):
    token: str = Field(min_length=20, max_length=300)
    platform: str | None = Field(default=None, max_length=40)
    device_name: str | None = Field(default=None, max_length=120)
    # Welche Android-Kanäle die App angelegt hat (#1138) - ab 2 die fünf Themen-Kanäle.
    channels: int | None = Field(default=None, ge=1, le=99)
    # App-Sperre am Gerät an (#1052): Pushes ohne Inhalt. Eine ältere App meldet nichts - dann bleibt alles, wie es war.
    private: bool | None = None
    # Aufruf-Ton am Gerät (#1164): „gong“ (eigener Gong, Standard) oder „plain“ (normaler Ton, zweiter Aufruf-Kanal).
    call_sound: Literal["gong", "plain"] | None = None
    # Zufällige Kennung der Installation aus dem SecureStore der App (#2467), keine Hardware-ID. Meldet dieselbe
    # Installation einen neuen Token, ersetzt er den alten Eintrag. Eine ältere App schickt keine.
    installation_id: str | None = Field(default=None, min_length=16, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class MobileClientLogCreate(BaseModel):
    level: str = Field(default="info", max_length=20)
    message: str = Field(min_length=1, max_length=2000)
    source: str | None = Field(default=None, max_length=120)
    screen: str | None = Field(default=None, max_length=120)
    error_name: str | None = Field(default=None, max_length=160)
    stack: str | None = Field(default=None, max_length=8000)
    context: dict[str, Any] | None = None
    platform: str | None = Field(default=None, max_length=40)
    device_name: str | None = Field(default=None, max_length=160)
    os_version: str | None = Field(default=None, max_length=80)
    app_version: str | None = Field(default=None, max_length=80)
    build_version: str | None = Field(default=None, max_length=80)
    session_id: str | None = Field(default=None, max_length=120)
    created_at: datetime | None = None


LOG_LEVELS = {"debug", "info", "warn", "warning", "error", "fatal"}
LOG_DEDUPE_SECONDS = 30
LOG_RETENTION_DAYS = 90


def _clip_text(value: str | None, limit: int) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text if len(text) <= limit else text[:limit]


def _safe_log_context(value: dict[str, Any] | None) -> dict[str, Any] | None:
    if not value:
        return None
    try:
        encoded = json.dumps(value, default=str, ensure_ascii=False)
    except TypeError:
        return {"raw": _clip_text(str(value), 8000)}
    if len(encoded) <= 8000:
        return value
    return {"truncated": True, "raw": encoded[:8000]}


def _log_priority(level: str) -> tuple[str, int]:
    if level == "fatal":
        return "critical", 0
    if level == "error":
        return "high", 1
    if level == "warn":
        return "normal", 2
    return "low", 3


def _log_fingerprint(body: MobileClientLogCreate, level: str, message: str) -> str:
    stack_head = (body.stack or "").strip().splitlines()[0][:240] if body.stack else ""
    parts = [
        level,
        (body.source or "").strip().lower(),
        (body.screen or "").strip().lower(),
        (body.error_name or "").strip().lower(),
        message.strip().lower()[:500],
        stack_head.strip().lower(),
    ]
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _parse_dt(value):
    """Ein gespeicherter Zeitpunkt in UTC - ohne Zone gilt die Wiener Uhr (#1568, ``date_text.as_utc``)."""
    return as_utc(value)


def _date_key(row: dict) -> datetime:
    return (
        _parse_dt(row.get("start_date"))
        or _parse_dt(row.get("date"))
        or _parse_dt(row.get("scheduled_at"))
        or datetime.max.replace(tzinfo=timezone.utc)
    )


def _start_of_local_day(now: datetime) -> datetime:
    """Mitternacht in Österreich, als UTC - "heute" richtet sich nach dem Verein, nicht nach dem Server."""
    local = now.astimezone(LOCAL_TZ)
    return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def _still_relevant(row: dict, day_start: datetime) -> bool:
    """Eigene Termine auf der Startseite: heute oder später, und nicht vorbei.

    Vorher standen unter "Meine nächsten Termine" auch der Summer Cup vom Mai
    und die abgesagte Championship, und der Zähler zählte sie mit (#212).
    """
    if (row.get("status") or "") in DONE_STATUSES:
        return False
    start = _parse_dt(row.get("start_date")) or _parse_dt(row.get("date"))
    end = _parse_dt(row.get("end_date")) or start
    return end is None or end >= day_start


# Die Jahreswertung rechnet über alle Turniere und Fast Laps. Für die Startseite
# reicht ein Stand pro Minute; jeder App-Start und jede Live-Meldung laden sie.
# Der Zwischenspeicher gilt für alle Nutzer: Er hält nur die ungefilterte Fassung (echte Kennungen, für den eigenen
# Platz); nach der Profilregel (#2700) gefiltert wird danach je Anfrage.
_season_cache: dict[str, Any] = {"at": None, "season_id": None, "standings": []}


async def _season_summary(user: dict | None) -> dict | None:
    from routes.season_routes import season_standings_payload
    from services.season_service import shown_standings

    db = get_db()
    season = await db.seasons.find_one(
        {"status": "active"}, {"_id": 0, "id": 1, "slug": 1, "name": 1, "start_date": 1},
        sort=[("start_date", -1)],
    )
    if not season:
        return None
    now = now_utc()
    cached_at = _season_cache["at"]
    if _season_cache["season_id"] != season["id"] or not cached_at or (now - cached_at).total_seconds() > SEASON_CACHE_SECONDS:
        try:
            result = await season_standings_payload(season["id"])
            standings = result.get("standings") if isinstance(result, dict) else []
        except Exception:
            standings = []
        _season_cache.update(at=now, season_id=season["id"], standings=list(standings or []))
    standings = _season_cache["standings"]
    mine = next((row for row in standings if user and row.get("user_id") == user.get("id")), None)
    # Der Name des Führenden nach der Profilregel - aus einer Kopie, der Zwischenspeicher bleibt ungefiltert.
    leader = (await shown_standings(db, season["id"], standings[:1], user))[0] if standings else None
    return {
        "id": season["id"],
        "slug": season.get("slug"),
        "name": season.get("name") or "Jahreswertung",
        "participant_count": len(standings),
        "my_rank": mine.get("rank") if mine else None,
        "my_points": mine.get("points") if mine else None,
        "leader": {"display_name": leader.get("display_name"), "points": leader.get("points")} if leader else None,
    }


def _public_user_registration(registration: dict | None) -> dict | None:
    if not registration:
        return None
    return {
        "id": registration.get("id"),
        "status": registration.get("status"),
        "display_name": registration.get("display_name") or registration.get("ingame_name"),
        "ingame_name": registration.get("ingame_name"),
        "team_id": registration.get("team_id"),
        # Darf diese Person für die Anmeldung handeln - einchecken, melden (#1136)? Wer angemeldet hat, bei Teams dazu
        # Teamleitung und Co-Leitung. Ein einfaches Mitglied sieht das Turnier, bekommt aber keine Aufgabe dafür.
        "can_act": bool(registration.get("can_act")),
        "created_at": registration.get("created_at"),
        "updated_at": registration.get("updated_at"),
    }


def _public_event_registration(registration: dict | None) -> dict | None:
    if not registration:
        return None
    return {
        "id": registration.get("id"),
        "status": registration.get("status"),
        "display_name": registration.get("display_name"),
        "companion_count": int(registration.get("companion_count") or 0),
        "created_at": registration.get("created_at"),
        "updated_at": registration.get("updated_at"),
    }


async def _team_ids_for_user(user_id: str) -> list[str]:
    db = get_db()
    memberships = await db.team_members.find(
        {"user_id": user_id},
        {"_id": 0, "team_id": 1},
    ).to_list(200)
    return [row["team_id"] for row in memberships if row.get("team_id")]


async def _visible_tournament(tournament: dict, user: dict | None, participant_ids: set[str] | None = None) -> bool:
    participant_ids = participant_ids or set()
    staffel = await is_staffel(tournament.get("id"))
    # Staffeln (#2203): die Turnierleitung sieht sie wie alle anderen, Liga-Rechte wie sonst die Leitung.
    is_staff = await leads_tournament(user, tournament.get("id"))
    if tournament.get("status") == "draft" and not is_staff:
        return False
    if tournament.get("id") in participant_ids:
        return True
    if tournament.get("is_public") is False and not is_staff:
        return False
    if staffel:
        return is_staff or await user_can_see(user, tournament.get("visibility") or "public")
    return await lead_can_see(user, tournament.get("visibility") or "public")


async def _visible_event(event: dict, user: dict | None, registered_ids: set[str] | None = None) -> bool:
    registered_ids = registered_ids or set()
    is_staff = is_confirmed_tournament_lead(user)
    if event.get("status") == "draft" and not is_staff:
        return False
    if event.get("id") in registered_ids:
        return True
    return await lead_can_see(user, event.get("visibility") or "public")


async def _event_summary(event_id: str | None, user: dict | None) -> dict | None:
    if not event_id:
        return None
    db = get_db()
    event = await db.events.find_one(
        {"id": event_id},
        {"_id": 0, "id": 1, "slug": 1, "name": 1, "title": 1, "location": 1, "start_date": 1, "status": 1, "visibility": 1, "days": 1},
    )
    if not event or not await _visible_event(event, user):
        return None
    event["public_phase"] = derive_public_phase(event, "event")
    event["schedule"] = event_days.schedule_view(event)
    return event


async def _compact_tournament(tournament: dict, user: dict | None, registration: dict | None = None) -> dict:
    db = get_db()
    phase = derive_public_phase(tournament, "tournament")
    participant_count = await db.tournament_registrations.count_documents(
        {"tournament_id": tournament.get("id"), "status": {"$in": ["approved", "checked_in"]}},
    )
    game = None
    if tournament.get("game_id"):
        game = await db.games.find_one(
            {"id": tournament.get("game_id")},
            {"_id": 0, "id": 1, "name": 1, "display_name": 1, "short_name": 1, "plaque_color": 1, "logo_url": 1, "cover_url": 1},
        )
        game_plaque.attach(game)  # Spiel-Plakette (#1317)
    return {
        "id": tournament.get("id"),
        "slug": tournament.get("slug"),
        "title": tournament.get("title") or tournament.get("name") or "Turnier",
        "status": tournament.get("status"),
        "public_phase": phase,
        "start_date": tournament.get("start_date"),
        "end_date": tournament.get("end_date"),
        "registration_enabled": tournament.get("registration_enabled"),
        "registration_open_from": tournament.get("registration_open_from"),
        "registration_open_until": tournament.get("registration_open_until"),
        "check_in_from": tournament.get("check_in_from"),
        "check_in_until": tournament.get("check_in_until"),
        # Vor Ort checkt die Turnierleitung ein (#1135) - Startseite und App fragen dieselbe Regel wie der Server.
        "event_mode": tournament_event_mode(tournament),
        "self_checkin": self_checkin_allowed(tournament),
        "max_participants": tournament.get("max_participants"),
        "participant_count": participant_count,
        "game_name": tournament.get("game_name"),
        "game": game,
        "event": await _event_summary(tournament.get("event_id"), user),
        "banner_url": tournament.get("banner_url"),
        "format": tournament.get("format"),
        "format_label": tournament.get("format_label"),
        "my_registration": _public_user_registration(registration),
    }


async def _compact_event(event: dict, registration: dict | None = None) -> dict:
    return {
        "id": event.get("id"),
        "slug": event.get("slug"),
        "title": event.get("name") or event.get("title") or "Event",
        "name": event.get("name") or event.get("title") or "Event",
        "status": event.get("status"),
        "public_phase": derive_public_phase(event, "event"),
        "start_date": event.get("start_date"),
        "date": event.get("start_date") or event.get("date"),
        "end_date": event.get("end_date"),
        "location": event.get("location"),
        "city": event.get("city"),
        "country": event.get("country"),
        "type": event.get("event_type") or event.get("type"),
        "event_type": event.get("event_type") or event.get("type"),
        "banner_url": event.get("banner_url"),
        "has_registration": event.get("has_registration"),
        "own_registration": _public_event_registration(registration),
        # Mehrtägig (#884): „3 Tage · Fr – So“, die Tage und der Satz zum Jetzt.
        "schedule": event_days.schedule_view(event),
    }


def _compact_news(post: dict) -> dict:
    return {
        "id": post.get("id"),
        "slug": post.get("slug"),
        "title": post.get("title") or "News",
        "excerpt": post.get("excerpt") or post.get("summary") or "",
        "summary": post.get("summary") or post.get("excerpt") or "",
        "category": post.get("category"),
        "banner_url": post.get("banner_url"),
        "published_at": post.get("published_at"),
        "created_at": post.get("created_at"),
        # Angeheftet nur bis zum Ende der Anheftung (#1263) - die App folgt ohne eigene Änderung.
        "pinned": pin_active(post),
    }


async def _latest_news(user: dict | None) -> list[dict]:
    db = get_db()
    posts = await db.news_posts.find(
        {"published": True},
        {
            "_id": 0,
            "id": 1,
            "slug": 1,
            "title": 1,
            "excerpt": 1,
            "summary": 1,
            "category": 1,
            "banner_url": 1,
            "published_at": 1,
            "created_at": 1,
            "pinned": 1,
            "pinned_until": 1,
            "visibility": 1,
            "channels": 1,
        },
    ).sort([("published_at", -1), ("created_at", -1)]).to_list(80)
    now = now_utc()
    visible = []
    # Das Dashboard ist nur für die App (#1532): News „nur Website“ stehen hier nie.
    for post in news_channels.filter_channel(posts, "app"):
        published_at = _parse_dt(post.get("published_at") or post.get("created_at"))
        if published_at and published_at > now:
            continue
        if await user_can_see(user, post.get("visibility") or "public"):
            visible.append(post)
    visible.sort(
        key=lambda row: (
            pin_active(row),
            _parse_dt(row.get("published_at") or row.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc),
        ),
        reverse=True,
    )
    return [_compact_news(post) for post in visible[:6]]


# Höchstens so viele Turniere bzw. Events liest „Demnächst“ (#2801). Abgelaufene fallen erst danach heraus - die Daten
# stehen als Text in verschiedenen Formaten, ein Vergleich in der Abfrage wäre unzuverlässig. Vorher waren es 80: lagen
# mehr als 80 ältere, nie abgeschlossene davor, fehlten alle kommenden.
UPCOMING_SCAN_LIMIT = 2000


def _not_ended(rows: list[dict], now: datetime) -> list[dict]:
    """Ohne Abgelaufene, nach Beginn sortiert - erst danach wird auf die ersten sechs gekürzt."""
    out = []
    for row in rows:
        start = _parse_dt(row.get("start_date"))
        end = _parse_dt(row.get("end_date")) or start
        if end and end < now:
            continue
        out.append(row)
    return sorted(out, key=_date_key)


async def _public_upcoming(user: dict | None) -> dict:
    db = get_db()
    now = now_utc()
    # Liga-Staffeln (docs/LIGA.md, Abschnitt 7) nicht unter „Demnächst“; wer mitspielt, sieht sie unter „Meine“.
    tournaments = await db.tournaments.find(
        {"status": {"$nin": list(HIDDEN_PUBLIC_STATUSES)}, "is_public": {"$ne": False}, "league_context": None},
        {"_id": 0},
    ).sort("start_date", 1).to_list(UPCOMING_SCAN_LIMIT)
    events = await db.events.find(
        {"status": {"$nin": list(HIDDEN_PUBLIC_STATUSES)}},
        {"_id": 0},
    ).sort("start_date", 1).to_list(UPCOMING_SCAN_LIMIT)

    public_tournaments = []
    for tournament in _not_ended(tournaments, now):
        if await _visible_tournament(tournament, user):
            public_tournaments.append(await _compact_tournament(tournament, user))
        if len(public_tournaments) >= 6:
            break

    public_events = []
    for event in _not_ended(events, now):
        if await _visible_event(event, user):
            public_events.append(await _compact_event(event))
        if len(public_events) >= 6:
            break

    return {"tournaments": public_tournaments, "events": public_events}


async def _my_tournament_registrations(user: dict) -> list[dict]:
    db = get_db()
    team_ids = await _team_ids_for_user(user["id"])
    reg_query = {"user_id": user["id"]}
    if team_ids:
        reg_query = {"$or": [{"user_id": user["id"]}, {"team_id": {"$in": team_ids}}]}
    regs = await db.tournament_registrations.find(reg_query, {"_id": 0}).sort("created_at", -1).to_list(250)
    regs = [reg for reg in regs if (reg.get("status") or "pending") in ACTIVE_TOURNAMENT_REGISTRATION_STATUSES]
    if not any(reg.get("squad_id") for reg in regs):
        return regs
    # Co-Team einer Liga (#1649): die Staffel gehört nur zu Kader, Captain, Vertreter und Hauptteam-Leitung - wie bei
    # „Meine Matches“ (services/match_overview.py).
    from services.match_audience import player_ids, teams_by_id

    teams = await teams_by_id(db, regs)
    return [reg for reg in regs
            if not reg.get("squad_id") or user["id"] in player_ids(reg, teams.get(reg.get("team_id") or ""))]


async def _my_event_registrations(user: dict) -> list[dict]:
    db = get_db()
    return await db.event_registrations.find(
        {"user_id": user["id"], "status": {"$in": list(ACTIVE_EVENT_REGISTRATION_STATUSES)}},
        {"_id": 0},
    ).sort("created_at", -1).to_list(200)


def _vienna_time(value) -> str:
    """„18:30“ in Wiener Zeit - an einem anderen Tag mit Datum („Sa 14.11. 18:30“)."""
    moment = _parse_dt(value)
    if not moment:
        return ""
    local = moment.astimezone(LOCAL_TZ)
    if local.date() == now_utc().astimezone(LOCAL_TZ).date():
        return local.strftime("%H:%M")
    weekday = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")[local.weekday()]
    return f"{weekday} {local.strftime('%d.%m. %H:%M')}"


def _squad_task_action(task: dict) -> dict:
    """„Kader auffüllen“ (#2202). Die App kennt ``target_type: "team"`` noch nicht: Ohne ``target_id`` zeigt sie die Zeile ohne
    Pfeil und öffnet nichts - alles Nötige steht in ``label`` und ``detail``; das Web liest ``team_id``."""
    parts = (task.get("tournament_title"), task.get("squad_name"),
             f"{task.get('size')} von mindestens {task.get('min_size')} Spielern, im Web ergänzen")
    return {
        "id": f"squad-short-{task.get('registration_id')}",
        "type": "squad_short",
        "label": "Kader auffüllen",
        "detail": " · ".join(part for part in parts if part),
        "target_type": "team",
        "team_id": task.get("team_id"),
        "priority": 8,
    }


def _rules_task_action(task: dict) -> dict:
    """„Regeln zustimmen“ (#1646). Wie „Kader auffüllen“: Die App kennt ``target_type: "league_rules"`` nicht und zeigt ohne
    ``target_id`` die Zeile ohne Pfeil, das Web liest ``rules_url``. Eine fehlende Zustimmung hält kein Spiel auf."""
    parts = (task.get("title"), task.get("squad_name"), f"{task.get('version_label')}, im Web zustimmen")
    return {
        "id": f"rules-consent-{task.get('season_id')}-{task.get('squad_id')}",
        "type": "rules_consent",
        "label": "Regeln zustimmen",
        "detail": " · ".join(part for part in parts if part),
        "target_type": "league_rules",
        "rules_url": task.get("rules_url"),
        "priority": 7,
    }


def _match_task_actions(tasks: list[dict]) -> list[dict]:
    """Terminvorschlag beantworten und Aufstellung nachtragen (#2110). Ältere Apps kennen die Arten nicht: sie zeigen
    jede Aktion mit Text, Zeile und Symbol nach ``type`` (alles mit „match“ als Spiel-Symbol) und öffnen über
    ``target_type: "match"`` die Matchseite - darum bleibt alles Nötige in ``label`` und ``detail``."""
    actions = []
    for task in tasks:
        kind = task.get("task")
        if kind == "squad":
            actions.append(_squad_task_action(task))
            continue
        if kind == "rules_consent":
            actions.append(_rules_task_action(task))
            continue
        if kind not in {"schedule", "lineup", "reschedule", "checkin"}:
            continue
        opponent = f"gegen {task['opponent_name']}" if task.get("opponent_name") else ""
        if kind == "checkin":
            # Jetzt einchecken (#1652, D.2): Ältere Apps zeigen die Zeile und öffnen die Matchseite, eingecheckt wird im Web.
            until = _vienna_time(task.get("until"))
            detail = " · ".join(part for part in (task.get("tournament_title"), opponent, f"bis {until}, im Web" if until else "im Web") if part)
            actions.append({"id": f"match-checkin-{task.get('match_id')}", "type": "match_checkin", "label": "Jetzt einchecken",
                            "detail": detail or "Liga-Spiel", "target_type": "match", "target_id": task.get("match_id"), "priority": 10})
            continue
        if kind == "reschedule":
            # Verschiebung beantworten (#2194): Ältere Apps zeigen die Zeile und öffnen die Matchseite, beantwortet wird im Web.
            when = _vienna_time(task.get("proposed_at"))
            detail = " · ".join(part for part in (task.get("tournament_title"), opponent, f"auf {when}, im Web" if when else "im Web") if part)
            actions.append({"id": f"match-reschedule-{task.get('match_id')}", "type": "match_reschedule",
                            "label": "Verschiebung beantworten", "detail": detail or "Liga-Spiel", "target_type": "match",
                            "target_id": task.get("match_id"), "priority": 8})
            continue
        if kind == "schedule":
            when = _vienna_time(task.get("proposed_at"))
            extra = f"Vorschlag {when}" if when else ""
        else:
            until = _vienna_time(task.get("until"))
            extra = f"im Web bis {until}" if until else "im Web"
        detail = " · ".join(part for part in (task.get("tournament_title"), opponent, extra) if part)
        actions.append({
            "id": f"match-{kind}-{task.get('match_id')}",
            "type": "match_schedule" if kind == "schedule" else "match_lineup",
            "label": "Terminvorschlag beantworten" if kind == "schedule" else ("Teilnehmerliste nachtragen" if task.get("series") else "Aufstellung nachtragen"),
            "detail": detail or "Liga-Spiel",
            "target_type": "match",
            "target_id": task.get("match_id"),
            "priority": 8 if kind == "schedule" else 6,
        })
    return actions


def _dashboard_actions(tournaments: list[dict], events: list[dict], matches: list[dict],
                       match_tasks: list[dict] | None = None) -> list[dict]:
    actions = []
    for tournament in tournaments:
        reg = tournament.get("my_registration") or {}
        phase = tournament.get("public_phase") or {}
        # Einchecken ist eine Aufgabe der Verantwortlichen (#1136) - nur sie sehen „Turnier Check-in offen“. Vor Ort
        # checkt die Turnierleitung ein (#1135): dort steht statt der Aufforderung der Hinweis, sich zu melden.
        if phase.get("state") == "check_in" and reg.get("status") in {"approved", "registered"} and reg.get("can_act"):
            on_site = tournament.get("self_checkin") is False
            until = _vienna_time(tournament.get("check_in_until"))
            actions.append({
                "id": f"tournament-checkin-{tournament.get('id')}",
                "type": "tournament_checkin_onsite" if on_site else "tournament_checkin",
                "label": "Check-in vor Ort" if on_site else "Turnier Check-in offen",
                "detail": (f"{tournament.get('title')} · bei der Turnierleitung melden" + (f", bis {until}" if until else ""))
                if on_site else tournament.get("title"),
                "target_type": "tournament",
                "target_id": tournament.get("slug") or tournament.get("id"),
                "priority": 10,
            })
        # „Anmeldung wartet auf Freigabe“ ist keine Aufgabe (#1139) - den Stand zeigt der Termin selbst.

    for event in events:
        reg = event.get("own_registration") or {}
        phase = event.get("public_phase") or {}
        if phase.get("state") == "check_in" and reg.get("status") == "registered":
            actions.append({
                "id": f"event-checkin-{event.get('id')}",
                "type": "event_checkin",
                "label": "Event Check-in offen",
                "detail": event.get("title") or event.get("name"),
                "target_type": "event",
                "target_id": event.get("slug") or event.get("id"),
                "priority": 8,
            })

    # Matches stehen schon unter „Meine aktiven Matches“ (#1139) - eine Aktion gibt es nur, wenn etwas zu tun ist:
    # das Ergebnis melden oder das der Gegenseite bestätigen (#1132).
    for match in matches:
        task = match.get("report_task")
        if task not in {"report", "confirm"}:
            continue
        detail = " · ".join(part for part in (match.get("tournament_title"), f"gegen {match['opponent_name']}" if match.get("opponent_name") else "") if part)
        actions.append({
            "id": f"match-{task}-{match.get('id')}",
            "type": f"match_{task}",
            "label": "Ergebnis bestätigen" if task == "confirm" else "Ergebnis melden",
            "detail": detail or "Turniermatch",
            "target_type": "match",
            "target_id": match.get("id"),
            "priority": 9 if task == "confirm" else 7,
        })
    actions.extend(_match_task_actions(match_tasks or []))
    actions.sort(key=lambda item: int(item.get("priority") or 0), reverse=True)
    return actions[:8]


@router.get("/dashboard")
async def mobile_dashboard(user: dict | None = Depends(get_optional_user)):
    db = get_db()
    news = await _latest_news(user)
    public = await _public_upcoming(user)
    try:
        from routes.phase_ef_routes import list_live_streams
        live_streams = await list_live_streams()
    except Exception:
        live_streams = []

    my_tournaments: list[dict] = []
    my_events: list[dict] = []
    my_matches: list[dict] = []
    staff_matches: list[dict] = []

    day_start = _start_of_local_day(now_utc())
    if user:
        tournament_regs = await _my_tournament_registrations(user)
        acting_ids = await acting_registration_ids(db, tournament_regs, user.get("id"))
        tournament_regs = [{**reg, "can_act": reg.get("id") in acting_ids} for reg in tournament_regs]
        tournament_ids = list({reg.get("tournament_id") for reg in tournament_regs if reg.get("tournament_id")})
        tournament_by_id = {
            tournament["id"]: tournament
            for tournament in await db.tournaments.find({"id": {"$in": tournament_ids}}, {"_id": 0}).to_list(250)
        }
        participant_ids = set(tournament_ids)
        for reg in tournament_regs:
            tournament = tournament_by_id.get(reg.get("tournament_id"))
            if tournament and await _visible_tournament(tournament, user, participant_ids):
                my_tournaments.append(await _compact_tournament(tournament, user, reg))
        my_tournaments = [row for row in my_tournaments if _still_relevant(row, day_start)]
        my_tournaments.sort(key=_date_key)
        my_tournaments = my_tournaments[:12]

        event_regs = await _my_event_registrations(user)
        event_ids = list({reg.get("event_id") for reg in event_regs if reg.get("event_id")})
        event_by_id = {
            event["id"]: event
            for event in await db.events.find({"id": {"$in": event_ids}}, {"_id": 0}).to_list(200)
        }
        registered_event_ids = set(event_ids)
        for reg in event_regs:
            event = event_by_id.get(reg.get("event_id"))
            if event and await _visible_event(event, user, registered_event_ids):
                my_events.append(await _compact_event(event, reg))
        my_events = [row for row in my_events if _still_relevant(row, day_start)]
        my_events.sort(key=_date_key)
        my_events = my_events[:12]

        my_matches, match_registrations = await own_match_overviews(db, user)
        staff_matches = await operational_match_overviews(
            db,
            user,
            exclude_match_ids={match.get("id") for match in my_matches if match.get("id")},
        )
        # Termin beantworten, Aufstellung nachtragen (#2110) - nur die Verantwortlichen der eigenen Seite.
        match_tasks = await own_match_tasks(db, user, match_registrations) if match_registrations else []
        # Kader auffüllen (#2202): Captain, Vertreter und die Leitung des Hauptteams.
        match_tasks += await own_squad_tasks(db, user, match_registrations) if match_registrations else []
        # Regeln zustimmen (#1646): Captain, Vertreter, ohne beide die Leitung des Hauptteams.
        if match_registrations:
            from services.league_rules import own_consent_tasks
            match_tasks += await own_consent_tasks(db, user, match_registrations)
    else:
        match_tasks = []

    actions = _dashboard_actions(my_tournaments, my_events, my_matches, match_tasks)
    if user:
        # Rückmeldung (#1196): „Wie war …?“ als Zeile unter den offenen Aktionen - Website und App lesen dieselbe Liste.
        from services.feedback import dashboard_actions as feedback_actions
        actions = await feedback_actions(db, user, actions)
    return {
        "me": {
            "tournaments": my_tournaments,
            "events": my_events,
            "matches": my_matches,
            "staff_matches": staff_matches,
            "actions": actions,
        },
        "public": public,
        "news": news,
        "streams": live_streams[:6] if isinstance(live_streams, list) else [],
        "season": await _season_summary(user),
        "stats": {
            "my_tournaments": len(my_tournaments),
            "my_events": len(my_events),
            "open_matches": len(my_matches),
            "staff_matches": len(staff_matches),
            "open_actions": len(actions),
            "news": len(news),
            "public_tournaments": len(public["tournaments"]),
            "public_events": len(public["events"]),
            "live_streams": len(live_streams) if isinstance(live_streams, list) else 0,
        },
    }


@router.get("/leagues")
async def mobile_my_leagues(user: dict = Depends(get_current_user)):
    """„Meine Ligen“ (#1643): je laufender Staffel Abzeichen, Platz, Zone, nächstes Spiel und offene Aufgaben der eigenen Seite."""
    from services.league_mine import for_me

    return await for_me(get_db(), user)


@router.get("/profile/references")
async def mobile_profile_references(user: dict = Depends(get_current_user)):
    return await personal_profile_references(user)


@router.get("/notifications")
async def mobile_notifications(user: dict = Depends(get_current_user)):
    db = get_db()
    # Meldungen zu News nur für die Website (#1532) stehen nicht im Postfach der App.
    rows = await db.notifications.find({"user_id": user["id"], "in_app_visible": {"$ne": False}, **news_channels.inbox_query("app")}, {"_id": 0}).sort("created_at", -1).to_list(80)
    # Thema und Wichtigkeit (#1662): die App kann danach gliedern, sobald sie es liest - ältere Zeilen beim Lesen nachgerechnet.
    from services.user_notifications import with_topic
    return [with_topic(row) for row in rows]


@router.post("/notifications/{notification_id}/read")
async def mark_mobile_notification_read(notification_id: str, user: dict = Depends(get_current_user)):
    db = get_db()
    await db.notifications.update_one(
        {"id": notification_id, "user_id": user["id"], "in_app_visible": {"$ne": False}},
        {"$set": {"read": True, "read_at": now_utc().isoformat()}},
    )
    return {"ok": True}


@router.post("/notifications/read-all")
async def mark_all_mobile_notifications_read(user: dict = Depends(get_current_user)):
    db = get_db()
    # „Alle gelesen“ betrifft nur das Postfach der App - Meldungen nur für die Website bleiben dort ungelesen (#1532).
    await db.notifications.update_many(
        {"user_id": user["id"], "read": {"$ne": True}, "in_app_visible": {"$ne": False}, **news_channels.inbox_query("app")},
        {"$set": {"read": True, "read_at": now_utc().isoformat()}},
    )
    return {"ok": True}


@router.post("/client-logs")
async def create_mobile_client_log(body: MobileClientLogCreate, user: dict = Depends(get_current_user)):
    db = get_db()
    level = (body.level or "info").strip().lower()
    if level == "warning":
        level = "warn"
    if level not in LOG_LEVELS:
        level = "info"
    now = now_utc()
    now_iso = now.isoformat()
    message = _clip_text(body.message, 2000) or ""
    priority, priority_rank = _log_priority(level)
    fingerprint = _log_fingerprint(body, level, message)
    session_id = _clip_text(body.session_id, 120)
    dedupe_query = {
        "user_id": user["id"],
        "fingerprint": fingerprint,
        "last_seen_at": {"$gte": (now - timedelta(seconds=LOG_DEDUPE_SECONDS)).isoformat()},
    }
    if session_id:
        dedupe_query["session_id"] = session_id
    existing = await db.mobile_client_logs.find_one(dedupe_query, {"_id": 0, "id": 1})
    if existing:
        await db.mobile_client_logs.update_one(
            {"id": existing["id"]},
            {
                "$set": {
                    "level": level,
                    "priority": priority,
                    "priority_rank": priority_rank,
                    "status": "open" if level in {"warn", "error", "fatal"} else "info",
                    "message": message,
                    "source": _clip_text(body.source, 120),
                    "screen": _clip_text(body.screen, 120),
                    "error_name": _clip_text(body.error_name, 160),
                    "stack": _clip_text(body.stack, 8000),
                    "context": _safe_log_context(body.context),
                    "platform": _clip_text(body.platform, 40),
                    "device_name": _clip_text(body.device_name, 160),
                    "os_version": _clip_text(body.os_version, 80),
                    "app_version": _clip_text(body.app_version, 80),
                    "build_version": _clip_text(body.build_version, 80),
                    "last_seen_at": now_iso,
                    "received_at": now_iso,
                    "expires_at": now + timedelta(days=LOG_RETENTION_DAYS),
                },
                "$inc": {"repeat_count": 1},
            },
        )
        return {"ok": True, "id": existing["id"], "deduped": True}
    row = {
        "id": new_id(),
        "level": level,
        "status": "open" if level in {"warn", "error", "fatal"} else "info",
        "priority": priority,
        "priority_rank": priority_rank,
        "fingerprint": fingerprint,
        "repeat_count": 1,
        "message": message,
        "source": _clip_text(body.source, 120),
        "screen": _clip_text(body.screen, 120),
        "error_name": _clip_text(body.error_name, 160),
        "stack": _clip_text(body.stack, 8000),
        "context": _safe_log_context(body.context),
        "platform": _clip_text(body.platform, 40),
        "device_name": _clip_text(body.device_name, 160),
        "os_version": _clip_text(body.os_version, 80),
        "app_version": _clip_text(body.app_version, 80),
        "build_version": _clip_text(body.build_version, 80),
        "session_id": session_id,
        "created_at": (_parse_dt(body.created_at) or now_utc()).isoformat(),
        "received_at": now_iso,
        "first_seen_at": now_iso,
        "last_seen_at": now_iso,
        "expires_at": now + timedelta(days=LOG_RETENTION_DAYS),
        "user_id": user["id"],
        "username": user.get("username"),
        "display_name": user.get("display_name"),
    }
    await db.mobile_client_logs.insert_one(row)
    # Alarm (#517): ein kritischer App-Fehler (Absturz, Login, Push) - einmal je Fingerabdruck und Sperrfrist, ohne Nutzdaten.
    if priority == "critical":
        from services.ops_alerts import schedule_notify
        schedule_notify(db, "client_log_critical", f"App: kritischer Fehler ({level})", message[:300],
                        [{"name": "Plattform", "value": str(row.get("platform") or "-"), "inline": True}, {"name": "Version", "value": str(row.get("app_version") or "-"), "inline": True}],
                        key=f"client:{fingerprint}")
    return {"ok": True, "id": row["id"]}


# ---------------------------------------------------------------- App-Releases (#250)

@router.get("/app-version")
async def app_version(request: Request, response: Response, build: int | None = None):
    """Das aktuelle Release und ob diese App-Installation ein Update braucht.

    Ohne Anmeldung (#1002): die Prüfung gilt für die Installation, auch Gäste brauchen sie.
    Es kommen nur öffentliche Angaben zum Release (``APP_VERSION_FIELDS``); der APK-Download bleibt angemeldet.
    Die Antwort hängt nicht am Konto: fünf Minuten öffentlich zwischenspeicherbar, je Adresse gebremst."""
    await enforce_rate_limit(request, "app_version", 60, 60)
    response.headers["Cache-Control"] = "public, max-age=300"
    db = get_db()
    current = await current_release(db)
    decision = update_decision(build, current)
    # Ohne den Server-Updater-Schalter (#421): eine interne Einstellung, die öffentliche Antwort braucht ihn nicht (#1002).
    return {
        "current": app_version_release(current),
        "own_build": int(build or 0) or None,
        "next_check_after": next_check_after(),
        "play_store_url": PLAY_STORE_URL,
        **decision,
    }


@router.get("/app-download/{build}")
async def app_download(build: int, user: dict = Depends(get_current_user)):
    """Die APK eines Builds - nur für angemeldete Nutzer, mit Content-Length für den Fortschritt."""
    doc = await get_db().app_releases.find_one({"build": int(build)}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Release nicht gefunden")
    path = release_file(doc)
    if path is None:
        raise HTTPException(status_code=404, detail="APK nicht gefunden")
    info = public_release(doc)
    return FileResponse(
        path,
        media_type="application/vnd.android.package-archive",
        filename=info["filename"],
        headers={
            "Content-Disposition": f"attachment; filename=\"{info['filename']}\"",
            "X-Content-Type-Options": "nosniff",
            "X-Release-Sha256": info["sha256"] or "",
            "Cache-Control": "no-store",
        },
    )


@router.get("/push-status")
async def mobile_push_status(user: dict = Depends(get_current_user)):
    db = get_db()
    tokens = await db.mobile_push_tokens.find(
        {"user_id": user["id"]},
        {
            "_id": 0,
            "token": 1,
            "platform": 1,
            "enabled": 1,
            "created_at": 1,
            "updated_at": 1,
            "last_sent_at": 1,
            "last_ticket_id": 1,
            "last_ticket_status": 1,
            "last_ticket_message": 1,
            "last_ticket_error": 1,
            "last_ticket_at": 1,
            "last_receipt_status": 1,
            "last_receipt_message": 1,
            "last_receipt_error": 1,
            "last_receipt_checked_at": 1,
            "disabled_at": 1,
        },
    ).sort("updated_at", -1).to_list(10)
    for row in tokens:
        token = str(row.get("token") or "")
        row["token_preview"] = f"{token[:24]}..." if len(token) > 24 else token
        row.pop("token", None)
    return {
        "tokens": tokens,
        "enabled_count": len([row for row in tokens if row.get("enabled") is not False]),
        "has_enabled_token": any(row.get("enabled") is not False for row in tokens),
    }


@router.post("/push-receipts/check")
async def mobile_push_receipts_check(user: dict = Depends(get_current_user)):
    from services.push_notifications import check_mobile_push_receipts_for_user
    return await check_mobile_push_receipts_for_user(user["id"])


@router.post("/push-token")
async def register_mobile_push_token(body: MobilePushTokenCreate, user: dict = Depends(get_current_user)):
    token = body.token.strip()
    if not (token.startswith("ExponentPushToken[") or token.startswith("ExpoPushToken[")):
        raise HTTPException(status_code=400, detail="Ungültiger Expo Push Token")
    db = get_db()
    now = now_utc().isoformat()
    # Die Kanäle des Geräts (#1138): eine ältere App meldet nichts und bekommt weiter die zwei alten Kanäle.
    channel_set = {"channel_set": body.channels} if body.channels else {}
    private_content = {"private_content": body.private} if body.private is not None else {}
    call_sound = {"call_sound": body.call_sound} if body.call_sound else {}
    installation = body.installation_id
    replaced: list[dict] = []
    if installation:
        # Eine Installation, ein Eintrag (#2467): frühere Tokens derselben Installation ersetzt der neue. Kanäle und
        # „ohne Inhalt“ hängen am Gerät und gehen mit, wenn die App sie diesmal nicht meldet.
        replaced = await db.mobile_push_tokens.find(
            {"installation_id": installation, "token": {"$ne": token}},
            {"_id": 0, "token": 1, "user_id": 1, "channel_set": 1, "call_sound": 1, "private_content": 1, "updated_at": 1},
        ).sort("updated_at", -1).to_list(50)
        own = [row for row in replaced if row.get("user_id") == user["id"]] or replaced
        if own and not channel_set and own[0].get("channel_set"):
            channel_set = {"channel_set": own[0]["channel_set"]}
        if own and not private_content and own[0].get("private_content") is not None:
            private_content = {"private_content": own[0]["private_content"]}
        if own and not call_sound and own[0].get("call_sound"):
            call_sound = {"call_sound": own[0]["call_sound"]}
    await db.mobile_push_tokens.update_one(
        {"token": token},
        {
            "$set": {
                "token": token,
                "user_id": user["id"],
                "platform": body.platform,
                "device_name": body.device_name,
                "enabled": True,
                "updated_at": now,
                **({"installation_id": installation} if installation else {}),
                **channel_set,
                **private_content,
                **call_sound,
            },
            "$setOnInsert": {"created_at": now},
            # Wieder angemeldet: die Frist für alte Geräte (#2467) läuft nicht mehr.
            "$unset": {"disabled_at": ""},
        },
        upsert=True,
    )
    # Ein Gerät gehört genau einem Konto (#1053): meldet es sich für dieses an, ist es bei jedem anderen weg - auch wenn
    # die App das vorige Konto beim Wechsel nicht mehr abmelden konnte.
    await db.mobile_push_tokens.delete_many({"token": token, "user_id": {"$ne": user["id"]}})
    if installation:
        # Dieselbe Regel für die Installation: ihre alten Tokens gehen, egal unter welchem Konto sie standen. Nur ältere als
        # dieser - melden sich zwei Tokens gleichzeitig an, bleibt der spätere stehen, statt dass beide einander löschen.
        await db.mobile_push_tokens.delete_many({"installation_id": installation, "token": {"$ne": token}, "updated_at": {"$lt": now}})
    stored = await db.mobile_push_tokens.find_one({"token": token, "user_id": user["id"]}, {"_id": 0, "private_content": 1})
    # App-Nutzer III braucht Push in der App: gleich auswerten, nicht erst beim nächsten Abgleich.
    from services.achievement_queue import request_evaluation
    await request_evaluation([user["id"]], "push_token", sources={"profile"})
    # Die App erfährt, ob der Server Pushes ohne Inhalt schickt (#1052) - ein alter Server antwortet ohne das Feld.
    return {"ok": True, "private_content": bool((stored or {}).get("private_content"))}


@router.delete("/push-token")
async def unregister_mobile_push_token(body: MobilePushTokenCreate, user: dict = Depends(get_current_user)):
    db = get_db()
    now = now_utc().isoformat()
    result = await db.mobile_push_tokens.update_one(
        # Ab dem Abmelden läuft die Frist, nach der der Eintrag verschwindet (#2467, Job ``ops_retention``). Nur ein aktiver
        # Eintrag wird abgemeldet - ein wiederholtes Abmelden schiebt die Frist nicht hinaus.
        {"token": body.token.strip(), "user_id": user["id"], "enabled": {"$ne": False}},
        {"$set": {"enabled": False, "disabled_at": now, "updated_at": now}},
    )
    return {"ok": True, "updated": result.modified_count}
