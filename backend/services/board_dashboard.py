"""Vorstands-Dashboard (#1694): die Entwicklung des Vereins über fünf Jahre, nur für den Bereich Vereinsverwaltung.

Einen eigenen Jahresbericht gibt es nicht (Entscheidung des Obmanns, 07.12.2026): Der Jahresbericht ist das PDF des
Vereinsjahrs (``services/club_year.py``, #1959). Wer Vereinsverwaltung hat, bekommt darin zusätzlich Einnahmen und Ausgaben
(``finance_section``); Beamer und öffentliche Seite zeigen sie nie.

- **Nur Summen, keine Personen.** Keine Namen, keine Kennungen, keine Einzelbuchungen - auch nicht in der Antwort an den Browser.
- **Mitglieder:** wer im Jahr eingetreten ist (``member_since``), wer ausgetreten ist (Ende der Mitgliedschaft aus Dolibarr,
  ``dolibarr.membership_ends``) und der Stand am Jahresende. Ruhende Mitglieder zählen mit. Ehemalige ohne bekanntes Ende und
  Mitglieder ohne bekannten Beginn fehlen im Verlauf - die Zahl steht als Hinweis da, statt still zu raten.
- **Aktiv dabei:** wer in dem Jahr Mitglied war und mindestens einen Check-in bei einem Event, eine Turnier-Anmeldung oder
  einen geleisteten Dienst hatte.
- **Events und Turniere:** alle stattgefundenen (ohne Entwürfe, Absagen und Liga-Spieltage), auch die nur für Mitglieder. Besuche
  sind Check-ins samt Begleitung, Teilnahmen die gültigen Turnier-Anmeldungen.
- **Helferstunden:** die als geleistet erfassten Minuten am Dienstplan (``services/duty_done.py``), nach dem Tag des Dienstes.
- **Einnahmen und Ausgaben:** die Bewegungen aller Bankkonten in Dolibarr (nur lesen, Recht „Bankkonten einsehen“), ohne
  Eröffnungssaldo, bis heute und nur Konten in Euro. Eine Umbuchung zwischen zwei eigenen Konten zählt weder als Einnahme
  noch als Ausgabe. Erkannt wird sie an Dolibarrs eigener Verknüpfung (Art ``banktransfert``); nachgefragt wird nur bei
  Paaren mit gleichem Tag und gleichem Betrag auf zwei Konten, nicht bei jeder Buchung. Ist Dolibarr nicht verbunden oder antwortet nicht, steht der Grund da - die
  übrigen Zahlen bleiben.
- Gespeichert wird nichts in der Datenbank. Das Ergebnis bleibt fünf Minuten im Speicher des Servers, damit Dashboard,
  Vorschau und PDF des Vereinsjahrs Dolibarr nicht je einzeln abfragen.
"""
from __future__ import annotations

import asyncio
import time
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

from services import club_stats
from services.club_year import FIRST_YEAR
from services.date_text import format_official_date, vienna_day
from services.sponsor_report import now_moment, started, today

TREND_YEARS = 5
EVENTS = {"status": {"$nin": ["draft", "cancelled"]}}
TOURNAMENTS = {"status": {"$nin": ["draft", "cancelled"]}, "league_context": None}
DROPPED_REGISTRATIONS = list(club_stats.DROPPED_REGISTRATIONS)
# Kein Mitglied (nie gewesen oder noch nicht aufgenommen) - fehlt im Verlauf ganz.
NON_MEMBER_STATUSES = {"none", "pending", "blocked"}
# Eröffnungssaldo eines Kontos - keine Bewegung im Jahr.
OPENING_BALANCE = "SOLD"
# Mehr Bewegungen je Konto und Zeitraum liest der Bericht nicht - darüber steht ein Hinweis.
LINES_MAX = 20000
# Art der Verknüpfung, mit der Dolibarr die beiden Hälften einer Umbuchung verbindet (``POST /bankaccounts/transfer`` und
# Oberfläche „Überweisung zwischen Konten“).
TRANSFER_LINK = "banktransfert"
# Höchstens so viele Paare fragt ein Abruf bei Dolibarr nach; darüber hinaus gilt das Paar ohne Nachfrage als Umbuchung.
LINK_CHECKS_MAX = 200

FINANCE_TEXTS = {
    "off": "Dolibarr ist nicht verbunden - Einnahmen und Ausgaben fehlen.",
    "forbidden": "Der Website-Benutzer in Dolibarr darf die Bankkonten nicht lesen (Recht „Bankkonten einsehen“).",
    "empty": "In Dolibarr gibt es noch kein Bankkonto.",
}

FINANCE_TITLE = "Einnahmen und Ausgaben"


def whole_hours(minutes: int) -> int:
    """Geleistete Minuten als ganze Stunden, ab einer halben aufgerundet - im Dashboard und im PDF dieselbe Zahl."""
    return (max(0, int(minutes)) + 30) // 60


def trend_years(year: int) -> list[int]:
    return list(range(max(FIRST_YEAR, year - TREND_YEARS + 1), year + 1))


def _since_year(value) -> int | None:
    text = str(value or "").strip()
    return int(text[:4]) if len(text) >= 4 and text[:4].isdigit() else None


def _day(value) -> date | None:
    """Ein Tag aus Dolibarr: Unix-Sekunden oder ``JJJJ-MM-TT``."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.strip().isdigit()):
        try:
            return vienna_day(datetime.fromtimestamp(int(value), tz=timezone.utc))
        except (OverflowError, OSError, ValueError):
            return None
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        return None


# ---------------------------------------------------------------- Mitglieder
async def _members(db, years: list[int], now: date) -> tuple[dict[int, dict], dict]:
    """Der Verlauf der Mitglieder und je Nutzer die Jahre, in denen er Mitglied war (für „Aktiv dabei“).

    Ruhende Mitglieder (``inactive``) sind weiter Mitglied, nur Ehemalige (``former``) sind ausgetreten. Ein Austritt in der
    Zukunft (gekündigt, aber noch bezahlt) zählt erst ab dann."""
    from services.membership_service import ACTIVE_STATUSES

    rows = {year: {"new": 0, "left": 0, "total": 0} for year in years}
    unknown_exit = 0
    unknown_since = 0
    active_now = 0
    member_years: dict[str, set[int]] = {}
    fields = {"_id": 0, "user_id": 1, "member_status": 1, "member_since": 1, "dolibarr.membership_ends": 1}
    async for row in db.memberships.find({}, fields):
        status = str(row.get("member_status") or "none")
        if status in NON_MEMBER_STATUSES:
            continue
        active_now += status in ACTIVE_STATUSES
        since = _since_year(row.get("member_since"))
        ends = _day((row.get("dolibarr") or {}).get("membership_ends")) if status == "former" else None
        if status == "former" and not ends:
            unknown_exit += 1
            continue
        if ends and ends > now:
            ends = None
        if since is None:
            unknown_since += 1
            continue
        held = member_years.setdefault(str(row.get("user_id") or ""), set())
        for year in years:
            if since == year:
                rows[year]["new"] += 1
            if ends and ends.year == year:
                rows[year]["left"] += 1
            if since <= year and (not ends or ends >= date(year, 1, 1)):
                held.add(year)
            if since <= year and (not ends or ends > date(year, 12, 31)):
                rows[year]["total"] += 1
    member_years.pop("", None)
    return rows, {"active_now": active_now, "unknown_exit": unknown_exit, "unknown_since": unknown_since,
                  "users": member_years}


# ---------------------------------------------------------------- Events, Turniere, Dienste
async def _started(collection, query: dict, start: date, end: date, *, tournaments: bool = False) -> dict[str, int]:
    """Kennung → Jahr für alles, was im Zeitraum begonnen hat."""
    moment = now_moment()
    out = {}
    async for row in collection.find(query, {"_id": 0, "id": 1, "start_date": 1, "created_at": 1}):
        when = row.get("start_date") or (row.get("created_at") if tournaments else None)
        day = vienna_day(when)
        if row.get("id") and day and start <= day <= end and started(when, moment):
            out[row["id"]] = day.year
    return out


async def _activity(db, years: list[int], start: date, end: date, members: dict[str, set[int]]) -> dict[int, dict]:
    from services.event_registration import seats

    rows = {year: {"events": 0, "visits": 0, "tournaments": 0, "participations": 0, "shifts": 0, "minutes": 0} for year in years}
    people: dict[int, set[str]] = {year: set() for year in years}
    helpers: dict[int, set[str]] = {year: set() for year in years}
    events = await _started(db.events, EVENTS, start, end)
    for year in events.values():
        rows[year]["events"] += 1
    if events:
        async for reg in db.event_registrations.find({"event_id": {"$in": sorted(events)}, "status": "checked_in"},
                                                     {"_id": 0, "event_id": 1, "user_id": 1, "companion_count": 1}):
            year = events[reg["event_id"]]
            rows[year]["visits"] += seats(reg)
            if reg.get("user_id"):
                people[year].add(str(reg["user_id"]))
    tournaments = await _started(db.tournaments, TOURNAMENTS, start, end, tournaments=True)
    for year in tournaments.values():
        rows[year]["tournaments"] += 1
    if tournaments:
        async for reg in db.tournament_registrations.find(
                {"tournament_id": {"$in": sorted(tournaments)}, "status": {"$nin": DROPPED_REGISTRATIONS}},
                {"_id": 0, "tournament_id": 1, "user_id": 1}):
            year = tournaments[reg["tournament_id"]]
            rows[year]["participations"] += 1
            if reg.get("user_id"):
                people[year].add(str(reg["user_id"]))
    async for shift in db.duty_shifts.find({"done_state": "done", "removed": {"$ne": True}, "kind": {"$ne": "break"}},
                                           {"_id": 0, "start_at": 1, "done_minutes": 1, "user_id": 1}):
        day = vienna_day(shift.get("start_at"))
        if not day or not start <= day <= end:
            continue
        rows[day.year]["shifts"] += 1
        rows[day.year]["minutes"] += max(0, int(shift.get("done_minutes") or 0))
        if shift.get("user_id"):
            helpers[day.year].add(str(shift["user_id"]))
            people[day.year].add(str(shift["user_id"]))
    for year in years:
        rows[year]["helpers"] = len(helpers[year])
        # Nur wer in diesem Jahr Mitglied war - Gast-Besuche vor dem Eintritt oder nach dem Austritt zählen nicht.
        rows[year]["active_members"] = sum(1 for user in people[year] if year in members.get(user, ()))
    return rows


# ---------------------------------------------------------------- Finanzen aus Dolibarr
def _cents(value) -> int | None:
    try:
        return int((Decimal(str(value).strip()) * 100).quantize(Decimal(1)))
    except (InvalidOperation, ValueError):
        return None


def clean_lines(lines: list[dict], years: list[int]) -> list[dict]:
    """Die zählbaren Bewegungen: ohne Eröffnungssaldo, mit Betrag in Cent und Buchungstag im Verlauf."""
    clean = []
    for line in lines:
        if str(line.get("fk_type") or "").upper() == OPENING_BALANCE:
            continue
        cents, day = _cents(line.get("amount")), _day(line.get("dateo") or line.get("datev"))
        if not cents or not day or day.year not in years:
            continue
        clean.append({"id": str(line.get("id") or line.get("rowid") or ""), "account": str(line.get("fk_account") or ""),
                      "cents": cents, "day": day})
    return clean


def transfer_pairs(clean: list[dict]) -> list[tuple[dict, dict]]:
    """Mögliche Umbuchungen: am selben Tag derselbe Betrag einmal ab und einmal zu, auf zwei verschiedenen Konten. Ein Durchlauf
    über Gruppen (Tag, Betrag) statt jede Buchung gegen jede andere."""
    groups: dict[tuple[date, int], dict[str, list[dict]]] = {}
    for line in clean:
        group = groups.setdefault((line["day"], abs(line["cents"])), {"out": [], "in": []})
        group["out" if line["cents"] < 0 else "in"].append(line)
    pairs = []
    for group in groups.values():
        incoming = list(group["in"])
        for out in group["out"]:
            match = next((inc for inc in incoming if inc["account"] != out["account"]), None)
            if match is not None:
                incoming.remove(match)
                pairs.append((out, match))
    return pairs


def sum_lines(clean: list[dict], years: list[int], transfers: list[tuple[dict, dict]]) -> dict[int, dict]:
    """Einnahmen und Ausgaben je Jahr in Cent; die übergebenen Umbuchungen fallen weg."""
    used = {id(line) for pair in transfers for line in pair}
    rows = {year: {"income": 0, "expenses": 0} for year in years}
    for line in clean:
        if id(line) in used:
            continue
        key = "income" if line["cents"] > 0 else "expenses"
        rows[line["day"].year][key] += abs(line["cents"])
    return rows


async def confirmed_transfers(client, pairs: list[tuple[dict, dict]]) -> list[tuple[dict, dict]]:
    """Die Paare, die Dolibarr selbst als Umbuchung verknüpft hat. Nachgefragt wird an der abgehenden Buchung; ohne Kennung
    oder über ``LINK_CHECKS_MAX`` hinaus, und wenn die Nachfrage scheitert, gilt das Paar weiter als Umbuchung. Kennt Dolibarr
    den Endpunkt nicht (404, ältere Version) oder darf der Benutzer ihn nicht lesen, fragt der Abruf nicht weiter nach - dann
    gelten alle übrigen Paare ohne Nachfrage als Umbuchung."""
    from services.dolibarr_client import DolibarrError

    confirmed = []
    unknown = False
    for index, (out, inc) in enumerate(pairs):
        if unknown or index >= LINK_CHECKS_MAX or not out["id"].isdigit() or not out["account"].isdigit():
            confirmed.append((out, inc))
            continue
        try:
            links = await client.bank_line_links(int(out["account"]), int(out["id"]))
        except DolibarrError:
            links = None
        if links is None:
            unknown = True
            confirmed.append((out, inc))
            continue
        if any(str(link.get("type") or "") == TRANSFER_LINK and str(link.get("url_id") or "") == inc["id"] for link in links):
            confirmed.append((out, inc))
    return confirmed


async def _finance(db, years: list[int], end: date) -> dict:
    """``end``: der letzte gezählte Tag - im laufenden Jahr heute, wie bei allen übrigen Zahlen (keine vordatierten Buchungen).
    Konten in fremder Währung zählen nicht mit; ihre Zahl steht im Hinweis."""
    from services import dolibarr_client
    from services.dolibarr_client import DolibarrClient, DolibarrError

    empty = {"years": [], "transfers": 0}
    settings = await dolibarr_client.load_settings(db)
    if settings.get("mode") == "off":
        return {"status": "off", "text": FINANCE_TEXTS["off"], **empty}
    try:
        client = DolibarrClient(settings)
        accounts = await client.bank_accounts()
        if accounts is None:
            return {"status": "forbidden", "text": FINANCE_TEXTS["forbidden"], **empty}
        if not accounts:
            return {"status": "empty", "text": FINANCE_TEXTS["empty"], **empty}
        lines: list[dict] = []
        capped = False
        foreign = [row for row in accounts if str(row.get("currency_code") or "EUR").upper() != "EUR"]
        for account in accounts:
            if account in foreign:
                continue
            rows = await client.bank_lines(int(account.get("id")), date(years[0], 1, 1), end)
            if rows is None:
                return {"status": "forbidden", "text": FINANCE_TEXTS["forbidden"], **empty}
            capped = capped or len(rows) >= LINES_MAX
            lines += [{**row, "fk_account": row.get("fk_account") or account.get("id")} for row in rows[:LINES_MAX]]
        clean = [row for row in clean_lines(lines, years) if row["day"] <= end]
        transfers = await confirmed_transfers(client, transfer_pairs(clean))
    except (DolibarrError, TypeError, ValueError) as exc:
        text = exc.text if isinstance(exc, DolibarrError) else "Dolibarr hat unlesbare Kontodaten geliefert."
        return {"status": "error", "text": f"Einnahmen und Ausgaben fehlen: {text}", **empty}
    sums = sum_lines(clean, years, transfers)
    notes = []
    if capped:
        notes.append("Mehr Bewegungen, als der Bericht liest - die Summen sind unvollständig.")
    if foreign:
        notes.append(f"{len(foreign)} {'Konto' if len(foreign) == 1 else 'Konten'} in fremder Währung "
                     f"{'zählt' if len(foreign) == 1 else 'zählen'} nicht mit.")
    return {
        "status": "ok", "text": " ".join(notes),
        "accounts": len(accounts) - len(foreign), "transfers": len(transfers),
        "years": [{"year": year, **sums[year], "balance": sums[year]["income"] - sums[year]["expenses"]} for year in years],
    }


# ---------------------------------------------------------------- Zwischenspeicher
CACHE_SECONDS = 300
_cache: dict[tuple[int, str], tuple[float, dict]] = {}
_locks: dict[tuple[int, str], asyncio.Lock] = {}


def reset_cache() -> None:
    _cache.clear()
    _locks.clear()


async def cached_collect(db, year: int, *, on_miss=None) -> dict:
    """``collect`` mit fünf Minuten Zwischenspeicher je Jahr und Tag: Dashboard, Vorschau und PDF desselben Jahres lesen
    Dolibarr nur einmal. ``on_miss`` läuft nur, wenn wirklich neu gerechnet wird (die Bremse der Route). Gleichzeitige Abrufe
    desselben Jahres warten aufeinander, statt doppelt zu rechnen."""
    key = (year, today().isoformat())
    lock = _locks.setdefault(key, asyncio.Lock())
    async with lock:
        hit = _cache.get(key)
        if hit and hit[0] > time.monotonic():
            return hit[1]
        if on_miss is not None:
            await on_miss()
        data = await collect(db, year)
        for old in [k for k, (expires, _) in _cache.items() if expires <= time.monotonic()]:
            _cache.pop(old, None)
        for old in [k for k in _locks if k[1] != key[1] and not _locks[k].locked()]:
            _locks.pop(old, None)
        _cache[key] = (time.monotonic() + CACHE_SECONDS, data)
        return data


# ---------------------------------------------------------------- Zusammen
async def collect(db, year: int, *, now: date | None = None) -> dict:
    now = now or today()
    years = trend_years(year)
    start, end = date(years[0], 1, 1), min(date(year, 12, 31), now)
    members, member_meta = await _members(db, years, now)
    activity = await _activity(db, years, start, end, member_meta["users"])
    finance = await _finance(db, years, end)
    return {
        "year": year, "years": years, "end": end.isoformat(),
        "active_now": member_meta["active_now"], "unknown_exit": member_meta["unknown_exit"],
        "unknown_since": member_meta["unknown_since"],
        "trend": [{"year": y, **members[y], **activity[y], "hours": whole_hours(activity[y]["minutes"])} for y in years],
        "finance": finance,
    }


def euro(cents: int, *, sign: bool = False) -> str:
    value = abs(int(cents))
    text = f"{value // 100:,}".replace(",", ".") + f",{value % 100:02d} €"
    if cents < 0:
        return f"−{text}"
    return f"+{text}" if sign and cents > 0 else text


TREND_FIELDS = ("year", "total", "new", "left", "active_members", "events", "visits", "tournaments", "participations", "hours",
                "shifts", "helpers")


def dashboard(data: dict, *, now: date | None = None) -> dict:
    """Was die Seite zeigt: die Kacheln des gewählten Jahres, der Verlauf als Reihen und der Stand der Finanzen."""
    now = now or today()
    current = data["trend"][-1]
    finance = data["finance"]
    money = finance["years"][-1] if finance.get("years") else None
    return {
        "year": data["year"],
        "years": list(range(now.year, max(FIRST_YEAR, now.year - 9) - 1, -1)),
        "stand": format_official_date(now.isoformat()),
        "running": data["end"] < f"{data['year']}-12-31",
        "tiles": {
            "members": current["total"], "members_new": current["new"], "members_left": current["left"],
            "active_now": data["active_now"], "active_members": current["active_members"],
            "events": current["events"], "visits": current["visits"],
            "tournaments": current["tournaments"], "participations": current["participations"],
            "hours": current["hours"], "shifts": current["shifts"], "helpers": current["helpers"],
            "income": money["income"] if money else None, "expenses": money["expenses"] if money else None,
            "balance": money["balance"] if money else None,
        },
        "trend": [{key: row[key] for key in TREND_FIELDS} for row in data["trend"]],
        "finance": {key: finance.get(key) for key in ("status", "text", "years", "transfers")},
        "unknown_exit": data["unknown_exit"], "unknown_since": data["unknown_since"],
    }


def finance_section(finance: dict) -> dict | None:
    """Einnahmen und Ausgaben als Abschnitt für das Vereinsjahr-PDF (#1959) - nur, wenn Dolibarr Zahlen geliefert hat. Die
    Route hängt ihn nur für den Bereich Vereinsverwaltung an; Beamer und öffentliche Seite sehen ihn nie."""
    if finance.get("status") != "ok" or not finance.get("years"):
        return None
    money = finance["years"][-1]
    return {
        "key": "finance", "title": FINANCE_TITLE,
        "lead": finance.get("text") or "Aus den Bankkonten des Vereins, ohne Umbuchungen zwischen eigenen Konten.",
        "tiles": [{"label": "Einnahmen", "value": money["income"], "text": euro(money["income"]), "note": ""},
                  {"label": "Ausgaben", "value": money["expenses"], "text": euro(money["expenses"]), "note": ""},
                  {"label": "Ergebnis", "value": money["balance"], "text": euro(money["balance"], sign=True), "note": ""}],
        "rows_title": "Je Jahr: Einnahmen · Ausgaben",
        "rows": [{"label": str(row["year"]), "note": "", "text": f"{euro(row['income'])} · {euro(row['expenses'])}"}
                 for row in reversed(finance["years"])],
    }
