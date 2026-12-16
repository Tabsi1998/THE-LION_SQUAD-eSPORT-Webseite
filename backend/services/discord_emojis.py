"""Server-Emojis per Name (#2239): ``{emoji:name}`` in Vorlagen und Meldungen, aufgelöst je Zielserver.

Discord-Emojis haben je Server eine eigene ID (``<:turnier:1234…>``). Vorlagen schreiben deshalb nur den Namen:
``{emoji:turnier}``. Beim Rendern (``discord_design.render``) bleibt der Platzhalter stehen; erst beim Senden setzt
der Bot ihn mit der Emoji-Liste des Zielservers ein (``resolve_message``) - dieselbe Stelle, an der auch der
Vereinsstil dazukommt (#2785). Fehlt das Emoji auf dem Server, fällt die Stelle samt einem Leerzeichen weg: nie
``<:name:0>``, nie Rohtext.

- ``{rang_emoji}``: das Emoji des Löwenrangs der genannten Person (``rang_01_jungtier`` … ``rang_12_loewenkoenig``,
  #2233) - nur, wenn die Person ihr Profil zeigt.
- ``{spiel_emoji}``: das Emoji des Spiels (``discord_emoji_name`` am Spiel, sonst ``game_<kurzname>``) - wie
  ``discord_role_name`` bei den Spiel-Rollen.

Die Emoji-Liste je Server ist gecacht und wird alle zehn Minuten neu gelesen (``REFRESH_SECONDS``); die zuletzt
gelesene liegt auch am Server-Verzeichnis (``discord_guilds.emoji_list``), damit die Vorschau sie ohne Bot kennt.

Custom-Emojis zeigt Discord im Text über dem Kasten, im Titel, im Text und in den Feldern - nicht in Autorzeile und
Fußzeile. Dort fällt ein Platzhalter immer weg; die Prüfung der Vorlagen sagt das schon beim Speichern.
"""
from __future__ import annotations

import copy
import re
import time
import unicodedata

from services.levels import RANK_NAMES, rank_for_level

NAME_RE = re.compile(r"^[A-Za-z0-9_]{2,32}$")
TOKEN_RE = re.compile(r"\{emoji:([^{}\s]*)\}")
# Discords Schreibweise eines Server-Emojis - für die Vorschau im Browser.
DISCORD_EMOJI_RE = re.compile(r"<(a?):([A-Za-z0-9_]{2,32}):(\d{5,25})>")
REFRESH_SECONDS = 600
GAME_PREFIX = "game_"
RANK_PREFIX = "rang_"
# Stellen, an denen Discord keine Server-Emojis zeigt.
PLAIN_SLOTS = ("author.name", "footer.text")
_GONE = "\x00"
_GONE_RE = re.compile(r"\x00[ \t]?|[ \t]\x00|\x00")

_cache: dict[str, tuple[float, dict[str, str]]] = {}


def slug(text: str | None) -> str:
    """„Löwenkönig“ → ``loewenkoenig``, „Rocket League“ → ``rocket_league`` - so heißen die Emojis am Server."""
    value = str(text or "").strip().lower()
    for umlaut, plain in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        value = value.replace(umlaut, plain)
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "_", value).strip("_")


def valid_name(name: str | None) -> bool:
    return bool(NAME_RE.match(str(name or "")))


def token(name: str | None) -> str:
    """``{emoji:name}`` - oder nichts, wenn der Name kein gültiger Emoji-Name ist."""
    name = str(name or "").strip()
    return f"{{emoji:{name}}}" if valid_name(name) else ""


def rank_emoji_name(level) -> str:
    rank = rank_for_level(level)
    return f"{RANK_PREFIX}{rank:02d}_{slug(RANK_NAMES[rank - 1])}"


def rank_emoji(level) -> str:
    """``{rang_emoji}`` für ein Level - ohne Level (unbekannte Person) nichts."""
    return token(rank_emoji_name(level)) if level else ""


def game_emoji_name(game: dict | None) -> str:
    """Der Emoji-Name eines Spiels: im Spielformular eingetragen, sonst ``game_<kurzname>``."""
    game = game or {}
    own = str(game.get("discord_emoji_name") or "").strip()
    if own:
        return own[:32]
    base = slug(game.get("short_name") or game.get("display_name") or game.get("name"))
    return f"{GAME_PREFIX}{base}"[:32] if base else ""


def game_emoji(game: dict | None) -> str:
    return token(game_emoji_name(game)) if game else ""


def names_in(text: str | None) -> list[str]:
    return TOKEN_RE.findall(str(text or ""))


def neutralize(text: str) -> str:
    """Ein Wert aus der Website (Titel, Name) setzt kein Emoji ein: ``{emoji:`` darin bleibt Text."""
    return str(text).replace("{emoji:", "{​emoji:")


# ---------------------------------------------------------------- Auflösen

def resolve(text: str | None, emojis: dict[str, str] | None) -> str:
    """Platzhalter → ``<:name:id>`` aus ``emojis`` (Name → Discord-Schreibweise). Fehlt eins, fällt die Stelle samt
    einem Leerzeichen weg."""
    source = str(text or "")
    if "{emoji:" not in source:
        return source
    known = emojis or {}

    def replace(match):
        return known.get(match.group(1)) or _GONE
    out = TOKEN_RE.sub(replace, source)
    if _GONE not in out:
        return out
    return _GONE_RE.sub("", out).strip()


def resolve_message(content: str | None, embed: dict | None, emojis: dict[str, str] | None) -> tuple[str | None, dict | None]:
    """Text über dem Kasten und Embed mit den Emojis eines Servers - eine Kopie. Autorzeile und Fußzeile verlieren
    ihre Platzhalter (Discord zeigt dort keine Server-Emojis); was danach leer ist, fällt weg."""
    resolved_content = resolve(content, emojis) if content else content
    if content and not resolved_content:
        resolved_content = None
    if not isinstance(embed, dict):
        return resolved_content, embed
    out = copy.deepcopy(embed)
    for key in ("title", "description"):
        if isinstance(out.get(key), str):
            out[key] = resolve(out[key], emojis)
            if not out[key]:
                out.pop(key)
    for part in ("author", "footer"):
        block = out.get(part)
        key = "name" if part == "author" else "text"
        if isinstance(block, dict) and isinstance(block.get(key), str) and "{emoji:" in block[key]:
            block[key] = resolve(block[key], None)
            if not block[key]:
                out.pop(part)
    if isinstance(out.get("fields"), list):
        fields = []
        for field in out["fields"]:
            if not isinstance(field, dict):
                continue
            name = resolve(field.get("name"), emojis)
            value = resolve(field.get("value"), emojis)
            if name and value:
                fields.append({**field, "name": name, "value": value})
        if fields:
            out["fields"] = fields
        else:
            out.pop("fields")
    return resolved_content, out


# ---------------------------------------------------------------- Emoji-Liste je Server

def mapping(emojis) -> dict[str, str]:
    """Name → Discord-Schreibweise aus ``guild.emojis`` (discord.py) oder der gespeicherten Liste. Ein Emoji, das der
    Server gerade nicht nutzen darf (Boost-Stufe verloren), zählt nicht."""
    out: dict[str, str] = {}
    for emoji in emojis or []:
        if isinstance(emoji, dict):
            name, emoji_id, animated, available = emoji.get("name"), emoji.get("id"), emoji.get("animated"), emoji.get("available", True)
        else:
            name, emoji_id = getattr(emoji, "name", None), getattr(emoji, "id", None)
            animated, available = getattr(emoji, "animated", False), getattr(emoji, "available", True)
        if not available or not valid_name(name) or not str(emoji_id or "").isdigit() or str(emoji_id) == "0":
            continue
        out.setdefault(str(name), f"<{'a' if animated else ''}:{name}:{emoji_id}>")
    return out


def rows_of(found: dict[str, str]) -> list[dict]:
    """Die Liste zum Speichern am Server-Verzeichnis - ``mapping`` liest sie wieder."""
    return [{"name": text.split(":")[1], "id": text.rsplit(":", 1)[1].rstrip(">"), "animated": text.startswith("<a:")} for text in found.values()]


async def guild_emojis(guild, *, clock=time.monotonic, on_change=None) -> dict[str, str]:
    """Die Emojis eines Servers, höchstens zehn Minuten alt. ``on_change(guild_id, rows)``: die Liste hat sich
    geändert (zum Merken für die Vorschau)."""
    if guild is None or getattr(guild, "id", None) is None:
        return {}
    guild_id = str(guild.id)
    cached = _cache.get(guild_id)
    now = clock()
    if cached and now - cached[0] < REFRESH_SECONDS:
        return cached[1]
    found = mapping(list(getattr(guild, "emojis", None) or []))
    _cache[guild_id] = (now, found)
    if on_change is not None and (not cached or cached[1] != found):
        await on_change(guild_id, rows_of(found))
    return found


def guild_stickers(guild, names) -> list:
    """Server-Sticker per Name (#2238, etwa „TLS Pokal“) - Groß- und Kleinschreibung egal, höchstens drei (Discords
    Grenze je Nachricht). Was der Server nicht hat, fällt weg."""
    wanted = [str(name or "").strip().casefold() for name in (names or []) if str(name or "").strip()]
    found = {str(getattr(sticker, "name", "") or "").strip().casefold(): sticker for sticker in list(getattr(guild, "stickers", None) or [])}
    out = []
    for name in wanted:
        if name in found and found[name] not in out:
            out.append(found[name])
    return out[:3]


def forget(guild_id: str | None = None) -> None:
    """Den Cache leeren - für Tests und nach einem Wechsel des Servers."""
    if guild_id is None:
        _cache.clear()
    else:
        _cache.pop(str(guild_id), None)


async def levels_of(db, user_ids: list[str]) -> dict[str, int]:
    """Level je Person (``user_xp``) - für ``{rang_emoji}``."""
    ids = sorted({str(user_id) for user_id in user_ids if user_id})
    if not ids:
        return {}
    docs = await db.user_xp.find({"user_id": {"$in": ids}}, {"_id": 0, "user_id": 1, "level": 1}).to_list(len(ids))
    found = {doc["user_id"]: int(doc.get("level") or 1) for doc in docs}
    return {user_id: found.get(user_id, 1) for user_id in ids}  # ohne XP noch Rang 1
