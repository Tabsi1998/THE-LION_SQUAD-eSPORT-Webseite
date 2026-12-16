"""„Was ist neu“ für Mitglieder (#3056).

- ``GET /api/member-updates/latest``  die neueste freigegebene Notiz (oder ``null``) - ohne Anmeldung, wie ``/neu``
- ``GET /api/member-updates``         die letzten freigegebenen Notizen
- ``GET/POST /api/admin/member-updates``, ``PATCH/DELETE …/{id}``, ``POST …/{id}/publish|unpublish`` - Redaktion
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from auth import require_area
from database import get_db
from models import now_utc
from services import member_updates as notes

router = APIRouter(prefix="/api/member-updates", tags=["member-updates"])
admin_router = APIRouter(prefix="/api/admin/member-updates", tags=["member-updates"])

NOT_FOUND = "Diese Update-Notiz gibt es nicht."


class NoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="", max_length=200)
    text: str = Field(default="", max_length=2000)
    image_url: str | None = Field(default=None, max_length=300)
    version: str | None = Field(default=None, max_length=40)


class NotePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)
    text: str | None = Field(default=None, max_length=2000)
    image_url: str | None = Field(default=None, max_length=300)
    version: str | None = Field(default=None, max_length=40)


def _invalid(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=422, detail=str(exc))


async def _note(db, note_id: str) -> dict:
    doc = await db[notes.COLLECTION].find_one({"id": note_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return doc


@router.get("/latest")
async def latest_update():
    rows = await notes.published(get_db(), limit=1)
    return {"update": rows[0] if rows else None}


@router.get("")
async def recent_updates():
    return {"items": await notes.published(get_db())}


@admin_router.get("")
async def admin_list(_me: dict = Depends(require_area("content"))):
    rows = await get_db()[notes.COLLECTION].find({}, {"_id": 0}).sort("created_at", -1).to_list(200)
    return {"items": [notes.admin_view(row) for row in rows]}


@admin_router.post("")
async def admin_create(body: NoteIn, me: dict = Depends(require_area("content"))):
    db = get_db()
    try:
        doc = notes.new_note(body.model_dump(), me.get("id"))
    except ValueError as exc:
        raise _invalid(exc)
    await db[notes.COLLECTION].insert_one(dict(doc))
    await notes.audit(db, me, "create", doc["id"])
    return notes.admin_view(doc)


@admin_router.patch("/{note_id}")
async def admin_update(note_id: str, body: NotePatch, me: dict = Depends(require_area("content"))):
    db = get_db()
    await _note(db, note_id)
    try:
        update = notes.changes(body.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise _invalid(exc)
    await db[notes.COLLECTION].update_one({"id": note_id}, {"$set": update})
    await notes.audit(db, me, "update", note_id)
    return notes.admin_view(await _note(db, note_id))


@admin_router.post("/{note_id}/publish")
async def admin_publish(note_id: str, me: dict = Depends(require_area("content"))):
    db = get_db()
    await _note(db, note_id)
    # Jede Freigabe macht die Notiz zur neuesten - auch eine zweite nach dem Zurückziehen.
    stamp = now_utc().isoformat()
    await db[notes.COLLECTION].update_one({"id": note_id}, {"$set": {"status": "published", "published_at": stamp, "updated_at": stamp}})
    await notes.audit(db, me, "publish", note_id)
    return notes.admin_view(await _note(db, note_id))


@admin_router.post("/{note_id}/unpublish")
async def admin_unpublish(note_id: str, me: dict = Depends(require_area("content"))):
    db = get_db()
    await _note(db, note_id)
    await db[notes.COLLECTION].update_one({"id": note_id}, {"$set": {"status": "draft", "published_at": None, "updated_at": now_utc().isoformat()}})
    await notes.audit(db, me, "unpublish", note_id)
    return notes.admin_view(await _note(db, note_id))


@admin_router.delete("/{note_id}")
async def admin_delete(note_id: str, me: dict = Depends(require_area("content"))):
    db = get_db()
    await _note(db, note_id)
    await db[notes.COLLECTION].delete_one({"id": note_id})
    await notes.audit(db, me, "delete", note_id)
    return {"ok": True}
