"""Kalender (#402): eine Zusammenstellung der Termine für Website und Abo-Feed.

Events, Turniere und Fast-Lap-Challenges, so wie die App sie seit #216 zeigt - hier einmal am
Server, damit Website, Feed und Startseite dieselbe Liste bekommen. Was jemand sehen darf,
entscheidet `user_can_see` (public/community/members/internal, #342); ein nicht-öffentliches
Turnier bleibt draußen. Der Abo-Feed ist immer die anonyme Sicht: keine Personendaten, keine
internen Termine, kein „angemeldet“.

„Angemeldet“ (`mine`) heißt seit #1189: selbst beim Event, selbst oder mit einem eigenen Team beim Turnier, in der
Fast Lap schon gefahren - dieselbe Regel wie der eigene Stand auf der Event-Seite (#1183, `own_entries`).
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from services import event_days, event_facts, event_place_plans, game_plaque
from services.league_scope import is_league_staffel
from services.public_phase import derive_public_phase
from services.visibility import lead_can_see
from services.date_text import as_utc

KIND_LABELS = {"event": "Event", "tournament": "Turnier", "fastlap": "Fast Lap", "club": "Verein"}
ACTIVE_EVENT_REGISTRATION = ("registered", "checked_in", "waitlist")
FINISHED = {"completed", "results_published", "archived", "cancelled"}
# Ein Termin ohne Ende dauert im Feed zwei Stunden - wie „In meinen Kalender“ (#216).
DEFAULT_DURATION = timedelta(hours=2)
# Die ICS je Termin (#580) erinnert eine Stunde vorher.
ALARM_MINUTES = 60
VIENNA = ZoneInfo("Europe/Vienna")

_EVENT_FIELDS = {"_id": 0, "id": 1, "slug": 1, "name": 1, "start_date": 1, "end_date": 1, "status": 1,
                 "visibility": 1, "location": 1, "city": 1, "event_type": 1, "days": 1, "locations": 1,
                 "place_plans": 1, "active_place_plan": 1}
_TOURNAMENT_FIELDS = {"_id": 0, "id": 1, "slug": 1, "title": 1, "start_date": 1, "end_date": 1, "status": 1,
                      "visibility": 1, "is_public": 1, "registration_open_until": 1, "game_name": 1,
                      "game_id": 1, "league_context": 1}
_FASTLAP_FIELDS = {"_id": 0, "id": 1, "slug": 1, "title": 1, "start_date": 1, "end_date": 1, "status": 1,
                   "visibility": 1, "event_mode": 1}


def _dt(value) -> datetime | None:
    """Ein gespeicherter Zeitpunkt in UTC - ohne Zone gilt die Wiener Uhr (#1568, ``date_text.as_utc``)."""
    return as_utc(value)


def _iso(value) -> str | None:
    dt = _dt(value)
    return dt.isoformat() if dt else None


def _item(kind: str, doc: dict, *, title: str, path: str, start, end=None, location: str | None = None,
          mine: bool = False, marker: str | None = None, item_id: str | None = None) -> dict | None:
    start_iso = _iso(start)
    if not start_iso:
        return None
    phase = derive_public_phase(dict(doc), "f1" if kind == "fastlap" else kind)
    return {
        "id": item_id or doc.get("id"),
        "kind": kind,
        "slug": doc.get("slug"),
        "title": title,
        "start": start_iso,
        "end": _iso(end),
        "status": doc.get("status"),
        "phase": {"label": phase.get("label"), "state": phase.get("state")} if isinstance(phase, dict) else None,
        "location": location or None,
        "path": path,
        "visibility": doc.get("visibility") or "public",
        "mine": bool(mine),
        "marker": marker,
    }


def event_item(doc: dict, *, mine: bool = False) -> dict | None:
    place = ", ".join(part for part in (doc.get("location"), doc.get("city")) if part)
    return _item("event", doc, title=doc.get("name") or "Event", path=f"/events/{doc.get('slug') or doc.get('id')}",
                 start=doc.get("start_date"), end=doc.get("end_date"), location=place, mine=mine)


def event_items(doc: dict, *, mine: bool = False) -> list[dict]:
    """Ein Event als Termine: eintägig einer, mehrtägig (#884) je Tag einer - „Name – Tag 2/3“, damit Kalender die
    Nächte frei zeigen. Der Weg führt immer auf die eine Event-Seite. Mit Ort-Plänen (#2613) trägt jeder Termin den
    aktiven Plan („Plan B“); der Ort selbst steht schon in den Ortsfeldern."""
    plan = event_place_plans.active_label(doc)
    items = _event_items(doc, mine=mine)
    for item in items if plan else []:
        item["place_plan"] = plan
    return items


def _event_items(doc: dict, *, mine: bool = False) -> list[dict]:
    days = event_days.stored_days(doc)
    if not days:
        item = event_item(doc, mine=mine)
        return [item] if item else []
    names = {str(place.get("key")): str(place.get("name") or "") for place in doc.get("locations") or [] if isinstance(place, dict) and place.get("key")}
    # Abgesagte Standorte (#2636): ein Tag an einem abgesagten Standort ist kein Termin mehr.
    dropped = {str(place.get("key")) for place in doc.get("locations") or []
               if isinstance(place, dict) and place.get("key") and place.get("status") == "cancelled"}
    out = []
    for index, day in enumerate(days, start=1):
        if day.get("location_key") and str(day.get("location_key")) in dropped:
            continue
        place = names.get(day.get("location_key") or "") or ", ".join(part for part in (doc.get("location"), doc.get("city")) if part)
        title = f"{doc.get('name') or 'Event'} – Tag {index}/{len(days)}" + (f" · {day['title']}" if day.get("title") else "")
        item = _item("event", doc, title=title, path=f"/events/{doc.get('slug') or doc.get('id')}", start=day["start_at"], end=day["end_at"],
                     location=place, mine=mine, marker="event_day", item_id=f"{doc.get('id')}-tag-{index}")
        if item:
            # Der Name und die Kennung des Events (#1271): die Kalender-Ansicht fasst die Tage zu einer Zeile und einem Balken.
            item["event_id"], item["event_name"] = doc.get("id"), doc.get("name") or "Event"
            out.append(item)
    return out


def tournament_item(doc: dict, *, mine: bool = False) -> dict | None:
    return _item("tournament", doc, title=doc.get("title") or "Turnier", path=f"/tournaments/{doc.get('slug') or doc.get('id')}",
                 start=doc.get("start_date"), end=doc.get("end_date"), location=doc.get("game_name"), mine=mine)


def fastlap_item(doc: dict, *, mine: bool = False) -> dict | None:
    return _item("fastlap", doc, title=doc.get("title") or "Fast Lap", path=f"/fastlap/{doc.get('slug') or doc.get('id')}",
                 start=doc.get("start_date"), end=doc.get("end_date"), mine=mine)


def vienna(value, *, with_time: bool = True) -> str:
    """Zeit so, wie sie im Verein gilt: „Sa 23. Mai · 18:00“ (#1307) - fest, das Kalender-Abo liest man später."""
    from services.date_text import format_moment

    dt = _dt(value)
    return format_moment(dt, time=with_time) if dt else ""


def check_in_note(doc: dict) -> str | None:
    """Turniere mit Check-in (#580): der Termin ist der Start, der Check-in steht im Text."""
    opens = _dt(doc.get("check_in_from"))
    if not opens:
        return None
    closes = _dt(doc.get("check_in_until"))
    note = f"Check-in ab {vienna(opens)}"
    if closes and closes > opens:
        same_day = closes.astimezone(VIENNA).date() == opens.astimezone(VIENNA).date()
        note += f" bis {closes.astimezone(VIENNA).strftime('%H:%M')} Uhr" if same_day else f" bis {vienna(closes)}"
    return note


EVENT_STATE_LABELS = {"registered": "Angemeldet", "checked_in": "Eingecheckt", "waitlist": "Warteliste"}


async def own_entries(db, user: dict | None) -> dict[str, dict[str, dict]]:
    """Wofür die Person dabei ist, je Art: Kennung → Stand (``state``, ``label``, beim Turnier ``team_name``).

    Event: die eigene Anmeldung. Turnier: die eigene oder die eines eigenen Teams. Fast Lap: schon eine Zeit gefahren.
    Für „Nur meine“ in Liste und Kalender und für den persönlichen Kalender (#1189) - immer nur die eigene Sicht.
    """
    out: dict[str, dict[str, dict]] = {"events": {}, "tournaments": {}, "fastlaps": {}}
    if not user or not user.get("id"):
        return out
    async for reg in db.event_registrations.find({"user_id": user["id"], "status": {"$in": list(ACTIVE_EVENT_REGISTRATION)}},
                                                {"_id": 0, "event_id": 1, "status": 1}):
        if reg.get("event_id"):
            out["events"][reg["event_id"]] = {"state": reg.get("status"), "label": EVENT_STATE_LABELS.get(reg.get("status"), "Angemeldet")}
    out["tournaments"] = await event_facts.own_tournament_states(db, user["id"])
    out["fastlaps"] = {challenge_id: dict(event_facts.DRIVEN) for challenge_id in await event_facts.driven_challenge_ids(db, user["id"])}
    return out


async def collect(db, user: dict | None, own: dict[str, dict[str, dict]] | None = None, *,
                  include_own: bool = False) -> list[dict]:
    """Alle sichtbaren Termine, nach Beginn sortiert - Vergangenes bleibt drin (Vormonat).

    ``own`` ist der schon geholte eigene Stand (``own_entries``) - „Mein Kalender“ (#1788) braucht ihn auch für die Plaketten.
    ``include_own`` (#1830, nur der persönliche Kalender): wofür die Person selbst dabei ist (``own``: eigene oder
    Team-Anmeldung, egal ob über Vor-Ort-QR, Zugangslink oder normal; gefahrene Fast Lap), steht auch ohne Sichtbarkeit
    darin - etwa „Nur Mitglieder“ ohne Mitgliedschaft. Ohne eigene Anmeldung gilt die Sichtbarkeit wie bisher.
    """
    events = await db.events.find({"status": {"$ne": "draft"}}, _EVENT_FIELDS).to_list(2000)
    tournaments = await db.tournaments.find({"status": {"$ne": "draft"}, "is_public": {"$ne": False}}, _TOURNAMENT_FIELDS).to_list(2000)
    fastlaps = await db.f1_challenges.find({"status": {"$ne": "draft"}}, _FASTLAP_FIELDS).to_list(2000)

    if own is None:
        own = await own_entries(db, user)
    my_events, my_tournaments, my_fastlaps = set(own["events"]), set(own["tournaments"]), set(own["fastlaps"])

    async def visible(doc: dict, mine: set[str]) -> bool:
        return (include_own and doc.get("id") in mine) or await lead_can_see(user, doc.get("visibility"))

    items: list[dict] = []
    for ev in events:
        if not await visible(ev, my_events):
            continue
        items.extend(event_items(ev, mine=ev.get("id") in my_events))
    for t in tournaments:
        # Liga-Staffeln (docs/LIGA.md, Abschnitt 7): ein zehnwöchiger Balken hilft keinem Kalender - nur im persönlichen
        # Kalender (``include_own``) bleibt die eigene Staffel.
        if is_league_staffel(t) and not (include_own and t.get("id") in my_tournaments):
            continue
        if not await visible(t, my_tournaments):
            continue
        path = f"/tournaments/{t.get('slug') or t.get('id')}"
        item = tournament_item(t, mine=t.get("id") in my_tournaments)
        if item:
            items.append(item)
        # Der Anmeldeschluss als eigener Eintrag, solange das Turnier noch nicht vorbei ist (#402).
        closes = _dt(t.get("registration_open_until"))
        if closes and t.get("status") not in FINISHED:
            deadline = _item("tournament", t, title=f"Anmeldeschluss: {t.get('title') or 'Turnier'}", path=path,
                             start=closes, marker="registration_close", item_id=f"{t.get('id')}-anmeldeschluss",
                             mine=t.get("id") in my_tournaments)
            if deadline:
                items.append(deadline)
    for c in fastlaps:
        if not await visible(c, my_fastlaps):
            continue
        item = fastlap_item(c, mine=c.get("id") in my_fastlaps)
        if item:
            items.append(item)
    await _attach_games(db, items, {t.get("id"): t.get("game_id") for t in tournaments if t.get("game_id")})
    items.sort(key=lambda item: (item["start"], item["kind"], item["title"]))
    return items


async def _attach_games(db, items: list[dict], game_of: dict) -> None:
    """Turniere tragen ihr Spiel als Plakette (#1317): Name, Kürzel, Farbe - der Abo-Feed liest es nicht."""
    if not game_of:
        return
    rows = await db.games.find({"id": {"$in": sorted(set(game_of.values()))}},
                               {"_id": 0, "id": 1, "name": 1, "short_name": 1, "plaque_color": 1}).to_list(500)
    games = {row["id"]: {"id": row["id"], "name": row.get("name"), "short_name": row.get("short_name"),
                         "plaque_color": game_plaque.color_of(row)} for row in rows}
    for item in items:
        if item.get("kind") != "tournament":
            continue
        tournament_id = str(item.get("id") or "").removesuffix("-anmeldeschluss")
        game = games.get(game_of.get(tournament_id))
        if game:
            item["game"] = dict(game)


# ---------------------------------------------------------------- Abo-Feed (.ics)

def _ics_text(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,")


def _stamp(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _fold(line: str) -> list[str]:
    """RFC 5545: Zeilen über 75 Byte werden mit Leerzeichen fortgesetzt."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return [line]
    out, current = [], b""
    for char in line:
        piece = char.encode("utf-8")
        if len(current) + len(piece) > (75 if not out else 74):
            out.append(current.decode("utf-8"))
            current = b""
        current += piece
    if current:
        out.append(current.decode("utf-8"))
    return [out[0]] + [f" {rest}" for rest in out[1:]]


def _all_day_lines(item: dict) -> list[str] | None:
    """Ein ganzer Tag (#1272): eine Versammlung ohne Uhrzeit steht als Tag im Kalender, nicht um Mitternacht."""
    try:
        day = datetime.strptime(str(item.get("day") or "")[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return [f"DTSTART;VALUE=DATE:{day.strftime('%Y%m%d')}", f"DTEND;VALUE=DATE:{(day + timedelta(days=1)).strftime('%Y%m%d')}"]


def _vevent(item: dict, *, origin: str, now: datetime, alarm_minutes: int | None = None, extra_detail: str | None = None) -> list[str]:
    """Ein VEVENT - Feed und Einzeltermin (#580) bauen ihn gleich; der Einzeltermin trägt die Erinnerung."""
    window = _all_day_lines(item) if item.get("all_day") else None
    if not window:
        start = _dt(item.get("start"))
        if not start:
            return []
        end = _dt(item.get("end"))
        if not end or end <= start:
            end = start + DEFAULT_DURATION
        window = [f"DTSTART:{_stamp(start)}", f"DTEND:{_stamp(end)}"]
    detail = [KIND_LABELS.get(item["kind"], item["kind"])]
    if item.get("phase", {}) and item["phase"].get("label"):
        detail.append(item["phase"]["label"])
    if item.get("place_plan"):
        detail.append(f"{item['place_plan']} aktiv")
    # Ein kurzer Zusatz des Termins selbst - beim eigenen Dienst (#2635) die Pausen darin.
    if item.get("note"):
        detail.append(item["note"])
    if extra_detail:
        detail.append(extra_detail)
    lines = [
        "BEGIN:VEVENT",
        f"UID:{item['kind']}-{item['id']}@lionsquad.at",
        f"DTSTAMP:{_stamp(now)}",
        *window,
        f"SUMMARY:{_ics_text(item['title'])}",
        f"DESCRIPTION:{_ics_text(' · '.join(detail))}",
        f"URL:{origin}{item['path']}",
    ]
    if item.get("location"):
        lines.append(f"LOCATION:{_ics_text(item['location'])}")
    if item.get("status") == "cancelled":
        lines.append("STATUS:CANCELLED")
    if alarm_minutes and not item.get("all_day"):
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_ics_text(item['title'])}", f"TRIGGER:-PT{int(alarm_minutes)}M", "END:VALARM"]
    lines.append("END:VEVENT")
    return lines


def _calendar(lines: list[str], *, name: str | None = None) -> str:
    head = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//THE LION SQUAD//Website//DE",  # vereinsname: ok – feste Kennung des Kalenders
            "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    if name:
        head.append(f"X-WR-CALNAME:{_ics_text(name)}")
    head.append("X-WR-TIMEZONE:Europe/Vienna")
    folded = [piece for line in head + lines + ["END:VCALENDAR"] for piece in _fold(line)]
    return "\r\n".join(folded) + "\r\n"


def ics_feed(items: list[dict], *, origin: str, now: datetime | None = None, name: str = "THE LION SQUAD - eSPORTS: Termine") -> str:
    """Ein Abo-Feed: der öffentliche (`collect(db, None)`) oder der persönliche (#1189, nur eigene Termine) - ohne `mine`."""
    now = now or datetime.now(timezone.utc)
    lines: list[str] = []
    for item in items:
        lines += _vevent(item, origin=origin, now=now)
    return _calendar(lines, name=name)


def ics_single(item: dict, *, origin: str, now: datetime | None = None, alarm_minutes: int | None = ALARM_MINUTES, extra_detail: str | None = None) -> str:
    """Ein Termin als ICS-Datei (#580): gleiche Felder wie im Feed, Erinnerung eine Stunde vorher."""
    now = now or datetime.now(timezone.utc)
    return _calendar(_vevent(item, origin=origin, now=now, alarm_minutes=alarm_minutes, extra_detail=extra_detail))


def ics_bundle(items: list[dict], *, origin: str, now: datetime | None = None, alarm_minutes: int | None = ALARM_MINUTES) -> str:
    """Mehrere Termine in einer Datei - ein mehrtägiges Event (#884) als ein Eintrag je Tag, jeder mit Erinnerung."""
    now = now or datetime.now(timezone.utc)
    lines: list[str] = []
    for item in items:
        lines += _vevent(item, origin=origin, now=now, alarm_minutes=alarm_minutes)
    return _calendar(lines)


def ics_filename(item: dict) -> str:
    """Dateiname aus dem Titel - wie „In meinen Kalender“ im Web (ASCII, Bindestriche)."""
    base = str(item.get("title") or "termin")
    base = base.replace("ß", "ss").replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("Ä", "Ae").replace("Ö", "Oe").replace("Ü", "Ue")
    base = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")
    return f"{base or 'termin'}.ics"
