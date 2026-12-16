"""Prüfkonto für die App-Stores (#3146) - Anlegen, Sperren, Löschen. Logik in ``services/review_account.py``.

Nur der Superadmin (mit Zwei-Faktor): das Konto ist ein aktives Mitglied, und Löschen heißt Anonymisieren.
Die Antwort auf das Anlegen enthält das Passwort - sie wird nicht zwischengespeichert und nirgends geloggt.
"""
from fastapi import APIRouter, Depends, HTTPException, Response

from auth import require_super
from database import get_db
from services import review_account

router = APIRouter(prefix="/api/admin/review-account", tags=["admin"])


@router.get("")
async def review_account_status(me: dict = Depends(require_super())):
    return review_account.status_of(await review_account.current(get_db()))


@router.post("")
async def review_account_create(response: Response, me: dict = Depends(require_super())):
    try:
        created = await review_account.create(get_db(), me["id"])
    except review_account.ReviewAccountExists:
        raise HTTPException(status_code=409, detail="Es gibt schon ein Prüfkonto. Erst löschen, dann neu anlegen.") from None
    response.headers["Cache-Control"] = "no-store"
    return created


@router.post("/lock")
async def review_account_lock(me: dict = Depends(require_super())):
    status = await review_account.lock(get_db(), me["id"])
    if status is None:
        raise HTTPException(status_code=404, detail="Es gibt kein Prüfkonto.")
    return status


@router.delete("")
async def review_account_delete(me: dict = Depends(require_super())):
    if not await review_account.delete(get_db(), me["id"]):
        raise HTTPException(status_code=404, detail="Es gibt kein Prüfkonto.")
    return review_account.status_of(None)
