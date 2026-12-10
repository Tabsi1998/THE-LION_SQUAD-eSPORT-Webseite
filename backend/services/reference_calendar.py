"""Kalender externer Serien (#1742) - ohne Datenbank: Wiener Tag eines Termins, Status je Termin, Hinweise auf Lücken
und der Parser für eingefügte Terminlisten.

- **Zeit:** ein Termin hat einen Wiener Tag (``club_day``, „JJJJ-MM-TT“) und, wenn eine Uhrzeit bekannt ist, einen
  Zeitpunkt in UTC (``starts_at``). Gezählt wird nur in Wiener Tagen; „heute“ liefert ``dolibarr_policy.club_today()``.
  Zur Zeitumstellung: eine Uhrzeit, die es nicht gibt, wird abgelehnt; eine doppelte meint die erste (Sommerzeit).
  So kann der Vereinskalender (``calendar_items``, Stufe 2) Titel, Ort, Tag und Zeitpunkt später unverändert übernehmen.
- **Status** (``round_status``): gespeichert sind nur geplant, gewertet, abgesagt und verschoben; gerechnet werden
  „heute“ und „Ergebnis fehlt“ (Tag vorbei, kein veröffentlichtes Ergebnis). Abgesagt fehlt nie.
- **Hinweis:** ein Termin ohne Ergebnis, nach dem schon eine Runde gewertet ist, wird genannt („abgesagt?“) statt still
  übergangen.
- **Einfügen** (``parse_round_lines``): je Zeile Kürzel, Datum, optional Uhrzeit und Ort in beliebiger Reihenfolge,
  getrennt durch Leerzeichen, ``·``, ``|``, ``;`` oder Tabulator - etwa „R1 · 05.11. · Ort“. Ohne Jahr gilt das erste
  Jahr der Saison, und springt das Datum zurück, das nächste Jahr. Ohne Datum folgt der nächste Standard-Wochentag der
  Serie (sonst eine Woche) nach der Zeile davor, ohne Uhrzeit die Standard-Uhrzeit. Aus dem Ort kommt das Land
  (``country_code``, #1925) - etwa „R1 · 18.06.2026 · Aserbaidschan“. Ein Lauf am Kürzel („R1S“, „R1 Sprint“, „R1 Q“,
  #1930) kommt nach ``session`` statt in den Ort (``race_weekend.take_code``); die Ablauf je Runde legt
  ``race_weekend.expand_paste`` an. Gegner und Spieltag-Zeitraum der Team-Liga liest der Parser nicht mehr (#2025,
  Teil 3); ein Zeitraum wie „13.–15.06.“ oder „13.06.–15.06.2026“ wird zum ersten Tag (``_take_first_day``), damit der
  Rest weder als Datum noch als Ort zählt. Ein gespeichertes ``club_day_end`` alter Termine gilt weiter: bis zum
  letzten Tag ist der Termin „heute“.
- **Termin offen** (#2015): „offen“, „?“ oder „tbd“ an Stelle des Datums heißt kein Datum (``open``) - optional mit
  Uhrzeit (sonst die Standard-Uhrzeit, gemerkt als ``time``, bis das Datum nachgetragen wird) und Ort. Eine Zeile
  danach ohne Datum rechnet vom letzten Datum weiter. ``missing_codes`` nennt die Kürzel für „fehlende Termine
  anlegen“ (``planned_rounds`` der Saison).
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from services.dolibarr_policy import CLUB_TZ
from services.race_weekend import GAP, annotate, take_code
from services import series_kinds
from services.round_countries import detect_country
from services.series_standings import ordered_rounds
from services.date_text import as_utc, format_moment

# Ein Zeitraum in einer Terminzeile (nach dem Zusammenfassen höchstens ein Leerzeichen zwischen zwei Teilen).
_WINDOW = re.compile(
    r"(?<![\d.])(\d{1,2})\.(?:(\d{1,2})\.(\d{4}|\d{2})?)? ?[–-] ?(\d{1,2})\.(\d{1,2})\.(\d{4}|\d{2})?(?!\d)")

STATES = ("planned", "today", "missing", "cancelled", "postponed", "scored")
MAX_LINES = 200
MAX_CODE = 20
MAX_VENUE = 160

_ISO_DATE = re.compile(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
_DOT_DATE = re.compile(r"(?<![\d.])(\d{1,2})\.(\d{1,2})\.(\d{4}|\d{2})?(?![\d])")
_CLOCK = re.compile(r"(?<![\d:])(\d{1,2}):(\d{2})(?:\s*Uhr)?(?![\d:])", re.IGNORECASE)
_SPLIT = re.compile(r"[·|;]| [–-] ")
_YEAR = re.compile(r"(?<!\d)(\d{4})(?!\d)")


# ---------------------------------------------------------------- Zeit
class ClockError(ValueError):
    """Eine Wiener Uhrzeit, die es an diesem Tag nicht gibt (Umstellung auf Sommerzeit)."""


def vienna_start(day: str | None, clock: str | None) -> str | None:
    """Wiener Tag und Uhrzeit („HH:MM“) als Zeitpunkt in UTC (ISO); ohne Uhrzeit ``None`` - dann zählt nur der Tag.

    Zeitumstellung: Eine Uhrzeit, die es nicht gibt (letzter Sonntag im März, 02:00–02:59), lehnt ``ClockError`` ab.
    Eine Uhrzeit, die es zweimal gibt (letzter Sonntag im Oktober, 02:00–02:59), meint die erste - noch Sommerzeit,
    wie ``fromViennaInput`` im Web."""
    if not day or not clock:
        return None
    wall = datetime.combine(date.fromisoformat(day), datetime.strptime(clock, "%H:%M").time())
    instant = wall.replace(tzinfo=CLUB_TZ, fold=0).astimezone(timezone.utc)
    if instant.astimezone(CLUB_TZ).replace(tzinfo=None) != wall:
        raise ClockError(clock_gap_message(day, clock))
    return instant.isoformat()


def clock_gap_message(day: str, clock: str) -> str:
    """Die Meldung für eine Uhrzeit, die es nicht gibt - aus den Eingaben gebaut, nie aus einer Ausnahme."""
    try:
        shown = format_moment(date.fromisoformat(day))
    except ValueError:
        shown = "diesem Tag"
    return f"{clock} Uhr gibt es am {shown} in Wien nicht (Umstellung auf Sommerzeit)."


def club_day_of(value) -> str | None:
    """Der Wiener Tag eines Zeitpunkts (Text oder datetime; ohne Zone gilt UTC)."""
    if not value:
        return None
    moment = _instant(value)
    return moment.astimezone(CLUB_TZ).date().isoformat()


def vienna_clock(value) -> str | None:
    """Die Wiener Uhrzeit („HH:MM“) eines Zeitpunkts."""
    if not value:
        return None
    moment = _instant(value)
    return moment.astimezone(CLUB_TZ).strftime("%H:%M")


def _instant(value) -> datetime:
    """Ein gespeicherter Zeitpunkt - ohne Zone die Wiener Uhr (#1568). Unlesbares bleibt ein Fehler wie bisher."""
    moment = as_utc(value)
    if moment is None:
        raise ValueError(f"Kein Zeitpunkt: {value!r}")
    return moment


# ---------------------------------------------------------------- Status
def round_status(rnd: dict, has_result: bool, today: str) -> str:
    """Status eines Termins am Wiener Tag ``today``: ``planned``, ``today``, ``missing`` (Ergebnis fehlt),
    ``cancelled``, ``postponed`` (neuer Tag liegt noch vor uns) oder ``scored``."""
    stored = rnd.get("status") or "planned"
    if stored == "cancelled":
        return "cancelled"
    if has_result or stored == "scored":
        return "scored"
    day = rnd.get("club_day") or club_day_of(rnd.get("starts_at"))
    last = max(day, rnd.get("club_day_end") or day) if day else None  # Zeitraum alter Termine (#1931)
    if day and day <= today <= last:
        return "today"
    if last and last < today:
        return "missing"
    return "postponed" if stored == "postponed" else "planned"


def round_label(rnd: dict, position: int) -> str:
    """Kürzel eines Termins (sonst „Termin N“), mit Lauf (#1930): „R1 Sprint“."""
    code = (rnd.get("code") or "").strip() or f"Termin {position}"
    session = " ".join(str(rnd.get("session") or "").split())
    return f"{code} {session}" if session else code


def calendar_view(rounds: list[dict], result_round_ids, today: str) -> dict:
    """Der Kalender einer Serie in Reihenfolge, ohne archivierte Termine: je Termin ``position`` und ``state``, dazu
    ``counts`` je Status und ``hints`` für Termine ohne Ergebnis, nach denen schon gewertet wurde."""
    with_results = set(result_round_ids or ())
    active = [item for item in ordered_rounds(rounds) if not item.get("archived_at")]
    out = []
    for position, item in enumerate(active, start=1):
        out.append({**item, "position": position,
                    "state": round_status(item, item.get("id") in with_results, today)})
    counts = {state: sum(1 for item in out if item["state"] == state) for state in STATES}
    hints = []
    for index, item in enumerate(out):
        if item["state"] != "missing":
            continue
        later = next((other for other in out[index + 1:] if other["state"] == "scored"), None)
        if later:
            label = round_label(item, item["position"])
            hints.append({"round_id": item["id"], "text": (
                f"{label} hat kein Ergebnis, obwohl {round_label(later, later['position'])} schon gewertet ist – "
                "abgesagt?")})
    return {"rounds": out, "counts": counts, "hints": hints}


# ---------------------------------------------------------------- Einfügen
def _next_weekday(after: date, weekday: int | None) -> date:
    if weekday is None:
        return after + timedelta(days=7)
    return after + timedelta(days=(weekday - after.weekday() - 1) % 7 + 1)


def _clean_venue(text: str) -> str:
    # Erst Leerraum zusammenfassen (linear), dann ohne \s-Wiederholungen trennen - CodeQL: kein Regex, der bei vielen
    # Leerzeichen hintereinander langsam wird.
    flat = " ".join(str(text or "").replace("\t", "|").split())
    parts = [part.strip(" ,") for part in _SPLIT.split(flat)]
    return " · ".join(" ".join(part.split()) for part in parts if part.strip(" ,"))


# Wörter, die an Stelle des Datums „Termin offen“ heißen (#2015) - ohne Groß/klein, auch mit Trennzeichen daran.
OPEN_WORDS = frozenset({"offen", "?", "tbd"})
_WORD_EDGES = " ,;|·()[]"


def _take_first_day(text: str) -> str:
    """Aus einem Zeitraum („13.–15.06.“, „13.06.–15.06.2026“) wird sein erster Tag - das Ende fällt weg."""
    line = " ".join(str(text or "").split())
    found = _WINDOW.search(line)
    if not found:
        return text
    start_day, start_month, start_year, _end_day, end_month, end_year = found.groups()
    month = start_month or end_month  # „13.–15.06.“: der Monat steht nur am Ende
    year = start_year or (end_year if not start_month else None)
    return line[:found.start()] + f"{int(start_day):02d}.{int(month):02d}." + (year or "") + line[found.end():]


def _take_open(text: str) -> tuple[str, bool]:
    """Ein Wort „offen“, „?“ oder „tbd“ aus der Zeile nehmen (ohne regulären Ausdruck) - an seiner Stelle bleibt die
    Lücke als Trenner wie bei Datum und Uhrzeit."""
    words = str(text or "").split(" ")
    found = False
    for index, word in enumerate(words):
        if word.strip(_WORD_EDGES).casefold() in OPEN_WORDS and word.strip(_WORD_EDGES):
            words[index] = f" {GAP} "
            found = True
    return " ".join(words), found


def _code_parts(code) -> tuple[str, int] | None:
    """„T7“ → („T“, 7), „Runde 3“ → („Runde “, 3); sonst ``None``."""
    text = " ".join(str(code or "").split())
    digits = len(text) - len(text.rstrip("0123456789"))
    if not digits or digits == len(text) or not text[:-digits].strip():
        return None
    return text[:-digits], int(text[-digits:])


def missing_codes(rounds: list[dict], count: int, fallback: str = "T") -> list[str]:
    """Kürzel für ``count`` neue Termine („fehlende Termine anlegen“, #2015): nach dem höchsten Kürzel mit Zahl und
    dessen Vorsatz („T4“ → T5, T6 …), ohne solche Kürzel ``fallback`` ab der Zahl der Termine plus eins. Nie ein Kürzel,
    das es in der Saison schon gibt (archivierte zählen mit)."""
    parts = [(index, found) for index, item in enumerate(ordered_rounds(rounds))
             if (found := _code_parts(item.get("code")))]
    if parts:
        prefix = max(parts, key=lambda pair: (pair[1][1], pair[0]))[1][0]
        number = max(found[1] for _, found in parts if found[0].casefold() == prefix.casefold())
    else:
        prefix, number = fallback, len([item for item in rounds if not item.get("archived_at")])
    used = {"".join(str(item.get("code") or "").split()).casefold() for item in rounds}
    out: list[str] = []
    while len(out) < count:
        number += 1
        code = f"{prefix}{number}"
        if "".join(code.split()).casefold() not in used:
            out.append(code)
    return out


def planned_status(rounds: list[dict], planned, weekend: dict | None = None) -> dict | None:
    """Geplante Termine der Saison (#2015) gegen den Kalender: ``{"planned", "count", "missing"}`` - gezählt werden
    Wertungsrunden wie im Fortschritt der Serienseite (ohne Finale, ohne Termine außerhalb der Wertung, ohne
    abgesagte, ohne archivierte; Läufe einer Runde zählen einmal). ``None`` ohne geplante Zahl."""
    if not planned:
        return None
    active = annotate([dict(item) for item in rounds if not item.get("archived_at")], weekend)
    units = {item.get("weekend") or item.get("id") for item in active
             if item.get("kind") != "final" and item.get("counts", True) is not False
             and item.get("status") != "cancelled"}
    return {"planned": int(planned), "count": len(units), "missing": max(int(planned) - len(units), 0)}


def parse_round_lines(text: str, *, season: str | None, today: str, default_weekday: int | None,
                      default_time: str | None, kind: str | None = None) -> dict:
    """Eine eingefügte Terminliste als ``{"rows": [...], "errors": [...]}``. Hat eine Zeile einen Fehler, gibt es keine
    Zeilen - übernommen wird nur eine fehlerfreie Liste. Jede Zeile nennt ihre Nummer (``line``).

    Art-Profil (#2024, ``kind``): Eine Art ohne Ort (Turnierserie) liest keinen Ort, kein Land und keinen Gegner - was
    nach Kürzel, Datum und Uhrzeit übrig bleibt, fällt weg. Bei ihr ist eine Zeile ohne Datum ein offener Termin wie
    „offen“ (Entscheidung des Obmanns 26.10.); die Rennliga bekommt weiter den nächsten Wochentag."""
    places = kind is None or series_kinds.shows(kind, "venue")
    open_without_day = kind is not None and series_kinds.shows(kind, "day_rounds")
    lines = [(number, raw.strip()) for number, raw in enumerate(str(text or "").splitlines(), start=1)]
    lines = [(number, raw) for number, raw in lines if raw and not raw.startswith("#")]
    if len(lines) > MAX_LINES:
        return {"rows": [], "errors": [{"line": None, "text": "",
                                        "message": f"Höchstens {MAX_LINES} Termine auf einmal."}]}
    year_match = _YEAR.search(str(season or ""))
    year = int(year_match.group(1)) if year_match else int(today[:4])
    rows, errors = [], []
    previous: date | None = None
    for number, raw in lines:
        rest, marked_open = _take_open(_take_first_day(raw))
        day: date | None = None
        error = None
        iso = _ISO_DATE.search(rest)
        dot = None if iso else _DOT_DATE.search(rest)
        if iso or dot:
            match = iso or dot
            if iso:
                y, m, d = int(iso.group(1)), int(iso.group(2)), int(iso.group(3))
                shown = match.group(0)
            else:
                d, m = int(dot.group(1)), int(dot.group(2))
                given = dot.group(3)
                y = (2000 + int(given) if len(given) == 2 else int(given)) if given else None
                shown = f"{d:02d}.{m:02d}." + (given or "")
            # Die Lücke bleibt als Trenner sichtbar (``GAP``) - für ein Lauf-Wort davor („R1 Sprint 07.03. Spa“).
            rest = rest[:match.start()] + f" {GAP} " + rest[match.end():]
            try:
                if y is None:
                    # Erst das Jahr, dann das Datum - sonst scheitert der 29.02. am Jahr vor dem Schaltjahr.
                    y = previous.year if previous else year
                    if previous and (m, d) < (previous.month, previous.day):
                        y += 1
                day = date(y, m, d)
            except ValueError:
                error = f"Datum {shown} gibt es nicht."
        clock = None
        found = _CLOCK.search(rest)
        if found and not error:
            hours, minutes = int(found.group(1)), int(found.group(2))
            if hours > 23 or minutes > 59:
                error = f"Uhrzeit {found.group(1)}:{found.group(2)} gibt es nicht."
            clock = f"{hours:02d}:{minutes:02d}"
            rest = rest[:found.start()] + f" {GAP} " + rest[found.end():]
        code, session, rest = take_code(rest)
        if kind is not None and not series_kinds.shows(kind, "session"):
            session = None  # #2024: eine Art ohne Läufe kennt keinen Lauf am Kürzel
        venue = (_clean_venue(rest) or None) if places else None
        undated = False
        # Termin offen (#2015): kein Datum, kein vorgeschlagener Tag - und die Zeile rechnet nicht weiter.
        is_open = (marked_open or open_without_day) and day is None and not error
        if not error and day is None and not is_open:
            if previous is None:
                error = "Datum fehlt (TT.MM.) – oder „offen“ für einen Termin ohne Datum."
            else:
                day = _next_weekday(previous, default_weekday)
                undated = True
        if not error and venue and len(venue) > MAX_VENUE:
            error = f"Ort ist zu lang (höchstens {MAX_VENUE} Zeichen)."
        if not error and code and len(code) > MAX_CODE:
            error = f"Kürzel ist zu lang (höchstens {MAX_CODE} Zeichen)."
        clock = clock or default_time
        starts_at = None
        if not error and day is not None:
            try:
                starts_at = vienna_start(day.isoformat(), clock)
            except ClockError:
                error = clock_gap_message(day.isoformat(), clock)
        if error:
            errors.append({"line": number, "text": raw, "message": error})
            continue
        previous = day or previous
        warning = None
        if default_weekday is not None and day and not undated and day.weekday() != default_weekday:
            warning = "Nicht am Standard-Wochentag."
        rows.append({"line": number, "text": raw, "code": code, "session": session, "venue": venue,
                     "day": day.isoformat() if day else None, "open": day is None,
                     "time": clock, "starts_at": starts_at, "derived_day": undated,
                     "warning": warning, "country_code": detect_country(venue)})
    return {"rows": [] if errors else rows, "errors": errors}
