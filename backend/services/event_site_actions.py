"""Absagen und Festlegen an Standorten mit Plänen (#2636) - die Schritte der Leitung samt Nachricht.

Ein Aufruf, fünf Aktionen: ``cancel_plan`` (Plan absagen, mit Grund), ``reopen_plan`` (Absage zurücknehmen),
``choose_plan`` (Plan festlegen - überstimmt die Abstimmung und beendet sie), ``cancel_site`` (Standort absagen, mit
Grund) und ``reopen_site`` (findet doch statt). Mit ``dry_run`` kommt nur die Vorschau: was sich an Zeit und Ort
ändert, wer eine Nachricht bekommt, wie viele nur zu diesem Standort kommen, und der vorgeschlagene Text, den die Leitung
anpassen kann.

**Nachricht**: Fällt ein Standort weg oder ändert sich die Zeit (auch der Einlass), bekommen die Angemeldeten (samt
Warteliste) immer eine Nachricht (Entscheidung 30.11.2026) - mit dem Text der Leitung oder dem vorgeschlagenen. Sonst
fragt die Maske „Angemeldete informieren?“. Bei den Plänen eines Standorts nur, wer dorthin kommt. Wer nur zu einem
wegfallenden Standort kommen wollte, bekommt einen eigenen Satz dazu (seine Auswahl bleibt, wie sie ist). Wer für einen
abgesagten Plan gestimmt hat, bekommt eine eigene Nachricht „bitte neu abstimmen“; der Plan fällt aus seiner Stimme
(bei mehreren Antworten bleibt der Rest), gewertet wird nur unter den übrigen Plänen.

**Mindestanzahl (#2614)**: Rückt der Beginn so weit vor, dass die Frist der Mindestzahl nicht mehr mindestens eine
Stunde davor liegt, zeigt die Vorschau es und der Schritt wird abgelehnt (409), bis die Frist angepasst ist.

**Gleichzeitig**: Hat der Standort eine Abstimmung über seine Pläne, läuft der Schritt unter ihrer Sperre - wie das
Abstimmen. Eine Stimme für den Plan, der gerade abgesagt wird, kommt also entweder vorher (und fällt mit Nachricht weg)
oder danach (und wird abgelehnt). Eine abgelaufene Abstimmung friert vorher ein (#2627). Das Event schreibt der Schritt
bedingt auf ``site_round``; schreibt ein anderer Standort gleichzeitig, versucht er es mit dem neuen Stand noch einmal
(mit ``expected_round`` aus der Vorschau gibt es stattdessen 409). Protokoll ``event.site``.

**Nachricht nach einer Abstimmung**: ``event_sites.decide_from_poll`` legt sie in ``site_notices`` ab; ``deliver_notices``
schickt sie (je Person genau einmal, Schlüssel ``event-site:{id}:{runde}``) - nach dem Beenden, beim ersten Lesen und im
Zeitjob des Einfrierens.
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
PLAN_ACTIONS = ("cancel_plan", "reopen_plan", "choose_plan")
QUIET_STATUSES = ("draft", "archived", "cancelled", "completed")
AFFECTED = ("registered", "checked_in", "waitlist")
STALE = "Inzwischen hat jemand an den Standorten etwas geändert – bitte neu laden."
BUSY = "Gerade wird abgestimmt – bitte gleich noch einmal versuchen."
ATTEMPTS = 3
ONLY_HERE = ("Der Teil, zu dem du kommen wolltest, fällt aus. Kommst du trotzdem zu {rest}? Sonst melde dich bitte auf der "
             "Event-Seite ab.")


def _moment(value):
    return event_sites._moment(value)


def _where(event: dict) -> str:
    return ", ".join(part for part in (event.get("location"), address_line(event)) if part)


def _changes(before: dict, after: dict) -> dict:
    """Was die Angemeldeten wissen müssen: neue Zeit (Beginn, Ende, Einlass), neuer Ort."""
    time_changed = any(_moment(before.get(field)) != _moment(after.get(field)) for field in ("start_date", "end_date", "door_time"))
    place_changed = _where(before) != _where(after)
    return {"time_changed": time_changed, "place_changed": place_changed,
            "start_before": before.get("start_date"), "start_after": after.get("start_date"),
            "end_before": before.get("end_date"), "end_after": after.get("end_date"),
            "door_before": before.get("door_time"), "door_after": after.get("door_time"),
            "where_before": _where(before), "where_after": _where(after)}


def _start_sentence(after: dict) -> str:
    when = format_moment(after.get("start_date"))
    where = _where(after)
    if when and where:
        return f"Wir starten am {when} – {where}."
    return f"Wir starten am {when}." if when else ""


def _plan_words(after: dict, location_key: str, plan_key: str | None) -> str:
    place = event_sites.find_place(after, location_key) or {}
    for index, plan in enumerate(event_sites.plans_of(place)):
        if plan["key"] == plan_key:
            name = plan.get("name") or address_line(plan)
            return event_sites.plan_label(index) + (f" ({name})" if name else "")
    return ""


def default_message(action: str, info: dict, before: dict, after: dict, reason: str | None, location_key: str = "") -> str:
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
    if info.get("decided_by_poll") and action != "choose_plan":
        text += f" Nach der Abstimmung gilt jetzt {_plan_words(after, location_key, info['decided_by_poll'])}."
    elif info.get("undecided") and not info.get("dropped"):
        text += " Welcher Plan gilt, steht noch nicht fest – wir melden uns."
    return " ".join(part for part in (text, tail) if part)


def _title(action: str, info: dict) -> str:
    if info.get("dropped"):
        return f"{info['site']} fällt aus"
    if info.get("reopened"):
        return f"{info['site']} findet statt"
    if action == "choose_plan":
        return f"{info['site']}: {info.get('plan_label')} gilt"
    return f"{info['site']}: neuer Stand"


def _hint(info: dict, poll: dict | None) -> str:
    """Was die Vorschau zusätzlich sagt, wenn danach kein Plan feststeht."""
    if info.get("undecided") and poll and (poll.get("closed_at") or poll.get("final_result")):
        return f"Die Abstimmung über „{info['site']}“ ist beendet – bitte danach einen Plan festlegen."
    if info.get("undecided"):
        return f"Danach ist bei „{info['site']}“ noch kein Plan festgelegt."
    return ""


async def _site_poll(db, event_id: str, location_key: str) -> dict | None:
    return await db.event_polls.find_one({"event_id": event_id, "location_key": location_key}, {"_id": 0})


async def _voters_for(db, poll: dict | None, plan_key: str) -> list[dict]:
    """Die Stimmen, die einen Plan enthalten - wer sie abgegeben hat (Konto)."""
    if not poll or not plan_key:
        return []
    return await db.event_poll_votes.find({"poll_id": poll["id"], "choices": plan_key},
                                          {"_id": 0, "id": 1, "user_id": 1, "voter_key": 1}).to_list(5000)


def _query(event: dict, location_key: str | None) -> dict:
    query = {"event_id": event["id"], "status": {"$in": list(AFFECTED)}}
    if location_key:
        query["skipped_locations"] = {"$ne": location_key}
    return query


async def _recipient_count(db, event: dict, location_key: str | None) -> int:
    return len({uid for uid in await db.event_registrations.distinct("user_id", _query(event, location_key)) if uid})


async def _only_here(db, before: dict, location_key: str) -> set[str]:
    """Wer nur zu diesem Standort kommen wollte (alle anderen stattfindenden abgewählt) - fällt er weg, kommt diese Person
    zu keinem Standort mehr."""
    others = [place["key"] for place in event_sites.stored_places(before)
              if place.get("key") != location_key and event_sites.is_active(place)]
    if not others:
        return set()
    rows = await db.event_registrations.find({**_query(before, None), "skipped_locations": {"$all": others}},
                                             {"_id": 0, "user_id": 1}).to_list(5000)
    return {row["user_id"] for row in rows if row.get("user_id")}


def _rest_names(after: dict, location_key: str) -> str:
    names = [event_sites.site_label(place, index) for index, place in enumerate(event_sites.stored_places(after))
             if place.get("key") != location_key and event_sites.is_active(place)]
    return " und ".join(names) if names else "den übrigen Teil"


def _plan_message(info: dict, reason: str | None) -> str:
    plan = " ".join(part for part in (info.get("plan_label"), f"({info['plan_name']})" if info.get("plan_name") else "") if part)
    because = f": {reason}" if reason else ""
    return (f"{info['site']}: {plan} wurde abgesagt{because}. Deine Stimme dafür zählt nicht mehr – bitte stimm auf der "
            "Event-Seite neu ab. Gewertet wird nur unter den übrigen Plänen.")


def minimum_problem(after: dict) -> str:
    """Mindestanzahl (#2614): Liegt die Frist noch mindestens eine Stunde vor dem neuen Beginn? Sonst der Satz dazu."""
    from services import event_minimum

    minimum = event_minimum.settings(after)
    if minimum is None:
        return ""
    start = _moment(after.get("start_date"))
    deadline = _moment(minimum.get("deadline"))
    if start and deadline and deadline > start - event_minimum.DEADLINE_GAP:
        return (f"Die Frist der Mindestanzahl ({format_moment(minimum['deadline'])}) läge dann nicht mindestens eine Stunde vor dem "
                f"neuen Beginn ({format_moment(after.get('start_date'))}). Bitte zuerst die Frist früher setzen.")
    return ""


async def _apply_to_poll(db, event: dict, poll: dict, action: str, plan_key: str | None, info: dict, now) -> list[dict]:
    """Unter der Sperre der Abstimmung: Antwort sperren oder freigeben, den abgesagten Plan aus den Stimmen nehmen (bei
    mehreren Antworten bleibt der Rest, leere Stimmen fallen weg), beim Wegfall des Standorts oder beim Festlegen
    beenden. Gibt die betroffenen Stimmen zurück."""
    removed: list[dict] = []
    fresh = await db.event_polls.find_one({"id": poll["id"]}, {"_id": 0}) or poll
    ended = has_ended(fresh, now)
    stamp = now.isoformat()
    options = [dict(option) for option in fresh.get("options") or []]
    if action == "cancel_plan":
        for option in options:
            if option.get("code") == plan_key:
                option["cancelled"] = True
        if not ended and not info.get("dropped"):
            removed = await _voters_for(db, fresh, plan_key)
            if removed:
                await db.event_poll_votes.update_many({"poll_id": fresh["id"], "choices": plan_key},
                                                      {"$pull": {"choices": plan_key}, "$set": {"updated_at": stamp}})
                await db.event_poll_votes.delete_many({"poll_id": fresh["id"], "choices": {"$size": 0}})
    elif action == "reopen_plan":
        for option in options:
            if option.get("code") == plan_key:
                option.pop("cancelled", None)
    await db.event_polls.update_one({"id": fresh["id"]}, {"$set": {"options": options, "updated_at": stamp}})
    if (info.get("dropped") or action == "choose_plan") and not ended:
        # Festgelegt oder weggefallen: abgestimmt wird über diesen Standort nicht mehr. Das Ergebnis friert mit dem Stand ein.
        await db.event_polls.update_one({"id": fresh["id"], "closed_at": None}, {"$set": {"closed_at": stamp}})
        await _freeze_locked(db, event, {**fresh, "options": options, "closed_at": stamp}, now)
    return removed


async def _send(db, after: dict, *, title: str, message: str, dedupe: str, starts_at, urgent: bool, location_key: str | None,
                only_here: set[str], extra: str) -> dict:
    """Die Nachricht an die Angemeldeten - wer nur zu einem wegfallenden Standort kommen wollte, mit eigenem Satz."""
    from services.event_changes import _inform, _recipients

    rows = await db.event_registrations.find(_query(after, location_key), {"_id": 0, "user_id": 1}).to_list(5000)
    users = await _recipients(db, [row.get("user_id") for row in rows])
    plain = [user for user in users if user["id"] not in only_here]
    special = [user for user in users if user["id"] in only_here]
    first = await _inform(db, after, plain, title=title, message=message, dedupe=dedupe, starts_at=starts_at, urgent=urgent)
    second = {"notified": 0, "mails": 0}
    if special:
        second = await _inform(db, after, special, title=title, message=f"{message} {extra}".strip(), dedupe=dedupe,
                               starts_at=starts_at, urgent=urgent)
    return {"recipients": len(users), "notified": first["notified"] + second["notified"], "mails": first["mails"] + second["mails"],
            "only_here": len(special)}


async def run(db, event: dict, body: dict, me: dict) -> dict:
    action = str(body.get("action") or "")
    if action not in ACTIONS:
        raise event_sites.SiteError(400, "Unbekannte Aktion.")
    location_key = str(body.get("location_key") or "")
    plan_key = body.get("plan_key")
    reason = event_sites._text(body.get("reason"), event_sites.REASON_MAX) or None
    poll = await _site_poll(db, event["id"], location_key)
    places, info = event_sites.apply_action(event, action, location_key, plan_key, reason, poll=poll)
    after_preview = {**event, "locations": places, **event_sites.derived_updates({**event, "locations": places})}
    changes = _changes(event, after_preview)
    quiet = event.get("status") in QUIET_STATUSES
    only_site = location_key if action in PLAN_ACTIONS and not info["dropped"] and not info["reopened"] else None
    recipients = 0 if quiet else await _recipient_count(db, event, only_site)
    only_here = await _only_here(db, event, location_key) if info["dropped"] and not quiet else set()
    must_notify = bool(recipients) and (info["dropped"] or info["reopened"] or changes["time_changed"])
    votes = await _voters_for(db, poll, plan_key) if action == "cancel_plan" and poll and not has_ended(poll, now_utc()) else []
    problem = minimum_problem(after_preview) if changes["time_changed"] else ""
    if body.get("dry_run"):
        return {"preview": True, "message": default_message(action, info, event, after_preview, reason, location_key),
                "must_notify": must_notify, "can_notify": bool(recipients), "recipients": recipients, "only_here": len(only_here),
                "voters": len({row.get("user_id") for row in votes if row.get("user_id")}), "changes": changes,
                "site": info["site"], "dropped": info["dropped"], "reopened": info["reopened"], "hint": _hint(info, poll),
                "minimum_problem": problem, "round": int(event.get("site_round") or 0)}
    if problem:
        raise event_sites.SiteError(409, problem)
    expected = body.get("expected_round")
    own_text = event_sites._text(body.get("message"), event_sites.MESSAGE_MAX)
    now = now_utc()
    removed: list[dict] = []
    after = before = None
    for _attempt in range(ATTEMPTS):
        try:
            lock = _lock(db, poll["id"]) if poll else contextlib.nullcontext()
            async with lock:
                if poll:
                    # Abgelaufen, aber noch nicht eingefroren (#2627): erst mit dem bisherigen Stand festschreiben. Entscheidet
                    # die Abstimmung dabei den Plan, steht das danach im Event - darum erst danach lesen.
                    await _freeze_locked(db, event, poll, now)
                    poll = await db.event_polls.find_one({"id": poll["id"]}, {"_id": 0}) or poll
                before = await db.events.find_one({"id": event["id"]}, {"_id": 0}) or event
                # Der Stand der Vorschau - verglichen mit dem, was jetzt gilt, unter der Sperre (Review #2636).
                if expected is not None and int(expected or 0) != int(before.get("site_round") or 0):
                    raise event_sites.SiteError(409, STALE)
                places, info = event_sites.apply_action(before, action, location_key, plan_key, reason, now.isoformat(), poll=poll)
                candidate = {**before, "locations": places, **event_sites.derived_updates({**before, "locations": places})}
                problem = minimum_problem(candidate) if _changes(before, candidate)["time_changed"] else ""
                if problem:
                    raise event_sites.SiteError(409, problem)
                after = await event_sites.write_places(db, before, places)
                if after is not None and poll:
                    removed = await _apply_to_poll(db, after, poll, action, plan_key, info, now)
        except MutationLockBusy as exc:
            raise event_sites.SiteError(409, BUSY) from exc
        if after is not None or expected is not None:
            break
    if after is None:
        raise event_sites.SiteError(409, STALE)
    # Was eine Abstimmung zu diesem Standort noch an Nachricht hinterlassen hat, ist mit diesem Schritt überholt - die Leitung
    # informiert selbst (Review #2636).
    await db.events.update_one({"id": event["id"]}, {"$pull": {"site_notices": {"location_key": location_key}}})
    changes = _changes(before, after)
    only_site = location_key if action in PLAN_ACTIONS and not info["dropped"] and not info["reopened"] else None
    recipients = 0 if quiet else await _recipient_count(db, after, only_site)
    must_notify = bool(recipients) and (info["dropped"] or info["reopened"] or changes["time_changed"])
    notify = must_notify or (bool(body.get("notify")) and bool(recipients))
    message = own_text or default_message(action, info, before, after, reason, location_key)
    # Die Runde dieses Schritts (gelesene + 1) - nicht neu gelesen, sonst teilten sich zwei Schritte einen Schlüssel.
    round_no = int(after.get("site_round") or 1)
    notice = None
    if notify and not quiet:
        from services.event_changes import change_starts_at

        here = await _only_here(db, before, location_key) if info["dropped"] else set()
        notice = await _send(db, after, title=_title(action, info), message=message, dedupe=f"event-site:{event['id']}:{round_no}",
                             starts_at=change_starts_at(before, after, now), urgent=bool(info["dropped"] or changes["time_changed"]),
                             location_key=only_site, only_here=here, extra=ONLY_HERE.format(rest=_rest_names(after, location_key)))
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
                 "decided_by_poll": info.get("decided_by_poll"),
                 "notified": (notice or {}).get("notified", 0), "time_changed": changes["time_changed"]},
    })
    from services.change_events import reset_scope_cache

    reset_scope_cache()
    logger.info("Event %s: %s an %s (%s)", log_safe(event["id"]), log_safe(action), log_safe(location_key), log_safe(plan_key or "-"))
    return {"changed": True, "event": after, "notice": notice, "revote": revote, "votes_removed": len(removed),
            "dropped": info["dropped"], "reopened": info["reopened"], "decided_by_poll": info.get("decided_by_poll"),
            "changes": changes}


# ---------------------------------------------------------------- Nachricht nach einer Abstimmung

NOTICE_LEASE_SECONDS = 300


def _notice_still_true(event: dict, item: dict) -> bool:
    """Gilt die Nachricht noch? Der Standort findet statt und der abgestimmte Plan ist noch der festgelegte - sonst hat die
    Leitung inzwischen etwas geändert (und selbst informiert), und die Nachricht wäre veraltet."""
    place = event_sites.find_place(event, item.get("location_key") or "")
    if not place or not event_sites.is_active(place):
        return False
    return not item.get("plan_key") or place.get("chosen_plan") == item.get("plan_key")


async def _claim(db, event_id: str, round_no, now) -> dict | None:
    """Die Nachricht atomar für diesen Lauf beanspruchen (``sending_at`` als Frist): Nur wer sie bekommt, schickt sie -
    gleichzeitige Läufe (Beenden, Lesen, Zeitjob) gehen leer aus. Bleibt ein Lauf hängen, darf nach der Frist ein anderer."""
    from datetime import timedelta

    cutoff = (now - timedelta(seconds=NOTICE_LEASE_SECONDS)).isoformat()
    return await db.events.find_one_and_update(
        {"id": event_id, "site_notices": {"$elemMatch": {"round": round_no,
                                                         "$or": [{"sending_at": None}, {"sending_at": {"$lt": cutoff}}]}}},
        {"$set": {"site_notices.$.sending_at": now.isoformat()}},
        projection={"_id": 0},
    )


async def deliver_notices(db, event_id: str) -> int:
    """Die Nachrichten, die eine entschiedene Abstimmung hinterlassen hat (``site_notices``), an die Teilnehmer des
    Standorts schicken - je Person genau einmal (Schlüssel ``event-site:{id}:{runde}``, eindeutig), danach aus der Liste
    nehmen. Vorher beansprucht (nur ein Lauf sendet) und geprüft, ob sie noch gilt; eine veraltete fällt weg."""
    from services.event_changes import inform_registrants

    event = await db.events.find_one({"id": event_id}, {"_id": 0}) or {}
    sent = 0
    for item in list(event.get("site_notices") or []):
        claimed = await _claim(db, event_id, item.get("round"), now_utc())
        if not claimed:
            continue
        if claimed.get("status") not in QUIET_STATUSES and _notice_still_true(claimed, item):
            result = await inform_registrants(
                db, claimed, title=item.get("title") or "Abgestimmt", message=item.get("message") or "",
                dedupe=f"event-site:{event_id}:{item.get('round')}", starts_at=item.get("starts_at") or claimed.get("start_date"),
                urgent=True, location_key=item.get("location_key"), unique=True,
            )
            sent += int(result.get("notified") or 0)
        await db.events.update_one({"id": event_id}, {"$pull": {"site_notices": {"round": item.get("round")}}})
    return sent


async def deliver_pending(db) -> int:
    """Für den Zeitjob: alle Events mit offener Nachricht nach einer Abstimmung."""
    total = 0
    for row in await db.events.find({"site_notices.0": {"$exists": True}}, {"_id": 0, "id": 1}).to_list(200):
        try:
            total += await deliver_notices(db, row["id"])
        except Exception:
            logger.warning("Event %s: Nachricht nach der Abstimmung nicht verschickt", log_safe(row.get("id")), exc_info=True)
    return total
