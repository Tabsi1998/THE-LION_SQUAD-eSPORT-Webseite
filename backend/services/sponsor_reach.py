"""Reichweite der Sponsoren (#1955): zählen statt verfolgen.

Ein Klick auf das Logo eines Sponsors läuft über ``/api/sponsors/{id}/besuch``: die Website zählt ihn und leitet sofort
(302) auf die beim Sponsor hinterlegte Adresse weiter. Gespeichert wird nur ein Tageszähler je Sponsor, Art und Quelle
(``sponsor_reach_daily``: Sponsor, Wiener Tag, Art, Quelle, Anzahl) - keine IP, kein Cookie, keine Kennung, kein
User-Agent. Bekannte Bots und Vorschau-Dienste zählen nicht, ``Do-Not-Track`` und ``Sec-GPC`` werden respektiert:
die Weiterleitung klappt trotzdem, nur gezählt wird nicht.

Die Quelle sagt, wo das Logo stand (Ticker der Startseite, Fußzeile, TV, Sponsorenseite, Event). Unbekannte Werte landen
unter „other“, damit niemand über den Parameter beliebige Schlüssel in die Datenbank schreibt.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from services.dolibarr_policy import club_today

COLLECTION = "sponsor_reach_daily"
KINDS = ("click", "view")
# Sichtbarkeit (#1955, TAB-527): nur Stellen, an denen das Logo fest steht - das Laufband wechselt zu schnell für eine ehrliche Zahl.
VIEW_SOURCES = ("sponsors-page", "former", "event")
VIEW_IDS_MAX = 60
# „app“: Logo-Kachel in der LionsAPP; „qr“: QR-Code auf Flyer, Banner oder TV vor Ort (Scans).
SOURCES = ("home", "footer", "tv", "sponsors-page", "former", "event", "banner", "app", "qr")
OTHER_SOURCE = "other"
SOURCE_LABELS = {
    "home": "Laufband Startseite", "footer": "Fußzeile", "tv": "TV und Beamer", "sponsors-page": "Sponsorenseite",
    "former": "Ehemalige auf der Sponsorenseite", "event": "Event-Seite", "banner": "Hauptsponsor-Banner", "app": "LionsAPP",
    "qr": "QR-Code", OTHER_SOURCE: "Sonstige",
}

# Grob, nicht vollständig: Suchmaschinen, Link-Vorschauen (Messenger, soziale Netze), Prüf- und Skript-Werkzeuge.
_BOT_PATTERN = re.compile(
    r"bot\b|crawl|spider|slurp|preview|facebookexternalhit|embedly|whatsapp|telegram|discord|skype|slack|"
    r"headless|lighthouse|pagespeed|pingdom|uptime|monitor|curl|wget|httpie|python-|aiohttp|httpx|go-http|java/|"
    r"okhttp|node-fetch|axios|libwww|scrapy|phantom|selenium|playwright|puppeteer",
    re.IGNORECASE,
)


def clean_source(value: str | None) -> str:
    source = str(value or "").strip().lower()
    return source if source in SOURCES else OTHER_SOURCE


def is_bot(user_agent: str | None) -> bool:
    """Ohne User-Agent oder mit einem bekannten Bot-Merkmal zählt ein Aufruf nicht."""
    agent = str(user_agent or "").strip()
    return not agent or bool(_BOT_PATTERN.search(agent))


def opted_out(headers) -> bool:
    """``DNT: 1`` oder ``Sec-GPC: 1``: der Browser bittet, nicht gezählt zu werden."""
    return str(headers.get("dnt") or "").strip() == "1" or str(headers.get("sec-gpc") or "").strip() == "1"


def should_count(headers) -> bool:
    return not opted_out(headers) and not is_bot(headers.get("user-agent"))


def safe_target(link: str | None) -> str | None:
    """Nur eine vollständige http(s)-Adresse ist ein Ziel - die Weiterleitung geht nie woandershin als zum Sponsor."""
    target = str(link or "").strip()
    if not target or any(ch in target for ch in "\r\n\t "):
        return None
    try:
        parts = urlsplit(target)
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return None
    return target


async def count(db, sponsor_id: str, kind: str, source: str) -> None:
    """Einen Tageszähler um eins erhöhen - Sponsor, Wiener Tag, Art, Quelle, Anzahl. Mehr wird nicht gespeichert."""
    if kind not in KINDS:
        raise ValueError(f"unbekannte Art: {kind}")
    key = {"sponsor_id": sponsor_id, "day": club_today(), "kind": kind, "source": clean_source(source)}
    await db[COLLECTION].update_one(key, {"$inc": {"count": 1}}, upsert=True)


async def count_views(db, sponsor_ids: list[str], source: str) -> int:
    """Sichtbarkeit: je Sponsor, dessen Logo auf der Seite wirklich ins Bild kam, einen Tageszähler um eins erhöhen.
    Nur bekannte, nicht archivierte Sponsoren und nur Stellen aus ``VIEW_SOURCES``. Gibt die Zahl der gezählten zurück."""
    if source not in VIEW_SOURCES:
        return 0
    wanted = sorted({str(sid) for sid in sponsor_ids if sid})[:VIEW_IDS_MAX]
    if not wanted:
        return 0
    rows = await db.sponsors.find({"id": {"$in": wanted}, "is_active": {"$ne": False}}, {"_id": 0, "id": 1}).to_list(len(wanted))
    for row in rows:
        await count(db, row["id"], "view", source)
    return len(rows)


async def totals(db, sponsor_id: str, *, start: str | None = None, end: str | None = None, kind: str = "click") -> dict:
    """Summe und Aufteilung nach Quelle für einen Zeitraum (Wiener Tage, beide Grenzen eingeschlossen)."""
    query: dict = {"sponsor_id": sponsor_id, "kind": kind}
    day: dict = {}
    if start:
        day["$gte"] = start
    if end:
        day["$lte"] = end
    if day:
        query["day"] = day
    rows = await db[COLLECTION].find(query, {"_id": 0, "source": 1, "count": 1, "day": 1}).to_list(20000)
    by_source: dict[str, int] = {}
    for row in rows:
        source = clean_source(row.get("source"))
        by_source[source] = by_source.get(source, 0) + int(row.get("count") or 0)
    first_day = min((str(row.get("day") or "") for row in rows), default=None)
    return {"total": sum(by_source.values()), "by_source": by_source, "first_day": first_day}
