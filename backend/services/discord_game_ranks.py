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

Gespeichert wird nichts: das Gedächtnis lebt nur im Bot-Prozess und vergisst nach einem Neustart.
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
