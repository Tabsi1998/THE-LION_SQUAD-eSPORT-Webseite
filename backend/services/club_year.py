"""Das Vereinsjahr in Zahlen (#1959): der Rückblick für die Generalversammlung - Verwaltung, PDF, Beamer, öffentliche Seite.

Nicht zu verwechseln mit „Dein Jahr bei LION“ (``services/year_review.py``, #1195) - das ist der persönliche Rückblick.

- **Nur Summen, keine Personen.** Gezählt wird, was die Website schon hat: Mitglieder wie in der Statistik (#3118), Events
  und Turniere wie im Mediadaten-Blatt (#1956), Fast-Lap-Bestzeiten je Strecke (ohne Fahrer), Erfolge aus der Ehrentafel,
  Galerie-Alben, die Tageszähler der Sponsorenflächen (#1955), Dienstplan-Schichten (Anzahl, nie Namen) und die geleisteten
  Helferstunden (#1694).
- **Der eine Jahresbericht** (#1694, Entscheidung des Obmanns): Das PDF ist auch der Bericht für Hauptversammlung, Gemeinde und
  Förderanträge. Lädt es jemand mit Bereich Vereinsverwaltung, hängt die Route Einnahmen und Ausgaben aus Dolibarr an
  (``board_dashboard.finance_section``). Im Dokument für Beamer und öffentliche Seite stehen nie Geldbeträge.
- **Ein Dokument für alle Ausgaben.** ``document`` baut den Rückblick einmal; PDF, Beamer-Ansicht und öffentliche Seite
  zeigen genau diese Abschnitte. Was 0 ist oder ausgeschaltet, erscheint nirgends.
- **Gespeichert wird nur die Auswahl** je Jahr (``settings`` mit ``id = "vereinsjahr-<jahr>"``): Einleitung, ausgeblendete
  Abschnitte, ob die öffentliche Seite freigegeben ist. Die Zahlen rechnet jeder Abruf neu.
- Keine Cookies, keine Kennung, kein fremder Dienst.
"""
from __future__ import annotations

from datetime import date

from services import club_stats
from services.date_text import format_official_date, vienna_day
from services.fastlap_standings import effective_ms
from services.laptime import format_lap_time
from services.sponsor_report import COUNTED_EVENTS, COUNTED_TOURNAMENTS, now_moment, started, today

SETTINGS_PREFIX = "vereinsjahr-"
FIRST_YEAR = 2015
INTRO_MAX = 600
ROWS_MAX = 6

# Die Abschnitte in der Reihenfolge des Rückblicks - jeder lässt sich ausschalten.
SECTIONS = {
    "members": "Mitglieder",
    "events": "Events und Turniere",
    "fastlap": "Fast-Lap-Bestzeiten",
    "honours": "Erfolge und Referenzen",
    "gallery": "Highlights aus der Galerie",
    "sponsors": "Sponsoren und Partner",
    "helpers": "Danke an die Helferinnen und Helfer",
}

INFO_TEXT = ("Alle Werte sind Summen aus den Systemen des Vereins, ohne Namen von Personen und ohne Cookies. "
             "Abschnitte ohne Daten erscheinen nicht.")

# Eine Turnier-Anmeldung, die abgelehnt oder zurückgezogen ist, zählt nicht.
DROPPED_REGISTRATIONS = list(club_stats.DROPPED_REGISTRATIONS)


class YearError(ValueError):
    """Jahr unlesbar, zu früh oder in der Zukunft."""


def de_int(value: int) -> str:
    return f"{int(value):,}".replace(",", ".")


# ---------------------------------------------------------------- Jahr und Zeitraum
def parse_year(value, *, now: date | None = None) -> int:
    """Das gewählte Jahr; ohne Angabe das laufende. Zukunft und Jahre vor der Website gibt es nicht."""
    now = now or today()
    if value in (None, ""):
        return now.year
    try:
        year = int(str(value).strip())
    except ValueError as exc:
        raise YearError("Jahr bitte als Zahl angeben, etwa 2026.") from exc
    if year < FIRST_YEAR or year > now.year:
        raise YearError(f"Jahr zwischen {FIRST_YEAR} und {now.year} wählen.")
    return year


def year_range(year: int, *, now: date | None = None) -> tuple[date, date]:
    """1. Jänner bis 31. Dezember; das laufende Jahr nur bis heute."""
    now = now or today()
    return date(year, 1, 1), min(date(year, 12, 31), now)


def years_choice(*, now: date | None = None) -> list[int]:
    now = now or today()
    return list(range(now.year, max(FIRST_YEAR, now.year - 9) - 1, -1))


# ---------------------------------------------------------------- Einstellungen
def default_settings() -> dict:
    return {"intro": "", "hidden": [], "public": False}


def clean_settings(body: dict) -> dict:
    """Nur bekannte Abschnitte, die Einleitung ohne doppelte Leerzeichen und gekürzt. Absätze bleiben."""
    hidden = [key for key in SECTIONS if key in set(body.get("hidden") or [])]
    paragraphs = [" ".join(part.split()) for part in str(body.get("intro") or "").replace("\r", "").split("\n")]
    intro = "\n".join(part for part in paragraphs if part)[:INTRO_MAX]
    return {"intro": intro, "hidden": hidden, "public": bool(body.get("public"))}


async def load_settings(db, year: int) -> dict:
    stored = await db.settings.find_one({"id": f"{SETTINGS_PREFIX}{year}"}, {"_id": 0}) or {}
    return {**default_settings(), **{key: stored[key] for key in default_settings() if key in stored}}


# ---------------------------------------------------------------- Zählen
def _in(day: date | None, start: date, end: date) -> bool:
    return bool(day) and start <= day <= end


async def _members(db, year: int) -> dict:
    """Aktive und Ehrenmitglieder heute; neu ist, wessen Beginn im Jahr liegt - auch wer inzwischen ausgetreten ist."""
    from services.membership_service import ACTIVE_STATUSES

    active = await db.memberships.count_documents({"member_status": {"$in": sorted(ACTIVE_STATUSES)}})
    honorary = await db.memberships.count_documents({"member_status": "honorary"})
    # ``member_since`` ist ein Wiener Tag als Text („2026“, „2026-05“ oder „2026-05-03“) - der Anfang reicht fürs Jahr.
    new = await db.memberships.count_documents({
        "member_status": {"$nin": ["none", "pending", "blocked"]},
        "member_since": {"$gte": str(year), "$lt": str(year + 1)},
    })
    return {"active": active, "honorary": honorary, "new": new}


async def _counted(collection, query: dict, fields: dict, start: date, end: date, *, tournaments: bool = False) -> list[dict]:
    """Öffentliche Events oder Turniere, die im Jahr begonnen haben (wie im Mediadaten-Blatt)."""
    moment = now_moment()
    out = []
    async for row in collection.find(query, {"_id": 0, "id": 1, "start_date": 1, "created_at": 1, **fields}):
        when = row.get("start_date") or (row.get("created_at") if tournaments else None)
        day = vienna_day(when)
        if row.get("id") and _in(day, start, end) and started(when, moment):
            out.append({**row, "day": day})
    return out


async def _events(db, start: date, end: date) -> dict:
    from services.event_registration import seats

    events = await _counted(db.events, COUNTED_EVENTS, {"name": 1}, start, end)
    tournaments = await _counted(db.tournaments, COUNTED_TOURNAMENTS, {"title": 1}, start, end, tournaments=True)
    onsite: dict[str, int] = {}
    if events:
        async for row in db.event_registrations.find({"event_id": {"$in": [row["id"] for row in events]}, "status": "checked_in"},
                                                     {"_id": 0, "event_id": 1, "companion_count": 1}):
            onsite[row["event_id"]] = onsite.get(row["event_id"], 0) + seats(row)
    registrations: dict[str, int] = {}
    if tournaments:
        async for row in db.tournament_registrations.find(
                {"tournament_id": {"$in": [row["id"] for row in tournaments]}, "status": {"$nin": DROPPED_REGISTRATIONS}},
                {"_id": 0, "tournament_id": 1}):
            registrations[row["tournament_id"]] = registrations.get(row["tournament_id"], 0) + 1
    biggest = sorted(
        [{"label": str(row.get("name") or "Event").strip(), "day": row["day"], "value": onsite.get(row["id"], 0), "unit": "vor Ort"}
         for row in events]
        + [{"label": str(row.get("title") or "Turnier").strip(), "day": row["day"], "value": registrations.get(row["id"], 0),
            "unit": "Anmeldungen"} for row in tournaments],
        key=lambda row: (-row["value"], row["day"], row["label"].lower()),
    )
    return {
        "events": len(events), "tournaments": len(tournaments),
        "onsite": sum(onsite.values()), "registrations": sum(registrations.values()),
        "biggest": [row for row in biggest if row["value"] > 0][:ROWS_MAX],
    }


async def _fastlap(db, start: date, end: date) -> dict:
    """Je Strecke die beste gültige, offizielle Zeit im Jahr - ohne Fahrer. Nur öffentliche Challenges, keine Entwürfe."""
    challenges = {row["id"]: row async for row in db.f1_challenges.find(
        {"status": {"$ne": "draft"}, "visibility": {"$in": [None, "public"]}}, {"_id": 0, "id": 1, "title": 1})}
    if not challenges:
        return {"laps": 0, "drivers": 0, "tracks": 0, "best": []}
    tracks = {row["id"]: row async for row in db.f1_tracks.find(
        {"challenge_id": {"$in": sorted(challenges)}}, {"_id": 0, "id": 1, "name": 1, "challenge_id": 1})}
    laps = drivers = 0
    seen: set[str] = set()
    best: dict[str, int] = {}
    async for row in db.f1_lap_times.find(
            {"challenge_id": {"$in": sorted(challenges)}, "is_invalid": {"$ne": True}, "score_scope": {"$ne": "club_reference"}},
            {"_id": 0, "track_id": 1, "user_id": 1, "guest_id": 1, "time_ms": 1, "penalty_seconds": 1, "created_at": 1}):
        if not _in(vienna_day(row.get("created_at")), start, end):
            continue
        ms = effective_ms(row)
        if ms <= 0 or row.get("track_id") not in tracks:
            continue
        laps += 1
        who = row.get("user_id") or f"gast:{row.get('guest_id') or ''}"
        if who not in seen:
            seen.add(who)
            drivers += 1
        track = row["track_id"]
        best[track] = min(best.get(track, ms), ms)
    rows = sorted(
        ({"label": str(tracks[tid].get("name") or "Strecke").strip(), "value": ms, "text": format_lap_time(ms)} for tid, ms in best.items()),
        key=lambda row: row["label"].lower(),
    )
    return {"laps": laps, "drivers": drivers, "tracks": len(best), "best": rows}


async def _honours(db, start: date, end: date) -> dict:
    """Erfolge aus der Ehrentafel (Referenzen) - Podestplätze, Siege, Teilnahmen. Nur gezählt."""
    from routes.news_routes import _entry_placement, _reference_entries

    podiums = wins = entries = 0
    async for item in db.references.find({"is_active": {"$ne": False}, "visibility": {"$in": [None, "public"]}},
                                         {"_id": 0, "start_date": 1, "end_date": 1, "entries": 1, "placement": 1,
                                          "member_profile_ids": 1, "lineup": 1, "team_name": 1}):
        if not _in(vienna_day(item.get("end_date") or item.get("start_date")), start, end):
            continue
        for entry in _reference_entries(item):
            entries += 1
            place = _entry_placement(entry)
            podiums += bool(place and place <= 3)
            wins += place == 1
    return {"podiums": podiums, "wins": wins, "entries": entries}


async def _gallery(db, start: date, end: date) -> dict:
    """Öffentliche Alben des Jahres (nach Aufnahmetag, sonst Anlage) und ihre Fotos - die größten als Highlights."""
    albums = []
    async for album in db.gallery_albums.find({"published": True, "visibility": {"$in": [None, "public"]}},
                                              {"_id": 0, "id": 1, "title": 1, "taken_at": 1, "created_at": 1}):
        if album.get("id") and _in(vienna_day(album.get("taken_at") or album.get("created_at")), start, end):
            albums.append(album)
    counts: dict[str, int] = {}
    if albums:
        async for photo in db.gallery_photos.find({"album_id": {"$in": [album["id"] for album in albums]}}, {"_id": 0, "album_id": 1}):
            counts[photo["album_id"]] = counts.get(photo["album_id"], 0) + 1
    ranked = sorted(albums, key=lambda album: (-counts.get(album["id"], 0), str(album.get("title") or "").lower()))
    return {
        "albums": len(albums), "photos": sum(counts.values()),
        "highlights": [{"label": str(album.get("title") or "Album").strip(), "value": counts.get(album["id"], 0)}
                       for album in ranked if counts.get(album["id"], 0)][:ROWS_MAX],
    }


async def _sponsors(db, start: date, end: date) -> dict:
    """Anzeigen und Klicks aller Sponsorenflächen (#1955) als Summe, dazu die Namen der aktiven Sponsoren - ohne Zahlen je
    Sponsor, damit niemand die Werte eines anderen liest."""
    numbers = await club_stats.sponsor_numbers(db, start.isoformat(), end.isoformat())
    names = sorted({str(row.get("name") or "").strip() async for row in db.sponsors.find(
        {"is_active": {"$ne": False}}, {"_id": 0, "name": 1})} - {""}, key=str.lower)
    return {"views": numbers["views"], "clicks": numbers["clicks"], "partners": len(names), "names": names}


async def _helpers(db, start: date, end: date) -> dict:
    """Veröffentlichte Dienst-Schichten bei Events des Jahres - wie viele und von wie vielen Personen, nie wer."""
    event_ids = [row["id"] for row in await _counted(db.events, {"status": {"$ne": "draft"}}, {}, start, end)]
    shifts = 0
    people: set[str] = set()
    events: set[str] = set()
    if event_ids:
        async for shift in db.duty_shifts.find({"event_id": {"$in": event_ids}, "removed": {"$ne": True}},
                                               {"_id": 0, "event_id": 1, "published": 1}):
            published = shift.get("published")
            if not isinstance(published, dict) or published.get("kind", "duty") != "duty":
                continue
            shifts += 1
            events.add(shift["event_id"])
            if published.get("user_id"):
                people.add(str(published["user_id"]))
    # Helferstunden (#1694): die als geleistet erfassten Minuten, nach dem Tag des Dienstes - wie im Vorstands-Dashboard und
    # genauso gerundet (ganze Stunden, ab einer halben aufgerundet).
    minutes = 0
    async for shift in db.duty_shifts.find({"done_state": "done", "removed": {"$ne": True}, "kind": {"$ne": "break"}},
                                           {"_id": 0, "start_at": 1, "done_minutes": 1}):
        if _in(vienna_day(shift.get("start_at")), start, end):
            minutes += max(0, int(shift.get("done_minutes") or 0))
    return {"shifts": shifts, "people": len(people), "events": len(events), "hours": (minutes + 30) // 60}


async def collect(db, year: int) -> dict:
    """Alle Rohzahlen des Jahres - nur Summen."""
    start, end = year_range(year)
    return {
        "year": year, "start": start.isoformat(), "end": end.isoformat(),
        "members": await _members(db, year),
        "events": await _events(db, start, end),
        "fastlap": await _fastlap(db, start, end),
        "honours": await _honours(db, start, end),
        "gallery": await _gallery(db, start, end),
        "sponsors": await _sponsors(db, start, end),
        "helpers": await _helpers(db, start, end),
    }


# ---------------------------------------------------------------- Der Rückblick
def _tile(label: str, value: int, note: str = "") -> dict:
    return {"label": label, "value": int(value), "text": de_int(value), "note": note}


def _plural(value: int, one: str, many: str) -> str:
    return one if value == 1 else many


def _sections(data: dict, stand: str) -> dict[str, dict]:
    m, e, f, h, g, s, d = (data[key] for key in ("members", "events", "fastlap", "honours", "gallery", "sponsors", "helpers"))
    return {
        "members": {
            "tiles": [_tile("Neue Mitglieder", m["new"], f"Beginn {data['year']}"), _tile("Mitglieder", m["active"], f"Stand {stand}"),
                      _tile("Ehrenmitglieder", m["honorary"], f"Stand {stand}")],
            "rows": [],
        },
        "events": {
            "tiles": [_tile("Events", e["events"]), _tile("Turniere", e["tournaments"]),
                      _tile("Teilnehmer vor Ort", e["onsite"], "Check-ins bei Events"),
                      _tile("Turnier-Anmeldungen", e["registrations"])],
            "rows": [{"label": row["label"], "note": format_official_date(row["day"].isoformat()),
                      "text": f"{de_int(row['value'])} {row['unit']}"} for row in e["biggest"]],
            "rows_title": "Die größten",
        },
        "fastlap": {
            "tiles": [_tile(_plural(f["laps"], "Gewertete Runde", "Gewertete Runden"), f["laps"]),
                      _tile("Fahrerinnen und Fahrer", f["drivers"]), _tile(_plural(f["tracks"], "Strecke", "Strecken"), f["tracks"])],
            "rows": [{"label": row["label"], "note": "", "text": row["text"]} for row in f["best"]],
            "rows_title": "Bestzeit je Strecke",
        },
        "honours": {
            "tiles": [_tile(_plural(h["wins"], "Sieg", "Siege"), h["wins"]),
                      _tile(_plural(h["podiums"], "Podestplatz", "Podestplätze"), h["podiums"]),
                      _tile(_plural(h["entries"], "Teilnahme", "Teilnahmen"), h["entries"], "an externen Turnieren")],
            "rows": [],
        },
        "gallery": {
            "tiles": [_tile(_plural(g["albums"], "Album", "Alben"), g["albums"]), _tile("Fotos", g["photos"])],
            "rows": [{"label": row["label"], "note": "", "text": f"{de_int(row['value'])} {_plural(row['value'], 'Foto', 'Fotos')}"}
                     for row in g["highlights"]],
            "rows_title": "Die größten Alben",
        },
        "sponsors": {
            "tiles": [_tile(_plural(s["partners"], "Sponsor oder Partner", "Sponsoren und Partner"), s["partners"], f"Stand {stand}"),
                      _tile("Logo-Einblendungen", s["views"], "auf der Website"), _tile("Klicks auf Sponsoren", s["clicks"])],
            "names": list(s["names"]),
            "rows": [],
        },
        "helpers": {
            "tiles": [_tile(_plural(d["shifts"], "Schicht", "Schichten"), d["shifts"]),
                      _tile("Helferinnen und Helfer", d["people"]), _tile("Events mit Dienstplan", d["events"]),
                      _tile(_plural(d.get("hours", 0), "Helferstunde", "Helferstunden"), d.get("hours", 0), "geleistet")],
            "rows": [],
            "lead": "Danke an alle, die mit angepackt haben.",
        },
    }


def _present(section: dict) -> bool:
    return any(tile["value"] > 0 for tile in section["tiles"])


def document(data: dict, settings: dict, *, now: date | None = None) -> dict:
    """Der fertige Rückblick, genau so für PDF, Beamer und öffentliche Seite. Kacheln mit 0 fallen weg, Abschnitte ohne
    Wert oder ausgeschaltet erscheinen nicht."""
    now = now or today()
    hidden = set(settings.get("hidden") or [])
    stand = format_official_date(now.isoformat())
    year = int(data["year"])
    sections = []
    for key, section in _sections(data, stand).items():
        if key in hidden or not _present(section):
            continue
        tiles = [tile for tile in section["tiles"] if tile["value"] > 0]
        sections.append({"key": key, "title": SECTIONS[key], **section, "tiles": tiles})
    running = data["end"] < f"{year}-12-31"
    return {
        "year": year,
        "title": f"Das Vereinsjahr {year}",
        "kicker": "Jahresrückblick · Generalversammlung",
        "meta": (f"01.01.–{format_official_date(data['end'])} · " if running else f"Jahr {year} · ") + "nur Summen, keine Personen",
        "stand": stand,
        "running": running,
        "intro": settings.get("intro") or "",
        "sections": sections,
        "info": INFO_TEXT,
        "filename": f"vereinsjahr-{year}.pdf",
    }


def available(data: dict) -> dict[str, bool]:
    """Je Abschnitt: Gibt es überhaupt einen Wert? So zeigt die Verwaltung, was leer bleibt."""
    return {key: _present(section) for key, section in _sections(data, "").items()}


def public_document(doc: dict) -> dict:
    """Für die öffentliche Seite: dieselben Abschnitte, ohne Dateiname."""
    return {key: value for key, value in doc.items() if key != "filename"}
