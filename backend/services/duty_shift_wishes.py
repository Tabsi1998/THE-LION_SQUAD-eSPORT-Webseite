"""Schicht-Wünsche der Helfer (#2718): Die Leitung fragt für ausgewählte Tage ab, wer wann kann - Helfer tippen je Tag eine Schicht
des Events, „ganzer Tag“ oder „kann nicht“, dazu eine kurze Notiz. Das Raster zeigt die Wünsche beim Einteilen; die Leitung
entscheidet, ein Wunsch sperrt nie.

Datenmodell:

- ``duty_shift_wishes`` - je Plan, Tag und Person ein Dokument: ``choice`` (Kennung einer Schicht, ``all``, ``cannot`` oder ``None``,
  solange offen), ``note`` (≤ ``NOTE_MAX`` Zeichen), ``invited_at``/``answered_at``. Eindeutig je ``roster_id``, ``user_id`` und
  ``event_day`` - so steht auch fest, wer eingeladen ist.
- ``duty_rosters.wish_round`` - die letzte Abfrage: Kennung, Frist (``deadline_at``, Ende des gewählten Wiener Tages), Mail ja/nein,
  wer und wann, ``closed_at`` (vorzeitig beendet).

Eingeladen werden (entschieden, einfach): alle bisher Eingeteilten dieses Plans, Personen aus der Personensuche und/oder alle
veröffentlicht Eingeteilten eines früheren Dienstplans - je Abfrage frei kombinierbar, höchstens ``INVITE_MAX`` Personen. Die
Nachricht geht in Glocke und Push (Thema „Dienstplan“), die Mail nur mit Haken. Je Abfrage und Person einmal.

Datenschutz: Wünsche und Notizen sieht nur die Leitung (und die Person selbst). ``REASON_KEEP_DAYS`` Tage nach dem Tag fallen sie
ganz weg (Job ``ops_retention``) - wie Grund und Antwort der Änderungswünsche. Mit dem Konto und dem Event gehen sie ebenfalls.
Im Protokoll stehen nur Kennungen und Zahlen.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

from models import new_id, now_utc
from services import duty_roster, duty_shift_defs, duty_time
from services.date_text import as_utc, format_date
from services.duty_roster import DutyError
from services.log_safe import log_safe

logger = logging.getLogger("tls.duty_shift_wishes")

ALL = "all"
CANNOT = "cannot"
CHOICE_LABELS = {ALL: "Ganzer Tag", CANNOT: "Kann nicht"}
NOTE_MAX = 200
INVITE_MAX = 300
LIST_MAX = 20000
REASON_KEEP_DAYS = 30
TEMPLATE = "duty_shift_wishes"
CLOSED = "Die Frist für die Schicht-Wünsche ist vorbei – sprich bei Bedarf direkt mit der Leitung."


def _clean_note(value) -> str:
    return " ".join(str(value or "").split())[:NOTE_MAX]


def path_for(event: dict) -> str:
    """Der Link in Glocke, Push und Mail - die Website leitet ``/dienst/<event>/wuensche`` auf die Abfrage weiter."""
    return f"/dienst/{event.get('slug') or event['id']}/wuensche"


def page_path(event: dict) -> str:
    return f"/events/{event.get('slug') or event['id']}/dienst/wuensche"


def _until(rows: list[dict], roster: dict | None) -> datetime | None:
    """Die Frist einer Person (Review #2718): je Person am Eintrag (``invited_until``), auf allen ihren Tagen gleich. Einträge aus der
    Zeit davor nehmen die Frist der letzten Abfrage."""
    stamps = [as_utc(row.get("invited_until")) for row in rows if row.get("invited_until")]
    if stamps:
        return max(stamp for stamp in stamps if stamp)
    current = (roster or {}).get("wish_round") or {}
    return as_utc(current.get("closed_at")) or as_utc(current.get("deadline_at"))


def person_open(rows: list[dict], roster: dict | None, now: datetime | None = None) -> bool:
    until = _until(rows, roster) if rows else None
    return bool(until and until > (now or now_utc()))


def _by_person(rows: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for row in rows:
        if row.get("user_id"):
            out.setdefault(row["user_id"], []).append(row)
    return out


def _choice_label(choice, defs_names: dict[str, str]) -> str | None:
    if not choice:
        return None
    return CHOICE_LABELS.get(choice) or defs_names.get(choice) or "Schicht gibt es nicht mehr"


# ---------------------------------------------------------------- Leitung

async def roster_rows(db, roster: dict) -> list[dict]:
    if not roster.get("id"):
        return []
    return await db.duty_shift_wishes.find({"roster_id": roster["id"]}, {"_id": 0}).to_list(LIST_MAX)


def lead_view(roster: dict, wishes: list[dict], names: dict[str, str], days: list[dict]) -> dict:
    """Für die Seite der Leitung: die letzte Abfrage, wie viele eingeladen sind und geantwortet haben, und je Tag und Person der
    Wunsch mit Notiz."""
    current = roster.get("wish_round") or None
    defs_names = duty_shift_defs.names(roster)
    order = {day["date"]: index for index, day in enumerate(days)}
    invited = {row["user_id"] for row in wishes if row.get("user_id")}
    answered = {row["user_id"] for row in wishes if row.get("user_id") and row.get("answered_at")}
    # Die Frist gilt je Person (Review #2718): offen ist die Abfrage, solange noch jemand antworten darf - bis zur spätesten Frist.
    people = _by_person(wishes)
    untils = {user_id: _until(own, roster) for user_id, own in people.items()}
    now = now_utc()
    open_untils = [until for until in untils.values() if until and until > now]
    rows = [{"user_id": row["user_id"], "name": names.get(row["user_id"]) or "Unbekannt", "event_day": row.get("event_day"),
             "choice": row.get("choice"), "choice_label": _choice_label(row.get("choice"), defs_names), "note": row.get("note") or "",
             "answered_at": row.get("answered_at"),
             "until": untils[row["user_id"]].isoformat() if untils.get(row["user_id"]) else None} for row in wishes if row.get("user_id")]
    return {
        "round": None if not current else {**{key: current.get(key) for key in ("id", "mail", "created_at", "closed_at")},
                                           "deadline_at": max(open_untils).isoformat() if open_untils else current.get("deadline_at"),
                                           "open": bool(open_untils), "open_people": len(open_untils)},
        "days": sorted({row["event_day"] for row in rows if row.get("event_day")}, key=lambda value: (order.get(value, 99), value)),
        "invited": len(invited), "answered": len(answered),
        "rows": sorted(rows, key=lambda row: (order.get(row["event_day"], 99), row["event_day"] or "", row["name"].casefold(), row["user_id"])),
    }


def wish_hints(shifts: list[dict], wishes: list[dict], names: dict[str, str], areas: dict[str, dict],
               shift_names: dict[str, str]) -> list[dict]:
    """Eingeteilt an einem Tag, für den die Person „kann nicht“ gesagt hat - ein Hinweis, nie eine Sperre."""
    from services import duty_checks

    cannot = {(row.get("user_id"), row.get("event_day")) for row in wishes if row.get("choice") == CANNOT}
    per: dict[tuple[str, str], list[dict]] = {}
    for shift in shifts:
        key = (shift.get("user_id"), shift.get("event_day"))
        if shift.get("kind", "duty") == "duty" and key in cannot:
            per.setdefault(key, []).append(shift)
    hints = []
    for (user_id, day_date), rows in per.items():
        rows = sorted(rows, key=lambda row: row.get("start_at") or "")
        lines = "; ".join(duty_roster._shift_line(row, areas, shift_names) for row in rows)
        hints.append({"code": "wish_cannot", "level": duty_checks.WARN, "user_id": user_id, "event_day": day_date,
                      "shift_ids": [row["id"] for row in rows],
                      "text": f"{names.get(user_id) or 'Jemand'} hat bei den Schicht-Wünschen für diesen Tag „kann nicht“ angegeben – "
                              f"eingeteilt: {lines}."})
    return sorted(hints, key=lambda hint: (hint["event_day"] or "", hint["text"].casefold()))


async def decorate_admin_view(db, roster: dict, view: dict) -> dict:
    """Die Seite der Leitung (``duty_roster.admin_view``) mit den Schicht-Wünschen: ``shift_wishes`` und der Hinweis „kann nicht“
    (nach den Lücken durch gelöschte Konten, vor den übrigen Hinweisen) samt Punkt am Block."""
    wishes = await roster_rows(db, roster)
    names = {person["id"]: person["name"] for person in view.get("people") or []}
    missing = {row.get("user_id") for row in wishes} - set(names)
    names |= {uid: person["name"] for uid, person in (await duty_roster._people(db, missing)).items()}
    days = (view.get("event") or {}).get("days") or []
    areas = {area["id"]: area for area in duty_roster._areas_by_id_list(roster)}
    hints = wish_hints(view.get("shifts") or [], wishes, names, areas, duty_shift_defs.names(roster))
    marks = {shift_id for hint in hints for shift_id in hint["shift_ids"]}
    current = list(view.get("hints") or [])
    lead = 0
    while lead < len(current) and current[lead].get("code") == "vacated":
        lead += 1
    shifts = [{**shift, "hints": [*shift.get("hints", []), "wish_cannot"]} if shift["id"] in marks and "wish_cannot" not in shift.get("hints", [])
              else shift for shift in view.get("shifts") or []]
    return {**view, "shifts": shifts, "hints": [*current[:lead], *hints, *current[lead:]],
            "shift_wishes": lead_view(roster, wishes, names, days)}


async def has_duty_or_invite(db, user: dict | None, now: datetime | None = None) -> bool:
    """Merker ``has_duty_roster``: ein veröffentlichter Dienst (``duty_roster.has_published_duty``) oder eine laufende Abfrage der
    Schicht-Wünsche an die Person oder ein Bereich als Ansprechperson - dann führt „Mein Dienst“ dorthin, auch ohne eingeteilten Dienst."""
    if await duty_roster.has_published_duty(db, user, now):
        return True
    # Ansprechperson ohne eigenen Dienst (QA TAB-314): „Mein Dienst“ führt zu „Geleistet“.
    if await duty_roster.my_contact_rows(db, user, now):
        return True
    return bool(user and await open_rows(db, user, now))


def _deadline(value, days: list[dict], now: datetime) -> datetime:
    """Die Frist: das Ende des gewählten Wiener Tages - nicht vor heute und nicht nach dem letzten Tag des Plans."""
    text = str(value or "").strip()
    try:
        chosen = date.fromisoformat(text)
    except ValueError:
        raise DutyError(400, "Bitte eine Frist wählen (Datum).") from None
    today = now.astimezone(duty_time.VIENNA).date()
    if chosen < today:
        raise DutyError(400, "Die Frist liegt in der Vergangenheit.")
    last = max((date.fromisoformat(day["date"]) for day in days), default=today)
    if chosen > last:
        raise DutyError(400, "Die Frist liegt nach dem letzten Tag des Plans.")
    return duty_time._local(chosen + timedelta(days=1), (0, 0))


async def _invitees(db, event: dict, roster: dict, raw: dict) -> list[str]:
    ids: set[str] = set()
    if raw.get("include_assigned"):
        rows = await db.duty_shifts.find({"roster_id": roster["id"], "removed": {"$ne": True}, "user_id": {"$ne": None}},
                                         {"_id": 0, "user_id": 1}).to_list(duty_roster.SHIFT_MAX + 50)
        ids |= {row["user_id"] for row in rows if row.get("user_id")}
    ids |= {str(uid) for uid in raw.get("user_ids") or [] if uid}
    source = str(raw.get("from_event_id") or "").strip()
    if source:
        other = await db.duty_rosters.find_one({"event_id": source, "published_version": {"$ne": None}}, {"_id": 0, "id": 1})
        if not other or source == event["id"]:
            raise DutyError(400, "Diesen früheren Dienstplan gibt es nicht (veröffentlicht).")
        rows = await db.duty_shifts.find({"roster_id": other["id"], "published.user_id": {"$ne": None}},
                                         {"_id": 0, "published.user_id": 1}).to_list(duty_roster.SHIFT_MAX + 50)
        ids |= {(row.get("published") or {}).get("user_id") for row in rows if (row.get("published") or {}).get("user_id")}
    if not ids:
        raise DutyError(400, "Bitte mindestens eine Person einladen.")
    if len(ids) > INVITE_MAX:
        raise DutyError(400, f"Höchstens {INVITE_MAX} Personen auf einmal.")
    active = await db.users.find({"id": {"$in": sorted(ids)}, "is_active": {"$ne": False}, "is_banned": {"$ne": True}, "anonymized_at": None},
                                 {"_id": 0, "id": 1}).to_list(len(ids))
    out = sorted(row["id"] for row in active)
    if not out:
        raise DutyError(400, "Diese Personen gibt es nicht (mehr).")
    return out


async def ask(db, event: dict, me: dict, raw: dict, now: datetime | None = None) -> dict:
    """„Schicht-Wünsche abfragen“: Einladungen für die gewählten Tage anlegen (vorhandene Antworten bleiben), Frist setzen und alle
    Eingeladenen dieser Abfrage benachrichtigen. Antwort: wie viele Personen eingeladen wurden und wie viele davon neu sind."""
    current = now or now_utc()
    if event.get("status") == "cancelled":
        raise DutyError(409, "Das Event ist abgesagt.")
    async with duty_roster._Locked(db, event):
        roster = await duty_roster.load_roster(db, event)
        defs = duty_shift_defs.defs_of(roster)
        if not roster.get("id") or not defs:
            raise DutyError(409, "Lege zuerst Schichten an – danach können die Helfer sagen, welche ihnen passt.")
        days = duty_roster.plan_days(event, roster)
        known = {day["date"] for day in days}
        wanted = sorted({str(value).strip() for value in raw.get("days") or [] if str(value or "").strip()})
        if not wanted:
            raise DutyError(400, "Bitte mindestens einen Tag wählen.")
        if any(value not in known for value in wanted):
            raise DutyError(400, "Diesen Tag gibt es im Plan nicht.")
        deadline = _deadline(raw.get("deadline"), days, current)
        people = await _invitees(db, event, roster, raw)
        stamp = current.isoformat()
        existing: dict[str, list[dict]] = {}
        for row in await db.duty_shift_wishes.find({"roster_id": roster["id"], "user_id": {"$in": people}}, {"_id": 0}).to_list(LIST_MAX):
            existing.setdefault(row["user_id"], []).append(row)
        # Je Person: neue Tage (Einladung), längere Frist („Mehr Zeit …“) oder - noch offen und ohne Antwort - eine Erinnerung.
        # Die Frist wird nur länger; wer nicht in dieser Abfrage steht, behält Frist und Stand.
        asked: list[str] = []
        extended: dict[str, datetime] = {}
        for user_id in people:
            before = existing.get(user_id) or []
            old_until = _until(before, roster) if before else None
            new_until = max(old_until, deadline) if old_until else deadline
            fresh = False
            for day_date in wanted:
                result = await db.duty_shift_wishes.update_one(
                    {"roster_id": roster["id"], "user_id": user_id, "event_day": day_date},
                    {"$setOnInsert": {"id": new_id(), "event_id": event["id"], "choice": None, "note": "", "invited_at": stamp,
                                      "invited_by": me["id"], "answered_at": None, "updated_at": stamp}},
                    upsert=True)
                fresh = fresh or getattr(result, "upserted_id", None) is not None
            await db.duty_shift_wishes.update_many({"roster_id": roster["id"], "user_id": user_id},
                                                   {"$set": {"invited_until": new_until.isoformat()}})
            if fresh:
                asked.append(user_id)
            elif old_until and new_until > old_until:
                extended[user_id] = new_until
            elif new_until > current and not all(row.get("choice") for row in before):
                asked.append(user_id)
        wish_round = {"id": new_id(), "deadline_at": deadline.isoformat(), "mail": bool(raw.get("mail")), "created_at": stamp,
                      "created_by": me["id"], "closed_at": None}
        await db.duty_rosters.update_one({"id": roster["id"]}, {"$set": {"wish_round": wish_round}})
    await duty_roster._audit(db, "duty.shift_wishes.ask", me, event, {"round_id": wish_round["id"], "invited": len(people),
                                                                      "asked": len(asked), "extended": len(extended), "days": wanted})
    roster = {**roster, "wish_round": wish_round}
    sent = await _notify(db, event, roster, asked, wanted, deadline)
    longer = await _notify_longer(db, event, roster, extended)
    return {"invited": len(people), "new": len([uid for uid in asked if uid not in existing]), "extended": len(extended),
            "notified": sent["notified"] + longer, "mails": sent["mails"]}


def _day_text(value: datetime) -> str:
    """Die Frist ist das Ende des gewählten Tages - genannt wird der Tag selbst („Mi 9. Dezember“)."""
    return format_date(value - timedelta(minutes=1), relative=False)


async def _notify(db, event: dict, roster: dict, people: list[str], wanted: list[str], deadline: datetime) -> dict:
    """Glocke und Push (Thema „Dienstplan“) an jede eingeladene Person; die Mail nur, wenn die Leitung sie angehakt hat. Je Abfrage
    und Person einmal. Genannt wird die eigene Frist der Person (die längere, wenn sie schon gefragt war)."""
    from services.notification_preferences import send_user_template
    from services.user_notifications import build_public_url, create_user_notification

    name = event.get("name") or "Event"
    path = path_for(event)
    url = await build_public_url(path)
    day_text = ", ".join(format_date(duty_time._local(date.fromisoformat(value), (12, 0)), relative=False) for value in wanted)
    notified = mails = 0
    users = {user["id"]: user for user in await duty_roster._recipients(db, people)}
    untils = await _untils(db, roster, people)
    for user_id in people:
        user = users.get(user_id)
        if not user:
            continue
        until = _day_text(untils.get(user_id) or deadline)
        body = f"Sag bis {until}, welche Schicht dir passt: {day_text}. Die Leitung teilt danach ein."
        key = f"duty-wishes:{roster['id']}:{roster['wish_round']['id']}:{user_id}"
        meta = {"category": duty_roster.CATEGORY, "event_id": event["id"], "dedupe_key": key, "unique_dedupe": True, "importance": "important"}
        try:
            doc = await create_user_notification(user_id, f"{name}: Schicht-Wünsche", body, path, kind="duty_roster", meta=meta)
            notified += 1 if doc else 0
        except Exception:
            logger.warning("Schicht-Wünsche %s: Nachricht an %s nicht angelegt", log_safe(event["id"]), log_safe(user_id), exc_info=True)
        if not roster["wish_round"].get("mail"):
            continue
        try:
            result = await send_user_template(user, TEMPLATE, duty_roster.CATEGORY, never_collect=True, dedupe_key=key,
                                              display_name=user.get("display_name") or user.get("username") or "", event_name=name,
                                              days=day_text, deadline=until, url=url)
            mails += 1 if result.get("ok") and not result.get("skipped") else 0
        except Exception:
            logger.warning("Schicht-Wünsche %s: Mail an %s nicht eingereiht", log_safe(event["id"]), log_safe(user_id), exc_info=True)
    return {"notified": notified, "mails": mails}


async def _notify_longer(db, event: dict, roster: dict, extended: dict[str, datetime]) -> int:
    """„Mehr Zeit für deine Schicht-Wünsche“ (Review #2718): kurz in Glocke und Push, je Person und neuer Frist einmal."""
    from services.user_notifications import create_user_notification

    name = event.get("name") or "Event"
    notified = 0
    active = {user["id"] for user in await duty_roster._recipients(db, extended)}
    for user_id, until in sorted(extended.items()):
        if user_id not in active:
            continue
        key = f"duty-wishes-longer:{roster['id']}:{user_id}:{until.isoformat()}"
        meta = {"category": duty_roster.CATEGORY, "event_id": event["id"], "dedupe_key": key, "unique_dedupe": True}
        try:
            doc = await create_user_notification(user_id, f"{name}: Mehr Zeit für deine Schicht-Wünsche",
                                                 f"Du kannst deine Schicht-Wünsche jetzt bis {_day_text(until)} abgeben oder ändern.",
                                                 path_for(event), kind="duty_roster", meta=meta)
            notified += 1 if doc else 0
        except Exception:
            logger.warning("Schicht-Wünsche %s: Nachricht an %s nicht angelegt", log_safe(event["id"]), log_safe(user_id), exc_info=True)
    return notified


async def _untils(db, roster: dict, people: list[str]) -> dict[str, datetime]:
    rows = await db.duty_shift_wishes.find({"roster_id": roster["id"], "user_id": {"$in": list(people)}},
                                           {"_id": 0, "user_id": 1, "invited_until": 1}).to_list(LIST_MAX)
    out: dict[str, list[dict]] = {}
    for row in rows:
        out.setdefault(row["user_id"], []).append(row)
    return {user_id: _until(own, roster) for user_id, own in out.items()}


async def close(db, event: dict, me: dict, now: datetime | None = None) -> None:
    """Die Abfrage vorzeitig beenden - für alle, die gerade antworten dürften; die abgegebenen Wünsche bleiben sichtbar. Wer danach
    neu gefragt wird, bekommt seine eigene Frist (Review #2718)."""
    current = now or now_utc()
    roster = await duty_roster.load_roster(db, event)
    rows = await roster_rows(db, roster)
    open_people = [user_id for user_id, own in _by_person(rows).items() if person_open(own, roster, current)]
    if not open_people:
        raise DutyError(409, "Es läuft keine Abfrage.")
    stamp = current.isoformat()
    await db.duty_shift_wishes.update_many({"roster_id": roster["id"], "user_id": {"$in": open_people}}, {"$set": {"invited_until": stamp}})
    await db.duty_rosters.update_one({"id": roster["id"]}, {"$set": {"wish_round.closed_at": stamp}})
    await duty_roster._audit(db, "duty.shift_wishes.close", me, event, {"round_id": (roster.get("wish_round") or {}).get("id"),
                                                                       "people": len(open_people)})


async def sources(db, event: dict, limit: int = 30) -> list[dict]:
    """Frühere Dienstpläne (veröffentlicht) zum Einladen - die jüngsten zuerst, mit der Zahl der Eingeteilten."""
    rosters = await db.duty_rosters.find({"published_version": {"$ne": None}, "event_id": {"$ne": event["id"]}},
                                         {"_id": 0, "id": 1, "event_id": 1, "published_at": 1}).to_list(500)
    rosters = sorted(rosters, key=lambda row: row.get("published_at") or "", reverse=True)[:limit]
    if not rosters:
        return []
    events = {row["id"]: row for row in await db.events.find({"id": {"$in": [row["event_id"] for row in rosters]}},
                                                             {"_id": 0, "id": 1, "name": 1, "start_date": 1}).to_list(len(rosters))}
    out = []
    for roster in rosters:
        other = events.get(roster["event_id"])
        if not other:
            continue
        rows = await db.duty_shifts.find({"roster_id": roster["id"], "published.user_id": {"$ne": None}},
                                         {"_id": 0, "published.user_id": 1}).to_list(duty_roster.SHIFT_MAX + 50)
        people = len({(row.get("published") or {}).get("user_id") for row in rows} - {None})
        if people:
            out.append({"event_id": other["id"], "name": other.get("name") or "Event", "start_date": other.get("start_date"), "people": people})
    return out


# ---------------------------------------------------------------- Helfer

async def _own_rows(db, roster: dict, user_id: str) -> list[dict]:
    return await db.duty_shift_wishes.find({"roster_id": roster["id"], "user_id": user_id}, {"_id": 0}).to_list(100)


async def helper_view(db, event: dict, user: dict | None, now: datetime | None = None) -> dict:
    """Die Abfrage für die eingeladene Person: je Tag die Schichten des Events, „ganzer Tag“, „kann nicht“ und die eigene Antwort.
    Wer nicht eingeladen ist, bekommt 404 wie ohne Abfrage."""
    if not user:
        raise DutyError(404, duty_roster.NOT_FOUND)
    roster = await db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0})
    if not roster:
        raise DutyError(404, duty_roster.NOT_FOUND)
    rows = await _own_rows(db, roster, user["id"])
    if not rows:
        raise DutyError(404, duty_roster.NOT_FOUND)
    days = duty_roster.plan_days(event, roster)
    defs = duty_shift_defs.defs_of(roster)
    by_day = {row["event_day"]: row for row in rows}
    varies = any(area.get("shift_overrides") for area in roster.get("areas") or [])
    out_days = []
    for day in days + [{"date": value, "title": "", "kind": "event"} for value in sorted(set(by_day) - {day["date"] for day in days})]:
        row = by_day.get(day["date"])
        if not row:
            continue
        options = [{"key": defn["id"], "label": defn["name"], "time": f"{defn['start']}–{defn['end']}"}
                   for defn in duty_shift_defs.day_defs(days, defs, day["date"])]
        options += [{"key": ALL, "label": CHOICE_LABELS[ALL], "time": None}, {"key": CANNOT, "label": CHOICE_LABELS[CANNOT], "time": None}]
        out_days.append({"date": day["date"], "title": day.get("title") or "", "kind": day.get("kind") or "event", "options": options,
                         "choice": row.get("choice"), "note": row.get("note") or "", "answered_at": row.get("answered_at")})
    until = _until(rows, roster)
    assigned = bool(roster.get("published_version") is not None and await db.duty_shifts.find_one(
        {"roster_id": roster["id"], "published.user_id": user["id"]}, {"_id": 1}))
    return {
        "event": {"id": event["id"], "name": event.get("name") or "Event", "slug": event.get("slug"),
                  "cancelled": event.get("status") == "cancelled"},
        # Die eigene Frist der Person (Review #2718) - eine Abfrage an andere ändert sie nicht.
        "deadline_at": until.isoformat() if until else None, "closed_at": None,
        "open": person_open(rows, roster, now) and event.get("status") != "cancelled",
        "varies": varies, "note_max": NOTE_MAX, "assigned": assigned, "days": out_days,
    }


async def answer(db, event: dict, user: dict, answers: list[dict], now: datetime | None = None) -> int:
    """Die eigenen Wünsche speichern - je Tag eine Wahl (oder leer) und eine Notiz. Nur eingeladene Tage, nur vor der Frist."""
    current = now or now_utc()
    if event.get("status") == "cancelled":
        raise DutyError(409, "Das Event ist abgesagt.")
    async with duty_roster._Locked(db, event):
        roster = await db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0})
        rows = await _own_rows(db, roster, user["id"]) if roster else []
        if not rows:
            raise DutyError(404, duty_roster.NOT_FOUND)
        if not person_open(rows, roster, current):
            raise DutyError(409, CLOSED)
        by_day = {row["event_day"]: row for row in rows}
        days = duty_roster.plan_days(event, roster)
        defs = duty_shift_defs.defs_of(roster)
        changes: list[tuple[dict, dict]] = []
        for raw in answers or []:
            raw = raw if isinstance(raw, dict) else {}
            row = by_day.get(str(raw.get("event_day") or ""))
            if not row:
                raise DutyError(400, "Für diesen Tag bist du nicht gefragt.")
            choice = raw.get("choice") or None
            allowed = {defn["id"] for defn in duty_shift_defs.day_defs(days, defs, row["event_day"])} | {ALL, CANNOT}
            if choice and choice not in allowed:
                raise DutyError(400, "Diese Schicht gibt es an diesem Tag nicht.")
            note = _clean_note(raw.get("note"))
            changes.append((row, {"choice": choice, "note": note}))
        stamp = current.isoformat()
        for row, values in changes:
            if (row.get("choice"), row.get("note") or "") == (values["choice"], values["note"]):
                continue
            await db.duty_shift_wishes.update_one({"id": row["id"]}, {"$set": {
                **values, "answered_at": stamp if values["choice"] else None, "updated_at": stamp}})
    await duty_roster._audit(db, "duty.shift_wishes.answer", user, event, {"days": len(changes)})
    return len(changes)


async def helper_banner(db, event: dict, roster: dict, user: dict, now: datetime | None = None) -> dict | None:
    """Für „Mein Dienst“: Ist die Person zu einer laufenden Abfrage eingeladen? Mit Frist und ob sie schon geantwortet hat."""
    if not roster or not roster.get("id"):
        return None
    rows = await _own_rows(db, roster, user["id"])
    if not rows or not person_open(rows, roster, now):
        return None
    return {"deadline_at": _until(rows, roster).isoformat(), "answered": all(row.get("choice") for row in rows),
            "url": page_path(event)}


async def open_rows(db, user: dict, now: datetime | None = None) -> list[dict]:
    """Für die Dienst-Übersicht: je Event mit laufender Abfrage, zu der die Person eingeladen ist, eine Zeile."""
    if not user or not user.get("id"):
        return []
    current = now or now_utc()
    today = current.astimezone(duty_time.VIENNA).date().isoformat()
    rows = await db.duty_shift_wishes.find({"user_id": user["id"], "event_day": {"$gte": today}},
                                           {"_id": 0, "roster_id": 1, "event_id": 1, "choice": 1, "invited_until": 1}).to_list(500)
    if not rows:
        return []
    by_roster: dict[str, list[dict]] = {}
    for row in rows:
        by_roster.setdefault(row["roster_id"], []).append(row)
    rosters = await db.duty_rosters.find({"id": {"$in": sorted(by_roster)}}, {"_id": 0, "id": 1, "event_id": 1, "wish_round": 1}).to_list(len(by_roster))
    # Die eigene Frist der Person (Review #2718).
    open_ones = [roster for roster in rosters if person_open(by_roster[roster["id"]], roster, current)]
    if not open_ones:
        return []
    events = {row["id"]: row for row in await db.events.find({"id": {"$in": [roster["event_id"] for roster in open_ones]}, "status": {"$ne": "cancelled"}},
                                                             {"_id": 0, "id": 1, "name": 1, "slug": 1}).to_list(len(open_ones))}
    out = []
    for roster in open_ones:
        event = events.get(roster["event_id"])
        if not event:
            continue
        own = by_roster[roster["id"]]
        out.append({"kind": "shift_wishes", "id": event["id"], "title": event.get("name") or "Event", "slug": event.get("slug"),
                    "url": page_path(event), "deadline_at": _until(own, roster).isoformat(), "days": len(own),
                    "answered": all(row.get("choice") for row in own)})
    return sorted(out, key=lambda row: (row["deadline_at"] or "", row["title"]))


# ---------------------------------------------------------------- Datenschutz

async def scrub_person(db, user_id: str) -> None:
    """Kontolöschung: alle eigenen Wünsche samt Notizen gehen; als einladende Leitung fällt die Kennung heraus."""
    await db.duty_shift_wishes.delete_many({"user_id": user_id})
    await db.duty_shift_wishes.update_many({"invited_by": user_id}, {"$set": {"invited_by": None}})


async def export_rows(db, user_id: str) -> list[dict]:
    """Auskunft: die eigenen Wünsche - Event, Tag, Wahl, Notiz und wann."""
    rows = await db.duty_shift_wishes.find({"user_id": user_id}, {"_id": 0}).to_list(LIST_MAX)
    return sorted(({key: row.get(key) for key in ("id", "event_id", "event_day", "choice", "note", "invited_at", "answered_at")}
                   for row in rows), key=lambda row: (row.get("event_day") or "", row["id"]))


async def purge(db, now: datetime | None = None) -> int:
    """Frist (``DATA_PROTECTION.md``): ``REASON_KEEP_DAYS`` Tage nach dem Tag fallen Wunsch und Notiz ganz weg - gezählt ab dem Ende
    des Tages in Wien: Ein Wunsch für den 1. März geht ab dem 1. April (Review #2718, L2)."""
    today = (now or now_utc()).astimezone(duty_time.VIENNA).date()
    cutoff = today - timedelta(days=REASON_KEEP_DAYS)
    result = await db.duty_shift_wishes.delete_many({"event_day": {"$lt": cutoff.isoformat()}})
    return int(getattr(result, "deleted_count", 0) or 0)
