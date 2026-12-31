"""Server-Verzeichnis im Admin (#624): Liste, Haupt/Unter, Ein/Aus, Einladungslink, Notiz, Gesundheitsprüfung, Test."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Body, Depends, HTTPException

from auth import require_club_admin
from database import get_db
from services import discord_guild_store, discord_guilds
from services import discord_relay

router = APIRouter(prefix="/api/settings/discord/guilds", tags=["discord-guilds"])


@router.get("")
async def list_discord_guilds(me: dict = Depends(require_club_admin())):
    from services.discord_bot import bot, read_state

    db = get_db()
    state = await read_state(db)
    guilds = await discord_guilds.list_guilds(db)
    # Umgekehrte Sicht (#626): welche Spiele auf diesem Server zu Hause sind - eigene und geerbte.
    games = await discord_guild_store.games_by_guild(db)
    for row in guilds:
        row["games"] = games.get(row["guild_id"], [])
    return {"guilds": guilds, "connected": await discord_relay.ask(bot, "connected_guild_ids") is not None,
            "bot_invite_url": discord_guilds.bot_invite_url(state.get("application_id"))}


@router.patch("/{guild_id}")
async def update_discord_guild(guild_id: str, body: dict = Body(...), me: dict = Depends(require_club_admin())):
    from routes.settings_routes import _audit_settings_change

    db = get_db()
    try:
        row = await discord_guilds.update_guild(db, guild_id, body or {})
    except LookupError:
        raise HTTPException(404, "Diesen Server kennt die Website nicht.")
    except discord_guilds.GuildError as exc:
        raise HTTPException(400, str(exc))
    await _audit_settings_change(db, "settings.discord.guild.update", "discord", me["id"], [f"guilds.{guild_id}.{key}" for key in sorted(body or {})])
    if {"enabled", "role"} & set(body or {}):
        # Befehle je Server (#630): ein eingeschalteter Server hat sie sofort, ein ausgeschalteter verliert sie.
        from services.discord_bot import bot
        try:
            await bot.sync_commands()
        except Exception as exc:  # noqa: BLE001 - die Einstellung ist gespeichert; der nächste Start registriert nach
            logging.getLogger("tls.discord.guilds").warning("[discord-guilds] Befehle: %s", type(exc).__name__)
    return row


@router.get("/{guild_id}/channels")
async def discord_guild_channels(guild_id: str, me: dict = Depends(require_club_admin())):
    """Die Textkanäle dieses Servers für die Kanalwahl je Ziel (#625) - offline die zuletzt gesehene Liste."""
    from services.discord_bot import bot

    if not await get_db()[discord_guilds.COLLECTION].find_one({"guild_id": guild_id}, {"_id": 0, "guild_id": 1}):
        raise HTTPException(404, "Diesen Server kennt die Website nicht.")
    return await bot.list_channels(guild_id)


@router.post("/{guild_id}/invite")
async def create_discord_guild_invite(guild_id: str, me: dict = Depends(require_club_admin())):
    """Einladungslink vom Bot erzeugen lassen (unbegrenzt gültig) und am Server merken."""
    from discord_service import REASON_TEXTS
    from services.discord_bot import bot

    db = get_db()
    if not await db[discord_guilds.COLLECTION].find_one({"guild_id": guild_id}, {"_id": 0, "guild_id": 1}):
        raise HTTPException(404, "Diesen Server kennt die Website nicht.")
    result = await bot.create_invite(guild_id)
    if not result.get("ok"):
        reason = result.get("reason") or "error"
        texts = {"forbidden": "Der Bot darf auf diesem Server keine Einladung erstellen – Recht „Einladung erstellen“ geben.",
                 "unknown_guild": "Der Bot ist nicht auf diesem Server."}
        return {"ok": False, "reason": reason, "error": texts.get(reason) or REASON_TEXTS.get(reason) or result.get("error") or reason}
    await discord_guilds.update_guild(db, guild_id, {"invite_url": result["url"]})
    return {"ok": True, "url": result["url"]}


@router.post("/{guild_id}/health")
async def check_discord_guild(guild_id: str, me: dict = Depends(require_club_admin())):
    from services.discord_bot import bot

    try:
        return await discord_guilds.health(get_db(), guild_id, connected_ids=await discord_relay.ask(bot, "connected_guild_ids"))
    except LookupError:
        raise HTTPException(404, "Diesen Server kennt die Website nicht.")


@router.post("/{guild_id}/test")
async def test_discord_guild(guild_id: str, body: dict = Body(default={}), me: dict = Depends(require_club_admin())):
    """Testnachricht: am Hauptserver in den privaten Testkanal; am Unterserver in seinen Systemkanal - öffentlich, darum nur mit Bestätigung."""
    db = get_db()
    try:
        return await discord_guilds.send_test(db, guild_id, confirmed=bool((body or {}).get("confirm")))
    except LookupError:
        raise HTTPException(404, "Diesen Server kennt die Website nicht.")
    except discord_guilds.GuildError as exc:
        raise HTTPException(409, str(exc))


@router.post("/{guild_id}/embeds/{kind}/refresh")
async def refresh_discord_guild_embed(guild_id: str, kind: str, me: dict = Depends(require_club_admin())):
    """„Jetzt aktualisieren“ je Server (#628): die Einbettung dieses Unterservers sofort neu schreiben - die Bremse gilt trotzdem."""
    from services.discord_embeds import refresh

    try:
        return await refresh(get_db(), kind, force=True, guild_id=guild_id)
    except KeyError:
        raise HTTPException(404, "Diese Einbettung gibt es auf Unterservern nicht.")
    except LookupError:
        raise HTTPException(404, "Diesen Unterserver kennt die Website nicht.")


async def _greeting_row(guild_id: str) -> dict:
    row = await get_db()[discord_guilds.COLLECTION].find_one({"guild_id": guild_id}, {"_id": 0, "channel_list": 0})
    if not row:
        raise HTTPException(404, "Diesen Server kennt die Website nicht.")
    return row


def _greeting_kind(body: dict) -> str:
    from services import discord_greeting

    kind = (body or {}).get("kind") or "welcome"
    if kind not in ("welcome", "farewell"):
        raise HTTPException(400, "kind ist „welcome“ (Begrüßung) oder „farewell“ (Abschied).")
    return discord_greeting.WELCOME if kind == "welcome" else discord_greeting.FAREWELL


@router.post("/{guild_id}/greeting/preview")
async def discord_guild_greeting_preview(guild_id: str, body: dict = Body(default={}), me: dict = Depends(require_club_admin())):
    """Begrüßung oder Abschied (#2253) mit dem Text aus dem Formular - mit den Emojis dieses Servers, wie sie ankommt."""
    from services import discord_greeting
    from services.discord_emojis import resolve_message
    from services.discord_runtime import bot
    from services.discord_style import house_style

    kind = _greeting_kind(body)
    out = await discord_greeting.preview(get_db(), await _greeting_row(guild_id), kind, str((body or {}).get("text") or ""),
                                         linked=bool((body or {}).get("linked")))
    _, out["embed"] = resolve_message(None, out["embed"], await bot.server_emojis(guild_id))
    out["embed"] = await house_style(out["embed"])
    return out


@router.post("/{guild_id}/greeting/test")
async def discord_guild_greeting_test(guild_id: str, body: dict = Body(default={}), me: dict = Depends(require_club_admin())):
    """„An mich senden“ (#2253): die Karte als Direktnachricht an das eigene verknüpfte Konto."""
    from services import discord_greeting

    kind = _greeting_kind(body)
    return await discord_greeting.send_test(get_db(), me, await _greeting_row(guild_id), kind, str((body or {}).get("text") or ""))


@router.post("/{guild_id}/link-pin/preview")
async def discord_guild_link_pin_preview(guild_id: str, me: dict = Depends(require_club_admin())):
    """Der Hinweis „So verknüpfst du dein Konto“ (#2240), wie er im Kanal der Begrüßung ankommt."""
    from services import discord_link_pin
    from services.discord_style import house_style

    row = await _greeting_row(guild_id)
    out = await discord_link_pin.message(get_db(), str(row.get("name") or ""))
    out["embed"] = await house_style(out["embed"])
    return out


@router.post("/{guild_id}/link-pin")
async def discord_guild_link_pin(guild_id: str, body: dict = Body(default={}), me: dict = Depends(require_club_admin())):
    """Den Hinweis „So verknüpfst du dein Konto“ (#2240) im Kanal der Begrüßung senden und anpinnen - einmal je Server,
    ein zweites Mal nur mit ``again``."""
    from services import discord_link_pin
    from routes.settings_routes import _audit_settings_change

    db = get_db()
    result = await discord_link_pin.post(db, await _greeting_row(guild_id), again=bool((body or {}).get("again")), actor_id=me["id"])
    if result.get("ok"):
        await _audit_settings_change(db, "settings.discord.guild.link_pin", "discord", me["id"], [f"guilds.{guild_id}.link_pin"])
    return result
