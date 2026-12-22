"""Vorstands-Dashboard und Jahresbericht (#1694).

- ``GET /api/admin/vorstand?jahr=2026``                         Kacheln, Verlauf über fünf Jahre, Einnahmen und Ausgaben
- ``GET /api/admin/vorstand/jahresbericht.pdf?jahr=2026``       der Jahresbericht als PDF
- ``GET /api/admin/vorstand/jahresbericht/vorschau.png?jahr=2026`` seine erste Seite als Bild

Nur der Bereich Vereinsverwaltung - den hat der Vorstand von selbst (``services/permissions.py``). Keine Redaktion, kein
System: Die Finanzen des Vereins gehören nicht dazu. Nur Summen, keine Personen; gespeichert wird nichts.
"""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response

from auth import require_area
from database import get_db
from services import board_dashboard, club_year
from services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/api/admin/vorstand", tags=["admin"])
logger = logging.getLogger("tls.vorstand")
AREA = "club"
# Jedes Neurechnen fragt Dolibarr nach den Bankbewegungen - darum gebremst wie das Vereinsjahr. Treffer im Zwischenspeicher
# (fünf Minuten, ``board_dashboard.cached_collect``) zählen nicht.
LIMIT_PER_HOUR = 60


def _year(value: Optional[str]) -> int:
    try:
        return club_year.parse_year(value)
    except club_year.YearError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


async def _limit(request: Request, me: dict) -> None:
    await enforce_rate_limit(request, "vorstand:bericht", limit=LIMIT_PER_HOUR, window_seconds=3600, subject=str(me.get("id") or ""))


async def _data(request: Request, me: dict, year: int) -> dict:
    """Die Zahlen des Jahres - gebremst wird nur, wenn wirklich neu gerechnet wird (sonst aus dem Zwischenspeicher)."""
    return await board_dashboard.cached_collect(get_db(), year, on_miss=lambda: _limit(request, me))


async def _pdf(request: Request, me: dict, year: int) -> tuple[bytes, str]:
    import pdf_service
    from routes.export_routes import _pdf_branding

    doc = board_dashboard.document(await _data(request, me, year))
    db = get_db()
    try:
        return pdf_service.pdf_club_year(doc, pdf_branding=await _pdf_branding(db), doc_type="Jahresbericht"), doc["filename"]
    except Exception as exc:  # ein PDF, das nicht entsteht, ist ein Fehler - nichts vom Aufrufer im Log
        logger.exception("[vorstand] Jahresbericht nicht erstellt: %s", type(exc).__name__)
        raise HTTPException(500, "Das PDF ließ sich nicht erstellen.") from exc


@router.get("")
async def board_dashboard_view(request: Request, jahr: Optional[str] = Query(None, max_length=4),
                               me: dict = Depends(require_area(AREA))):
    return board_dashboard.dashboard(await _data(request, me, _year(jahr)))


@router.get("/jahresbericht.pdf")
async def board_report_pdf(request: Request, jahr: Optional[str] = Query(None, max_length=4),
                           me: dict = Depends(require_area(AREA))):
    data, name = await _pdf(request, me, _year(jahr))
    return Response(content=data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Content-Type-Options": "nosniff",
                             "Cache-Control": "no-store", "X-Report-Filename": name})


@router.get("/jahresbericht/vorschau.png")
async def board_report_preview(request: Request, jahr: Optional[str] = Query(None, max_length=4),
                               me: dict = Depends(require_area(AREA))):
    """Die erste Seite des PDFs als Bild - genau das, was „PDF laden“ liefert."""
    from services import print_render

    data, _ = await _pdf(request, me, _year(jahr))
    return Response(content=print_render.preview_png(data), media_type="image/png",
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
