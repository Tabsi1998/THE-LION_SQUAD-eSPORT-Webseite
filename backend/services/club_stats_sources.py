"""Sammler der Statistik-Übersicht (#3090): Uptime Kuma und Google Search Console einmal am Tag abholen.

Beide Quellen werden nur über die Server-Umgebung eingerichtet, nie über die Verwaltung - der Server ruft die Adressen
selbst auf, und der Schlüssel des Dienstkontos gehört nicht in die Datenbank:

- ``STATS_UPTIME_KUMA_URL`` (Basisadresse) und ``STATS_UPTIME_KUMA_SLUG`` (öffentliche Statusseite). Gelesen wird
  nur das öffentliche JSON der Statusseite, ohne Anmeldung.
- ``STATS_SEARCH_CONSOLE_SITE`` (Property, z. B. ``sc-domain:example.org``) und ``STATS_SEARCH_CONSOLE_CREDENTIALS``
  (Schlüsseldatei des Google-Dienstkontos als JSON oder base64). Das Dienstkonto braucht in der Search Console nur
  Leserecht („Eingeschränkt“); verlangt wird nur der Bereich ``webmasters.readonly``.

Ohne Einstellung steht die Quelle als „nicht eingerichtet“ im Dashboard. Ein Fehler ändert nur den Stand der Quelle
(mit kurzem, festem Text - nie die Antwort des Dienstes), bereits gesammelte Tage bleiben.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import json
import logging
import os
from datetime import date, timedelta
from urllib.parse import quote, urlsplit

import httpx

from models import now_utc
from services.club_stats import DAILY, STATUS
from services.dolibarr_policy import club_today

logger = logging.getLogger("tls.club_stats")

TIMEOUT_SECONDS = 10.0
# Search Console liefert mit zwei, drei Tagen Verzug; jeder Lauf holt die letzten Tage neu und überschreibt sie.
SEARCH_CONSOLE_LOOKBACK_DAYS = 10
SEARCH_CONSOLE_SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
TOP_QUERIES = 10
MONITORS_MAX = 50


class SourceError(Exception):
    """Fester, kurzer Grund für die Verwaltung - nie Text aus der Antwort des Dienstes."""


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def uptime_kuma_config() -> tuple[str, str] | None:
    base, slug = _env("STATS_UPTIME_KUMA_URL").rstrip("/"), _env("STATS_UPTIME_KUMA_SLUG")
    if not base or not slug:
        return None
    if urlsplit(base).scheme not in ("http", "https"):
        return None
    return base, slug


def search_console_config() -> tuple[str, dict] | None:
    site, raw = _env("STATS_SEARCH_CONSOLE_SITE"), _env("STATS_SEARCH_CONSOLE_CREDENTIALS")
    if not site or not raw:
        return None
    return site, _credentials_info(raw)


def _credentials_info(raw: str) -> dict:
    text = raw
    if not raw.lstrip().startswith("{"):
        try:
            text = base64.b64decode(raw, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError) as exc:
            raise SourceError("Schlüssel des Dienstkontos ist weder JSON noch base64.") from exc
    try:
        info = json.loads(text)
    except ValueError as exc:
        raise SourceError("Schlüssel des Dienstkontos ist kein gültiges JSON.") from exc
    if not isinstance(info, dict) or info.get("type") != "service_account":
        raise SourceError("Schlüssel gehört nicht zu einem Dienstkonto.")
    return info


def _http_reason(exc: Exception) -> str:
    if isinstance(exc, httpx.TimeoutException):
        return "Zeitüberschreitung."
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code in (401, 403):
            return f"Kein Zugriff (HTTP {code}) - Recht des Dienstkontos prüfen."
        if code == 404:
            return "Nicht gefunden (HTTP 404) - Adresse oder Property prüfen."
        return f"Dienst antwortet mit HTTP {code}."
    if isinstance(exc, httpx.HTTPError):
        return "Dienst nicht erreichbar."
    if isinstance(exc, (ValueError, KeyError, TypeError)):
        return "Antwort des Dienstes nicht lesbar."
    return "Unerwarteter Fehler."


# ------------------------------------------------------------------ Uptime Kuma
async def fetch_uptime_kuma(base: str, slug: str, client: httpx.AsyncClient) -> list[dict]:
    """Monitore der öffentlichen Statusseite: Name, zuletzt erreichbar, Verfügbarkeit der letzten 24 Stunden."""
    page = await client.get(f"{base}/api/status-page/{quote(slug, safe='')}")
    page.raise_for_status()
    beats = await client.get(f"{base}/api/status-page/heartbeat/{quote(slug, safe='')}")
    beats.raise_for_status()
    groups = page.json().get("publicGroupList") or []
    heartbeat = beats.json()
    beat_list = heartbeat.get("heartbeatList") or {}
    uptime_list = heartbeat.get("uptimeList") or {}
    monitors: list[dict] = []
    for group in groups:
        for monitor in group.get("monitorList") or []:
            mid = str(monitor.get("id"))
            name = str(monitor.get("name") or f"Monitor {mid}")[:80]
            last = (beat_list.get(mid) or [None])[-1] or {}
            uptime = uptime_list.get(f"{mid}_24")
            monitors.append({
                "monitor": name,
                "up": last.get("status") == 1 if last else None,
                "uptime_24h": round(float(uptime), 5) if uptime is not None else None,
                "ping_ms": last.get("ping") if isinstance(last.get("ping"), (int, float)) else None,
            })
            if len(monitors) >= MONITORS_MAX:
                return monitors
    return monitors


# ------------------------------------------------------------------ Search Console
def _access_token(info: dict) -> str:
    """Kurzlebiges Zugangstoken des Dienstkontos (google-auth, blockierend - läuft im Thread)."""
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account

    credentials = service_account.Credentials.from_service_account_info(info, scopes=[SEARCH_CONSOLE_SCOPE])
    credentials.refresh(Request())
    return str(credentials.token)


async def fetch_search_console(site: str, info: dict, client: httpx.AsyncClient, *, today: str | None = None) -> dict:
    """Tageswerte (Klicks, Impressionen, gewichtete Position) der letzten Tage und die häufigsten Suchbegriffe."""
    try:
        token = await asyncio.to_thread(_access_token, info)
    except Exception as exc:  # google-auth wirft eigene Fehler; der Text bleibt draußen.
        raise SourceError("Anmeldung des Dienstkontos bei Google fehlgeschlagen.") from exc
    end_day = date.fromisoformat(today or club_today())
    start_day = end_day - timedelta(days=SEARCH_CONSOLE_LOOKBACK_DAYS)
    url = f"https://www.googleapis.com/webmasters/v3/sites/{quote(site, safe='')}/searchAnalytics/query"
    headers = {"Authorization": f"Bearer {token}"}
    by_day = await client.post(url, headers=headers, json={
        "startDate": start_day.isoformat(), "endDate": end_day.isoformat(), "dimensions": ["date"], "rowLimit": 100,
    })
    by_day.raise_for_status()
    top = await client.post(url, headers=headers, json={
        "startDate": (end_day - timedelta(days=28)).isoformat(), "endDate": end_day.isoformat(),
        "dimensions": ["query"], "rowLimit": TOP_QUERIES,
    })
    top.raise_for_status()
    days = []
    for row in by_day.json().get("rows") or []:
        impressions = float(row.get("impressions") or 0)
        days.append({
            "day": str(row["keys"][0]),
            "clicks": float(row.get("clicks") or 0),
            "impressions": impressions,
            "position_weighted": float(row.get("position") or 0) * impressions,
        })
    queries = [
        {"query": str(row["keys"][0])[:120], "clicks": int(row.get("clicks") or 0), "impressions": int(row.get("impressions") or 0)}
        for row in (top.json().get("rows") or [])[:TOP_QUERIES]
    ]
    return {"days": days, "top_queries": queries}


# ------------------------------------------------------------------ Speichern
async def _store_day(db, source: str, day: str, metric: str, value: float, key: str = "") -> None:
    ident = {"source": source, "day": day, "metric": metric, "key": key}
    await db[DAILY].update_one(ident, {"$set": {**ident, "value": value}}, upsert=True)


async def _set_status(db, source: str, state: str, *, message: str = "", detail: dict | None = None) -> None:
    now = now_utc().isoformat()
    update: dict = {"source": source, "state": state, "checked_at": now, "message": message}
    if state == "ok":
        update["ok_at"] = now
        update["detail"] = detail or {}
    await db[STATUS].update_one({"source": source}, {"$set": update}, upsert=True)


async def collect_uptime_kuma(db, client: httpx.AsyncClient) -> str:
    config = uptime_kuma_config()
    if config is None:
        await _set_status(db, "uptime_kuma", "missing")
        return "missing"
    try:
        monitors = await fetch_uptime_kuma(*config, client)
    except Exception as exc:
        await _set_status(db, "uptime_kuma", "error", message=_http_reason(exc))
        logger.warning("[club_stats] uptime_kuma: %s", type(exc).__name__)
        return "error"
    today = club_today()
    for monitor in monitors:
        if monitor["uptime_24h"] is not None:
            await _store_day(db, "uptime_kuma", today, "uptime_24h", monitor["uptime_24h"], monitor["monitor"])
    await _set_status(db, "uptime_kuma", "ok", detail={"monitors": monitors})
    return "ok"


async def collect_search_console(db, client: httpx.AsyncClient) -> str:
    try:
        config = search_console_config()
    except SourceError as exc:
        await _set_status(db, "search_console", "error", message=str(exc))
        return "error"
    if config is None:
        await _set_status(db, "search_console", "missing")
        return "missing"
    try:
        result = await fetch_search_console(*config, client)
    except SourceError as exc:
        await _set_status(db, "search_console", "error", message=str(exc))
        logger.warning("[club_stats] search_console: Anmeldung fehlgeschlagen")
        return "error"
    except Exception as exc:
        await _set_status(db, "search_console", "error", message=_http_reason(exc))
        logger.warning("[club_stats] search_console: %s", type(exc).__name__)
        return "error"
    for row in result["days"]:
        for metric in ("clicks", "impressions", "position_weighted"):
            await _store_day(db, "search_console", row["day"], metric, row[metric])
    await _set_status(db, "search_console", "ok", detail={"top_queries": result["top_queries"]})
    return "ok"


async def collect(db, client: httpx.AsyncClient | None = None) -> dict:
    """Alle externen Quellen einmal abholen. Jede Quelle für sich - fällt eine aus, laufen die anderen weiter."""
    own_client = client is None
    client = client or httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=False)
    try:
        return {
            "uptime_kuma": await collect_uptime_kuma(db, client),
            "search_console": await collect_search_console(db, client),
        }
    finally:
        if own_client:
            await client.aclose()
