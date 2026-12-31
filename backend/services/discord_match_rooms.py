"""Matchräume im Discord (#1672) - die dünne Schicht um discord.py: anlegen, archivieren, löschen.

Ein Matchraum ist ein privater **Textkanal** und ein privater **Sprachkanal** in einer Kategorie. ``@everyone`` sieht beide nicht;
die Spieler beider Teams (nur wer sein Discord-Konto verknüpft hat und auf dem Server ist) und die Rolle der Leitung sehen, schreiben
und sprechen. Der Bot braucht in der Kategorie „Kanäle verwalten“ und „Berechtigungen verwalten“.

**Archivieren:** Der Sprachkanal geht weg, der Textkanal bleibt lesbar, aber niemand außer der Leitung schreibt noch hinein, und er
heißt „archiv-…“. **Löschen** nimmt den Textkanal weg.

Jede Funktion liefert ``{"ok": True, ...}`` oder ``{"ok": False, "reason": ...}`` - ein Discord-Fehler wirft nie.
"""
from __future__ import annotations

import logging

from services.discord_ticket_rooms import _client, _failed, _member, _offline, _room
from services.log_safe import log_safe

logger = logging.getLogger("tls.discord.match_rooms")

# Discord nimmt höchstens 50 Kanäle je Kategorie - ein Matchraum braucht zwei.
CATEGORY_MAX = 50


def team_rights(discord) -> object:
    return discord.PermissionOverwrite(view_channel=True, read_message_history=True, send_messages=True, embed_links=True,
                                       attach_files=True, add_reactions=True, connect=True, speak=True, stream=True,
                                       use_voice_activation=True, create_public_threads=False, create_private_threads=False,
                                       mention_everyone=False)


def archived_rights(discord) -> object:
    return discord.PermissionOverwrite(view_channel=True, read_message_history=True, send_messages=False, add_reactions=False,
                                       send_messages_in_threads=False, create_public_threads=False, create_private_threads=False)


def room_overwrites(discord, guild, members, role) -> dict:
    """Wer den Raum sieht: niemand außer den Spielern, der Leitung und dem Bot."""
    overwrites = {guild.default_role: discord.PermissionOverwrite(view_channel=False, connect=False),
                  guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True, read_message_history=True,
                                                        manage_channels=True, connect=True)}
    if role is not None:
        overwrites[role] = team_rights(discord)
    for member in members:
        overwrites[member] = team_rights(discord)
    return overwrites


def _lead_role(guild, role_id: str, role_name: str):
    role = guild.get_role(int(role_id)) if str(role_id or "").isdigit() else None
    if role is None and role_name:
        role = next((row for row in guild.roles if row.name == role_name), None)
    if role is None or role.is_default():
        return None
    return role


async def create_room(*, guild_id: str, category_id: str, name: str, discord_user_ids: list[str], role_id: str = "",
                      role_name: str = "") -> dict:
    """Text- und Sprachkanal anlegen. Wer nicht auf dem Server ist, steht in ``missing`` - der Raum entsteht trotzdem."""
    client = _client()
    if client is None:
        return _offline()
    import discord

    guild = client.get_guild(int(guild_id)) if str(guild_id).isdigit() else None
    if guild is None:
        return {"ok": False, "reason": "unknown_guild"}
    category = guild.get_channel(int(category_id)) if str(category_id).isdigit() else None
    if not isinstance(category, discord.CategoryChannel):
        return {"ok": False, "reason": "unknown_category"}
    if len(category.channels) + 2 > CATEGORY_MAX:
        return {"ok": False, "reason": "category_full"}
    role = _lead_role(guild, role_id, role_name)
    if role is None:
        return {"ok": False, "reason": "unknown_role"}
    members, missing = [], []
    for discord_user_id in discord_user_ids:
        member = await _member(guild, discord_user_id)
        if member is None:
            missing.append(str(discord_user_id))
        elif member not in members:
            members.append(member)
    if not members:
        return {"ok": False, "reason": "not_in_guild", "missing": missing}
    overwrites = room_overwrites(discord, guild, members, role)
    text = None
    try:
        text = await guild.create_text_channel(name=name[:100], category=category, overwrites=overwrites, reason="Matchraum über die Website")
        voice = await guild.create_voice_channel(name=name[:100], category=category, overwrites=overwrites, reason="Matchraum über die Website")
    except Exception as exc:  # noqa: BLE001 - ein Discord-Fehler hält das Spiel nie auf
        logger.info("[match_rooms] Raum auf %s nicht angelegt: %s", log_safe(guild_id), type(exc).__name__)
        if text is not None:
            try:
                await text.delete(reason="Matchraum unvollständig")
            except Exception:  # noqa: BLE001
                pass
        return _failed(exc)
    return {"ok": True, "guild_id": str(guild.id), "text_channel_id": str(text.id), "voice_channel_id": str(voice.id),
            "role_id": str(role.id), "missing": missing}


async def add_members(*, text_channel_id: str, voice_channel_id: str, guild_id: str, discord_user_ids: list[str],
                      remove_ids: list[str] | None = None) -> dict:
    """Die Spieler abgleichen: Wer fehlt (Konto später verknüpft, neu im Team), bekommt die Rechte der Teams - in jedem Kanal einzeln,
    damit ein halb gescheiterter Lauf nachgeholt wird. Wer in ``remove_ids`` steht, verliert seine Rechte.

    Die Rechte des Kanals liegen im Zwischenspeicher von discord.py: Ändert sich nichts, geht kein Aufruf an Discord."""
    client = _client()
    if client is None:
        return _offline()
    import discord

    guild = client.get_guild(int(guild_id)) if str(guild_id).isdigit() else None
    if guild is None:
        return {"ok": False, "reason": "unknown_guild"}
    channels = []
    for channel_id in (text_channel_id, voice_channel_id):
        if not channel_id:
            continue
        channel, error = await _room(client, channel_id)
        if channel is None:
            return error or {"ok": False, "reason": "unknown_channel"}
        channels.append(channel)
    added, removed = set(), set()
    gone = {str(uid) for uid in remove_ids or []} - {str(uid) for uid in discord_user_ids}
    try:
        for channel in channels:
            present = {str(getattr(target, "id", "")) for target in channel.overwrites}
            for discord_user_id in discord_user_ids:
                if str(discord_user_id) in present:
                    continue
                member = await _member(guild, discord_user_id)
                if member is None:
                    continue
                await channel.set_permissions(member, overwrite=team_rights(discord), reason="Matchraum: neu im Team oder verknüpft")
                added.add(str(discord_user_id))
            for target in [target for target in channel.overwrites if str(getattr(target, "id", "")) in gone]:
                await channel.set_permissions(target, overwrite=None, reason="Matchraum: nicht mehr im Spiel")
                removed.add(str(target.id))
    except Exception as exc:  # noqa: BLE001
        return _failed(exc)
    return {"ok": True, "added": len(added), "removed": len(removed)}


async def archive_room(*, text_channel_id: str, voice_channel_id: str, name: str, role_id: str = "") -> dict:
    """Nach dem Ergebnis: Sprachkanal weg, Textkanal nur noch lesbar (die Leitung schreibt weiter) und umbenannt."""
    client = _client()
    if client is None:
        return _offline()
    import discord

    if voice_channel_id:
        voice, error = await _room(client, voice_channel_id)
        if voice is not None:
            try:
                await voice.delete(reason="Matchraum archiviert")
            except discord.NotFound:
                pass
            except Exception as exc:  # noqa: BLE001
                return _failed(exc)
        elif error and error.get("reason") != "unknown_channel":
            return error
    text, error = await _room(client, text_channel_id)
    if text is None:
        return {"ok": True, "gone": True} if (error or {}).get("reason") == "unknown_channel" else error
    try:
        overwrites = dict(text.overwrites)
        for target in list(overwrites):
            if target == text.guild.default_role or target == text.guild.me or str(getattr(target, "id", "")) == str(role_id):
                continue
            overwrites[target] = archived_rights(discord)
        await text.edit(name=name[:100], overwrites=overwrites, reason="Matchraum archiviert")
    except Exception as exc:  # noqa: BLE001
        return _failed(exc)
    return {"ok": True}


async def delete_room(text_channel_id: str, voice_channel_id: str = "") -> dict:
    """Nach der Frist weg. Schon von Hand gelöscht zählt als erledigt."""
    client = _client()
    if client is None:
        return _offline()
    for channel_id in (voice_channel_id, text_channel_id):
        if not channel_id:
            continue
        room, error = await _room(client, channel_id)
        if room is None:
            if (error or {}).get("reason") == "unknown_channel":
                continue
            return error
        try:
            await room.delete(reason="Matchraum: Spiel vorbei, Frist abgelaufen")
        except Exception as exc:  # noqa: BLE001
            failed = _failed(exc)
            if failed.get("reason") != "unknown_channel":
                return failed
    return {"ok": True}
