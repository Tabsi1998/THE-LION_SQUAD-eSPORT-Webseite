"""Laufzeit des Discord-Bots (#1420: aus discord_bot.py herausgelöst) - ohne Importe aus den Discord-Funktionen.

Hier stehen ``BotRunner`` und das eine ``bot``, die Einstellungen, der Zustand, die Text-Bausteine und die dünne
Schicht um discord.py (senden, bearbeiten, Threads, Termine, Rollen). Die Funktionen (Einbettungen, Server,
Termine, Statistik, ...) holen sich den Bot von hier. Welche Ereignisse und Befehle der Bot beim Verbinden bekommt,
hängt services/discord_bot.py an (``register_wiring``) - so zeigt kein Import zurück nach oben.

Die reine Logik (welche Rollen, welcher Text) steht ohne Discord-Bibliothek oben, damit sie sich ohne Netz testen
lässt; ``BotRunner`` ist die dünne Schicht um discord.py.
"""
from __future__ import annotations

from services.brand_colors import BRAND_INT
import asyncio
import logging
from datetime import datetime, timezone
from typing import Awaitable, Callable

from database import get_db
from models import now_utc
from services import wiring as _wiring_safety_net
from services.dolibarr_policy import CLUB_TZ
from services.log_safe import log_safe
from services.secret_store import decrypt_secret
from services.private_fields import private_projection
from services.date_text import as_utc
from services import discord_emojis
from services.discord_style import house_style

logger = logging.getLogger("tls.discord.bot")

ROLE_KEYS = ("member", "board", "tournament")
DEFAULT_ROLES = {"member": "Mitglied", "board": "Vorstand", "tournament": "Turnierleitung"}
SYNC_LIMIT = 500
# Turnier-Threads (#572): eine Woche - Discords längste Frist, bevor ein ruhiger Thread ins Archiv geht.
THREAD_ARCHIVE_MINUTES = 10080
# Link-Knöpfe (#573): höchstens fünf unter einer Nachricht (eine Discord-Zeile); sie führen zur Website, der Bot hört nichts zurück.
MAX_BUTTONS = 5
# Dateiname eines Bildes als Anhang einer Direktnachricht (#2743) - das Embed zeigt es über attachment://<Name>.
DM_IMAGE_NAME = "erfolg.png"


# ---------------------------------------------------------------- reine Logik

def bot_settings(settings: dict | None) -> dict:
    """Die Bot-Einstellungen mit Vorgaben - ohne den Token."""
    settings = settings or {}
    roles = {key: str((settings.get("bot_roles") or {}).get(key) or DEFAULT_ROLES[key]).strip() or DEFAULT_ROLES[key] for key in ROLE_KEYS}
    return {
        "enabled": bool(settings.get("bot_enabled")),
        "configured": bool(settings.get("bot_token")),
        "guild_id": str(settings.get("bot_guild_id") or "").strip(),
        "roles": roles,
        "count_messages": settings.get("bot_count_messages", True) is not False,
    }


def desired_roles(areas: set[str], is_member: bool) -> set[str]:
    """Welche der drei Rollen eine Person bekommt: Mitglied, Vorstand, Turnierleitung."""
    wanted = set()
    if is_member:
        wanted.add("member")
    if "club" in areas:
        wanted.add("board")
    if "tournaments" in areas:
        wanted.add("tournament")
    return wanted


def role_diff(current: set[str], wanted: set[str]) -> tuple[set[str], set[str]]:
    """Was der Bot hinzufügt und entfernt - nur innerhalb der drei verwalteten Rollen."""
    managed = set(ROLE_KEYS)
    return (wanted - current) & managed, (current - wanted) & managed


def clean_buttons(buttons: list[dict] | None) -> list[dict]:
    """Link-Knöpfe (#573) und Rückruf-Knöpfe mit Kennung (#885): nur mit Beschriftung, jede Adresse bzw. Kennung einmal,
    höchstens fünf."""
    out: list[dict] = []
    seen: set[str] = set()
    for button in buttons or []:
        label = str((button or {}).get("label") or "").strip()[:80]
        if not label:
            continue
        custom_id = str((button or {}).get("custom_id") or "").strip()
        if custom_id:
            if len(custom_id) > 100 or custom_id in seen:
                continue
            seen.add(custom_id)
            out.append({"label": label, "custom_id": custom_id, "style": str((button or {}).get("style") or "primary")})
        else:
            url = str((button or {}).get("url") or "").strip()
            if not url.startswith(("https://", "http://")) or len(url) > 512 or url in seen:
                continue
            seen.add(url)
            out.append({"label": label, "url": url})
        if len(out) >= MAX_BUTTONS:
            break
    return out


def link_view(buttons: list[dict] | None):
    """Die Knöpfe als discord.py-Ansicht - oder None. Link-Knöpfe brauchen keinen Rückruf; Knöpfe mit Kennung beantwortet
    der Bot über ``RegistrationButton`` (#885), auch nach einem Neustart."""
    rows = clean_buttons(buttons)
    if not rows:
        return None
    import discord

    view = discord.ui.View(timeout=None)
    for row in rows:
        if row.get("custom_id"):
            style = getattr(discord.ButtonStyle, row.get("style") or "primary", discord.ButtonStyle.primary)
            view.add_item(discord.ui.Button(label=row["label"], custom_id=row["custom_id"], style=style))
        else:
            view.add_item(discord.ui.Button(label=row["label"], url=row["url"], style=discord.ButtonStyle.link))
    return view


async def _remember_emojis(guild_id: str, rows: list[dict]) -> None:
    """Die zuletzt gelesene Emoji-Liste am Server-Verzeichnis (#2239) - die Vorschau kennt sie auch ohne Bot."""
    await get_db().discord_guilds.update_one({"guild_id": guild_id}, {"$set": {"emoji_list": rows, "emojis_at": now_utc().isoformat()}})


async def dressed(content: str | None, embed: dict | None, guild) -> tuple[str | None, dict | None]:
    """So verlässt jede Nachricht den Bot: Server-Emojis des Zielservers eingesetzt (#2239), dann der Vereinsstil (#2785)."""
    try:
        emojis = await discord_emojis.guild_emojis(guild, on_change=_remember_emojis)
    except Exception as exc:  # noqa: BLE001 - ohne Liste fallen die Platzhalter weg, gesendet wird trotzdem
        logger.info("[discord] Emoji-Liste nicht lesbar: %s", type(exc).__name__)
        emojis = {}
    content, embed = discord_emojis.resolve_message(content, embed, emojis)
    return content, await house_style(embed)


async def answer_kwargs(answer: dict, guild=None) -> dict:
    """Eine Antwort aus discord_commands (#573) als Discord-Nachricht: Text, Embed wie bei Meldungen, Link-Knöpfe -
    immer nur für die fragende Person; Server-Emojis aus ``guild`` (#2239)."""
    import discord

    from services.discord_links import build_embed, resolve_buttons

    kwargs: dict = {"ephemeral": True}
    raw = answer.get("embed")
    embed = await build_embed(raw["title"], raw.get("description") or "", color=raw.get("color") or BRAND_INT, url=raw.get("url"),
                              fields=raw.get("fields"), image_url=raw.get("image_url"), footer=raw.get("footer")) if raw else None
    content, embed = await dressed(str(answer["content"]) if answer.get("content") else None, embed, guild)
    if content:
        kwargs["content"] = content[:2000]
    if embed:
        kwargs["embed"] = discord.Embed.from_dict(embed)
    view = link_view(await resolve_buttons(answer.get("buttons")))
    if view is not None:
        kwargs["view"] = view
    return kwargs


def command_targets(rows: dict[str, dict], guild_ids: list[str], main_id: str = "") -> tuple[list[str], list[str]]:
    """Welche Server die Slash-Befehle bekommen (#630): der Hauptserver und jeder eingeschaltete Unterserver, auf dem der
    Bot ist - und welche sie nicht (mehr) haben sollen. Ohne Verzeichnis (allererster Start) nur der Hauptserver."""
    wanted: list[str] = []
    unwanted: list[str] = []
    for guild_id in guild_ids:
        row = rows.get(guild_id)
        if row is None:
            ok = not rows and (guild_id == main_id or (not main_id and guild_id == guild_ids[0]))
        else:
            ok = row.get("role") == "main" or (bool(row.get("enabled")) and not row.get("left_at"))
        (wanted if ok else unwanted).append(guild_id)
    return wanted, unwanted


def attachments(files: list[tuple[str, bytes]] | None) -> list:
    """Anhänge für Discord (#575): (Name, Bytes) → ``discord.File`` - etwa das Bracket als Bild."""
    import io

    import discord

    return [discord.File(io.BytesIO(data), filename=name) for name, data in files or []]


def counted_user(author_id: str, author_is_bot: bool, links: dict[str, str]) -> str | None:
    """Der Nutzer, dem eine Nachricht zählt - oder None (Bot, nicht verknüpft)."""
    if author_is_bot:
        return None
    return links.get(str(author_id))


def club_day(moment: datetime | None = None) -> str:
    moment = moment or datetime.now(timezone.utc)
    return moment.astimezone(CLUB_TZ).strftime("%Y-%m-%d")


def _when(value) -> str:
    if not value:
        return "Termin offen"
    from services.date_text import format_moment

    # Ohne Zone ist es die Wiener Uhr, wie eingetragen - die eine Regel aus date_text.as_utc (#1568).
    moment = as_utc(value)
    return format_moment(moment) if moment else str(value)


def next_event_text(events: list[dict], base_url: str = "") -> str:
    upcoming = sorted((e for e in events if e.get("start_date")), key=lambda e: str(e.get("start_date")))
    if not upcoming:
        return "Gerade ist kein Event geplant – sobald eines angekündigt ist, steht es hier."
    event = upcoming[0]
    name = event.get("name") or event.get("title") or "Event"
    where = ", ".join(part for part in (event.get("location"), event.get("city")) if part)
    line = f"**{name}** – {_when(event.get('start_date'))}"
    if where:
        line += f" · {where}"
    if base_url and event.get("slug"):
        line += f"\n{base_url}/events/{event['slug']}"
    return line


def open_tournaments_text(tournaments: list[dict], base_url: str = "") -> str:
    rows = [t for t in tournaments if t.get("status") == "registration_open"]
    if not rows:
        return "Aktuell ist keine Turnier-Anmeldung offen."
    lines = []
    for t in sorted(rows, key=lambda t: str(t.get("start_date") or ""))[:8]:
        line = f"• **{t.get('title') or 'Turnier'}** – {_when(t.get('start_date'))}"
        if base_url and t.get("slug"):
            line += f" – {base_url}/tournaments/{t['slug']}"
        lines.append(line)
    return "Offene Anmeldungen:\n" + "\n".join(lines)


def achievements_text(awards: list[dict], total_points: int) -> str:
    if not awards:
        return "Noch kein Erfolg freigeschaltet – die ersten kommen mit dem ersten Turnier oder Event."
    names = [str(a.get("name") or a.get("tier_code") or "Erfolg") for a in awards[:10]]
    more = f" … und {len(awards) - 10} weitere" if len(awards) > 10 else ""
    return f"Deine Erfolge ({len(awards)}, {total_points} Punkte): " + ", ".join(names) + more


def friendly_bot_error(exc: BaseException) -> str:
    """Discord-Fehler in Worte, die sagen, was zu tun ist - ohne die Bibliothek zu importieren."""
    name = type(exc).__name__
    text = str(exc).strip()
    lowered = text.lower()
    if name == "PrivilegedIntentsRequired" or "privileged intents" in lowered:
        return ("Discord lässt den Bot nicht verbinden: Im Developer Portal fehlt der Schalter „Server Members Intent“ "
                "(discord.com/developers → deine App → Bot → „Privileged Gateway Intents“ → einschalten → „Save Changes“). "
                "Der Bot versucht es alle fünf Minuten von selbst wieder.")
    if name == "LoginFailure" or "improper token" in lowered:
        return ("Discord kennt den Bot-Token nicht (falsch, unvollständig oder zurückgesetzt): "
                "Developer Portal → Bot → „Reset Token“, den neuen Token hier eintragen und speichern.")
    return (text or name)[:300]


def no_guild_text(view: dict, client) -> str:
    """Warum der Bot keinen Server findet - mit dem Klickweg, der es behebt (#515)."""
    guilds = [g for g in (getattr(client, "guilds", None) or []) if getattr(g, "name", None)]
    if view.get("guild_id") and guilds:
        names = ", ".join(f"{g.name} ({g.id})" for g in guilds[:5])
        return (f"Die eingetragene Server-ID {view['guild_id']} passt zu keinem Server, auf dem der Bot ist (er ist auf: {names}). "
                "Discord → Einstellungen → Erweitert → Entwicklermodus einschalten, Rechtsklick auf den Vereinsserver → „Server-ID kopieren“ "
                "und hier eintragen – oder das Feld leer lassen, dann nimmt der Bot den Server, auf dem er ist.")
    return ("Der Bot ist auf keinem Server. Developer Portal → deine App → OAuth2 → URL Generator: Scopes „bot“ und "
            "„applications.commands“, Rechte „View Channels“, „Send Messages“, „Read Message History“, „Manage Roles“ – die erzeugte "
            "Adresse im Browser öffnen und den Bot auf den Vereinsserver einladen.")


SYNC_TEXTS = {
    "offline": "Der Bot ist nicht verbunden – erst „Bot verbinden“ einschalten; der Stand steht unter dem Kasten.",
}
CHANNEL_TEXTS = {
    "offline": ("Der Bot ist nicht verbunden – die Kanal-Liste kommt, sobald er online ist. Bis dahin lässt sich die Kanal-ID "
                "eintragen (Discord → Einstellungen → Erweitert → Entwicklermodus, Rechtsklick auf den Kanal → „Kanal-ID kopieren“)."),
}


def allowed_mentions(role_ids: list[str] | None):
    """Wen eine Nachricht erwähnen darf (#866): höchstens die gewählten Rollen - nie @everyone, @here oder Personen."""
    import discord

    roles = [discord.Object(id=int(role_id)) for role_id in role_ids or [] if str(role_id).isdigit()]
    return discord.AllowedMentions(everyone=False, users=False, roles=roles, replied_user=False)


def channel_row(channel, permissions) -> dict:
    """Ein Textkanal für die Kanalwahl im Admin - mit dem, was der Bot dort darf (#566)."""
    category = getattr(channel, "category", None)
    return {
        "id": str(getattr(channel, "id", "")),
        "name": str(getattr(channel, "name", "") or ""),
        "category": str(getattr(category, "name", "") or "") if category is not None else "",
        "position": int(getattr(channel, "position", 0) or 0),
        "can_send": bool(getattr(permissions, "view_channel", False) and getattr(permissions, "send_messages", False)),
        "can_embed": bool(getattr(permissions, "embed_links", False)),
        # Turnier-Threads (#572): öffnen und darin schreiben - fehlt eins, gehen Turnier-Meldungen einzeln in den Kanal.
        "can_thread": bool(getattr(permissions, "create_public_threads", False) and getattr(permissions, "send_messages_in_threads", False)),
        # Weitergabe (#631): einem Ankündigungskanal kann man folgen; im Sammelkanal braucht der Bot „Webhooks verwalten“.
        "news": bool(getattr(channel, "is_news", lambda: False)()),
        "can_webhooks": bool(getattr(permissions, "manage_webhooks", False)),
    }


def sorted_channels(rows: list[dict]) -> list[dict]:
    """Erst Kanäle, in denen der Bot schreiben darf, dann der Rest - je Kategorie in der Reihenfolge des Servers."""
    return sorted(rows, key=lambda row: (not row.get("can_send"), row.get("category") or "", row.get("position", 0), row.get("name") or ""))


def status_text(state: dict) -> str:
    parts = [
        f"Bot: {'online' if state.get('connected') else 'offline'}",
        f"Server: {state.get('guild_name') or '–'}",
        f"Verknüpfte Konten: {state.get('linked_count', 0)}",
        f"Letzter Rollenabgleich: {state.get('last_sync_at') or '–'} ({state.get('last_sync_changes', 0)} Änderungen)",
        f"Letzte Aktion: {state.get('last_action') or '–'}",
    ]
    if state.get("last_error"):
        parts.append(f"Letzter Fehler: {state['last_error']}")
    return "\n".join(parts)


def _dt(value) -> datetime | None:
    """Ein gespeicherter Zeitpunkt in UTC - ohne Zone gilt die Wiener Uhr (#1568, ``date_text.as_utc``)."""
    return as_utc(value)


# ---------------------------------------------------------------- Daten

async def linked_discord_ids(db) -> dict[str, str]:
    """Discord-Kennung → Nutzer, nur verknüpfte Konten (#260)."""
    rows = await db.platform_links.find({"platform": "discord"}, {"_id": 0, "user_id": 1, "external_id": 1}).to_list(5000)
    return {str(row["external_id"]): row["user_id"] for row in rows if row.get("external_id") and row.get("user_id")}


async def wanted_roles_by_user(db, user_ids: list[str]) -> dict[str, set[str]]:
    from services.membership_service import is_active_member
    from services.permissions import areas_for
    users = {u["id"]: u for u in await db.users.find({"id": {"$in": user_ids}, "is_active": {"$ne": False}}, private_projection()).to_list(SYNC_LIMIT)}
    memberships = {m["user_id"]: m async for m in db.memberships.find({"user_id": {"$in": user_ids}}, {"_id": 0})}
    out = {}
    for user_id in user_ids:
        user = users.get(user_id)
        if not user:
            out[user_id] = set()
            continue
        out[user_id] = desired_roles(await areas_for(user, db), is_active_member(memberships.get(user_id)))
    return out


async def record_state(db, **fields) -> None:
    update = {"$set": {**fields, "updated_at": now_utc().isoformat()}, "$setOnInsert": {"id": "discord_bot_state"}}
    if "last_error" in fields and not fields["last_error"]:
        # Wieder ohne Fehler (#2447): eine Quittierung unter Betrieb gilt nur für den Fehler, der damals anstand.
        update["$unset"] = {"ack": ""}
    await db.settings.update_one({"id": "discord_bot_state"}, update, upsert=True)


async def read_state(db) -> dict:
    row = await db.settings.find_one({"id": "discord_bot_state"}, {"_id": 0}) or {}
    row.pop("id", None)
    return row


# ---------------------------------------------------------------- Laufzeit (discord.py)

Wiring = Callable[..., None]
_wiring: Wiring | None = None


def register_wiring(wire: Wiring) -> None:
    """Ereignisse und Befehle, die der Bot beim Verbinden bekommt - services/discord_bot.py meldet sie beim Import an."""
    global _wiring
    _wiring = wire


def wiring() -> Wiring:
    """Die angemeldete Verdrahtung; ohne Anmeldung einmal nachladen (services/wiring.py), sonst ein Fehler."""
    if _wiring is None:
        _wiring_safety_net.ensure()
    if _wiring is None:
        raise RuntimeError("Discord-Bot: Ereignisse nicht angemeldet - services/discord_bot.py wurde nicht geladen")
    return _wiring


AfterRoleSync = Callable[..., Awaitable[object]]
_after_role_sync: AfterRoleSync | None = None


def register_after_role_sync(step: AfterRoleSync) -> None:
    """Was nach jedem Rollenabgleich mit denselben Servern und Verknüpfungen läuft (#2243: Spiel-Ränge fürs Profil) -
    services/discord_bot.py meldet es beim Import an."""
    global _after_role_sync
    _after_role_sync = step


def after_role_sync() -> AfterRoleSync | None:
    """Der angemeldete Schritt nach dem Rollenabgleich; ohne Anmeldung einmal nachladen (services/wiring.py)."""
    if _after_role_sync is None:
        _wiring_safety_net.ensure()
    return _after_role_sync


def confirm_view(on_send, *, timeout: float = 300.0):
    """„Senden“ und „Abbrechen“ unter der Vorschau von ``/verteilen`` (#631). Die Vorschau sieht nur, wer gefragt hat -
    also kann auch nur diese Person drücken. Ein zweiter Klick tut nichts; nach fünf Minuten verfällt die Vorschau."""
    import discord

    class Confirm(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=timeout)
            self.used = False

        @discord.ui.button(label="Senden", style=discord.ButtonStyle.success)
        async def send(self, interaction, button):
            if self.used:
                await interaction.response.defer()
                return
            self.used = True
            self.stop()
            await interaction.response.edit_message(content="Wird gesendet …", view=None)
            try:
                text = await on_send()
            except Exception as exc:  # noqa: BLE001 - ein Fehler beim Senden wird ein Satz, kein Schweigen
                logger.warning("[discord-bot] verteilen: %s", type(exc).__name__)
                text = "Das Senden hat nicht geklappt – im Versand-Log steht, was ankam."
            await interaction.edit_original_response(content=text)

        @discord.ui.button(label="Abbrechen", style=discord.ButtonStyle.secondary)
        async def cancel(self, interaction, button):
            self.used = True
            self.stop()
            await interaction.response.edit_message(content="Nicht gesendet.", embed=None, view=None)

    return Confirm()


def _relayed(method):
    """Ohne eigene Verbindung (kein Leader, #1803 Teil 4) fragt der Prozess den Leader - ``services/discord_relay.py``.
    Antwortet keiner, läuft die Methode hier und meldet wie bisher ``bot_offline``."""
    import functools

    @functools.wraps(method)
    async def relayed(self, *args, **kwargs):
        from services import discord_relay

        if discord_relay.forwarding(self):
            answer = await discord_relay.call(method.__name__, args, kwargs)
            if answer is not discord_relay.NO_ANSWER:
                return answer
        return await method(self, *args, **kwargs)

    relayed.relayed_to_leader = True
    return relayed


class BotRunner:
    """Eine Verbindung, nur im Leader-Prozess (#1803). ``apply_settings`` startet neu, wenn sich etwas geändert hat."""

    RELAY_CAPABLE = True

    def __init__(self):
        self._client = None
        self._task: asyncio.Task | None = None
        self._token_fingerprint = ""
        self.connected = False
        self.guild_name = ""
        self.last_error = ""
        self.last_action = ""
        self._view: dict = {}
        self._tree = None
        self._commands_lock = asyncio.Lock()

    async def start_if_enabled(self) -> bool:
        _wiring_safety_net.ensure()  # Anmeldungen beim Import (#1420), siehe services/bootstrap.py
        from services.outbound_guard import discord_bot_allowed

        # Abnahme-Stand (#1609): Versand gesperrt oder der Bot nicht in der Job-Auswahl - auch nicht nach einer Änderung
        # der Einstellungen im Admin (apply_settings) oder vom Wächter (restart_if_down).
        if not discord_bot_allowed():
            await self.stop()
            return False
        # Eine Gateway-Verbindung für alle Prozesse (#1803): nur der Leader verbindet - auch nicht nach einer Änderung
        # im Admin, die zufällig in einem anderen Worker ankommt.
        from services.leader import may_run_singletons
        if not may_run_singletons():
            await self.stop()
            return False
        db = get_db()
        settings = await db.settings.find_one({"id": "discord"}, {"_id": 0}) or {}
        view = bot_settings(settings)
        if not (view["enabled"] and view["configured"]):
            await self.stop()
            return False
        token = decrypt_secret(settings["bot_token"])
        fingerprint = f"{len(token)}:{token[-6:]}:{view['guild_id']}:{view['count_messages']}"
        if self._task and not self._task.done() and fingerprint == self._token_fingerprint:
            return True
        await self.stop()
        self._token_fingerprint = fingerprint
        self._task = asyncio.create_task(self._run(token, view), name="discord-bot")
        return True

    async def stop(self) -> None:
        client, task = self._client, self._task
        self._client, self._task = None, None
        self.connected = False
        if client is not None:
            try:
                await client.close()
            except Exception:
                logger.debug("[discord-bot] Verbindung ließ sich beim Stoppen nicht sauber schließen", exc_info=True)
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass  # so gewollt: der Lauf wurde eben abgebrochen
            except Exception:
                logger.debug("[discord-bot] Lauf endete beim Stoppen mit einem Fehler", exc_info=True)

    @_relayed
    async def apply_settings(self) -> bool:
        """Nach einer Änderung im Admin: neu starten oder anhalten."""
        self._token_fingerprint = ""
        return await self.start_if_enabled()

    async def restart_if_down(self) -> bool:
        """Läuft der Bot nicht mehr, obwohl er eingeschaltet ist: neu versuchen (Scheduler, alle fünf
        Minuten) - so kommt er von selbst, sobald der Intent im Portal an oder der Token richtig ist."""
        if self._task and not self._task.done():
            return False
        self._token_fingerprint = ""
        return await self.start_if_enabled()

    def status(self) -> dict:
        return {"connected": self.connected, "guild_name": self.guild_name, "last_error": self.last_error, "last_action": self.last_action,
                "running": bool(self._task and not self._task.done())}

    async def _run(self, token: str, view: dict) -> None:
        import discord
        from discord import app_commands

        intents = discord.Intents.default()
        intents.members = True          # Rollenabgleich: braucht „Server Members Intent“ im Developer Portal
        intents.message_content = False  # Inhalte werden nie gelesen - gezählt wird nur, dass eine Nachricht kam
        intents.voice_states = True     # Minuten im Sprachkanal geben XP (#2237) - kein privilegierter Intent
        intents.moderation = True       # Audit-Log-Einträge fürs Moderations-Protokoll (#2254) - kein privilegierter Intent
        client = discord.Client(intents=intents)
        tree = app_commands.CommandTree(client)
        self._client = client
        self._tree = tree
        self._view = view
        runner = self
        db = get_db()

        wiring()(runner, client, tree, view, db)

        try:
            await client.start(token)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            runner.connected = False
            runner.last_error = friendly_bot_error(exc)
            logger.warning("[discord-bot] %s", exc)
            await record_state(db, connected=False, last_error=runner.last_error)
        finally:
            runner.connected = False

    async def _reply(self, interaction, produce) -> None:
        """Erst „denkt nach“ (nur für die fragende Person), dann die Antwort - ein Fehler wird ein freundlicher Satz."""
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            kwargs = await answer_kwargs(await produce(), getattr(interaction, "guild", None))
        except Exception as exc:  # noqa: BLE001 - eine Frage im Discord darf nie im Leeren enden
            logger.warning("[discord-bot] Befehl: %s", type(exc).__name__)
            kwargs = {"content": "Das hat gerade nicht geklappt – versuch es gleich noch einmal.", "ephemeral": True}
        await interaction.followup.send(**kwargs)

    @_relayed
    async def sync_commands(self) -> dict:
        """Slash-Befehle je Server (#630): auf dem Hauptserver und jedem eingeschalteten Unterserver registriert; ein
        ausgeschalteter oder zum Unterserver ohne Haken gewordener Server verliert sie wieder (nur, wo sie standen -
        ``commands_at`` am Server-Eintrag). Ein Server ohne Recht hält die anderen nicht auf."""
        client, tree = self._client, self._tree
        if client is None or tree is None or not self.connected:
            return {"ok": False, "reason": "bot_offline", "registered": [], "removed": [], "errors": []}
        from services.discord_guild_store import COLLECTION

        db = get_db()
        fields = {"_id": 0, "guild_id": 1, "role": 1, "enabled": 1, "left_at": 1, "commands_at": 1}
        rows = {row["guild_id"]: row for row in await db[COLLECTION].find({}, fields).to_list(500)}
        guilds = {str(guild.id): guild for guild in client.guilds}
        wanted, unwanted = command_targets(rows, list(guilds), str((self._view or {}).get("guild_id") or ""))
        registered: list[str] = []
        removed: list[str] = []
        errors: list[str] = []
        async with self._commands_lock:
            for guild_id in wanted:
                try:
                    tree.copy_global_to(guild=guilds[guild_id])
                    await tree.sync(guild=guilds[guild_id])
                    registered.append(guild_id)
                except Exception as exc:  # noqa: BLE001 - ein Server ohne Recht hält die anderen nicht auf
                    errors.append(f"{getattr(guilds[guild_id], 'name', guild_id)}: {exc}"[:200])
            for guild_id in unwanted:
                if not (rows.get(guild_id) or {}).get("commands_at"):
                    continue
                try:
                    tree.clear_commands(guild=guilds[guild_id])
                    await tree.sync(guild=guilds[guild_id])
                    removed.append(guild_id)
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"{getattr(guilds[guild_id], 'name', guild_id)}: {exc}"[:200])
        if registered:
            await db[COLLECTION].update_many({"guild_id": {"$in": registered}}, {"$set": {"commands_at": now_utc().isoformat()}})
        if removed:
            await db[COLLECTION].update_many({"guild_id": {"$in": removed}}, {"$unset": {"commands_at": ""}})
        return {"ok": not errors, "registered": registered, "removed": removed, "errors": errors}

    def connected_guild_ids(self) -> set[str] | None:
        """Auf welchen Servern der Bot gerade ist - None, wenn er nicht verbunden ist (dann weiß es niemand)."""
        client = self._client
        if client is None or not self.connected:
            return None
        return {str(guild.id) for guild in client.guilds}

    def live_client(self):
        """Der verbundene Client - oder None. Für den Minutentakt im Sprachkanal (#2237)."""
        return self._client if self._client is not None and self.connected else None

    def system_channel_id(self, guild_id: str) -> str:
        """Der Systemkanal eines Servers (dort grüßt Discord neue Mitglieder) - für den Test auf einem Unterserver."""
        client = self._client
        guild = client.get_guild(int(guild_id)) if client is not None and str(guild_id).isdigit() else None
        channel = getattr(guild, "system_channel", None) if guild is not None else None
        return str(channel.id) if channel is not None else ""

    @_relayed
    async def create_invite(self, guild_id: str, channel_id: str = "") -> dict:
        """Einen unbegrenzt gültigen Einladungslink erzeugen (#624) - im angegebenen Kanal, sonst im Systemkanal oder im
        ersten Kanal, in dem der Bot einladen darf. Braucht „Einladung erstellen“."""
        client = self._client
        if client is None or not self.connected:
            return {"ok": False, "reason": "bot_offline"}
        import discord

        guild = client.get_guild(int(guild_id)) if str(guild_id).isdigit() else None
        if guild is None:
            return {"ok": False, "reason": "unknown_guild"}
        channel = guild.get_channel(int(channel_id)) if str(channel_id).isdigit() else None
        if channel is None:
            candidates = [guild.system_channel, *guild.text_channels]
            channel = next((entry for entry in candidates if entry is not None and entry.permissions_for(guild.me).create_instant_invite), None)
        if channel is None:
            return {"ok": False, "reason": "forbidden"}
        try:
            invite = await channel.create_invite(max_age=0, max_uses=0, unique=False, reason="LION Website: Einladungslink")
        except discord.Forbidden:
            return {"ok": False, "reason": "forbidden"}
        except discord.HTTPException as exc:
            return {"ok": False, "reason": "http", "error": f"Discord {exc.status}: {exc.text}"[:200]}
        return {"ok": True, "url": str(invite.url)}

    @_relayed
    async def follow_channel(self, source_channel_id: str, destination_channel_id: str) -> dict:
        """Einem Ankündigungskanal folgen (#631): Discord spiegelt, was dort veröffentlicht wird, in den Zielkanal - der
        Bot kopiert nichts. Braucht im Zielkanal „Webhooks verwalten“; die Quelle muss vom Typ „Ankündigung“ sein."""
        client = self._client
        if client is None or not self.connected:
            return {"ok": False, "reason": "bot_offline"}
        import discord

        source, problem = await self._channel(client, source_channel_id)
        if problem:
            return problem
        destination, problem = await self._channel(client, destination_channel_id)
        if problem:
            return problem
        if not getattr(source, "is_news", lambda: False)():
            return {"ok": False, "reason": "not_news"}
        try:
            webhook = await source.follow(destination=destination, reason="Weitergabe an den Hauptserver (über die Website eingerichtet)")
        except discord.Forbidden:
            return {"ok": False, "reason": "forbidden"}
        except discord.HTTPException as exc:
            return {"ok": False, "reason": "http", "error": f"Discord {exc.status}: {exc.text}"[:200]}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
        self.last_action = f"Ankündigungen von #{getattr(source, 'name', source_channel_id)} gefolgt ({now_utc().strftime('%H:%M')} UTC)"
        return {"ok": True, "webhook_id": str(getattr(webhook, "id", "") or "")}

    @_relayed
    async def followed_sources(self, destination_channel_id: str) -> dict:
        """Welchen Ankündigungskanälen der Zielkanal folgt (#631): Quelle → Webhook. Discord verrät das nur mit
        „Webhooks verwalten“ im Zielkanal."""
        client = self._client
        if client is None or not self.connected:
            return {"ok": False, "reason": "bot_offline"}
        import discord

        destination, problem = await self._channel(client, destination_channel_id)
        if problem:
            return problem
        try:
            hooks = await destination.webhooks()
        except discord.Forbidden:
            return {"ok": False, "reason": "forbidden"}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
        sources: dict[str, str] = {}
        for hook in hooks:
            origin = getattr(hook, "source_channel", None)
            if getattr(hook, "type", None) == discord.WebhookType.channel_follower and origin is not None:
                sources[str(origin.id)] = str(hook.id)
        return {"ok": True, "sources": sources}

    @_relayed
    async def member_status(self, guild_ids: list[str], discord_user_id: str) -> dict[str, bool | None]:
        """Ist dieses Konto auf diesen Servern (#626)? True/False je Server; None, wenn es niemand weiß (Bot offline,
        Bot nicht auf dem Server, Discord antwortet nicht). Erst der Zwischenspeicher, dann eine Abfrage bei Discord -
        die braucht kein Recht und keinen zusätzlichen Intent."""
        client = self._client
        if client is None or not self.connected or not str(discord_user_id).isdigit():
            return {str(guild_id): None for guild_id in guild_ids}
        import discord

        out: dict[str, bool | None] = {}
        for guild_id in guild_ids:
            guild = client.get_guild(int(guild_id)) if str(guild_id).isdigit() else None
            if guild is None:
                out[str(guild_id)] = None
            elif guild.get_member(int(discord_user_id)) is not None:
                out[str(guild_id)] = True
            else:
                try:
                    await guild.fetch_member(int(discord_user_id))
                    out[str(guild_id)] = True
                except discord.NotFound:
                    out[str(guild_id)] = False
                except Exception:  # noqa: BLE001 - Discord antwortet nicht: unbekannt, nicht „nein“
                    out[str(guild_id)] = None
        return out

    @_relayed
    async def list_roles(self) -> dict:
        """Die Rollen des Hauptservers für die Auswahl „Rolle erwähnen“ (#866) - ohne @everyone und ohne Rollen von
        Bots und Integrationen. Offline: leer mit Grund."""
        guild = self._guild() if self._client is not None and self.connected else None
        if guild is None:
            return {"ok": False, "reason": "offline", "roles": []}
        # „mentionable“: Discord pingt eine Rolle nur, wenn jeder sie erwähnen darf (oder der Bot @everyone erwähnen darf -
        # das bekommt er bewusst nicht).
        rows = [{"id": str(role.id), "name": role.name, "color": int(getattr(role.colour, "value", 0) or 0), "mentionable": bool(getattr(role, "mentionable", False))}
                for role in sorted(guild.roles, key=lambda role: role.position, reverse=True)
                if not role.is_default() and not getattr(role, "managed", False)]
        return {"ok": True, "roles": rows}

    def role_id(self, name: str | None, guild_id: str | None = None) -> str | None:
        """Die Kennung der Rolle mit diesem Namen auf einem Server (#629, Ping-Rollen) - ohne ``guild_id`` am
        Hauptserver. Gibt es die Rolle dort nicht oder ist der Bot nicht verbunden, gibt es nichts zu erwähnen."""
        if not name or self._client is None or not self.connected:
            return None
        guild = self._guild(guild_id=guild_id) if guild_id else self._guild()
        if guild is None:
            return None
        for role in guild.roles:
            if role.name == name and not role.is_default():
                return str(role.id)
        return None

    def _guild(self, view: dict | None = None, guild_id: str | None = None):
        """Der Hauptserver - oder, mit ``guild_id`` (#628), genau dieser Server (Termine auf Unterservern)."""
        client = self._client
        view = view or self._view or {}
        if client is None:
            return None
        wanted = str(guild_id or view.get("guild_id") or "")
        if guild_id:
            return client.get_guild(int(wanted)) if wanted.isdigit() else None
        return client.get_guild(int(wanted)) if wanted.isdigit() else (client.guilds[0] if client.guilds else None)

    @_relayed
    async def server_emojis(self, guild_id: str | None = None) -> dict[str, str]:
        """Die Emojis eines Servers (ohne ``guild_id``: der Hauptserver) für Vorschauen (#2239) - live vom Bot, sonst
        die zuletzt gelesene Liste am Server-Verzeichnis."""
        db = get_db()
        guild = self._guild_of(None) if not guild_id else (self._guild(guild_id=str(guild_id)) if self._client is not None else None)
        if guild is not None and self.connected:
            try:
                return await discord_emojis.guild_emojis(guild, on_change=_remember_emojis)
            except Exception:  # noqa: BLE001 - dann die gespeicherte Liste
                pass
        main = await db.discord_guilds.find_one({"role": "main"}, {"_id": 0, "guild_id": 1}) if not guild_id else None
        wanted = str(guild_id or (main or {}).get("guild_id") or "")
        row = await db.discord_guilds.find_one({"guild_id": wanted}, {"_id": 0, "emoji_list": 1}) if wanted else None
        return discord_emojis.mapping((row or {}).get("emoji_list") or [])

    def _guild_of(self, channel):
        """Der Server, in dem ``channel`` liegt (#2239) - ohne Kanal (Direktnachricht) der Hauptserver. Findet sich
        keiner, geht die Nachricht ohne Server-Emojis hinaus."""
        try:
            return getattr(channel, "guild", None) or self._guild()
        except Exception:  # noqa: BLE001 - die Emojis dürfen das Senden nie aufhalten
            return None

    async def _cache_channels(self, guild) -> list[dict]:
        rows = sorted_channels([channel_row(channel, channel.permissions_for(guild.me)) for channel in guild.text_channels])
        await record_state(get_db(), channels=rows, channels_at=now_utc().isoformat())
        return rows

    @_relayed
    async def list_channels(self, guild_id: str = "") -> dict:
        """Die Textkanäle des Servers mit dem, was der Bot dort darf - für die Kanalwahl je Ziel (#566); mit ``guild_id``
        die eines bestimmten Servers (#625). Offline kommt die zuletzt gesehene Liste mit dem Hinweis, dass die
        Kanal-ID auch geht."""
        db = get_db()
        guild_id = str(guild_id or "")
        if guild_id:
            cached = ((await db.discord_guilds.find_one({"guild_id": guild_id}, {"_id": 0, "channel_list": 1})) or {}).get("channel_list") or []
        else:
            cached = (await read_state(db)).get("channels") or []
        if self._client is None or not self.connected:
            return {"ok": False, "reason": "offline", "text": CHANNEL_TEXTS["offline"], "channels": cached}
        guild = self._client.get_guild(int(guild_id)) if guild_id.isdigit() else (None if guild_id else self._guild())
        if guild is None:
            text = "Der Bot ist nicht auf diesem Server." if guild_id else no_guild_text(self._view, self._client)
            return {"ok": False, "reason": "no_guild", "text": text, "channels": cached}
        try:
            if not guild_id:
                return {"ok": True, "channels": await self._cache_channels(guild)}
            rows = sorted_channels([channel_row(channel, channel.permissions_for(guild.me)) for channel in guild.text_channels])
            await db.discord_guilds.update_one({"guild_id": guild_id}, {"$set": {"channel_list": rows}})
            return {"ok": True, "channels": rows}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "error", "text": f"{type(exc).__name__}: {exc}"[:200], "channels": cached}

    @_relayed
    async def send_embed(self, channel_id: str, embed: dict, buttons: list[dict] | None = None, *, content: str | None = None,
                         mention_role_ids: list[str] | None = None, files: list[tuple[str, bytes]] | None = None,
                         sticker_names: list[str] | None = None) -> dict:
        """Ein Embed in genau diesen Kanal (#566), auf Wunsch mit Link-Knöpfen darunter (#573). Kein Rückfall:
        ist der Bot aus oder darf er dort nicht schreiben, kommt der Grund zurück - den Text dazu kennt
        discord_service.REASON_TEXTS. ``content`` (#866) steht über dem Kasten; erwähnt wird darin höchstens
        ``mention_role_ids`` - nie @everyone, @here oder einzelne Personen. ``files`` (#575): Anhänge als (Name, Bytes),
        im Embed über ``attachment://Name`` zu zeigen. ``sticker_names`` (#2238): Server-Sticker per Name, aus den Stickern
        des Zielservers - fehlt einer dort, geht die Nachricht ohne ihn."""
        client = self._client
        if client is None or not self.connected:
            return {"ok": False, "reason": "bot_offline"}
        import discord

        try:
            channel = client.get_channel(int(channel_id)) or await client.fetch_channel(int(channel_id))
        except (discord.NotFound, ValueError):
            return {"ok": False, "reason": "unknown_channel"}
        except discord.Forbidden:
            return {"ok": False, "reason": "forbidden"}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
        try:
            await self._reopen(channel)
            extra = {"files": attachments(files)} if files else {}
            guild = self._guild_of(channel)
            stickers = discord_emojis.guild_stickers(guild, sticker_names) if sticker_names else []
            if stickers:
                extra["stickers"] = stickers
            content, embed = await dressed(content, embed, guild)
            message = await channel.send(content=content or None, embed=discord.Embed.from_dict(embed), view=link_view(buttons),
                                         allowed_mentions=allowed_mentions(mention_role_ids), **extra)
        except discord.Forbidden:
            return {"ok": False, "reason": "forbidden"}
        except discord.HTTPException as exc:
            return {"ok": False, "reason": "http", "error": f"Discord {exc.status}: {exc.text}"[:200]}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
        self.last_action = f"Meldung in #{getattr(channel, 'name', channel_id)} ({now_utc().strftime('%H:%M')} UTC)"
        return {"ok": True, "message_id": str(message.id), "channel_id": str(channel.id)}

    @staticmethod
    async def _reopen(channel) -> bool:
        """Ein Thread im Archiv (Discord: nach einer Woche Ruhe) wird vor dem Schreiben wieder geöffnet (#572) -
        ein gesperrter bleibt zu, dann scheitert das Schreiben mit seinem Grund. True: er war im Archiv und ist jetzt offen."""
        if getattr(channel, "archived", False) and not getattr(channel, "locked", False):
            await channel.edit(archived=False)
            return True
        return False

    @staticmethod
    async def _archive_again(channel) -> None:
        """Nach einer Bearbeitung zurück ins Archiv (#2494): Discord bearbeitet im Archiv nichts, also öffnet der Bot den Thread
        kurz - er soll dadurch nicht wieder in der Thread-Liste auftauchen. Archivieren darf der Ersteller des Threads (der Bot)
        oder wer „Threads verwalten“ hat; scheitert es, bleibt der Thread offen und geht nach einer Woche Ruhe von selbst zu."""
        try:
            await channel.edit(archived=True)
        except Exception as exc:  # noqa: BLE001 - die Bearbeitung selbst ist gelungen oder hat ihren eigenen Grund
            logger.info("[discord] Thread %s nicht wieder archiviert: %s", log_safe(getattr(channel, "id", "")), type(exc).__name__)

    async def _channel(self, client, channel_id: str):
        import discord

        try:
            return client.get_channel(int(channel_id)) or await client.fetch_channel(int(channel_id)), None
        except (discord.NotFound, ValueError):
            return None, {"ok": False, "reason": "unknown_channel"}
        except discord.Forbidden:
            return None, {"ok": False, "reason": "forbidden"}
        except Exception as exc:  # noqa: BLE001
            return None, {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}

    @_relayed
    async def edit_embed(self, channel_id: str, message_id: str, embed: dict, buttons: list[dict] | None = None, *,
                         content: str | None = None, files: list[tuple[str, bytes]] | None = None) -> dict:
        """Eine eigene Nachricht bearbeiten (#569). Ist sie weg, kommt ``unknown_message`` - dann wird neu gepostet.
        Ohne ``buttons`` bleiben die Knöpfe, wie sie sind (#573); ohne ``content`` der Text darüber (#866) - ein
        bearbeiteter Text erwähnt niemanden neu. ``files`` (#575) ersetzt die Anhänge; ohne bleiben sie."""
        client = self._client
        if client is None or not self.connected:
            return {"ok": False, "reason": "bot_offline"}
        import discord

        channel, problem = await self._channel(client, channel_id)
        if problem:
            return problem
        reopened = False
        try:
            # Ein Thread im Archiv (#2494): kurz öffnen, bearbeiten, gleich wieder archivieren (``finally`` unten).
            reopened = await self._reopen(channel)
            message = await channel.fetch_message(int(message_id))
            content_out, embed = await dressed(content, embed, self._guild_of(channel))
            changes = {"embed": discord.Embed.from_dict(embed)}
            if buttons is not None:
                changes["view"] = link_view(buttons)
            if content is not None:
                changes["content"] = content_out or None
                changes["allowed_mentions"] = allowed_mentions(None)
            if files is not None:
                changes["attachments"] = attachments(files)
            await message.edit(**changes)
        except (discord.NotFound, ValueError):
            return {"ok": False, "reason": "unknown_message"}
        except discord.Forbidden:
            return {"ok": False, "reason": "forbidden"}
        except discord.HTTPException as exc:
            # ``status`` (#2494): 5xx und 429 sind vorübergehend, das Nachziehen eines Endstands versucht es dann noch einmal.
            return {"ok": False, "reason": "http", "status": exc.status, "error": f"Discord {exc.status}: {exc.text}"[:200]}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
        finally:
            if reopened:
                await self._archive_again(channel)
        self.last_action = f"Einbettung in #{getattr(channel, 'name', channel_id)} aktualisiert ({now_utc().strftime('%H:%M')} UTC)"
        return {"ok": True, "message_id": str(message.id), "channel_id": str(channel.id)}

    @_relayed
    async def pin_message(self, channel_id: str, message_id: str) -> dict:
        """Eine eigene Nachricht anpinnen (#569); scheitert das (kein Recht, 50 Pins voll), bleibt sie trotzdem stehen."""
        client = self._client
        if client is None or not self.connected:
            return {"ok": False, "reason": "bot_offline"}
        import discord

        channel, problem = await self._channel(client, channel_id)
        if problem:
            return problem
        try:
            await self._reopen(channel)
            message = await channel.fetch_message(int(message_id))
            await message.pin(reason="LION Website: Einbettung")
        except (discord.NotFound, ValueError):
            return {"ok": False, "reason": "unknown_message"}
        except discord.Forbidden:
            return {"ok": False, "reason": "forbidden"}
        except discord.HTTPException as exc:
            return {"ok": False, "reason": "http", "error": f"Discord {exc.status}: {exc.text}"[:200]}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
        return {"ok": True}

    @_relayed
    async def unpin_message(self, channel_id: str, message_id: str) -> dict:
        """Eine eigene Nachricht lösen (#2240: ein erneut gesendeter Hinweis ersetzt den alten Pin). Die Nachricht bleibt
        stehen; ist sie schon weg, zählt das als erledigt."""
        client = self._client
        if client is None or not self.connected:
            return {"ok": False, "reason": "bot_offline"}
        import discord

        channel, problem = await self._channel(client, channel_id)
        if problem:
            return problem
        try:
            await self._reopen(channel)
            await channel.get_partial_message(int(message_id)).unpin(reason="LION Website: Hinweis ersetzt")
        except (discord.NotFound, ValueError):
            return {"ok": True, "gone": True}
        except discord.Forbidden:
            return {"ok": False, "reason": "forbidden"}
        except discord.HTTPException as exc:
            return {"ok": False, "reason": "http", "error": f"Discord {exc.status}: {exc.text}"[:200]}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
        return {"ok": True}

    @_relayed
    async def create_thread(self, channel_id: str, message_id: str, name: str) -> dict:
        """Einen öffentlichen Thread unter einer eigenen Nachricht öffnen (#572) - braucht „Öffentliche Threads erstellen“.
        Hat die Nachricht schon einen, ist es dieser: Discord gibt einem Thread die ID der Nachricht, unter der er steht."""
        client = self._client
        if client is None or not self.connected:
            return {"ok": False, "reason": "bot_offline"}
        import discord

        channel, problem = await self._channel(client, channel_id)
        if problem:
            return problem
        try:
            message = await channel.fetch_message(int(message_id))
            thread = await message.create_thread(name=name[:100], auto_archive_duration=THREAD_ARCHIVE_MINUTES, reason="LION Website: Turnier-Thread")
        except (discord.NotFound, ValueError):
            return {"ok": False, "reason": "unknown_message"}
        except discord.Forbidden:
            return {"ok": False, "reason": "thread_forbidden"}
        except discord.HTTPException as exc:
            if getattr(exc, "code", None) == 160004:  # „Für diese Nachricht gibt es schon einen Thread“
                return {"ok": True, "thread_id": str(message_id)}
            return {"ok": False, "reason": "http", "error": f"Discord {exc.status}: {exc.text}"[:200]}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
        self.last_action = f"Thread „{thread.name}“ geöffnet ({now_utc().strftime('%H:%M')} UTC)"
        return {"ok": True, "thread_id": str(thread.id)}

    @_relayed
    async def delete_message(self, channel_id: str, message_id: str) -> dict:
        """Eine eigene Nachricht löschen (#572: der Endstand wandert ans Ende des Threads). Schon weg zählt als erledigt."""
        client = self._client
        if client is None or not self.connected:
            return {"ok": False, "reason": "bot_offline"}
        import discord

        channel, problem = await self._channel(client, channel_id)
        if problem:
            return problem
        try:
            await self._reopen(channel)
            await channel.get_partial_message(int(message_id)).delete()
        except (discord.NotFound, ValueError):
            return {"ok": True, "gone": True}
        except discord.Forbidden:
            return {"ok": False, "reason": "forbidden"}
        except discord.HTTPException as exc:
            return {"ok": False, "reason": "http", "error": f"Discord {exc.status}: {exc.text}"[:200]}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
        return {"ok": True}

    @_relayed
    async def create_scheduled_event(self, payload: dict, guild_id: str | None = None) -> dict:
        """Einen Discord-Termin anlegen (#570) - „extern“ mit Ort oder Link; braucht „Events verwalten“.
        ``guild_id`` (#628): auf diesem Server statt dem Hauptserver."""
        client = self._client
        if client is None or not self.connected:
            return {"ok": False, "reason": "bot_offline"}
        import discord

        guild = self._guild(guild_id=guild_id)
        if guild is None:
            return {"ok": False, "reason": "no_guild"}
        try:
            event = await guild.create_scheduled_event(
                name=payload["name"], description=payload.get("description") or "", start_time=_dt(payload["start"]), end_time=_dt(payload["end"]),
                entity_type=discord.EntityType.external, location=payload.get("location") or payload.get("url") or "Website",
                privacy_level=discord.PrivacyLevel.guild_only, reason="LION Website: Termin",
            )
        except discord.Forbidden:
            return {"ok": False, "reason": "forbidden", "error": "Der Bot darf keine Termine anlegen – Rolle braucht „Events verwalten“."}
        except discord.HTTPException as exc:
            return {"ok": False, "reason": "http", "error": f"Discord {exc.status}: {exc.text}"[:200]}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
        self.last_action = f"Termin „{payload['name'][:40]}“ angelegt ({now_utc().strftime('%H:%M')} UTC)"
        return {"ok": True, "event_id": str(event.id)}

    async def _scheduled_event(self, event_id: str, guild_id: str | None = None):
        import discord

        guild = self._guild(guild_id=guild_id)
        if guild is None:
            return None, {"ok": False, "reason": "no_guild"}
        try:
            return await guild.fetch_scheduled_event(int(event_id)), None
        except (discord.NotFound, ValueError):
            return None, {"ok": False, "reason": "unknown_event"}
        except discord.Forbidden:
            return None, {"ok": False, "reason": "forbidden"}
        except Exception as exc:  # noqa: BLE001
            return None, {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}

    @_relayed
    async def edit_scheduled_event(self, event_id: str, payload: dict, guild_id: str | None = None) -> dict:
        """Einen Discord-Termin nachziehen (#570); ist er weg, kommt ``unknown_event`` - dann wird neu angelegt."""
        client = self._client
        if client is None or not self.connected:
            return {"ok": False, "reason": "bot_offline"}
        import discord

        event, problem = await self._scheduled_event(event_id, guild_id)
        if problem:
            return problem
        try:
            await event.edit(name=payload["name"], description=payload.get("description") or "", start_time=_dt(payload["start"]), end_time=_dt(payload["end"]),
                             location=payload.get("location") or payload.get("url") or "Website", reason="LION Website: Termin geändert")
        except discord.Forbidden:
            return {"ok": False, "reason": "forbidden"}
        except discord.HTTPException as exc:
            return {"ok": False, "reason": "http", "error": f"Discord {exc.status}: {exc.text}"[:200]}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
        return {"ok": True, "event_id": str(event.id)}

    @_relayed
    async def cancel_scheduled_event(self, event_id: str, guild_id: str | None = None) -> dict:
        """Einen Discord-Termin absagen (#570); läuft er schon, wird er beendet bzw. gelöscht."""
        client = self._client
        if client is None or not self.connected:
            return {"ok": False, "reason": "bot_offline"}
        import discord

        event, problem = await self._scheduled_event(event_id, guild_id)
        if problem:
            return problem
        try:
            if event.status is discord.EventStatus.scheduled:
                await event.cancel(reason="LION Website: abgesagt")
            elif event.status is discord.EventStatus.active:
                await event.end(reason="LION Website: beendet")
            else:
                await event.delete(reason="LION Website: entfernt")
        except discord.Forbidden:
            return {"ok": False, "reason": "forbidden"}
        except discord.HTTPException as exc:
            return {"ok": False, "reason": "http", "error": f"Discord {exc.status}: {exc.text}"[:200]}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
        return {"ok": True}

    @_relayed
    async def send_dm(self, discord_user_id: str, embed: dict, buttons: list[dict] | None = None, image: bytes | None = None,
                      guild_id: str | None = None) -> dict:
        """Eine Direktnachricht an ein verknüpftes Konto (#567), auf Wunsch mit Link-Knöpfen (#573) und einem Bild als
        Anhang (#2743, ``attachment://erfolg.png`` im Embed - für Karten, die es unter keiner Adresse gibt).
        Geschlossene Direktnachrichten melden „forbidden“. ``guild_id`` (#2253): Emojis dieses Servers statt des Hauptservers."""
        client = self._client
        if client is None or not self.connected:
            return {"ok": False, "reason": "bot_offline"}
        import discord

        try:
            user = client.get_user(int(discord_user_id)) or await client.fetch_user(int(discord_user_id))
        except (discord.NotFound, ValueError):
            return {"ok": False, "reason": "unknown_user"}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
        try:
            extra = {}
            if image:
                import io

                extra["file"] = discord.File(io.BytesIO(image), filename=DM_IMAGE_NAME)
            # Direktnachrichten mit den Emojis des Hauptservers - der Bot darf sie überall zeigen. Eine Begrüßung (#2253)
            # nimmt die des Servers, auf dem die Person eben angekommen ist.
            guild = (client.get_guild(int(guild_id)) if str(guild_id or "").isdigit() else None) or self._guild_of(None)
            _, embed = await dressed(None, embed, guild)
            message = await user.send(embed=discord.Embed.from_dict(embed), view=link_view(buttons), **extra)
        except discord.Forbidden:
            return {"ok": False, "reason": "forbidden"}
        except discord.HTTPException as exc:
            return {"ok": False, "reason": "http", "error": f"Discord {exc.status}: {exc.text}"[:200]}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
        self.last_action = f"Direktnachricht gesendet ({now_utc().strftime('%H:%M')} UTC)"
        return {"ok": True, "message_id": str(message.id)}

    @_relayed
    async def sync_roles(self) -> dict:
        """Rollen abgleichen - idempotent, je Server (#629): die drei Vereinsrollen auf dem Hauptserver und jedem
        eingeschalteten Unterserver, dazu Spiel-Rollen; nur verknüpfte Konten, nur die verwalteten Rollen, höchstens
        ``SYNC_LIMIT`` Änderungen je Lauf über alle Server (der Rest kommt im nächsten)."""
        from services import discord_rank_roles, discord_roles

        db = get_db()
        client = self._client
        if client is None or not self.connected:
            return {"ok": False, "reason": "offline", "changes": 0, "text": SYNC_TEXTS["offline"]}
        settings = await db.settings.find_one({"id": "discord"}, {"_id": 0}) or {}
        view = bot_settings(settings)
        guilds = {str(guild.id): guild for guild in client.guilds}
        targets = await discord_roles.targets(db, list(guilds), view["guild_id"])
        if not targets:
            return {"ok": False, "reason": "no_guild", "changes": 0, "text": no_guild_text(view, client)}
        links = await linked_discord_ids(db)
        user_ids = list(set(links.values()))
        club = await wanted_roles_by_user(db, user_ids)
        games, parents = await discord_roles.load_games(db)
        holders = await discord_roles.game_holders(db, user_ids, games, parents)
        # Löwenrang als Rolle (#2233): nur mit dem Schalter, am Hauptserver und auf Unterservern mit eigenem Schalter.
        ranks = await discord_rank_roles.ranks_of(db, user_ids) if discord_rank_roles.enabled(settings) else {}
        budget = SYNC_LIMIT
        servers: dict[str, dict] = {}
        for guild_id, row in targets:
            names = discord_roles.role_names(view["roles"], games, await discord_roles.scope_games(db, row, games, parents))
            with_ranks = discord_rank_roles.applies(settings, row)
            if with_ranks:
                names.update(discord_rank_roles.role_names())
            result = await self._sync_guild_roles(guilds[guild_id], names, links, club, holders, budget, create=bool((row or {}).get("create_roles")),
                                                  ranks=ranks if with_ranks else None)
            budget -= result["changes"]
            servers[guild_id] = result
            if row is not None:
                await discord_roles.record(db, guild_id, result)
        # Spiel-Ränge fürs Profil (#2243): aus den Rangrollen derselben Server, nur verknüpfte Konten. Den Abgleich meldet
        # services/discord_bot.py an (``register_after_role_sync``) - so zeigt kein Import zurück nach oben.
        after_sync = after_role_sync()
        if after_sync is not None:
            try:
                await after_sync(db, [guilds[guild_id] for guild_id, _row in targets], links)
            except Exception:  # noqa: BLE001 - die Profil-Ränge dürfen den Rollenabgleich nicht aufhalten
                logger.warning("[discord-bot] Spiel-Ränge fürs Profil nicht abgeglichen", exc_info=True)
        main = servers[targets[0][0]]
        changes = sum(result["changes"] for result in servers.values())
        errors = sum(result["errors"] for result in servers.values())
        if any(result.get("error") for result in servers.values()):
            self.last_error = "Rollen: " + "; ".join(f"{guilds[gid].name}: {result['error']}" for gid, result in servers.items() if result.get("error"))[:280]
        self.last_action = f"Rollenabgleich ({changes} Änderungen{', Rest im nächsten Lauf' if budget <= 0 else ''})"
        await record_state(db, last_sync_at=now_utc().isoformat(), last_sync_changes=changes, last_sync_errors=errors, missing_roles=main["missing"],
                           last_action=self.last_action)
        return {"ok": True, "changes": changes, "errors": errors, "missing_roles": main["missing"], "linked": len(links), "servers": servers}

    async def _sync_guild_roles(self, guild, names: dict, links: dict[str, str], club: dict[str, set], holders: dict[str, set], budget: int,
                                *, create: bool = False, ranks: dict[str, int] | None = None) -> dict:
        """Ein Server: Rollen über den Namen finden (mit „Fehlende Rollen anlegen“ auch anlegen), dann je verknüpfter Person,
        die dort ist, hinzufügen und entfernen. Ein fehlendes Recht zählt als Fehler und steht in Worten da.

        Mit ``ranks`` (#2233) kommen die zwölf Löwenrang-Rollen dazu: immer angelegt, mit Icon, wo der Server das kann,
        und bei jeder Person ohne Verknüpfung wieder abgenommen."""
        from services import discord_rank_roles, discord_roles

        roles = {key: next((role for role in guild.roles if role.name == name), None) for key, name in names.items()}
        held = {game_id for games in holders.values() for game_id in games}
        needed = {key for key in names if key[0] in ("club", "rank") or key[1] in held}
        created: list[str] = []
        error = ""
        icons = discord_rank_roles.icons_possible(guild)
        if ranks is not None:
            error = await self._ensure_rank_roles(guild, roles, names, created, icons)
        if create:
            for key in sorted(needed, key=str):
                if key[0] == "rank":
                    continue
                if roles.get(key) is not None:
                    continue
                try:
                    roles[key] = await guild.create_role(name=names[key], mentionable=key[0] == "game", reason="LION Website: Rolle angelegt")
                    created.append(names[key])
                except Exception as exc:  # noqa: BLE001 - ohne „Rollen verwalten“ legt der Bot nichts an
                    error = f"Rolle „{names[key]}“ nicht angelegt: {exc}"[:200]
                    break
        # Fehlende Vereinsrollen sind eine Aufgabe; Spiel-Rollen gibt es nur, wo ihr sie anlegt - sie stehen getrennt.
        missing = [names[key] for key in sorted(needed, key=str) if key[0] == "club" and roles.get(key) is None]
        missing_games = [names[key] for key in sorted(needed, key=str) if key[0] == "game" and roles.get(key) is None]
        available = {key for key, role in roles.items() if role is not None}
        chunked = bool(getattr(guild, "chunked", False))
        changes = errors = 0
        limited = False
        if ranks is not None:
            # Rang-Rollen gehören nur dem Bot: wer nicht (mehr) verknüpft ist, gibt sie ab.
            stray = await self._strip_unlinked_ranks(guild, roles, links, budget)
            changes += stray["changes"]
            errors += stray["errors"]
            error = stray["error"] or error
        for discord_id, user_id in links.items():
            if changes >= budget:
                limited = True
                break
            member = guild.get_member(int(discord_id)) if discord_id.isdigit() else None
            if member is None and not chunked and discord_id.isdigit():
                # Nur ohne vollständige Mitgliederliste fragen - sonst hieße jede Person, die nicht dort ist, ein Aufruf je Lauf.
                try:
                    member = await guild.fetch_member(int(discord_id))
                except Exception:  # noqa: BLE001 - nicht auf dem Server
                    member = None
            if member is None:
                continue
            wanted = {("club", key) for key in club.get(user_id, set())} | {("game", game_id) for game_id in holders.get(user_id, set())}
            if ranks and user_id in ranks:
                wanted.add(("rank", ranks[user_id]))
            current = {key for key in available if roles[key] in member.roles}
            add, remove = discord_roles.member_plan(current, wanted & set(names), available)
            try:
                if add:
                    await member.add_roles(*[roles[key] for key in sorted(add, key=str)], reason="LION Website: Rollenabgleich")
                if remove:
                    await member.remove_roles(*[roles[key] for key in sorted(remove, key=str)], reason="LION Website: Rollenabgleich")
                changes += len(add) + len(remove)
            except Exception as exc:  # noqa: BLE001 - eine Person ohne Erfolg hält die anderen nicht auf
                errors += 1
                error = f"{exc}"[:200]
        out = {"changes": changes, "errors": errors, "missing": missing, "missing_games": missing_games, "created": created, "error": error,
               "limited": limited}
        if ranks is not None:
            out["rank_roles"] = {"icons": icons, "missing": [names[key] for key in sorted(roles, key=str) if key[0] == "rank" and roles[key] is None]}
        return out

    async def _ensure_rank_roles(self, guild, roles: dict, names: dict, created: list[str], icons: bool) -> str:
        """Fehlende Löwenrang-Rollen anlegen (Farbe, Icon, wo möglich) und angelegten ohne Icon eines geben."""
        from services import discord_rank_roles

        for rank in discord_rank_roles.RANKS:
            key = ("rank", rank)
            role = roles.get(key)
            icon = discord_rank_roles.icon_png(rank) if icons else None
            try:
                if role is None:
                    extra = {"display_icon": icon} if icon else {}
                    roles[key] = await guild.create_role(name=names[key], colour=discord_rank_roles.role_color(rank),
                                                         reason="LION Website: Löwenrang-Rolle angelegt", **extra)
                    created.append(names[key])
                elif icon and getattr(role, "display_icon", None) is None:
                    await role.edit(display_icon=icon, reason="LION Website: Löwenrang-Icon")
            except Exception as exc:  # noqa: BLE001 - ohne „Rollen verwalten“ legt der Bot nichts an
                return f"Rolle „{names[key]}“ nicht angelegt: {exc}"[:200]
        return ""

    async def _strip_unlinked_ranks(self, guild, roles: dict, links: dict[str, str], budget: int) -> dict:
        """Rang-Rollen bei Personen abnehmen, die nicht verknüpft sind (getrennt, nie verknüpft, von Hand vergeben)."""
        changes = errors = 0
        error = ""
        rank_roles = [role for key, role in sorted(roles.items(), key=lambda pair: str(pair[0])) if key[0] == "rank" and role is not None]
        strays: dict[int, tuple] = {}
        for role in rank_roles:
            for member in getattr(role, "members", None) or []:
                if str(member.id) not in links:
                    strays.setdefault(member.id, (member, []))[1].append(role)
        for member, held in strays.values():
            if changes >= budget:
                break
            try:
                await member.remove_roles(*held, reason="LION Website: Löwenrang nur für verknüpfte Konten")
                changes += len(held)
            except Exception as exc:  # noqa: BLE001
                errors += 1
                error = f"{exc}"[:200]
        return {"changes": changes, "errors": errors, "error": error}


bot = BotRunner()
