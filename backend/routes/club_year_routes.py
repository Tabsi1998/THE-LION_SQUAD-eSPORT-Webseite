"""Das Vereinsjahr in Zahlen (#1959): Rückblick für die Generalversammlung.

- ``GET  /api/admin/vereinsjahr?jahr=2026``               Auswahl, Schalter und der fertige Rückblick (Vorschau, Beamer)
- ``PUT  /api/admin/vereinsjahr/einstellungen?jahr=2026`` Einleitung, ausgeschaltete Abschnitte, öffentliche Seite ja/nein
- ``GET  /api/admin/vereinsjahr/pdf?jahr=2026``           das PDF für die Versammlung - der eine Jahresbericht (#1694)
- ``GET  /api/admin/vereinsjahr/vorschau.png?jahr=2026``  die erste PDF-Seite als Bild
- ``GET  /api/vereinsjahr/<jahr>``                        die öffentliche Seite - nur, wenn das Jahr freigegeben ist

Bereich Vereinsverwaltung oder Inhalte (wie das Mediadaten-Blatt). Die Zahlen rechnet ``services/club_year.py`` bei jedem
Abruf neu; gespeichert wird nur die Auswahl. Geldbeträge nur für den Vorstand (#1694): Mit Bereich Vereinsverwaltung haben PDF
und Vorschau zusätzlich Einnahmen und Ausgaben aus Dolibarr (``finanzen=0`` lässt sie weg); die Redaktion, der Beamer und die
öffentliche Seite bekommen sie nie.
"""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from auth import require_area
from database import get_db
from models import new_id, now_utc
from services import board_dashboard, club_year
from services.permissions import can_use_area
from services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/api/admin/vereinsjahr", tags=["admin"])
public_router = APIRouter(prefix="/api/vereinsjahr", tags=["vereinsjahr"])
logger = logging.getLogger("tls.vereinsjahr")
AREAS = ("club", "content")
# Wer zusätzlich Einnahmen und Ausgaben im PDF bekommt (#1694).
FINANCE_AREA = "club"
PDF_LIMIT_PER_HOUR = 60
# Die öffentliche Seite rechnet ohne Anmeldung alle Zahlen neu - darum je Adresse gebremst.
PUBLIC_LIMIT_PER_MINUTE = 30
NOT_PUBLIC = "Für dieses Jahr gibt es keinen öffentlichen Rückblick."


class SettingsBody(BaseModel):
    intro: str = Field("", max_length=club_year.INTRO_MAX + 200)
    hidden: list[str] = Field(default_factory=list, max_length=len(club_year.SECTIONS))
    public: bool = False


def _year(value: Optional[str]) -> int:
    try:
        return club_year.parse_year(value)
    except club_year.YearError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


async def _review(db, year: int) -> tuple[dict, dict]:
    settings = await club_year.load_settings(db, year)
    data = await club_year.collect(db, year)
    doc = club_year.document(data, settings)
    available = club_year.available(data)
    view = {
        "year": year,
        "years": club_year.years_choice(),
        "settings": settings,
        "sections": [{"key": key, "label": label, "available": available[key]} for key, label in club_year.SECTIONS.items()],
        "document": doc,
    }
    return view, doc


async def _with_finance(db, me: dict, year: int, doc: dict, wanted: bool) -> dict:
    """Der Rückblick fürs PDF: mit Vereinsverwaltung und ``finanzen`` samt Einnahmen und Ausgaben am Ende. Fehlen die Zahlen
    (Dolibarr nicht verbunden, Recht fehlt), bleibt der Abschnitt weg - den Grund nennt das Vorstands-Dashboard."""
    if not wanted or not await can_use_area(me, FINANCE_AREA, db=db):
        return doc
    section = board_dashboard.finance_section((await board_dashboard.cached_collect(db, year))["finance"])
    return {**doc, "sections": [*doc["sections"], section]} if section else doc


async def _pdf(db, doc: dict) -> bytes:
    import pdf_service
    from routes.export_routes import _pdf_branding

    try:
        return pdf_service.pdf_club_year(doc, pdf_branding=await _pdf_branding(db))
    except Exception as exc:  # ein PDF, das nicht entsteht, ist ein Fehler - nichts vom Aufrufer im Log
        logger.exception("[vereinsjahr] PDF nicht erstellt: %s", type(exc).__name__)
        raise HTTPException(500, "Das PDF ließ sich nicht erstellen.") from exc


@router.get("")
async def club_year_view(jahr: Optional[str] = Query(None, max_length=4), me: dict = Depends(require_area(*AREAS))):
    db = get_db()
    view, _ = await _review(db, _year(jahr))
    return {**view, "finance_pdf": await can_use_area(me, FINANCE_AREA, db=db)}


@router.put("/einstellungen")
async def club_year_save(body: SettingsBody, jahr: Optional[str] = Query(None, max_length=4), me: dict = Depends(require_area(*AREAS))):
    """Nur die Auswahl wird gespeichert, keine Zahl."""
    db = get_db()
    year = _year(jahr)
    key = f"{club_year.SETTINGS_PREFIX}{year}"
    clean = club_year.clean_settings(body.model_dump())
    stamp = now_utc().isoformat()
    await db.settings.update_one({"id": key}, {"$set": {**clean, "year": year, "updated_at": stamp, "updated_by": me.get("id")},
                                               "$setOnInsert": {"id": key}}, upsert=True)
    await db.audit_logs.insert_one({"id": new_id(), "action": "vereinsjahr.save", "actor_id": me.get("id"), "target_id": key,
                                    "data": {"hidden": len(clean["hidden"]), "public": clean["public"]}, "created_at": stamp})
    return {"settings": clean}


@router.get("/pdf")
async def club_year_pdf(request: Request, jahr: Optional[str] = Query(None, max_length=4), finanzen: bool = True,
                        me: dict = Depends(require_area(*AREAS))):
    await enforce_rate_limit(request, "vereinsjahr:pdf", limit=PDF_LIMIT_PER_HOUR, window_seconds=3600, subject=str(me.get("id") or ""))
    db = get_db()
    year = _year(jahr)
    _, doc = await _review(db, year)
    data = await _pdf(db, await _with_finance(db, me, year, doc, finanzen))
    name = doc["filename"]
    return Response(content=data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Content-Type-Options": "nosniff",
                             "Cache-Control": "no-store", "X-Report-Filename": name})


@router.get("/vorschau.png")
async def club_year_preview(request: Request, jahr: Optional[str] = Query(None, max_length=4), finanzen: bool = True,
                            me: dict = Depends(require_area(*AREAS))):
    """Die erste Seite des PDFs als Bild - genau das, was „PDF laden“ liefert."""
    from services import print_render

    await enforce_rate_limit(request, "vereinsjahr:pdf", limit=PDF_LIMIT_PER_HOUR, window_seconds=3600, subject=str(me.get("id") or ""))
    db = get_db()
    year = _year(jahr)
    _, doc = await _review(db, year)
    image = print_render.preview_png(await _pdf(db, await _with_finance(db, me, year, doc, finanzen)))
    return Response(content=image, media_type="image/png", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@public_router.get("/{jahr}")
async def club_year_public(jahr: str, request: Request):
    """Der öffentliche Rückblick - derselbe wie im PDF, aber nur, wenn die Verwaltung das Jahr freigegeben hat."""
    await enforce_rate_limit(request, "vereinsjahr:public", limit=PUBLIC_LIMIT_PER_MINUTE, window_seconds=60)
    db = get_db()
    try:
        year = club_year.parse_year(jahr)
    except club_year.YearError:
        raise HTTPException(status_code=404, detail=NOT_PUBLIC)
    settings = await club_year.load_settings(db, year)
    if not settings.get("public"):
        raise HTTPException(status_code=404, detail=NOT_PUBLIC)
    doc = club_year.document(await club_year.collect(db, year), settings)
    return {"document": club_year.public_document(doc)}
