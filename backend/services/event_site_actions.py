"""Absagen und Festlegen an Standorten mit Plänen (#2636) - die Schritte der Leitung samt Nachricht.

Ein Aufruf, fünf Aktionen: ``cancel_plan`` (Plan absagen, mit Grund), ``reopen_plan`` (Absage zurücknehmen),
``choose_plan`` (Plan festlegen - überstimmt die Abstimmung und beendet sie), ``cancel_site`` (Standort absagen, mit
Grund) und ``reopen_site`` (findet doch statt). Mit ``dry_run`` kommt nur die Vorschau: was sich an Zeit und Ort
ändert, wer eine Nachricht bekommt und der vorgeschlagene Text, den die Leitung anpassen kann.

**Nachricht**: Fällt ein Standort weg oder ändert sich die Zeit, bekommen die Angemeldeten (samt Warteliste) immer eine
Nachricht (Entscheidung 30.11.2026) - mit dem Text der Leitung oder dem vorgeschlagenen. Sonst fragt die Maske
„Angemeldete informieren?“. Beim Festlegen nur, wer zu diesem Standort kommt. Wer für einen abgesagten Plan gestimmt hat,
bekommt eine eigene Nachricht „bitte neu abstimmen“; seine Stimme fällt weg, gewertet wird nur unter den übrigen Plänen.

**Gleichzeitig**: Hat der Standort eine Abstimmung über seine Pläne, läuft der Schritt unter ihrer Sperre - wie das
Abstimmen. Eine Stimme für den Plan, der gerade abgesagt wird, kommt also entweder vorher (und fällt mit Nachricht weg)
oder danach (und wird abgelehnt). Eine abgelaufene Abstimmung friert vorher ein (#2627). Das Event selbst schreibt der
Schritt bedingt auf ``site_round``: Zwei Leitungen gleichzeitig - die zweite bekommt 409 statt still zu überschreiben.
Protokoll ``event.site``.
"""
from __future__ import annotations

import contextlib
import logging

from models import new_id, now_utc
from services import event_sites
from services.date_text import format_moment
from services.event_locations import address_line
from services.event_poll_freeze import _freeze_locked, _lock, has_ended
from services.log_safe import log_safe
from services.mutation_lock import MutationLockBusy

logger = logging.getLogger("tls.events.sites")

ACTIONS = ("cancel_plan", "reopen_plan", "choose_plan", "cancel_site", "reopen_site")
QUIET_STATUSES = ("draft", "archived", "cancelled", "completed")
STALE = "Inzwischen hat jemand an den Standorten etwas geändert – bitte neu laden."
BUSY = "Gerade wird abgestimmt – bitte gleich noch einmal versuchen."


def _moment(value):
    return event_sites._moment(value)


def _where(event: dict) -> str:
    return ", ".join(part for part in (event.get("location"), address_line(event)) if part)


def _changes(before: dict, after: dict) -> dict:
    """Was die Angemeldeten wissen müssen: neue Zeit, neuer Ort."""
    time_changed = any(_moment(before.get(field)) != _moment(after.get(field)) for field in ("start_date", "end_date"))
    place_changed = _where(before) != _where(after)
    return {"time_changed": time_changed, "place_changed": place_changed,
            "start_before": before.get("start_date"), "start_after": after.get("start_date"),
            "end_before": before.get("end_date"), "end_after": after.get("end_date"),
            "where_before": _where(before), "where_after": _where(after)}


def _start_sentence(after: dict) -> str:
    when = format_moment(after.get("start_date"))
    where = _where(after)
    if when and where:
        return f"Wir starten am {when} – {where}."
    return f"Wir starten am {when}." if when else ""


def default_message(action: str, info: dict, before: dict, after: dict, reason: str | None) -> str:
    """Der vorgeschlagene Text - die Leitung sieht ihn vorher und kann ihn ändern."""
    site = info["site"]
    plan = " ".join(part for part in (info.get("plan_label"), f"({info['plan_name']})" if info.get("plan_name") else "") if part)
    changes = _changes(before, after)
    tail = _start_sentence(after) if changes["time_changed"] or changes["place_changed"] or info.get("dropped") else ""
    reason_text = f": {reason}" if reason else ""
    if info.get("dropped"):
        text = f"{site} fällt aus{reason_text}."
    elif action == "cancel_plan":
        text = f"{site}: {plan} fällt aus{reason_text}."
    elif action == "reopen_plan":
        text = f"{site}: {plan} ist wieder möglich."
    elif action == "choose_plan":
        text = f"{site}: {plan} gilt."
        if not tail:
            tail = _start_sentence(after)
    elif info.get("reopened"):
        text = f"{site} findet doch statt."
    else:
        text = f"{site} hat sich geändert."
    return " ".join(part for part in (text, tail) if part)


def _title(action: str, info: dict) -> str:
    if info.get("dropped"):
        return f"{info['site']} fällt aus"
    if info.get("reopened"):
        return f"{info['site']} findet statt"
    if action == "choose_plan":
        return f"{info['site']}: {info.get('plan_label')} gilt"
    return f"{info['site']}: neuer Stand"


async def _site_poll(db, event_id: str, location_key: str) -> dict | None:
    return await db.event_polls.find_one({"event_id": event_id, "location_key": location_key}, {"_id": 0})


async def _voters_for(db, poll: dict | None, plan_key: str) -> list[dict]:
    """Die Stimmen, die einen Plan enthalten - wer sie abgegeben hat (Konto)."""
    if not poll or not plan_key:
        return []
    return await db.event_poll_votes.find({"poll_id": poll["id"], "choices": plan_key},
                                          {"_id": 0, "id": 1, "user_id": 1, "voter_key": 1}).to_list(5000)


async def _recipient_count(db, event: dict, location_key: str | None) -> int:
    from services.event_changes import AFFECTED_STATUSES

    query = {"event_id": event["id"], "status": {"$in": list(AFFECTED_STATUSES)}}
    if location_key:
        query["skipped_locations"] = {"$ne": location_key}
    return len({uid for uid in await db.event_registrations.distinct("user_id", query) if uid})


def _plan_message(info: dict, reason: str | None) -> str:
    plan = " ".join(part for part in (info.get("plan_label"), f"({info['plan_name']})" if info.get("plan_name") else "") if part)
    because = f": {reason}" if reason else ""
    return (f"{info['site']}: {plan} wurde abgesagt{because}. Deine Stimme dafür zählt nicht mehr – bitte stimm auf der "
            "Event-Seite neu ab. Gewertet wird nur unter den übrigen Plänen.")


async def _apply_to_poll(db, event: dict, poll: dict, action: str, plan_key: str | None, info: dict, now) -> list[dict]:
    """Unter der Sperre der Abstimmung: Antwort sperren oder freigeben, Stimmen für den abgesagten Plan entfernen,
    beim Wegfall des Standorts oder beim Festlegen beenden. Gibt die entfernten Stimmen zurück."""
    removed: list[dict] = []
    fresh = await db.event_polls.find_one({"id": poll["id"]}, {"_id": 0}) or poll
    ended = has_ended(fresh, now)
    options = [dict(option) for option in fresh.get("options") or []]
    if action == "cancel_plan":
        for option in options:
            if option.get("code") == plan_key:
                option["cancelled"] = True
        if not ended and not info.get("dropped"):
            removed = await _voters_for(db, fresh, plan_key)
            if removed:
                await db.event_poll_votes.delete_many({"id": {"$in": [row["id"] for row in removed]}})
    elif action == "reopen_plan":
        for option in options:
            if option.get("code") == plan_key:
                option.pop("cancelled", None)
    stamp = now.isoformat()
    await db.event_polls.update_one({"id": fresh["id"]}, {"$set": {"options": options, "updated_at": stamp}})
    if (info.get("dropped") or action == "choose_plan") and not ended:
        # Festgelegt oder weggefallen: abgestimmt wird über diesen Standort nicht mehr. Das Ergebnis friert mit dem Stand ein.
        await db.event_polls.update_one({"id": fresh["id"], "closed_at": None}, {"$set": {"closed_at": stamp}})
        await _freeze_locked(db, event, {**fresh, "options": options, "closed_at": stamp}, now)
    return removed


async def run(db, event: dict, body: dict, me: dict) -> dict:
    action = str(body.get("action") or "")
    if action not in ACTIONS:
        raise event_sites.SiteError(400, "Unbekannte Aktion.")
    location_key = str(body.get("location_key") or "")
    plan_key = body.get("plan_key")
    reason = event_sites._text(body.get("reason"), event_sites.REASON_MAX) or None
    places, info = event_sites.apply_action(event, action, location_key, plan_key, reason)
    after_preview = {**event, "locations": places, **event_sites.derived_updates({**event, "locations": places})}
    changes = _changes(event, after_preview)
    quiet = event.get("status") in QUIET_STATUSES
    only_site = location_key if action == "choose_plan" else None
    recipients = 0 if quiet else await _recipient_count(db, event, only_site)
    must_notify = bool(recipients) and (info["dropped"] or info["reopened"] or changes["time_changed"])
    poll = await _site_poll(db, event["id"], location_key)
    votes = await _voters_for(db, poll, plan_key) if action == "cancel_plan" and poll and not has_ended(poll, now_utc()) else []
    suggested = default_message(action, info, event, after_preview, reason)
    if body.get("dry_run"):
        return {"preview": True, "message": suggested, "must_notify": must_notify, "can_notify": bool(recipients),
                "recipients": recipients, "voters": len({row.get("user_id") for row in votes if row.get("user_id")}),
                "changes": changes, "site": info["site"], "dropped": info["dropped"], "reopened": info["reopened"],
                "round": event.get("site_round") or 0}
    # Die Vorschau zeigte einen Stand (``expected_round``) - hat sich seither etwas geändert, erst neu laden.
    expected = body.get("expected_round")
    if expected is not None and int(expected or 0) != int(event.get("site_round") or 0):
        raise event_sites.SiteError(409, STALE)
    own_text = event_sites._text(body.get("message"), event_sites.MESSAGE_MAX)
    now = now_utc()
    removed: list[dict] = []
    try:
        lock = _lock(db, poll["id"]) if poll else contextlib.nullcontext()
        async with lock:
            if poll:
                # Abgelaufen, aber noch nicht eingefroren (#2627): erst mit dem bisherigen Stand festschreiben. Entscheidet
                # die Abstimmung dabei den Plan, steht das danach im Event - darum erst danach lesen.
                await _freeze_locked(db, event, poll, now)
            before = await db.events.find_one({"id": event["id"]}, {"_id": 0}) or event
            places, info = event_sites.apply_action(before, action, location_key, plan_key, reason, now.isoformat())
            after = await event_sites.write_places(db, before, places)
            if after is None:
                raise event_sites.SiteError(409, STALE)
            if poll:
                removed = await _apply_to_poll(db, after, poll, action, plan_key, info, now)
    except MutationLockBusy as exc:
        raise event_sites.SiteError(409, BUSY) from exc
    after = await db.events.find_one({"id": event["id"]}, {"_id": 0}) or after
    changes = _changes(before, after)
    must_notify = bool(recipients) and (info["dropped"] or info["reopened"] or changes["time_changed"])
    notify = must_notify or (bool(body.get("notify")) and bool(recipients))
    message = own_text or default_message(action, info, before, after, reason)
    round_no = int(after.get("site_round") or 1)
    notice = None
    if notify and not quiet:
        from services.event_changes import change_starts_at, inform_registrants

        notice = await inform_registrants(
            db, after, title=_title(action, info), message=message, dedupe=f"event-site:{event['id']}:{round_no}",
            starts_at=change_starts_at(before, after, now), urgent=bool(info["dropped"] or changes["time_changed"]),
            location_key=only_site,
        )
    revote = None
    if removed and not quiet:
        from services.event_changes import _inform, _recipients

        users = await _recipients(db, [row.get("user_id") for row in removed])
        revote = await _inform(db, after, users, title="Bitte neu abstimmen", message=_plan_message(info, reason),
                               dedupe=f"event-plan-revote:{poll['id']}:{plan_key}:{round_no}", urgent=False)
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "event.site", "actor_id": me["id"], "target_id": event["id"], "created_at": now.isoformat(),
        "data": {"action": action, "location_key": location_key, "plan_key": plan_key, "reason": reason, "round": round_no,
                 "dropped": info["dropped"], "reopened": info["reopened"], "votes_removed": len(removed),
                 "notified": (notice or {}).get("notified", 0), "time_changed": changes["time_changed"]},
    })
    from services.change_events import reset_scope_cache

    reset_scope_cache()
    logger.info("Event %s: %s an %s (%s)", log_safe(event["id"]), log_safe(action), log_safe(location_key), log_safe(plan_key or "-"))
    return {"changed": True, "event": after, "notice": notice, "revote": revote, "votes_removed": len(removed),
            "dropped": info["dropped"], "reopened": info["reopened"], "changes": changes}
