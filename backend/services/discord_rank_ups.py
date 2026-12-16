"""Aufstiegs-Meldung (#2238): steigt jemand in einen neuen Löwenrang auf, sagt der Bot das im Discord.

Seit #2233 trägt jedes verknüpfte Mitglied seinen Löwenrang als Rolle - der Aufstieg selbst blieb still. Jetzt:

- **Ziel und Schalter:** Ereignis ``level.rank_up`` („Löwenrang: Aufstieg“, Vorgabe aus) ins Kanalziel „Aufstiege“
  (``rank_ups``); ohne eigenen Kanal geht es wie jedes öffentliche Ziel an „Community“. Ohne Spielbezug, also nur der
  Hauptserver.
- **Vorlage:** Art ``rank_up`` der Gestaltung (#866), ein Eintrag je Person mit ``{name}``, ``{rang_name}``,
  ``{rang_emoji}`` und ``{level}``. Das Rang-Emoji setzt der Bot je Server ein; fehlt es, steht der Name ohne Emoji
  da - nie Rohtext (#2239).
- **Sammeln:** der erste Aufstieg öffnet ein Fenster von zehn Minuten (``WINDOW``); was darin dazukommt, steht in
  derselben Meldung. Steigt eine Person darin zweimal auf, zählt der höhere Rang. Niemand wird gepingt - der Name steht
  als Text da, nicht als Erwähnung.
- **Sticker:** ist ein Rang ab 6 (Goldmähne) dabei, hängt der Bot den Server-Sticker „TLS Pokal“ an - per Name aus den
  Stickern des Zielservers. Fehlt er dort, geht die Meldung ohne Sticker.
- **Datenschutz:** genannt wird nur, wer ein öffentliches Profil hat (``listed_accounts_query``, wie die Ranglisten)
  und den Profil-Schalter „Aufstiege im Discord melden“ (``privacy_rank_ups_public``, Vorgabe an) nicht ausgeschaltet
  hat. Entschieden wird beim Senden - wer in den zehn Minuten abwählt, steht nicht drin.
- **Einmal je Rang:** je Person, Prestige-Stufe und Rang höchstens eine Meldung (``key``) - eine XP-Korrektur nach unten
  und wieder hinauf meldet denselben Rang nicht noch einmal. Eine stille Neuberechnung (#2340) meldet nichts.

Gemerkt wird in ``discord_rank_ups`` (Kennung der Person, Rang, Level, Zeitpunkte); bei der Kontolöschung fällt alles weg.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from models import now_utc
from services import discord_design, discord_emojis
from services.date_text import as_utc
from services.levels import RANK_NAMES, rank_for_level

logger = logging.getLogger(__name__)

EVENT_KEY = "level.rank_up"
TARGET = "rank_ups"
KIND = "rank_up"
COLLECTION = "discord_rank_ups"
WINDOW = timedelta(minutes=10)
STICKER_NAME = "TLS Pokal"
STICKER_FROM_RANK = 6
BATCH_LIMIT = 200
PRIVACY_FIELD = "privacy_rank_ups_public"


def key(user_id: str, prestige: int, rank: int) -> str:
    return f"{user_id}:{int(prestige or 0)}:{int(rank)}"


def rank_name(rank: int) -> str:
    return RANK_NAMES[max(1, min(int(rank), len(RANK_NAMES))) - 1]


def rank_ups_public(user: dict | None) -> bool:
    """Der Profil-Schalter „Aufstiege im Discord melden“ - fehlt er, ist er an."""
    return bool(user) and user.get(PRIVACY_FIELD) is not False


async def _event_on() -> bool:
    import discord_service

    return discord_service.event_enabled(await discord_service._get_discord_config(), EVENT_KEY)


async def remember(db, user_id: str, before: int, after: int, prestige: int, *, now: datetime | None = None) -> bool:
    """Einen Aufstieg vormerken, wenn er einen neuen Rang bringt und die Meldung eingeschaltet ist. True: vorgemerkt."""
    rank = rank_for_level(after)
    if rank <= rank_for_level(before) or not await _event_on():
        return False
    stamp = (now or now_utc()).isoformat()
    result = await db[COLLECTION].update_one(
        {"key": key(user_id, prestige, rank)},
        {"$setOnInsert": {"key": key(user_id, prestige, rank), "user_id": user_id, "prestige": int(prestige or 0), "rank": rank,
                          "level": int(after), "created_at": stamp, "sent_at": None}},
        upsert=True,
    )
    return bool(result.upserted_id)


def _highest(pending: list[dict]) -> dict[str, dict]:
    """Je Person der höchste Rang im Fenster."""
    out: dict[str, dict] = {}
    for row in pending:
        known = out.get(row["user_id"])
        if known is None or (row["rank"], row["level"]) > (known["rank"], known["level"]):
            out[row["user_id"]] = row
    return out


async def _named(db, user_ids: list[str]) -> dict[str, dict]:
    from services.achievement_visibility import listed_accounts_query

    query = {**listed_accounts_query(user_ids), PRIVACY_FIELD: {"$ne": False}}
    rows = await db.users.find(query, {"_id": 0, "id": 1, "username": 1, "display_name": 1}).to_list(len(user_ids) or 1)
    return {row["id"]: row for row in rows}


def row_values(user: dict, entry: dict) -> dict:
    return {"name": user.get("display_name") or user.get("username") or "Spieler", "rang_name": rank_name(entry["rank"]),
            "rang_emoji": discord_emojis.rank_emoji(entry["level"]), "level": str(entry["level"])}


async def message(db, rows: list[dict], *, now: datetime | None = None) -> dict:
    """Die Meldung im Aussehen der Gestaltung: ``content`` und ``embed`` wie gesendet."""
    values = await discord_design.common_values(db, now)
    return discord_design.render(KIND, await discord_design.template_for(db, KIND), values, rows, now=now)


def sticker_for(entries: list[dict]) -> str | None:
    return STICKER_NAME if any(int(entry["rank"]) >= STICKER_FROM_RANK for entry in entries) else None


async def flush_due(db, *, now: datetime | None = None) -> dict:
    """Ist der älteste vorgemerkte Aufstieg zehn Minuten alt, alle vorgemerkten in einer Meldung senden."""
    current = now or now_utc()
    pending = await db[COLLECTION].find({"sent_at": None}, {"_id": 0}).sort("created_at", 1).to_list(BATCH_LIMIT)
    if not pending:
        return {"pending": 0}
    oldest = as_utc(pending[0].get("created_at")) or current
    if current - oldest < WINDOW:
        return {"pending": len(pending), "waiting": True}
    highest = _highest(pending)
    users = await _named(db, list(highest))
    shown = sorted((entry for uid, entry in highest.items() if uid in users), key=lambda entry: (-entry["rank"], -entry["level"], entry["created_at"]))
    outcome = "nobody_named"
    if shown:
        rendered = await message(db, [row_values(users[entry["user_id"]], entry) for entry in shown], now=current)
        outcome = await _send(rendered, sticker_for(shown))
    await db[COLLECTION].update_many({"key": {"$in": [row["key"] for row in pending]}, "sent_at": None},
                                     {"$set": {"sent_at": current.isoformat(), "outcome": outcome}})
    return {"pending": len(pending), "named": len(shown), "outcome": outcome}


async def _send(rendered: dict, sticker: str | None) -> str:
    from discord_service import send_event

    embed = rendered["embed"]
    try:
        result = await send_event(EVENT_KEY, embed.get("title") or "Löwenrang", embed.get("description") or "", embed=embed, content=rendered.get("content"), sticker_names=[sticker] if sticker else None)
    except Exception:  # noqa: BLE001 - ein Discord-Fehler darf den Job nicht abbrechen
        logger.warning("[discord] Aufstiegs-Meldung fehlgeschlagen", exc_info=True)
        return "error"
    return "sent" if result.get("ok") else (result.get("reason") or "failed")

