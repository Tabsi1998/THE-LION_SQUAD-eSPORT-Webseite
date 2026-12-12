"""Änderungswünsche im Dienstplan (#2635, Stufe 2).

Wer in einem veröffentlichten Plan eingeteilt ist, kann zu einem eigenen Block einen Wunsch abgeben:

- ``time`` andere Zeit (Tag und „von–bis“ wie beim Einteilen), ``area`` anderer Bereich, ``swap`` Tausch mit einer Person (ihr
  veröffentlichter Dienst gegen den eigenen), ``cannot`` kann nicht, ``other`` Sonstiges. Zu einer Pause gehen nur andere Zeit
  und Sonstiges. Grund bis 500 Zeichen - bei „kann nicht“ und „Sonstiges“ Pflicht.
- Tausch: Erst sagt die andere Person in „Mein Dienst“ zu (``partner``), dann geht der Wunsch an die Leitung (``open``). Sagt
  sie ab, ist er erledigt (``declined``).
- Die Leitung (Turnierleitung oder Vereinsverwaltung mit Zwei-Faktor) bestätigt oder lehnt ab - Ablehnen nur mit Antwort.
  Bestätigen trägt andere Zeit, anderen Bereich und Tausch auf Wunsch gleich ein (``apply``; Pausen im getauschten bzw.
  umgesetzten Dienst gehen mit) - wie jede Änderung nach dem Veröffentlichen gesammelt bis „Änderungen veröffentlichen“. Ohne
  ``apply`` ändert die Leitung selbst im Formular. Die Person (beim Tausch beide) erfährt die Entscheidung in Glocke und Push.
- Höchstens ein offener Wunsch je Block und Person (``open: true`` nur, solange er offen ist; eindeutiger Teilindex). Zurückziehen
  geht, solange er offen ist. Ein Block, der mit „Änderungen veröffentlichen“ wegfällt, nimmt seine offenen Wünsche mit
  (``obsolete``).

Alles läuft unter der Sperre des Events (wie jede Änderung am Plan) - Entscheidung, Zurückziehen und Zusage überholen sich nie.
Im Protokoll stehen nur Kennungen. Begründung und Antwort werden ``REASON_KEEP_DAYS`` Tage nach dem Ende des Blocks geleert
(Job ``ops_retention``); dann schließt auch ein noch offener Wunsch.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta

from models import new_id, now_utc
from services import duty_checks, duty_roster, duty_time
from services.date_text import as_utc, format_clock, format_date
from services.duty_roster import DutyError
from services.log_safe import log_safe

logger = logging.getLogger("tls.duty_requests")

KIND = "duty_request"
# So beginnt die Antwort der Leitung in Glocke und Push - die Frist schneidet sie dort ab (``purge_reasons``).
ANSWER_MARK = " Antwort der Leitung:"
KINDS = {"time": "Andere Zeit", "area": "Anderer Bereich", "swap": "Tausch", "cannot": "Kann nicht", "other": "Sonstiges"}
BREAK_KINDS = ("time", "other")
NEEDS_REASON = ("cannot", "other")
APPLIES = ("time", "area", "swap")
PARTNER, OPEN, APPROVED, REJECTED, WITHDRAWN, DECLINED, OBSOLETE = (
    "partner", "open", "approved", "rejected", "withdrawn", "declined", "obsolete")
OPEN_STATES = (PARTNER, OPEN)
STATUS_LABELS = {
    PARTNER: "Wartet auf Zusage", OPEN: "Bei der Leitung", APPROVED: "Bestätigt", REJECTED: "Abgelehnt",
    WITHDRAWN: "Zurückgezogen", DECLINED: "Tausch abgelehnt", OBSOLETE: "Erledigt – der Plan hat sich geändert",
}
REASON_MAX = 500
ANSWER_MAX = 500
REASON_KEEP_DAYS = 30
LIST_MAX = 2000

GONE = "Diesen Wunsch gibt es nicht (mehr)."
CHANGED = "Der Plan hat sich inzwischen geändert – bitte selbst im Plan ändern („Bestätigen, selbst ändern“)."
# Beim Tausch gibt es kein „selbst ändern“ (entschieden, Review #2635) - nur „Bestätigen und eintragen“ in einem Schritt.
CHANGED_SWAP = "Der Plan hat sich inzwischen geändert – bitte ablehnen, dann kann die Person neu fragen."
SWAP_APPLY_ONLY = "Einen Tausch bitte mit „Bestätigen und eintragen“ bestätigen – beide Dienste wechseln dann in einem Schritt."


def _clean(value, limit: int) -> str:
    return duty_roster._clean_block(value, limit)


def _snapshot(block: dict) -> dict:
    return {key: block.get(key) for key in ("area_id", "kind", "event_day", "start_at", "end_at")}


def _unchanged(shift: dict | None, snapshot: dict | None) -> bool:
    """Steht der Block noch so wie beim Wunsch - Bereich, Art, Tag, Beginn und Ende (Zeitpunkte nach dem Moment)? Sonst hätte die
    Leitung ihn inzwischen geändert, und ein Eintragen träfe etwas anderes als das, worum gebeten wurde (Review #2635)."""
    if not shift or not snapshot or shift.get("removed"):
        return False
    if (shift.get("area_id"), shift.get("event_day"), shift.get("kind") or "duty") != (
            snapshot.get("area_id"), snapshot.get("event_day"), snapshot.get("kind") or "duty"):
        return False
    return (as_utc(shift.get("start_at")) == as_utc(snapshot.get("start_at"))
            and as_utc(shift.get("end_at")) == as_utc(snapshot.get("end_at")))


def _range(values: dict) -> str:
    start, end = as_utc(values.get("start_at")), as_utc(values.get("end_at"))
    if not start or not end:
        return ""
    return f"{format_date(start, relative=False)} · {format_clock(start)}–{format_clock(end)}"


async def _published_roster(db, event: dict) -> dict:
    roster = await db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0})
    if not roster or roster.get("published_version") is None:
        raise DutyError(404, duty_roster.NOT_FOUND)
    return roster


def _areas(roster: dict) -> dict[str, dict]:
    return {area["id"]: area for area in duty_roster._areas_by_id_list(roster)}


# ---------------------------------------------------------------- Benachrichtigen

async def _tell(db, event: dict, user_id: str | None, title: str, body: str, key: str, path: str | None = None) -> None:
    """Glocke und Push (nach den Einstellungen, Thema „Dienstplan“) - keine Mail. Je Schlüssel einmal. ``path``: sonst „Mein Dienst“."""
    if not user_id or not await duty_roster._active_account(db, user_id):
        return
    from services.user_notifications import create_user_notification

    meta = {"category": duty_roster.CATEGORY, "event_id": event["id"], "dedupe_key": key, "unique_dedupe": True, "importance": "important"}
    try:
        await create_user_notification(user_id, f"{event.get('name') or 'Event'}: {title}", body[:900], path or duty_roster.notice_path(event),
                                       kind=KIND, meta=meta)
    except Exception:
        logger.warning("Dienstplan-Wunsch: Nachricht an %s nicht angelegt", log_safe(user_id), exc_info=True)


async def _tell_lead(db, event: dict, roster: dict, row: dict) -> None:
    """Ein Wunsch ist bei der Leitung angekommen (beim Tausch nach der Zusage): Glocke an die Person, die den Plan zuletzt
    veröffentlicht hat - nur, solange sie Turnierleitung oder Vereinsverwaltung mit eingerichteter Zwei-Faktor-Anmeldung ist, und
    nie an sich selbst. Je Wunsch einmal; der Grund steht nur am Plan (entschieden, Review #2635)."""
    lead_id = roster.get("published_by")
    # Nie an sich selbst: weder zum eigenen Wunsch noch zum Tausch, dem die Leitung selbst gerade zugesagt hat.
    if not lead_id or lead_id in (row.get("user_id"), row.get("swap_user_id")):
        return
    from services.private_fields import private_projection

    lead = await db.users.find_one({"id": lead_id, "is_active": {"$ne": False}, "is_banned": {"$ne": True}, "anonymized_at": None},
                                   private_projection())
    from services.admin_mfa_policy import refresh as admin_mfa_enforced
    from services.permissions import user_has_area

    # Ohne 2FA kommt die Leitung nur dann nicht an die Wünsche, wenn die Pflicht an ist (#2954).
    lacks_second_factor = await admin_mfa_enforced(db) and not (lead or {}).get("mfa_enabled")
    if not lead or lacks_second_factor or not await user_has_area(lead, "tournaments", "club", db=db):
        return
    who = (await _names(db, [row["user_id"]])).get(row["user_id"]) or "Jemand"
    line = duty_roster._shift_line(row.get("block") or {}, _areas(roster))
    await _tell(db, event, lead_id, "Neuer Änderungswunsch", f"{who} · {KINDS.get(row['kind'], 'Wunsch')} · {line}. Entscheiden unter „Wünsche“ am Dienstplan.",
                f"duty-request:{row['id']}:lead:{lead_id}", path=f"/admin/events/{event['id']}/dienstplan?tab=wuensche")


async def _audit(db, action: str, actor_id: str, event: dict, data: dict) -> None:
    await db.audit_logs.insert_one({"id": new_id(), "action": action, "actor_id": actor_id, "target_id": event["id"], "data": data,
                                    "created_at": now_utc().isoformat()})


# ---------------------------------------------------------------- Eingeteilte

async def _own_block(db, roster: dict, user_id: str, shift_id: str) -> dict:
    """Der eigene veröffentlichte Block - nur, solange er noch gilt und die Leitung ihn nicht schon umgeteilt hat."""
    shift = await db.duty_shifts.find_one({"id": shift_id, "roster_id": roster["id"]}, {"_id": 0}) if shift_id else None
    before = (shift or {}).get("published") or {}
    if not shift or shift.get("removed") or before.get("user_id") != user_id:
        raise DutyError(404, "Diesen Dienst gibt es für dich nicht (mehr).")
    if shift.get("user_id") != user_id:
        raise DutyError(409, "An diesem Dienst ändert die Leitung gerade etwas – warte auf den neuen Stand.")
    return shift


async def create(db, event: dict, user: dict, raw: dict, now: datetime | None = None) -> str:
    """Einen Wunsch abgeben. Fehler als Satz (``DutyError``)."""
    current = now or now_utc()
    if event.get("status") == "cancelled":
        raise DutyError(409, "Das Event ist abgesagt – deine Dienste entfallen.")
    kind = str(raw.get("kind") or "")
    if kind not in KINDS:
        raise DutyError(400, "Bitte wählen, was du dir wünschst.")
    reason = _clean(raw.get("reason"), REASON_MAX)
    if kind in NEEDS_REASON and not reason:
        raise DutyError(400, "Bitte schreib kurz dazu, worum es geht.")
    async with duty_roster._Locked(db, event):
        roster = await _published_roster(db, event)
        shift = await _own_block(db, roster, user["id"], str(raw.get("shift_id") or ""))
        block = shift["published"]
        if block.get("kind", "duty") == "break" and kind not in BREAK_KINDS:
            raise DutyError(400, "Zu einer Pause geht nur eine andere Zeit oder Sonstiges.")
        if (as_utc(block.get("end_at")) or current) <= current:
            raise DutyError(409, "Dieser Dienst ist schon vorbei.")
        if await db.duty_requests.find_one({"shift_id": shift["id"], "user_id": user["id"], "open": True}, {"_id": 1}):
            raise DutyError(409, "Zu diesem Dienst hast du schon einen offenen Wunsch – zieh ihn zurück, wenn du etwas anderes möchtest.")
        wish, partner, partner_block = await _wish(db, event, roster, kind, raw, block, user, current)
        stamp = current.isoformat()
        doc = {
            "id": new_id(), "event_id": event["id"], "roster_id": roster["id"], "shift_id": shift["id"], "user_id": user["id"],
            "kind": kind, "reason": reason, "wish": wish, "block": _snapshot(block),
            "swap_user_id": partner, "swap_block": _snapshot(partner_block) if partner_block else None,
            "status": PARTNER if partner else OPEN, "open": True, "answer": "", "applied": False,
            "created_at": stamp, "updated_at": stamp, "partner_answered_at": None, "decided_at": None, "decided_by": None,
        }
        await db.duty_requests.insert_one(dict(doc))
    await _audit(db, "duty.request.create", user["id"], event, {"request_id": doc["id"], "shift_id": shift["id"], "kind": kind,
                                                                 "swap_user_id": partner})
    if partner:
        names = await _names(db, [user["id"]])
        areas = _areas(roster)
        who = names.get(user["id"]) or "Jemand"
        await _tell(db, event, partner, f"{who} fragt nach einem Tausch",
                    f"Du übernimmst {duty_roster._shift_line(block, areas)}, {who} übernimmt deinen Dienst "
                    f"{duty_roster._shift_line(partner_block, areas)}. Zusagen oder ablehnen unter „Mein Dienst“.",
                    f"duty-request:{doc['id']}:asked:{partner}")
    else:
        # Ohne Tausch liegt der Wunsch gleich bei der Leitung.
        await _tell_lead(db, event, roster, doc)
    return doc["id"]


async def _wish(db, event: dict, roster: dict, kind: str, raw: dict, block: dict, user: dict, current: datetime):
    """Was gewünscht ist - geprüft wie beim Einteilen. Beim Tausch dazu die andere Person und ihr Block."""
    if kind == "time":
        days = duty_roster.plan_days(event, roster)
        day = duty_time.find_day(days, raw.get("event_day") or block.get("event_day"))
        if not day:
            raise DutyError(400, "Diesen Tag gibt es im Event nicht.")
        try:
            start, end = duty_time.resolve(day, raw.get("start"), raw.get("end"))
        except duty_time.TimeError as exc:
            raise DutyError(400, str(exc)) from None
        if as_utc(block.get("start_at")) == start and as_utc(block.get("end_at")) == end:
            raise DutyError(400, "Das ist genau die Zeit, die du schon hast.")
        return {"event_day": day["date"], "start_at": start.isoformat(), "end_at": end.isoformat()}, None, None
    if kind == "area":
        area_id = str(raw.get("area_id") or "")
        if area_id not in {area["id"] for area in roster.get("areas") or []}:
            raise DutyError(400, "Diesen Bereich gibt es nicht.")
        if area_id == block.get("area_id"):
            raise DutyError(400, "In diesem Bereich bist du schon eingeteilt.")
        return {"area_id": area_id}, None, None
    if kind == "swap":
        other_id = str(raw.get("swap_shift_id") or "")
        other = await db.duty_shifts.find_one({"id": other_id, "roster_id": roster["id"]}, {"_id": 0}) if other_id else None
        theirs = (other or {}).get("published") or {}
        if (not other or other.get("removed") or not theirs.get("user_id") or theirs.get("user_id") == user["id"]
                or other.get("user_id") != theirs.get("user_id") or theirs.get("kind", "duty") != "duty"):
            raise DutyError(400, "Mit diesem Dienst geht kein Tausch – bitte einen Dienst einer anderen Person wählen.")
        if (as_utc(theirs.get("end_at")) or current) <= current:
            raise DutyError(409, "Dieser Dienst ist schon vorbei.")
        if not await duty_roster._active_account(db, theirs["user_id"]):
            raise DutyError(400, "Diese Person gibt es nicht (mehr).")
        return {"swap_shift_id": other["id"]}, theirs["user_id"], theirs
    return {}, None, None


async def withdraw(db, event: dict, user: dict, request_id: str) -> None:
    async with duty_roster._Locked(db, event):
        row = await db.duty_requests.find_one({"id": request_id, "event_id": event["id"], "user_id": user["id"]}, {"_id": 0})
        if not row:
            raise DutyError(404, GONE)
        if row.get("status") not in OPEN_STATES:
            raise DutyError(409, "Dieser Wunsch ist schon erledigt.")
        stamp = now_utc().isoformat()
        await db.duty_requests.update_one({"id": row["id"], "status": row["status"]},
                                          {"$set": {"status": WITHDRAWN, "updated_at": stamp}, "$unset": {"open": ""}})
    await _audit(db, "duty.request.withdraw", user["id"], event, {"request_id": row["id"]})
    if row.get("swap_user_id"):
        who = (await _names(db, [user["id"]])).get(user["id"]) or "Jemand"
        await _tell(db, event, row["swap_user_id"], f"{who} hat die Tausch-Anfrage zurückgezogen", "Dein Dienst bleibt, wie er ist.",
                    f"duty-request:{row['id']}:withdrawn:{row['swap_user_id']}")


async def partner_answer(db, event: dict, user: dict, request_id: str, accept: bool) -> None:
    """Die andere Person beim Tausch sagt zu (dann entscheidet die Leitung) oder ab (dann ist der Wunsch erledigt)."""
    async with duty_roster._Locked(db, event):
        row = await db.duty_requests.find_one({"id": request_id, "event_id": event["id"], "swap_user_id": user["id"]}, {"_id": 0})
        if not row:
            raise DutyError(404, GONE)
        # Die Absage erledigt den Tausch - wer danach antwortet, erfährt den Grund statt „schon beantwortet“.
        if event.get("status") == "cancelled" and (accept or row.get("status") != PARTNER):
            raise DutyError(409, "Das Event ist abgesagt. Der Tausch entfällt.")
        if row.get("status") != PARTNER:
            raise DutyError(409, "Diese Anfrage ist schon beantwortet oder zurückgezogen.")
        if accept:
            # Beide Dienste müssen noch so stehen, wie sie angefragt wurden - Person und Block (Review #2635).
            other = await db.duty_shifts.find_one({"id": (row.get("wish") or {}).get("swap_shift_id")}, {"_id": 0})
            own = await db.duty_shifts.find_one({"id": row.get("shift_id")}, {"_id": 0})
            if (not _unchanged(other, row.get("swap_block")) or other.get("user_id") != user["id"]
                    or (other.get("published") or {}).get("user_id") != user["id"]
                    or not _unchanged(own, row.get("block")) or own.get("user_id") != row.get("user_id")):
                raise DutyError(409, "Einer der beiden Dienste hat sich inzwischen geändert – der Tausch geht so nicht mehr.")
        stamp = now_utc().isoformat()
        changes = {"status": OPEN if accept else DECLINED, "partner_answered_at": stamp, "updated_at": stamp}
        await db.duty_requests.update_one({"id": row["id"], "status": PARTNER},
                                          {"$set": changes, **({} if accept else {"$unset": {"open": ""}})})
    await _audit(db, "duty.request.partner_accept" if accept else "duty.request.partner_decline", user["id"], event, {"request_id": row["id"]})
    roster = await db.duty_rosters.find_one({"id": row["roster_id"]}, {"_id": 0}) or {}
    who = (await _names(db, [user["id"]])).get(user["id"]) or "Die andere Person"
    if accept:
        await _tell(db, event, row["user_id"], f"{who} sagt Ja zum Tausch", "Jetzt entscheidet die Leitung.",
                    f"duty-request:{row['id']}:partner-yes:{row['user_id']}")
        # Erst jetzt liegt der Tausch bei der Leitung.
        await _tell_lead(db, event, roster, row)
    else:
        await _tell(db, event, row["user_id"], f"{who} möchte nicht tauschen",
                    f"Dein Dienst bleibt: {duty_roster._shift_line(row.get('block') or {}, _areas(roster))}.",
                    f"duty-request:{row['id']}:partner-no:{row['user_id']}")


# ---------------------------------------------------------------- Leitung

async def decide(db, event: dict, me: dict, request_id: str, *, approve: bool, answer: str = "", apply: bool = False,
                 expected=None) -> dict:
    """Bestätigen (``apply``: gleich eintragen) oder ablehnen (nur mit Antwort)."""
    answer = _clean(answer, ANSWER_MAX)
    if not approve and not answer:
        raise DutyError(400, "Bitte eine kurze Antwort für die Person schreiben – warum es nicht geht.")
    async with duty_roster._Locked(db, event):
        roster = await db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0})
        row = await db.duty_requests.find_one({"id": request_id, "roster_id": (roster or {}).get("id") or "-"}, {"_id": 0})
        if not row:
            raise DutyError(404, GONE)
        if row.get("status") == PARTNER:
            raise DutyError(409, "Die andere Person hat dem Tausch noch nicht zugesagt.")
        if row.get("status") != OPEN:
            raise DutyError(409, "Dieser Wunsch ist schon erledigt.")
        if approve and event.get("status") == "cancelled":
            raise DutyError(409, "Das Event ist abgesagt – bestätigen geht nicht mehr.")
        if approve and not apply and row["kind"] == "swap":
            raise DutyError(400, SWAP_APPLY_ONLY)
        applied = False
        result: dict = {}
        if approve and apply:
            if row["kind"] not in APPLIES:
                raise DutyError(400, "Diesen Wunsch trägst du selbst im Plan ein.")
            result = await _apply(db, event, roster, row, me, duty_roster._check_version(roster, expected))
            applied = True
        stamp = now_utc().isoformat()
        await db.duty_requests.update_one({"id": row["id"], "status": OPEN}, {
            "$set": {"status": APPROVED if approve else REJECTED, "answer": answer, "applied": applied, "decided_at": stamp,
                     "decided_by": me["id"], "updated_at": stamp},
            "$unset": {"open": ""}})
    await _audit(db, "duty.request.approve" if approve else "duty.request.reject", me["id"], event,
                 {"request_id": row["id"], "shift_id": row["shift_id"], "applied": applied})
    await _tell_decision(db, event, roster, row, approve=approve, answer=answer, applied=applied, result=result)
    # ``dropped``: Pausen, die bei „andere Zeit“ nicht mehr in den Dienst passten und weggefallen sind - für den Hinweis an die Leitung.
    return {"applied": applied, "dropped": result.get("dropped") or []}


async def _apply(db, event: dict, roster: dict, row: dict, me: dict, expected: int) -> dict:
    """Den Wunsch eintragen - als Änderung nach dem Veröffentlichen, mit der Sperre für Überschneidungen. Beide Blöcke müssen noch so
    stehen wie beim Wunsch (sonst 409 ``CHANGED``). Antwort: die Blöcke, wie sie jetzt eingetragen sind (``own``, beim Tausch
    ``other``)."""
    shifts = await duty_roster.load_shifts(db, roster)
    by_id = {shift["id"]: shift for shift in shifts}
    own = by_id.get(row["shift_id"])
    changed = CHANGED_SWAP if row["kind"] == "swap" else CHANGED
    if not own or own.get("user_id") != row["user_id"] or not _unchanged(own, row.get("block")):
        raise DutyError(409, changed)
    wish = row.get("wish") or {}
    changes: dict[str, dict] = {}
    dropped: list[dict] = []
    if row["kind"] == "time":
        day = duty_time.find_day(duty_roster.plan_days(event, roster), wish.get("event_day"))
        if not day:
            raise DutyError(409, CHANGED)
        day_kind = day.get("kind") or duty_time.EVENT
        # Eine Wunschzeit ist keine Schicht mehr (#2718) - der Dienst wird zur freien Uhrzeit.
        changes[own["id"]] = {"event_day": day["date"], "start_at": wish["start_at"], "end_at": wish["end_at"], "day_kind": day_kind,
                              "shift_id": None}
        # Pausen im Dienst gehen um denselben Versatz mit (Review #2635); passt eine danach nicht mehr hinein, fällt sie weg - die
        # Leitung erfährt es in der Antwort.
        offset = as_utc(wish["start_at"]) - as_utc(own["start_at"])
        new_start, new_end = as_utc(wish["start_at"]), as_utc(wish["end_at"])
        for pause in _breaks_inside(shifts, own, row["user_id"]):
            start, end = as_utc(pause["start_at"]) + offset, as_utc(pause["end_at"]) + offset
            if new_start <= start and end <= new_end:
                changes[pause["id"]] = {"event_day": day["date"], "start_at": start.isoformat(), "end_at": end.isoformat(), "day_kind": day_kind}
            else:
                dropped.append(pause)
    elif row["kind"] == "area":
        if wish.get("area_id") not in {area["id"] for area in roster.get("areas") or []}:
            raise DutyError(409, "Den gewünschten Bereich gibt es nicht mehr.")
        changes[own["id"]] = {"area_id": wish["area_id"]}
        # Gleiche Zeit, anderer Bereich (#2718): die Schicht bleibt nur, wenn sie dort genau diese Zeit hat.
        if own.get("shift_id"):
            from services import duty_shift_defs

            target = next((area for area in roster.get("areas") or [] if area["id"] == wish["area_id"]), None)
            span = duty_shift_defs.cell_span(duty_roster.plan_days(event, roster), duty_shift_defs.defs_of(roster), target,
                                             own.get("event_day"), own["shift_id"])
            if span != (as_utc(own.get("start_at")), as_utc(own.get("end_at"))):
                changes[own["id"]]["shift_id"] = None
        for pause in _breaks_inside(shifts, own, row["user_id"]):
            changes[pause["id"]] = {"area_id": wish["area_id"]}
    elif row["kind"] == "swap":
        other = by_id.get(wish.get("swap_shift_id"))
        if not other or other.get("user_id") != row.get("swap_user_id") or not _unchanged(other, row.get("swap_block")):
            raise DutyError(409, CHANGED_SWAP)
        for person in (row["user_id"], row["swap_user_id"]):
            if not await duty_roster._active_account(db, person):
                raise DutyError(409, "Eines der beiden Konten gibt es nicht mehr.")
        changes[own["id"]] = {"user_id": row["swap_user_id"]}
        changes[other["id"]] = {"user_id": row["user_id"]}
        # Pausen im getauschten Dienst gehen mit der Person, die ihn jetzt hat.
        for pause in _breaks_inside(shifts, own, row["user_id"]):
            changes[pause["id"]] = {"user_id": row["swap_user_id"]}
        for pause in _breaks_inside(shifts, other, row["swap_user_id"]):
            changes[pause["id"]] = {"user_id": row["user_id"]}
    # Ein schon erfasster Dienst (Stufe 4) bleibt, wie er ist.
    duty_roster._guard_done([by_id[shift_id] for shift_id in changes])
    candidates = [{**by_id[shift_id], **values} for shift_id, values in changes.items()]
    gone = {pause["id"] for pause in dropped}
    rest = [shift for shift in shifts if shift["id"] not in changes and shift["id"] not in gone]
    for candidate in candidates:
        clash = duty_checks.conflict(candidate, rest + [other for other in candidates if other["id"] != candidate["id"]])
        if clash:
            raise DutyError(409, duty_roster._overlap_text(clash, await _names(db, [clash.get("user_id")])))
    stamp = now_utc().isoformat()
    await duty_roster._bump(db, roster, expected, me, stamp)
    for shift_id, values in changes.items():
        await db.duty_shifts.update_one({"id": shift_id}, {"$set": {**values, "updated_at": stamp, "updated_by": me["id"]}})
    # Weggefallene Pausen wie „Entfernen“: veröffentlicht bleibt sie bis zum nächsten Veröffentlichen als „entfällt“ stehen.
    for pause in dropped:
        if pause.get("published"):
            await db.duty_shifts.update_one({"id": pause["id"]}, {"$set": {"removed": True, "updated_at": stamp, "updated_by": me["id"]}})
        else:
            await db.duty_shifts.delete_one({"id": pause["id"]})
    after = {candidate["id"]: candidate for candidate in candidates}
    areas = _areas(roster)
    return {"own": after.get(own["id"]), "other": after.get(wish.get("swap_shift_id")) if row["kind"] == "swap" else None,
            "dropped": [duty_roster._shift_line(pause, areas) for pause in sorted(dropped, key=lambda pause: pause["start_at"])]}


def _breaks_inside(shifts: list[dict], duty: dict, user_id: str) -> list[dict]:
    span = duty_checks._span(duty)
    if not span:
        return []
    out = []
    for shift in shifts:
        inner = duty_checks._span(shift)
        if (shift.get("kind") == "break" and not shift.get("removed") and shift.get("user_id") == user_id and inner
                and shift.get("area_id") == duty.get("area_id") and span[0] <= inner[0] and inner[1] <= span[1]):
            out.append(shift)
    return out


async def _tell_decision(db, event: dict, roster: dict, row: dict, *, approve: bool, answer: str, applied: bool,
                         result: dict | None = None) -> None:
    """Die Entscheidung an die Person (beim Tausch beide). Eingetragen: mit den Zeiten, wie sie jetzt im Plan stehen."""
    areas = _areas(roster)
    result = result or {}
    line = duty_roster._shift_line(row.get("block") or {}, areas)
    # Bestätigt heißt eingetragen - auch nach „selbst ändern“ hat die Leitung den Dienst schon gespeichert (Review #2635). Die Person
    # sieht es mit dem nächsten veröffentlichten Stand.
    later = " Die Änderung kommt mit dem nächsten veröffentlichten Stand des Dienstplans." if approve else ""
    said = f"{ANSWER_MARK} {answer}" if answer else ""
    title = "Dein Wunsch ist bestätigt" if approve else "Dein Wunsch ist abgelehnt"
    await _tell(db, event, row["user_id"], title, f"{KINDS[row['kind']]} · {line}.{later}{said}",
                f"duty-request:{row['id']}:{'approved' if approve else 'rejected'}:{row['user_id']}")
    partner = row.get("swap_user_id")
    if row["kind"] == "swap" and partner:
        who = (await _names(db, [row["user_id"]])).get(row["user_id"]) or "Die andere Person"
        theirs = duty_roster._shift_line(row.get("swap_block") or {}, areas)
        if approve:
            # Die eingetragenen Blöcke: die andere Person übernimmt den Block der anfragenden (``own``) und umgekehrt.
            took = duty_roster._shift_line(result.get("own") or row.get("block") or {}, areas)
            gave = duty_roster._shift_line(result.get("other") or row.get("swap_block") or {}, areas)
            body = f"Du übernimmst {took}, {who} übernimmt {gave}.{later}"
        else:
            body = f"Die Leitung hat den Tausch mit {who} abgelehnt. Dein Dienst bleibt: {theirs}."
        await _tell(db, event, partner, "Tausch bestätigt" if approve else "Tausch abgelehnt", body,
                    f"duty-request:{row['id']}:{'approved' if approve else 'rejected'}:{partner}")


# ---------------------------------------------------------------- Ansichten

async def _names(db, user_ids) -> dict[str, str]:
    return {uid: person["name"] for uid, person in (await duty_roster._people(db, user_ids)).items()}


def _wall(values: dict) -> dict:
    start, end = duty_time.wall_clocks(values.get("start_at"), values.get("end_at"))
    return {"event_day": values.get("event_day"), "start": start, "end": end}


def _wish_text(row: dict, areas: dict[str, dict], names: dict[str, str], *, viewer: str) -> str:
    """Was gewünscht ist, in einem Satz - für die Leitung (``viewer="lead"``) bzw. die Person selbst (``"self"``)."""
    wish = row.get("wish") or {}
    kind = row.get("kind")
    if kind == "time":
        return f"Wunschzeit: {_range(wish)}"
    if kind == "area":
        return f"Wunschbereich: {(areas.get(wish.get('area_id')) or {}).get('name') or 'Bereich'}"
    if kind == "swap":
        partner = names.get(row.get("swap_user_id")) or "Gelöschtes Konto"
        theirs = duty_roster._shift_line(row.get("swap_block") or {}, areas)
        if viewer == "self":
            return f"Tausch mit {partner}: Du übernimmst {theirs}."
        who = names.get(row.get("user_id")) or "Die Person"
        return f"Tausch mit {partner}: {who} übernimmt {theirs}, {partner} diesen Dienst."
    if kind == "cannot":
        return "Kann diesen Dienst nicht übernehmen."
    return ""


async def lead_rows(db, roster: dict) -> list[dict]:
    """Der Eingang der Leitung: offene zuerst (älteste oben), dann die, die auf eine Zusage warten, dann die erledigten (neueste oben)."""
    if not roster.get("id"):
        return []
    rows = await db.duty_requests.find({"roster_id": roster["id"], "status": {"$ne": OBSOLETE}}, {"_id": 0}).to_list(LIST_MAX)
    names = await _names(db, {row.get("user_id") for row in rows} | {row.get("swap_user_id") for row in rows}
                         | {row.get("decided_by") for row in rows})
    areas = _areas(roster)
    rank = {OPEN: 0, PARTNER: 1}

    def view(row: dict) -> dict:
        wish = row.get("wish") or {}
        preset: dict = {}
        if row["kind"] == "time":
            preset = _wall(wish)
        elif row["kind"] == "area":
            preset = {"area_id": wish.get("area_id")}
        return {
            "id": row["id"], "kind": row["kind"], "kind_label": KINDS.get(row["kind"], "Wunsch"), "status": row["status"],
            "status_label": STATUS_LABELS.get(row["status"], ""), "user_id": row.get("user_id"),
            "name": names.get(row.get("user_id")) or "Gelöschtes Konto", "shift_id": row.get("shift_id"),
            "block": row.get("block"), "block_line": duty_roster._shift_line(row.get("block") or {}, areas),
            "wish": wish, "wish_text": _wish_text(row, areas, names, viewer="lead"), "reason": row.get("reason") or "",
            "answer": row.get("answer") or "", "partner_id": row.get("swap_user_id"),
            "partner_name": names.get(row.get("swap_user_id")) if row.get("swap_user_id") else None,
            "created_at": row.get("created_at"), "decided_at": row.get("decided_at"),
            "decided_by_name": names.get(row.get("decided_by")) if row.get("decided_by") else None, "applied": bool(row.get("applied")),
            "can_apply": row["kind"] in APPLIES and row["status"] == OPEN, "preset": preset,
            # „Bestätigen, selbst ändern“ - nie beim Tausch (entschieden): der geht nur in einem Schritt.
            "can_self_change": row["kind"] != "swap" and row["status"] == OPEN,
        }

    waiting = sorted((row for row in rows if row["status"] in OPEN_STATES),
                     key=lambda row: (rank[row["status"]], row.get("created_at") or "", row["id"]))
    done = sorted((row for row in rows if row["status"] not in OPEN_STATES),
                  key=lambda row: (row.get("decided_at") or row.get("updated_at") or "", row["id"]), reverse=True)
    return [view(row) for row in waiting + done]


async def open_counts(db, roster_ids: list[str]) -> dict[str, int]:
    """Je Plan: wie viele Wünsche bei der Leitung liegen (``open``, nicht die, die noch auf eine Zusage warten)."""
    if not roster_ids:
        return {}
    out: dict[str, int] = {}
    for row in await db.duty_requests.find({"roster_id": {"$in": roster_ids}, "status": OPEN}, {"_id": 0, "roster_id": 1}).to_list(LIST_MAX):
        out[row["roster_id"]] = out.get(row["roster_id"], 0) + 1
    return out


async def helper_view(db, roster: dict, user: dict) -> dict:
    """Für „Mein Dienst“: die eigenen Wünsche - auch die, die sich durch eine Änderung am Plan erledigt haben (Review #2635) - und die
    Tausch-Anfragen an die Person."""
    rows = await db.duty_requests.find({"roster_id": roster["id"], "$or": [{"user_id": user["id"]}, {"swap_user_id": user["id"]}]},
                                       {"_id": 0}).to_list(LIST_MAX)
    names = await _names(db, {row.get("user_id") for row in rows} | {row.get("swap_user_id") for row in rows})
    areas = _areas(roster)
    mine = sorted((row for row in rows if row.get("user_id") == user["id"]),
                  key=lambda row: (row.get("created_at") or "", row["id"]), reverse=True)
    incoming = sorted((row for row in rows if row.get("swap_user_id") == user["id"] and row.get("status") == PARTNER),
                      key=lambda row: (row.get("created_at") or "", row["id"]))
    return {
        "requests": [{
            "id": row["id"], "shift_id": row["shift_id"], "kind": row["kind"], "kind_label": KINDS.get(row["kind"], "Wunsch"),
            "status": row["status"], "status_label": STATUS_LABELS.get(row["status"], ""), "open": row["status"] in OPEN_STATES,
            "wish_text": _wish_text(row, areas, names, viewer="self"), "reason": row.get("reason") or "", "answer": row.get("answer") or "",
            "partner_name": names.get(row.get("swap_user_id")) if row.get("swap_user_id") else None,
            "created_at": row.get("created_at"), "decided_at": row.get("decided_at"), "applied": bool(row.get("applied")),
            # Eingetragen und seither veröffentlicht: dann steht es schon im eigenen Dienst.
            "in_plan": bool(row.get("status") == APPROVED and row.get("decided_at") and (roster.get("published_at") or "") >= row["decided_at"]),
        } for row in mine],
        "incoming": [{
            "id": row["id"], "from_name": names.get(row.get("user_id")) or "Jemand",
            "take_line": duty_roster._shift_line(row.get("block") or {}, areas),
            "give_line": duty_roster._shift_line(row.get("swap_block") or {}, areas),
            "swap_shift_id": (row.get("wish") or {}).get("swap_shift_id"), "created_at": row.get("created_at"),
        } for row in incoming],
    }


# ---------------------------------------------------------------- Ansichten mit Wünschen (die Routen lesen nur diese)

async def admin_view(db, event: dict) -> dict:
    """Die Seite der Leitung (``duty_roster.admin_view``) mit dem Eingang der Wünsche und ihrer Zahl - und den Schicht-Wünschen
    der Helfer (#2718, ``duty_shift_wishes.decorate_admin_view``)."""
    from services import duty_shift_wishes

    view = await duty_roster.admin_view(db, event)
    roster = await duty_roster.load_roster(db, event)
    view = await duty_shift_wishes.decorate_admin_view(db, roster, view)
    rows = await lead_rows(db, roster)
    return {**view, "requests": rows, "requests_open": sum(1 for row in rows if row["status"] == OPEN)}


async def my_view(db, event: dict, user: dict | None) -> dict:
    """„Mein Dienst“ (``duty_roster.my_view``, prüft die Einteilung) mit den eigenen Wünschen und den Tausch-Anfragen - und einer
    laufenden Abfrage der Schicht-Wünsche an die Person (#2718, ``shift_wishes``)."""
    from services import duty_shift_wishes

    view = await duty_roster.my_view(db, event, user)
    roster = await db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0})
    return {**view, **await helper_view(db, roster, user),
            "shift_wishes": await duty_shift_wishes.helper_banner(db, event, roster, user)}


async def overview(db, limit: int) -> dict:
    """Der Überblick (``duty_roster.overview``) mit der Zahl der Wünsche, die bei der Leitung liegen."""
    data = await duty_roster.overview(db, limit=limit)
    counts = await open_counts(db, [row["roster"]["id"] for row in data["events"] if row.get("roster")])
    for row in data["events"]:
        if row.get("roster"):
            row["roster"]["requests_open"] = counts.get(row["roster"]["id"], 0)
    return data


async def publish(db, event: dict, expected, me: dict) -> dict:
    """Veröffentlichen (``duty_roster.publish``); danach sind die offenen Wünsche zu weggefallenen oder an eine andere Person
    gegangenen Blöcken erledigt."""
    sent = await duty_roster.publish(db, event, expected, me)
    gone = sent.pop("gone_shift_ids", [])
    await close_for_shifts(db, sent.pop("roster_id"), gone, event=event)
    return sent


# ---------------------------------------------------------------- Rund um Plan und Konto

OBSOLETE_TITLE = "Dein Wunsch hat sich erledigt, weil sich der Plan geändert hat"


async def _close_obsolete(db, query: dict, *, events: dict[str, dict] | None = None, tell: bool = True) -> int:
    """Offene Wünsche, die sich durch eine Änderung am Plan erledigt haben: ``obsolete`` - und die Person erfährt es (Review #2635),
    außer ``tell`` ist aus (Absage: die Nachricht „Dienst entfällt“ sagt es schon)."""
    rows = await db.duty_requests.find({**query, "open": True}, {"_id": 0}).to_list(LIST_MAX)
    closed = 0
    for row in rows:
        result = await db.duty_requests.update_one({"id": row["id"], "open": True},
                                                   {"$set": {"status": OBSOLETE, "updated_at": now_utc().isoformat()}, "$unset": {"open": ""}})
        if not int(getattr(result, "modified_count", 0) or 0):
            continue
        closed += 1
        event = (events or {}).get(row["event_id"]) or await db.events.find_one({"id": row["event_id"]}, {"_id": 0, "id": 1, "name": 1, "slug": 1})
        if not tell or not event:
            continue
        roster = await db.duty_rosters.find_one({"id": row["roster_id"]}, {"_id": 0}) or {}
        line = duty_roster._shift_line(row.get("block") or {}, _areas(roster))
        await _tell(db, event, row.get("user_id"), OBSOLETE_TITLE, f"{KINDS.get(row['kind'], 'Wunsch')} · {line}.",
                    f"duty-request:{row['id']}:obsolete:{row.get('user_id')}")
    return closed


async def close_for_shifts(db, roster_id: str, shift_ids: list[str], *, event: dict | None = None) -> int:
    """Blöcke sind mit „Änderungen veröffentlichen“ weggefallen oder an eine andere Person gegangen: ihre offenen Wünsche (auch als
    Tausch-Ziel) sind erledigt - die Person bekommt eine Nachricht."""
    if not shift_ids:
        return 0
    return await _close_obsolete(db, {"roster_id": roster_id, "$or": [{"shift_id": {"$in": shift_ids}}, {"wish.swap_shift_id": {"$in": shift_ids}}]},
                                 events={event["id"]: event} if event else None)


async def forget_event(db, event_id: str) -> None:
    await db.duty_requests.delete_many({"event_id": event_id})


async def scrub_person(db, user_id: str) -> None:
    """Kontolöschung: eigene Wünsche gehen samt Begründung; als Tausch-Ziel fällt die Kennung heraus, ein offener Tausch ist erledigt."""
    await db.duty_requests.delete_many({"user_id": user_id})
    # Die anfragende Person erfährt, dass sich ihr Tausch erledigt hat (Review #2635).
    await _close_obsolete(db, {"swap_user_id": user_id})
    await db.duty_requests.update_many({"swap_user_id": user_id}, {"$set": {"swap_user_id": None}})
    await db.duty_requests.update_many({"decided_by": user_id}, {"$set": {"decided_by": None}})


async def purge_reasons(db, now: datetime | None = None) -> int:
    """Frist (``DATA_PROTECTION.md``): ``REASON_KEEP_DAYS`` Tage nach dem Ende des Blocks fallen Begründung und Antwort weg; ein
    noch offener Wunsch ist dann erledigt. Der Wunsch selbst (Art, Stand, Kennungen) bleibt für das Protokoll des Plans."""
    cutoff = ((now or now_utc()) - timedelta(days=REASON_KEEP_DAYS)).isoformat()
    stamp = (now or now_utc()).isoformat()
    closed = await db.duty_requests.update_many({"block.end_at": {"$lt": cutoff}, "open": True},
                                                {"$set": {"status": OBSOLETE, "updated_at": stamp}, "$unset": {"open": ""}})
    due = {"block.end_at": {"$lt": cutoff}, "reasons_cleared_at": None, "$or": [{"reason": {"$ne": ""}}, {"answer": {"$ne": ""}}]}
    answered = [row["id"] for row in await db.duty_requests.find({**due, "answer": {"$nin": ["", None]}}, {"_id": 0, "id": 1}).to_list(LIST_MAX)]
    cleared = await db.duty_requests.update_many(due, {"$set": {"reason": "", "answer": "", "reasons_cleared_at": stamp}})
    # Die Antwort der Leitung steht auch in der Glocke der Person - dort fällt sie mit derselben Frist weg (Review #2635). Ein schon
    # zugestellter Push lässt sich nicht zurückholen.
    for request_id in answered:
        query = {"kind": KIND, "meta.dedupe_key": {"$regex": f"^duty-request:{re.escape(request_id)}:"}, "body": {"$regex": re.escape(ANSWER_MARK)}}
        for note in await db.notifications.find(query, {"_id": 0, "id": 1, "body": 1}).to_list(20):
            await db.notifications.update_one({"id": note["id"]}, {"$set": {"body": note["body"].split(ANSWER_MARK)[0].rstrip()}})
    return int(getattr(closed, "modified_count", 0) or 0) + int(getattr(cleared, "modified_count", 0) or 0)


async def export_rows(db, user_id: str) -> list[dict]:
    """Auskunft: eigene Wünsche mit Begründung und Antwort; als Tausch-Ziel nur Art, Stand und der eigene Block - nie die
    Begründung oder Kennung der anderen Person."""
    out: list[dict] = []
    for row in await db.duty_requests.find({"$or": [{"user_id": user_id}, {"swap_user_id": user_id}]}, {"_id": 0}).to_list(LIST_MAX):
        if row.get("user_id") == user_id:
            out.append({"role": "requester", "id": row["id"], "event_id": row.get("event_id"), "shift_id": row.get("shift_id"),
                        "kind": row.get("kind"), "status": row.get("status"), "reason": row.get("reason") or "", "answer": row.get("answer") or "",
                        "wish": {key: value for key, value in (row.get("wish") or {}).items()}, "block": row.get("block"),
                        "created_at": row.get("created_at"), "decided_at": row.get("decided_at")})
        else:
            out.append({"role": "swap_partner", "id": row["id"], "event_id": row.get("event_id"),
                        "shift_id": (row.get("wish") or {}).get("swap_shift_id"), "kind": row.get("kind"), "status": row.get("status"),
                        "block": row.get("swap_block"), "created_at": row.get("created_at"), "answered_at": row.get("partner_answered_at")})
    return sorted(out, key=lambda row: (row.get("created_at") or "", row["id"]))
