"""Statistik-Übersicht der Verwaltung (#3090, Teil 1): eigene Zahlen, Sponsoren-Reichweite, Uptime Kuma, Search Console.

Gezählt wird nur in Summen - keine Namen, keine Kennungen, keine Rohdaten aus fremden Diensten.

- **Eigene Zahlen** (Mitglieder, Konten, Turniere, Anmeldungen, App-Geräte) rechnet die Übersicht bei jedem Aufruf frisch
  aus der eigenen Datenbank.
- **Sponsoren** kommen aus den Tageszählern von #1955 (``sponsor_reach_daily``) - hier nur zusammengezählt.
- **Externe Quellen** holt der Sammler (``services/club_stats_sources.py``) einmal am Tag und legt Tageswerte in
  ``stats_daily`` ab (Quelle, Wiener Tag, Kennzahl, optional Schlüssel, Wert). Der Stand je Quelle steht in
  ``stats_source_status``: nicht eingerichtet, in Ordnung oder Fehler - damit das Dashboard eine fehlende Quelle
  klar zeigt, statt still Nullen anzuzeigen.
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, time, timedelta, timezone

from services import sponsor_reach
from services.csv_safe import safe_cell
from services.dolibarr_policy import CLUB_TZ, club_today
from services.league_scope import NOT_LEAGUE, without_league
from services.membership_service import ACTIVE_STATUSES

DAILY = "stats_daily"
STATUS = "stats_source_status"
RANGE_DEFAULT_DAYS = 30
RANGE_MAX_DAYS = 366
TOP_SPONSORS = 10
# Abgelehnt oder zurückgezogen zählt nicht als Anmeldung zum Turnier.
DROPPED_REGISTRATIONS = ("rejected", "cancelled", "withdrawn")

SOURCE_LABELS = {
    "own": "Eigene Zahlen",
    "sponsors": "Sponsoren-Reichweite",
    "uptime_kuma": "Uptime Kuma",
    "search_console": "Google Search Console",
}
EXTERNAL_SOURCES = ("uptime_kuma", "search_console")


class RangeError(ValueError):
    """Zeitraum unlesbar, verdreht oder zu lang."""


def parse_range(start: str | None, end: str | None) -> tuple[str, str]:
    """Wiener Tage ``YYYY-MM-DD``, beide eingeschlossen. Ohne Angabe: die letzten 30 Tage bis heute."""
    today = date.fromisoformat(club_today())
    try:
        end_day = date.fromisoformat(end) if end else today
        start_day = date.fromisoformat(start) if start else end_day - timedelta(days=RANGE_DEFAULT_DAYS - 1)
    except ValueError as exc:
        raise RangeError("Datum bitte als JJJJ-MM-TT angeben.") from exc
    if start_day > end_day:
        raise RangeError("Der Beginn liegt nach dem Ende.")
    if (end_day - start_day).days + 1 > RANGE_MAX_DAYS:
        raise RangeError(f"Höchstens {RANGE_MAX_DAYS} Tage auf einmal.")
    return start_day.isoformat(), end_day.isoformat()


def _utc_bounds(start: str, end: str) -> tuple[str, str]:
    """Wiener Tage als UTC-Grenzen im ISO-Format, wie ``created_at`` gespeichert wird (Ende ausgeschlossen)."""
    lower = datetime.combine(date.fromisoformat(start), time.min, CLUB_TZ)
    upper = datetime.combine(date.fromisoformat(end) + timedelta(days=1), time.min, CLUB_TZ)
    return lower.astimezone(timezone.utc).isoformat(), upper.astimezone(timezone.utc).isoformat()


async def own_numbers(db, start: str, end: str) -> dict:
    """Mitglieder, Konten, Turniere, Anmeldungen und App-Geräte - nur Summen."""
    lower, upper = _utc_bounds(start, end)
    in_range = {"$gte": lower, "$lt": upper}
    members_active = await db.memberships.count_documents({"member_status": {"$in": sorted(ACTIVE_STATUSES)}})
    # Wie „Wachstum“ (#1378): nur ein auf den Tag genau bekannter Beginn zählt, sonst wäre es ein Zufallstreffer.
    members_new = await db.memberships.count_documents({
        "member_status": {"$in": sorted(ACTIVE_STATUSES)},
        "member_since": {"$gte": start, "$lte": end},
        "member_since_precision": {"$nin": ["year", "month"]},
    })
    accounts_total = await db.users.count_documents({"is_active": True})
    accounts_new = await db.users.count_documents({"created_at": in_range})

    tournaments = await db.tournaments.find(
        without_league({"start_date": in_range}), {"_id": 0, "id": 1},
    ).to_list(5000)
    tournament_ids = [row["id"] for row in tournaments if row.get("id")]
    registrations_for_tournaments = 0
    if tournament_ids:
        registrations_for_tournaments = await db.tournament_registrations.count_documents({
            "tournament_id": {"$in": tournament_ids}, "status": {"$nin": list(DROPPED_REGISTRATIONS)},
        })
    league_ids = [row["id"] for row in await db.tournaments.find(
        {"$nor": [NOT_LEAGUE]}, {"_id": 0, "id": 1},
    ).to_list(20000) if row.get("id")]
    registrations_new = await db.tournament_registrations.count_documents(
        {"created_at": in_range, **({"tournament_id": {"$nin": league_ids}} if league_ids else {})},
    )

    # App (#3090): Geräte mit Push-Anmeldung. Die App meldet ihr Gerät bei jeder Rückkehr neu an - ``updated_at`` im
    # Zeitraum heißt also „im Zeitraum geöffnet“. Ohne Push-Erlaubnis bleibt ein Gerät unsichtbar; das sagt die Seite.
    enabled = {"enabled": {"$ne": False}}
    app_devices = await db.mobile_push_tokens.count_documents(enabled)
    app_devices_active = await db.mobile_push_tokens.count_documents({**enabled, "updated_at": in_range})
    app_users = len(await db.mobile_push_tokens.distinct("user_id", enabled))
    by_platform: dict[str, int] = {}
    for row in await db.mobile_push_tokens.find(enabled, {"_id": 0, "platform": 1}).to_list(20000):
        platform = str(row.get("platform") or "unbekannt")
        by_platform[platform] = by_platform.get(platform, 0) + 1

    return {
        "members_active": members_active,
        "members_new": members_new,
        "accounts_total": accounts_total,
        "accounts_new": accounts_new,
        "tournaments": len(tournament_ids),
        "tournament_registrations": registrations_for_tournaments,
        "registrations_new": registrations_new,
        "app_devices": app_devices,
        "app_devices_active": app_devices_active,
        "app_users": app_users,
        "app_by_platform": dict(sorted(by_platform.items())),
    }


async def sponsor_numbers(db, start: str, end: str) -> dict:
    """Anzeigen und Klicks aller Sponsoren im Zeitraum: Summe, je Stelle, je Sponsor (die zehn stärksten)."""
    rows = await db[sponsor_reach.COLLECTION].find(
        {"day": {"$gte": start, "$lte": end}}, {"_id": 0, "sponsor_id": 1, "kind": 1, "source": 1, "count": 1},
    ).to_list(100000)
    totals = {kind: 0 for kind in sponsor_reach.KINDS}
    by_source: dict[str, dict[str, int]] = {}
    by_sponsor: dict[str, dict[str, int]] = {}
    for row in rows:
        kind = row.get("kind")
        if kind not in totals:
            continue
        value = int(row.get("count") or 0)
        source = sponsor_reach.clean_source(row.get("source"))
        totals[kind] += value
        by_source.setdefault(source, {k: 0 for k in sponsor_reach.KINDS})[kind] += value
        by_sponsor.setdefault(str(row.get("sponsor_id") or ""), {k: 0 for k in sponsor_reach.KINDS})[kind] += value
    names = {}
    if by_sponsor:
        for sponsor in await db.sponsors.find({"id": {"$in": sorted(by_sponsor)}}, {"_id": 0, "id": 1, "name": 1}).to_list(len(by_sponsor)):
            names[sponsor["id"]] = sponsor.get("name") or "Sponsor"
    ranked = sorted(by_sponsor.items(), key=lambda item: (-(item[1]["click"] + item[1]["view"]), names.get(item[0], "")))
    return {
        "views": totals["view"],
        "clicks": totals["click"],
        "by_source": [
            {"source": source, "label": sponsor_reach.SOURCE_LABELS.get(source, source), "views": v["view"], "clicks": v["click"]}
            for source, v in sorted(by_source.items())
        ],
        "top": [
            {"sponsor_id": sid, "name": names.get(sid, "Gelöschter Sponsor"), "views": v["view"], "clicks": v["click"]}
            for sid, v in ranked[:TOP_SPONSORS]
        ],
    }


async def external_numbers(db, source: str, start: str, end: str) -> dict:
    """Tageswerte einer externen Quelle im Zeitraum plus ihr letzter Stand (nicht eingerichtet / ok / Fehler)."""
    status = await db[STATUS].find_one({"source": source}, {"_id": 0}) or {"source": source, "state": "missing"}
    rows = await db[DAILY].find(
        {"source": source, "day": {"$gte": start, "$lte": end}}, {"_id": 0, "source": 0},
    ).sort([("day", 1), ("metric", 1)]).to_list(20000)
    return {"status": status, "days": rows}


def summarize_search_console(days: list[dict]) -> dict:
    """Klicks und Impressionen summieren; CTR daraus, Position nach Impressionen gewichtet."""
    clicks = impressions = 0
    weighted_position = 0.0
    for row in days:
        value = float(row.get("value") or 0)
        if row.get("metric") == "clicks":
            clicks += int(value)
        elif row.get("metric") == "impressions":
            impressions += int(value)
        elif row.get("metric") == "position_weighted":
            weighted_position += value
    return {
        "clicks": clicks,
        "impressions": impressions,
        "ctr": round(clicks / impressions, 4) if impressions else None,
        "position": round(weighted_position / impressions, 1) if impressions else None,
    }


def summarize_uptime(days: list[dict]) -> list[dict]:
    """Je Monitor der Schnitt der Tageswerte (24-Stunden-Verfügbarkeit) im Zeitraum."""
    per_monitor: dict[str, list[float]] = {}
    for row in days:
        if row.get("metric") == "uptime_24h" and row.get("key"):
            per_monitor.setdefault(str(row["key"]), []).append(float(row.get("value") or 0))
    return [
        {"monitor": name, "uptime": round(sum(values) / len(values), 5), "days": len(values)}
        for name, values in sorted(per_monitor.items())
    ]


async def overview(db, start: str, end: str) -> dict:
    uptime = await external_numbers(db, "uptime_kuma", start, end)
    search = await external_numbers(db, "search_console", start, end)
    return {
        "range": {"start": start, "end": end},
        "own": await own_numbers(db, start, end),
        "sponsors": await sponsor_numbers(db, start, end),
        "uptime_kuma": {"status": uptime["status"], "monitors": summarize_uptime(uptime["days"])},
        "search_console": {"status": search["status"], "summary": summarize_search_console(search["days"]),
                           "days": [row for row in search["days"] if row.get("metric") in ("clicks", "impressions")]},
        "sources": {key: label for key, label in SOURCE_LABELS.items()},
    }


def csv_rows(data: dict) -> list[list[str]]:
    """Dieselben Zahlen wie die Seite, flach für eine Tabellenkalkulation: Bereich, Kennzahl, Schlüssel, Wert."""
    out: list[list[str]] = [["bereich", "kennzahl", "schluessel", "wert"]]
    own = data["own"]
    for key, value in own.items():
        if isinstance(value, dict):
            out.extend(["eigene", key, sub, str(v)] for sub, v in value.items())
        else:
            out.append(["eigene", key, "", str(value)])
    sponsors = data["sponsors"]
    out.append(["sponsoren", "anzeigen", "", str(sponsors["views"])])
    out.append(["sponsoren", "klicks", "", str(sponsors["clicks"])])
    for row in sponsors["by_source"]:
        out.append(["sponsoren", "anzeigen_je_stelle", row["label"], str(row["views"])])
        out.append(["sponsoren", "klicks_je_stelle", row["label"], str(row["clicks"])])
    for row in sponsors["top"]:
        out.append(["sponsoren", "anzeigen_je_sponsor", row["name"], str(row["views"])])
        out.append(["sponsoren", "klicks_je_sponsor", row["name"], str(row["clicks"])])
    for row in data["uptime_kuma"]["monitors"]:
        out.append(["uptime_kuma", "verfuegbarkeit", row["monitor"], str(row["uptime"])])
    for key, value in data["search_console"]["summary"].items():
        out.append(["search_console", key, "", "" if value is None else str(value)])
    return out


def csv_text(data: dict) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    for row in csv_rows(data):
        writer.writerow([safe_cell(value) for value in row])
    return buffer.getvalue()
