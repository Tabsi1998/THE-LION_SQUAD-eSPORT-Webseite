"""XP (#617): was man tut, bringt Erfahrung - getrennt von den Erfolgspunkten, mit Tagesdeckeln, Vereinsbonus
und Prestige. Jede Gutschrift ist ein Ereignis in ``xp_events`` (nachvollziehbar, Wochenrückblick #622),
der Stand je Person steht in ``user_xp``. Ein Level-Aufstieg legt eine Benachrichtigung an; die Zeremonie
(#618) und die Push (#622) hängen sich daran.

``ref`` macht eine Gutschrift eindeutig: dasselbe Match zweimal melden bringt nichts doppelt.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from database import get_db
from models import new_id, now_utc
from services import levels
from services.achievement_visibility import listed_accounts_query
from services.xp_view import _is_member, own_view, state, view  # noqa: F401 - umgezogen (#1420), hier weiter erreichbar

logger = logging.getLogger("tls.xp")
VIENNA = ZoneInfo("Europe/Vienna")
PRESTIGE_UNDO_HOURS = 24

# Quelle → (XP je Ereignis, Deckel je Tag in Ereignissen oder None). Erfolge bringen Punkte × 10.
SOURCES: dict[str, tuple[int, int | None]] = {
    "match_played": (20, None),
    "match_won": (40, None),
    "tournament_registered": (30, None),
    "checked_in": (10, None),
    "tournament_completed": (50, None),
    "podium_1": (150, None),
    "podium_2": (100, None),
    "podium_3": (60, None),
    "lap_valid": (5, 100),
    "personal_best": (15, None),
    "pole": (50, None),
    "event_attended": (60, None),
    # Discord (#2237): Betrag, Abstand und Tagesdeckel stellt der Admin ein - services/discord_xp.py prüft sie und gibt den Betrag mit.
    "discord_message": (1, None),
    "discord_voice": (1, None),
    "community_chat": (1, 30),
    "team_chat": (1, 30),
    "daily_login": (10, 1),
    "friend": (10, None),
    "team_joined": (30, None),
    "season_completed": (100, None),
    "meeting": (100, None),
    "helper_hour": (50, None),
    "vote": (20, None),
    "achievement": (0, None),
    "correction": (0, None),
    # Wochen-Aufgaben (#1669): der Betrag steht an der Aufgabe, services/weekly_tasks.py gibt ihn mit.
    "weekly_task": (0, None),
}
ACHIEVEMENT_FACTOR = 10
LOGIN_STREAK_STEP = 5
LOGIN_STREAK_MAX = 50


# Wer nach einer Gutschrift oder Rücknahme etwas prüfen will (die Wochen-Aufgaben, #1669), meldet sich hier an - so muss
# dieses Modul niemanden importieren, und es entsteht kein Import-Kreis. Ein Fehler dort fängt der Listener selbst ab.
GRANT_LISTENERS: list = []
REVOKE_LISTENERS: list = []


def on_grant(listener) -> None:
    """``listener(user_id, source)`` läuft nach jeder Gutschrift."""
    if listener not in GRANT_LISTENERS:
        GRANT_LISTENERS.append(listener)


def on_revoke(listener) -> None:
    """``listener(user_id, source, day)`` läuft nach jeder Rücknahme - ``day`` ist der Wiener Tag der Gutschrift."""
    if listener not in REVOKE_LISTENERS:
        REVOKE_LISTENERS.append(listener)


def today_key(now: datetime | None = None) -> str:
    return (now or now_utc()).astimezone(VIENNA).date().isoformat()


async def ensure_indexes(db) -> None:
    await db.xp_events.create_index([("user_id", 1), ("source", 1), ("ref", 1)], unique=True)
    await db.xp_events.create_index([("user_id", 1), ("at", -1)])
    await db.xp_events.create_index([("user_id", 1), ("source", 1), ("day", 1)])
    # Rücknahme eines Spiels für alle Beteiligten (#1669, ``match_xp.revoke_match_xp``): nach Bezug, ohne Person.
    await db.xp_events.create_index([("ref", 1), ("source", 1)])
    await db.user_xp.create_index([("total", -1)])


async def grant(user_id: str, source: str, ref: str, *, amount: int | None = None, count: int = 1, note: str | None = None) -> dict | None:
    """XP gutschreiben. None, wenn die Quelle unbekannt ist, der Bezug schon gezählt wurde oder der Tagesdeckel voll ist."""
    if source not in SOURCES or not user_id:
        return None
    base, cap = SOURCES[source]
    if amount is None:
        amount = base * max(1, int(count))
    if amount <= 0 and source != "correction":
        return None
    db = get_db()
    day = today_key()
    if cap is not None:
        used = await db.xp_events.count_documents({"user_id": user_id, "source": source, "day": day})
        if used >= cap:
            return None
    member = await _is_member(user_id)
    before = await state(user_id)
    prestige = int(before.get("prestige") or 0)
    bonus = int(round(amount * levels.MEMBER_BONUS)) if member and amount > 0 else 0
    event = {
        "id": new_id(), "user_id": user_id, "source": source, "ref": str(ref), "amount": int(amount), "bonus": bonus,
        "note": note, "day": day, "at": now_utc().isoformat(),
    }
    try:
        await db.xp_events.insert_one(event)
    except DuplicateKeyError:
        return None
    # Atomar erhöhen, und Level und Stand aus dem, was danach wirklich dasteht: gleichzeitige Gutschriften und Rücknahmen
    # überschreiben sich nicht, und jede sieht ihren eigenen Aufstieg. Nur eine Korrektur unter null setzt den Stand fest.
    delta = amount + bonus
    after = await db.user_xp.find_one_and_update(
        {"user_id": user_id}, {"$inc": {"total": delta}, "$set": {"updated_at": event["at"]}, "$setOnInsert": {"user_id": user_id, "prestige": prestige}},
        upsert=True, return_document=ReturnDocument.AFTER, projection={"_id": 0, "total": 1, "prestige": 1},
    )
    raw_total = int((after or {}).get("total") or 0)
    prestige = int((after or {}).get("prestige", prestige) or 0)
    total_after = max(0, raw_total)
    if raw_total < 0:
        await db.user_xp.update_one({"user_id": user_id, "total": {"$lt": 0}}, {"$set": {"total": 0}})
    level_before = levels.level_for_xp(max(0, raw_total - delta), prestige)
    level_after = levels.level_for_xp(total_after, prestige)
    await db.user_xp.update_one({"user_id": user_id}, {"$set": {"level": level_after}})
    result = {"amount": amount, "bonus": bonus, "total": total_after, "level": level_after, "level_up": level_after > level_before, "title_changed": levels.title_for_level(level_after) != levels.title_for_level(level_before)}
    if result["level_up"]:
        await _level_up(user_id, level_before, level_after, prestige)
        try:
            from services.achievement_queue import request_evaluation
            await request_evaluation([user_id], "level_up", sources={"xp"})
        except Exception:  # noqa: BLE001
            logger.debug("[xp] queue after level-up failed", exc_info=True)
    # Wochen-Aufgaben (#1669): zählt diese Quelle für eine Aufgabe der Woche, gleich die Extra-XP prüfen.
    for listener in list(GRANT_LISTENERS):
        await listener(user_id, source)
    return result


async def revoke(user_id: str, source: str, ref: str) -> dict | None:
    """Eine Gutschrift zurücknehmen (#2127, EV12): der Eintrag fällt weg, der Stand sinkt um genau diesen Betrag - samt
    Mitglieder-Bonus. None, wenn es dazu nichts (mehr) gibt; ein zweiter Aufruf ändert also nichts, und dieselbe
    Quelle lässt sich danach wieder gutschreiben. Das Level sinkt still mit; eine Gutschrift aus der Zeit vor einem
    Prestige zählt im neuen Stand nicht mehr und wird nur gelöscht."""
    if not user_id:
        return None
    db = get_db()
    event = await db.xp_events.find_one_and_delete({"user_id": user_id, "source": source, "ref": str(ref)}, projection={"_id": 0})
    if not event:
        return None
    doc = await state(user_id)
    gained = int(event.get("amount") or 0) + int(event.get("bonus") or 0)
    if doc.get("prestige_at") and str(event.get("at") or "") < str(doc["prestige_at"]):
        return {"removed": 0, "total": int(doc.get("total") or 0)}
    prestige_stars = int(doc.get("prestige") or 0)
    # Atomar senken, sonst überschriebe eine gleichzeitige Gutschrift die Rücknahme; nie unter null.
    after = await db.user_xp.find_one_and_update({"user_id": user_id}, {"$inc": {"total": -gained}}, return_document=ReturnDocument.AFTER, projection={"_id": 0, "total": 1})
    total_after = int((after or {}).get("total") or 0)
    if total_after < 0:
        await db.user_xp.update_one({"user_id": user_id, "total": {"$lt": 0}}, {"$set": {"total": 0}})
        total_after = 0
    await db.user_xp.update_one({"user_id": user_id}, {"$set": {"level": levels.level_for_xp(total_after, prestige_stars), "updated_at": now_utc().isoformat()}})
    # Wochen-Aufgaben (#1669): fällt eine Aufgabe dadurch unter ihr Ziel, gehen auch ihre Extra-XP zurück.
    for listener in list(REVOKE_LISTENERS):
        await listener(user_id, source, event.get("day"))
    return {"removed": gained, "total": total_after}


# Mehrere Aufstiege in einer Auswertung (#1296): vier Erfolge auf einmal schickten vier Meldungen „Level X erreicht“
# hintereinander. In einer Sammlung (``collected_level_ups``) merkt sich jede Person nur den Stand vor dem ersten und
# nach dem letzten Aufstieg - am Ende kommt eine Meldung mit dem erreichten Level.
_level_batch: ContextVar[dict | None] = ContextVar("xp_level_batch", default=None)


async def _level_up(user_id: str, before: int, after: int, prestige: int) -> None:
    # Neuer Löwenrang (#2233): die Rang-Rolle im Discord gleich nachziehen - auch bei einer stillen Neuberechnung.
    if levels.rank_for_level(after) != levels.rank_for_level(before):
        _discord_rank_soon()
    # Neuberechnung (#2340): ein Aufstieg aus still vergebenen Erfolgen meldet sich nicht - das Level steht trotzdem.
    from services.achievement_core import in_quiet_scope
    if in_quiet_scope():
        return
    if levels.rank_for_level(after) > levels.rank_for_level(before):
        await _remember_rank_up(user_id, before, after, prestige)
    batch = _level_batch.get()
    if batch is None:
        await _announce_level_up(user_id, before, after, prestige)
        return
    first = batch.get(user_id)
    batch[user_id] = (min(before, first[0]) if first else before, max(after, first[1]) if first else after, prestige)


async def _remember_rank_up(user_id: str, before: int, after: int, prestige: int) -> None:
    """Aufstiegs-Meldung im Discord (#2238) vormerken - der Job sammelt zehn Minuten und sendet dann."""
    try:
        from services.discord_rank_ups import remember
        await remember(get_db(), user_id, before, after, prestige)
    except Exception:  # noqa: BLE001 - ein Fehler hier darf keine Gutschrift verhindern
        logger.warning("[xp] rank-up announcement failed", exc_info=True)


def _discord_rank_soon() -> None:
    try:
        from services.discord_rank_refresh import refresh_soon
        refresh_soon()
    except Exception:  # noqa: BLE001 - der Abgleich alle zehn Minuten holt es nach
        logger.debug("[xp] discord rank refresh failed", exc_info=True)


@asynccontextmanager
async def collected_level_ups():
    """Aufstiege sammeln und am Ende je Person einmal melden. Liegt schon eine Sammlung offen, meldet diese."""
    if _level_batch.get() is not None:
        yield
        return
    batch: dict[str, tuple[int, int, int]] = {}
    token = _level_batch.set(batch)
    try:
        yield
    finally:
        _level_batch.reset(token)
        for uid, (before, after, prestige) in batch.items():
            await _announce_level_up(uid, before, after, prestige)


async def _announce_level_up(user_id: str, before: int, after: int, prestige: int) -> None:
    try:
        from services.user_notifications import create_user_notification
        title = levels.title_for_level(after)
        changed = title != levels.title_for_level(before)
        await create_user_notification(
            user_id, f"Level {after} erreicht", f"Du bist jetzt {title}." if changed else f"Weiter so – als Nächstes {levels.next_title_at(after) or levels.MAX_LEVEL}: {levels.title_for_level(levels.next_title_at(after) or levels.MAX_LEVEL)}.",
            url="/profile?tab=achievements", kind="level",
            meta={"level": after, "previous": before, "title": title, "title_changed": changed, "prestige": prestige, "dedupe_key": f"level:{user_id}:{prestige}:{after}"},
        )
    except Exception:  # noqa: BLE001 - ein Fehler hier darf keine Gutschrift verhindern
        logger.warning("[xp] level-up notification failed", exc_info=True)


_daily_seen: dict[str, str] = {}


async def daily_login_once(user_id: str) -> dict | None:
    """Wie grant_daily_login, aber je Prozess und Tag nur ein Blick in die Datenbank."""
    day = today_key()
    if _daily_seen.get(user_id) == day:
        return None
    _daily_seen[user_id] = day
    if len(_daily_seen) > 20000:
        _daily_seen.clear()
    return await grant_daily_login(user_id)


async def grant_daily_login(user_id: str) -> dict | None:
    """Ein Tag mit Anmeldung: 10 XP plus 5 je Serientag (höchstens 50). Serie reißt nach einem Tag Pause."""
    db = get_db()
    day = today_key()
    doc = await state(user_id)
    if doc.get("last_login_day") == day:
        return None
    yesterday = (now_utc().astimezone(VIENNA).date() - timedelta(days=1)).isoformat()
    streak = int(doc.get("login_streak") or 0) + 1 if doc.get("last_login_day") == yesterday else 1
    update = {"$set": {"last_login_day": day, "login_streak": streak, "login_streak_max": max(streak, int(doc.get("login_streak_max") or 0))}, "$setOnInsert": {"user_id": user_id, "total": 0, "prestige": 0, "level": 1}}
    # Geburtstagskind (#616): eine Anmeldung am eigenen Geburtstag zählt - aus dem Profil, nie nach außen.
    user = await db.users.find_one({"id": user_id}, {"_id": 0, "birth_date": 1}) or {}
    if str(user.get("birth_date") or "")[5:10] == day[5:10]:
        update["$inc"] = {"birthday_logins": 1}
    await db.user_xp.update_one({"user_id": user_id}, update, upsert=True)
    amount = min(SOURCES["daily_login"][0] + LOGIN_STREAK_STEP * (streak - 1), LOGIN_STREAK_MAX)
    return await grant(user_id, "daily_login", day, amount=amount)


async def grant_achievement(user_id: str, tier: dict) -> dict | None:
    points = int(tier.get("points") or 0)
    return await grant(user_id, "achievement", str(tier.get("code")), amount=points * ACHIEVEMENT_FACTOR)


async def grant_achievement_many(user_ids: list[str], tier: dict) -> list[dict]:
    points = int(tier.get("points") or 0)
    return await grant_many(user_ids, "achievement", str(tier.get("code")), amount=points * ACHIEVEMENT_FACTOR)


async def grant_many(user_ids: list[str], source: str, ref: str, *, amount: int) -> list[dict]:
    """Dieselbe Gutschrift für viele (Massenvergabe, E10) - rechnet wie ``grant``, aber in wenigen Schreibzügen:
    schon gezählte Bezüge, Stände und Mitgliedschaften gesammelt lesen, die Ereignisse in einem Zug schreiben, die
    Stände je gleichem Zuwachs und Ziel-Level gemeinsam erhöhen ($inc, atomar). Level-ups melden sich wie bei
    ``grant``. Nur für Gutschriften ohne Tagesdeckel und mit positivem Betrag - sonst einzeln."""
    from collections import defaultdict
    from pymongo.errors import BulkWriteError
    from services.membership_service import is_active_member

    ids = [uid for uid in dict.fromkeys(user_ids or []) if uid]
    if source not in SOURCES or not ids or amount <= 0:
        return []
    if SOURCES[source][1] is not None:
        out = [await grant(uid, source, ref, amount=amount) for uid in ids]
        return [r for r in out if r]
    db = get_db()
    counted = {row["user_id"] async for row in db.xp_events.find({"user_id": {"$in": ids}, "source": source, "ref": str(ref)}, {"_id": 0, "user_id": 1})}
    ids = [uid for uid in ids if uid not in counted]
    if not ids:
        return []
    states = {doc["user_id"]: doc async for doc in db.user_xp.find({"user_id": {"$in": ids}}, {"_id": 0})}
    members = {doc["user_id"] async for doc in db.memberships.find({"user_id": {"$in": ids}}, {"_id": 0, "user_id": 1, "member_status": 1}) if is_active_member(doc)}
    day = today_key()
    stamp = now_utc().isoformat()
    events, plans = [], {}
    for uid in ids:
        before = states.get(uid) or {}
        prestige = int(before.get("prestige") or 0)
        bonus = int(round(amount * levels.MEMBER_BONUS)) if uid in members else 0
        events.append({"id": new_id(), "user_id": uid, "source": source, "ref": str(ref), "amount": int(amount), "bonus": bonus, "note": None, "day": day, "at": stamp})
        total_before = int(before.get("total") or 0)
        total_after = max(0, total_before + amount + bonus)
        plans[uid] = (prestige, bonus, total_before, total_after)
    try:
        await db.xp_events.insert_many(events, ordered=False)
    except BulkWriteError as exc:
        # Dazwischen schon gezählt (eindeutiger Index): diese Personen bekommen hier nichts.
        for err in (exc.details or {}).get("writeErrors", []):
            plans.pop(events[err["index"]]["user_id"], None)
    together: dict[tuple[int, int], list[str]] = defaultdict(list)
    new_docs: list[dict] = []
    results, risen = [], []
    for uid, (prestige, bonus, total_before, total_after) in plans.items():
        level_before = levels.level_for_xp(total_before, prestige)
        level_after = levels.level_for_xp(total_after, prestige)
        if uid in states:
            together[(amount + bonus, level_after)].append(uid)
        else:
            new_docs.append({"user_id": uid, "total": total_after, "level": level_after, "prestige": prestige, "updated_at": stamp})
        result = {"user_id": uid, "amount": amount, "bonus": bonus, "total": total_after, "level": level_after, "level_up": level_after > level_before,
                  "title_changed": levels.title_for_level(level_after) != levels.title_for_level(level_before)}
        results.append(result)
        if result["level_up"]:
            risen.append((uid, level_before, level_after, prestige))
    for (increment, level), uids in together.items():
        await db.user_xp.update_many({"user_id": {"$in": uids}}, {"$inc": {"total": increment}, "$set": {"level": level, "updated_at": stamp}})
    if new_docs:
        try:
            await db.user_xp.insert_many(new_docs, ordered=False)
        except BulkWriteError as exc:
            # Dazwischen angelegt: dann eben erhöhen.
            for err in (exc.details or {}).get("writeErrors", []):
                doc = new_docs[err["index"]]
                await db.user_xp.update_one({"user_id": doc["user_id"]}, {"$inc": {"total": doc["total"]}, "$set": {"level": doc["level"], "updated_at": stamp}})
    for uid, level_before, level_after, prestige in risen:
        await _level_up(uid, level_before, level_after, prestige)
    if risen:
        try:
            from services.achievement_queue import request_evaluation
            await request_evaluation([uid for uid, *_ in risen], "level_up", sources={"xp"})
        except Exception:  # noqa: BLE001
            logger.debug("[xp] queue after level-up failed", exc_info=True)
    return results


async def correct(user_id: str, amount: int, reason: str, actor_id: str) -> dict:
    """Admin-Korrektur, auch negativ - immer mit Grund und Protokoll."""
    ref = f"{actor_id}:{now_utc().isoformat()}"
    result = await grant(user_id, "correction", ref, amount=int(amount), note=reason)
    await get_db().audit_logs.insert_one({"id": new_id(), "action": "xp.correction", "actor_id": actor_id, "target_id": user_id, "data": {"amount": int(amount), "reason": reason}, "created_at": now_utc().isoformat()})
    return result or await view(user_id)


# ------------------------------------------------------------------ Prestige

async def prestige(user_id: str) -> dict:
    """Ab Level 60, freiwillig: ein Stern, Level zurück auf 1, XP auf null, Erfolge bleiben. 24 Stunden rücknehmbar."""
    db = get_db()
    doc = await state(user_id)
    stars = int(doc.get("prestige") or 0)
    if levels.level_for_xp(doc.get("total", 0), stars) < levels.MAX_LEVEL:
        raise ValueError("Prestige gibt es erst ab Level 60.")
    if stars >= levels.MAX_PRESTIGE:
        raise ValueError("Mehr als fünf Sterne gibt es nicht.")
    stamp = now_utc().isoformat()
    await db.user_xp.update_one({"user_id": user_id}, {"$set": {"prestige": stars + 1, "total": 0, "level": 1, "prestige_at": stamp, "prestige_undo": {"total": int(doc.get("total") or 0), "prestige": stars, "until": (now_utc() + timedelta(hours=PRESTIGE_UNDO_HOURS)).isoformat()}}})
    await db.audit_logs.insert_one({"id": new_id(), "action": "xp.prestige", "actor_id": user_id, "target_id": user_id, "data": {"stars": stars + 1}, "created_at": stamp})
    await _announce_prestige(user_id, stars + 1, stamp)
    _discord_rank_soon()
    return await own_view(user_id)


async def _announce_prestige(user_id: str, stars: int, stamp: str) -> None:
    """Ein Eintrag im Postfach (#622) - die Person hat es selbst ausgelöst, also kein Push."""
    try:
        from services.user_notifications import create_user_notification
        await create_user_notification(
            user_id, f"Prestige {'★' * stars}", "Level zurück auf 1, deine Erfolge bleiben. 24 Stunden lang kannst du es rückgängig machen.",
            url="/profile?tab=achievements", kind="prestige",
            meta={"prestige": stars, "in_app_only": True, "dedupe_key": f"prestige:{user_id}:{stars}:{stamp}"},
        )
    except Exception:  # noqa: BLE001 - ein Fehler hier darf den Prestige nicht verhindern
        logger.warning("[xp] prestige notification failed", exc_info=True)


async def undo_prestige(user_id: str) -> dict:
    db = get_db()
    doc = await state(user_id)
    undo = doc.get("prestige_undo") or {}
    if not undo or str(undo.get("until") or "") < now_utc().isoformat():
        raise ValueError("Die Rücknahme war nur 24 Stunden lang möglich.")
    # Was seit dem Prestige dazukam, bleibt: zurück kommt der alte Stand plus die XP der letzten Stunden.
    restored = int(undo["total"]) + int(doc.get("total") or 0)
    await db.user_xp.update_one({"user_id": user_id}, {"$set": {"prestige": int(undo["prestige"]), "total": restored, "level": levels.level_for_xp(restored, int(undo["prestige"]))}, "$unset": {"prestige_undo": "", "prestige_at": ""}})
    _discord_rank_soon()
    return await own_view(user_id)


# ------------------------------------------------------------------ Erstberechnung

BASELINE_SOURCES = (
    ("matches_played", "match_played"), ("matches_won", "match_won"), ("tournaments_registered", "tournament_registered"),
    ("events_attended", "event_attended"), ("fastlap_valid_count", "lap_valid"), ("pole_count", "pole"),
    ("friends_count", "friend"), ("teams_founded", "team_joined"),
)


async def rebuild(user_id: str) -> dict:
    """Erstberechnung aus der Historie: Zähler × XP je Quelle plus Erfolge × 10 - einmal je Person, gemerkt.
    Danach zählen nur noch die Ereignisse; ein zweiter Aufruf ändert nichts."""
    db = get_db()
    doc = await state(user_id)
    if doc.get("baseline_at"):
        return doc
    from services.achievement_progress import compute_user_progress
    counters = await compute_user_progress(user_id)
    total = 0
    for counter, source in BASELINE_SOURCES:
        base, cap = SOURCES[source]
        count = int(counters.get(counter) or 0)
        total += base * (min(count, cap * 30) if cap else count)
    neg_groups = {g["code"] async for g in db.achievement_groups.find({"is_negative": True}, {"_id": 0, "code": 1})}
    tiers = {t["code"]: int(t.get("points") or 0) async for t in db.achievements.find({}, {"_id": 0, "code": 1, "points": 1})}
    async for award in db.user_achievements.find({"user_id": user_id}, {"_id": 0, "tier_code": 1, "group_code": 1}):
        if award.get("group_code") not in neg_groups:
            total += tiers.get(award.get("tier_code"), 0) * ACHIEVEMENT_FACTOR
    if await _is_member(user_id):
        total = int(round(total * (1 + levels.MEMBER_BONUS)))
    stamp = now_utc().isoformat()
    prestige_stars = int(doc.get("prestige") or 0)
    await db.user_xp.update_one({"user_id": user_id}, {"$set": {"total": total, "level": levels.level_for_xp(total, prestige_stars), "baseline_at": stamp, "updated_at": stamp}, "$setOnInsert": {"user_id": user_id, "prestige": 0}}, upsert=True)
    return await state(user_id)


async def rebuild_missing(limit: int = 200) -> int:
    """Konten ohne Erstberechnung nachziehen - der Scheduler ruft das minütlich, bis nichts mehr fehlt."""
    db = get_db()
    done_ids = {row["user_id"] async for row in db.user_xp.find({"baseline_at": {"$exists": True}}, {"_id": 0, "user_id": 1})}
    count = 0
    async for user in db.users.find({"user_type": {"$ne": "guest"}}, {"_id": 0, "id": 1}):
        if user["id"] in done_ids:
            continue
        await rebuild(user["id"])
        count += 1
        if count >= limit:
            break
    return count


async def leaderboard(limit: int = 24) -> list[dict]:
    """Rangliste nach Sternen, dann Level, dann XP - nur öffentliche Profile aktiver, nicht gesperrter Konten."""
    db = get_db()
    rows = await db.user_xp.find({"total": {"$gt": 0}}, {"_id": 0}).sort([("prestige", -1), ("level", -1), ("total", -1)]).to_list(500)
    if not rows:
        return []
    # Dieselben Konten wie die übrigen Ranglisten (#2492): ohne gesperrte, deaktivierte und gelöschte.
    shown = listed_accounts_query(r["user_id"] for r in rows)
    users = {u["id"]: u for u in await db.users.find(shown, {"_id": 0, "id": 1, "username": 1, "display_name": 1, "avatar_url": 1}).to_list(500)}
    out = []
    for row in rows:
        user = users.get(row["user_id"])
        if not user:
            continue
        out.append({"user_id": user["id"], "username": user.get("username"), "display_name": user.get("display_name") or user.get("username") or "Spieler", "avatar_url": user.get("avatar_url"),
                    "level": int(row.get("level") or 1), "xp": int(row.get("total") or 0), "prestige": int(row.get("prestige") or 0), "title": levels.title_for_level(int(row.get("level") or 1))})
        if len(out) >= max(1, min(int(limit or 24), 100)):
            break
    for index, row in enumerate(out):
        row["rank"] = index + 1
    return out
