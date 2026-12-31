"""Spiel-Ränge aus den Rangfragen (#2243): wählt ein Mitglied am Server einen höheren Rang, sagt der Bot das kurz.

Am Server wählen Mitglieder unter „Kanäle & Rollen“ je Spiel ihren Rang (Einzelwahl). Discord gibt dafür eine Rolle
nach dem Schema ``<Kürzel>_<Rang> Rang`` - etwa ``V_Radiant Rang`` oder ``CS2_Premier 30.000+ Rang``. Der Bot sieht
den Rollenwechsel (``on_member_update``) und meldet:

- **Wohin:** in den Community-Kanal des Servers, auf dem die Rolle kam (Hauptserver wie Unterserver). Je Server ein
  eigener Schalter ``game_rank_posts`` im Server-Verzeichnis, Vorgabe aus.
- **Was:** Vorlage ``game_rank`` der Gestaltung (#866) mit ``{name}``, ``{spiel}``, ``{rang}`` und ``{rang_emoji}``.
  Niemand wird gepingt - der Name ist der Anzeigename am Server, als Text.
- **Emoji:** das Rang-Emoji des Servers (``V_Rank_Radiant``, ``al_rank_master`` …), per Name gesucht - Groß- und
  Kleinschreibung, ``_`` und ``-`` egal. Für die obersten zwei Ränge eines Spiels zuerst die Glanz-Fassung
  ``…_anim``, sonst die statische. Fehlt beides, steht die Meldung ohne Emoji da (#2239).
- **Nur nach oben:** ein tieferer Rang als der bisherige meldet nichts. Den bisherigen kennt der Bot aus demselben
  Rollenwechsel; kam die Abwahl als eigener Wechsel kurz davor, aus einem kurzen Gedächtnis (``RECENT``). Denselben
  Rang meldet der Bot für dieselbe Person höchstens einmal am Tag (``REPEAT``) - Hin- und Herklicken bleibt still.

Für die Meldung wird nichts gespeichert: das Gedächtnis lebt nur im Bot-Prozess und vergisst nach einem Neustart.
Fürs Profil auf der Website stehen die gewählten Ränge an der Discord-Verknüpfung (unten, ``LINK_FIELD``).
Call of Duty (``CoD_MP_*``, ``CoD_WZ_*``) folgt nach dem Umzug auf den CoD-Server.
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass

from services import discord_design, discord_emojis

logger = logging.getLogger(__name__)

KIND = "game_rank"
EVENT_KEY = "discord.game_rank"
TARGET = "community"
GUILD_FIELD = "game_rank_posts"
ANIM_SUFFIX = "anim"
TOP_ANIMATED = 2
RECENT = 600.0      # Sekunden: so lange zählt eine Abwahl als „bisheriger Rang“
REPEAT = 86400.0    # Sekunden: derselbe Rang derselben Person höchstens einmal am Tag

# Kürzel der Rolle → Spiel, Präfix der Emojis, Ränge von unten nach oben (Stand der Rangfragen vom 03.11.2026).
_RIOT = ("Iron", "Bronze", "Silver", "Gold", "Platinum", "Emerald", "Diamond", "Master", "Grandmaster", "Challenger")


@dataclass(frozen=True)
class Game:
    code: str
    name: str
    emoji_prefix: str
    ranks: tuple[str, ...]


GAMES = {game.code.casefold(): game for game in (
    Game("V", "Valorant", "V_Rank", ("Iron", "Bronze", "Silver", "Gold", "Platinum", "Diamond", "Ascendant", "Immortal", "Radiant")),
    Game("R6", "Rainbow Six", "R6_Rank", ("Copper", "Bronze", "Silver", "Gold", "Platinum", "Emerald", "Diamond", "Champion")),
    Game("LoL", "League of Legends", "LoL_Rank", _RIOT),
    Game("TFT", "Teamfight Tactics", "TFT_Rank", _RIOT),
    Game("CS2", "Counter-Strike 2", "CS2_Rank", ("Premier unter 5.000", "Premier 5.000+", "Premier 10.000+", "Premier 15.000+",
                                                 "Premier 20.000+", "Premier 25.000+", "Premier 30.000+")),
    Game("FN", "Fortnite", "FN_Rank", ("Bronze", "Silver", "Gold", "Platinum", "Diamond", "Elite", "Champion", "Unreal")),
    Game("AL", "Apex Legends", "al_rank", ("Bronze", "Silver", "Gold", "Platinum", "Diamond", "Master", "Apex Predator")),
    Game("RL", "Rocket League", "RL_Rank", ("Bronze", "Silver", "Gold", "Platinum", "Diamond", "Champion", "Grand Champion",
                                            "Supersonic Legend")),
)}
# Weitere Schreibweisen eines Rangs in Emoji-Namen.
ALIASES = {"apexpredator": ("predator",), "supersoniclegend": ("ssl",), "grandchampion": ("gc",)}
# Für CS2 heißen die Emojis womöglich nur nach der Zahl („CS2_Rank_30000“) - „Premier“ darf fehlen.
_DROP_WORDS = ("premier",)

ROLE_RE = re.compile(r"^\s*([A-Za-z0-9]{1,5})_(.+?)\s+Rang\s*$")


def norm(text: str | None) -> str:
    """„Grand-Champion“ → ``grandchampion``, „Premier 30.000+“ → ``premier30000`` - zum Vergleichen."""
    return re.sub(r"[^a-z0-9]+", "", discord_emojis.slug(text))


@dataclass(frozen=True)
class Pick:
    game: Game
    index: int

    @property
    def rank(self) -> str:
        return self.game.ranks[self.index]

    @property
    def top(self) -> bool:
        return self.index >= len(self.game.ranks) - TOP_ANIMATED


def parse_role(name: str | None) -> Pick | None:
    """Eine Rangrolle erkennen - alles andere (Spiel-, Vereins-, Löwenrang-Rollen) ist None."""
    match = ROLE_RE.match(str(name or ""))
    if not match:
        return None
    game = GAMES.get(match.group(1).casefold())
    if game is None:
        return None
    wanted = norm(match.group(2))
    for index, rank in enumerate(game.ranks):
        if norm(rank) == wanted:
            return Pick(game, index)
    return None


def picks(role_names) -> dict[str, Pick]:
    """Je Spiel der höchste Rang unter diesen Rollen."""
    out: dict[str, Pick] = {}
    for name in role_names or ():
        pick = parse_role(name)
        if pick and (pick.game.code not in out or pick.index > out[pick.game.code].index):
            out[pick.game.code] = pick
    return out


def emoji_name(pick: Pick, names) -> str:
    """Der Name des passenden Server-Emojis aus ``names`` - bei den obersten zwei Rängen zuerst die Glanz-Fassung."""
    prefix = norm(pick.game.emoji_prefix)
    rank = norm(pick.rank)
    wanted = {rank, *ALIASES.get(rank, ())}
    for word in _DROP_WORDS:
        wanted |= {value[len(word):] for value in list(wanted) if value.startswith(word) and len(value) > len(word)}
    static, animated = "", ""
    for name in names or ():
        key = norm(name)
        if not key.startswith(prefix):
            continue
        rest = key[len(prefix):]
        if rest in wanted:
            static = static or str(name)
        elif rest.endswith(ANIM_SUFFIX) and rest[:-len(ANIM_SUFFIX)] in wanted:
            animated = animated or str(name)
    return (animated or static) if pick.top else (static or animated)


class Memory:
    """Was der Bot sich kurz merkt: abgewählte Ränge (``RECENT``) und gemeldete Ränge (``REPEAT``)."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self._dropped: dict[tuple[str, str, str], tuple[float, int]] = {}
        self._said: dict[tuple[str, str, str, int], float] = {}

    def _tidy(self, now: float) -> None:
        self._dropped = {key: value for key, value in self._dropped.items() if now - value[0] < RECENT}
        self._said = {key: value for key, value in self._said.items() if now - value < REPEAT}

    def dropped(self, guild_id: str, member_id: str, game: str, index: int) -> None:
        self._dropped[(guild_id, member_id, game)] = (self.clock(), index)

    def previous(self, guild_id: str, member_id: str, game: str) -> int | None:
        now = self.clock()
        self._tidy(now)
        found = self._dropped.get((guild_id, member_id, game))
        return found[1] if found else None

    def said_recently(self, guild_id: str, member_id: str, game: str, index: int) -> bool:
        self._tidy(self.clock())
        return (guild_id, member_id, game, index) in self._said

    def said(self, guild_id: str, member_id: str, game: str, index: int) -> None:
        self._said[(guild_id, member_id, game, index)] = self.clock()


memory = Memory()


def announcements(guild_id: str, member_id: str, before_roles, after_roles, mem: Memory | None = None) -> list[Pick]:
    """Welche neuen Ränge dieser Rollenwechsel meldet: neu dazu, höher als der bisherige, nicht eben erst gesagt."""
    mem = mem or memory
    before_names = {str(name) for name in before_roles or ()}
    after_names = {str(name) for name in after_roles or ()}
    removed = picks(before_names - after_names)
    for code, pick in removed.items():
        mem.dropped(guild_id, member_id, code, pick.index)
    held_before = picks(before_names)
    out = []
    for code, pick in picks(after_names - before_names).items():
        earlier = held_before.get(code)
        previous = earlier.index if earlier else mem.previous(guild_id, member_id, code)
        if previous is not None and pick.index <= previous:
            continue  # nach unten oder gleich: still
        if mem.said_recently(guild_id, member_id, code, pick.index):
            continue
        out.append(pick)
    return out


def values(pick: Pick, display_name: str, emoji_names) -> dict:
    name = emoji_name(pick, emoji_names)
    return {"name": " ".join(str(display_name or "").split()) or "Jemand", "spiel": pick.game.name, "rang": pick.rank,
            "rang_emoji": discord_emojis.token(name)}


async def posts_enabled(db, guild_id: str) -> bool:
    from services.discord_guild_store import COLLECTION

    row = await db[COLLECTION].find_one({"guild_id": str(guild_id)}, {"_id": 0, GUILD_FIELD: 1, "role": 1, "enabled": 1, "left_at": 1})
    return bool(row) and bool(row.get(GUILD_FIELD)) and not row.get("left_at") and (row.get("role") == "main" or bool(row.get("enabled")))


async def message(db, entry: dict) -> dict:
    return await discord_design.designed(db, KIND, entry)


async def handle(db, guild_id: str, member_id: str, display_name: str, before_roles, after_roles, emoji_names, *,
                 is_bot: bool = False, mem: Memory | None = None) -> list[dict]:
    """Ein Rollenwechsel am Server: je neuem, höherem Spiel-Rang eine Meldung - wenn der Server das will."""
    mem = mem or memory
    if is_bot:
        return []
    found = announcements(str(guild_id), str(member_id), before_roles, after_roles, mem)
    if not found or not await posts_enabled(db, guild_id):
        return []
    from discord_service import send_to

    results = []
    for pick in found:
        rendered = await message(db, values(pick, display_name, emoji_names))
        embed = rendered["embed"]
        try:
            result = await send_to(TARGET, embed.get("title") or "Spiel-Rang", embed.get("description") or "", event_key=EVENT_KEY,
                                   guild_id=str(guild_id), embed=embed, content=rendered.get("content"))
        except Exception:  # noqa: BLE001 - ein Discord-Fehler darf den Bot nicht aufhalten
            logger.warning("[discord] Spiel-Rang-Meldung fehlgeschlagen", exc_info=True)
            result = {"ok": False, "reason": "error"}
        if result.get("ok"):
            mem.said(str(guild_id), str(member_id), pick.game.code, pick.index)
        results.append({"game": pick.game.code, "rank": pick.rank, **result})
    return results


# --- Profil auf der Website (#2243 Teil 2) -------------------------------------------------------------------------
# Die gewählten Spiel-Ränge stehen an der Discord-Verknüpfung (``platform_links.game_ranks``, je Server eine Liste).
# Gleichgezogen im Rollenabgleich (``BotRunner.sync_roles``, alle zehn Minuten) und sofort beim Rollenwechsel - wie die
# Vereinsrollen nur für verknüpfte Konten. Trennt jemand die Verknüpfung, fällt der Eintrag samt Rängen weg.
# Das Emblem ist das Rang-Emoji des Servers (bei den obersten zwei Rängen das animierte GIF). Der Bot legt es einmal
# unter den öffentlichen Uploads ab (``discord-emoji-<id>.png|gif``) - Besucher des Profils laden so nichts bei Discord.
# Fehlt das Emoji oder klappt das Ablegen nicht, steht der Rang ohne Bild da.
LINK_FIELD = "game_ranks"
# Profil-Schalter „Spiel-Ränge im Profil zeigen“ (Entscheidung 07.12.2026: sichtbar und abschaltbar), Vorgabe an.
PRIVACY_FIELD = "privacy_game_ranks_public"
EMBLEM_URL = "/api/static/uploads/"
EMBLEM_PREFIX = "discord-emoji-"
EMBLEM_MAX_BYTES = 512 * 1024
_EMBLEM_MAGIC = {"png": b"\x89PNG\r\n\x1a\n", "gif": b"GIF8"}
_ORDER = list(GAMES)


def game_ranks_public(user: dict | None) -> bool:
    """Zeigt das Profil die Spiel-Ränge anderen? Nur ein ausdrückliches Aus versteckt sie."""
    return (user or {}).get(PRIVACY_FIELD) is not False


def emblem_file(emoji) -> str:
    """Dateiname des abgelegten Emoji-Bilds - GIF für animierte, sonst PNG."""
    emoji_id = str(getattr(emoji, "id", "") or "")
    if not emoji_id.isdigit():
        return ""
    return f"{EMBLEM_PREFIX}{emoji_id}.{'gif' if getattr(emoji, 'animated', False) else 'png'}"


def _is_emblem_url(url: str) -> bool:
    name = url.removeprefix(EMBLEM_URL)
    stem, _, ext = name.removeprefix(EMBLEM_PREFIX).partition(".")
    return url.startswith(EMBLEM_URL + EMBLEM_PREFIX) and stem.isdigit() and ext in _EMBLEM_MAGIC


async def store_emblem(emoji, directory=None) -> str:
    """Das Emoji-Bild einmal unter den öffentlichen Uploads ablegen; die Adresse kommt zurück, sonst ``""``.
    Liegt die Datei schon da, wird nichts geladen."""
    import asyncio

    from storage import PUBLIC_UPLOAD_DIR, ensure_directory

    name = emblem_file(emoji)
    if not name:
        return ""
    folder = directory or PUBLIC_UPLOAD_DIR
    path = folder / name
    if path.is_file():
        return EMBLEM_URL + name
    try:
        data = await emoji.read()
    except Exception as exc:  # noqa: BLE001 - ohne Bild steht der Rang ohne Emblem da
        logger.warning("[discord-bot] Rang-Emblem nicht geladen: %s", type(exc).__name__)
        return ""
    if not isinstance(data, (bytes, bytearray)) or len(data) > EMBLEM_MAX_BYTES or not bytes(data).startswith(_EMBLEM_MAGIC[name.rsplit(".", 1)[1]]):
        return ""

    def write() -> None:
        ensure_directory(folder)
        partial = folder / f".{name}.part"
        partial.write_bytes(bytes(data))
        partial.replace(path)

    try:
        await asyncio.to_thread(write)
    except OSError as exc:
        logger.warning("[discord-bot] Rang-Emblem nicht abgelegt: %s", type(exc).__name__)
        return ""
    return EMBLEM_URL + name


async def profile_entries(role_names, emojis, directory=None) -> list[dict]:
    """Die Spiel-Ränge einer Person auf einem Server - je Spiel der höchste, mit Emblem, wenn der Server das Emoji hat."""
    by_name: dict[str, object] = {}
    for emoji in emojis or ():
        name = getattr(emoji, "name", None)
        if name and getattr(emoji, "available", True):
            by_name.setdefault(str(name), emoji)
    out = []
    for code, pick in sorted(picks(role_names).items(), key=lambda item: _ORDER.index(item[0].casefold())):
        name = emoji_name(pick, list(by_name))
        out.append({"code": code, "game": pick.game.name, "rank": pick.rank, "index": pick.index, "top": pick.top,
                    "emblem_url": await store_emblem(by_name[name], directory) if name else ""})
    return out


def profile_ranks(link: dict | None) -> list[dict]:
    """Für das Profil: je Spiel der höchste Rang über alle Server, in fester Reihenfolge der Spiele."""
    best: dict[str, dict] = {}
    for entries in ((link or {}).get(LINK_FIELD) or {}).values():
        for entry in entries or ():
            code = str((entry or {}).get("code") or "")
            if code.casefold() not in GAMES:
                continue
            if code not in best or int(entry.get("index") or 0) > int(best[code].get("index") or 0):
                best[code] = entry
    out = []
    for code in sorted(best, key=lambda value: _ORDER.index(value.casefold())):
        entry = best[code]
        url = str(entry.get("emblem_url") or "")
        out.append({"code": code, "game": str(entry.get("game") or ""), "rank": str(entry.get("rank") or ""), "top": bool(entry.get("top")),
                    "emblem_url": url if _is_emblem_url(url) else ""})
    return out


async def tracked(db, guild_id: str, guild_ids, main_id: str = "") -> bool:
    """Gehört der Server zum Rollenabgleich (Hauptserver oder eingeschalteter Unterserver)? Nur dort merkt sich das Profil
    Ränge - sonst entfernt der nächste ``sync_profiles``-Lauf sie gleich wieder."""
    from services import discord_roles

    ids = [str(value) for value in guild_ids or []]
    if str(guild_id) not in ids:
        ids.append(str(guild_id))
    return any(target == str(guild_id) for target, _row in await discord_roles.targets(db, ids, str(main_id or "")))


async def remember_member(db, guild_id: str, discord_id: str, role_names, emojis, *, guild_ids=None, main_id: str = "") -> bool:
    """Nach einem Rollenwechsel: die Ränge dieses Servers an der Verknüpfung - ohne Verknüpfung und auf Servern
    außerhalb des Abgleichs passiert nichts."""
    if not await tracked(db, guild_id, guild_ids if guild_ids is not None else [guild_id], main_id):
        return False
    entries = await profile_entries(role_names, emojis)
    result = await db.platform_links.update_one({"platform": "discord", "external_id": str(discord_id)},
                                                {"$set": {f"{LINK_FIELD}.{guild_id}": entries}})
    return bool(getattr(result, "matched_count", 0))


async def sync_profiles(db, guilds, links: dict[str, str]) -> int:
    """Rollenabgleich: für jede verknüpfte Person die Ränge auf diesen Servern. Ist die Mitgliederliste eines Servers
    vollständig, zählt „nicht dort“ als „keine Ränge“; sonst bleibt der bisherige Stand dieses Servers. Server, die nicht
    mehr dabei sind, fallen weg. Geschrieben wird nur, was sich geändert hat - die Zahl der Änderungen kommt zurück."""
    if not links:
        return 0
    rows = await db.platform_links.find({"platform": "discord", "external_id": {"$in": list(links)}},
                                        {"_id": 0, "external_id": 1, LINK_FIELD: 1}).to_list(len(links) + 10)
    known = {str(row.get("external_id")): row.get(LINK_FIELD) or {} for row in rows}
    changed = 0
    for discord_id in links:
        before = known.get(discord_id, {})
        after: dict[str, list] = {}
        for guild in guilds:
            guild_id = str(guild.id)
            member = guild.get_member(int(discord_id)) if discord_id.isdigit() else None
            if member is not None:
                entries = await profile_entries([role.name for role in member.roles], getattr(guild, "emojis", None))
            elif getattr(guild, "chunked", False):
                entries = []
            else:
                entries = before.get(guild_id) or []
            if entries:
                after[guild_id] = entries
        if after != before:
            await db.platform_links.update_one({"platform": "discord", "external_id": discord_id}, {"$set": {LINK_FIELD: after}})
            changed += 1
    return changed
