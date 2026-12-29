"""Mediadaten-Blatt der Verwaltung (#1956): Übersicht → Mediadaten, Bereich Vereinsverwaltung oder Inhalte (die Redaktion
pflegt die Sponsoren, der Vorstand führt die Gespräche).

Die Seite liest Einstellungen, Schalter und das fertige Blatt in einem Abruf, speichert nur die Auswahl und liefert das PDF
und eine Vorschau als Bild. Die Zahlen rechnet ``services/mediadaten.py`` bei jedem Abruf neu, das PDF baut
``pdf_service.pdf_mediadaten``. Nur Auskunft: keine Pakete, keine Preise.

Dazu ein öffentlicher Link mit Ablaufdatum zum Weitergeben (``services/mediadaten_link.py``): ``public_router`` liefert
unter ``/api/mediadaten/blatt.pdf?key=…`` nur das PDF, ohne Anmeldung und ohne Cookies.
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
from services import mediadaten, mediadaten_link
from services.rate_limit import enforce_rate_limit, keyed_subject

router = APIRouter(prefix="/api/admin/mediadaten", tags=["admin"])
public_router = APIRouter(prefix="/api/mediadaten", tags=["public"])
logger = logging.getLogger("tls.mediadaten")
AREAS = ("club", "content")
PDF_LIMIT_PER_HOUR = 60
# Der öffentliche Link: je Adresse und je Link begrenzt - wer Schlüssel rät, kommt nicht weit.
PUBLIC_PER_ADDRESS = (30, 3600)
PUBLIC_PER_LINK = (60, 3600)
NOT_FOUND = "Dieser Link gilt nicht mehr."


class SocialRow(BaseModel):
    channel: str = Field("", max_length=40)
    followers: int = Field(0, ge=0, le=100_000_000)
    day: str = Field("", max_length=10)


class SettingsBody(BaseModel):
    intro: str = Field("", max_length=mediadaten.INTRO_MAX)
    hidden: list[str] = Field(default_factory=list, max_length=len(mediadaten.KEYS))
    social: list[SocialRow] = Field(default_factory=list, max_length=mediadaten.SOCIAL_MAX)
    contact_role: str = Field("", max_length=60)
    contact_email: str = Field("", max_length=120)


class LinkBody(BaseModel):
    days: int = Field(mediadaten_link.DAYS_DEFAULT, ge=1, le=mediadaten_link.DAYS_MAX)
    preset: Optional[str] = Field(None, max_length=10)
    start: Optional[str] = Field(None, max_length=10)
    end: Optional[str] = Field(None, max_length=10)


def _period(preset: Optional[str], start: Optional[str], end: Optional[str]):
    try:
        return mediadaten.period(preset, start, end)
    except mediadaten.PeriodError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


async def _sheet(db, preset, start, end) -> tuple[dict, dict]:
    from services.sponsor_report import club_info, today

    kind, lower, upper = _period(preset, start, end)
    settings = await mediadaten.load_settings(db)
    data = await mediadaten.collect(db, lower, upper)
    sheet = mediadaten.document(data, settings, await club_info(db), now=today())
    view = {
        "period": {"preset": kind, "start": lower.isoformat(), "end": upper.isoformat(), "presets": mediadaten.PERIOD_LABELS},
        "settings": settings,
        "keys": [{"key": key, "label": label, "available": present}
                 for (key, label), present in zip(mediadaten.KEYS.items(), mediadaten.available(data, settings).values())],
        "document": sheet,
    }
    return view, sheet


async def _pdf(db, sheet: dict) -> bytes:
    import pdf_service
    from routes.export_routes import _pdf_branding

    try:
        return pdf_service.pdf_mediadaten(sheet, pdf_branding=await _pdf_branding(db))
    except Exception as exc:  # ein PDF, das nicht entsteht, ist ein Fehler - nichts vom Aufrufer im Log
        logger.exception("[mediadaten] PDF nicht erstellt: %s", type(exc).__name__)
        raise HTTPException(500, "Das PDF ließ sich nicht erstellen.") from exc


@router.get("")
async def mediadaten_view(
    preset: Optional[str] = Query(None, alias="zeitraum", max_length=10),
    start: Optional[str] = Query(None, alias="von", max_length=10),
    end: Optional[str] = Query(None, alias="bis", max_length=10),
    me: dict = Depends(require_area(*AREAS)),
):
    view, _ = await _sheet(get_db(), preset, start, end)
    return view


@router.put("/einstellungen")
async def mediadaten_save(body: SettingsBody, me: dict = Depends(require_area(*AREAS))):
    """Nur die Auswahl wird gespeichert, keine Zahl - das Blatt rechnet bei jedem Abruf neu."""
    db = get_db()
    clean = mediadaten.clean_settings(body.model_dump())
    stamp = now_utc().isoformat()
    await db.settings.update_one({"id": mediadaten.SETTINGS_ID}, {"$set": {**clean, "updated_at": stamp, "updated_by": me.get("id")},
                                                                 "$setOnInsert": {"id": mediadaten.SETTINGS_ID}}, upsert=True)
    await db.audit_logs.insert_one({"id": new_id(), "action": "mediadaten.save", "actor_id": me.get("id"), "target_id": mediadaten.SETTINGS_ID,
                                    "data": {"hidden": len(clean["hidden"]), "social": len(clean["social"])}, "created_at": stamp})
    return {"settings": clean}


@router.get("/pdf")
async def mediadaten_pdf(
    request: Request,
    preset: Optional[str] = Query(None, alias="zeitraum", max_length=10),
    start: Optional[str] = Query(None, alias="von", max_length=10),
    end: Optional[str] = Query(None, alias="bis", max_length=10),
    me: dict = Depends(require_area(*AREAS)),
):
    await enforce_rate_limit(request, "mediadaten:pdf", limit=PDF_LIMIT_PER_HOUR, window_seconds=3600, subject=str(me.get("id") or ""))
    db = get_db()
    _, sheet = await _sheet(db, preset, start, end)
    return _pdf_response(await _pdf(db, sheet), sheet["filename"])


@router.get("/vorschau.png")
async def mediadaten_preview(
    request: Request,
    preset: Optional[str] = Query(None, alias="zeitraum", max_length=10),
    start: Optional[str] = Query(None, alias="von", max_length=10),
    end: Optional[str] = Query(None, alias="bis", max_length=10),
    me: dict = Depends(require_area(*AREAS)),
):
    """Die erste Seite des PDFs als Bild - genau das Blatt, das „PDF laden“ liefert."""
    from services import print_render

    await enforce_rate_limit(request, "mediadaten:pdf", limit=PDF_LIMIT_PER_HOUR, window_seconds=3600, subject=str(me.get("id") or ""))
    db = get_db()
    _, sheet = await _sheet(db, preset, start, end)
    image = print_render.preview_png(await _pdf(db, sheet))
    return Response(content=image, media_type="image/png", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


def _pdf_response(data: bytes, name: str, *, inline: bool = False) -> Response:
    disposition = "inline" if inline else "attachment"
    headers = {"Content-Disposition": f'{disposition}; filename="{name}"', "X-Content-Type-Options": "nosniff",
               "Cache-Control": "no-store", "X-Report-Filename": name}
    if inline:
        headers.update({"Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex, nofollow"})
    return Response(content=data, media_type="application/pdf", headers=headers)


@router.get("/link")
async def mediadaten_link_status(me: dict = Depends(require_area(*AREAS))):
    """Ob ein öffentlicher Link gilt und bis wann - die Adresse selbst nie (sie steht nur in der Antwort beim Erzeugen)."""
    return await mediadaten_link.status(get_db())


@router.post("/link")
async def mediadaten_link_issue(body: LinkBody, me: dict = Depends(require_area(*AREAS))):
    """Ein neuer öffentlicher Link, Vorgabe 30 Tage gültig. Ersetzt den alten: dessen Adresse gilt sofort nicht mehr."""
    db = get_db()
    kind, lower, upper = _period(body.preset, body.start, body.end)
    # Immer feste Tage: „Dieses Jahr“ vom 29.12. springt sonst am 1.1. auf ein fast leeres neues Jahr. Die Art bleibt
    # nur als Hinweis stehen, gerechnet wird beim Öffnen mit start/end.
    remembered = {"preset": kind, "start": lower.isoformat(), "end": upper.isoformat()}
    link = await mediadaten_link.issue(db, days=body.days, period=remembered, actor_id=me.get("id"))
    await db.audit_logs.insert_one({"id": new_id(), "action": "mediadaten.link", "actor_id": me.get("id"), "target_id": mediadaten_link.LINK_ID,
                                    "data": {"days": body.days, "preset": kind}, "created_at": now_utc().isoformat()})
    return link


@router.delete("/link")
async def mediadaten_link_revoke(me: dict = Depends(require_area(*AREAS))):
    db = get_db()
    await mediadaten_link.revoke(db)
    await db.audit_logs.insert_one({"id": new_id(), "action": "mediadaten.link_revoke", "actor_id": me.get("id"),
                                    "target_id": mediadaten_link.LINK_ID, "data": {}, "created_at": now_utc().isoformat()})
    return {"active": False}


@public_router.get("/blatt.pdf")
async def mediadaten_public_pdf(request: Request, key: str = Query("")):
    """Das Blatt für den weitergegebenen Link: nur das PDF, keine Anmeldung, keine Cookies. Unbekannt, abgelaufen oder
    zurückgezogen sieht gleich aus (404)."""
    await enforce_rate_limit(request, "mediadaten:public", *PUBLIC_PER_ADDRESS)
    db = get_db()
    remembered = await mediadaten_link.period_for(db, key)
    if remembered is None:
        raise HTTPException(404, NOT_FOUND, headers={"Cache-Control": "no-store"})
    # Erst der gültige Link bekommt einen Zähler - geratene Schlüssel bremst schon die Grenze je Adresse.
    await enforce_rate_limit(request, "mediadaten:public-link", *PUBLIC_PER_LINK, subject=keyed_subject(mediadaten_link.token_hash(key)))
    # Ältere Links ohne feste Tage rechnen wie bisher mit der Vorgabe.
    preset = "frei" if remembered.get("start") and remembered.get("end") else remembered.get("preset")
    _, sheet = await _sheet(db, preset, remembered.get("start"), remembered.get("end"))
    return _pdf_response(await _pdf(db, sheet), sheet["filename"], inline=True)
