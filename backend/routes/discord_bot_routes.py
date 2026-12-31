"""Discord-Bot im Admin (#302): Stand, Rollenabgleich jetzt, Neustart. Der Token selbst wird über
``PUT /api/settings/discord`` gepflegt und verlässt den Server nie."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from auth import require_area
from database import get_db
from services import discord_bot
from services import discord_relay

router = APIRouter(prefix="/api/settings/discord/bot", tags=["discord-bot"])


@router.get("/status")
async def bot_status(me: dict = Depends(require_area("club", "system"))):
    db = get_db()
    settings = await db.settings.find_one({"id": "discord"}, {"_id": 0}) or {}
    from services.discord_link_pin import link_stats

    # Verknüpfte Konten und „zuletzt verknüpft“ (#2240); den Bot-Stand liefert der Leader (#1803).
    return {**discord_bot.bot_settings(settings), **await discord_bot.read_state(db), **await discord_relay.ask(discord_bot.bot, "status"), **await link_stats(db)}


@router.post("/sync")
async def bot_sync_roles(me: dict = Depends(require_area("club", "system"))):
    """Rollen jetzt abgleichen statt in zehn Minuten."""
    return await discord_bot.bot.sync_roles()


@router.get("/widget")
async def bot_widget(me: dict = Depends(require_area("club", "system"))):
    """Server-Widget für die Website (#581): läuft es, und wenn nicht, warum - mit Klickweg."""
    from services import discord_widget
    return await discord_widget.admin_view(get_db())


@router.post("/widget/refresh")
async def bot_widget_refresh(me: dict = Depends(require_area("club", "system"))):
    """Nach dem Einschalten im Discord gleich prüfen statt eine Minute zu warten."""
    from services import discord_widget
    await discord_widget.refresh(get_db())
    return await discord_widget.admin_view(get_db())


@router.post("/restart")
async def bot_restart(me: dict = Depends(require_area("system"))):
    running = await discord_bot.bot.apply_settings()
    return {"ok": True, "running": running}
