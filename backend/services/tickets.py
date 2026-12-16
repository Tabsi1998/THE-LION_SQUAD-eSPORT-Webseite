"""Tickets über die Website und im Discord (#2252, Teil von #2251: MEE6 ablösen).

Ein Ticket ist eine Kontaktanfrage (``contact_messages``, #1397/#2131) mit einem privaten Raum im Discord. Die Anfrage
bleibt der eine Datensatz: Verlauf, Status und zuständige Person stehen dort und in der Kontakt-Inbox. Der Raum steht in
``discord_tickets`` (eine Zeile je Anfrage) - getrennt, damit seine Löschfrist auch läuft, wenn die Anfrage schon weg ist.

**Wann gibt es einen Raum?** Tickets sind eingeschaltet, das Thema hat ein Ziel (Server, Kategorie bzw. Textkanal, Rolle,
Kanal oder Thread) und die Person hat ihr Discord-Konto verknüpft. Ohne Konto bleibt es eine Anfrage in der Inbox und wird
per Mail beantwortet - wie bisher.

**Eingänge:** das Kontaktformular (eingeloggt) und ``/ticket`` im Discord (nur verknüpft).

**Spam-Schutz:** höchstens ``MAX_OPEN_PER_PERSON`` offene Räume je Person, geprüft in ``open_ticket`` - also für jeden Eingang.
``/ticket`` zählt zusätzlich die Anfragen je Person und Stunde, auch gescheiterte (das Formular hat den Spam-Schutz).

**Der Bot liest nicht mit** (Entscheidung Obmann, 07.12.2026): Antworten im Discord gehen über den Knopf „Antworten“ mit
Formular, so landen sie in der Anfrage. Was im Admin beantwortet wird, postet der Bot in den Raum (statt einer Mail).
Knöpfe: Antworten, Übernehmen, Schließen, Wieder öffnen. Beim Schließen bekommt die Person den Verlauf per Direktnachricht,
der Raum wird nach der Frist (Vorgabe 30 Tage, Entscheidung Obmann) gelöscht.

**Rechte:** Antworten dürfen die Person und das Team; übernehmen und wieder öffnen nur das Team; schließen beide. Team heißt:
die Rolle des Themas am Server - oder ein verknüpftes Konto mit Vereinsverwaltung. Jeder Knopf gilt nur im eigenen Raum.
"""
from __future__ import annotations

import logging
import re
from datetime import timedelta

from pymongo.errors import DuplicateKeyError

from models import new_id, now_utc
from services.log_safe import log_safe

logger = logging.getLogger("tls.tickets")

COLLECTION = "discord_tickets"
SETTINGS_ID = "tickets"
DEFAULT_DELETE_DAYS = 30
MAX_DELETE_DAYS = 90
# So viele offene Räume je Person - für jeden Eingang (Formular, /ticket, „Raum öffnen“ in der Inbox). Wieder öffnen durch
# das Team zählt nicht dagegen: das ist eine Entscheidung des Teams, kein neuer Raum.
MAX_OPEN_PER_PERSON = 3
ACTIVE_STATES = ("opening", "open")
# /ticket je Person: so viele Anfragen in dieser Zeit - auch wenn der Raum nicht aufgeht (dann zählt die Grenze oben nicht,
# jede Anfrage weckt aber den Vorstand). Das Formular hat dafür den Spam-Schutz (je IP und E-Mail).
DISCORD_REQUESTS_PER_WINDOW = 5
DISCORD_WINDOW = timedelta(hours=1)
MODES = ("channel", "thread")
ACTIONS = ("reply", "claim", "close", "reopen")
CUSTOM_ID = re.compile(r"^tls-ticket:(?P<action>reply|claim|close|reopen):(?P<id>[0-9a-f-]{36})$")
TEXT_MAX = 4000
EMBED_MAX = 4000
COLOR_OPEN = 0x23AAE1
COLOR_CLOSED = 0x6B7280
_SNOWFLAKE = re.compile(r"^\d{15,22}$")
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

TEXTS = {
    "tickets_off": "Tickets im Discord sind ausgeschaltet.",
    "no_route": "Für dieses Thema ist kein Ticket-Kanal eingestellt.",
    "not_linked": "Dein Discord-Konto ist nicht mit der Website verknüpft – mit `/verknuepfen` steht, wie es geht.",
    "not_in_guild": "Die Person ist nicht auf dem Discord-Server des Themas.",
    "unknown_guild": "Der Bot ist nicht auf dem Server des Themas.",
    "unknown_category": "Die Kategorie des Themas gibt es nicht mehr.",
    "unknown_channel": "Der Kanal des Themas gibt es nicht mehr.",
    "unknown_role": "Die Rolle des Themas gibt es nicht mehr.",
    "forbidden": "Dem Bot fehlen Rechte: „Kanäle verwalten“ und „Berechtigungen verwalten“ in der Kategorie (Thread: „Private Threads erstellen“).",
    "bot_offline": "Der Bot ist nicht verbunden.",
    "too_many": f"Du hast schon {MAX_OPEN_PER_PERSON} offene Tickets – schließ erst eines, dann geht ein neues.",
    "too_fast": "Du hast in der letzten Stunde schon einige Tickets angefragt – bitte später noch einmal.",
    "unknown_ticket": "Dieses Ticket gibt es nicht mehr.",
    "wrong_room": "Dieser Knopf gehört zu einem anderen Ticket.",
    "staff_only": "Das darf nur das Team dieses Tickets.",
    "not_allowed": "Das darfst du in diesem Ticket nicht.",
    "closed": "Das Ticket ist geschlossen.",
    "already_open": "Das Ticket ist schon offen.",
    "deleted": "Der Ticket-Kanal ist schon gelöscht.",
    "empty": "Die Antwort ist leer.",
}
# Für Inbox und Admin: dieselben Gründe, an das Team gerichtet.
TEAM_TEXTS = {"too_many": f"Die Person hat schon {MAX_OPEN_PER_PERSON} offene Tickets – erst eines schließen, dann geht dieser Raum auf."}


def team_text(reason: str | None, fallback: str | None = None) -> str | None:
    return TEAM_TEXTS.get(reason or "") or TEXTS.get(reason or "", fallback if fallback is not None else reason)


# ---------------------------------------------------------------- Einstellungen


def _snowflake(value) -> str:
    text = str(value or "").strip()
    return text if _SNOWFLAKE.fullmatch(text) else ""


def _days(value) -> int:
    try:
        days = int(value)
    except (TypeError, ValueError):
        return DEFAULT_DELETE_DAYS
    return min(MAX_DELETE_DAYS, max(1, days))


def ticket_settings(raw: dict | None) -> dict:
    """Die Einstellungen mit Vorgaben. Ein Ziel zählt nur vollständig: Server, Kategorie/Kanal, Rolle, Art."""
    from routes.contact_board_routes import TOPIC_LABELS

    raw = raw or {}
    routes: dict[str, dict] = {}
    for topic, row in (raw.get("routes") or {}).items():
        if topic not in TOPIC_LABELS or not isinstance(row, dict):
            continue
        route = {"guild_id": _snowflake(row.get("guild_id")), "parent_id": _snowflake(row.get("parent_id")),
                 "role_id": _snowflake(row.get("role_id")), "mode": row.get("mode") if row.get("mode") in MODES else "channel"}
        if route["guild_id"] and route["parent_id"] and route["role_id"]:
            routes[topic] = route
    return {"enabled": bool(raw.get("enabled")), "delete_after_days": _days(raw.get("delete_after_days", DEFAULT_DELETE_DAYS)), "routes": routes}


async def load_settings(db) -> dict:
    return ticket_settings(await db.settings.find_one({"id": SETTINGS_ID}, {"_id": 0}))


async def save_settings(db, body: dict, actor_id: str) -> dict:
    """Speichern aus dem Admin. Unvollständige Ziele fallen heraus; ein Server muss im Server-Verzeichnis stehen."""
    cleaned = ticket_settings(body)
    known = {row["guild_id"] async for row in db.discord_guilds.find({}, {"_id": 0, "guild_id": 1})}
    unknown = sorted({route["guild_id"] for route in cleaned["routes"].values()} - known)
    if unknown:
        raise ValueError("Diesen Server kennt die Website nicht – erst den Bot dort hinzufügen.")
    await db.settings.update_one({"id": SETTINGS_ID}, {"$set": {**cleaned, "id": SETTINGS_ID, "updated_at": now_utc().isoformat(),
                                                                "updated_by": actor_id}}, upsert=True)
    return cleaned


def route_for(settings: dict, topic: str | None) -> dict | None:
    if not settings.get("enabled"):
        return None
    return (settings.get("routes") or {}).get(str(topic or "")) or None


# ---------------------------------------------------------------- Texte


def plain(value: str | None, limit: int = TEXT_MAX) -> str:
    return _CONTROL_CHARS.sub("", str(value or "").replace("\r\n", "\n").replace("\r", "\n")).strip()[:limit]


def _clip(text: str, limit: int = EMBED_MAX) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def room_name(ticket_id: str, closed: bool = False) -> str:
    """Ohne Namen der Person: der Kanalname ist für alle mit Leserecht in der Kategorie sichtbar."""
    return f"{'geschlossen' if closed else 'ticket'}-{ticket_id[:6]}"


def custom_id(action: str, ticket_id: str) -> str:
    return f"tls-ticket:{action}:{ticket_id}"


def room_buttons(ticket_id: str, state: str) -> list[dict]:
    if state == "closed":
        return [{"label": "Wieder öffnen", "custom_id": custom_id("reopen", ticket_id), "style": "secondary"}]
    return [{"label": "Antworten", "custom_id": custom_id("reply", ticket_id), "style": "primary"},
            {"label": "Übernehmen", "custom_id": custom_id("claim", ticket_id), "style": "secondary"},
            {"label": "Schließen", "custom_id": custom_id("close", ticket_id), "style": "danger"}]


def topic_label(topic: str | None) -> str:
    from routes.contact_board_routes import TOPIC_LABELS

    return TOPIC_LABELS.get(str(topic or ""), "Anfrage")


def opening_embed(contact: dict, ticket_id: str) -> dict:
    return {"title": _clip(f"Ticket: {topic_label(contact.get('topic'))}", 256),
            "description": _clip(f"**{plain(contact.get('subject'), 200)}**\n\n{plain(contact.get('message'))}"),
            "color": COLOR_OPEN,
            "footer": {"text": f"Ticket {ticket_id[:6]} · Antworten nur über den Knopf – so steht alles auch auf der Website."}}


def reply_embed(text: str, author: str, *, team: bool) -> dict:
    return {"description": _clip(plain(text)), "color": COLOR_OPEN if team else COLOR_CLOSED,
            "author": {"name": _clip(f"{author or 'Unbekannt'} ({'Team' if team else 'Anfrage'})", 250)}}


def transcript_lines(contact: dict) -> list[str]:
    """Der Verlauf aus der Website - nur, was über die Website oder den Knopf geschrieben wurde."""
    lines = [f"**{plain(contact.get('subject'), 200)}**", plain(contact.get("message"))]
    for reply in contact.get("replies") or []:
        who = reply.get("author") or ("Team" if reply.get("team", True) else "Du")
        lines.append(f"\n**{who}** ({str(reply.get('at') or '')[:10]}):\n{plain(reply.get('text'))}")
    return lines


def transcript_embed(contact: dict, ticket_id: str) -> dict:
    return {"title": _clip(f"Dein Ticket „{topic_label(contact.get('topic'))}“ ist geschlossen", 256),
            "description": _clip("\n".join(transcript_lines(contact))), "color": COLOR_CLOSED,
            "footer": {"text": f"Ticket {ticket_id[:6]} · Der Verlauf steht auch auf der Website."}}


def channel_url(ticket: dict) -> str:
    if ticket.get("guild_id") and ticket.get("channel_id") and not ticket.get("deleted_at"):
        return f"https://discord.com/channels/{ticket['guild_id']}/{ticket['channel_id']}"
    return ""


def public_ticket(ticket: dict | None) -> dict | None:
    """Was Inbox und Website zeigen - ohne Discord-Kennungen der Personen."""
    if not ticket:
        return None
    return {"id": ticket["id"], "state": ticket.get("state"), "mode": ticket.get("mode"), "url": channel_url(ticket),
            "error": team_text(ticket.get("reason")) if ticket.get("state") == "failed" else None,
            "claimed_by_name": ticket.get("claimed_by_name") or "", "created_at": ticket.get("created_at"),
            "closed_at": ticket.get("closed_at"), "delete_after": ticket.get("delete_after"), "deleted_at": ticket.get("deleted_at")}


# ---------------------------------------------------------------- Daten


async def ensure_indexes(db) -> None:
    await db.discord_tickets.create_index("id", unique=True)
    await db.discord_tickets.create_index("contact_id", unique=True)
    await db.discord_tickets.create_index([("state", 1), ("delete_after", 1)])
    await db.discord_tickets.create_index("channel_id")
    await db.discord_tickets.create_index([("user_id", 1), ("state", 1)])


async def discord_id_of(db, user_id: str | None) -> str:
    if not user_id:
        return ""
    row = await db.platform_links.find_one({"platform": "discord", "user_id": user_id}, {"_id": 0, "external_id": 1})
    return _snowflake((row or {}).get("external_id"))


async def user_of_discord(db, discord_user_id) -> str:
    row = await db.platform_links.find_one({"platform": "discord", "external_id": str(discord_user_id)}, {"_id": 0, "user_id": 1})
    return str((row or {}).get("user_id") or "")


async def tickets_by_contact(db, contact_ids: list[str]) -> dict[str, dict]:
    if not contact_ids:
        return {}
    rows = await db.discord_tickets.find({"contact_id": {"$in": list(contact_ids)}}, {"_id": 0}).to_list(None)
    return {row["contact_id"]: row for row in rows}


async def _post(ticket: dict, embed: dict, *, buttons: list[dict] | None = None, mention_role: bool = False) -> dict:
    from services.discord_runtime import bot

    try:
        return await bot.send_embed(ticket["channel_id"], embed, buttons,
                                    content=f"<@&{ticket['role_id']}>" if mention_role and ticket.get("role_id") else None,
                                    mention_role_ids=[ticket["role_id"]] if mention_role and ticket.get("role_id") else None)
    except Exception as exc:  # noqa: BLE001 - ein Discord-Fehler hält die Website nie auf
        logger.info("[tickets] Nachricht in %s gescheitert: %s", log_safe(ticket.get("id")), type(exc).__name__)
        return {"ok": False, "reason": "error"}


async def open_ticket(db, contact: dict) -> dict:
    """Den Raum zu einer Anfrage öffnen - höchstens einmal je Anfrage. Scheitert Discord, bleibt die Anfrage in der Inbox
    und der Grund steht am Ticket."""
    from services import discord_ticket_rooms as rooms

    if contact.get("status") == "spam":
        return {"ok": False, "reason": "spam"}
    settings = await load_settings(db)
    if not settings["enabled"]:
        return {"ok": False, "reason": "tickets_off"}
    route = route_for(settings, contact.get("topic"))
    if not route:
        return {"ok": False, "reason": "no_route"}
    discord_user_id = await discord_id_of(db, contact.get("user_id"))
    if not discord_user_id:
        return {"ok": False, "reason": "not_linked"}
    if await _active_count(db, contact["user_id"], other_than=contact["id"]) >= MAX_OPEN_PER_PERSON:
        return {"ok": False, "reason": "too_many"}
    now = now_utc().isoformat()
    ticket = {"id": new_id(), "contact_id": contact["id"], "user_id": contact.get("user_id"), "discord_user_id": discord_user_id,
              "topic": contact.get("topic"), "guild_id": route["guild_id"], "parent_id": route["parent_id"], "role_id": route["role_id"],
              "mode": route["mode"], "state": "opening", "channel_id": None, "created_at": now, "closed_at": None, "delete_after": None,
              "deleted_at": None, "reason": None}
    try:
        await db.discord_tickets.insert_one(dict(ticket))
    except DuplicateKeyError:
        existing = await db.discord_tickets.find_one({"contact_id": contact["id"]}, {"_id": 0}) or {}
        if existing.get("state") != "failed":
            return {"ok": existing.get("state") == "open", "reason": "exists", "ticket": existing}
        # Ein gescheiterter Versuch darf neu - bedingt, damit zwei Klicks keinen zweiten Raum anlegen.
        fresh = {key: ticket[key] for key in ("guild_id", "parent_id", "role_id", "mode", "discord_user_id")}
        claimed = await db.discord_tickets.update_one({"id": existing["id"], "state": "failed"},
                                                      {"$set": {"state": "opening", "reason": None, **fresh}})
        if claimed.modified_count != 1:
            return {"ok": False, "reason": "exists", "ticket": existing}
        ticket = {**existing, **fresh, "state": "opening"}
    # Erst den Platz nehmen („opening“), dann alle anderen zählen: von zwei gleichzeitigen Anfragen sieht die später zählende
    # die andere schon - über die Grenze kommt so nie jemand (im ungünstigsten Fall gehen beide nicht auf, die Anfragen bleiben
    # in der Inbox). MongoDB kennt kein „zähle und füge ein“ in einem Schritt.
    if await _active_count(db, ticket["user_id"], other_than=contact["id"]) >= MAX_OPEN_PER_PERSON:
        await db.discord_tickets.update_one({"id": ticket["id"], "state": "opening"}, {"$set": {"state": "failed", "reason": "too_many"}})
        return {"ok": False, "reason": "too_many", "ticket": {**ticket, "state": "failed", "reason": "too_many"}}
    created = await rooms.create_room(guild_id=ticket["guild_id"], parent_id=ticket["parent_id"], mode=ticket["mode"],
                                      name=room_name(ticket["id"]), discord_user_id=discord_user_id, role_id=ticket["role_id"])
    if not created.get("ok"):
        reason = created.get("reason") or "error"
        await db.discord_tickets.update_one({"id": ticket["id"]}, {"$set": {"state": "failed", "reason": reason}})
        return {"ok": False, "reason": reason, "ticket": {**ticket, "state": "failed", "reason": reason}}
    ticket.update(channel_id=created["channel_id"], state="open")
    await db.discord_tickets.update_one({"id": ticket["id"]}, {"$set": {"state": "open", "channel_id": created["channel_id"], "opened_at": now_utc().isoformat()}})
    await _post(ticket, opening_embed(contact, ticket["id"]), buttons=room_buttons(ticket["id"], "open"), mention_role=True)
    return {"ok": True, "ticket": ticket}


async def _active_count(db, user_id: str, *, other_than: str | None = None) -> int:
    """Offene (und gerade aufgehende) Räume der Person - ohne den zur Anfrage ``other_than``."""
    query: dict = {"user_id": user_id, "state": {"$in": list(ACTIVE_STATES)}}
    if other_than:
        query["contact_id"] = {"$ne": other_than}
    return await db.discord_tickets.count_documents(query)


async def open_for_contact(db, contact: dict) -> dict | None:
    """Nach einer neuen Anfrage aus dem Formular: nie ein Fehler nach außen - die Anfrage ist schon gespeichert."""
    if not contact.get("user_id"):
        return None
    try:
        result = await open_ticket(db, contact)
    except Exception:  # noqa: BLE001
        logger.warning("[tickets] Ticket zu %s nicht geöffnet", log_safe(contact.get("id")), exc_info=True)
        return None
    ticket = result.get("ticket")
    return public_ticket(ticket) if ticket and result.get("ok") else None


async def post_website_reply(db, contact: dict, reply: dict, author: str) -> bool:
    """Antwort aus dem Admin in den offenen Raum. False: kein offener Raum oder Discord nimmt nichts an - dann geht die Mail."""
    ticket = await db.discord_tickets.find_one({"contact_id": contact["id"], "state": "open"}, {"_id": 0})
    if not ticket or not ticket.get("channel_id"):
        return False
    sent = await _post(ticket, reply_embed(reply["text"], author, team=True))
    return bool(sent.get("ok"))


async def close_ticket(db, ticket: dict, author: str, *, contact_status: bool = True) -> dict:
    from services import discord_ticket_rooms as rooms

    now = now_utc()
    settings = await load_settings(db)
    delete_after = (now + timedelta(days=settings["delete_after_days"])).isoformat()
    # Bedingt: zwei Klicks auf „Schließen“ schicken den Verlauf nur einmal.
    changed = await db.discord_tickets.update_one({"id": ticket["id"], "state": "open"},
                                                  {"$set": {"state": "closed", "closed_at": now.isoformat(), "delete_after": delete_after}})
    if changed.modified_count != 1:
        return {"ok": False, "reason": "closed"}
    done = await db.discord_tickets.find_one({"id": ticket["id"]}, {"_id": 0})
    if contact_status:
        await db.contact_messages.update_one({"id": ticket["contact_id"], "status": {"$ne": "closed"}},
                                             {"$set": {"status": "closed", "status_changed_at": now.isoformat()}})
    contact = await db.contact_messages.find_one({"id": ticket["contact_id"]}, {"_id": 0}) or {}
    await _post(done, {"description": f"Geschlossen von {author}. Der Kanal wird am {delete_after[:10]} gelöscht.", "color": COLOR_CLOSED},
                buttons=room_buttons(done["id"], "closed"))
    await rooms.set_closed(done["channel_id"], True, name=room_name(done["id"], closed=True))
    if contact:
        from services.discord_runtime import bot

        try:
            dm = await bot.send_dm(done["discord_user_id"], transcript_embed(contact, done["id"]))
        except Exception:  # noqa: BLE001
            dm = {"ok": False}
        await db.discord_tickets.update_one({"id": done["id"]}, {"$set": {"transcript_dm": bool(dm.get("ok"))}})
    return {"ok": True, "ticket": done}


async def reopen_ticket(db, ticket: dict, author: str) -> dict:
    from services import discord_ticket_rooms as rooms

    changed = await db.discord_tickets.update_one({"id": ticket["id"], "state": "closed", "deleted_at": None, "channel_id": {"$ne": None}},
                                                  {"$set": {"state": "open", "closed_at": None, "delete_after": None}})
    if changed.modified_count != 1:
        current = await db.discord_tickets.find_one({"id": ticket["id"]}, {"_id": 0, "deleted_at": 1, "state": 1}) or {}
        return {"ok": False, "reason": "deleted" if current.get("deleted_at") or current.get("state") == "closed" else "already_open"}
    done = await db.discord_tickets.find_one({"id": ticket["id"]}, {"_id": 0})
    now = now_utc().isoformat()
    await db.contact_messages.update_one({"id": ticket["contact_id"]}, {"$set": {"status": "in_progress", "status_changed_at": now}})
    await rooms.set_closed(done["channel_id"], False, name=room_name(done["id"]))
    await _post(done, {"description": f"Wieder geöffnet von {author}.", "color": COLOR_OPEN}, buttons=room_buttons(done["id"], "open"))
    return {"ok": True, "ticket": done}


async def purge_due(db, now=None) -> int:
    """Der tägliche Lauf: geschlossene Räume nach der Frist löschen. Offline bleibt es für den nächsten Lauf."""
    from services import discord_ticket_rooms as rooms

    current = (now or now_utc()).isoformat()
    removed = 0
    for row in await db.discord_tickets.find({"state": "closed", "deleted_at": None, "delete_after": {"$lt": current}}, {"_id": 0}).to_list(500):
        result = await rooms.delete_room(row["channel_id"]) if row.get("channel_id") else {"ok": True}
        if result.get("ok"):
            await db.discord_tickets.update_one({"id": row["id"]}, {"$set": {"deleted_at": current}})
            removed += 1
    return removed


async def forget(db, contact_ids: list[str]) -> None:
    """Anfrage endgültig gelöscht (Inbox, Aufbewahrung, Konto): der Raum geht beim nächsten Lauf mit, die Kennungen sofort."""
    if not contact_ids:
        return
    now = now_utc().isoformat()
    await db.discord_tickets.update_many({"contact_id": {"$in": list(contact_ids)}, "deleted_at": None},
                                         {"$set": {"state": "closed", "delete_after": now, "user_id": None, "discord_user_id": None}})
    await db.discord_tickets.delete_many({"contact_id": {"$in": list(contact_ids)}, "$or": [{"channel_id": None}, {"deleted_at": {"$ne": None}}]})


# ---------------------------------------------------------------- Discord: Knöpfe, Formular, /ticket


async def is_team(db, ticket: dict, discord_user_id, role_ids: set[str]) -> bool:
    """Team: die Rolle des Themas - oder ein verknüpftes Konto mit Vereinsverwaltung."""
    if ticket.get("role_id") and str(ticket["role_id"]) in role_ids:
        return True
    user_id = await user_of_discord(db, discord_user_id)
    if not user_id:
        return False
    from services.member_announcements import club_area_user_ids

    return user_id in await club_area_user_ids(db)


async def _ticket_for_click(db, ticket_id: str, channel_id) -> tuple[dict | None, str | None]:
    ticket = await db.discord_tickets.find_one({"id": ticket_id}, {"_id": 0})
    if not ticket:
        return None, "unknown_ticket"
    if str(ticket.get("channel_id") or "") != str(channel_id or ""):
        return None, "wrong_room"
    return ticket, None


async def check_click(db, discord_user_id, role_ids: set[str], channel_id, button_id: str) -> dict:
    """Ein Klick: darf diese Person das hier? Ergebnis: ``{"ok", "action", "ticket", "team", "reason"}``."""
    match = CUSTOM_ID.match(button_id or "")
    if not match:
        return {"ok": False, "reason": "unknown_ticket"}
    action = match["action"]
    ticket, reason = await _ticket_for_click(db, match["id"], channel_id)
    if reason:
        return {"ok": False, "reason": reason}
    owner = str(ticket.get("discord_user_id") or "") == str(discord_user_id)
    team = await is_team(db, ticket, discord_user_id, role_ids)
    if action in ("claim", "reopen") and not team:
        return {"ok": False, "reason": "staff_only"}
    if action in ("reply", "close") and not (team or owner):
        return {"ok": False, "reason": "not_allowed"}
    if action in ("reply", "claim", "close") and ticket.get("state") != "open":
        return {"ok": False, "reason": "closed"}
    return {"ok": True, "action": action, "ticket": ticket, "team": team}


async def handle_click(db, discord_user_id, role_ids: set[str], channel_id, button_id: str, author: str) -> str:
    """Übernehmen, schließen, wieder öffnen. „Antworten“ öffnet das Formular - das macht die Verdrahtung."""
    check = await check_click(db, discord_user_id, role_ids, channel_id, button_id)
    if not check["ok"]:
        return TEXTS.get(check["reason"], TEXTS["unknown_ticket"])
    ticket = check["ticket"]
    if check["action"] == "claim":
        updates = {"claimed_by_discord": str(discord_user_id), "claimed_by_name": author}
        await db.discord_tickets.update_one({"id": ticket["id"]}, {"$set": updates})
        contact_updates: dict = {"status": "in_progress", "status_changed_at": now_utc().isoformat()}
        user_id = await user_of_discord(db, discord_user_id)
        from services.member_announcements import club_area_user_ids

        if user_id and user_id in await club_area_user_ids(db):
            contact_updates["assigned_to"] = user_id
        await db.contact_messages.update_one({"id": ticket["contact_id"]}, {"$set": contact_updates})
        await _post(ticket, {"description": f"{author} hat das Ticket übernommen.", "color": COLOR_OPEN})
        return "Übernommen."
    if check["action"] == "close":
        result = await close_ticket(db, ticket, author)
        return "Geschlossen." if result["ok"] else TEXTS.get(result["reason"], TEXTS["closed"])
    if check["action"] == "reopen":
        result = await reopen_ticket(db, ticket, author)
        return "Wieder geöffnet." if result["ok"] else TEXTS.get(result["reason"], TEXTS["already_open"])
    return TEXTS["unknown_ticket"]


async def handle_reply(db, discord_user_id, role_ids: set[str], channel_id, ticket_id: str, text: str, author: str) -> str:
    """Das Formular „Antworten“: die Rechte gelten beim Absenden noch einmal - zwischen Klick und Absenden kann viel passieren."""
    check = await check_click(db, discord_user_id, role_ids, channel_id, custom_id("reply", ticket_id))
    if not check["ok"]:
        return TEXTS.get(check["reason"], TEXTS["unknown_ticket"])
    text = plain(text)
    if len(text) < 2:
        return TEXTS["empty"]
    ticket, team = check["ticket"], check["team"]
    now = now_utc().isoformat()
    user_id = await user_of_discord(db, discord_user_id)
    reply = {"id": new_id(), "request_id": new_id().replace("-", ""), "text": text, "by": user_id or None, "author": _clip(author, 80),
             "team": team, "source": "discord", "at": now}
    status = {"status": "answered", "answered_at": now, "answered_by": user_id or None} if team else {"status": "in_progress"}
    await db.contact_messages.update_one({"id": ticket["contact_id"]}, {"$push": {"replies": reply}, "$set": {**status, "status_changed_at": now}})
    sent = await _post(ticket, reply_embed(text, author, team=team))
    return "Gesendet." if sent.get("ok") else "Gespeichert – im Discord gerade nicht sichtbar, die Website hat die Antwort."


async def topic_choices(db, guild_id, current: str = "") -> list[dict]:
    """Für ``/ticket``: die Themen, deren Ticket auf diesem Server landet."""
    settings = await load_settings(db)
    if not settings["enabled"]:
        return []
    needle = str(current or "").casefold()
    rows = [{"name": topic_label(topic), "value": topic} for topic, route in settings["routes"].items() if route["guild_id"] == str(guild_id or "")]
    return [row for row in rows if needle in row["name"].casefold()][:25]


async def open_from_discord(db, discord_user_id, guild_id, topic: str, subject: str, message: str) -> str:
    """``/ticket`` mit Formular: eine Anfrage wie aus dem Formular, dann der Raum. Nur verknüpft, nur Themen dieses Servers."""
    user_id = await user_of_discord(db, discord_user_id)
    if not user_id:
        return TEXTS["not_linked"]
    settings = await load_settings(db)
    route = route_for(settings, topic)
    if not settings["enabled"]:
        return TEXTS["tickets_off"]
    if not route or route["guild_id"] != str(guild_id or ""):
        return TEXTS["no_route"]
    subject, message = plain(subject, 200).replace("\n", " "), plain(message)
    if len(subject) < 2 or len(message) < 5:
        return "Betreff mindestens 2, Nachricht mindestens 5 Zeichen."
    # Vorab, damit keine Anfrage entsteht, die keinen Raum bekommt. Verbindlich prüft ``open_ticket``.
    if await _active_count(db, user_id) >= MAX_OPEN_PER_PERSON:
        return TEXTS["too_many"]
    user = await db.users.find_one({"id": user_id}, {"_id": 0, "display_name": 1, "username": 1, "email": 1}) or {}
    now = now_utc().isoformat()
    contact = {"id": new_id(), "name": user.get("display_name") or user.get("username") or "Discord", "email": str(user.get("email") or "").lower(),
               "topic": topic, "subject": subject, "message": message, "related_id": None, "status": "new", "user_id": user_id,
               "created_at": now, "status_changed_at": now, "answered_at": None, "answered_by": None, "internal_note": "", "assigned_to": None,
               "source": "discord"}
    await db.contact_messages.insert_one(dict(contact))
    # Je Person und Stunde - gezählt wird mit der eigenen, schon gespeicherten Anfrage. Gleichzeitige Anfragen über der
    # Grenze sehen alle den vollen Stand und fallen alle heraus; durch kommt nie mehr als erlaubt.
    since = (now_utc() - DISCORD_WINDOW).isoformat()
    recent = await db.contact_messages.count_documents({"user_id": user_id, "source": "discord", "created_at": {"$gte": since}})
    if recent > DISCORD_REQUESTS_PER_WINDOW:
        await db.contact_messages.delete_one({"id": contact["id"]})
        return TEXTS["too_fast"]
    from services.discord_announcements import notify_board

    await notify_board("contact.request", f"Thema: {topic_label(topic)} (Ticket aus dem Discord)")
    result = await open_ticket(db, contact)
    if result.get("ok"):
        return f"Dein Ticket ist offen: <#{result['ticket']['channel_id']}>"
    return f"Deine Anfrage ist gespeichert, der Ticket-Kanal ging nicht auf: {TEXTS.get(result.get('reason') or '', 'unbekannter Grund')} Das Team meldet sich."
