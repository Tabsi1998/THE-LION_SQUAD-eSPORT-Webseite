"""Übungsmodus für Helfer (#1685) - ein Übungsturnier je Konto, ohne echte Daten.

- ``GET  /api/practice``                          das eigene Übungsturnier (beim ersten Mal im Ausgangszustand)
- ``POST /api/practice/reset``                    „Auf Anfang“ - zurück zum Ausgangszustand
- ``POST /api/practice/matches/{id}/call``        Aufrufen
- ``POST /api/practice/matches/{id}/release``     Freigeben (Aufruf zurücknehmen)
- ``POST /api/practice/matches/{id}/start``       Starten
- ``POST /api/practice/matches/{id}/result``      Ergebnis eintragen (Sieger)
- ``POST /api/practice/draw``                     Jetzt auslosen (Runde 2)
- ``POST /api/practice/fastlap``                  Fast-Lap-Zeit eines Testfahrers

Jedes angemeldete Konto darf üben - auch wer noch nicht eingeteilt ist. Alles steht nur in ``practice_drills`` beim
eigenen Konto: keine Benachrichtigung, kein Protokoll, keine Wertung, kein TV. Jeder Schritt nennt den Stand
(``version``), auf dem er aufbaut; passt er nicht mehr (zweiter Tab), kommt 409 und die Seite lädt neu.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from auth import get_current_user
from database import get_db
from models import now_utc
from services import practice_drill

router = APIRouter(prefix="/api/practice", tags=["practice"])

MatchId = Path(min_length=1, max_length=16, pattern=r"^[a-z0-9-]+$")


class Step(BaseModel):
    version: int = Field(ge=0)


class ResultIn(Step):
    winner_id: str = Field(min_length=1, max_length=16)


class LapIn(Step):
    driver_id: str = Field(min_length=1, max_length=16)
    time: str = Field(min_length=1, max_length=16)


async def _load(db, user_id: str) -> dict:
    doc = await db.practice_drills.find_one({"user_id": user_id}, {"_id": 0})
    if doc:
        return doc
    state = practice_drill.initial_state()
    try:
        await db.practice_drills.update_one(
            {"user_id": user_id},
            {"$setOnInsert": {**state, "user_id": user_id, "updated_at": now_utc()}},
            upsert=True,
        )
    except DuplicateKeyError:
        pass  # ein zweiter Tab war schneller - der eindeutige Index auf user_id hält es bei einem Dokument
    return await db.practice_drills.find_one({"user_id": user_id}, {"_id": 0}) or {
        **state,
        "user_id": user_id,
    }


async def _save(db, user_id: str, state: dict, expected: int) -> dict:
    fields = {
        key: state[key]
        for key in ("players", "stations", "drivers", "matches", "drawn", "laps")
    }
    done = await db.practice_drills.update_one(
        {"user_id": user_id, "version": expected},
        {"$set": {**fields, "version": expected + 1, "updated_at": now_utc()}},
    )
    if not done.matched_count:
        raise HTTPException(
            409, "Die Übung hat sich inzwischen geändert - sie wird neu geladen."
        )
    return practice_drill.public_view({**state, "version": expected + 1})


async def _step(me: dict, version: int, action) -> dict:
    db = get_db()
    state = await _load(db, me["id"])
    if int(state.get("version", 0)) != version:
        raise HTTPException(
            409, "Die Übung hat sich inzwischen geändert - sie wird neu geladen."
        )
    try:
        action(state)
    except practice_drill.DrillError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    return await _save(db, me["id"], state, version)


@router.get("")
async def practice_view(me: dict = Depends(get_current_user)):
    return practice_drill.public_view(await _load(get_db(), me["id"]))


@router.post("/reset")
async def practice_reset(me: dict = Depends(get_current_user)):
    db = get_db()
    state = await _load(db, me["id"])
    fresh = practice_drill.initial_state()
    version = int(state.get("version", 0))
    # Ohne Versionsprüfung: „Auf Anfang“ gilt immer, auch aus einem veralteten Tab.
    await db.practice_drills.update_one(
        {"user_id": me["id"]},
        {
            "$set": {
                **{
                    key: fresh[key]
                    for key in (
                        "players",
                        "stations",
                        "drivers",
                        "matches",
                        "drawn",
                        "laps",
                    )
                },
                "version": version + 1,
                "updated_at": now_utc(),
            }
        },
    )
    return practice_drill.public_view({**fresh, "version": version + 1})


@router.post("/matches/{match_id}/call")
async def practice_call(
    body: Step, match_id: str = MatchId, me: dict = Depends(get_current_user)
):
    return await _step(
        me, body.version, lambda state: practice_drill.call(state, match_id)
    )


@router.post("/matches/{match_id}/release")
async def practice_release(
    body: Step, match_id: str = MatchId, me: dict = Depends(get_current_user)
):
    return await _step(
        me, body.version, lambda state: practice_drill.release(state, match_id)
    )


@router.post("/matches/{match_id}/start")
async def practice_start(
    body: Step, match_id: str = MatchId, me: dict = Depends(get_current_user)
):
    return await _step(
        me, body.version, lambda state: practice_drill.start(state, match_id)
    )


@router.post("/matches/{match_id}/result")
async def practice_result(
    body: ResultIn, match_id: str = MatchId, me: dict = Depends(get_current_user)
):
    return await _step(
        me,
        body.version,
        lambda state: practice_drill.result(state, match_id, body.winner_id),
    )


@router.post("/draw")
async def practice_draw(body: Step, me: dict = Depends(get_current_user)):
    return await _step(me, body.version, practice_drill.draw)


@router.post("/fastlap")
async def practice_fastlap(body: LapIn, me: dict = Depends(get_current_user)):
    return await _step(
        me,
        body.version,
        lambda state: practice_drill.add_lap(state, body.driver_id, body.time),
    )
