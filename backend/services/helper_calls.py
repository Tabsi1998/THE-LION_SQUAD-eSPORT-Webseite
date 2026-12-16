"""Helfer-Aufruf (#1197): fehlen für ein Event noch Helfer, fragt der Vorstand mit einem Knopf alle Mitglieder.

Die Schichten stehen weiter nur im Vereinsmodul (Dolibarr, ``dolibarr_helper_shifts``) - die Website zählt nur, was
dort frei ist, und schickt den Aufruf. Der Vorstand sieht die offenen Schichten über seinen eigenen Weg zur Akte
(dieselbe Ansicht wie unter /mein-bereich/verein/helfen) und sendet je Veranstaltung höchstens einen Aufruf am Tag (Wiener Tag).

- Empfänger: nur aktive Vereinsmitglieder (Mitgliedschaft aktiv oder Ehrenmitglied), nie Gäste oder Community.
  Wer das Thema „Helferdienste“ in den Benachrichtigungen ausschaltet, bekommt nichts (Glocke, Push, Discord).
- „Ich helfe“: die Meldung führt zu /mein-bereich/verein/helfen mit der Veranstaltung oben; angefragt wird über den bestehenden
  Weg, bestätigt wie bisher im Vereinsmodul.
- Erinnerung am Vortag (täglich am Nachmittag): nur an Bestätigte - das Vereinsmodul sagt je Person, welche Dienste
  bestätigt sind. Je Person und Dienst genau einmal.

Dienstplan (#2635, Stufe 4): Hat ein Event der Website einen Dienstplan, kommen seine Lücken dazu - je Bereich und Event-Tag die
Zeiten unter der Mindestbesetzung (im Raster „Lücke“), nur solche, die noch nicht vorbei sind. Die Kennung ist die des Events
(nie eine Zahl - Zahlen sind Veranstaltungen im Vereinsmodul), ``source`` sagt ``plan``. Der Aufruf erreicht alle aktiven Konten,
die das Event sehen dürfen (Bauplan: Helfer gibt es auch in der Community), führt zur Event-Seite und bittet, sich bei der Leitung
zu melden - eingeteilt wird weiter nur im Plan. Entwürfe, abgesagte und vorbei Events rufen nie. Die Veranstaltungen aus dem
Vereinsmodul bleiben, wie sie sind: Website und Vereinsmodul kennen keine gemeinsame Kennung, neue Events plant der Verein im
Dienstplan. Die Erinnerung am Vortag für den Plan schickt ``duty_reminders``.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

from fastapi import HTTPException

from models import new_id, now_utc
from services import dolibarr_helper_shifts, dolibarr_policy, duty_checks, duty_roster, duty_time
from services.date_text import as_utc
from services.private_fields import private_projection

TOPIC = "helper_shifts"
CALL_KIND = "helper_call"
REMINDER_KIND = "helper_reminder"
WEEKDAYS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
PLAN_SOURCE = "plan"
# So viele Zeiten nennt der Text höchstens - der Rest steht als „und N weitere“ (eine Meldung bleibt lesbar).
TEXT_LINES_MAX = 6
# Events, deren Plan nie zum Aufruf führt: noch nicht veröffentlicht, abgesagt, vorbei.
PLAN_SKIPPED_STATUSES = ("draft", "archived", "cancelled", "completed")
PLAN_EVENTS_MAX = 200
RECIPIENTS_MAX = 20000


def _today(today: date | None = None) -> date:
    return today or date.fromisoformat(dolibarr_policy.club_today())


def _clock(value: str) -> str:
    """„09:00“ → „9“, „14:30“ → „14:30“ - so spricht man Uhrzeiten."""
    text = str(value or "").strip()
    if not text:
        return ""
    hour, _, minute = text.partition(":")
    hour = str(int(hour)) if hour.isdigit() else hour
    return hour if minute in ("", "00") else f"{hour}:{minute}"


def shift_line(shift: dict) -> str:
    """„Sa 9–13 Uhr Einlass“."""
    try:
        weekday = WEEKDAYS[date.fromisoformat(str(shift.get("day"))).weekday()]
    except ValueError:
        weekday = ""
    span = "–".join(part for part in (_clock(shift.get("start")), _clock(shift.get("end"))) if part)
    return " ".join(part for part in (weekday, f"{span} Uhr" if span else "", shift.get("label") or "") if part)


def call_text(open_shifts: list[dict], limit: int | None = None) -> str:
    """„Es fehlen noch 3 Helfer: Sa 9–13 Uhr Einlass, So 14–18 Uhr Abbau.“ - mit ``limit`` höchstens so viele Zeiten, dann
    „und 2 weitere“ (gezählt sind trotzdem alle)."""
    missing = sum(int(shift.get("free") or 0) for shift in open_shifts)
    who = "ein Helfer" if missing == 1 else f"{missing} Helfer"
    shown = open_shifts if limit is None else open_shifts[:limit]
    rest = len(open_shifts) - len(shown)
    tail = f" und {rest} weitere" if rest > 0 else ""
    return f"Es {'fehlt' if missing == 1 else 'fehlen'} noch {who}: " + ", ".join(shift_line(shift) for shift in shown) + tail + "."


def _open_shifts(event: dict, today: str) -> list[dict]:
    return [
        {"id": s["id"], "label": s["label"], "day": s["day"], "start": s["start"], "end": s["end"], "free": s["free"]}
        for s in event.get("shifts") or []
        if s.get("free", 0) > 0 and (not s.get("day") or s["day"] >= today)
    ]


async def _last_call(db, event_id, day: date) -> tuple[dict | None, bool]:
    last = await db.helper_calls.find({"event_id": event_id}, {"_id": 0}).sort("sent_at", -1).to_list(1)
    last = last[0] if last else None
    return last, bool(last and last.get("day") == day.isoformat())


def _board_row(event_id, label, first_day, last_day, open_shifts: list[dict], last: dict | None, called_today: bool, **extra) -> dict:
    return {
        "id": event_id, "label": label, "day": first_day, "end_day": last_day,
        "open_shifts": open_shifts, "open_places": sum(s["free"] for s in open_shifts),
        "text": call_text(open_shifts, TEXT_LINES_MAX) if open_shifts else "",
        "last_call_at": (last or {}).get("sent_at"), "last_call_recipients": (last or {}).get("recipients"),
        "called_today": called_today, "can_call": bool(open_shifts) and not called_today, **extra,
    }


def plan_gaps(event: dict, roster: dict, shifts: list[dict], now: datetime) -> list[dict]:
    """Die Lücken im Plan: je Bereich und Event-Tag die Zeiten unter der Mindestbesetzung, die noch nicht vorbei sind - wie der
    Plan sie zeigt (``duty_checks.coverage``, Zustand ``short``), mit so vielen freien Plätzen, wie bis zur Mindestbesetzung fehlen.
    ``shifts`` ohne entfernte Blöcke."""
    days = duty_roster.plan_days(event, roster)
    areas = roster.get("areas") or []
    covered = duty_checks.coverage(areas, shifts, days)
    out = []
    for position, area in enumerate(areas):
        for day_date, segments in sorted((covered.get(area["id"]) or {}).items()):
            for segment in segments:
                end = as_utc(segment.get("end_at"))
                if segment.get("state") != "short" or not segment.get("staffed") or not end or end <= now:
                    continue
                start_clock, end_clock = duty_time.wall_clocks(segment["start_at"], segment["end_at"])
                out.append({"id": f"{area['id']}:{segment['start_at']}", "label": area.get("name") or "Bereich", "day": day_date,
                            "start": start_clock, "end": end_clock, "free": int(segment["min"]) - int(segment["count"]),
                            "_order": (day_date, segment["start_at"], position)})
    out.sort(key=lambda row: row.pop("_order"))
    return out


async def _plan_events(db, now: datetime) -> list[tuple[dict, list[dict], list[dict]]]:
    """Events der Website mit Dienstplan, die noch nicht vorbei sind: Event, Tage des Plans und Lücken (auch ohne - dann steht
    „besetzt“ da). Nach dem ersten Tag sortiert."""
    # Abbau-Tage liegen bis zu drei Tage nach dem Event - so weit zurück reicht die Vorauswahl.
    since = (now - timedelta(days=4)).isoformat()
    events = {row["id"]: row for row in await db.events.find(
        {"status": {"$nin": list(PLAN_SKIPPED_STATUSES)}, "$or": [{"end_date": {"$gte": since}}, {"start_date": {"$gte": since}}]},
        {"_id": 0}).to_list(PLAN_EVENTS_MAX * 5)}
    if not events:
        return []
    rosters = await db.duty_rosters.find({"event_id": {"$in": list(events)}, "areas.0": {"$exists": True}}, {"_id": 0}).to_list(len(events))
    out = []
    for roster in rosters:
        event = events[roster["event_id"]]
        days = duty_roster.plan_days(event, roster)
        if not days:
            continue
        shifts = [shift for shift in await duty_roster.load_shifts(db, roster) if not shift.get("removed")]
        gaps = plan_gaps(event, roster, shifts, now)
        ends = [as_utc(day.get("end_at")) for day in days]
        # Vorbei ist ein Plan, wenn kein Event-Tag mehr kommt und keine Lücke mehr offen ist (Abbau-Tage tragen keine Uhrzeit).
        if not gaps and not any(end and end > now for end in ends):
            continue
        out.append((event, days, gaps))
    out.sort(key=lambda row: (row[1][0]["date"], row[0]["id"]))
    return out[:PLAN_EVENTS_MAX]


async def _plan_rows(db, day: date, now: datetime) -> list[dict]:
    rows = []
    for event, days, gaps in await _plan_events(db, now):
        last, called_today = await _last_call(db, event["id"], day)
        rows.append(_board_row(event["id"], event.get("name") or "Event", days[0]["date"], days[-1]["date"], gaps, last, called_today,
                               source=PLAN_SOURCE, url=_event_path(event)))
    return rows


def _event_path(event: dict) -> str:
    return f"/events/{event.get('slug') or event['id']}"


async def board_view(db, board_user: dict, *, today: date | None = None, now: datetime | None = None) -> dict:
    """Was der Vorstand für einen Aufruf braucht: kommende Veranstaltungen mit freien Plätzen und ob heute schon gerufen wurde -
    aus dem Vereinsmodul und aus den Dienstplänen der Website. Ist das Vereinsmodul nicht erreichbar, stehen die Pläne trotzdem da."""
    day = _today(today)
    plan = await _plan_rows(db, day, now or now_utc())
    view = await dolibarr_helper_shifts.overview(db, board_user, today=day)
    if not view.get("available"):
        if plan:
            return {"available": True, "events": plan, "club_reason": view.get("reason"), "club_text": view.get("text")}
        return {"available": False, "reason": view.get("reason"), "text": view.get("text"), "events": []}
    events = []
    for event in view.get("events") or []:
        if not event.get("upcoming"):
            continue
        open_shifts = _open_shifts(event, day.isoformat())
        last, called_today = await _last_call(db, event["id"], day)
        events.append(_board_row(event["id"], event.get("label"), event.get("day"), event.get("end_day"), open_shifts, last, called_today))
    return {"available": True, "events": events + plan}


async def member_recipients(db) -> list[str]:
    """Aktive Vereinsmitglieder mit Konto - nur sie bekommen den Aufruf."""
    rows = await db.memberships.find({"member_status": {"$in": ["active", "honorary"]}}, {"_id": 0, "user_id": 1}).to_list(5000)
    ids = sorted({row["user_id"] for row in rows if row.get("user_id")})
    if not ids:
        return []
    users = await db.users.find({"id": {"$in": ids}, "is_active": {"$ne": False}, "is_banned": {"$ne": True}}, {"_id": 0, "id": 1}).to_list(len(ids))
    return sorted(user["id"] for user in users)


async def plan_recipients(db, event: dict) -> list[str]:
    """Alle aktiven Konten, die das Event sehen dürfen (Sichtbarkeit wie bei der Meldung zum Event) - für den Aufruf aus dem Plan."""
    from services.visibility import user_can_see

    visibility = event.get("visibility") or "public"
    query = {"is_active": {"$ne": False}, "is_banned": {"$ne": True}, "anonymized_at": None}
    if visibility in ("public", "community"):
        return sorted(row["id"] for row in await db.users.find(query, {"_id": 0, "id": 1}).to_list(RECIPIENTS_MAX))
    # Mitglieder bzw. intern: die Regel braucht das ganze Konto (Rolle, Freigaben, Vorstandsposten).
    rows = await db.users.find(query, private_projection()).to_list(RECIPIENTS_MAX)
    return sorted([row["id"] for row in rows if await user_can_see(row, visibility, for_request=False)])


async def send_call(db, board_user: dict, event_id, *, today: date | None = None, now: datetime | None = None) -> dict:
    """„Aufruf senden“: eine Zahl ist eine Veranstaltung im Vereinsmodul (an alle Mitglieder), sonst ein Event der Website mit
    Dienstplan (an alle Konten, die es sehen). Höchstens einmal je Event und Wiener Tag."""
    from services.user_notifications import create_user_notification
    day = _today(today)
    key = str(event_id).strip()
    club = key.isdigit()
    if club:
        view = await board_view(db, board_user, today=day, now=now)
        # Vereinsmodul nicht erreichbar - auch wenn daneben Pläne stehen (``club_text``).
        if not view["available"] or "club_reason" in view:
            raise HTTPException(status_code=409, detail=view.get("text") or view.get("club_text")
                                or "Die Helferdienste sind gerade nicht erreichbar.")
        event = next((row for row in view["events"] if row.get("source") != PLAN_SOURCE and str(row["id"]) == key), None)
    else:
        event = next((row for row in await _plan_rows(db, day, now or now_utc()) if row["id"] == key), None)
    if not event:
        raise HTTPException(status_code=404, detail="Diese Veranstaltung gibt es nicht (mehr) oder sie ist vorbei.")
    if not event["open_shifts"]:
        raise HTTPException(status_code=409, detail="Alle Schichten sind besetzt – ein Aufruf ist nicht nötig.")
    if event["called_today"]:
        raise HTTPException(status_code=429, detail="Für diese Veranstaltung ging heute schon ein Aufruf raus. Morgen wieder.")
    if club:
        stored_id, url, body = int(key), f"/mein-bereich/verein/helfen?event={int(key)}", event["text"]
        recipients = await member_recipients(db)
    else:
        site_event = await db.events.find_one({"id": key}, {"_id": 0})
        stored_id, url = key, event["url"]
        body = f"{event['text']} Kannst du helfen? Melde dich bei der Leitung."
        recipients = await plan_recipients(db, site_event or {"visibility": "internal"})
    recipients = [uid for uid in recipients if uid != board_user["id"]]
    # Erst merken, dann senden: zwei schnelle Tipps schicken nicht zweimal.
    await db.helper_calls.insert_one({
        "id": new_id(), "event_id": stored_id, "event_label": event["label"], "day": day.isoformat(), "source": event.get("source") or "club",
        "sent_at": now_utc().isoformat(), "sent_by": board_user["id"], "recipients": len(recipients), "open_places": event["open_places"],
    })
    sent = 0
    for uid in recipients:
        created = await create_user_notification(
            uid,
            title=f"Helfer gesucht: {event['label']}",
            body=body,
            url=url,
            kind=CALL_KIND,
            meta={"category": TOPIC, "event_id": stored_id, "dedupe_key": f"helper_call:{stored_id}:{day.isoformat()}"},
        )
        sent += 1 if created else 0
    return {"ok": True, "recipients": len(recipients), "sent": sent}


async def send_reminders(db, *, today: date | None = None) -> dict:
    """Am Vortag (täglich am Nachmittag): eine Erinnerung je bestätigtem Dienst - nur an die Bestätigten."""
    from services.notification_preferences import discord_allowed, notification_allowed, push_allowed
    from services.user_notifications import create_user_notification
    day = _today(today)
    tomorrow = (day + timedelta(days=1)).isoformat()
    sent = checked = 0
    for uid in await member_recipients(db):
        user = await db.users.find_one({"id": uid}, private_projection())
        if not user or not any(check(user, REMINDER_KIND, TOPIC) for check in (notification_allowed, push_allowed, discord_allowed)):
            continue
        checked += 1
        try:
            view = await dolibarr_helper_shifts.overview(db, user, today=day)
        except Exception as exc:  # noqa: BLE001 - eine Person ohne Verbindung hält die anderen nicht auf
            logging.getLogger("tls.helper_calls").warning("Helferschichten für %s nicht geladen type=%s", uid, type(exc).__name__)
            continue
        if not view.get("available"):
            continue
        for event in view.get("events") or []:
            for shift in event.get("shifts") or []:
                if shift.get("mine") != "confirmed" or shift.get("day") != tomorrow:
                    continue
                created = await create_user_notification(
                    uid,
                    title=f"Morgen hilfst du: {shift.get('label')}",
                    body=f"{event.get('label')} · {shift_line(shift)}. Danke, dass du dabei bist!",
                    url=f"/mein-bereich/verein/helfen?event={event['id']}",
                    kind=REMINDER_KIND,
                    meta={"category": TOPIC, "event_id": event["id"], "shift_id": shift.get("id"),
                          "dedupe_key": f"helper_reminder:{event['id']}:{shift.get('id')}:{uid}"},
                )
                sent += 1 if created else 0
    return {"checked": checked, "sent": sent}
