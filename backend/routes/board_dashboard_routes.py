"""Vorstands-Dashboard (#1694).

- ``GET /api/admin/vorstand?jahr=2026``   Kacheln, Verlauf über fünf Jahre, Einnahmen und Ausgaben

Nur der Bereich Vereinsverwaltung - den hat der Vorstand von selbst (``services/permissions.py``). Keine Redaktion, kein
System: Die Finanzen des Vereins gehören nicht dazu. Nur Summen, keine Personen; gespeichert wird nichts. Den Jahresbericht als
PDF liefert das Vereinsjahr (``/api/admin/vereinsjahr/pdf``, #1959) - mit Vereinsverwaltung samt Einnahmen und Ausgaben.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from auth import require_area
from database import get_db
from services import board_dashboard, club_year
from services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/api/admin/vorstand", tags=["admin"])
AREA = "club"
# Jedes Neurechnen fragt Dolibarr nach den Bankbewegungen - darum gebremst wie das Vereinsjahr. Treffer im Zwischenspeicher
# (fünf Minuten, ``board_dashboard.cached_collect``) zählen nicht.
LIMIT_PER_HOUR = 60


def _year(value: Optional[str]) -> int:
    try:
        return club_year.parse_year(value)
    except club_year.YearError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("")
async def board_dashboard_view(request: Request, jahr: Optional[str] = Query(None, max_length=4),
                               me: dict = Depends(require_area(AREA))):
    async def limit() -> None:
        await enforce_rate_limit(request, "vorstand:bericht", limit=LIMIT_PER_HOUR, window_seconds=3600,
                                 subject=str(me.get("id") or ""))

    data = await board_dashboard.cached_collect(get_db(), _year(jahr), on_miss=limit)
    return board_dashboard.dashboard(data)
