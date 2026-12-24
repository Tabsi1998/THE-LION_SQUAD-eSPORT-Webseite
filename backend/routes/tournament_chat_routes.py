"""Turnier-Chat mit Erwähnungen.
"""
import logging
import re
from fastapi import HTTPException, Depends
from pydantic import BaseModel, Field
from database import get_db
from services.league_scope import is_league_staffel
from services.permissions import is_tournament_lead
from services import moderation_standing
from auth import get_current_user
from models import REGISTRATION_LIMIT, now_utc, new_id
from services.user_notifications import create_user_notification
from services.chat_attachments import MAX_ATTACHMENTS_PER_MESSAGE, chat_message_preview, claim_attachments, register_chat_access
from services import word_filter
from services.log_safe import log_safe
from routes.tournament_common import (
    TOURNAMENT_MUTATION_LOCKED_DETAIL,
    _get_visible_tournament,
    _is_tournament_locked,
    _is_tournament_staff,
    _resolve_tid,
)
from routes.tournament_router import router


MENTION_RE = re.compile(r"@([A-Za-z0-9_.-]{2,32})")


class TournamentChatCreate(BaseModel):
    message: str = Field(default="", max_length=1000)
    attachment_ids: list[str] = Field(default_factory=list, max_length=MAX_ATTACHMENTS_PER_MESSAGE)
    sticker_id: str | None = Field(default=None, max_length=80)


async def _can_use_tournament_chat(tournament: dict, user: dict | None) -> bool:
    if not user:
        return False
    if await _is_tournament_staff(tournament["id"], user):
        return True
    if tournament.get("show_chat") is not True:
        return False
    db = get_db()
    own_registration = await db.tournament_registrations.find_one(
        {
            "tournament_id": tournament["id"],
            "user_id": user["id"],
            "status": {"$in": ["approved", "checked_in"]},
        },
        {"id": 1},
    )
    if own_registration:
        return True
    user_team_ids = [
        row["team_id"] for row in await db.team_members.find(
            {"user_id": user["id"]},
            {"_id": 0, "team_id": 1},
        ).to_list(100)
        if row.get("team_id")
    ]
    if not user_team_ids:
        return False
    team_registration = await db.tournament_registrations.find_one(
        {
            "tournament_id": tournament["id"],
            "team_id": {"$in": user_team_ids},
            "status": {"$in": ["approved", "checked_in"]},
        },
        {"id": 1},
    )
    return bool(team_registration)


async def _attachment_allowed(db, context: dict, user: dict | None) -> bool:
    """Anhänge im Turnier-Chat sieht, wer den Turnier-Chat nutzen darf (services/chat_attachments.py)."""
    tournament = await db.tournaments.find_one({"id": context.get("tournament_id")}, {"_id": 0})
    return bool(tournament and await _can_use_tournament_chat(tournament, user))


register_chat_access("tournament", _attachment_allowed)


def _user_label(user: dict | None) -> str:
    return (user or {}).get("display_name") or (user or {}).get("username") or "Benutzer"


async def _tournament_chat_user_ids(db, tid: str) -> set[str]:
    regs = await db.tournament_registrations.find(
        {"tournament_id": tid, "status": {"$in": ["approved", "checked_in"]}},
        {"_id": 0, "user_id": 1, "team_id": 1},
    ).to_list(REGISTRATION_LIMIT)
    user_ids = {row.get("user_id") for row in regs if row.get("user_id")}
    team_ids = {row.get("team_id") for row in regs if row.get("team_id")}
    if team_ids:
        teams = await db.teams.find({"id": {"$in": list(team_ids)}}, {"_id": 0, "member_ids": 1}).to_list(len(team_ids))
        for team in teams:
            user_ids.update(team.get("member_ids") or [])
    staff_rows = await db.tournament_staff_assignments.find(
        {"tournament_id": tid, "is_active": {"$ne": False}},
        {"_id": 0, "user_id": 1},
    ).to_list(500)
    user_ids.update(row.get("user_id") for row in staff_rows if row.get("user_id"))
    return {user_id for user_id in user_ids if user_id}


async def _notify_tournament_mentions(db, tournament: dict, sender: dict, message: dict) -> set[str]:
    handles = {m.lower() for m in MENTION_RE.findall(message.get("message") or "")}
    if not handles:
        return set()
    candidates = await db.users.find(
        {
            "is_active": True,
            "is_banned": {"$ne": True},
            "$or": [{"username": {"$regex": f"^{re.escape(handle)}$", "$options": "i"}} for handle in handles],
        },
        {"_id": 0, "id": 1, "username": 1, "display_name": 1, "role": 1, "areas": 1},
    ).to_list(100)
    allowed_ids = await _tournament_chat_user_ids(db, tournament["id"])
    notified_ids: set[str] = set()
    # Profilregel (#2700): der Name, den alle im Chat sehen - ohne gelistetes Profil der Benutzername.
    from services.profile_avatars import public_label
    sender_name = await public_label(db, sender)
    for member in candidates:
        if member.get("id") == sender.get("id"):
            continue
        if member.get("id") not in allowed_ids and (is_league_staffel(tournament) or not is_tournament_lead(member)):
            continue
        await create_user_notification(
            member["id"],
            title=f"Erwähnung im Turnier-Chat: {tournament.get('title')}",
            body=f"{sender_name} hat dich erwähnt: {(message.get('message') or '')[:140]}",
            url=f"/tournaments/{tournament.get('slug') or tournament['id']}",
            kind="tournament_chat_mention",
            meta={"tournament_id": tournament["id"], "message_id": message["id"]},
        )
        notified_ids.add(member["id"])
    return notified_ids


async def _notify_tournament_chat_message(db, tournament: dict, sender: dict, message: dict, exclude_user_ids: set[str] | None = None) -> None:
    allowed_ids = await _tournament_chat_user_ids(db, tournament["id"])
    excluded = set(exclude_user_ids or set())
    excluded.add(sender.get("id"))
    recipient_ids = [uid for uid in allowed_ids if uid and uid not in excluded]
    if not recipient_ids:
        return
    title = tournament.get("title") or "Turnier"
    from services.profile_avatars import public_label
    sender_name = await public_label(db, sender)
    for recipient_id in recipient_ids:
        await create_user_notification(
            recipient_id,
            title=f"Neue Turniernachricht: {title}",
            body=f"{sender_name}: {chat_message_preview(message, 140)}",
            url=f"/tournaments/{tournament.get('slug') or tournament['id']}/chat",
            kind="tournament_chat_message",
            meta={"tournament_id": tournament["id"], "message_id": message["id"]},
        )


@router.get("/{tid}/chat")
async def list_tournament_chat(tid: str, me: dict = Depends(get_current_user)):
    db = get_db()
    tid = await _resolve_tid(tid)
    tournament = await _get_visible_tournament(tid, me)
    if not await _can_use_tournament_chat(tournament, me):
        raise HTTPException(status_code=403, detail="Turnier-Chat ist nur für Teilnehmer und Turnierleitung sichtbar")
    messages = await db.tournament_chat_messages.find(
        {"tournament_id": tid, "deleted_at": {"$exists": False}},
        {"_id": 0},
    ).sort("created_at", -1).to_list(100)
    messages.reverse()
    messages = [word_filter.public_moderation(m) for m in messages if word_filter.visible_to(m, me["id"])]
    user_ids = list({m.get("user_id") for m in messages if m.get("user_id")})
    # Profilregel (#2700, services/profile_avatars.shown_authors): Wer das Turnier nicht leitet, sieht eine Person ohne
    # gelistetes Profil mit dem Benutzernamen, ohne Bild und mit einer Ersatzkennung je Turnier; die eigenen Nachrichten
    # echt (``own``). Bilder nach der gemeinsamen Regel (#2697) - auch für die Leitung.
    from services.profile_avatars import shown_authors
    from services.tournament_permissions import leads_tournament
    authors = await shown_authors(db, f"tournament:{tid}", user_ids, me, lead=await leads_tournament(me, tid))
    for message in messages:
        author_id = message.get("user_id")
        author = authors.get(author_id or "") or {"id": None, "username": None, "display_name": "Benutzer", "avatar_url": None}
        message["author"] = author
        message["user_id"] = author["id"]
        message["own"] = bool(author_id and author_id == me["id"])
    return messages


@router.post("/{tid}/chat")
async def post_tournament_chat(tid: str, body: TournamentChatCreate, me: dict = Depends(get_current_user)):
    db = get_db()
    await moderation_standing.require_chat_allowed(db, me)
    tid = await _resolve_tid(tid)
    tournament = await _get_visible_tournament(tid, me)
    if _is_tournament_locked(tournament):
        raise HTTPException(status_code=423, detail=TOURNAMENT_MUTATION_LOCKED_DETAIL)
    if not await _can_use_tournament_chat(tournament, me):
        raise HTTPException(status_code=403, detail="Turnier-Chat ist nur für Teilnehmer und Turnierleitung sichtbar")
    text = body.message.strip()
    if not text and not body.attachment_ids and not body.sticker_id:
        raise HTTPException(status_code=400, detail="Nachricht darf nicht leer sein")
    now = now_utc().isoformat()
    message_id = new_id()
    from services.stickers import sticker_for_message
    sticker = await sticker_for_message(db, body.sticker_id, text, body.attachment_ids, me["id"])
    attachments = await claim_attachments(db, me["id"], body.attachment_ids, {
        "type": "tournament", "tournament_id": tid, "message_id": message_id,
    })
    doc = {
        "id": message_id,
        "tournament_id": tid,
        "user_id": me["id"],
        "message": text,
        "attachments": attachments,
        "sticker": sticker,
        "created_at": now,
        "updated_at": now,
    }
    verdict = await word_filter.screen_message(db, doc, kind="tournament", context={"tournament_id": tid})
    await db.tournament_chat_messages.insert_one(doc)
    if verdict != "hold":
        try:
            from services import xp
            await xp.grant(me["id"], "community_chat", doc["id"])
        except Exception as exc:  # noqa: BLE001 - XP hält keine Nachricht auf
            logging.getLogger("tls.tournament").warning("[xp] community_chat für Nachricht %s nicht gutgeschrieben type=%s", doc["id"], type(exc).__name__)
        mentioned_user_ids = await _notify_tournament_mentions(db, tournament, me, doc)
        await _notify_tournament_chat_message(db, tournament, me, doc, mentioned_user_ids)
    try:
        # Über die Warteschlange (#2338): eine Auswertung je Person und Takt, nicht eine volle je Nachricht.
        from services.achievement_queue import request_chat_evaluation
        await request_chat_evaluation(me["id"])
    except Exception:
        logging.getLogger("tls.tournament").warning("[achievements] Turnierchat-Nachricht in %s nicht vorgemerkt", log_safe(tid), exc_info=True)
    doc.pop("_id", None)
    doc = word_filter.public_moderation(doc)
    from services.xp_view import prestige_map
    doc["author"] = {
        "id": me.get("id"),
        "username": me.get("username"),
        "display_name": me.get("display_name") or me.get("username"),
        "avatar_url": me.get("avatar_url"),
        "prestige": (await prestige_map(db, [me.get("id")])).get(me.get("id"), 0),
    }
    doc["own"] = True
    return doc
