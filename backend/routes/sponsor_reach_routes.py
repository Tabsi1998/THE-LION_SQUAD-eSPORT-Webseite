"""Klick auf ein Sponsor-Logo (#1955): zählen und sofort weiterleiten.

``GET /api/sponsors/{id}/besuch?quelle=home`` erhöht den Tageszähler des Sponsors (nur Summen, keine IP, kein Cookie,
siehe ``services/sponsor_reach.py``) und leitet mit 302 auf die beim Sponsor hinterlegte Adresse weiter. Ziel ist nur
diese Adresse - die Route ist kein offener Redirect. Ohne gültige Adresse gibt es 404.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from database import get_db
from services import sponsor_reach

router = APIRouter(prefix="/api/sponsors", tags=["sponsors"])


@router.get("/{sid}/besuch")
async def visit_sponsor(sid: str, request: Request, quelle: str = ""):
    db = get_db()
    sponsor = await db.sponsors.find_one({"id": sid}, {"_id": 0, "id": 1, "link": 1, "is_active": 1})
    target = sponsor_reach.safe_target((sponsor or {}).get("link")) if sponsor and sponsor.get("is_active") is not False else None
    if not target:
        raise HTTPException(404, "Für diesen Sponsor ist keine Website hinterlegt.")
    if sponsor_reach.should_count(request.headers):
        await sponsor_reach.count(db, sid, "click", quelle)
    # Nie zwischenspeichern - sonst zählt ein zweiter Klick nicht -, und Suchmaschinen sollen die Weiterleitung nicht aufnehmen.
    return RedirectResponse(target, status_code=302, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})
