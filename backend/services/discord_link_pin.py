"""Angepinnter Hinweis „So verknüpfst du dein Konto“ (#2240): einmal je Server, aus dem Admin ausgelöst.

**Wo:** im Kanal der Begrüßung dieses Servers (``greeting.channel_id``, Verbindungen → Discord → Server) - dort, wo neue
Mitglieder zuerst hinschauen. Ohne gewählten Kanal geht nichts hinaus.

**Wie:** Vorlage ``link_hint`` der Gestaltung (#866) mit dem Knopf „Konto verknüpfen“ zu Profil → Socials. Der Bot pinnt die
Nachricht an; klappt das Anpinnen nicht (Recht fehlt, 50 Pins voll), bleibt sie trotzdem stehen und der Admin sieht es.

**Einmal je Server:** gemerkt wird ``link_pin`` am Server (Kanal, Nachricht, Zeitpunkt). Ein zweites Mal geht nur mit
„erneut senden“ - etwa wenn jemand die Nachricht im Discord gelöscht hat. Der alte Pin wird dabei gelöst.
"""
from __future__ import annotations

import logging

from models import now_utc
from services import discord_design

logger = logging.getLogger(__name__)

FIELD = "link_pin"
KIND = "link_hint"
LINK_PATH = "/mein-bereich/profil?tab=socials&link=discord"
BUTTON = {"label": "Konto verknüpfen", "url": LINK_PATH}


async def link_stats(db) -> dict:
    """Für den Bot-Kasten im Admin: wie viele Konten Discord verknüpft haben und wann das jüngste dazukam - nur Zahl und
    Zeitpunkt, nie wer."""
    from services.discord_runtime import linked_discord_ids

    links = await linked_discord_ids(db)
    newest = await db.platform_links.find_one({"platform": "discord", "linked_at": {"$exists": True}}, {"_id": 0, "linked_at": 1},
                                              sort=[("linked_at", -1)])
    last = (newest or {}).get("linked_at")
    return {"linked_count": len(links), "last_linked_at": last.isoformat() if hasattr(last, "isoformat") else last}


def state(row: dict | None) -> dict | None:
    """Was der Admin über den Hinweis dieses Servers sieht - oder None, solange keiner gesendet ist."""
    raw = (row or {}).get(FIELD)
    if not isinstance(raw, dict) or not raw.get("message_id"):
        return None
    return {"channel_id": raw.get("channel_id"), "message_id": raw.get("message_id"), "posted_at": raw.get("posted_at"),
            "pinned": bool(raw.get("pinned"))}


async def message(db, server: str) -> dict:
    """Embed und Knopf - Vorschau und Versand gehen beide hier durch."""
    from services.discord_links import resolve_buttons

    rendered = await discord_design.designed(db, KIND, {"server": server})
    return {"embed": rendered["embed"], "buttons": await resolve_buttons([BUTTON])}


async def post(db, row: dict, *, again: bool = False, actor_id: str | None = None) -> dict:
    """Den Hinweis im Begrüßungskanal senden und anpinnen. Gibt ``ok``/``reason``/``error`` zurück, nie eine Ausnahme."""
    from discord_service import REASON_TEXTS
    from services.discord_greeting import config
    from services.discord_guild_store import COLLECTION
    from services.discord_runtime import bot

    if row.get("left_at"):
        return {"ok": False, "reason": "guild_left", "error": REASON_TEXTS["guild_left"]}
    if row.get("role") != "main" and not row.get("enabled"):
        return {"ok": False, "reason": "guild_disabled", "error": REASON_TEXTS["guild_disabled"]}
    done = state(row)
    if done and not again:
        return {"ok": False, "reason": "already", "error": "Der Hinweis hängt auf diesem Server schon – „Erneut senden“, falls er im Discord fehlt.",
                **done}
    channel_id = config(row)["channel_id"]
    if not channel_id:
        return {"ok": False, "reason": "channel_missing", "error": "Erst unter „Begrüßung“ einen Kanal wählen – dorthin kommt der Hinweis."}
    rendered = await message(db, str(row.get("name") or ""))
    try:
        sent = await bot.send_embed(channel_id, rendered["embed"], rendered["buttons"])
    except Exception as exc:  # noqa: BLE001 - ein Discord-Fehler wird zur Meldung für den Admin
        logger.warning("[discord-link-pin] Senden: %s", type(exc).__name__)
        sent = {"ok": False, "reason": "error", "error": type(exc).__name__}
    if not sent.get("ok"):
        reason = sent.get("reason") or "error"
        return {"ok": False, "reason": reason, "error": sent.get("error") or REASON_TEXTS.get(reason) or reason}
    message_id = str(sent.get("message_id") or "")
    try:
        pinned = bool((await bot.pin_message(channel_id, message_id)).get("ok"))
    except Exception as exc:  # noqa: BLE001 - die Nachricht steht, nur das Anpinnen fehlt
        logger.warning("[discord-link-pin] Anpinnen: %s", type(exc).__name__)
        pinned = False
    if done and done.get("pinned") and done.get("message_id") != message_id:
        # Erneut gesendet: den alten Pin lösen, damit der Hinweis nicht zweimal angepinnt hängt. Die alte Nachricht bleibt.
        try:
            await bot.unpin_message(str(done.get("channel_id") or channel_id), str(done["message_id"]))
        except Exception as exc:  # noqa: BLE001 - der neue Hinweis steht, nur der alte Pin bleibt
            logger.warning("[discord-link-pin] Alten Pin lösen: %s", type(exc).__name__)
    stored = {"channel_id": channel_id, "message_id": message_id, "posted_at": now_utc().isoformat(), "pinned": pinned, "by": actor_id}
    await db[COLLECTION].update_one({"guild_id": row["guild_id"]}, {"$set": {FIELD: stored}})
    return {"ok": True, **(state({FIELD: stored}) or {})}
