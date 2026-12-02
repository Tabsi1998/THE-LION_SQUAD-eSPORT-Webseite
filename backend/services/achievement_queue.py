"""Erfolge sofort auswerten und gebündelt melden (#301).

Früher wertete nur der Profilbesuch aus: Wer nach dem Turniersieg nicht ins
Profil schaute, bekam den Erfolg Tage später. Jetzt stellt jedes Ereignis, das
etwas ändern kann, die Betroffenen in eine Warteschlange; ein Job arbeitet sie
alle 30 Sekunden ab - nicht im Anfrage-Pfad, und dauerhaft, damit ein Neustart
nichts verliert.

Gemeldet wird gebündelt: Mehrere Erfolge derselben Person innerhalb einer
Minute ergeben eine Discord-Meldung und eine Benachrichtigung.

Wer im Discord genannt wird: nur, wer ein öffentliches Profil hat, und nur für
Erfolgsgruppen, die öffentlich sind. Die Benachrichtigung an die Person selbst
kommt immer.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from database import get_db
from models import new_id, now_utc
from services.achievement_core import evaluator, in_quiet_scope

logger = logging.getLogger("tls.achievements.queue")

EVAL_DELAY_SECONDS = 5
BUNDLE_WINDOW_SECONDS = 60
BATCH = 100
SWEEP_ACTIVE_MINUTES = 20
STATE_ID = "achievement_queue_state"
# Quellen einer Chat-Nachricht (#2338).
CHAT_SOURCES = ("chat", "community")
# Quellen, deren Zähler alle in der Registry stehen (#2338): ein Eintrag nur mit diesen Quellen wertet leicht aus - ohne
# den alten Block, nur die Stufen dieser Zähler. Viele Chat- und Discord-Nachrichten kosten so wenig.
LIGHT_SOURCES = frozenset({"chat", "community", "discord", "signal"})


# ---------------------------------------------------------------- Auswerten

async def request_evaluation(user_ids, reason: str = "", sources=None, *, announce=None, delay_seconds: int | None = None,
                             occasion: dict | None = None, occasion_if_new: bool = False) -> int:
    """Betroffene vormerken. Idempotent: eine Person steht höchstens einmal in der Schlange. Mit ``sources``
    (#616) merkt sich der Eintrag, welche Zähler dran sind; ohne Quelle wird alles gerechnet. ``announce`` (#2340):
    welche Quellen dieses Ereignis im stillen Modus laut melden darf - ohne Angabe ``sources``; aus einer stillen
    Vergabe heraus (Neuberechnung) keine. ``delay_seconds`` (#2691): (auch) erst so spät auswerten - für etwas, das erst
    nach einer Frist zählt (ein Einlass nach ein paar Minuten). Wartet schon ein Eintrag oder kommt ein Ereignis dazu, bleibt
    es bei der frühen Auswertung; die späte steht in ``again_at`` und folgt danach (``process_queue``). ``occasion`` (#2740,
    services/achievement_reason.py): der Anlass für den Grund - nur Kennungen. Der Eintrag sammelt die Anlässe
    (``occasions``); nennen sie verschiedene Ereignisse, wertet er ohne Anlass aus (``pick_occasion``). Mit
    ``occasion_if_new`` zählt der Anlass nur für einen neuen Eintrag - ein wartender behält seine."""
    db = get_db()
    later = delay_seconds is not None
    due = (now_utc() + timedelta(seconds=delay_seconds if later else EVAL_DELAY_SECONDS)).isoformat()
    ids = sorted({uid for uid in (user_ids or []) if uid})
    loud = set() if in_quiet_scope() else set(sources or ()) if announce is None else set(announce)

    def update_for(user_id: str | None = None) -> dict:
        update = {"$set": {"reason": reason[:60], **({"user_id": user_id} if user_id else {})},
                  "$setOnInsert": {"created_at": now_utc().isoformat()}}
        if occasion and occasion_if_new:
            update["$setOnInsert"]["occasions"] = [occasion]
        elif occasion:
            update["$addToSet"] = {"occasions": occasion}
        if later:
            update["$setOnInsert"]["due_at"] = due
            update["$max"] = {"again_at": due}
        else:
            # Ein Ereignis wartet nie auf eine späte Auswertung (#2691): ein später Eintrag rückt vor, ``again_at`` bleibt.
            update["$min"] = {"due_at": due}
        if sources:
            update.setdefault("$addToSet", {})["sources"] = {"$each": sorted(set(sources))}
        else:
            update["$set"]["full"] = True
        if loud:
            update.setdefault("$addToSet", {})["announce"] = {"$each": sorted(loud)}
        return update

    if len(ids) <= 1:
        for user_id in ids:
            await db.achievement_eval_queue.update_one({"user_id": user_id}, update_for(user_id), upsert=True)
        return len(ids)
    # Viele auf einmal (Massenvergabe): vorhandene Einträge gemeinsam ergänzen, neue in einem Zug anlegen.
    present = set(await db.achievement_eval_queue.distinct("user_id", {"user_id": {"$in": ids}}))
    if present:
        update = update_for()
        update.pop("$setOnInsert")
        await db.achievement_eval_queue.update_many({"user_id": {"$in": sorted(present)}}, update)
    stamp = now_utc().isoformat()
    fresh = [{"user_id": uid, "reason": reason[:60], "due_at": due, "created_at": stamp, **({"sources": sorted(set(sources))} if sources else {"full": True}),
              **({"announce": sorted(loud)} if loud else {}), **({"again_at": due} if later else {}), **({"occasions": [occasion]} if occasion else {})}
             for uid in ids if uid not in present]
    if fresh:
        from pymongo.errors import BulkWriteError
        try:
            await db.achievement_eval_queue.insert_many(fresh, ordered=False)
        except BulkWriteError as exc:
            # Dazwischen vorgemerkt (eindeutiger Index): dann den Eintrag ergänzen.
            for err in (exc.details or {}).get("writeErrors", []):
                uid = fresh[err["index"]]["user_id"]
                await db.achievement_eval_queue.update_one({"user_id": uid}, update_for(uid), upsert=True)
    return len(ids)


async def request_chat_evaluation(user_id: str | None) -> int:
    """Nach einer Chat-Nachricht (#2338): vormerken statt sofort auswerten - viele Nachrichten hintereinander ergeben
    eine Auswertung, und der Absender wartet nicht darauf."""
    return await request_evaluation([user_id], "chat_message", sources=CHAT_SOURCES)


async def process_queue(limit: int = BATCH) -> dict:
    evaluate_user_progress = evaluator()
    db = get_db()
    due = await db.achievement_eval_queue.find({"due_at": {"$lte": now_utc().isoformat()}}, {"_id": 0}).sort("due_at", 1).to_list(limit)
    awarded = 0
    for entry in due:
        # Erst löschen: Kommt während der Auswertung ein neues Ereignis, steht die Person wieder drin.
        await db.achievement_eval_queue.delete_one({"user_id": entry["user_id"]})
        try:
            sources = None if entry.get("full") or not entry.get("sources") else set(entry["sources"])
            light = bool(sources) and sources <= LIGHT_SOURCES
            # Laut im stillen Modus (#2340) nur, was ein echtes Ereignis genannt hat - Sweep und Nachläufer bleiben still.
            # Der Anlass (#2740) nur, wenn genau einer vorgemerkt ist.
            picked = pick_occasion(entry)
            occasion = {"occasion": picked} if picked else {}
            awarded += await evaluate_user_progress(entry["user_id"], sources, legacy=not light, announce=tuple(entry.get("announce") or ()), **occasion)
        except Exception:  # noqa: BLE001 - eine kaputte Auswertung hält die anderen nicht auf
            logger.warning("[achievements] evaluation failed", exc_info=True)
        await _again_later(entry)
    if due:
        await db.settings.update_one({"id": STATE_ID}, {"$set": {"id": STATE_ID, "last_queue_run_at": now_utc().isoformat()}}, upsert=True)
    return {"evaluated": len(due), "awarded": awarded}


def pick_occasion(entry: dict) -> dict | None:
    """Der Anlass eines Eintrags (#2740): nennen alle vorgemerkten Anlässe dasselbe Ereignis (Art und Bezug), der mit dem
    spätesten Zeitpunkt - nennen sie verschiedene, keiner. Dann weiß niemand, welcher Anlass einen Erfolg gebracht hat."""
    found = [item for item in entry.get("occasions") or [] if isinstance(item, dict)]
    if isinstance(entry.get("occasion"), dict):   # Einträge aus der Zeit vor der Liste
        found.append(entry["occasion"])
    if not found:
        return None

    def same(item: dict) -> tuple:
        ref = item.get("ref") or {}
        return item.get("event"), ref.get("type"), ref.get("id")

    if len({same(item) for item in found}) != 1:
        return None
    return max(found, key=lambda item: str(item.get("at") or ""))


async def _again_later(entry: dict) -> None:
    """Die späte Auswertung (``again_at``, #2691) steht noch aus: wieder vormerken - mit denselben Quellen."""
    again = str(entry.get("again_at") or "")
    if not again or again <= now_utc().isoformat():
        return
    try:
        delay = max(0, int((datetime.fromisoformat(again) - now_utc()).total_seconds()) + 1)
        sources = None if entry.get("full") or not entry.get("sources") else entry["sources"]
        await request_evaluation([entry["user_id"]], str(entry.get("reason") or "again"), sources=sources,
                                 announce=tuple(entry.get("announce") or ()), delay_seconds=delay, occasion=pick_occasion(entry),
                                 # Kam inzwischen ein neues Ereignis, gilt dessen Anlass - der alte kommt nicht dazu (#2740).
                                 occasion_if_new=True)
    except Exception:  # noqa: BLE001 - dann holt es der nächste Lauf über alle nach
        logger.warning("[achievements] later evaluation not queued", exc_info=True)


async def sweep(*, everyone: bool = False) -> dict:
    """Netz unter den Auslösern: wer zuletzt aktiv war, wird vorgemerkt - nachts alle."""
    db = get_db()
    if everyone:
        user_ids = [u["id"] async for u in db.users.find({"is_active": True, "is_banned": {"$ne": True}}, {"_id": 0, "id": 1})]
    else:
        since = now_utc() - timedelta(minutes=SWEEP_ACTIVE_MINUTES)
        user_ids = list({s["user_id"] async for s in db.auth_sessions.find({"last_active": {"$gte": since}}, {"_id": 0, "user_id": 1}) if s.get("user_id")})
    queued = await request_evaluation(user_ids, "sweep_all" if everyone else "sweep")
    field = "last_full_sweep_at" if everyone else "last_sweep_at"
    await db.settings.update_one({"id": STATE_ID}, {"$set": {"id": STATE_ID, field: now_utc().isoformat(), f"{field}_count": queued}}, upsert=True)
    return {"queued": queued, "everyone": everyone}


async def scheduled_sweep() -> dict:
    """Alle 15 Minuten die Aktiven; einmal am Tag alle."""
    db = get_db()
    state = await db.settings.find_one({"id": STATE_ID}, {"_id": 0}) or {}
    last_full = state.get("last_full_sweep_at")
    needs_full = not last_full or last_full < (now_utc() - timedelta(hours=24)).isoformat()
    return await sweep(everyone=needs_full)


async def queue_state() -> dict:
    db = get_db()
    state = await db.settings.find_one({"id": STATE_ID}, {"_id": 0, "id": 0}) or {}
    state["waiting"] = await db.achievement_eval_queue.count_documents({})
    state["unannounced"] = await db.achievement_outbox.count_documents({})
    return state


# ---------------------------------------------------------------- Melden

async def note_award(user_id: str, tier: dict, group: dict) -> None:
    """Eine Vergabe für die gebündelte Meldung vormerken. Negative Gruppen werden nie gemeldet."""
    await note_awards([user_id], tier, group)


async def note_awards(user_ids: list[str], tier: dict, group: dict) -> None:
    """Dieselbe Vergabe für viele vormerken (Massenvergabe) - in einem Schreibzug."""
    if group.get("is_negative") or not user_ids:
        return
    stamp = now_utc().isoformat()
    db = get_db()
    # Postfach, Push und Discord-Gratulation nennen den Erfolg in der Form der Person („Schneekönigin“).
    from services import achievement_names as names
    forms = await names.forms_for(db, user_ids)
    await db.achievement_outbox.insert_many([{
        "id": new_id(), "user_id": user_id, "tier_code": tier.get("code"), "tier_name": names.name_for(tier, forms.get(user_id, names.DEFAULT)),
        "tier_description": tier.get("description") or "", "points": int(tier.get("points") or 0),
        "level": int(tier.get("level") or 1), "material": tier.get("material"), "group_name": names.name_for(group, forms.get(user_id, names.DEFAULT)),
        # Für das Abzeichen im Postfach (#622): Motiv und Symbol der Stufe.
        "art": tier.get("art"), "icon": tier.get("icon") or group.get("icon"), "rank": int(tier.get("rank") or 0),
        # Szene bzw. Wappen (#2741) über die neutrale Kennung - das Postfach gehört der Person selbst.
        **({"scene_id": group["scene_id"]} if group.get("scene_id") else {}),
        "group_public": bool(group.get("public", True)), "created_at": stamp,
    } for user_id in user_ids])


async def flush_awards() -> dict:
    """Je Person eine Meldung, sobald ihre älteste Vergabe eine Minute alt ist."""
    db = get_db()
    cutoff = (now_utc() - timedelta(seconds=BUNDLE_WINDOW_SECONDS)).isoformat()
    ripe_users = {row["user_id"] async for row in db.achievement_outbox.find({"created_at": {"$lte": cutoff}}, {"_id": 0, "user_id": 1})}
    notified = 0
    for user_id in ripe_users:
        rows = await db.achievement_outbox.find({"user_id": user_id}, {"_id": 0}).sort("created_at", 1).to_list(200)
        if not rows:
            continue
        await db.achievement_outbox.delete_many({"id": {"$in": [row["id"] for row in rows]}})
        try:
            # Seit #566 erfährt nur die Person davon (In-App, Push, mit #568 als Gratulation vom Bot) - kein Kanal mehr.
            if await _notify_user(user_id, rows):
                notified += 1
        except Exception:  # noqa: BLE001 - eine Meldung darf die nächste nicht aufhalten
            logger.warning("[achievements] notification failed", exc_info=True)
    return {"users": len(ripe_users), "notified": notified}


def _points(rows: list[dict]) -> int:
    return sum(int(row.get("points") or 0) for row in rows)


def top_award(rows: list[dict]) -> dict:
    """Das Wertvollste eines Pakets: höchstes Material (Reihenfolge der Leiter), dann die meisten Punkte."""
    order = list(__import__("achievement_catalog").MATERIALS)
    return max(rows, key=lambda row: (order.index(row["material"]) if row.get("material") in order else -1, int(row.get("level") or 0), int(row.get("points") or 0)))


def material_name(material: str | None) -> str:
    return str((__import__("achievement_catalog").MATERIALS.get(material or "") or {}).get("name") or "")


async def _share_card(user_id: str, top: dict) -> dict:
    """Die Teilen-Karte, die die Gratulation als Bild zeigt (#622, seit #2743 mit der echten Medaille für jedes Material):
    ``share_award_id``, wenn die Vergabe öffentlich geteilt werden darf (Discord holt das Bild über die Adresse). Ein
    geheimer Erfolg hat keine öffentliche Karte - die gefundene Person bekommt ihre als Anhang der Direktnachricht
    (``share_secret_award_id``), nie unter einer Adresse für alle."""
    from services.achievement_share import share_payload

    db = get_db()
    award = await db.user_achievements.find_one({"user_id": user_id, "tier_code": top.get("tier_code")}, {"_id": 0, "id": 1})
    if not award or not award.get("id"):
        return {}
    if await share_payload(db, award["id"]):
        return {"share_award_id": award["id"]}
    # Bewusst vorsichtig: Wer ein privates Profil hat, bekommt auch die eigene Geheim-Karte nicht (share_payload prüft
    # das Profil wie beim Teilen) - die Gratulation kommt dann ohne Bild.
    if top.get("material") == "hidden" and await share_payload(db, award["id"], {"id": user_id}):
        return {"share_secret_award_id": award["id"]}
    return {}


async def _notify_user(user_id: str, rows: list[dict]) -> bool:
    from services.user_notifications import create_user_notification

    # Ein Paket ist eine Meldung (#622): Postfach, höchstens eine Push, eine DM - mit dem Wertvollsten vorne.
    top = top_award(rows)
    top_label = f"{material_name(top.get('material'))}: {top.get('tier_name')}" if material_name(top.get("material")) else str(top.get("tier_name"))
    if len(rows) == 1:
        title, body = "Erfolg freigeschaltet", f"{top_label} · +{rows[0].get('points', 0)} Punkte"
    else:
        title, body = f"{len(rows)} neue Erfolge", f"darunter {top_label} · +{_points(rows)} Punkte"
    # Was die Gratulation per Discord (#568) braucht: Namen, Gruppe, Punkte und Stufe je Erfolg.
    awards = [{"name": row.get("tier_name"), "group": row.get("group_name"), "points": int(row.get("points") or 0), "level": int(row.get("level") or 1), "material": row.get("material")} for row in rows[:10]]
    meta = {"tier_codes": [row.get("tier_code") for row in rows], "dedupe_key": f"achievement:{rows[0].get('id')}",
            "awards": awards, "points": _points(rows), "level": max(int(row.get("level") or 1) for row in rows),
            "top": {"name": top.get("tier_name"), "material": top.get("material"), "level": int(top.get("level") or 1),
                    "rank": int(top.get("rank") or 0), "art": top.get("art"), "icon": top.get("icon")}}
    meta.update(await _share_card(user_id, top))
    created = await create_user_notification(user_id, title, body, url="/profile?tab=achievements", kind="achievement", meta=meta)
    return created is not None
