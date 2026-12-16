"""Fast Lap und Event als Vorlage kopieren (#1658, aus #1385) unter /api/copies - Bereich Turnierleitung.

- ``POST /fastlap/{id}``: neuer Fast Lap als Entwurf mit Einstellungen und Strecken, fragt Titel, Beginn und Event.
- ``POST /event/{id}``: neues Event als Entwurf, fragt Name und Beginn; mit ``with_program`` entstehen seine Turniere
  und Fast Laps ebenfalls als Entwürfe im neuen Event, um denselben Abstand verschoben.

Angelegt wird über dieselben Wege wie in den Formularen (``create_challenge_doc``, ``create_event_doc``,
``create_tournament_doc``); Turniere folgen den Regeln der Turnier-Vorlagen (Phasen ja, Startgeld nie, keine Staffeln).
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError

from auth import require_admin
from database import get_db
from models import EventCreate, F1ChallengeCreate, TournamentCreate, new_id, now_utc
from services import item_copies, tournament_templates
from services.league_scope import is_league_staffel
from services.slug_utils import find_by_slug_or_history

router = APIRouter(prefix="/api/copies", tags=["copies"])


class FastlapCopy(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    start_date: Optional[str] = Field(default=None, max_length=40)
    event_id: Optional[str] = Field(default=None, max_length=120)


class EventCopy(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    start_date: Optional[str] = Field(default=None, max_length=40)
    with_program: bool = False


async def _audit(db, action: str, actor_id: str | None, target_id: str, data: dict) -> None:
    await db.audit_logs.insert_one({"id": new_id(), "action": action, "target_id": target_id, "actor_id": actor_id,
                                    "data": data, "created_at": now_utc().isoformat()})


def _checked(model, payload: dict):
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        raise HTTPException(422, "Die Kopie passt so nicht: " + "; ".join(str(e.get("msg")) for e in exc.errors()[:3]))


async def _copy_fastlap(db, source: dict, me: dict, *, title: str, start_date, event_id: str | None) -> dict:
    from routes.f1_routes import create_challenge_doc

    try:
        payload = item_copies.fastlap_payload(source, title=title, start_date=start_date, event_id=event_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    created = await create_challenge_doc(_checked(F1ChallengeCreate, payload), me)
    tracks = await db.f1_tracks.find({"challenge_id": source["id"]}, {"_id": 0}).to_list(100)
    now = now_utc().isoformat()
    rows = [{**row, "id": new_id(), "challenge_id": created["id"], "created_at": now} for row in item_copies.track_payloads(tracks)]
    if rows:
        await db.f1_tracks.insert_many(rows)
    created["tracks"] = [{k: v for k, v in row.items() if k != "_id"} for row in rows]
    return created


async def _copy_tournament(db, source: dict, me: dict, *, event_id: str, start_date) -> dict | None:
    from routes.tournament_crud_routes import create_tournament_doc
    from routes.tournament_template_routes import _apply_stages, _stages_of

    if is_league_staffel(source):
        return None
    template = tournament_templates.snapshot(source, await _stages_of(source["id"]))
    answers = {"title": source.get("title"), "start_date": start_date, "event_id": event_id, "location": source.get("location")}
    try:
        payload = tournament_templates.build_create_payload(template, answers)
    except ValueError:
        return None
    created = await create_tournament_doc(_checked(TournamentCreate, payload), me)
    if not created.get("idempotent_replay"):
        await _apply_stages(db, created, template.get("stages") or [], me.get("id"))
    return created


@router.post("/fastlap/{challenge_id}")
async def copy_fastlap(challenge_id: str, body: FastlapCopy, me: dict = Depends(require_admin())):
    db = get_db()
    source, _ = await find_by_slug_or_history(db.f1_challenges, challenge_id, {"_id": 0})
    if not source:
        raise HTTPException(404, "Fast Lap nicht gefunden.")
    event_id = None
    if body.event_id:
        event, _ = await find_by_slug_or_history(db.events, body.event_id, {"_id": 0, "id": 1})
        if not event:
            raise HTTPException(404, "Event nicht gefunden.")
        event_id = event["id"]
    created = await _copy_fastlap(db, source, me, title=body.title, start_date=body.start_date, event_id=event_id)
    await _audit(db, "fastlap.copy", me.get("id"), created["id"], {"source_id": source["id"], "tracks": len(created["tracks"])})
    return created


@router.post("/event/{event_id}")
async def copy_event(event_id: str, body: EventCopy, me: dict = Depends(require_admin())):
    from routes.event_routes import create_event_doc

    db = get_db()
    source, _ = await find_by_slug_or_history(db.events, event_id, {"_id": 0})
    if not source:
        raise HTTPException(404, "Event nicht gefunden.")
    try:
        payload, delta = item_copies.event_payload(source, name=body.name, start_date=body.start_date)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    created = await create_event_doc(_checked(EventCreate, payload), me)
    tournaments, fastlaps, skipped = [], [], 0
    if body.with_program:
        for tournament in await db.tournaments.find({"event_id": source["id"]}, {"_id": 0}).to_list(200):
            start = item_copies.moved_start(tournament.get("start_date"), delta)
            copied = await _copy_tournament(db, tournament, me, event_id=created["id"], start_date=start)
            if copied:
                tournaments.append({"id": copied["id"], "title": copied.get("title")})
            else:
                skipped += 1
        for challenge in await db.f1_challenges.find({"event_id": source["id"]}, {"_id": 0}).to_list(200):
            start = item_copies.moved_start(challenge.get("start_date"), delta)
            copied = await _copy_fastlap(db, challenge, me, title=challenge.get("title"), start_date=start, event_id=created["id"])
            fastlaps.append({"id": copied["id"], "title": copied.get("title")})
    await _audit(db, "event.copy", me.get("id"), created["id"], {
        "source_id": source["id"], "tournaments": len(tournaments), "fastlaps": len(fastlaps), "skipped": skipped,
    })
    return {**created, "copied_tournaments": tournaments, "copied_fastlaps": fastlaps, "skipped_tournaments": skipped}
