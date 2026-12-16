"""Mediadaten-Blatt für Sponsoren-Gespräche (#1956): die Zahlen des Vereins auf einer Seite, die sich selbst aktuell hält.

Vorgabe im Design: ``docs/entwicklung/mediadaten.md``. **Nur Auskunft** - keine Pakete, keine Preise, kein Angebot.

- Gezählt wird nur, was die Website schon misst: eigene Zahlen wie in der Statistik (#3118), Events und Turniere wie im
  Sponsoring-Bericht (#3125), die Tageszähler der Sponsorenflächen (#1955, nur als Summe über alle Sponsoren), die
  Search Console aus ``stats_daily``. Website-Aufrufe sammelt die Statistik noch nicht - die Zeile fehlt, bis es sie gibt.
- Social-Kanäle pflegt der Vorstand von Hand. Ein Eintrag älter als 90 Tage erscheint nicht.
- Gespeichert wird nur die Auswahl (``settings`` mit ``id = "mediadaten"``), nie eine Zahl: Das Blatt rechnet bei jedem
  Abruf neu. Nur Summen, keine Personen, keine einzelnen Sponsoren.
- Große Zahlen werden **abgerundet** (``rounded``), was 0 ist oder fehlt, erscheint nicht.
"""
from __future__ import annotations

from datetime import date, timedelta

from services import club_stats, sponsor_airtime, sponsor_reach
from services.date_text import format_official_date, vienna_day
from services.membership_service import ACTIVE_STATUSES
from services.sponsor_report import COUNTED_EVENTS, COUNTED_TOURNAMENTS, now_moment, started, today

SETTINGS_ID = "mediadaten"
INTRO_MAX = 320
SOCIAL_MAX = 8
SOCIAL_FRESH_DAYS = 90
GAMES_MAX = 10
YEARS_MAX = 5
TITLE = "THE LION SQUAD - eSPORTS in Zahlen"
DOC_TYPE = "Mediadaten"

PERIODS = ("jahr", "vorjahr", "12monate", "frei")
PERIOD_LABELS = {"jahr": "Dieses Jahr", "vorjahr": "Letztes Jahr", "12monate": "Letzte 12 Monate", "frei": "Frei wählen"}

# Was sich ausblenden lässt - in der Reihenfolge der Seite.
KEYS = {
    "kpi:members": "Mitglieder",
    "kpi:discord": "Discord-Community",
    "kpi:events": "Events und Turniere",
    "kpi:onsite": "Teilnehmer vor Ort",
    "reach:search": "Google-Suche",
    "reach:sponsors": "Sponsorenflächen",
    "reach:tv": "TV bei Events",
    "reach:app": "LionsAPP",
    "reach:social": "Social-Kanäle (von Hand)",
    "chart": "Events und Turniere je Jahr",
    "games": "Gespielt wird",
    "honours": "Erfolge",
    "qr": "QR-Code auf die Startseite",
}

INFO_TEXT = ("Alle Werte sind Summen aus den Systemen des Vereins, ohne Namen und ohne Cookies. Große Zahlen sind abgerundet. "
             "Social-Zahlen trägt der Vorstand von Hand ein. Werte ohne Daten lässt das Blatt weg.")


class PeriodError(ValueError):
    """Zeitraum unlesbar, verdreht oder zu lang."""


# ---------------------------------------------------------------- Runden
def round_step(value: int) -> int:
    """Schrittweite fürs Abrunden. Unter 100 bleibt die Zahl genau."""
    if value < 100:
        return 1
    if value < 1_000:
        return 50
    if value < 10_000:
        return 500
    if value < 100_000:
        return 1_000
    return 10_000


def de_int(value: int) -> str:
    return f"{int(value):,}".replace(",", ".")


def rounded(value: int) -> tuple[str, str]:
    """(Kachel, Fließtext): 1.284 -> ("1.000+", "über 1.000"); 37 -> ("37", "37"). Abgerundet, nie aufgerundet."""
    value = max(0, int(value))
    step = round_step(value)
    floor = value // step * step
    if floor == value:
        return de_int(value), de_int(value)
    return f"{de_int(floor)}+", f"über {de_int(floor)}"


# ---------------------------------------------------------------- Zeitraum
def period(preset: str | None, start: str | None = None, end: str | None = None, *, now: date | None = None) -> tuple[str, date, date]:
    """Der Zeitraum als (Art, Beginn, Ende), beide Wiener Tage eingeschlossen, nie über heute hinaus."""
    now = now or today()
    kind = preset if preset in PERIODS else "jahr"
    if kind == "jahr":
        return kind, date(now.year, 1, 1), now
    if kind == "vorjahr":
        return kind, date(now.year - 1, 1, 1), date(now.year - 1, 12, 31)
    if kind == "12monate":
        return kind, now - timedelta(days=364), now
    try:
        lower, upper = club_stats.parse_range(start, end)
    except club_stats.RangeError as exc:
        raise PeriodError(str(exc)) from exc
    first, last = date.fromisoformat(lower), min(date.fromisoformat(upper), now)
    if first > last:
        raise PeriodError("Der Zeitraum liegt in der Zukunft.")
    return kind, first, last


def period_text(start: date, end: date) -> str:
    if start.year == end.year and start == date(start.year, 1, 1) and end == date(end.year, 12, 31):
        return str(start.year)
    if start.year == end.year:
        return f"{start.day:02d}.{start.month:02d}.–{format_official_date(end.isoformat())}"
    return f"{format_official_date(start.isoformat())}–{format_official_date(end.isoformat())}"


# ---------------------------------------------------------------- Einstellungen
def default_settings() -> dict:
    return {"intro": "", "hidden": [], "social": [], "contact_role": "Vorstand", "contact_email": ""}


def clean_settings(body: dict) -> dict:
    """Nur bekannte Schalter, Texte gekürzt, Social-Zeilen ohne Kanal oder Zahl fallen weg."""
    hidden = [key for key in KEYS if key in set(body.get("hidden") or [])]
    social = []
    for row in (body.get("social") or [])[:SOCIAL_MAX]:
        channel = str((row or {}).get("channel") or "").strip()[:40]
        try:
            followers = int((row or {}).get("followers") or 0)
        except (TypeError, ValueError):
            followers = 0
        day = str((row or {}).get("day") or "").strip()[:10]
        try:
            date.fromisoformat(day)
        except ValueError:
            day = ""
        if channel and followers > 0 and day:
            social.append({"channel": channel, "followers": min(followers, 100_000_000), "day": day})
    return {
        "intro": " ".join(str(body.get("intro") or "").split())[:INTRO_MAX],
        "hidden": hidden,
        "social": social,
        "contact_role": " ".join(str(body.get("contact_role") or "").split())[:60] or "Vorstand",
        "contact_email": str(body.get("contact_email") or "").strip()[:120],
    }


async def load_settings(db) -> dict:
    stored = await db.settings.find_one({"id": SETTINGS_ID}, {"_id": 0}) or {}
    return {**default_settings(), **{key: stored[key] for key in default_settings() if key in stored}}


# ---------------------------------------------------------------- Zählen
async def _counted_starts(collection, query: dict, fields: dict, *, tournaments: bool = False) -> list[dict]:
    """Öffentliche Events oder Turniere, die schon begonnen haben, mit ihrem Wiener Tag."""
    moment = now_moment()
    out = []
    async for row in collection.find(query, {"_id": 0, "id": 1, "start_date": 1, "created_at": 1, **fields}):
        when = row.get("start_date") or (row.get("created_at") if tournaments else None)
        day = vienna_day(when)
        if row.get("id") and day and started(when, moment):
            out.append({**row, "day": day})
    return out


async def _onsite_by_event(db, event_ids: list[str]) -> dict[str, int]:
    """Plätze mit Check-in je Event (Anmeldung samt Begleitpersonen) - die Teilnehmer und Besucher vor Ort."""
    from services.event_registration import seats

    out: dict[str, int] = {}
    if not event_ids:
        return out
    async for row in db.event_registrations.find({"event_id": {"$in": event_ids}, "status": "checked_in"},
                                                 {"_id": 0, "event_id": 1, "companion_count": 1}):
        out[row["event_id"]] = out.get(row["event_id"], 0) + seats(row)
    return out


async def _games(db, tournaments: list[dict]) -> list[str]:
    """Spiele der Turniere im Zeitraum, die häufigsten zuerst - nur als Wort."""
    counts: dict[str, int] = {}
    ids = sorted({row["game_id"] for row in tournaments if row.get("game_id")})
    names = {}
    if ids:
        async for game in db.games.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "name": 1}):
            names[game["id"]] = str(game.get("name") or "").strip()
    for row in tournaments:
        name = names.get(row.get("game_id")) or str(row.get("game_name") or "").strip()
        if name:
            counts[name] = counts.get(name, 0) + 1
    return [name for name, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0].lower()))][:GAMES_MAX]


async def _honours(db, start: date, end: date) -> list[str]:
    """Erfolge aus der Ehrentafel (Referenzen) im Zeitraum - nur gezählt, ohne Namen."""
    from routes.news_routes import _entry_placement, _reference_entries

    podiums = wins = entries = 0
    async for item in db.references.find({"is_active": {"$ne": False}, "visibility": {"$in": [None, "public"]}},
                                         {"_id": 0, "start_date": 1, "end_date": 1, "entries": 1, "placement": 1,
                                          "member_profile_ids": 1, "lineup": 1, "team_name": 1}):
        day = vienna_day(item.get("end_date") or item.get("start_date"))
        if not day or not start <= day <= end:
            continue
        for entry in _reference_entries(item):
            entries += 1
            place = _entry_placement(entry)
            podiums += bool(place and place <= 3)
            wins += place == 1
    lines = []
    if podiums:
        lines.append(f"{de_int(podiums)} {'Podestplatz' if podiums == 1 else 'Podestplätze'} bei externen Turnieren")
    if wins:
        lines.append(f"{de_int(wins)} {'Sieg' if wins == 1 else 'Siege'}")
    if entries:
        lines.append(f"{rounded(entries)[1]} {'Teilnahme' if entries == 1 else 'Teilnahmen'} an externen Turnieren")
    return lines


async def _search(db, start: str, end: str) -> dict | None:
    first = await db[club_stats.DAILY].find_one({"source": "search_console", "metric": "impressions"}, {"_id": 0, "day": 1}, sort=[("day", 1)])
    days = (await club_stats.external_numbers(db, "search_console", start, end))["days"]
    if not first or not days:
        return None
    return {"impressions": club_stats.summarize_search_console(days)["impressions"], "measured_since": first["day"]}


async def _sponsor_views(db, start: str, end: str) -> int:
    """Logo-Einblendungen aller Sponsoren zusammen - keine einzelnen."""
    total = 0
    async for row in db[sponsor_reach.COLLECTION].find({"day": {"$gte": start, "$lte": end}, "kind": "view"}, {"_id": 0, "count": 1}):
        total += int(row.get("count") or 0)
    return total


async def _tv_minutes(db, start: str, end: str) -> int:
    seconds = 0
    async for row in db[sponsor_airtime.COLLECTION].find({"day": {"$gte": start, "$lte": end}}, {"_id": 0, "seconds": 1}):
        seconds += int(row.get("seconds") or 0)
    return seconds // 60


async def _discord(db) -> int:
    from services import discord_guilds

    main = await db[discord_guilds.COLLECTION].find_one({"role": "main"}, {"_id": 0, "channel_list": 0})
    server = await discord_guilds.public_server(db, main) if main else {"available": False}
    return int(server.get("member_count") or 0) if server.get("available") else 0


async def collect(db, start: date, end: date) -> dict:
    """Alle Rohzahlen für den Zeitraum - nur Summen. Das Diagramm schaut bis zu fünf Jahre zurück."""
    chart_start = date(end.year - YEARS_MAX + 1, 1, 1)
    events = await _counted_starts(db.events, COUNTED_EVENTS, {})
    tournaments = await _counted_starts(db.tournaments, COUNTED_TOURNAMENTS, {"game_id": 1, "game_name": 1}, tournaments=True)
    onsite = await _onsite_by_event(db, [row["id"] for row in events if row["day"] >= min(chart_start, start)])
    years: dict[int, dict] = {}
    for row in events + tournaments:
        if chart_start <= row["day"] <= end:
            year = years.setdefault(row["day"].year, {"count": 0, "onsite": 0})
            year["count"] += 1
            year["onsite"] += onsite.get(row["id"], 0)
    in_period = [row for row in events + tournaments if start <= row["day"] <= end]
    lower, upper = start.isoformat(), end.isoformat()
    return {
        "start": lower, "end": upper,
        "members": await db.memberships.count_documents({"member_status": {"$in": sorted(ACTIVE_STATUSES)}}),
        "discord": await _discord(db),
        "events": len(in_period),
        "onsite": sum(onsite.get(row["id"], 0) for row in in_period),
        "search": await _search(db, lower, upper),
        "sponsor_views": await _sponsor_views(db, lower, upper),
        "tv_minutes": await _tv_minutes(db, lower, upper),
        "app_devices": await db.mobile_push_tokens.count_documents({"enabled": {"$ne": False}}),
        "years": [{"year": year, **years[year]} for year in sorted(years)],
        "games": await _games(db, [row for row in tournaments if start <= row["day"] <= end]),
        "honours": await _honours(db, start, end),
    }


# ---------------------------------------------------------------- Das Blatt
def _short_day(value: str) -> str:
    day = date.fromisoformat(value)
    return f"{day.day:02d}.{day.month:02d}."


def document(data: dict, settings: dict, club: dict, *, now: date) -> dict:
    """Das fertige Blatt, genau wie es ins PDF und in die Vorschau geht. Was 0 ist, fehlt oder ausgeblendet ist, steht nicht da."""
    hidden = set(settings.get("hidden") or [])
    start, end = date.fromisoformat(data["start"]), date.fromisoformat(data["end"])
    when = period_text(start, end)
    stand = format_official_date(now.isoformat())
    kpis = []
    for key, value, note in (("kpi:members", data["members"], f"Stand {stand}"),
                             ("kpi:discord", data["discord"], f"Stand {stand}"),
                             ("kpi:events", data["events"], when),
                             ("kpi:onsite", data["onsite"], "Check-ins im Zeitraum")):
        if value > 0 and key not in hidden:
            kpis.append({"key": key, "label": KEYS[key], "value": rounded(value)[0], "note": note})
    reach = []
    search = data.get("search")
    if search and search["impressions"] > 0 and "reach:search" not in hidden:
        note = f"erfasst seit {_short_day(search['measured_since'])}" if search["measured_since"] > data["start"] else ""
        reach.append({"key": "reach:search", "channel": "Google-Suche", "what": "Einblendungen in Suchergebnissen", "when": note,
                      "value": rounded(search["impressions"])[1]})
    for key, channel, what, value, note in (
            ("reach:sponsors", "Sponsorenflächen", "Logo-Einblendungen auf der Website", data["sponsor_views"], ""),
            ("reach:tv", "TV bei Events", "Sichtminuten der Logos auf den Vereins-Bildschirmen", data["tv_minutes"], ""),
            ("reach:app", "LionsAPP", "Geräte mit Benachrichtigungen", data["app_devices"], f"Stand {stand}")):
        if value > 0 and key not in hidden:
            reach.append({"key": key, "channel": channel, "what": what, "when": note, "value": rounded(value)[1]})
    if "reach:social" not in hidden:
        fresh_from = now - timedelta(days=SOCIAL_FRESH_DAYS)
        for row in settings.get("social") or []:
            day = date.fromisoformat(row["day"])
            if row["followers"] > 0 and fresh_from <= day <= now:
                reach.append({"key": "reach:social", "channel": row["channel"], "what": "Follower, von Hand gepflegt",
                              "when": f"Stand {_short_day(row['day'])}", "value": rounded(row["followers"])[1]})
    years = [row for row in data.get("years") or [] if row["count"] > 0][-YEARS_MAX:]
    web = club.get("web") or "lionsquad.at"
    return {
        "title": TITLE, "doc_type": DOC_TYPE,
        "kicker": f"Mediadaten · Stand {stand}",
        "meta": f"Zeitraum {when} · nur Summen, gerundet, keine Personen",
        "period": when, "stand": stand,
        "intro": settings.get("intro") or "",
        "kpis": kpis, "reach": reach,
        "years": [{"label": str(row["year"]), "count": row["count"], "onsite": rounded(row["onsite"])[0] if row["onsite"] else ""}
                  for row in years] if len(years) >= 2 and "chart" not in hidden else [],
        "games": [] if "games" in hidden else list(data.get("games") or []),
        "honours": [] if "honours" in hidden else list(data.get("honours") or [])[:3],
        "info": INFO_TEXT,
        "contact": {"role": settings.get("contact_role") or "Vorstand", "email": settings.get("contact_email") or club.get("email") or "",
                    "web": web, "qr": "" if "qr" in hidden else f"https://{web}"},
        "club_line": " · ".join(part for part in (club.get("name") or "", ", ".join(club.get("address") or []),
                                                    f"ZVR {club['zvr']}" if club.get("zvr") else "") if part),
        "filename": f"mediadaten-{end.isoformat()}.pdf",
    }


def available(data: dict, settings: dict) -> dict[str, bool]:
    """Je Schalter: Gibt es überhaupt einen Wert? So zeigt die Verwaltung, was gerade leer ist."""
    search = data.get("search") or {}
    return {
        "kpi:members": data["members"] > 0, "kpi:discord": data["discord"] > 0, "kpi:events": data["events"] > 0,
        "kpi:onsite": data["onsite"] > 0, "reach:search": bool(search.get("impressions")),
        "reach:sponsors": data["sponsor_views"] > 0, "reach:tv": data["tv_minutes"] > 0, "reach:app": data["app_devices"] > 0,
        "reach:social": bool(settings.get("social")), "chart": len([row for row in data["years"] if row["count"]]) >= 2,
        "games": bool(data["games"]), "honours": bool(data["honours"]), "qr": True,
    }

