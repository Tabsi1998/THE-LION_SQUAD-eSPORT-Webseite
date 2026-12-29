"""Wochen-Aufgaben (#1669): die eigenen Aufgaben der Woche und die Pflege des Vorrats.

``GET /api/me/weekly-tasks`` zeigt die drei Aufgaben mit Fortschritt und schreibt erfüllte Aufgaben gut (einmal je
Woche). Den Vorrat pflegt die Redaktion (Bereich ``content``, wie Erfolge und XP) unter ``/api/admin/weekly-tasks``.
Gelöscht wird nichts: eine Aufgabe, die nicht mehr passt, ruht (``active: false``) und wird nicht mehr gezogen.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from auth import get_current_user, require_area
from database import get_db
from services import weekly_tasks

router = APIRouter(tags=["weekly-tasks"])
require_editor = require_area("content")


class TaskPayload(BaseModel):
    title: str = Field(min_length=2, max_length=80)
    description: str = Field("", max_length=200)
    source: str = Field(min_length=2, max_length=40)
    target: int = Field(1, ge=weekly_tasks.TARGET_MIN, le=weekly_tasks.TARGET_MAX)
    bonus: int = Field(25, ge=weekly_tasks.BONUS_MIN, le=weekly_tasks.BONUS_MAX)
    active: bool = True


@router.get("/api/me/weekly-tasks")
async def my_weekly_tasks(response: Response, me: dict = Depends(get_current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    return await weekly_tasks.check(me["id"], celebrate=True)


@router.get("/api/admin/weekly-tasks")
async def admin_weekly_tasks(me: dict = Depends(require_editor)):
    db = get_db()
    return {
        "tasks": await weekly_tasks.pool(db),
        "sources": [{"value": key, "label": label} for key, label in weekly_tasks.TASK_SOURCES.items()],
        # Nur lesen: das Ansehen soll die Woche nicht ziehen, sonst gälten Änderungen am Montag erst ab nächster Woche.
        "current": await weekly_tasks.selection(db, create=False),
        "limits": {"target": [weekly_tasks.TARGET_MIN, weekly_tasks.TARGET_MAX], "bonus": [weekly_tasks.BONUS_MIN, weekly_tasks.BONUS_MAX]},
    }


@router.post("/api/admin/weekly-tasks")
async def create_weekly_task(body: TaskPayload, me: dict = Depends(require_editor)):
    try:
        return await weekly_tasks.save_task(get_db(), body.model_dump(), actor_id=me["id"])
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.put("/api/admin/weekly-tasks/{task_id}")
async def update_weekly_task(task_id: str, body: TaskPayload, me: dict = Depends(require_editor)):
    try:
        return await weekly_tasks.save_task(get_db(), body.model_dump(), actor_id=me["id"], task_id=task_id[:80])
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except LookupError as exc:
        raise HTTPException(404, str(exc))
