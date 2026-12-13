"""Direct user-to-user messaging routes."""
import logging
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from auth import get_current_user
from database import get_db
from services import moderation_standing
from models import new_id, now_utc
from services.friend_service import are_friends
from services.moderation import block_between, interaction_is_blocked
from services.notification_preferences import send_user_template
from services.permissions import holds_area
from services.rate_limit import enforce_rate_limit
from services.user_notifications import build_public_url, create_user_notification
from services.chat_attachments import MAX_ATTACHMENTS_PER_MESSAGE, chat_message_preview, claim_attachments
from services.stickers import sticker_for_message
from services import word_filter
from services.log_safe import log_safe
from services.private_fields import private_projection

router = APIRouter(prefix="/api/messages", tags=["messages"])
logger = logging.getLogger("tls.messages")

DM_PRIVACY_LABELS = {
    "everyone": "Alle eingeloggten Benutzer",
    "friends": "Nur Freunde",
    "team_members": "Nur gemeinsame Teammitglieder",
    "club_members": "Nur Vereinsmitglieder",
    "admins_only": "Nur Admins",
    "none": "Keine Direktnachrichten",
}


class DirectMessageCreate(BaseModel):
    message: str = Field(default="", max_length=1500)
    attachment_ids: list[str] = Field(default_factory=list, max_length=MAX_ATTACHMENTS_PER_MESSAGE)
    sticker_id: str | None = Field(default=None, max_length=80)


def _is_staff(user: dict | None) -> bool:
    """Die Moderation erreicht jede Person - auch bei „Nur Admins“ oder ohne Direktnachrichten -,
    etwa um eine Meldung zu klären. Der Bereich kommt aus der Rolle (Moderator und höher)."""
    return holds_area(user, "moderation")


def _label(user: dict | None) -> str:
    return (user or {}).get("display_name") or (user or {}).get("username") or "Benutzer"


def _public_user(user: dict | None) -> dict | None:
    if not user:
        return None
    return {
        "id": user.get("id"),
        "username": user.get("username"),
        "display_name": user.get("display_name"),
        "avatar_url": user.get("avatar_url"),
        "is_club_member": bool(user.get("is_club_member")),
        "dm_privacy": user.get("dm_privacy") or "everyone",
    }


def _partner_view(other: dict, contacts: set[str]) -> dict:
    """Die andere Seite eines Chats nach der Profilregel (#2700, ``services/person_search.py``): Ein privates Profil
    zeigt Anzeigename, Bild und Vereinsstatus erst, wenn die Person einem selbst geschrieben hat (``contacts``) -
    sonst nur den Benutzernamen. Die Entscheidungsfelder verlassen den Server nicht."""
    from services.person_search import shown_person

    return shown_person({**_public_user(other), "privacy_public_profile": other.get("privacy_public_profile"),
                         "anonymized_at": other.get("anonymized_at")}, contacts)


def _public_message(message: dict, users: dict[str, dict] | None = None, shown: dict[str, dict] | None = None) -> dict:
    """``shown``: schon nach der Profilregel aufbereitete Personen (``_partner_view``), sie gehen vor ``users``."""
    users = users or {}
    shown = shown or {}

    def person(user_id: str | None) -> dict | None:
        if user_id in shown:
            return shown[user_id]
        user = users.get(user_id)
        return _public_user(user) if user else None

    out = dict(message)
    out.pop("_id", None)
    out["sender"] = person(message.get("sender_id"))
    out["recipient"] = person(message.get("recipient_id"))
    return word_filter.public_moderation(out)


async def _share_team(db, sender_id: str, recipient_id: str) -> bool:
    sender_team_ids = [
        row["team_id"] for row in await db.team_members.find(
            {"user_id": sender_id}, {"_id": 0, "team_id": 1}
        ).to_list(200)
        if row.get("team_id")
    ]
    if not sender_team_ids:
        team_docs = await db.teams.find(
            {"member_ids": sender_id}, {"_id": 0, "id": 1}
        ).to_list(200)
        sender_team_ids = [team["id"] for team in team_docs if team.get("id")]
    if not sender_team_ids:
        return False
    if await db.team_members.count_documents({
        "user_id": recipient_id,
        "team_id": {"$in": sender_team_ids},
    }):
        return True
    return bool(await db.teams.count_documents({
        "id": {"$in": sender_team_ids},
        "member_ids": recipient_id,
    }))


async def _message_permission(db, sender: dict, recipient: dict) -> tuple[bool, str]:
    if sender["id"] == recipient["id"]:
        return False, "Du kannst dir selbst keine Direktnachricht senden."
    if await interaction_is_blocked(db, sender["id"], recipient["id"]):
        return False, "Zwischen diesen Konten sind keine Direktnachrichten möglich."
    if _is_staff(sender):
        return True, ""
    privacy = recipient.get("dm_privacy") or "everyone"
    if privacy == "everyone":
        return True, ""
    if privacy == "friends":
        if await are_friends(db, sender["id"], recipient["id"]):
            return True, ""
        return False, "Dieser Benutzer nimmt Direktnachrichten nur von Freunden an."
    if privacy == "team_members":
        if await _share_team(db, sender["id"], recipient["id"]):
            return True, ""
        return False, "Dieser Benutzer nimmt Direktnachrichten nur von gemeinsamen Teammitgliedern an."
    if privacy == "club_members":
        if sender.get("is_club_member"):
            return True, ""
        return False, "Dieser Benutzer nimmt Direktnachrichten nur von Vereinsmitgliedern an."
    if privacy == "admins_only":
        return False, "Dieser Benutzer nimmt Direktnachrichten nur von Moderation und Admins an."
    if privacy == "none":
        return False, "Dieser Benutzer nimmt aktuell keine Direktnachrichten an."
    return False, "Direktnachrichten sind für diesen Benutzer nicht verfügbar."


async def _get_active_user(db, user_id: str) -> dict:
    user = await db.users.find_one(
        {"id": user_id, "is_active": True, "is_banned": {"$ne": True}},
        private_projection(),
    )
    if not user:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")
    membership = await db.memberships.find_one({"user_id": user["id"]}, {"_id": 0})
    user["is_club_member"] = bool(membership and membership.get("member_status") in ("active", "honorary"))
    return user


@router.get("/users")
async def search_message_users(request: Request, q: str | None = None, me: dict = Depends(get_current_user)):
    """Wem schreiben (#2700, ``services/person_search.py``): öffentliche Profile und eigene Chats mit jedem Teil des
    Namens, private Profile nur mit dem exakten Benutzernamen - dann nur mit ihm, ohne Anzeigename und Bild."""
    from services.person_search import (SEARCH_WINDOW_SECONDS, contacts_of, findable, search_filter, search_limit, search_text,
                                        shown_person)

    db = get_db()
    needle = search_text(q)
    if len(needle) < 2:
        return []
    await enforce_rate_limit(request, "messages:user_search", search_limit(me, exact_private_hits=True), SEARCH_WINDOW_SECONDS,
                             subject=me["id"])
    contacts = await contacts_of(db, me["id"])
    users = await findable(db, await db.users.find(
        {
            "id": {"$ne": me["id"]},
            "is_active": True,
            "is_banned": {"$ne": True},
            **search_filter(needle, contacts),
        },
        private_projection("email"),
    ).sort("display_name", 1).to_list(25), contacts)
    for user in users:
        membership = await db.memberships.find_one({"user_id": user["id"]}, {"_id": 0})
        user["is_club_member"] = bool(membership and membership.get("member_status") in ("active", "honorary"))
        can_send, hint = await _message_permission(db, me, user)
        block = await block_between(db, me["id"], user["id"])
        user["can_message"] = can_send
        user["message_hint"] = hint
        user["blocked_by_me"] = bool(block and block.get("blocker_id") == me["id"])
        user["dm_privacy_label"] = DM_PRIVACY_LABELS.get(user.get("dm_privacy") or "everyone")
    return [shown_person({**_public_user(user), "privacy_public_profile": user.get("privacy_public_profile"),
                          "anonymized_at": user.get("anonymized_at")}, contacts) | {
        "can_message": user["can_message"],
        "message_hint": user["message_hint"],
        "blocked_by_me": user["blocked_by_me"],
        "dm_privacy_label": user["dm_privacy_label"],
    } for user in users]


@router.get("/conversations")
async def list_conversations(me: dict = Depends(get_current_user)):
    db = get_db()
    rows = await db.direct_messages.find(
        {"$or": [{"sender_id": me["id"]}, {"recipient_id": me["id"]}]},
        {"_id": 0},
    ).sort("created_at", -1).to_list(600)
    threads: dict[str, dict] = {}
    for row in rows:
        # Zurückgehaltene Nachrichten (#417) sieht nur, wer sie geschrieben hat.
        if not word_filter.visible_to(row, me["id"]):
            continue
        other_id = row["recipient_id"] if row.get("sender_id") == me["id"] else row.get("sender_id")
        if not other_id:
            continue
        if other_id not in threads:
            threads[other_id] = {"user_id": other_id, "latest_message": row, "unread_count": 0}
        if row.get("recipient_id") == me["id"] and not row.get("read_at"):
            threads[other_id]["unread_count"] += 1
    from services.person_search import contacts_of

    user_ids = list(threads)
    users = {me["id"]: me}
    users.update({u["id"]: u for u in await db.users.find(
        {"id": {"$in": user_ids}},
        {"_id": 0, "id": 1, "username": 1, "display_name": 1, "avatar_url": 1, "role": 1, "dm_privacy": 1,
         "privacy_public_profile": 1, "anonymized_at": 1},
    ).to_list(500)})
    # Profilregel (#2700): private Profile, die einem nie geschrieben haben, nur mit dem Benutzernamen.
    contacts = await contacts_of(db, me["id"])
    result = []
    for thread in threads.values():
        other = users.get(thread["user_id"])
        if not other:
            continue
        can_send, hint = await _message_permission(db, me, other)
        block = await block_between(db, me["id"], other["id"])
        partner = _partner_view(other, contacts)
        result.append({
            "user": partner,
            "latest_message": _public_message(thread["latest_message"], users, {other["id"]: partner}),
            "unread_count": thread["unread_count"],
            "can_send": can_send,
            "message_hint": hint,
            "blocked_by_me": bool(block and block.get("blocker_id") == me["id"]),
        })
    return result


THREAD_PAGE_SIZE = 50
THREAD_PAGE_MAX = 100


@router.get("/direct/{user_id}")
async def get_direct_thread(
    user_id: str,
    before: str | None = None,
    limit: int = THREAD_PAGE_SIZE,
    me: dict = Depends(get_current_user),
):
    """Die Unterhaltung seitenweise (#254): ohne ``before`` die neuesten
    Nachrichten, mit ``before`` die älteren vor dieser Nachricht. Gelesen
    markiert nur das Öffnen, nicht das Nachladen."""
    db = get_db()
    other = await _get_active_user(db, user_id)
    can_send, hint = await _message_permission(db, me, other)
    block = await block_between(db, me["id"], other["id"])
    page_size = max(1, min(int(limit or THREAD_PAGE_SIZE), THREAD_PAGE_MAX))
    thread = {
        "$or": [
            {"sender_id": me["id"], "recipient_id": other["id"]},
            {"sender_id": other["id"], "recipient_id": me["id"]},
        ]
    }
    query: dict = dict(thread)
    if before:
        anchor = await db.direct_messages.find_one({"id": before, **thread}, {"_id": 0, "created_at": 1})
        if not anchor:
            raise HTTPException(status_code=404, detail="Nachricht nicht gefunden")
        query["created_at"] = {"$lt": anchor["created_at"]}
    rows = await db.direct_messages.find(query, {"_id": 0}).sort("created_at", -1).to_list(page_size + 1)
    has_more = len(rows) > page_size
    rows = [row for row in reversed(rows[:page_size]) if word_filter.visible_to(row, me["id"])]
    if not before:
        now = now_utc().isoformat()
        await db.direct_messages.update_many(
            {"sender_id": other["id"], "recipient_id": me["id"], "read_at": {"$exists": False}},
            {"$set": {"read_at": now}},
        )
        await db.notifications.update_many(
            {"user_id": me["id"], "kind": "direct_message", "meta.thread_user_id": other["id"], "read": {"$ne": True}},
            {"$set": {"read": True}},
        )
    from services.person_search import contacts_of

    users = {me["id"]: me, other["id"]: other}
    partner = _partner_view(other, await contacts_of(db, me["id"]))
    return {
        "user": partner,
        "can_send": can_send,
        "message_hint": hint,
        "blocked_by_me": bool(block and block.get("blocker_id") == me["id"]),
        "messages": [_public_message(row, users, {other["id"]: partner}) for row in rows],
        "has_more": has_more,
        "page_size": page_size,
    }


@router.post("/direct/{user_id}")
async def send_direct_message(user_id: str, body: DirectMessageCreate, request: Request, me: dict = Depends(get_current_user)):
    db = get_db()
    await moderation_standing.require_chat_allowed(db, me)
    await enforce_rate_limit(request, "messages:direct:user", limit=60, window_seconds=3600, subject=me["id"])
    recipient = await _get_active_user(db, user_id)
    can_send, hint = await _message_permission(db, me, recipient)
    if not can_send:
        raise HTTPException(status_code=403, detail=hint or "Direktnachricht nicht erlaubt")
    text = body.message.strip()
    if not text and not body.attachment_ids and not body.sticker_id:
        raise HTTPException(status_code=400, detail="Nachricht darf nicht leer sein")
    now = now_utc().isoformat()
    message_id = new_id()
    sticker = await sticker_for_message(db, body.sticker_id, text, body.attachment_ids, me["id"])
    attachments = await claim_attachments(db, me["id"], body.attachment_ids, {
        "type": "direct", "user_ids": [me["id"], recipient["id"]], "message_id": message_id,
    })
    doc = {
        "id": message_id,
        "sender_id": me["id"],
        "recipient_id": recipient["id"],
        "message": text,
        "attachments": attachments,
        "sticker": sticker,
        "created_at": now,
        "updated_at": now,
    }
    # Wortfilter (#417): zurückgehalten heißt gespeichert, aber nur für den Absender sichtbar - bis die Moderation entscheidet.
    verdict = await word_filter.screen_message(db, doc, kind="direct", context={"recipient_id": recipient["id"]})
    await db.direct_messages.insert_one(doc)
    if verdict != "hold":
        try:
            from services import xp
            await xp.grant(me["id"], "community_chat", doc["id"])
        except Exception as exc:  # noqa: BLE001 - XP hält keine Nachricht auf
            logger.warning("[xp] community_chat für Nachricht %s nicht gutgeschrieben type=%s", doc["id"], type(exc).__name__)
    from services.change_events import publish_user_change
    from services.person_search import contacts_of
    shown = {recipient["id"]: _partner_view(recipient, await contacts_of(db, me["id"]))}
    if verdict == "hold":
        await publish_user_change([me["id"]], "messages")
        doc.pop("_id", None)
        return _public_message(doc, {me["id"]: me}, shown)
    # Both sides: the recipient sees the message, the sender's other devices too.
    await publish_user_change([me["id"], recipient["id"]], "messages")
    await create_user_notification(
        recipient["id"],
        title=f"Neue Nachricht von {_label(me)}",
        body=chat_message_preview(doc, 160),
        url=f"/profile?tab=inbox&to={me['id']}",
        kind="direct_message",
        meta={"message_id": doc["id"], "thread_user_id": me["id"]},
    )
    await send_user_template(
        recipient,
        "direct_message",
        display_name=_label(recipient),
        sender_name=_label(me),
        preview=chat_message_preview(doc, 300),
        url=await build_public_url(f"/messages/{me['id']}"),
        preferences_url=await build_public_url("/mein-bereich/benachrichtigungen"),
        dedupe_key=f"direct_message:{doc['id']}:{recipient['id']}",
        mail_meta={
            "kind": "direct_message",
            "message_id": doc["id"],
            "sender_id": me["id"],
            "recipient_id": recipient["id"],
        },
    )
    try:
        # Über die Warteschlange (#2338): eine Auswertung je Person und Takt, nicht eine volle je Nachricht.
        from services.achievement_queue import request_chat_evaluation
        await request_chat_evaluation(me["id"])
    except Exception:
        logger.warning("[achievements] Nachricht von %s nicht vorgemerkt", log_safe(me["id"]), exc_info=True)
    doc.pop("_id", None)
    return _public_message(doc, {me["id"]: me}, shown)
