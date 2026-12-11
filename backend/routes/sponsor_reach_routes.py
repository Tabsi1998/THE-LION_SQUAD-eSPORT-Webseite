"""Reichweite der Sponsoren (#1955): Klicks auf Logos und Bildzeit am TV - nur Summen, keine IP, kein Cookie.

``GET /api/sponsors/{id}/besuch?quelle=home`` erhöht den Tageszähler des Sponsors (``services/sponsor_reach.py``) und
leitet mit 302 auf die beim Sponsor hinterlegte Adresse weiter. Ziel ist nur diese Adresse - die Route ist kein offener
Redirect. Ohne gültige Adresse gibt es 404.

``POST /api/sponsors/bildzeit`` nimmt den Takt der TV-Seiten an: welche Sponsoren wie viele Sekunden im Bild waren, für
ein Turnier oder ein Event (``services/sponsor_airtime.py``). Was nicht glaubhaft ist, wird still verworfen (204) - der
TV soll nie wegen der Messung stocken.
"""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from database import get_db
from services import sponsor_airtime, sponsor_reach
from services.dolibarr_policy import club_today

router = APIRouter(prefix="/api/sponsors", tags=["sponsors"])


class AirtimeItem(BaseModel):
    sponsor_id: str = Field(..., min_length=1, max_length=80)
    kind: Literal["moment", "presented"]
    seconds: int = Field(..., ge=1, le=3600)


class AirtimeBeat(BaseModel):
    tournament_id: Optional[str] = Field(None, max_length=80)
    event_id: Optional[str] = Field(None, max_length=80)
    items: list[AirtimeItem] = Field(default_factory=list, max_length=sponsor_airtime.ITEMS_MAX)


class ViewBeat(BaseModel):
    quelle: str = Field(..., max_length=40)
    sponsor_ids: list[str] = Field(default_factory=list, max_length=sponsor_reach.VIEW_IDS_MAX)


@router.post("/sichtbar", status_code=204)
async def views_beat(body: ViewBeat, request: Request):
    """Sichtbarkeit (#1955): welche Logos auf der Sponsorenseite bzw. einer Event-Seite wirklich ins Bild kamen - einmal je
    Seitenaufruf, nur Summen. Bots und DNT/GPC zählen nicht; Unpassendes wird still verworfen."""
    if body.sponsor_ids and sponsor_reach.should_count(request.headers):
        await sponsor_reach.count_views(get_db(), body.sponsor_ids, body.quelle)
    return Response(status_code=204)


@router.post("/bildzeit", status_code=204)
async def airtime_beat(body: AirtimeBeat, request: Request):
    db = get_db()
    if body.items and not sponsor_reach.is_bot(request.headers.get("user-agent")):
        scope = await sponsor_airtime.scope_for(db, tournament_id=body.tournament_id, event_id=body.event_id,
                                                today=date.fromisoformat(club_today()))
        if scope:
            await sponsor_airtime.record(db, scope, [item.model_dump() for item in body.items])
    return Response(status_code=204)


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
