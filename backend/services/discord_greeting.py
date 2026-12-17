"""Begrüßung je Server (#2253, MEE6 ablösen Teil 2): der Webseiten-Bot begrüßt neue Mitglieder statt MEE6.

**Wo:** je Server einstellbar (``greeting`` im Server-Verzeichnis, Hauptserver wie Unterserver): im gewählten Kanal,
als Direktnachricht oder beides. Optional eine Abschiedsmeldung im selben Kanal. Vorgabe: alles aus.

**Wie:** eine Karte im Vereinsstil aus den Vorlagen der Gestaltung (``welcome_card``, ``farewell_card``, #866):
Avatar, Name, „Mitglied Nr. …“ und der eigene Text des Servers mit ``{user}``, ``{name}``, ``{server}``, ``{anzahl}``
und ``{emoji:name}`` (#2239, aus den Emojis dieses Servers). Darunter immer „Kanäle & Rollen“; wer kein verknüpftes
Konto hat, bekommt „Konto verknüpfen“, wer eins hat, sieht Löwenrang und Vereinsrolle - im Kanal den Löwenrang nur,
wenn „Aufstiege im Discord melden“ im Profil an ist.

**Regeln:** niemand wird gepingt (``{user}`` steht nur in der Karte, und Discord pingt in Einbettungen nie). Bots werden
nicht begrüßt. Wer binnen zehn Minuten (``RECENT``) wieder beitritt, wird nicht noch einmal begrüßt; ebenso kommt
höchstens ein Abschied je zehn Minuten. Das Gedächtnis lebt nur im Bot-Prozess - gespeichert wird nichts.

Hat ein Server die Direktnachricht an, ersetzt sie dort die alte, serverlose Willkommens-DM (#574,
``discord_welcome``) - niemand bekommt zwei.
"""
from __future__ import annotations

import logging
import re
import time

from services import discord_design, discord_emojis

logger = logging.getLogger(__name__)

FIELD = "greeting"
WELCOME = "welcome_card"
FAREWELL = "farewell_card"
MAX_TEXT = 1000
RECENT = 600.0   # Sekunden: so lange gilt jemand als „eben begrüßt“ bzw. „eben verabschiedet“
DEFAULT_TEXT = "Schön, dass du da bist, {user}! 🦁 Schau dich um, stell dich vor und komm in die Community."
DEFAULT_FAREWELL = "{name} hat {server} verlassen. Bis bald!"
LINK_PATH = "/mein-bereich/profil?tab=socials"
SAMPLE_NAME = "Paula"
_LOCAL = re.compile(r"\{(user|name|server|anzahl)\}")
_MASS = re.compile(r"@(everyone|here)\b")


class GreetingError(ValueError):
    """Eine Einstellung, die so nicht geht - der Text geht an den Admin."""


# ------------------------------------------------------------------ Einstellungen je Server


def config(row: dict | None) -> dict:
    """Schalter, Kanal und Texte eines Servers - für Admin und Bot in derselben Form."""
    raw = (row or {}).get(FIELD) if isinstance((row or {}).get(FIELD), dict) else {}
    text = str(raw.get("text") or "").strip()
    farewell_text = str(raw.get("farewell_text") or "").strip()
    return {"channel": bool(raw.get("channel")), "dm": bool(raw.get("dm")), "farewell": bool(raw.get("farewell")),
            "channel_id": str(raw.get("channel_id") or "") or None,
            "text": text or DEFAULT_TEXT, "farewell_text": farewell_text or DEFAULT_FAREWELL,
            "custom_text": bool(text), "custom_farewell": bool(farewell_text),
            "default_text": DEFAULT_TEXT, "default_farewell": DEFAULT_FAREWELL, "max_length": MAX_TEXT}


def _active(row: dict | None) -> bool:
    return bool(row) and not row.get("left_at") and (row.get("role") == "main" or bool(row.get("enabled")))


def _checked_text(value, label: str) -> str:
    from services.discord_style import wording_problems

    text = str(value or "").strip()
    if len(text) > MAX_TEXT:
        raise GreetingError(f"{label}: höchstens {MAX_TEXT} Zeichen.")
    if _MASS.search(text):
        raise GreetingError(f"{label}: @everyone und @here gehen nicht – die Begrüßung pingt niemanden.")
    for name in discord_emojis.names_in(text):
        if not discord_emojis.valid_name(name):
            raise GreetingError(f"{label}: „{{emoji:{name}}}“ – ein Emoji-Name hat 2 bis 32 Zeichen, nur Buchstaben, Ziffern und _.")
    problems = wording_problems(discord_emojis.TOKEN_RE.sub("", text))
    if problems:
        raise GreetingError(f"{label}: {problems[0]}")
    return text


def checked_patch(row: dict, incoming) -> dict:
    """``{"channel": true, "dm": false, "farewell": false, "channel_id": "…", "text": "…", "farewell_text": "…"}``
    prüfen - zurück kommt das neue ``greeting`` des Servers. Ein leerer Text heißt: der Standard."""
    from discord_service import channel_id_valid

    allowed = {"channel", "dm", "farewell", "channel_id", "text", "farewell_text"}
    if not isinstance(incoming, dict) or set(incoming) - allowed:
        raise GreetingError("Die Begrüßung kommt als Kanal, Direktnachricht, Abschied und Texte.")
    stored = (row or {}).get(FIELD) if isinstance((row or {}).get(FIELD), dict) else {}
    out = {"channel": bool(stored.get("channel")), "dm": bool(stored.get("dm")), "farewell": bool(stored.get("farewell")),
           "channel_id": str(stored.get("channel_id") or "") or None,
           "text": str(stored.get("text") or ""), "farewell_text": str(stored.get("farewell_text") or "")}
    for key in ("channel", "dm", "farewell"):
        if key in incoming:
            out[key] = bool(incoming[key])
    if "channel_id" in incoming:
        channel_id = str(incoming.get("channel_id") or "").strip()
        if channel_id and not channel_id_valid(channel_id):
            raise GreetingError("Eine Kanal-ID ist eine Zahl mit 17 bis 20 Stellen "
                                "(Rechtsklick auf den Kanal → „Kanal-ID kopieren“).")
        out["channel_id"] = channel_id or None
    if "text" in incoming:
        out["text"] = _checked_text(incoming["text"], "Begrüßung")
    if "farewell_text" in incoming:
        out["farewell_text"] = _checked_text(incoming["farewell_text"], "Abschied")
    if (out["channel"] or out["farewell"]) and not out["channel_id"]:
        raise GreetingError("Für Begrüßung oder Abschied im Kanal erst einen Kanal wählen.")
    return out


# ------------------------------------------------------------------ Gedächtnis gegen doppelte Begrüßung


class Memory:
    """Wer eben begrüßt oder verabschiedet wurde - je Server und Person, nur im Bot-Prozess."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self._seen: dict[tuple[str, str, str], float] = {}

    def _tidy(self, now: float) -> None:
        for key in [key for key, at in self._seen.items() if now - at > RECENT]:
            self._seen.pop(key, None)

    def recent(self, what: str, guild_id: str, member_id: str) -> bool:
        self._tidy(self.clock())
        return (what, str(guild_id), str(member_id)) in self._seen

    def note(self, what: str, guild_id: str, member_id: str) -> None:
        self._seen[(what, str(guild_id), str(member_id))] = self.clock()


memory = Memory()


# ------------------------------------------------------------------ Karte


def count_text(value) -> str:
    """„1.234“ - Mitgliederzahl wie in Österreich geschrieben; ohne Zahl leer."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return ""
    return f"{number:,}".replace(",", ".") if number > 0 else ""


def roles_url(guild_id: str) -> str:
    """„Kanäle & Rollen“ des Servers (Discord-Onboarding)."""
    return f"https://discord.com/channels/{guild_id}/customize-community"


def _plain(value: str) -> str:
    """Ein Name aus Discord als Text: kein Markdown, kein Emoji-Platzhalter, keine Massen-Erwähnung."""
    text = " ".join(str(value or "").split())[:100]
    return discord_design.escape_markdown(discord_emojis.neutralize(text))


def own_text(text: str, *, user: str, name: str, server: str, count: str) -> str:
    """Der Text des Servers mit seinen Platzhaltern - ``{emoji:name}`` bleibt für den Versand an den Server stehen."""
    values = {"user": user, "name": f"**{_plain(name)}**", "server": _plain(server), "anzahl": count}
    return _LOCAL.sub(lambda match: values[match.group(1)], str(text or ""))


def hint(guild_id: str, linked: dict | None) -> str:
    """Der feste Hinweis unter der Begrüßung: Kanäle & Rollen, dann Konto verknüpfen oder Löwenrang und Vereinsrolle."""
    lines = [f"🎮 Wähle unter [Kanäle & Rollen]({roles_url(guild_id)}) deine Spiele und Rollen."]
    if linked:
        parts = []
        if linked.get("rank_name"):
            parts.append(f"Löwenrang {linked.get('rank_emoji') or ''} **{linked['rank_name']}**".replace("  ", " "))
        if linked.get("roles"):
            parts.append("Vereinsrolle " + ", ".join(f"**{role}**" for role in linked["roles"]))
        lines.append("🦁 Dein Konto ist verknüpft" + (": " + " · ".join(parts) if parts else "."))
    else:
        lines.append("🔗 Verknüpfe dein Discord-Konto auf der Website (Profil → Socials) – dann bekommst du deinen Löwenrang "
                     "und deine Vereinsrolle.")
    return "\n".join(lines)


def buttons(guild_id: str, linked: dict | None) -> list[dict]:
    out = [{"label": "Kanäle & Rollen", "url": roles_url(guild_id)}]
    out.append({"label": "Mein Profil", "url": "/mein-bereich/profil"} if linked else {"label": "Konto verknüpfen", "url": LINK_PATH})
    return out


async def linked_info(db, discord_user_id) -> dict | None:
    """Verknüpftes Konto: Name des Löwenrangs, sein Emoji und die Vereinsrollen - sonst None."""
    from services.discord_rank_ups import rank_ups_public
    from services.discord_registration import linked_user
    from services.discord_runtime import bot_settings, wanted_roles_by_user
    from services.levels import RANK_NAMES, rank_for_level

    user = await linked_user(db, discord_user_id)
    if not user or user.get("is_active") is False:
        return None
    level = (await discord_emojis.levels_of(db, [user["id"]])).get(user["id"])
    settings = await db.settings.find_one({"id": "discord"}, {"_id": 0, "bot_roles": 1}) or {}
    names = bot_settings(settings)["roles"]
    keys = (await wanted_roles_by_user(db, [user["id"]])).get(user["id"]) or set()
    return {"rank_name": RANK_NAMES[rank_for_level(level) - 1] if level else "", "rank_emoji": discord_emojis.rank_emoji(level),
            "roles": [names[key] for key in ("board", "tournament", "member") if key in keys and names.get(key)],
            "public": rank_ups_public(user)}


def in_public(linked: dict | None) -> dict | None:
    """Für den Kanal: wer „Aufstiege im Discord melden“ abgewählt hat, zeigt dort keinen Löwenrang - nur in der DM."""
    if not linked or linked.get("public"):
        return linked
    return {**linked, "rank_name": "", "rank_emoji": ""}


async def card(db, kind: str, *, guild_id: str, text: str, user: str, name: str, server: str, count, avatar: str = "",
               linked: dict | None = None) -> dict:
    """Embed und Knöpfe einer Begrüßung oder eines Abschieds - Vorschau, Test und Versand gehen alle hier durch."""
    from services.discord_links import resolve_buttons

    count_value = count_text(count)
    values = {"user": user, "name": name, "server": server, "anzahl": count_value, "avatar": avatar,
              "text": own_text(text, user=user, name=name, server=server, count=count_value)}
    if kind == WELCOME:
        values["hinweis"] = hint(guild_id, linked)
    rendered = await discord_design.designed(db, kind, values)
    return {"embed": rendered["embed"], "buttons": await resolve_buttons(buttons(guild_id, linked)) if kind == WELCOME else []}


# ------------------------------------------------------------------ Bot


async def guild_row(db, guild_id) -> dict | None:
    from services.discord_guild_store import COLLECTION

    return await db[COLLECTION].find_one({"guild_id": str(guild_id)}, {"_id": 0, "guild_id": 1, "role": 1, "enabled": 1, "left_at": 1, FIELD: 1})


def member_values(member) -> dict:
    """Was die Karte von einem Discord-Mitglied braucht - nur über ``getattr``, im Test nachbaubar."""
    guild = getattr(member, "guild", None)
    avatar = getattr(getattr(member, "display_avatar", None), "url", None) or ""
    return {"id": str(getattr(member, "id", "") or ""), "name": str(getattr(member, "display_name", None) or getattr(member, "name", None) or ""),
            "bot": bool(getattr(member, "bot", False)), "guild_id": str(getattr(guild, "id", "") or ""),
            "server": str(getattr(guild, "name", "") or ""), "count": getattr(guild, "member_count", None), "avatar": str(avatar)}


async def on_join(db, member: dict, *, send_embed, send_dm, mem: Memory | None = None) -> dict:
    """Beitritt: Begrüßung im Kanal und/oder als Direktnachricht, wie der Server es will.

    ``member`` aus ``member_values``; ``send_embed(channel_id, embed, buttons)`` und ``send_dm(user_id, embed, buttons, guild_id)``
    kommen vom Bot. Zurück: was gesendet wurde - ``dm_handled`` heißt, die alte Willkommens-DM bleibt aus."""
    mem = mem or memory
    out = {"channel": None, "dm": None, "dm_handled": False}
    if member.get("bot"):
        out["reason"] = "bot_account"
        return out
    row = await guild_row(db, member["guild_id"])
    if not _active(row):
        out["reason"] = "server_off"
        return out
    cfg = config(row)
    out["dm_handled"] = cfg["dm"]
    if not (cfg["channel"] and cfg["channel_id"]) and not cfg["dm"]:
        out["reason"] = "disabled"
        return out
    if mem.recent("join", member["guild_id"], member["id"]):
        out["reason"] = "recently_greeted"
        return out
    mem.note("join", member["guild_id"], member["id"])
    linked = await linked_info(db, member["id"])
    if cfg["channel"] and cfg["channel_id"]:
        rendered = await card(db, WELCOME, guild_id=member["guild_id"], text=cfg["text"], user=f"<@{member['id']}>", name=member["name"],
                              server=member["server"], count=member["count"], avatar=member["avatar"], linked=in_public(linked))
        out["channel"] = await _safe(send_embed(cfg["channel_id"], rendered["embed"], rendered["buttons"]))
    if cfg["dm"]:
        rendered = await card(db, WELCOME, guild_id=member["guild_id"], text=cfg["text"], user=f"**{_plain(member['name'])}**",
                              name=member["name"], server=member["server"], count=member["count"], avatar=member["avatar"], linked=linked)
        out["dm"] = await _safe(send_dm(member["id"], rendered["embed"], rendered["buttons"], member["guild_id"]))
    return out


async def on_leave(db, member: dict, *, send_embed, mem: Memory | None = None) -> dict:
    """Austritt: Abschied im Kanal der Begrüßung, wenn der Server das will - höchstens einer je zehn Minuten und Person."""
    mem = mem or memory
    if member.get("bot"):
        return {"ok": False, "reason": "bot_account"}
    row = await guild_row(db, member["guild_id"])
    cfg = config(row)
    if not _active(row) or not cfg["farewell"] or not cfg["channel_id"]:
        return {"ok": False, "reason": "disabled"}
    if mem.recent("leave", member["guild_id"], member["id"]):
        return {"ok": False, "reason": "recently_said"}
    mem.note("leave", member["guild_id"], member["id"])
    rendered = await card(db, FAREWELL, guild_id=member["guild_id"], text=cfg["farewell_text"], user=f"**{_plain(member['name'])}**",
                          name=member["name"], server=member["server"], count=member["count"], avatar=member["avatar"])
    return await _safe(send_embed(cfg["channel_id"], rendered["embed"], rendered["buttons"]))


async def _safe(awaitable) -> dict:
    try:
        result = await awaitable
    except Exception as exc:  # noqa: BLE001 - ein Beitritt darf nie an Discord scheitern
        logger.warning("[discord-greeting] Senden: %s", type(exc).__name__)
        return {"ok": False, "reason": "error"}
    return result if isinstance(result, dict) else {"ok": False, "reason": "error"}


# ------------------------------------------------------------------ Admin: Vorschau und „an mich senden“


async def preview(db, row: dict, kind: str, text: str | None, *, linked: bool = False) -> dict:
    """Die Karte mit Beispielwerten und dem Text aus dem Formular - mit oder ohne verknüpftes Konto."""
    cfg = config(row)
    own = str(text or "").strip()[:MAX_TEXT] or (cfg["text"] if kind == WELCOME else cfg["farewell_text"])
    sample = {"rank_name": "Goldmähne", "rank_emoji": discord_emojis.token("rang_06_goldmaehne"), "roles": ["Mitglied"]} if linked else None
    origin_avatar = (await discord_design.common_values(db))["logo"]
    return await card(db, kind, guild_id=row["guild_id"], text=own, user=f"@{SAMPLE_NAME}" if kind == WELCOME else f"**{SAMPLE_NAME}**",
                      name=SAMPLE_NAME, server=str(row.get("name") or ""), count=row.get("member_count") or 1234, avatar=origin_avatar, linked=sample)


async def send_test(db, admin: dict, row: dict, kind: str, text: str | None) -> dict:
    """„An mich senden“: die Karte als Direktnachricht an das eigene verknüpfte Konto, mit den eigenen Daten."""
    from discord_service import REASON_TEXTS
    from services.discord_dm_basics import discord_link_id
    from services.discord_runtime import bot

    discord_id = await discord_link_id(db, admin["id"])
    if not discord_id:
        return {"ok": False, "reason": "not_linked", "error": REASON_TEXTS["not_linked"]}
    cfg = config(row)
    own = str(text or "").strip()[:MAX_TEXT] or (cfg["text"] if kind == WELCOME else cfg["farewell_text"])
    name = str(admin.get("display_name") or admin.get("username") or "")
    rendered = await card(db, kind, guild_id=row["guild_id"], text=own, user=f"**{_plain(name)}**", name=name, server=str(row.get("name") or ""),
                          count=row.get("member_count"), linked=await linked_info(db, discord_id) if kind == WELCOME else None)
    result = await _safe(bot.send_dm(discord_id, rendered["embed"], buttons=rendered["buttons"], guild_id=row["guild_id"]))
    if not result.get("ok"):
        reason = "dm_forbidden" if result.get("reason") == "forbidden" else (result.get("reason") or "error")
        return {"ok": False, "reason": reason, "error": result.get("error") or REASON_TEXTS.get(reason) or reason}
    return {"ok": True}
