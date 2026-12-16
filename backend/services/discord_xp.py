"""Discord-Aktivität gibt XP (#2237): Nachrichten und Minuten im Sprachkanal verknüpfter Konten zählen zum Löwenrang.

Vorgaben des Obmanns (07./08.12.2026): **1 XP je Nachricht, höchstens 20 am Tag**, mit **60 Sekunden Abstand** zwischen
gezählten Nachrichten; **1 XP je 5 Minuten im Sprachkanal, höchstens 24 am Tag**. Alles im Admin einstellbar (Discord →
Bot → „Aktivität gibt XP“) und in ``settings.discord.activity_xp`` gespeichert, dazu Kanäle oder Kategorien ohne
Wertung und Server ohne XP.

Gespeichert werden nur Zahlen, nie Inhalte: je Person und Wiener Tag in der vorhandenen Zeile ``discord_activity``
(``xp_messages``, ``xp_voice``, ``voice_minutes``, ``voice_steps``, ``xp_message_at``). Abstand und Deckel prüft eine
einzige bedingte Schreiboperation - zwei gleichzeitige Nachrichten zählen nie doppelt. Die XP selbst laufen über
``services/xp.grant`` wie jede andere Quelle (``discord_message``, ``discord_voice``) und stehen damit im Verlauf.

Sprachkanal: Der Planer fragt jede Minute den Voice-Zustand des Bots ab (den discord.py aus den Voice-State-Events
pflegt) und schreibt jeder verknüpften Person, die gerade in einem gewerteten Sprachkanal ist, eine Minute gut. So
zählt eine Sitzung auch über Mitternacht und einen Neustart des Bots hinweg richtig, und niemand braucht eine offene
„Sitzung“ in der Datenbank. Der AFK-Kanal eines Servers zählt nie.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from pymongo import ReturnDocument

from models import now_utc
from services.discord_runtime import club_day

logger = logging.getLogger("tls.discord.xp")

DEFAULTS = {
    "enabled": True,
    "message_xp": 1,
    "message_cap": 20,
    "message_gap_seconds": 60,
    "voice_xp": 1,
    "voice_minutes": 5,
    "voice_cap": 24,
    "excluded_channels": [],
    "disabled_guilds": [],
}
# Grenzen der Eingaben im Admin: (kleinster, größter Wert).
LIMITS = {
    "message_xp": (0, 50),
    "message_cap": (0, 1000),
    "message_gap_seconds": (0, 3600),
    "voice_xp": (0, 50),
    "voice_minutes": (1, 120),
    "voice_cap": (0, 1000),
}
CAP_NOTE = "Tagesdeckel erreicht"
MAX_IDS = 200


def _ids(values) -> list[str]:
    out: list[str] = []
    for value in values or []:
        text = str(value or "").strip()
        if text.isdigit() and text not in out:
            out.append(text)
    return out[:MAX_IDS]


def config(settings: dict | None) -> dict:
    """Die gültigen Vorgaben aus ``settings.discord`` - fehlende oder kaputte Werte fallen auf die Vorgabe zurück."""
    stored = (settings or {}).get("activity_xp") or {}
    out = dict(DEFAULTS)
    out["enabled"] = stored.get("enabled", DEFAULTS["enabled"]) is not False
    for key, (low, high) in LIMITS.items():
        try:
            out[key] = max(low, min(high, int(stored.get(key, DEFAULTS[key]))))
        except (TypeError, ValueError):
            out[key] = DEFAULTS[key]
    out["excluded_channels"] = _ids(stored.get("excluded_channels"))
    out["disabled_guilds"] = _ids(stored.get("disabled_guilds"))
    return out


def validate(body: dict) -> dict:
    """Eingabe aus dem Admin prüfen - wirft ValueError mit einem Satz für die Oberfläche."""
    out: dict = {}
    if "enabled" in body:
        out["enabled"] = bool(body["enabled"])
    for key, (low, high) in LIMITS.items():
        if key not in body:
            continue
        try:
            value = int(body[key])
        except (TypeError, ValueError):
            raise ValueError("Bitte nur ganze Zahlen eintragen.") from None
        if not low <= value <= high:
            raise ValueError(f"Erlaubt sind {low} bis {high}.")
        out[key] = value
    for key in ("excluded_channels", "disabled_guilds"):
        if key in body:
            raw = body[key] or []
            if not isinstance(raw, list) or any(not str(v or "").strip().isdigit() for v in raw):
                raise ValueError("Eine Discord-ID ist eine Zahl (Rechtsklick → „ID kopieren“, Entwicklermodus).")
            out[key] = _ids(raw)
    return out


def counts_here(cfg: dict, guild_id: str, channel_ids) -> bool:
    """Gibt es hier XP? Nur eingeschaltet, nicht auf einem Server ohne XP, nicht in einem Kanal oder einer Kategorie ohne Wertung."""
    if not cfg.get("enabled") or str(guild_id) in cfg.get("disabled_guilds", []):
        return False
    excluded = set(cfg.get("excluded_channels") or [])
    return not any(str(cid) in excluded for cid in channel_ids or [] if cid)


async def _day_row(db, user_id: str, day: str) -> None:
    await db.discord_activity.update_one(
        {"user_id": user_id, "day": day},
        {"$setOnInsert": {"count": 0, "created_at": now_utc().isoformat()}},
        upsert=True,
    )


async def credit_message(db, user_id: str, cfg: dict, *, now: datetime | None = None) -> dict | None:
    """Eine Nachricht: XP, wenn seit der letzten gezählten genug Zeit vergangen und der Tagesdeckel nicht voll ist."""
    amount, cap = int(cfg["message_xp"]), int(cfg["message_cap"])
    if not user_id or amount <= 0 or cap <= 0:
        return None
    now = now or now_utc()
    day = club_day(now)
    await _day_row(db, user_id, day)
    cutoff = (now - timedelta(seconds=int(cfg["message_gap_seconds"]))).isoformat()
    # Ohne Projektion: mongomock (Tests) gibt sonst None zurück, wenn das Feld eben erst entsteht.
    row = await db.discord_activity.find_one_and_update(
        {"user_id": user_id, "day": day,
         "$and": [
             {"$or": [{"xp_message_at": {"$exists": False}}, {"xp_message_at": {"$lte": cutoff}}]},
             {"$or": [{"xp_messages": {"$exists": False}}, {"xp_messages": {"$lte": cap - amount}}]},
         ]},
        {"$inc": {"xp_messages": amount}, "$set": {"xp_message_at": now.isoformat()}},
        return_document=ReturnDocument.AFTER,
    )
    if not row:
        return None
    given = int(row.get("xp_messages") or 0)
    from services import xp
    return await xp.grant(user_id, "discord_message", f"{day}:{now.isoformat()}", amount=amount, note=CAP_NOTE if given >= cap else None)


async def credit_voice_minute(db, user_id: str, cfg: dict, *, now: datetime | None = None) -> dict | None:
    """Eine Minute im Sprachkanal. Alle ``voice_minutes`` Minuten gibt es ``voice_xp`` XP, bis der Tagesdeckel voll ist."""
    amount, cap, per = int(cfg["voice_xp"]), int(cfg["voice_cap"]), max(1, int(cfg["voice_minutes"]))
    if not user_id:
        return None
    now = now or now_utc()
    day = club_day(now)
    await _day_row(db, user_id, day)
    row = await db.discord_activity.find_one_and_update(
        {"user_id": user_id, "day": day}, {"$inc": {"voice_minutes": 1}},
        return_document=ReturnDocument.AFTER,
    )
    steps = int((row or {}).get("voice_minutes") or 0) // per
    if amount <= 0 or cap <= 0 or steps <= 0:
        return None
    # Je volle Spanne genau eine Gutschrift: der Schritt zählt nur hoch, wenn er noch fehlt und der Deckel Platz hat.
    claimed = await db.discord_activity.find_one_and_update(
        {"user_id": user_id, "day": day,
         "$and": [
             {"$or": [{"voice_steps": {"$exists": False}}, {"voice_steps": {"$lt": steps}}]},
             {"$or": [{"xp_voice": {"$exists": False}}, {"xp_voice": {"$lte": cap - amount}}]},
         ]},
        {"$inc": {"voice_steps": 1, "xp_voice": amount}},
        return_document=ReturnDocument.AFTER,
    )
    if not claimed:
        return None
    given = int(claimed.get("xp_voice") or 0)
    from services import xp
    return await xp.grant(user_id, "discord_voice", f"{day}:{int(claimed.get('voice_steps') or 0)}", amount=amount,
                          note=CAP_NOTE if given >= cap else None)


def voice_listeners(guilds, cfg: dict, usable_guilds: set[str]) -> set[str]:
    """Die Discord-IDs, denen jetzt eine Minute zählt - aus dem Voice-Zustand des Bots, ohne Bots und ohne AFK-Kanal."""
    found: set[str] = set()
    for guild in guilds or []:
        guild_id = str(getattr(guild, "id", ""))
        if guild_id not in usable_guilds:
            continue
        afk = getattr(getattr(guild, "afk_channel", None), "id", None)
        channels = list(getattr(guild, "voice_channels", []) or []) + list(getattr(guild, "stage_channels", []) or [])
        for channel in channels:
            if afk is not None and getattr(channel, "id", None) == afk:
                continue
            if not counts_here(cfg, guild_id, [getattr(channel, "id", None), getattr(channel, "category_id", None)]):
                continue
            for member in getattr(channel, "members", []) or []:
                if not getattr(member, "bot", False):
                    found.add(str(member.id))
    return found


async def usable_guild_ids(db) -> set[str]:
    """Eingeschaltete Server, die der Bot nicht verlassen hat (#2338) - dieselben, auf denen Nachrichten zählen."""
    from services.discord_guild_store import COLLECTION
    return {row["guild_id"] async for row in db[COLLECTION].find({"enabled": True, "left_at": {"$in": [None, ""]}}, {"_id": 0, "guild_id": 1})}


async def voice_tick(db, client, *, now: datetime | None = None) -> int:
    """Eine Minute Sprachkanal für alle, die gerade drin sind. Gibt zurück, wie vielen Personen sie zählte."""
    if client is None:
        return 0
    settings = await db.settings.find_one({"id": "discord"}, {"_id": 0, "activity_xp": 1, "bot_count_messages": 1}) or {}
    cfg = config(settings)
    if not cfg["enabled"] or settings.get("bot_count_messages") is False:
        return 0
    listeners = voice_listeners(getattr(client, "guilds", []), cfg, await usable_guild_ids(db))
    if not listeners:
        return 0
    from services.discord_runtime import linked_discord_ids
    links = await linked_discord_ids(db)
    users = {links[d] for d in listeners if d in links}
    for user_id in users:
        try:
            await credit_voice_minute(db, user_id, cfg, now=now)
        except Exception as exc:  # noqa: BLE001 - eine Person hält die anderen nicht auf
            logger.warning("[discord-xp] Sprachkanal: type=%s", type(exc).__name__)
    return len(users)
