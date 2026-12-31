"""Matchräume im Discord (#1672) - Einstellung je Liga-Season und je Online-Turnier.

- ``GET|PUT /api/admin/leagues/seasons/{season_id}/discord/match-rooms``: an/aus, Kategorie, Rolle der Leitung, Vorlauf und
  Aufbewahrung - für alle Staffeln der Season. Lesen jede Zuständigkeit der Liga, ändern „Season konfigurieren“.
- ``GET|PUT /api/admin/tournaments/{tournament_id}/discord/match-rooms``: dasselbe für ein Online-Turnier ohne Liga - Bereich
  Turniere. Eine Staffel gibt 422 (dort gilt die Season).

Speichern setzt die gescheiterten Spiele zurück, der nächste Lauf versucht es neu. Jede Änderung steht im
Protokoll (``match_rooms.settings``). Logik in ``services/match_rooms.py``.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from auth import require_area
from database import get_db
from models import new_id, now_utc
from services import match_rooms
from services.league_permissions import ANY, require_league

router = APIRouter(prefix="/api/admin", tags=["match-rooms-admin"])

require_any = require_league(ANY, via="season_id")
require_season = require_league("season", via="season_id")


class RoomBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: Optional[bool] = None
    category_id: Optional[str] = None
    lead_role_id: Optional[str] = None
    lead_hours: Optional[int] = None
    keep_hours: Optional[int] = None


async def _answer(db, doc: dict, **scope) -> dict:
    return {"settings": match_rooms.settings_of(doc), "defaults": dict(match_rooms.DEFAULTS),
            **await match_rooms.overview(db, **scope)}


async def _save(db, collection, doc: dict, body: RoomBody, me: dict, **scope) -> dict:
    before = doc.get(match_rooms.FIELD) if isinstance(doc.get(match_rooms.FIELD), dict) else None
    try:
        settings = match_rooms.normalize(body.model_dump(exclude_unset=True), before)
    except match_rooms.RoomProblem as problem:
        raise HTTPException(status_code=problem.status_code, detail=problem.detail) from None
    if settings != before:
        now = now_utc().isoformat()
        await collection.update_one({"id": doc["id"]}, {"$set": {match_rooms.FIELD: settings, "updated_at": now}})
        await db.audit_logs.insert_one({"id": new_id(), "action": "match_rooms.settings", "target_id": doc["id"], "actor_id": me.get("id"),
                                        "data": {"from": before, "to": settings}, "created_at": now})
    # Speichern heißt auch „noch einmal versuchen“: wer den angezeigten Grund behoben hat, bekommt die gescheiterten Räume.
    await match_rooms.reset_failures(db, **scope)
    doc[match_rooms.FIELD] = settings
    return await _answer(db, doc, **scope)


async def _season(db, season_id: str) -> dict:
    season = await db.league_seasons.find_one({"id": season_id}, {"_id": 0, "id": 1, match_rooms.FIELD: 1})
    if not season:
        raise HTTPException(status_code=404, detail="Season nicht gefunden.")
    return season


async def _tournament(db, tournament_id: str) -> dict:
    tournament = await db.tournaments.find_one({"id": tournament_id}, {"_id": 0, "id": 1, "event_mode": 1, "league_context": 1,
                                                                       match_rooms.FIELD: 1})
    if not tournament:
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden.")
    if not match_rooms.is_online_tournament(tournament):
        raise HTTPException(status_code=422, detail="Matchräume gibt es nur für Online-Turniere. Bei einer Liga stellt das die Season ein.")
    return tournament


@router.get("/leagues/seasons/{season_id}/discord/match-rooms")
async def get_season_rooms(season_id: str, _me: dict = Depends(require_any)):
    db = get_db()
    return await _answer(db, await _season(db, season_id), season_id=season_id)


@router.put("/leagues/seasons/{season_id}/discord/match-rooms")
async def put_season_rooms(season_id: str, body: RoomBody, me: dict = Depends(require_season)):
    db = get_db()
    return await _save(db, db.league_seasons, await _season(db, season_id), body, me, season_id=season_id)


@router.get("/tournaments/{tournament_id}/discord/match-rooms")
async def get_tournament_rooms(tournament_id: str, _me: dict = Depends(require_area("tournaments"))):
    db = get_db()
    return await _answer(db, await _tournament(db, tournament_id), tournament_id=tournament_id)


@router.put("/tournaments/{tournament_id}/discord/match-rooms")
async def put_tournament_rooms(tournament_id: str, body: RoomBody, me: dict = Depends(require_area("tournaments"))):
    db = get_db()
    return await _save(db, db.tournaments, await _tournament(db, tournament_id), body, me, tournament_id=tournament_id)
