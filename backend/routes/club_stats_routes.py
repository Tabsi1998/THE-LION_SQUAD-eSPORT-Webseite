"""Statistik-Übersicht der Verwaltung (#3090, Teil 1): eigene Zahlen, Sponsoren, Uptime Kuma, Search Console.

Nur Summen, nur für die Vereinsverwaltung oder das System-Recht - dieselben Bereiche wie „Wachstum“ im Dashboard.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from auth import require_area
from database import get_db
from services import club_stats, club_stats_sources
from services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/api/admin/statistik", tags=["admin"])

REFRESH_LIMIT_PER_HOUR = 6


def _range(start: Optional[str], end: Optional[str]) -> tuple[str, str]:
    try:
        return club_stats.parse_range(start, end)
    except club_stats.RangeError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("")
async def stats_overview(
    start: Optional[str] = Query(None, alias="von", max_length=10),
    end: Optional[str] = Query(None, alias="bis", max_length=10),
    me: dict = Depends(require_area("club", "system")),
):
    lower, upper = _range(start, end)
    return await club_stats.overview(get_db(), lower, upper)


@router.get("/export.csv")
async def stats_export(
    start: Optional[str] = Query(None, alias="von", max_length=10),
    end: Optional[str] = Query(None, alias="bis", max_length=10),
    me: dict = Depends(require_area("club", "system")),
):
    lower, upper = _range(start, end)
    text = club_stats.csv_text(await club_stats.overview(get_db(), lower, upper))
    return Response(content="﻿" + text, media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="statistik-{lower}-bis-{upper}.csv"',
        "Cache-Control": "private, no-store",
    })


@router.post("/abrufen")
async def stats_refresh(request: Request, me: dict = Depends(require_area("club", "system"))):
    """Externe Quellen sofort abholen statt auf den nächtlichen Lauf zu warten - wenige Male je Stunde."""
    await enforce_rate_limit(request, "stats:refresh", limit=REFRESH_LIMIT_PER_HOUR, window_seconds=3600,
                             subject=str(me.get("id") or ""), message="Bitte später noch einmal - der Abruf läuft höchstens sechsmal je Stunde.")
    return {"sources": await club_stats_sources.collect(get_db())}
