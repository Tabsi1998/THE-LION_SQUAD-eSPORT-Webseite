"""Absagen, Verschieben und Löschen eines Events (#2118) - was daraus für Angemeldete, Warteliste und Rechnungen folgt.

- **Absagen** (Status wechselt auf ``cancelled``): jede aktive Anmeldung und die Warteliste gelten als storniert
  (``cancelled_with_event``), offene Rechnungsaufträge werden storniert, ein schon angelegter Beleg wird zum Prüffall
  (``billing_orders.cancel_orders_for``). Alle Betroffenen bekommen eine Benachrichtigung (Postfach, Push, Discord nach
  Einstellung) und die Mail „Event abgesagt“ (``event_cancelled``, #2119), wenn sie Mails zu Turnier-Updates
  zulassen. Mit Grund (``cancel_reason``, #2614) steht er in beiden; bei einem Event mit Mindestzahl ist er Pflicht
  (services/event_minimum). Protokoll ``event.cancel``.
- **Verschieben**: neuer Termin oder Ort. Ob die Angemeldeten es erfahren, entscheidet die Verwaltung beim Speichern
  (``notify_registrants``); dieselben Wege, Protokoll ``event.change_notice``.
- **Löschen**: nur, wenn nichts mehr daran hängt - keine aktive Anmeldung (sonst zuerst absagen), kein Beleg (dann
  archivieren) und kein verknüpftes Turnier mit Anmeldungen (wie beim Lösen im Programm). Protokoll ``event.delete``.
"""
from __future__ import annotations

import logging

from models import new_id, now_utc
from services import billing_orders, event_rewards
from services.event_lead import MESSAGE_CATEGORY, MESSAGE_KIND, MESSAGE_TEMPLATE
from services.event_registration import SEAT_WAIT_SECONDS, seat_resource
from services.log_safe import log_safe
from services.mutation_lock import MutationLockBusy, mutation_lock

logger = logging.getLogger("tls.events.changes")

# Wer betroffen ist: angemeldet, eingecheckt oder auf der Warteliste.
AFFECTED_STATUSES = ("registered", "checked_in", "waitlist")
# Was als „Termin oder Ort geändert“ gilt.
SCHEDULE_FIELDS = ("start_date", "end_date", "days")
PLACE_FIELDS = ("location", "address", "postal_code", "city", "locations", "is_online")
# Aktive Turnier-Anmeldungen - dieselbe Liste wie beim Lösen eines Turniers aus dem Programm.
ACTIVE_TOURNAMENT_REGISTRATIONS = ("pending", "approved", "checked_in", "waitlist")


def _path(event: dict) -> str:
    return f"/events/{event.get('slug') or event['id']}"


async def active_registration_counts(db, event_ids: list[str]) -> dict[str, int]:
    """Bestehende Anmeldungen samt Warteliste je Event - unabhängig davon, ob die Anmeldung gerade an ist."""
    if not event_ids:
        return {}
    rows = await db.event_registrations.aggregate([
        {"$match": {"event_id": {"$in": event_ids}, "status": {"$in": list(AFFECTED_STATUSES)}}},
        {"$group": {"_id": "$event_id", "n": {"$sum": 1}}},
    ]).to_list(len(event_ids))
    return {row["_id"]: int(row["n"]) for row in rows}


async def _cancel_orders(db, registration_id: str, reason: str) -> int:
    """Offene, zurückgehaltene und fehlgeschlagene Aufträge zu (``failed`` dazu, sonst erzeugte „Erneut versuchen“
    später eine Rechnung zum abgesagten Event); ein gestellter Beleg wird Prüffall (``cancel_orders_for``)."""
    count = await billing_orders.cancel_orders_for(db, kind="event", registration_id=registration_id, reason=reason)
    failed = await db.billing_orders.update_many(
        {"kind": "event", "registration_id": registration_id, "status": "failed"},
        {"$set": {"status": "cancelled", "cancel_reason": reason, "updated_at": now_utc().isoformat()}},
    )
    return count + int(failed.modified_count)


async def _affected_registrations(db, event_id: str) -> list[dict]:
    return await db.event_registrations.find(
        {"event_id": event_id, "status": {"$in": list(AFFECTED_STATUSES)}},
        {"_id": 0, "id": 1, "user_id": 1, "status": 1, "price_snapshot": 1, "walk_in": 1},
    ).to_list(5000)


async def _recipients(db, user_ids: list[str]) -> list[dict]:
    """Je Person einmal - ohne gesperrte, deaktivierte und gelöschte Konten (wie „Nachricht an alle“)."""
    ids = sorted({uid for uid in user_ids if uid})
    if not ids:
        return []
    users = await db.users.find(
        {"id": {"$in": ids}, "is_active": {"$ne": False}, "is_banned": {"$ne": True}, "anonymized_at": None},
        {"_id": 0, "id": 1, "email": 1, "display_name": 1, "username": 1, "notification_preferences": 1,
         "newsletter_consent": 1},
    ).to_list(len(ids))
    return sorted(users, key=lambda user: user["id"])


def change_starts_at(before: dict, after: dict, now) -> str | None:
    """Bei einer Terminänderung zählt für die Ruhezeit der frühere Termin (alt oder neu), solange er noch bevorsteht."""
    # Ohne Zone gilt Wiener Zeit - die eine Regel aus date_text.as_utc (#1568), wie bei der Ruhezeit.
    from services.date_text import as_utc

    upcoming = [(moment, value) for value in (before.get("start_date"), after.get("start_date"))
                if value and (moment := as_utc(value)) and moment >= now]
    return min(upcoming)[1] if upcoming else after.get("start_date")


async def _inform(db, event: dict, users: list[dict], *, title: str, message: str, dedupe: str,
                  template: str = MESSAGE_TEMPLATE, starts_at: str | None = None, urgent: bool = True,
                  extra: dict | None = None, unique: bool = False) -> dict:
    """Benachrichtigung und Mail über die vorhandenen Wege; ein Fehler bei einer Person hält die anderen nicht auf.
    Die Absage hat ihre eigene Mail ``event_cancelled`` (#2119), die Terminänderung bleibt bei ``event_message``. Ohne ``urgent``
    (neue Abstimmung, #2612) ist es eine normale Info: Ruhezeit und Sammel-Mail gelten."""
    from services.notification_preferences import send_user_template
    from services.user_notifications import build_public_url, create_user_notification

    name = event.get("name") or "Event"
    path = _path(event)
    url = await build_public_url(path)
    notified = mails = 0
    for user in users:
        try:
            doc = await create_user_notification(
                user["id"], f"{name}: {title}", message, path, kind=MESSAGE_KIND,
                # Absage und neuer Termin sind zeitkritisch (Fabian 26.11., A/E): nie gesammelt; der Push wartet in der Ruhezeit,
                # außer das Event beginnt bis 2 Stunden nach dem Ende der Ruhezeit (services/quiet_hours.py).
                # ``unique`` (#2636): der Teilindex ``user_unique_dedupe`` hält auch gleichzeitige Läufe bei einer Nachricht.
                meta={"category": MESSAGE_CATEGORY, "event_id": event["id"], "dedupe_key": f"{dedupe}:{user['id']}",
                      **({"unique_dedupe": True} if unique else {}),
                      **({"timely": True, "starts_at": starts_at or event.get("start_date"), "importance": "important"}
                         if urgent else {"importance": "normal"})},
            )
            notified += 1 if doc else 0
        except Exception:
            logger.warning("Event %s: Benachrichtigung %s nicht angelegt", log_safe(event["id"]), log_safe(user["id"]),
                           exc_info=True)
        try:
            values = {"display_name": user.get("display_name") or user.get("username") or "", "event_name": name, "url": url}
            if template == MESSAGE_TEMPLATE:
                values["message"] = message
            values.update(extra or {})
            result = await send_user_template(
                user, template, MESSAGE_CATEGORY, never_collect=urgent, dedupe_key=f"{dedupe}:{user['id']}", **values,
            )
            mails += 1 if result.get("ok") and not result.get("skipped") else 0
        except Exception:
            logger.warning("Event %s: Mail an %s nicht eingereiht", log_safe(event["id"]), log_safe(user["id"]),
                           exc_info=True)
    return {"notified": notified, "mails": mails}


async def inform_registrants(db, event: dict, *, title: str, message: str, dedupe: str,
                             statuses: tuple[str, ...] = AFFECTED_STATUSES, starts_at: str | None = None,
                             urgent: bool = True, location_key: str | None = None, unique: bool = False) -> dict:
    """Eine Nachricht zum Event an alle mit einer Anmeldung in ``statuses`` - je Person genau eine je ``dedupe``.
    Für neue Abstimmungen (#2612, nur wer abstimmen darf) und den Wechsel auf einen anderen Ort-Plan (#2613, samt
    Warteliste wie beim Verschieben). Dieselben Wege wie beim Verschieben: Postfach, Push, Mail „Nachricht zum Event“.
    ``location_key`` (#2636): nur, wer zu diesem Standort kommt (nicht abgewählt hat)."""
    query = {"event_id": event["id"], "status": {"$in": list(statuses)}}
    if location_key:
        query["skipped_locations"] = {"$ne": location_key}
    registrations = await db.event_registrations.find(query, {"_id": 0, "user_id": 1}).to_list(5000)
    users = await _recipients(db, [registration.get("user_id") for registration in registrations])
    sent = await _inform(db, event, users, title=title, message=message, dedupe=dedupe, starts_at=starts_at, urgent=urgent,
                         unique=unique)
    return {"recipients": len(users), "notified": sent["notified"], "mails": sent["mails"]}


def _when_and_where(event: dict) -> str:
    from services.notification_preferences import _event_when

    when = _event_when(event)
    if event.get("is_online"):
        where = "online"
    else:
        where = ", ".join(part for part in (event.get("location"), event.get("city")) if part)
    return "; ".join(part for part in (f"Termin: {when}" if when else "", f"Ort: {where}" if where else "") if part)


async def _cancel_registrations(db, event: dict, now: str) -> tuple[list[dict], int]:
    """Alle Betroffenen stornieren und ihre Aufträge schließen. Punkte und XP gehen bei allen zurück (EV12, idempotent): ein
    abgesagtes Event bringt nichts, auch nicht einem Check-in, der sich gerade noch überschnitten hat."""
    registrations = await _affected_registrations(db, event["id"])
    orders = 0
    for registration in registrations:
        await db.event_registrations.update_one(
            {"id": registration["id"], "status": {"$in": list(AFFECTED_STATUSES)}},
            {"$set": {"status": "cancelled", "cancelled_with_event": True, "updated_at": now,
                      **({"billing_status": "cancelled"} if registration.get("price_snapshot") else {})}},
        )
        orders += await _cancel_orders(db, registration["id"], "Event abgesagt")
        await event_rewards.revoke_checkin(db, event, registration)
        # Begleitpersonen (#2615): ihre Links enden endgültig - wird die Absage zurückgenommen, gibt es neue.
        from services.event_companions import end_registration

        await end_registration(db, registration["id"])
    return registrations, orders


async def _cancel_under_lock(db, event: dict, now: str) -> tuple[list[dict], int]:
    async with mutation_lock(db, seat_resource(event["id"]), wait_seconds=SEAT_WAIT_SECONDS):
        return await _cancel_registrations(db, event, now)


async def cancel_event(db, event: dict, me: dict) -> dict:
    """Das Event ist abgesagt: Anmeldungen und Warteliste stornieren, Aufträge stornieren, alle informieren."""
    now = now_utc().isoformat()
    # Abstimmungen (#2627): Abgelaufene frieren ein, bevor die Anmeldungen storniert werden - sonst zählte keine Stimme mehr.
    # Die Route friert schon vor dem Statuswechsel strikt ein (409, solange eine Abstimmung gesperrt ist). Hier nur noch
    # das Netz: Der Status steht schon, also nicht abbrechen - bleibt eine Sperre belegt, ohne sie einfrieren.
    from services.event_poll_freeze import ON_BUSY_FORCE, freeze_ended

    await freeze_ended(db, event["id"], on_busy=ON_BUSY_FORCE)
    # Unter der Platzsperre (#2127): Ein Check-in im selben Moment prüft die Absage darunter noch einmal. Der Status steht
    # zu diesem Zeitpunkt schon - ist die Sperre zu lange belegt, läuft die Absage trotzdem durch.
    try:
        registrations, orders = await _cancel_under_lock(db, event, now)
    except MutationLockBusy:
        registrations, orders = await _cancel_registrations(db, event, now)
        # Wer die Sperre hält, kann ein Check-in sein, der die Absage noch nicht gesehen hat und gleich danach Punkte vergibt.
        # Darum ein zweiter Durchlauf, sobald er durch ist - sonst blieben seine Punkte stehen.
        try:
            later, more_orders = await _cancel_under_lock(db, event, now)
        except MutationLockBusy:
            later, more_orders = await _cancel_registrations(db, event, now)
        known = {registration["id"] for registration in registrations}
        registrations += [registration for registration in later if registration["id"] not in known]
        orders += more_orders
    users = await _recipients(db, [registration.get("user_id") for registration in registrations])
    # Grund (#2614): steht, wenn die Verwaltung einen angegeben hat - bei einer Mindestzahl ist er Pflicht.
    reason = event.get("cancel_reason") or ""
    message = ("Das Event wurde abgesagt." + (f" Grund: {reason}" if reason else "")
               + " Deine Anmeldung ist damit storniert – ein offener Kostenbeitrag wird nicht "
               "verrechnet; wurde schon eine Rechnung gestellt, meldet sich der Verein bei dir.")
    # Je Absage-Durchgang und Person genau einmal (``cancel_round`` zählt nur der bedingte Statuswechsel weiter): ein
    # doppelter Klick schickt nichts doppelt, wer sich nach dem Zurücknehmen neu anmeldet, erfährt die zweite Absage.
    round_no = int(event.get("cancel_round") or 1)
    sent = await _inform(db, event, users, title="abgesagt", message=message,
                         dedupe=f"event-cancelled:{event['id']}:{round_no}", template="event_cancelled",
                         extra={"reason": reason} if reason else None)
    result = {"registrations": len(registrations), "notified": sent["notified"], "orders": orders}
    # Dienstplan (#2635): wer veröffentlicht eingeteilt ist, erfährt „Dienst entfällt – Event abgesagt“ - je Durchgang einmal. Ein
    # Fehler dort hält die Absage nicht auf. ``duty`` steht nur im Ergebnis, wenn es Eingeteilte gibt - ohne Dienstplan bleibt
    # die Antwort wie bisher.
    from services import duty_roster

    try:
        duty = await duty_roster.notify_event_cancelled(db, event, round_no)
        if duty.get("recipients"):
            result["duty"] = duty
    except Exception:
        logger.warning("Event %s: Dienstplan-Absage nicht verschickt", log_safe(event["id"]), exc_info=True)
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "event.cancel", "actor_id": me["id"], "target_id": event["id"],
        "data": {**result, "mails": sent["mails"], **({"reason": reason} if reason else {})}, "created_at": now,
    })
    return result


# Geplant heißt: Das Event findet statt oder läuft (Review #2635) - nicht Entwurf, beendet, abgesagt oder archiviert.
PLANNED_STATUSES = {"scheduled", "registration_open", "registration_closed", "checkin_open", "live", "paused"}


async def reinstate_event(db, before: dict, after: dict) -> dict | None:
    """Absage zurückgenommen (Review #2635, entschieden): Wird ein Event wieder geplant (auch abgesagt → Entwurf → geplant) und
    ist es noch nicht vorbei, beantwortet der Dienstplan die offene Absage-Runde mit „Event findet doch statt – dein Dienst gilt
    wieder“ - je Runde einmal. ``None``, wenn es nichts zu melden gab; ein Fehler dort hält das Speichern nicht auf."""
    if after.get("status") not in PLANNED_STATUSES or before.get("status") == after.get("status"):
        return None
    from services.date_text import as_utc

    end = as_utc(after.get("end_date")) or as_utc(after.get("start_date"))
    if end is not None and end < now_utc():
        return None
    from services import duty_roster

    try:
        duty = await duty_roster.notify_event_reinstated(db, after)
    except Exception:
        logger.warning("Event %s: Dienstplan „gilt wieder“ nicht verschickt", log_safe(after["id"]), exc_info=True)
        return None
    return duty if duty.get("recipients") else None


def schedule_or_place_changed(before: dict, after: dict) -> bool:
    return any(before.get(field) != after.get(field) for field in (*SCHEDULE_FIELDS, *PLACE_FIELDS))


async def announce_change(db, before: dict, after: dict, me: dict) -> dict | None:
    """Neuer Termin oder Ort: die Betroffenen informieren - nur, wenn sich wirklich etwas daran geändert hat."""
    if not schedule_or_place_changed(before, after):
        return None
    registrations = await _affected_registrations(db, after["id"])
    users = await _recipients(db, [registration.get("user_id") for registration in registrations])
    now = now_utc().isoformat()
    details = _when_and_where(after)
    message = "Termin oder Ort des Events haben sich geändert."
    if details:
        message += f" {details}."
    message += " Wenn du nicht mehr kannst, melde dich bitte auf der Event-Seite ab."
    sent = await _inform(db, after, users, title="Termin oder Ort geändert", message=message,
                         dedupe=f"event-changed:{after['id']}:{now}", starts_at=change_starts_at(before, after, now_utc()))
    result = {"recipients": len(users), "notified": sent["notified"], "mails": sent["mails"]}
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "event.change_notice", "actor_id": me["id"], "target_id": after["id"],
        "data": result, "created_at": now,
    })
    return result


async def delete_block_reason(db, event: dict) -> str | None:
    """Warum das Event nicht gelöscht werden darf - ``None``, wenn nichts mehr daran hängt."""
    active = await db.event_registrations.count_documents(
        {"event_id": event["id"], "status": {"$in": list(AFFECTED_STATUSES)}})
    if active:
        word = "Anmeldung" if active == 1 else "Anmeldungen"
        return (f"Für dieses Event gibt es noch {active} {word} (samt Warteliste). Bitte das Event zuerst absagen – "
                "dann werden alle informiert und offene Rechnungsaufträge storniert.")
    invoiced = await db.billing_orders.count_documents(
        {"kind": "event", "source_id": event["id"], "status": "invoiced"})
    if invoiced:
        return ("Zu diesem Event gibt es schon eine Rechnung. Die Anmeldungen bleiben dafür als Nachweis – bitte das "
                "Event absagen bzw. archivieren statt löschen.")
    tournament_ids = [row["id"] async for row in db.tournaments.find({"event_id": event["id"]}, {"_id": 0, "id": 1})]
    if tournament_ids and await db.tournament_registrations.count_documents(
        {"tournament_id": {"$in": tournament_ids}, "status": {"$in": list(ACTIVE_TOURNAMENT_REGISTRATIONS)}}, limit=1,
    ):
        return ("Ein Turnier dieses Events hat noch Anmeldungen – bitte das Turnier aus dem Programm lösen oder dort "
                "die Anmeldungen klären.")
    return None


async def delete_event(db, event: dict, me: dict) -> dict:
    """Löschen, wenn nichts mehr daran hängt: Anmeldungen (alle storniert) gehen, Turniere, Fast Laps und Alben werden
    gelöst. Stornierte Aufträge bleiben als Beleg der Abrechnung."""
    now = now_utc().isoformat()
    registrations = [row["id"] async for row in
                     db.event_registrations.find({"event_id": event["id"]}, {"_id": 0, "id": 1})]
    for registration_id in registrations:
        # Sicherheitsnetz: ein noch offener Auftrag zu einer stornierten Anmeldung schriebe sonst später ins Leere.
        await _cancel_orders(db, registration_id, "Event gelöscht")
    await db.events.delete_one({"id": event["id"]})
    await db.event_registrations.delete_many({"event_id": event["id"]})
    # Begleitpersonen (#2615): Namen und Mail-Adressen gehen mit den Anmeldungen, ihre persönlichen Links hier.
    from services.event_companions import forget_event as forget_companions

    await forget_companions(db, event["id"])
    unlinked = {}
    linked = (("tournaments", db.tournaments), ("fast_laps", db.f1_challenges), ("albums", db.gallery_albums))
    for name, collection in linked:
        result = await collection.update_many({"event_id": event["id"]},
                                              {"$set": {"event_id": None, "updated_at": now}})
        unlinked[name] = int(result.modified_count)
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "event.delete", "actor_id": me["id"], "target_id": event["id"],
        "data": {"name": event.get("name"), "slug": event.get("slug"), "registrations": len(registrations), **unlinked},
        "created_at": now,
    })
    return {"ok": True, "registrations": len(registrations), **unlinked}
