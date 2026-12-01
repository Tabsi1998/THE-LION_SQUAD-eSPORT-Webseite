"""Den eigenen Benutzernamen wählen und ändern (#2700, Entscheidungen Fabian 01.12.2026) - Regeln in ``services/usernames.py``.

- ``POST /api/users/me/username``: wählen oder den Vorschlag bestätigen. Das geht nur, solange der Name automatisch vergeben
  ist (neues Google-Konto mit „Loewe1234“ oder älteres Google-Konto mit dem Namen aus der Anlage). Setzt
  ``username_chosen``; ab dann steht die Person öffentlich mit ihm da statt als „Spieler“. Zählt nicht als Änderung.
- ``PUT /api/users/me/username``: ändern (Grunddaten), höchstens alle 30 Tage; der alte Name bleibt 90 Tage gesperrt und
  sein Profil-Link führt zum neuen. Nur mit gewähltem Namen.
- ``POST /api/users/me/username/hint/close``: der Hinweis „Benutzername wählen?“ in Mein Bereich ist weggeklickt.

Nur für die angemeldete Person selbst. Das Protokoll trägt nur Kennungen, keine Namen.
"""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from auth import get_current_user
from database import get_db
from models import now_utc, new_id
from services.rate_limit import enforce_rate_limit
from services.usernames import (CHOOSE_USERNAME_FIRST, USERNAME_CHANGE_DAYS, USERNAME_RESERVED, auto_named_ids, change_blocked_until,
                                history_after_change, username_fields, username_problem, username_reserved, username_state,
                                username_taken)

router = APIRouter(prefix="/api/users/me/username", tags=["users"])

ALREADY_CHOSEN = "Dein Benutzername steht schon fest."
TAKEN = "Benutzername bereits vergeben"
SAME_NAME = "Das ist schon dein Benutzername."
CHANGED_MEANWHILE = "Dein Benutzername wurde gerade schon geändert."


class UsernameChoice(BaseModel):
    username: str = Field(min_length=1, max_length=64)


async def _state(db, me: dict) -> dict:
    user = await db.users.find_one({"id": me["id"]}, {"_id": 0, "id": 1, "username": 1, "username_chosen": 1, "auth_provider": 1,
                                                       "username_hint_closed_at": 1, "username_changed_at": 1,
                                                       "username_history": 1})
    if not user:
        raise HTTPException(404, "Konto nicht gefunden")
    return {**user, **username_state(user, auto_named=user["id"] in await auto_named_ids(db, [user]))}


@router.post("")
async def choose_username(body: UsernameChoice, request: Request, me: dict = Depends(get_current_user)):
    """Wählen oder bestätigen. Derselbe Name (auch nur anders geschrieben) bestätigt; ein anderer muss frei sein und der
    Regel und dem Wortfilter genügen wie bei der Registrierung."""
    await enforce_rate_limit(request, "username_choice", 20, 300, subject=me["id"])
    db = get_db()
    current = await _state(db, me)
    if current["username_chosen"]:
        raise HTTPException(409, ALREADY_CHOSEN)
    wanted = body.username.strip()
    problem = username_problem(wanted)
    if problem:
        raise HTTPException(400, f"Benutzername: {problem}")
    if wanted.lower() != str(current.get("username") or "").lower():
        # Reserviert (Runde 4): nur ein neuer Name - den eigenen Vorschlag („Loewe1234“) zu übernehmen geht.
        if username_reserved(wanted):
            raise HTTPException(409, USERNAME_RESERVED)
        if await username_taken(db, wanted, except_id=me["id"]):
            raise HTTPException(409, TAKEN)
        # Wortfilter (#417): dieselbe Prüfung wie bei der Registrierung - ein gesperrtes Wort kommt nicht ins System.
        from services import word_filter
        await word_filter.screen_field(db, wanted, kind="username", user_id=me["id"], ref_id=me["id"])
    now = now_utc().isoformat()
    # Gleichzeitig (#2700): nur, solange noch nicht gewählt - eine zweite Anfrage derselben Person ändert nichts mehr. Ein
    # Name, den ein anderes Konto zwischen Prüfung und Schreiben bekommen hat, scheitert am Index auf ``username_lower``.
    try:
        result = await db.users.update_one({"id": me["id"], "username_chosen": {"$ne": True}},
                                           {"$set": {**username_fields(wanted), "username_chosen": True, "updated_at": now}})
    except DuplicateKeyError:
        raise HTTPException(409, TAKEN) from None
    if not result.matched_count:
        raise HTTPException(409, ALREADY_CHOSEN)
    await db.audit_logs.insert_one({"id": new_id(), "action": "user.username.choose", "actor_id": me["id"], "target_id": me["id"],
                                    "data": {"changed": wanted != current.get("username")}, "created_at": now})
    return {"username": wanted, **username_state({"username_chosen": True})}


@router.put("")
async def change_username(body: UsernameChoice, request: Request, me: dict = Depends(get_current_user)):
    """Ändern (Entscheidung Fabian, Runde 4): höchstens alle 30 Tage, dieselben Regeln wie beim Wählen. Nur die
    Schreibweise zu ändern geht jederzeit (Runde 5): Es zählt nicht für die 30 Tage und sperrt keinen Namen. Den eigenen,
    noch gesperrten alten Namen zurückzuholen geht."""
    await enforce_rate_limit(request, "username_change", 20, 300, subject=me["id"])
    db = get_db()
    current = await _state(db, me)
    if not current["username_chosen"]:
        raise HTTPException(409, CHOOSE_USERNAME_FIRST)
    wanted = body.username.strip()
    old = str(current.get("username") or "")
    if wanted == old:
        raise HTTPException(400, SAME_NAME)
    problem = username_problem(wanted)
    if problem:
        raise HTTPException(400, f"Benutzername: {problem}")
    now = now_utc()
    # Nur die Schreibweise (Runde 5): derselbe Name - das zählt nicht für die 30 Tage und geht auch in der Sperrfrist.
    case_only = wanted.lower() == old.lower()
    blocked = None if case_only else change_blocked_until(current, now)
    if blocked:
        from services.date_text import format_date
        raise HTTPException(409, f"Den Benutzernamen kannst du höchstens alle {USERNAME_CHANGE_DAYS} Tage ändern – wieder ab "
                                 f"{format_date(blocked, relative=False)}.")
    if not case_only:
        if username_reserved(wanted):
            raise HTTPException(409, USERNAME_RESERVED)
        if await username_taken(db, wanted, except_id=me["id"]):
            raise HTTPException(409, TAKEN)
        from services import word_filter
        await word_filter.screen_field(db, wanted, kind="username", user_id=me["id"], ref_id=me["id"])
    now_iso = now.isoformat()
    # Gleichzeitig: nur vom gelesenen Namen aus und - bei einem neuen Namen - nur, wenn seit der letzten Änderung 30 Tage um sind.
    since = (now - timedelta(days=USERNAME_CHANGE_DAYS)).isoformat()
    still: dict = {"id": me["id"], "username": old}
    changes: dict = {**username_fields(wanted), "username_chosen": True, "updated_at": now_iso,
                     "username_history": history_after_change(current, wanted, now)}
    if not case_only:
        still["$or"] = [{"username_changed_at": {"$exists": False}}, {"username_changed_at": None}, {"username_changed_at": {"$lte": since}}]
        changes["username_changed_at"] = now_iso
    try:
        result = await db.users.update_one(still, {"$set": changes})
    except DuplicateKeyError:
        raise HTTPException(409, TAKEN) from None
    if not result.matched_count:
        raise HTTPException(409, CHANGED_MEANWHILE)
    await db.audit_logs.insert_one({"id": new_id(), "action": "user.username.change", "actor_id": me["id"], "target_id": me["id"],
                                    "data": {}, "created_at": now_iso})
    from services.change_events import publish_user_change
    await publish_user_change([me["id"]], "users")
    return {"username": wanted, "username_changed_at": changes.get("username_changed_at") or current.get("username_changed_at")}


@router.post("/hint/close")
async def close_username_hint(request: Request, me: dict = Depends(get_current_user)):
    await enforce_rate_limit(request, "username_hint", 20, 60, subject=me["id"])
    db = get_db()
    await db.users.update_one({"id": me["id"]}, {"$set": {"username_hint_closed_at": now_utc().isoformat()}})
    current = await _state(db, me)
    return {key: current[key] for key in ("username_chosen", "username_choice_required", "username_hint")}
