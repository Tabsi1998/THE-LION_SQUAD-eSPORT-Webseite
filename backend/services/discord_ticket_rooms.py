"""Ticket-Räume im Discord (#2252) - die dünne Schicht um discord.py: anlegen, schließen, öffnen, löschen.

Ein Raum ist je Server entweder ein **privater Kanal** in einer Kategorie oder ein **privater Thread** in einem Textkanal.

- **Kanal:** ``@everyone`` sieht ihn nicht; die Person und die zuständige Rolle sehen ihn und lesen den Verlauf, schreiben
  aber nicht hinein - geantwortet wird über den Knopf „Antworten“ (Entscheidung Obmann, 07.12.2026: der Bot liest Tickets
  nicht mit). So steht jede Antwort auch in der Website. Der Bot braucht in der Kategorie „Kanäle verwalten“ und
  „Berechtigungen verwalten“.
- **Thread:** privat, nicht einladbar; der Bot fügt die Person hinzu, die erste Nachricht erwähnt die Rolle - das holt
  deren Mitglieder hinein (sie müssen den Textkanal sehen). In einem Thread lässt sich Schreiben nicht für eine Person
  sperren; was dort getippt wird, liest der Bot nicht und es fehlt in der Website.

Jede Funktion liefert ``{"ok": True, ...}`` oder ``{"ok": False, "reason": ...}`` - ein Discord-Fehler wirft nie.
"""
from __future__ import annotations

import logging

from services import discord_relay
from services.log_safe import log_safe

logger = logging.getLogger("tls.discord.tickets")

MODES = ("channel", "thread")


def _client():
    from services.discord_runtime import bot

    client = bot.live_client()
    return client


def _offline() -> dict:
    return {"ok": False, "reason": "bot_offline"}


async def _from_leader(name: str, *args, **kwargs):
    """Ohne Verbindung in einem Prozess, der nicht führt (#1803): der Leader legt den Raum an - ``services/discord_relay.py``."""
    from services.discord_runtime import bot

    if not discord_relay.forwarding(bot):
        return discord_relay.NO_ANSWER
    return await discord_relay.call(f"ticket_rooms.{name}", args, kwargs)


def _failed(exc: BaseException) -> dict:
    import discord

    if isinstance(exc, discord.Forbidden):
        return {"ok": False, "reason": "forbidden"}
    if isinstance(exc, discord.NotFound):
        return {"ok": False, "reason": "unknown_channel"}
    if isinstance(exc, discord.HTTPException):
        return {"ok": False, "reason": "http", "error": f"Discord {exc.status}"}
    return {"ok": False, "reason": "error", "error": type(exc).__name__}


def room_overwrites(discord, guild, member, role) -> dict:
    """Wer den Kanal sieht: niemand außer der Person, der Rolle und dem Bot. Geschrieben wird nur über den Knopf."""
    hidden = discord.PermissionOverwrite(view_channel=False)
    reader = discord.PermissionOverwrite(view_channel=True, read_message_history=True, send_messages=False,
                                         send_messages_in_threads=False, create_public_threads=False, create_private_threads=False,
                                         add_reactions=False)
    overwrites = {guild.default_role: hidden,
                  guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True, read_message_history=True,
                                                        manage_channels=True)}
    if role is not None:
        overwrites[role] = reader
    if member is not None:
        # Nach dem Schließen bleibt der Verlauf für die Person lesbar, bis der Kanal nach der Frist gelöscht wird.
        overwrites[member] = reader
    return overwrites


async def _member(guild, discord_user_id: str):
    import discord

    if not str(discord_user_id or "").isdigit():
        return None
    member = guild.get_member(int(discord_user_id))
    if member is not None:
        return member
    try:
        return await guild.fetch_member(int(discord_user_id))
    except (discord.NotFound, discord.Forbidden):
        return None


async def create_room(*, guild_id: str, parent_id: str, mode: str, name: str, discord_user_id: str, role_id: str) -> dict:
    """Den privaten Raum anlegen. ``parent_id``: die Kategorie (Kanal) bzw. der Textkanal (Thread)."""
    client = _client()
    if client is None:
        answer = await _from_leader("create_room", guild_id=guild_id, parent_id=parent_id, mode=mode, name=name,
                                    discord_user_id=discord_user_id, role_id=role_id)
        return _offline() if answer is discord_relay.NO_ANSWER else answer
    import discord

    guild = client.get_guild(int(guild_id)) if str(guild_id).isdigit() else None
    if guild is None:
        return {"ok": False, "reason": "unknown_guild"}
    parent = guild.get_channel(int(parent_id)) if str(parent_id).isdigit() else None
    role = guild.get_role(int(role_id)) if str(role_id).isdigit() else None
    if role is None or role.is_default():
        return {"ok": False, "reason": "unknown_role"}
    member = await _member(guild, discord_user_id)
    if member is None:
        return {"ok": False, "reason": "not_in_guild"}
    try:
        if mode == "thread":
            if not isinstance(parent, discord.TextChannel):
                return {"ok": False, "reason": "unknown_channel"}
            thread = await parent.create_thread(name=name[:100], type=discord.ChannelType.private_thread, invitable=False,
                                                auto_archive_duration=10080)
            await thread.add_user(member)
            return {"ok": True, "channel_id": str(thread.id), "guild_id": str(guild.id)}
        if not isinstance(parent, discord.CategoryChannel):
            return {"ok": False, "reason": "unknown_category"}
        channel = await guild.create_text_channel(name=name[:100], category=parent, overwrites=room_overwrites(discord, guild, member, role),
                                                  reason="Ticket über die Website")
        return {"ok": True, "channel_id": str(channel.id), "guild_id": str(guild.id)}
    except Exception as exc:  # noqa: BLE001 - ein Discord-Fehler hält das Ticket nie auf, es bleibt in der Website
        logger.info("[tickets] Raum auf %s nicht angelegt: %s", log_safe(guild_id), type(exc).__name__)
        return _failed(exc)


async def _room(client, channel_id: str):
    import discord

    try:
        return client.get_channel(int(channel_id)) or await client.fetch_channel(int(channel_id)), None
    except (discord.NotFound, ValueError):
        return None, {"ok": False, "reason": "unknown_channel"}
    except Exception as exc:  # noqa: BLE001
        return None, _failed(exc)


async def set_closed(channel_id: str, closed: bool, *, name: str = "") -> dict:
    """Schließen: ein Thread wird gesperrt und archiviert, ein Kanal bekommt „geschlossen“ in den Namen. Öffnen: zurück."""
    client = _client()
    if client is None:
        answer = await _from_leader("set_closed", channel_id, closed, name=name)
        return _offline() if answer is discord_relay.NO_ANSWER else answer
    import discord

    room, error = await _room(client, channel_id)
    if error:
        return error
    try:
        if isinstance(room, discord.Thread):
            await room.edit(archived=closed, locked=closed)
        elif name:
            await room.edit(name=name[:100])
    except Exception as exc:  # noqa: BLE001
        return _failed(exc)
    return {"ok": True}


async def delete_room(channel_id: str) -> dict:
    """Nach der Frist weg - der Verlauf steht weiter in der Website, bis deren Aufbewahrung ihn löscht."""
    client = _client()
    if client is None:
        answer = await _from_leader("delete_room", channel_id)
        return _offline() if answer is discord_relay.NO_ANSWER else answer
    room, error = await _room(client, channel_id)
    if error:
        # Schon weg (von Hand gelöscht): erledigt.
        return {"ok": True, "gone": True} if error.get("reason") == "unknown_channel" else error
    try:
        await room.delete(reason="Ticket geschlossen, Frist abgelaufen")
    except Exception as exc:  # noqa: BLE001
        failed = _failed(exc)
        return {"ok": True, "gone": True} if failed.get("reason") == "unknown_channel" else failed
    return {"ok": True}


def member_role_ids(member) -> set[str]:
    """Die Rollen einer Person aus einer Interaktion - im Direktchat gibt es keine."""
    return {str(role.id) for role in getattr(member, "roles", None) or []}


async def guild_options_anywhere(guild_id: str) -> dict:
    """``guild_options`` für die Einstellungen - in einem Prozess ohne Verbindung beim Leader erfragt (#1803)."""
    if _client() is None:
        answer = await _from_leader("guild_options", guild_id)
        if answer is not discord_relay.NO_ANSWER:
            return answer
    return guild_options(guild_id)


def guild_options(guild_id: str) -> dict:
    """Für die Einstellungen: Kategorien, Textkanäle und Rollen eines Servers - live vom Bot."""
    client = _client()
    if client is None:
        return _offline()
    guild = client.get_guild(int(guild_id)) if str(guild_id).isdigit() else None
    if guild is None:
        return {"ok": False, "reason": "unknown_guild"}
    categories = [{"id": str(row.id), "name": row.name} for row in sorted(guild.categories, key=lambda row: row.position)]
    channels = [{"id": str(row.id), "name": row.name} for row in sorted(guild.text_channels, key=lambda row: row.position)]
    roles = [{"id": str(row.id), "name": row.name} for row in sorted(guild.roles, key=lambda row: -row.position)
             if not row.is_default() and not row.managed]
    return {"ok": True, "categories": categories, "channels": channels, "roles": roles}
