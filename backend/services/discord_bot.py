"""Discord-Bot (#302): Aktivität zählen, Mitgliederrollen abgleichen, Befehle beantworten.

Der Bot läuft **im Backend** als Hintergrundaufgabe (Entscheidung des Betreibers vom 22.09.):
Token und Schalter liegen verschlüsselt in ``settings.discord`` (``bot_token``, ``bot_enabled``,
``bot_guild_id``, ``bot_roles``, ``bot_count_messages``) und werden im Admin gepflegt - kein
eigener Container, nichts in der ``.env``. Eine Änderung der Einstellungen startet den Bot neu.

Drei Aufgaben, jede nur für **verknüpfte Konten** (#260, ``platform_links`` mit ``discord``):
- **Zählen:** je Nachricht eines verknüpften Nutzers ``discord_messages_count`` +1 und ein
  Tageszähler - nie der Inhalt. Nicht verknüpfte Konten werden ignoriert, Bots auch. Nachrichten und Minuten im
  Sprachkanal geben XP für den Löwenrang (#2237, ``services/discord_xp.py``).
- **Rollen:** aktives Mitglied ↔ Rolle „Mitglied“, Vorstand (Bereich ``club``) ↔ „Vorstand“,
  Turnierleitung (Bereich ``tournaments``) ↔ „Turnierleitung“. Alle zehn Minuten und auf Knopfdruck;
  der Bot fasst nur die drei eingestellten Rollen an, nie andere.
- **Befehle:** ``/naechstes-event``, ``/turniere`` (offene Anmeldungen), ``/meine-erfolge`` (nur
  verknüpft), ``/status`` (nur Vorstand/System); seit #573 ``/rangliste``, ``/bracket``,
  ``/wer-streamt``, ``/mitglied`` (nur verknüpft) und ``/verknuepfen`` - die Antworten rechnet
  ``services/discord_commands.py``; seit #885 ``/anmelden`` und ``/abmelden`` (nur verknüpft, Antworten in
  ``services/discord_registration.py``, Knöpfe mit Kennung ``tls:...`` über ``RegistrationButton``).
  Jede Antwort sieht nur die fragende Person.

Bricht die Verbindung ab (fehlender Intent im Developer Portal, falscher Token, Netz), steht der
Grund als Klickweg in ``last_error`` (``friendly_bot_error``) und der Scheduler-Job
``discord_bot_watch`` startet den Bot alle fünf Minuten neu (``restart_if_down``), bis es klappt.

Die reine Logik (welche Rollen, was zählt, welcher Text) steht ohne Discord-Bibliothek hier
oben, damit sie sich ohne Netz testen lässt; ``BotRunner`` ist die dünne Schicht um discord.py.

Seit #1420 steht die Laufzeit (``BotRunner``, ``bot``, Einstellungen, Zustand, Text-Bausteine) in
``services/discord_runtime.py`` - ohne Importe aus den Discord-Funktionen, damit diese den Bot holen können, ohne
einen Import-Kreis zu schließen. Hier stehen die Ereignisse und Befehle (``wire``, beim Import angemeldet) und das
Zählen; alle alten Namen bleiben über dieses Modul erreichbar.
"""
from __future__ import annotations

import logging

from database import get_db
from models import now_utc
from services import discord_runtime
from services.discord_runtime import (  # noqa: F401 - die alten Namen bleiben hier erreichbar (#1420)
    ROLE_KEYS,
    bot_settings,
    desired_roles,
    role_diff,
    clean_buttons,
    link_view,
    answer_kwargs,
    command_targets,
    counted_user,
    club_day,
    next_event_text,
    open_tournaments_text,
    achievements_text,
    friendly_bot_error,
    no_guild_text,
    SYNC_TEXTS,
    CHANNEL_TEXTS,
    channel_row,
    sorted_channels,
    status_text,
    linked_discord_ids,
    wanted_roles_by_user,
    record_state,
    read_state,
    confirm_view,
    BotRunner,
    bot,
)
from services.private_fields import private_projection
from services.discord_runtime import dressed

# Bewusster Wiederexport (#1420): diese Namen holen andere Module und Tests weiterhin von hier.
__all__ = [
    "ROLE_KEYS",
    "bot_settings",
    "desired_roles",
    "role_diff",
    "clean_buttons",
    "link_view",
    "answer_kwargs",
    "command_targets",
    "next_event_text",
    "open_tournaments_text",
    "friendly_bot_error",
    "SYNC_TEXTS",
    "CHANNEL_TEXTS",
    "channel_row",
    "sorted_channels",
    "wanted_roles_by_user",
    "BotRunner",
    "bot",
]

logger = logging.getLogger("tls.discord.bot")


def guild_row(guild) -> dict:
    """Ein Server für das Verzeichnis (#624) - Name, Symbol, Mitgliederzahl und was der Bot dort darf."""
    from services.discord_guilds import permission_snapshot

    me = getattr(guild, "me", None)
    icon = getattr(guild, "icon", None)
    return {"guild_id": str(guild.id), "name": str(getattr(guild, "name", "") or ""), "icon_url": str(icon.url) if icon else None,
            "member_count": getattr(guild, "member_count", None),
            "bot_permissions": permission_snapshot(me.guild_permissions) if me is not None else {}}


async def count_message(db, user_id: str, guild_id: str = "", channel_ids: tuple = ()) -> None:
    """Eine Nachricht zählt - Zahl, kein Inhalt (#302)."""
    moment = now_utc()
    now = moment.isoformat()
    await db.users.update_one({"id": user_id}, {"$inc": {"discord_messages_count": 1}, "$set": {"discord_last_message_at": now}})
    await db.discord_activity.update_one({"user_id": user_id, "day": club_day(moment)}, {"$inc": {"count": 1}, "$setOnInsert": {"created_at": now}}, upsert=True)
    # XP (#2237): Betrag, Abstand, Tagesdeckel, Kanäle und Server ohne Wertung stellt der Admin ein.
    try:
        from services import discord_xp
        settings = await db.settings.find_one({"id": "discord"}, {"_id": 0, "activity_xp": 1}) or {}
        cfg = discord_xp.config(settings)
        if discord_xp.counts_here(cfg, guild_id, channel_ids):
            await discord_xp.credit_message(db, user_id, cfg, now=moment)
    except Exception as exc:  # noqa: BLE001 - XP hält keine Zählung auf
        logger.warning("[xp] discord_message für %s nicht gutgeschrieben type=%s", user_id, type(exc).__name__)
    # Erfolge „Discord-Aktiv“ sollen nicht auf den nächtlichen Durchlauf warten (#301: Schlange, je Person einmal).
    from services.achievement_queue import request_evaluation
    await request_evaluation([user_id], "discord_message", sources={"discord", "community"})


def message_channel_ids(channel) -> tuple:
    """Kanal, bei einem Thread sein Oberkanal, und die Kategorie - als Zeichenketten, Fehlendes fällt weg (#2237)."""
    parent = getattr(channel, "parent", None)
    ids = (getattr(channel, "id", None), getattr(channel, "parent_id", None), getattr(channel, "category_id", None),
           getattr(parent, "category_id", None) if parent is not None else None)
    return tuple(dict.fromkeys(str(i) for i in ids if i))


async def handle_message(db, view: dict, guild_id: str, author_id: str, author_is_bot: bool, channel_ids: tuple = ()) -> str | None:
    """Eine Nachricht auf einem Server des Bots (#302, #631): zählt für die Statistik dieses Servers und - bei
    verknüpftem Konto - für die Erfolge der Person. **Ein** Zähler je Person über alle Server. Gibt den Nutzer zurück,
    dem sie zählt; gelesen wird nie, was in der Nachricht steht. Für die Erfolge zählen nur eingeschaltete Server, die
    der Bot nicht verlassen hat (#2338) - die Statistik eines Servers zählt weiter. ``channel_ids``: Kanal, Oberkanal
    eines Threads und Kategorie - für die Kanäle ohne XP-Wertung (#2237)."""
    if not view.get("count_messages") or author_is_bot:
        return None
    user_id = counted_user(author_id, author_is_bot, await linked_discord_ids(db))
    from services import discord_stats
    try:
        await discord_stats.note_message(db, guild_id, user_id)
    except Exception as exc:  # noqa: BLE001 - die Statistik hält das Zählen für die Erfolge nie auf
        logger.warning("[discord-bot] Statistik: %s", type(exc).__name__)
    if not user_id or not await _counts_for_achievements(db, guild_id):
        return None
    await count_message(db, user_id, guild_id, channel_ids)
    return user_id


async def _counts_for_achievements(db, guild_id: str) -> bool:
    from services.discord_guild_store import COLLECTION, _usable

    return _usable(await db[COLLECTION].find_one({"guild_id": str(guild_id)}, {"_id": 0, "enabled": 1, "left_at": 1}))


async def note_guild_member(db, guild_id: str, joined: bool, is_bot: bool = False) -> None:
    """Beitritt oder Austritt für die Statistik des Servers (#631): nur die Zahl; Bots zählen nicht, ein Fehler stört nie."""
    if is_bot:
        return
    from services import discord_stats
    try:
        await discord_stats.note_member(db, guild_id, joined)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[discord-bot] Statistik: %s", type(exc).__name__)


async def _sync_guilds(client, view: dict) -> None:
    """Die Server des Bots ins Verzeichnis (#624) - ein Fehler hier hält den Bot nie auf."""
    from services import discord_guilds

    try:
        await record_state(get_db(), application_id=str(getattr(client, "application_id", "") or ""))
        await discord_guilds.reconcile(get_db(), [guild_row(guild) for guild in client.guilds], configured_main=str(view.get("guild_id") or ""))
    except Exception as exc:  # noqa: BLE001
        logger.warning("[discord-bot] Server-Verzeichnis: %s", type(exc).__name__)


async def modlog(runner, db, guild_id, event: dict | None) -> None:
    """Moderations-Protokoll (#2254): Ereignis in den Kanal des Servers und Maßnahmen in die Akte - stört nie den Bot."""
    from services import discord_modlog

    if not guild_id or not event:
        return
    try:
        result = await discord_modlog.handle(db, str(guild_id), event, runner.send_embed)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[discord-bot] Protokoll: %s", type(exc).__name__)
        return
    if result.get("sent"):
        runner.last_action = f"Protokoll: {discord_modlog.LABELS.get(event['kind'], event['kind'])} ({now_utc().strftime('%H:%M')} UTC)"


def wire(runner, client, tree, view: dict, db) -> None:
    """Ereignisse und Slash-Befehle an einen frischen Client hängen - ``BotRunner._run`` ruft das vor dem Verbinden."""
    import discord
    from discord import app_commands

    @client.event
    async def on_ready():
        runner.connected = True
        guild = client.get_guild(int(view["guild_id"])) if view["guild_id"].isdigit() else (client.guilds[0] if client.guilds else None)
        runner.guild_name = guild.name if guild else ""
        # Kein Server heißt: Rollen und Befehle gehen ins Leere - das steht dann in Worten im Kasten, nicht als Code (#515).
        runner.last_error = "" if guild else no_guild_text(view, client)
        if guild:
            try:
                await runner._cache_channels(guild)
            except Exception as exc:  # noqa: BLE001 - die Kanalliste ist Komfort, kein Muss
                logger.warning("[discord-bot] Kanalliste: %s", exc)
        # Erst das Server-Verzeichnis (#624), dann die Befehle je Server (#630): auf dem Hauptserver und jedem
        # eingeschalteten Unterserver als Server-Befehle - sofort da, ohne die Stunde globaler Befehle.
        await _sync_guilds(client, view)
        synced = await runner.sync_commands()
        if synced.get("registered"):
            runner.last_action = f"verbunden, Befehle auf {len(synced['registered'])} Server(n) registriert ({now_utc().strftime('%H:%M')} UTC)"
        if synced.get("errors"):
            runner.last_error = ("Befehle: " + "; ".join(synced["errors"]))[:300]
        # Die Server-ID merken: das Server-Widget für die Website (#581) braucht sie, auch ohne eingetragene ID.
        await record_state(db, connected=True, guild_name=runner.guild_name, guild_id=str(guild.id) if guild else "", last_error=runner.last_error,
                           last_action=runner.last_action, started_at=now_utc().isoformat())

    # Server-Verzeichnis (#624): beitreten, verlassen, umbenennen - das Verzeichnis zieht nach.
    @client.event
    async def on_guild_join(guild):
        await _sync_guilds(client, view)

    @client.event
    async def on_guild_remove(guild):
        await _sync_guilds(client, view)

    @client.event
    async def on_guild_update(before, after):
        await _sync_guilds(client, view)

    @client.event
    async def on_member_join(member):
        # „Du bist dabei“ (#626): Beitritt merken - nur für verknüpfte Konten.
        from services import discord_guilds
        try:
            await discord_guilds.note_membership(db, str(member.guild.id), str(member.id), True)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[discord-bot] Mitgliedschaft: %s", type(exc).__name__)
        await note_guild_member(db, str(member.guild.id), True, bool(member.bot))
        from services import discord_modlog
        await modlog(runner, db, member.guild.id, discord_modlog.from_join(member))
        # Begrüßung je Server (#2253): im Kanal und/oder als Direktnachricht, wie der Server es will.
        from services import discord_greeting
        try:
            greeted = await discord_greeting.on_join(db, discord_greeting.member_values(member), send_embed=runner.send_embed,
                                                     send_dm=lambda user_id, embed, buttons, guild_id: runner.send_dm(user_id, embed, buttons=buttons, guild_id=guild_id))
        except Exception as exc:  # noqa: BLE001 - ein Beitritt darf nie an der Website scheitern
            logger.warning("[discord-bot] Begrüßung: %s", type(exc).__name__)
            greeted = {}
        if any((greeted.get(key) or {}).get("ok") for key in ("channel", "dm")):
            runner.last_action = f"Begrüßung gesendet ({now_utc().strftime('%H:%M')} UTC)"
        if greeted.get("dm_handled"):
            return
        # Willkommensnachricht (#574): einmal je Person, nur wenn eingeschaltet - ohne Erlaubnis still. Hat der Server
        # die Begrüßung als Direktnachricht an, kommt nur die (oben).
        from services.discord_welcome import greet
        try:
            result = await greet(db, member.id, getattr(member, "display_name", "") or "", is_bot=bool(member.bot))
        except Exception as exc:  # noqa: BLE001 - ein Beitritt darf nie an der Website scheitern
            logger.warning("[discord-bot] Willkommen: %s", type(exc).__name__)
            return
        if result.get("ok"):
            runner.last_action = f"Willkommensnachricht gesendet ({now_utc().strftime('%H:%M')} UTC)"

    @client.event
    async def on_member_remove(member):
        # Austritt (#626): der Status im Mitgliederbereich und der Zähler „Überall dabei“ stimmen sofort.
        from services import discord_guilds
        try:
            await discord_guilds.note_membership(db, str(member.guild.id), str(member.id), False)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[discord-bot] Mitgliedschaft: %s", type(exc).__name__)
        await note_guild_member(db, str(member.guild.id), False, bool(member.bot))
        from services import discord_modlog
        await modlog(runner, db, member.guild.id, discord_modlog.from_leave(member))
        # Abschied (#2253): nur, wo der Server ihn eingeschaltet hat - im Kanal der Begrüßung.
        from services import discord_greeting
        try:
            await discord_greeting.on_leave(db, discord_greeting.member_values(member), send_embed=runner.send_embed)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[discord-bot] Abschied: %s", type(exc).__name__)

    # Moderations-Protokoll (#2254): wer gebannt, gekickt, getimeoutet, Rollen, Kanäle oder Einladungen geändert hat,
    # steht im Audit-Log - der Bot braucht dafür „Audit-Log anzeigen“. Nachrichten: nur Autor, Kanal, Zeit, nie der Inhalt.
    @client.event
    async def on_audit_log_entry_create(entry):
        from services import discord_modlog
        await modlog(runner, db, getattr(getattr(entry, "guild", None), "id", None), discord_modlog.from_audit(entry))

    @client.event
    async def on_raw_message_delete(payload):
        from services import discord_modlog
        await modlog(runner, db, payload.guild_id, discord_modlog.from_raw_delete(payload))

    @client.event
    async def on_raw_message_edit(payload):
        from services import discord_modlog
        await modlog(runner, db, payload.guild_id, discord_modlog.from_raw_edit(payload))

    @client.event
    async def on_member_update(before, after):
        # Spiel-Ränge aus den Rangfragen (#2243): ein höherer Rang wird eine kurze Meldung in Community dieses Servers.
        from services import discord_game_ranks
        before_names = [role.name for role in before.roles]
        after_names = [role.name for role in after.roles]
        if not after.bot and discord_game_ranks.picks(before_names) != discord_game_ranks.picks(after_names):
            try:  # Profil auf der Website: die Ränge gleich an der Verknüpfung nachziehen
                settings = await db.settings.find_one({"id": "discord"}, {"_id": 0, "bot_guild_id": 1}) or {}
                await discord_game_ranks.remember_member(db, str(after.guild.id), str(after.id), after_names, getattr(after.guild, "emojis", None),
                                                         guild_ids=[str(guild.id) for guild in client.guilds],
                                                         main_id=bot_settings(settings)["guild_id"])
            except Exception as exc:  # noqa: BLE001
                logger.warning("[discord-bot] Spiel-Rang fürs Profil: %s", type(exc).__name__)
        try:
            sent = await discord_game_ranks.handle(db, str(after.guild.id), str(after.id), getattr(after, "display_name", "") or "",
                                                   before_names, after_names,
                                                   [emoji.name for emoji in getattr(after.guild, "emojis", None) or []
                                                    if getattr(emoji, "available", True)],
                                                   is_bot=bool(after.bot))
        except Exception as exc:  # noqa: BLE001 - ein Rollenwechsel darf den Bot nie aufhalten
            logger.warning("[discord-bot] Spiel-Rang: %s", type(exc).__name__)
            return
        if any(row.get("ok") for row in sent):
            runner.last_action = f"Spiel-Rang gemeldet ({now_utc().strftime('%H:%M')} UTC)"

    @client.event
    async def on_message(message):
        if message.guild is None:
            return
        # Auf jedem Server des Bots (#631): je Server eine Tageszahl, je Person ein Zähler über alle Server.
        if await handle_message(db, view, str(message.guild.id), str(message.author.id), bool(message.author.bot), message_channel_ids(message.channel)):
            runner.last_action = f"Nachricht gezählt ({now_utc().strftime('%H:%M')} UTC)"

    base_url = ""
    try:
        from services.platform_links import frontend_url
        base_url = frontend_url()
    except Exception:
        base_url = ""

    # Antworten auf Slash-Befehle sieht nur die fragende Person (Wunsch des Betreibers, 25.09.): sie
    # gelten nur ihr, und die Kanäle bleiben frei - was für alle gilt, steht in den gepinnten Einbettungen (#569).
    # Seit #630 je Server: auf einem Spielserver zeigen /turniere, /naechstes-event und /bracket nur dessen Spiele;
    # `spiel:` wählt ein anderes, `alle: True` zeigt alles. Die Antworten rechnet services/discord_commands.py.
    from services import discord_commands

    async def spiele(interaction, current: str):
        return [app_commands.Choice(name=row["name"], value=row["value"]) for row in await discord_commands.game_choices(db, current)]

    @tree.command(name="naechstes-event", description="Wann ist das nächste Event?")
    @app_commands.describe(spiel="Nur Events mit einem Turnier dieses Spiels", alle="Alle Spiele statt nur die dieses Servers")
    @app_commands.autocomplete(spiel=spiele)
    async def naechstes_event(interaction, spiel: str | None = None, alle: bool = False):
        await runner._reply(interaction, lambda: discord_commands.answer_naechstes_event(db, interaction.guild_id, spiel, alle, base_url))

    @tree.command(name="turniere", description="Welche Turnier-Anmeldungen sind offen?")
    @app_commands.describe(spiel="Nur dieses Spiel", alle="Alle Spiele statt nur die dieses Servers")
    @app_commands.autocomplete(spiel=spiele)
    async def turniere(interaction, spiel: str | None = None, alle: bool = False):
        await runner._reply(interaction, lambda: discord_commands.answer_turniere(db, interaction.guild_id, spiel, alle, base_url))

    @tree.command(name="meine-erfolge", description="Deine Erfolge auf der Website (nur mit verknüpftem Konto)")
    async def meine_erfolge(interaction):
        links = await linked_discord_ids(db)
        user_id = links.get(str(interaction.user.id))
        if not user_id:
            await interaction.response.send_message("Dein Discord-Konto ist nicht mit der Website verknüpft – Profil → Socials → „Mit Discord verknüpfen“.", ephemeral=True)
            return
        awards = await db.user_achievements.find({"user_id": user_id}, {"_id": 0, "tier_code": 1, "earned_at": 1}).sort("earned_at", -1).to_list(200)
        tiers = {t["code"]: t async for t in db.achievements.find({"code": {"$in": [a["tier_code"] for a in awards]}}, {"_id": 0, "code": 1, "name": 1, "name_f": 1, "points": 1})}
        # Die Namen in der Form der Person („Schneekönigin“).
        from services import achievement_names
        form = await achievement_names.form_for(db, user_id)
        named = [{"name": achievement_names.name_for(tiers.get(a["tier_code"]), form) or a["tier_code"]} for a in awards]
        points = sum(int(tiers.get(a["tier_code"], {}).get("points") or 0) for a in awards)
        await interaction.response.send_message(achievements_text(named, points), ephemeral=True)

    # Seit #573: die Antworten rechnet services/discord_commands.py; Discord wartet nur drei Sekunden, darum erst
    # „denkt nach“ und dann die Antwort - auch sie nur für die fragende Person.
    @tree.command(name="rangliste", description="Die Top 10 der laufenden Saison")
    async def rangliste(interaction):
        await runner._reply(interaction, lambda: discord_commands.answer_rangliste(db))

    @tree.command(name="bracket", description="Das Bracket eines laufenden Turniers")
    @app_commands.describe(turnier="Welches laufende Turnier")
    async def bracket(interaction, turnier: str | None = None):
        await runner._reply(interaction, lambda: discord_commands.answer_bracket(db, turnier, guild_id=interaction.guild_id))

    @bracket.autocomplete("turnier")
    async def bracket_turniere(interaction, current: str):
        return [app_commands.Choice(name=row["name"], value=row["value"])
                for row in await discord_commands.bracket_choices(db, current, guild_id=interaction.guild_id)]

    @tree.command(name="wer-streamt", description="Wer aus dem Verein gerade live ist")
    async def wer_streamt(interaction):
        await runner._reply(interaction, lambda: discord_commands.answer_wer_streamt(db))

    # Anmeldung im Discord (#885): privat, nur verknüpft, derselbe Dienst wie das Formular. Die Knöpfe tragen ihre
    # Kennung (tls:show|reg|unreg:...), Discord schickt sie mit - so überleben sie einen Neustart des Bots.
    from services import discord_registration

    class RegistrationButton(discord.ui.DynamicItem[discord.ui.Button], template=discord_registration.CUSTOM_ID_PATTERN):
        def __init__(self, button_id: str):
            super().__init__(discord.ui.Button(label="Anmelden", custom_id=button_id, style=discord.ButtonStyle.primary))
            self.button_id = button_id

        @classmethod
        async def from_custom_id(cls, interaction, item, match, /):
            return cls(match.group(0))

        async def callback(self, interaction):
            await runner._reply(interaction, lambda: discord_registration.handle_button(db, interaction.user.id, self.button_id))

    client.add_dynamic_items(RegistrationButton)

    @tree.command(name="anmelden", description="Zu einem Event oder Turnier anmelden (nur mit verknüpftem Konto)")
    @app_commands.describe(auswahl="Welches Event oder Turnier")
    async def anmelden(interaction, auswahl: str | None = None):
        async def produce():
            scope = await discord_commands.server_scope(db, interaction.guild_id)
            return await discord_registration.answer_anmelden(db, interaction.user.id, auswahl, scope.get("games"))
        await runner._reply(interaction, produce)

    @anmelden.autocomplete("auswahl")
    async def anmelden_auswahl(interaction, current: str):
        scope = await discord_commands.server_scope(db, interaction.guild_id)
        return [app_commands.Choice(name=row["name"], value=row["value"])
                for row in await discord_registration.choices(db, interaction.user.id, scope.get("games"), current)]

    @tree.command(name="abmelden", description="Eine Event-Anmeldung zurückziehen (nur mit verknüpftem Konto)")
    @app_commands.describe(auswahl="Welches Event")
    async def abmelden(interaction, auswahl: str | None = None):
        await runner._reply(interaction, lambda: discord_registration.answer_abmelden(db, interaction.user.id, auswahl))

    @abmelden.autocomplete("auswahl")
    async def abmelden_auswahl(interaction, current: str):
        return [app_commands.Choice(name=row["name"], value=row["value"])
                for row in await discord_registration.own_choices(db, interaction.user.id, current)]

    # Tickets (#2252): Knöpfe mit Kennung tls-ticket:<Aktion>:<Ticket> - auch nach einem Neustart. Der Bot liest nicht mit:
    # „Antworten“ öffnet ein Formular, die Antwort landet in der Anfrage auf der Website und als Nachricht im Raum.
    from services import tickets, discord_ticket_rooms
    from services.discord_texts import answer as text_answer

    def ticket_author(interaction) -> str:
        return str(getattr(interaction.user, "display_name", "") or getattr(interaction.user, "name", "") or "")[:80]

    class TicketReplyModal(discord.ui.Modal, title="Antwort im Ticket"):
        text = discord.ui.TextInput(label="Deine Antwort", style=discord.TextStyle.paragraph, min_length=2, max_length=tickets.TEXT_MAX)

        def __init__(self, ticket_id: str):
            super().__init__(timeout=900)
            self.ticket_id = ticket_id

        async def on_submit(self, interaction):
            await runner._reply(interaction, lambda: _ticket_reply(interaction, self.ticket_id, str(self.text.value)))

    async def _ticket_reply(interaction, ticket_id: str, text: str):
        return text_answer(await tickets.handle_reply(db, interaction.user.id, discord_ticket_rooms.member_role_ids(interaction.user),
                                                      interaction.channel_id, ticket_id, text, ticket_author(interaction)))

    class TicketButton(discord.ui.DynamicItem[discord.ui.Button], template=tickets.CUSTOM_ID.pattern):
        def __init__(self, button_id: str):
            super().__init__(discord.ui.Button(label="Ticket", custom_id=button_id, style=discord.ButtonStyle.secondary))
            self.button_id = button_id

        @classmethod
        async def from_custom_id(cls, interaction, item, match, /):
            return cls(match.group(0))

        async def callback(self, interaction):
            role_ids = discord_ticket_rooms.member_role_ids(interaction.user)
            match = tickets.CUSTOM_ID.match(self.button_id)
            if match and match["action"] == "reply":
                # Erst prüfen, dann das Formular - ein Formular muss die erste Antwort auf den Klick sein.
                check = await tickets.check_click(db, interaction.user.id, role_ids, interaction.channel_id, self.button_id)
                if not check["ok"]:
                    await interaction.response.send_message(tickets.TEXTS.get(check["reason"], tickets.TEXTS["unknown_ticket"]), ephemeral=True)
                    return
                await interaction.response.send_modal(TicketReplyModal(match["id"]))
                return

            async def produce():
                return text_answer(await tickets.handle_click(db, interaction.user.id, role_ids, interaction.channel_id, self.button_id,
                                                              ticket_author(interaction)))
            await runner._reply(interaction, produce)

    client.add_dynamic_items(TicketButton)

    class TicketOpenModal(discord.ui.Modal, title="Ticket öffnen"):
        subject = discord.ui.TextInput(label="Betreff", min_length=2, max_length=200)
        message = discord.ui.TextInput(label="Worum geht es?", style=discord.TextStyle.paragraph, min_length=5, max_length=tickets.TEXT_MAX)

        def __init__(self, topic: str):
            super().__init__(timeout=900)
            self.topic = topic

        async def on_submit(self, interaction):
            async def produce():
                return text_answer(await tickets.open_from_discord(db, interaction.user.id, interaction.guild_id, self.topic,
                                                                   str(self.subject.value), str(self.message.value)))
            await runner._reply(interaction, produce)

    async def ticket_themen(interaction, current: str):
        return [app_commands.Choice(name=row["name"], value=row["value"]) for row in await tickets.topic_choices(db, interaction.guild_id, current)]

    @tree.command(name="ticket", description="Ein Ticket an das Team öffnen (nur mit verknüpftem Konto)")
    @app_commands.describe(thema="Worum geht es?")
    @app_commands.autocomplete(thema=ticket_themen)
    async def ticket(interaction, thema: str):
        if not await tickets.user_of_discord(db, interaction.user.id):
            await interaction.response.send_message(tickets.TEXTS["not_linked"], ephemeral=True)
            return
        if thema not in {row["value"] for row in await tickets.topic_choices(db, interaction.guild_id)}:
            await interaction.response.send_message(tickets.TEXTS["no_route"], ephemeral=True)
            return
        await interaction.response.send_modal(TicketOpenModal(thema))

    @tree.command(name="mitglied", description="Dein Stand im Verein (nur mit verknüpftem Konto)")
    async def mitglied(interaction):
        await runner._reply(interaction, lambda: discord_commands.answer_mitglied(db, interaction.user.id, base_url))

    @tree.command(name="verknuepfen", description="Discord-Konto mit der Website verknüpfen")
    async def verknuepfen(interaction):
        await runner._reply(interaction, lambda: discord_commands.answer_verknuepfen(db, interaction.user.id, base_url))

    @tree.command(name="status", description="Bot-Stand (nur Vorstand)")
    async def status(interaction):
        from services.permissions import areas_for
        links = await linked_discord_ids(db)
        user_id = links.get(str(interaction.user.id))
        user = await db.users.find_one({"id": user_id}, private_projection()) if user_id else None
        areas = await areas_for(user, db) if user else set()
        if not ({"club", "system"} & areas):
            await interaction.response.send_message("Nur für den Vorstand.", ephemeral=True)
            return
        state = {**await read_state(db), **runner.status(), "linked_count": len(links)}
        # Je Server (#630): welcher Server das ist, seine Spiele, Kanäle und die letzte Aktualisierung der Einbettungen.
        lines = await discord_commands.server_status_lines(db, interaction.guild_id)
        await interaction.response.send_message("\n".join([status_text(state), *lines]), ephemeral=True)

    # Mitteilung an mehrere Server (#631): erst die Vorschau nur für die fragende Person, gesendet wird mit dem Knopf.
    from services import discord_distribute

    async def verteil_server(interaction, current: str):
        return [app_commands.Choice(name=row["name"], value=row["value"]) for row in await discord_distribute.server_choices(db, current)]

    @tree.command(name="verteilen", description="Eine Mitteilung an die Server des Vereins schicken (nur Turnierleitung und Vorstand)")
    @app_commands.describe(text="Die Mitteilung", ziel="In welchen Kanal – ohne Angabe Community",
                           server="Nur dieser Server – ohne Angabe alle eingeschalteten", titel="Überschrift – ohne Angabe „Mitteilung“")
    @app_commands.choices(ziel=[app_commands.Choice(name=label, value=key) for key, label in discord_distribute.TARGET_CHOICES])
    @app_commands.autocomplete(server=verteil_server)
    async def verteilen(interaction, text: str, ziel: str = "community", server: str | None = None, titel: str | None = None):
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            draft = await discord_distribute.draft_from_discord(
                db, interaction.user.id, text, ziel, server, titel,
                author=str(getattr(interaction.user, "display_name", "") or ""), guild_id=interaction.guild_id)
        except Exception as exc:  # noqa: BLE001 - eine Frage im Discord darf nie im Leeren enden
            logger.warning("[discord-bot] verteilen: %s", type(exc).__name__)
            await interaction.followup.send("Das hat gerade nicht geklappt – versuch es gleich noch einmal.", ephemeral=True)
            return
        if not draft["ok"]:
            await interaction.followup.send(draft["text"], ephemeral=True)
            return

        async def send_now() -> str:
            # Die Berechtigung zählt beim Bestätigen, nicht nur bei der Vorschau (#1045).
            text = await discord_distribute.send_draft(db, interaction.user.id, draft)
            if text != discord_distribute.NOT_STAFF:
                runner.last_action = f"Mitteilung verteilt ({now_utc().strftime('%H:%M')} UTC)"
            return text

        extra = {"view": confirm_view(send_now)} if draft["sendable"] else {}
        content, embed = await dressed(draft["content"], draft["embed"], getattr(interaction, "guild", None))
        await interaction.followup.send(content=content, embed=discord.Embed.from_dict(embed), ephemeral=True, **extra)


async def sync_game_rank_profiles(db, guilds, links: dict[str, str]) -> int:
    """Nach dem Rollenabgleich (#2243): die Spiel-Ränge an den Discord-Verknüpfungen nachziehen."""
    from services import discord_game_ranks

    return await discord_game_ranks.sync_profiles(db, guilds, links)


discord_runtime.register_wiring(wire)
discord_runtime.register_after_role_sync(sync_game_rank_profiles)
