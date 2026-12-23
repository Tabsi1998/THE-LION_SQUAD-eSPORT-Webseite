"""Wochen-Aufgaben für den Löwen-Rang (#1669): jede Woche drei Aufgaben aus einem Vorrat, die Extra-XP bringen.

- Die Woche ist die Wiener Kalenderwoche (Montag bis Sonntag). Ihre drei Aufgaben stehen fest, sobald die Woche
  zum ersten Mal gebraucht wird (``weekly_task_weeks``, je Woche ein Eintrag mit einer Abschrift der Aufgaben) -
  ändert die Verwaltung den Vorrat, gilt das ab der nächsten Woche.
- Der Fortschritt kommt aus den XP-Ereignissen der Woche (``xp_events``, Feld ``day``): wer ein Spiel bestreitet,
  bekommt dafür schon XP, die Aufgabe zählt nur mit. So gibt es keinen zweiten Zähler, der auseinanderlaufen kann.
- Die Extra-XP sind eine Gutschrift mit der Quelle ``weekly_task`` und dem Bezug ``<Woche>:<Aufgabe>`` - der
  eindeutige Index auf ``xp_events`` sorgt dafür, dass jede Aufgabe je Woche genau einmal zählt.
- Keine Strafen, keine Serien: eine verpasste Woche kostet nichts, die nächste beginnt neu.
"""
from __future__ import annotations

import logging
import random
from datetime import date, datetime, timedelta

from pymongo.errors import DuplicateKeyError

from database import get_db
from models import new_id, now_utc
from services import xp

logger = logging.getLogger("tls.weekly_tasks")

TASKS_PER_WEEK = 3
SOURCE = "weekly_task"
BONUS_MIN, BONUS_MAX = 10, 500
TARGET_MIN, TARGET_MAX = 1, 20

# Was eine Aufgabe zählen kann: XP-Quellen, die man mit eigenem Tun erreicht. Erfolge, Korrekturen und die Aufgaben
# selbst zählen nicht.
TASK_SOURCES: dict[str, str] = {
    "match_played": "Spiele bestreiten",
    "match_won": "Spiele gewinnen",
    "tournament_registered": "Zu Turnieren anmelden",
    "checked_in": "Bei Turnieren einchecken",
    "lap_valid": "Gültige Runden in Fast Lap fahren",
    "personal_best": "Eigene Bestzeit verbessern",
    "event_attended": "Events besuchen",
    "daily_login": "Tage vorbeischauen",
    "friend": "Freundschaften schließen",
    "vote": "An Abstimmungen teilnehmen",
    "community_chat": "Im Community-Chat schreiben",
    "team_chat": "Im Team-Chat schreiben",
    "helper_hour": "Helferstunden leisten",
}

# Der Anfangsvorrat - fair und in einer normalen Woche erreichbar. Die Verwaltung kann jede Aufgabe ändern oder ruhen lassen.
DEFAULT_POOL: tuple[dict, ...] = (
    {"id": "wt-spiele", "title": "Drei Spiele bestreiten", "description": "Ein Match in einem Turnier oder einer Liga zählt - egal, wie es ausgeht.", "source": "match_played", "target": 3, "bonus": 120},
    {"id": "wt-runde", "title": "Eine Zeit einreichen", "description": "Fahr eine gültige Runde in Fast Lap.", "source": "lap_valid", "target": 1, "bonus": 80},
    {"id": "wt-bestzeit", "title": "Eigene Bestzeit knacken", "description": "Verbessere deine Zeit auf einer Strecke.", "source": "personal_best", "target": 1, "bonus": 100},
    {"id": "wt-event", "title": "Ein Event besuchen", "description": "Komm bei einem Vereins-Event vorbei und lass dich einchecken.", "source": "event_attended", "target": 1, "bonus": 150},
    {"id": "wt-turnier", "title": "Bei einem Turnier anmelden", "description": "Such dir ein offenes Turnier aus.", "source": "tournament_registered", "target": 1, "bonus": 80},
    {"id": "wt-besuch", "title": "An drei Tagen vorbeischauen", "description": "Melde dich an drei verschiedenen Tagen an.", "source": "daily_login", "target": 3, "bonus": 60},
    {"id": "wt-chat", "title": "In der Community mitreden", "description": "Schreib fünf Nachrichten im Community-Chat.", "source": "community_chat", "target": 5, "bonus": 50},
)


# ------------------------------------------------------------------ Woche

def _vienna_date(now: datetime | date | None = None) -> date:
    if isinstance(now, date) and not isinstance(now, datetime):
        return now
    return (now or now_utc()).astimezone(xp.VIENNA).date()


def week_key(now: datetime | date | None = None) -> str:
    year, week, _ = _vienna_date(now).isocalendar()
    return f"{year}-W{week:02d}"


def week_bounds(now: datetime | date | None = None) -> tuple[str, str]:
    """Montag und Sonntag der Wiener Woche als ``JJJJ-MM-TT`` - dieselbe Form wie ``xp_events.day``. ``now`` darf auch
    ein Wiener Tag sein (etwa ``xp_events.day``)."""
    today = _vienna_date(now)
    monday = today - timedelta(days=today.weekday())
    return monday.isoformat(), (monday + timedelta(days=6)).isoformat()


def pick(pool: list[dict], week: str, count: int = TASKS_PER_WEEK) -> list[dict]:
    """Drei Aufgaben aus dem aktiven Vorrat - für dieselbe Woche immer dieselben, je Quelle höchstens eine."""
    rng = random.Random(f"weekly-tasks:{week}")
    candidates = sorted(pool, key=lambda task: str(task.get("id")))
    rng.shuffle(candidates)
    chosen, sources = [], set()
    for task in candidates:
        if task.get("source") in sources:
            continue
        chosen.append(task)
        sources.add(task.get("source"))
        if len(chosen) >= count:
            break
    return chosen


def _snapshot(task: dict) -> dict:
    return {key: task.get(key) for key in ("id", "title", "description", "source", "target", "bonus")}


# ------------------------------------------------------------------ Vorrat und Auswahl

async def ensure_indexes(db) -> None:
    await db.weekly_task_weeks.create_index("week", unique=True)
    await db.weekly_tasks.create_index("id", unique=True)


async def seed_defaults(db) -> None:
    """Den Anfangsvorrat einmal anlegen - eine geänderte oder ruhende Aufgabe bleibt, wie die Verwaltung sie hinterließ."""
    if await db.weekly_tasks.count_documents({}, limit=1):
        return
    stamp = now_utc().isoformat()
    for task in DEFAULT_POOL:
        await db.weekly_tasks.update_one({"id": task["id"]}, {"$setOnInsert": {**task, "active": True, "created_at": stamp}}, upsert=True)


async def pool(db) -> list[dict]:
    await seed_defaults(db)
    return await db.weekly_tasks.find({}, {"_id": 0}).sort("title", 1).to_list(500)


async def selection(db, now: datetime | None = None, *, create: bool = True) -> dict | None:
    """Die Aufgaben der Woche. Beim ersten Bedarf gezogen und festgehalten, danach nur gelesen."""
    week = week_key(now)
    doc = await db.weekly_task_weeks.find_one({"week": week}, {"_id": 0})
    if doc or not create:
        return doc
    await seed_defaults(db)
    active = await db.weekly_tasks.find({"active": True}, {"_id": 0}).to_list(500)
    doc = {"week": week, "tasks": [_snapshot(task) for task in pick(active, week)], "created_at": now_utc().isoformat()}
    try:
        await db.weekly_task_weeks.insert_one(dict(doc))
    except DuplicateKeyError:
        # Gleichzeitig gezogen: es gilt, was zuerst dastand.
        return await db.weekly_task_weeks.find_one({"week": week}, {"_id": 0})
    return doc


# ------------------------------------------------------------------ Fortschritt und Extra-XP

def award_ref(week: str, task_id: str) -> str:
    return f"{week}:{task_id}"


async def _progress(db, user_id: str, tasks: list[dict], now: datetime | date | None) -> dict[str, int]:
    start, end = week_bounds(now)
    out: dict[str, int] = {}
    for task in tasks:
        out[task["id"]] = await db.xp_events.count_documents(
            {"user_id": user_id, "source": task.get("source"), "day": {"$gte": start, "$lte": end}})
    return out


async def check(user_id: str, now: datetime | None = None, *, create: bool = True, celebrate: bool = False) -> dict:
    """Fortschritt der Woche lesen und für jede erfüllte Aufgabe die Extra-XP gutschreiben (je Aufgabe und Woche einmal).

    ``just_awarded`` heißt: diese Gutschrift hat die Person noch nicht gesehen - nur dann feiert die Anzeige den
    Abschluss. Meist schreibt schon ``xp.grant`` gut (nach dem Spiel, der Runde); mit ``celebrate`` (der Abruf der
    Person selbst) zählt eine Gutschrift ohne ``celebrated_at`` als neu und wird danach als gezeigt markiert."""
    db = get_db()
    chosen = await selection(db, now, create=create)
    start, end = week_bounds(now)
    if not chosen:
        return {"week": week_key(now), "starts": start, "ends": end, "tasks": [], "done": 0, "bonus_earned": 0, "bonus_open": 0}
    week = chosen["week"]
    tasks = chosen.get("tasks") or []
    progress = await _progress(db, user_id, tasks, now)
    refs = [award_ref(week, task["id"]) for task in tasks]
    awarded = {row["ref"]: row async for row in db.xp_events.find({"user_id": user_id, "source": SOURCE, "ref": {"$in": refs}}, {"_id": 0, "ref": 1, "amount": 1, "bonus": 1, "at": 1, "celebrated_at": 1})}
    rows = []
    for task in tasks:
        target = max(1, int(task.get("target") or 1))
        count = int(progress.get(task["id"]) or 0)
        ref = award_ref(week, task["id"])
        event = awarded.get(ref)
        just_now = False
        if count >= target and not event:
            result = await xp.grant(user_id, SOURCE, ref, amount=int(task.get("bonus") or 0), note=str(task.get("title") or "")[:80])
            if result:
                just_now = True
                event = {"amount": result["amount"], "bonus": result["bonus"], "at": now_utc().isoformat()}
        if celebrate and event and not event.get("celebrated_at"):
            just_now = True
        rows.append({
            "id": task["id"], "title": task.get("title"), "description": task.get("description") or "", "source": task.get("source"),
            "target": target, "progress": min(count, target), "done": count >= target, "bonus": int(task.get("bonus") or 0),
            "awarded": bool(event), "awarded_xp": int((event or {}).get("amount") or 0) + int((event or {}).get("bonus") or 0),
            "awarded_at": (event or {}).get("at"), "just_awarded": just_now,
        })
    if celebrate:
        shown = [award_ref(week, row["id"]) for row in rows if row["just_awarded"]]
        if shown:
            await db.xp_events.update_many({"user_id": user_id, "source": SOURCE, "ref": {"$in": shown}, "celebrated_at": {"$exists": False}},
                                           {"$set": {"celebrated_at": now_utc().isoformat()}})
    return {
        "week": week, "starts": start, "ends": end, "tasks": rows, "done": sum(1 for row in rows if row["done"]),
        "bonus_earned": sum(row["awarded_xp"] for row in rows), "bonus_open": sum(row["bonus"] for row in rows if not row["awarded"]),
    }


async def after_grant(user_id: str, source: str) -> None:
    """Nach einer XP-Gutschrift: zählt die Quelle für eine Aufgabe dieser Woche, gleich prüfen. Eine Woche, die noch
    niemand angesehen hat, wird hier nicht gezogen - das holt der erste Blick nach, denn er zählt die ganze Woche."""
    if source not in TASK_SOURCES:
        return
    try:
        chosen = await selection(get_db(), create=False)
        if chosen and any(task.get("source") == source for task in chosen.get("tasks") or []):
            await check(user_id, create=False)
    except Exception:  # noqa: BLE001 - die Aufgaben dürfen keine Gutschrift stören
        logger.warning("[weekly_tasks] check after grant failed", exc_info=True)


async def after_revoke(user_id: str, source: str, day: str | None) -> None:
    """Nach einer Rücknahme (etwa Turnier-Abmeldung, zurückgenommener Check-in): sinkt eine schon gutgeschriebene
    Aufgabe jener Woche unter ihr Ziel, geht auch ihre Extra-XP zurück. Das ist keine Strafe, nur die Rücknahme der
    Rücknahme - wer die Aufgabe danach wieder erfüllt, bekommt die Extra-XP erneut. Sonst ließe sich „Bei einem Turnier
    anmelden“ mit Anmelden und Abmelden erfüllen."""
    if source not in TASK_SOURCES or not day:
        return
    try:
        when = date.fromisoformat(str(day)[:10])
        db = get_db()
        chosen = await db.weekly_task_weeks.find_one({"week": week_key(when)}, {"_id": 0})
        tasks = [task for task in (chosen or {}).get("tasks") or [] if task.get("source") == source]
        if not tasks:
            return
        progress = await _progress(db, user_id, tasks, when)
        for task in tasks:
            if int(progress.get(task["id"]) or 0) < max(1, int(task.get("target") or 1)):
                await xp.revoke(user_id, SOURCE, award_ref(chosen["week"], task["id"]))
    except Exception:  # noqa: BLE001 - die Aufgaben dürfen keine Rücknahme stören
        logger.warning("[weekly_tasks] check after revoke failed", exc_info=True)


# ------------------------------------------------------------------ Verwaltung

async def save_task(db, data: dict, *, actor_id: str, task_id: str | None = None) -> dict:
    if data.get("source") not in TASK_SOURCES:
        raise ValueError("Diese Quelle kann keine Wochen-Aufgabe zählen.")
    fields = {
        "title": str(data.get("title") or "").strip()[:80], "description": str(data.get("description") or "").strip()[:200],
        "source": data["source"], "target": int(data.get("target") or 1), "bonus": int(data.get("bonus") or 0),
        "active": bool(data.get("active", True)), "updated_at": now_utc().isoformat(), "updated_by": actor_id,
    }
    if not fields["title"]:
        raise ValueError("Die Aufgabe braucht einen Titel.")
    if task_id:
        found = await db.weekly_tasks.find_one_and_update({"id": task_id}, {"$set": fields}, projection={"_id": 0})
        if not found:
            raise LookupError("Aufgabe nicht gefunden.")
        action = "weekly_task.update"
    else:
        await seed_defaults(db)
        task_id = new_id()
        await db.weekly_tasks.insert_one({"id": task_id, **fields, "created_at": fields["updated_at"]})
        action = "weekly_task.create"
    await db.audit_logs.insert_one({"id": new_id(), "action": action, "actor_id": actor_id, "target_id": task_id,
                                    "data": {key: fields[key] for key in ("source", "target", "bonus", "active")}, "created_at": fields["updated_at"]})
    return await db.weekly_tasks.find_one({"id": task_id}, {"_id": 0})
