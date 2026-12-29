"""Reichweite im Sponsoring-Bericht (#1955, TAB-527): Klicks auf das Logo und Bildzeit am TV - in Sätzen, die ein Sponsor
ohne Erklärung versteht („47 Klicks auf deine Website“, „bei 3 Turnieren zusammengerechnet 2 Std. 15 Min. auf unseren
Bildschirmen“).

Sichtbarkeit (``views``) zählt nur Logos, die fest auf einer Seite stehen (Sponsorenseite, Event-Seiten) und wirklich ins Bild
kamen - das Laufband nicht, dort wechseln die Logos zu schnell für eine ehrliche Zahl je Sponsor.

Ehrlich statt geschätzt:
- Eine Zahl erscheint nur, wenn sie größer als null ist - keine leeren „0“-Zeilen.
- Gemessen wird erst seit dem ersten gespeicherten Zähler (``measured_since``). Liegt der Zeitraum ganz davor, steht ein
  klarer Satz da; beginnt er davor, sagt die Zeile, seit wann gezählt wird.
- Der Vorjahresvergleich kommt nur, wenn derselbe Zeitraum ein Jahr früher vollständig gemessen war.
- Bildzeit zählt alle Bildschirme zusammen - der Satz sagt das.

``collect`` liest die Datenbank, ``lines`` macht daraus fertige Texte. Abwählbar (``excluded``) sind ``reach:clicks``, ``reach:views``,
``reach:airtime``, ``reach:previous`` und jede Zeile der Bildzeit-Tabelle (``airtime:t:<id>`` bzw. ``airtime:e:<id>``).
"""
from __future__ import annotations

from datetime import date

from services import sponsor_airtime, sponsor_reach, sponsor_utils
from services.date_text import format_official_date, vienna_day

SOURCE_WORDS = {
    "home": "auf der Startseite", "footer": "in der Fußzeile", "sponsors-page": "auf der Sponsorenseite", "former": "auf der Sponsorenseite",
    "event": "auf Event-Seiten", "banner": "über das Hauptsponsor-Banner", "tv": "über die TV-Ansicht", "app": "in der LionsAPP",
    "qr": "über den QR-Code", "other": "an anderen Stellen",
}


def _year_before(day: date) -> date:
    try:
        return day.replace(year=day.year - 1)
    except ValueError:   # 29. Februar
        return day.replace(year=day.year - 1, day=28)


def _day_text(value: str | None) -> str:
    """Amtlich „23.05.2026“ wie der übrige Bericht (PDF) - über die Hilfe, nie selbst gebaut."""
    return format_official_date(value) if value else ""


def _number(value: int) -> str:
    return f"{value:,}".replace(",", ".")


async def _measured_since(db) -> tuple[str | None, str | None, str | None]:
    """Seit wann gemessen wird: der früheste Zähler über alle Sponsoren - für Klicks, Sichtbarkeit und Bildzeit."""
    first_click = await db.sponsor_reach_daily.find_one({"kind": "click"}, {"_id": 0, "day": 1}, sort=[("day", 1)])
    first_view = await db.sponsor_reach_daily.find_one({"kind": "view"}, {"_id": 0, "day": 1}, sort=[("day", 1)])
    first_airtime = await db.sponsor_airtime_daily.find_one({}, {"_id": 0, "day": 1}, sort=[("day", 1)])
    return (first_click or {}).get("day"), (first_view or {}).get("day"), (first_airtime or {}).get("day")


async def _period_totals(db, sponsor_id: str, start: str, end: str) -> tuple[dict, dict, dict]:
    return (await sponsor_reach.totals(db, sponsor_id, start=start, end=end),
            await sponsor_reach.totals(db, sponsor_id, start=start, end=end, kind="view"),
            await sponsor_airtime.totals(db, sponsor_id, start=start, end=end))


async def collect(db, sponsor: dict, start: date, until: date) -> dict:
    """Klicks und Bildzeit im Zeitraum (bis heute), mit Namen der Turniere und Events und - falls gemessen - dem Vorjahr."""
    sid = str(sponsor.get("id") or "")
    clicks_since, views_since, airtime_since = await _measured_since(db)
    clicks, views, airtime = await _period_totals(db, sid, start.isoformat(), until.isoformat()) if sid else ({}, {}, {})

    rows = []
    tournament_ids = list((airtime.get("by_tournament") or {}).keys())
    tournaments = {row["id"]: row for row in await db.tournaments.find(
        {"id": {"$in": tournament_ids}}, {"_id": 0, "id": 1, "title": 1, "start_date": 1, "event_id": 1}).to_list(len(tournament_ids) or 1)}
    event_ids = sorted(set((airtime.get("by_event") or {}).keys()) | {row.get("event_id") for row in tournaments.values() if row.get("event_id")})
    events = {row["id"]: row for row in await db.events.find(
        {"id": {"$in": event_ids}}, {"_id": 0, "id": 1, "name": 1, "start_date": 1}).to_list(len(event_ids) or 1)}
    in_tournaments: dict[str, int] = {}
    for tid, seconds in (airtime.get("by_tournament") or {}).items():
        row = tournaments.get(tid) or {}
        event = events.get(row.get("event_id") or "") or {}
        if event:
            in_tournaments[event["id"]] = in_tournaments.get(event["id"], 0) + seconds
        day = vienna_day(row.get("start_date"))
        rows.append({"key": f"airtime:t:{tid}", "kind": "tournament", "name": str(row.get("title") or "Turnier").strip(),
                     "event": str(event.get("name") or "").strip(), "day": day.isoformat() if day else None, "seconds": seconds})
    for eid, seconds in (airtime.get("by_event") or {}).items():
        # Was ein Event darüber hinaus hatte: die Bildzeit des Event-TV selbst, ohne die seiner Turniere.
        own = seconds - in_tournaments.get(eid, 0)
        if own <= 0:
            continue
        event = events.get(eid) or {}
        day = vienna_day(event.get("start_date"))
        rows.append({"key": f"airtime:e:{eid}", "kind": "event", "name": str(event.get("name") or "Event").strip(), "event": "",
                     "day": day.isoformat() if day else None, "seconds": own})
    rows.sort(key=lambda row: (row["day"] or "", row["name"]))

    previous = None
    prev_start, prev_until = _year_before(start), _year_before(until)
    clicks_prev_ok = bool(clicks_since and clicks_since <= prev_start.isoformat())
    views_prev_ok = bool(views_since and views_since <= prev_start.isoformat())
    airtime_prev_ok = bool(airtime_since and airtime_since <= prev_start.isoformat())
    if sid and (clicks_prev_ok or views_prev_ok or airtime_prev_ok):
        prev_clicks, prev_views, prev_airtime = await _period_totals(db, sid, prev_start.isoformat(), prev_until.isoformat())
        previous = {"clicks": prev_clicks.get("total") if clicks_prev_ok else None,
                    "views": prev_views.get("total") if views_prev_ok else None,
                    "seconds": prev_airtime.get("seconds") if airtime_prev_ok else None}

    return {
        "start": start.isoformat(), "until": until.isoformat(),
        "has_link": bool(sponsor_reach.safe_target(sponsor.get("link"))),
        "on_tv": sponsor_utils.shows(sponsor, "show_on_tv"),
        "clicks": {"total": int(clicks.get("total") or 0), "by_source": clicks.get("by_source") or {}, "measured_since": clicks_since},
        "views": {"total": int(views.get("total") or 0), "by_source": views.get("by_source") or {}, "measured_since": views_since},
        "airtime": {"seconds": int(airtime.get("seconds") or 0), "rows": rows, "measured_since": airtime_since},
        "previous": previous,
    }


def _since_state(since: str | None, start: str, until: str) -> str:
    """„none“: im Zeitraum noch nicht gemessen; „partial“: erst ab ``since``; „full“: der ganze Zeitraum."""
    if not since or since > until:
        return "none"
    return "partial" if since > start else "full"


def _sources_text(by_source: dict) -> str:
    merged: dict[str, int] = {}
    for key, count in by_source.items():
        word = SOURCE_WORDS.get(key, SOURCE_WORDS["other"])
        merged[word] = merged.get(word, 0) + int(count or 0)
    parts = [f"{_number(count)} {word}" for word, count in sorted(merged.items(), key=lambda item: -item[1]) if count]
    if len(parts) < 2:
        return ""
    return "davon " + ", ".join(parts[:-1]) + f" und {parts[-1]}"


def _clicks_word(count: int) -> str:
    return "Klick" if count == 1 else "Klicks"


def lines(data: dict | None, excluded: set[str] | frozenset = frozenset()) -> dict:
    """Fertige Texte für Vorschau und PDF: ``clicks``, ``views`` und ``airtime`` (Sätze), ``airtime_rows`` (Tabelle), ``notes`` (was
    noch nicht messbar ist). Leere Listen heißen: nichts zu sagen."""
    out = {"clicks": [], "views": [], "airtime": [], "airtime_rows": [], "notes": []}
    if not data:
        return out
    start, until = data["start"], data["until"]
    previous = data.get("previous") or {}

    clicks = data["clicks"]
    if "reach:clicks" not in excluded:
        state = _since_state(clicks.get("measured_since"), start, until)
        if not data.get("has_link"):
            out["notes"].append("Klicks: Für dich ist bei uns keine Website hinterlegt – darum gibt es keine Klicks zu zählen.")
        elif state == "none":
            out["notes"].append("Klicks auf dein Logo zählen wir erst seit Kurzem – für diesen Zeitraum gibt es noch keine Zahl.")
        elif clicks["total"] > 0:
            since = f" (gezählt seit {_day_text(clicks['measured_since'])})" if state == "partial" else ""
            out["clicks"].append(f"{_number(clicks['total'])} {_clicks_word(clicks['total'])} auf deine Website über dein Logo bei uns{since}.")
            detail = _sources_text(clicks.get("by_source") or {})
            if detail:
                out["clicks"].append(detail[0].upper() + detail[1:] + ".")
            if previous.get("clicks") and "reach:previous" not in excluded:
                out["clicks"].append(f"Im gleichen Zeitraum des Vorjahres: {_number(previous['clicks'])} {_clicks_word(previous['clicks'])}.")

    views = data.get("views") or {}
    if "reach:views" not in excluded and views:
        state = _since_state(views.get("measured_since"), start, until)
        total = int(views.get("total") or 0)
        if state == "none":
            out["notes"].append("Wie oft dein Logo auf unseren Seiten zu sehen war, zählen wir erst seit Kurzem – für diesen Zeitraum gibt es "
                                "noch keine Zahl.")
        elif total > 0:
            since = f" (gezählt seit {_day_text(views['measured_since'])})" if state == "partial" else ""
            times = "1-mal" if total == 1 else f"{_number(total)}-mal"
            out["views"].append(f"Dein Logo war {times} auf unseren Seiten im Bild{since} – gezählt nur, wenn es wirklich zu sehen war.")
            detail = _sources_text(views.get("by_source") or {})
            if detail:
                out["views"].append(detail[0].upper() + detail[1:] + ".")
            if previous.get("views") and "reach:previous" not in excluded:
                out["views"].append(f"Im gleichen Zeitraum des Vorjahres: {_number(previous['views'])}-mal.")

    airtime = data["airtime"]
    if "reach:airtime" not in excluded:
        state = _since_state(airtime.get("measured_since"), start, until)
        rows = [row for row in airtime.get("rows") or [] if row["key"] not in excluded]
        seconds = sum(row["seconds"] for row in rows)
        if state == "none":
            if data.get("on_tv"):
                out["notes"].append("Wie lange dein Logo auf TV und Beamer zu sehen war, messen wir erst seit Kurzem – für diesen Zeitraum "
                                    "gibt es noch keine Zahl.")
        elif seconds >= 60:
            tournaments = sum(1 for row in rows if row["kind"] == "tournament")
            events = sum(1 for row in rows if row["kind"] == "event")
            where = " und ".join(part for part in (
                f"{tournaments} {'Turnier' if tournaments == 1 else 'Turnieren'}" if tournaments else "",
                f"{events} {'Event' if events == 1 else 'Events'}" if events else "") if part)
            since = f", gemessen seit {_day_text(airtime['measured_since'])}" if state == "partial" else ""
            out["airtime"].append(f"Dein Logo war bei {where} zusammengerechnet {sponsor_airtime.duration_text(seconds)} auf unseren "
                                  f"Bildschirmen (TV und Beamer) zu sehen{since}. Laufen mehrere Bildschirme gleichzeitig, zählt jeder mit.")
            if previous.get("seconds") and "reach:previous" not in excluded:
                out["airtime"].append(f"Im gleichen Zeitraum des Vorjahres: {sponsor_airtime.duration_text(previous['seconds'])}.")
            out["airtime_rows"] = [{"day": _day_text(row["day"]), "name": row["name"], "event": row["event"],
                                    "time": sponsor_airtime.duration_text(row["seconds"])} for row in rows if row["seconds"] >= 60]
    return out


RECENT_DAYS = 30


async def recent_by_sponsor(db, today: date) -> dict[str, dict]:
    """Für die Sponsoren-Karten der Verwaltung: Klicks, Sichtbarkeit und Bildzeit der letzten 30 Tage je Sponsor, in einem Abruf je
    Sammlung."""
    from datetime import timedelta

    start = (today - timedelta(days=RECENT_DAYS - 1)).isoformat()
    out: dict[str, dict] = {}
    async for row in db.sponsor_reach_daily.find({"day": {"$gte": start}}, {"_id": 0, "sponsor_id": 1, "kind": 1, "count": 1}):
        entry = out.setdefault(row["sponsor_id"], {"clicks": 0, "views": 0, "seconds": 0})
        entry["views" if row.get("kind") == "view" else "clicks"] += int(row.get("count") or 0)
    async for row in db.sponsor_airtime_daily.find({"day": {"$gte": start}}, {"_id": 0, "sponsor_id": 1, "seconds": 1}):
        entry = out.setdefault(row["sponsor_id"], {"clicks": 0, "views": 0, "seconds": 0})
        entry["seconds"] += int(row.get("seconds") or 0)
    return out
