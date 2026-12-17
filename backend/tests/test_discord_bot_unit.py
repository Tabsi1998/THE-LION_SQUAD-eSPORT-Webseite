"""Discord-Bot (#302), reine Logik ohne Netz: Rollen je Person, Abgleich nur der drei verwalteten
Rollen, Zählen nur für verknüpfte Konten, Antworttexte der Befehle."""
import asyncio
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from services import discord_bot  # noqa: E402


def test_settings_fall_back_to_defaults_and_never_carry_the_token():
    view = discord_bot.bot_settings({"bot_token": "enc", "bot_enabled": True, "bot_roles": {"member": " Mitglied:in ", "board": ""}})
    assert view == {"enabled": True, "configured": True, "guild_id": "", "roles": {"member": "Mitglied:in", "board": "Vorstand", "tournament": "Turnierleitung"}, "count_messages": True}
    assert discord_bot.bot_settings(None)["configured"] is False
    assert discord_bot.bot_settings({"bot_count_messages": False})["count_messages"] is False


def test_roles_follow_membership_and_areas_and_only_managed_roles_move():
    assert discord_bot.desired_roles(set(), False) == set()
    assert discord_bot.desired_roles(set(), True) == {"member"}
    assert discord_bot.desired_roles({"club", "tournaments"}, True) == {"member", "board", "tournament"}
    assert discord_bot.desired_roles({"tournaments"}, False) == {"tournament"}
    add, remove = discord_bot.role_diff({"member", "board"}, {"member", "tournament"})
    assert (add, remove) == ({"tournament"}, {"board"})
    add, remove = discord_bot.role_diff({"member", "admin"}, set())
    assert (add, remove) == (set(), {"member"}), "fremde Rollen wie „admin“ fasst der Bot nie an"


def test_only_linked_humans_count():
    links = {"123": "u1"}
    assert discord_bot.counted_user("123", False, links) == "u1"
    assert discord_bot.counted_user("123", True, links) is None
    assert discord_bot.counted_user("999", False, links) is None


def test_command_texts():
    assert "kein Event geplant" in discord_bot.next_event_text([])
    text = discord_bot.next_event_text([
        {"name": "Später", "start_date": "2026-12-01T18:00:00+01:00", "slug": "spaeter"},
        {"name": "LAN-Party", "start_date": "2026-10-03T17:00:00+02:00", "slug": "lan", "location": "Vereinsheim", "city": "Telfs"},
    ], "https://lionsquad.at")
    assert text.startswith("**LAN-Party** – Sa 3. Oktober · 17:00 · Vereinsheim, Telfs") and text.endswith("/events/lan")
    assert "keine Turnier-Anmeldung offen" in discord_bot.open_tournaments_text([{"title": "x", "status": "live"}])
    assert "• **Herbst-Cup** – Fr 2. Oktober" in discord_bot.open_tournaments_text([{"title": "Herbst-Cup", "status": "registration_open", "start_date": "2026-10-02T17:00:00+00:00"}])
    assert "Noch kein Erfolg" in discord_bot.achievements_text([], 0)
    assert discord_bot.achievements_text([{"name": "Hallo Welt"}, {"name": "Talker"}], 30) == "Deine Erfolge (2, 30 Punkte): Hallo Welt, Talker"
    status = discord_bot.status_text({"connected": True, "guild_name": "LION", "linked_count": 3, "last_error": "x"})
    assert "Bot: online" in status and "Server: LION" in status and "Letzter Fehler: x" in status


def test_discord_errors_become_click_paths():
    class PrivilegedIntentsRequired(Exception):
        pass

    class LoginFailure(Exception):
        pass

    intents = discord_bot.friendly_bot_error(PrivilegedIntentsRequired("Shard ID None is requesting privileged intents that have not been explicitly enabled"))
    assert "Server Members Intent" in intents and "Save Changes" in intents and "fünf Minuten" in intents
    assert "Reset Token" in discord_bot.friendly_bot_error(LoginFailure("Improper token has been passed."))
    assert discord_bot.friendly_bot_error(RuntimeError("Netz weg")) == "Netz weg"
    assert discord_bot.friendly_bot_error(RuntimeError("")) == "RuntimeError"


def test_no_guild_becomes_a_click_path():
    """#515: statt „no_guild“ steht, was los ist - Server-ID passt nicht, oder der Bot ist auf keinem Server."""
    class Guild:
        def __init__(self, gid, name):
            self.id, self.name = gid, name

    class Client:
        def __init__(self, guilds):
            self.guilds = guilds

    wrong_id = discord_bot.no_guild_text({"guild_id": "999"}, Client([Guild(1, "LION")]))
    assert "999" in wrong_id and "LION (1)" in wrong_id and "Server-ID kopieren" in wrong_id
    nowhere = discord_bot.no_guild_text({"guild_id": ""}, Client([]))
    assert nowhere.startswith("Der Bot ist auf keinem Server") and "URL Generator" in nowhere
    assert "Bot verbinden" in discord_bot.SYNC_TEXTS["offline"]


def test_channel_rows_carry_what_the_bot_may_do_and_writable_ones_come_first():
    """Kanalwahl je Ziel (#566): der Admin sieht je Kanal, ob der Bot dort schreiben und einbetten darf."""
    class Category:
        def __init__(self, name):
            self.name = name

    class Channel:
        def __init__(self, cid, name, category=None, position=0):
            self.id, self.name, self.category, self.position = cid, name, category, position

    class Permissions:
        def __init__(self, view=True, send=True, embed=True, threads=True, in_threads=True):
            self.view_channel, self.send_messages, self.embed_links = view, send, embed
            self.create_public_threads, self.send_messages_in_threads = threads, in_threads

    row = discord_bot.channel_row(Channel(1, "news", Category("Community"), 2), Permissions(embed=False))
    assert row == {"id": "1", "name": "news", "category": "Community", "position": 2, "can_send": True, "can_embed": False, "can_thread": True,
                   "news": False, "can_webhooks": False}

    # Weitergabe (#631): ein Kanal vom Typ Ankündigung, und ob der Bot dort Webhooks verwalten darf.
    class NewsChannel(Channel):
        def is_news(self):
            return True

    allowed = Permissions()
    allowed.manage_webhooks = True
    news = discord_bot.channel_row(NewsChannel(3, "ankündigungen"), allowed)
    assert (news["news"], news["can_webhooks"]) == (True, True)
    assert discord_bot.channel_row(Channel(2, "regeln"), Permissions(send=False))["can_send"] is False
    # Turnier-Threads (#572): öffnen und darin schreiben - beides nötig.
    assert discord_bot.channel_row(Channel(3, "turniere"), Permissions(threads=False))["can_thread"] is False
    assert discord_bot.channel_row(Channel(3, "turniere"), Permissions(in_threads=False))["can_thread"] is False
    rows = discord_bot.sorted_channels([
        {"id": "9", "name": "regeln", "category": "Info", "position": 0, "can_send": False},
        {"id": "2", "name": "news", "category": "Community", "position": 1, "can_send": True},
        {"id": "1", "name": "allgemein", "category": "Community", "position": 0, "can_send": True},
    ])
    assert [row["name"] for row in rows] == ["allgemein", "news", "regeln"]
    assert "Kanal-ID" in discord_bot.CHANNEL_TEXTS["offline"]


def test_link_buttons_are_cleaned_and_become_link_components():
    """Link-Knöpfe (#573): nur http(s), jede Adresse einmal, höchstens fünf - als Discord-Link-Knöpfe ohne Rückruf."""
    rows = discord_bot.clean_buttons([{"label": "Bracket", "url": "https://x/b"}, {"label": "doppelt", "url": "https://x/b"}, {"label": "", "url": "https://x/c"},
                                      {"label": "relativ", "url": "/x"}, None, *({"label": f"K{i}", "url": f"https://x/{i}"} for i in range(9))])
    assert [row["label"] for row in rows] == ["Bracket", "K0", "K1", "K2", "K3"]
    assert discord_bot.link_view([]) is None and discord_bot.link_view(None) is None

    async def build():
        return discord_bot.link_view([{"label": "Bracket ansehen", "url": "https://lionsquad.at/tournaments/cup/bracket"}])

    view = asyncio.run(build())
    [button] = view.children
    assert button.url == "https://lionsquad.at/tournaments/cup/bracket" and button.label == "Bracket ansehen" and button.style.name == "link"


def test_callback_buttons_keep_their_id_and_style():
    """Anmelden im Discord (#885): Knöpfe mit Kennung statt Adresse - jede Kennung einmal, Stil wie angegeben, neben Link-Knöpfen."""
    rows = discord_bot.clean_buttons([{"label": "Anmelden", "custom_id": "tls:show:event:e1", "style": "primary"},
                                      {"label": "nochmal", "custom_id": "tls:show:event:e1"}, {"label": "", "custom_id": "tls:reg:event:e1"},
                                      {"label": "zu lang", "custom_id": "x" * 101}, {"label": "Event ansehen", "url": "https://x/e"}])
    assert rows == [{"label": "Anmelden", "custom_id": "tls:show:event:e1", "style": "primary"}, {"label": "Event ansehen", "url": "https://x/e"}]

    async def build():
        return discord_bot.link_view([{"label": "Verbindlich anmelden", "custom_id": "tls:reg:event:e1", "style": "success"},
                                      {"label": "Abmelden", "custom_id": "tls:unreg:event:e1", "style": "danger"},
                                      {"label": "Auf der Website", "url": "https://lionsquad.at/events/lan"}])

    view = asyncio.run(build())
    first, second, third = view.children
    assert (first.custom_id, first.style.name, first.url) == ("tls:reg:event:e1", "success", None)
    assert (second.custom_id, second.style.name) == ("tls:unreg:event:e1", "danger")
    assert third.style.name == "link" and third.url == "https://lionsquad.at/events/lan"


def test_the_runtime_gets_events_and_commands_from_discord_bot():
    """#1420: Die Laufzeit (discord_runtime) kennt die Funktionen nicht - discord_bot hängt Ereignisse und Befehle an,
    sobald ein Client entsteht. Geprüft ohne Netz an einem echten, nicht verbundenen Client."""
    import discord
    from discord import app_commands

    from services import discord_runtime

    assert discord_runtime.wiring() is discord_bot.wire and discord_bot.bot is discord_runtime.bot

    async def wire_once():
        client = discord.Client(intents=discord.Intents.default())
        tree = app_commands.CommandTree(client)
        discord_bot.wire(discord_runtime.BotRunner(), client, tree, {"guild_id": "", "count_messages": True}, db=None)
        names = sorted(command.name for command in tree.get_commands())
        events = [name for name in ("on_ready", "on_guild_join", "on_member_join", "on_member_remove", "on_message") if hasattr(client, name)]
        await client.close()
        return names, events

    names, events = asyncio.run(wire_once())
    assert names == ["abmelden", "anmelden", "bracket", "meine-erfolge", "mitglied", "naechstes-event", "rangliste", "status",
                     "ticket", "turniere", "verknuepfen", "verteilen", "wer-streamt"]
    assert events == ["on_ready", "on_guild_join", "on_member_join", "on_member_remove", "on_message"]
