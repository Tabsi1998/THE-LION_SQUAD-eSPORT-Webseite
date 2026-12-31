"""Löwenrang-Rolle gleich nachziehen (#2233): nach Rangwechsel, Prestige oder Trennen den Rollenabgleich anstoßen.

Eigenes Modul, damit ``discord_rank_roles`` (reine Logik, von der Laufzeit importiert) den Bot nicht holen muss -
sonst schlösse sich ein Import-Kreis.
"""
from __future__ import annotations

import asyncio

_pending: set = set()
REFRESH_DELAY = 5.0


def refresh_soon() -> None:
    """Nach Aufstieg, Prestige oder Trennen den Rollenabgleich anstoßen, ohne darauf zu warten. Mehrere Anstöße in
    ``REFRESH_DELAY`` Sekunden (eine Auswertung mit vielen Aufstiegen) werden ein Lauf. Ohne Bot (und ohne Leader, der ihn hat) nichts."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    from services import discord_relay
    from services.discord_runtime import bot

    # Ohne eigene Verbindung (Prozess, der nicht führt, #1803) läuft ``sync_roles`` über den Leader.
    if _pending or ((not bot.connected or bot._client is None) and not discord_relay.forwarding(bot)):
        return

    async def run():
        try:
            await asyncio.sleep(REFRESH_DELAY)
        finally:
            _pending.clear()
        await bot.sync_roles()

    task = loop.create_task(run())
    _pending.add(task)
    task.add_done_callback(lambda done: done.exception() if not done.cancelled() else None)
