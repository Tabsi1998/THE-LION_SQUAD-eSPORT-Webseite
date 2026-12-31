"""Tickets im Discord (#2252): Einstellungen je Thema, Raum aus der Inbox öffnen, schließen, wieder öffnen - und die eigenen
Tickets für die Person. Die Logik steht in ``services/tickets.py``."""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import get_current_user, require_area
from database import get_db
from services import tickets

router = APIRouter(prefix="/api/tickets", tags=["tickets"])


class TicketRoute(BaseModel):
    guild_id: str = Field(default="", max_length=22)
    parent_id: str = Field(default="", max_length=22)
    role_id: str = Field(default="", max_length=22)
    mode: Literal["channel", "thread"] = "channel"


class TicketSettings(BaseModel):
    enabled: bool = False
    delete_after_days: int = Field(default=tickets.DEFAULT_DELETE_DAYS, ge=1, le=tickets.MAX_DELETE_DAYS)
    routes: dict[str, TicketRoute] = Field(default_factory=dict)


@router.get("/settings")
async def get_ticket_settings(me: dict = Depends(require_area("club"))):
    from services.contact_topics import TOPIC_LABELS

    db = get_db()
    guilds = await db.discord_guilds.find({"left_at": None}, {"_id": 0, "guild_id": 1, "name": 1, "role": 1, "enabled": 1}).to_list(50)
    return {"settings": await tickets.load_settings(db), "topics": [{"value": key, "label": label} for key, label in TOPIC_LABELS.items()],
            "guilds": guilds}


@router.put("/settings")
async def put_ticket_settings(body: TicketSettings, me: dict = Depends(require_area("club"))):
    db = get_db()
    try:
        saved = await tickets.save_settings(db, body.model_dump(), me["id"])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    await db.audit_logs.insert_one({"id": tickets.new_id(), "action": "tickets.settings", "actor_id": me["id"], "target_id": tickets.SETTINGS_ID,
                                    "data": {"enabled": saved["enabled"], "topics": sorted(saved["routes"])}, "created_at": tickets.now_utc().isoformat()})
    return saved


@router.get("/settings/guilds/{guild_id}")
async def ticket_guild_options(guild_id: str, me: dict = Depends(require_area("club"))):
    """Kategorien, Textkanäle und Rollen eines Servers zur Auswahl - nur Server aus dem Verzeichnis."""
    from services import discord_ticket_rooms

    db = get_db()
    if not await db.discord_guilds.find_one({"guild_id": guild_id}, {"_id": 1}):
        raise HTTPException(404, "Diesen Server kennt die Website nicht.")
    result = await discord_ticket_rooms.guild_options_anywhere(guild_id)
    if not result.get("ok"):
        return {**result, "text": tickets.TEXTS.get(result.get("reason") or "", "Gerade nicht abrufbar.")}
    return result


async def _contact(db, cid: str) -> dict:
    doc = await db.contact_messages.find_one({"id": cid}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Nachricht nicht gefunden.")
    return doc


@router.post("/contact/{cid}/open")
async def open_ticket_room(cid: str, me: dict = Depends(require_area("club"))):
    """Aus der Inbox: den Raum (noch einmal) öffnen - etwa nachdem der Bot ein Recht bekommen hat."""
    db = get_db()
    result = await tickets.open_ticket(db, await _contact(db, cid))
    if not result.get("ok"):
        raise HTTPException(409, tickets.team_text(result.get("reason"), "Der Ticket-Raum gibt es schon oder ging nicht auf."))
    return tickets.public_ticket(result["ticket"])


async def _room(db, cid: str) -> dict:
    room = await db.discord_tickets.find_one({"contact_id": cid}, {"_id": 0})
    if not room:
        raise HTTPException(404, "Zu dieser Nachricht gibt es kein Ticket im Discord.")
    return room


@router.post("/contact/{cid}/close")
async def close_ticket_room(cid: str, me: dict = Depends(require_area("club"))):
    db = get_db()
    result = await tickets.close_ticket(db, await _room(db, cid), me.get("display_name") or "Team")
    if not result.get("ok"):
        raise HTTPException(409, tickets.TEXTS["closed"])
    return tickets.public_ticket(result["ticket"])


@router.post("/contact/{cid}/reopen")
async def reopen_ticket_room(cid: str, me: dict = Depends(require_area("club"))):
    db = get_db()
    result = await tickets.reopen_ticket(db, await _room(db, cid), me.get("display_name") or "Team")
    if not result.get("ok"):
        raise HTTPException(409, tickets.TEXTS.get(result["reason"], tickets.TEXTS["already_open"]))
    return tickets.public_ticket(result["ticket"])


def _own_room(room: Optional[dict]) -> Optional[dict]:
    """Der Discord-Raum aus Sicht der Person: Stand, Link und wer übernommen hat - ohne Fehlertext für das Team und Löschfrist."""
    public = tickets.public_ticket(room)
    if not public:
        return None
    return {key: public[key] for key in ("id", "state", "url", "claimed_by_name", "created_at", "closed_at", "deleted_at")}


def _own_view(doc: dict, room: Optional[dict]) -> dict:
    """Was die Person von ihrer Anfrage sieht: Thema, Text, Antworten mit Namen der Schreibenden und wer das Ticket im Discord
    übernommen hat - keine Notiz, keine Zuweisung in der Inbox, kein Fehlertext für das Team."""
    replies = [{"text": row.get("text"), "at": row.get("at"), "team": row.get("team", True), "author": row.get("author") or ("Team" if row.get("team", True) else "Du")}
               for row in doc.get("replies") or []]
    return {"id": doc["id"], "topic": doc.get("topic"), "topic_label": tickets.topic_label(doc.get("topic")), "subject": doc.get("subject"),
            "message": doc.get("message"), "status": doc.get("status"), "created_at": doc.get("created_at"), "replies": replies,
            "ticket": _own_room(room)}


@router.get("/mine")
async def my_tickets(me: dict = Depends(get_current_user)):
    """Die eigenen Anfragen mit Verlauf (#2252): Grundlage für die Ticket-Liste im Profil und in der App."""
    db = get_db()
    docs = await db.contact_messages.find({"user_id": me["id"], "status": {"$ne": "spam"}}, {"_id": 0}).sort("created_at", -1).to_list(100)
    rooms = await tickets.tickets_by_contact(db, [doc["id"] for doc in docs])
    return {"items": [_own_view(doc, rooms.get(doc["id"])) for doc in docs]}
