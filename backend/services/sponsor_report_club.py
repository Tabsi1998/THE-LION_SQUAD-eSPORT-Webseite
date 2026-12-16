"""Reichweite des Vereins im Sponsoring-Bericht (#3122): was die Statistik-Übersicht (#3090) über den ganzen Verein weiß - als
Auskunft für den Sponsor, nicht als Werbung und ohne Geld.

- **Suche:** Klicks und Impressionen aus der Google Search Console (Tageswerte in ``stats_daily``, gesammelt von
  ``club_stats_sources``) im Zeitraum.
- **Turniere:** öffentliche Turniere ohne Liga-Staffeln im Zeitraum, die begonnen haben (dieselbe Regel wie der
  Leistungsnachweis, ``sponsor_report.COUNTED_TOURNAMENTS``), mit ihren Anmeldungen.
- **App:** Geräte, auf denen die LionsAPP mit Benachrichtigungen angemeldet ist - Stand heute, denn die Website hält nur den
  letzten Stand je Gerät fest. Installationen aus Google Play oder dem App Store kommen, sobald die Statistik sie sammelt.

Mitglieder und Discord stehen schon unter „Der Verein in Zahlen“ und werden hier nicht wiederholt. Website-Besuche und
Follower in sozialen Netzen kommen mit Teil 2 der Statistik dazu.

Ehrlich statt geschätzt, wie bei der Reichweite des Sponsors (``sponsor_report_reach``): Eine Quelle ohne Zahl im Zeitraum fehlt,
statt als 0 dazustehen. Beginnt die Messung erst im Zeitraum, sagt der Satz, seit wann. Nur Summen, keine Personendaten.
Abwählbar (``excluded``) sind ``club:search``, ``club:tournaments`` und ``club:app``.
"""
from __future__ import annotations

from datetime import date

from services import club_stats
from services.date_text import format_official_date, vienna_day
from services.sponsor_report import COUNTED_TOURNAMENTS, now_moment, started

KEYS = ("club:search", "club:tournaments", "club:app")


def _number(value: int) -> str:
    return f"{int(value):,}".replace(",", ".")


async def _search(db, start: str, until: str) -> dict | None:
    """Klicks und Impressionen im Zeitraum - ``None``, wenn es keine Tageswerte gibt (Quelle nicht eingerichtet oder noch leer)."""
    first = await db[club_stats.DAILY].find_one({"source": "search_console", "metric": "impressions"}, {"_id": 0, "day": 1}, sort=[("day", 1)])
    days = (await club_stats.external_numbers(db, "search_console", start, until))["days"]
    if not first or not days:
        return None
    summary = club_stats.summarize_search_console(days)
    return {"clicks": summary["clicks"], "impressions": summary["impressions"], "measured_since": first["day"]}


async def _tournaments(db, start: date, until: date) -> dict:
    moment = now_moment()
    ids = []
    async for row in db.tournaments.find(COUNTED_TOURNAMENTS, {"_id": 0, "id": 1, "start_date": 1, "created_at": 1}):
        when = row.get("start_date") or row.get("created_at")
        day = vienna_day(when)
        if row.get("id") and day and start <= day <= until and started(when, moment):
            ids.append(row["id"])
    registrations = 0
    if ids:
        registrations = await db.tournament_registrations.count_documents(
            {"tournament_id": {"$in": ids}, "status": {"$nin": list(club_stats.DROPPED_REGISTRATIONS)}})
    return {"count": len(ids), "registrations": registrations}


async def collect(db, start: date, until: date) -> dict:
    """Die Zahlen für den Zeitraum bis heute (``until``) - nur Summen."""
    app_devices = await db.mobile_push_tokens.count_documents({"enabled": {"$ne": False}})
    return {
        "start": start.isoformat(), "until": until.isoformat(),
        "search": await _search(db, start.isoformat(), until.isoformat()),
        "tournaments": await _tournaments(db, start, until),
        "app_devices": app_devices,
    }


def rows(data: dict | None) -> list[dict]:
    """Je Quelle eine Zeile mit Kennung und fertigem Satz - für die Haken in der Verwaltung und das PDF. Was keine Zahl hat,
    fehlt."""
    if not data:
        return []
    out = []
    search = data.get("search")
    if search and search["impressions"] > 0:
        since = search["measured_since"]
        note = f" (erfasst seit {format_official_date(since)})" if since > data["start"] else ""
        clicks = search["clicks"]
        text = f"Unsere Website erschien {_number(search['impressions'])}-mal in den Google-Suchergebnissen{note}"
        text += f", {_number(clicks)} {'Besuch kam' if clicks == 1 else 'Besuche kamen'} von dort." if clicks else "."
        out.append({"key": "club:search", "text": text})
    tournaments = data.get("tournaments") or {}
    if tournaments.get("count"):
        count, registrations = tournaments["count"], tournaments.get("registrations") or 0
        text = f"{_number(count)} {'Turnier' if count == 1 else 'Turniere'} des Vereins"
        if registrations:
            text += f" mit zusammen {_number(registrations)} {'Anmeldung' if registrations == 1 else 'Anmeldungen'}"
        out.append({"key": "club:tournaments", "text": text + "."})
    devices = int(data.get("app_devices") or 0)
    if devices:
        word = "einem Gerät" if devices == 1 else f"{_number(devices)} Geräten"
        out.append({"key": "club:app", "text": f"Die LionsAPP ist auf {word} mit Benachrichtigungen angemeldet (Stand des Berichts)."})
    return out


def lines(data: dict | None, excluded: set[str] | frozenset = frozenset()) -> list[str]:
    """Die Sätze fürs PDF ohne Abgewähltes."""
    return [row["text"] for row in rows(data) if row["key"] not in excluded]
