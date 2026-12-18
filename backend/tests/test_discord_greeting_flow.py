"""Begrüßung je Server (#2253, MEE6 ablösen Teil 2): der Webseiten-Bot begrüßt im gewählten Kanal, per Direktnachricht
oder beides - als Karte im Vereinsstil mit eigenem Text je Server. Niemand wird gepingt, Bots nie, wer binnen zehn
Minuten wiederkommt, nicht doppelt; verknüpfte Konten sehen Löwenrang und Vereinsrolle statt „Konto verknüpfen“."""
import pathlib
import sys
from types import SimpleNamespace as NS

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import discord_bot, discord_design, discord_greeting, discord_guilds, discord_welcome  # noqa: E402

MAIN = "500000000000000001"
SUB = "500000000000000002"
HALL = "100000000000000088"
NEWCOMER = "300000000000000001"
ADMIN_DISCORD = "300000000000000009"
ALL = {key: True for key, _, _ in discord_guilds.PERMISSIONS}


def seen(guild_id, name):
    return {"guild_id": guild_id, "name": name, "icon_url": None, "member_count": 1233, "bot_permissions": dict(ALL)}


def member(guild_id=MAIN, discord_id=NEWCOMER, name="Neu*ling", bot=False, server="Haupt", count=1234):
    return {"id": discord_id, "name": name, "bot": bot, "guild_id": guild_id, "server": server, "count": count,
            "avatar": "https://cdn.discordapp.com/avatars/1/a.png"}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


class Bot:
    def __init__(self, answer=None):
        self.channel, self.dms = [], []
        self.answer = answer or {"ok": True, "message_id": "1"}

    async def send_embed(self, channel_id, embed, buttons=None):
        self.channel.append({"channel_id": channel_id, "embed": embed, "buttons": buttons})
        return dict(self.answer)

    async def send_dm(self, user_id, embed, buttons=None, guild_id=None):
        self.dms.append({"to": user_id, "embed": embed, "buttons": buttons, "guild_id": guild_id})
        return dict(self.answer)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


async def servers(db):
    await discord_guilds.reconcile(db, [seen(MAIN, "Haupt"), seen(SUB, "CoD")], configured_main=MAIN)
    await discord_guilds.update_guild(db, SUB, {"enabled": True})


async def join(db, fake, mem, **kwargs):
    return await discord_greeting.on_join(db, member(**kwargs), send_embed=fake.send_embed, send_dm=fake.send_dm, mem=mem)


def test_settings_default_off_and_checked():
    cfg = discord_greeting.config({})
    assert (cfg["channel"], cfg["dm"], cfg["farewell"], cfg["channel_id"]) == (False, False, False, None)
    assert cfg["text"] == discord_greeting.DEFAULT_TEXT and cfg["custom_text"] is False
    patched = discord_greeting.checked_patch({}, {"channel": True, "channel_id": HALL, "text": "Hallo {user} {emoji:loewe}"})
    assert patched["channel"] is True and patched["channel_id"] == HALL and patched["dm"] is False
    again = discord_greeting.checked_patch({"greeting": patched}, {"dm": True})
    assert again["channel"] is True and again["dm"] is True and again["text"] == "Hallo {user} {emoji:loewe}", "nur der genannte Schalter ändert sich"
    assert discord_greeting.checked_patch({"greeting": again}, {"text": ""})["text"] == "", "leer heißt Standard"
    with pytest.raises(discord_greeting.GreetingError, match="Kanal wählen"):
        discord_greeting.checked_patch({}, {"farewell": True})
    with pytest.raises(discord_greeting.GreetingError, match="Kanal-ID"):
        discord_greeting.checked_patch({}, {"channel_id": "abc"})
    with pytest.raises(discord_greeting.GreetingError, match="@everyone"):
        discord_greeting.checked_patch({}, {"text": "Hallo @everyone"})
    with pytest.raises(discord_greeting.GreetingError, match="Rudel"):
        discord_greeting.checked_patch({}, {"text": "Willkommen im Rudel"})
    with pytest.raises(discord_greeting.GreetingError, match="Zeichen"):
        discord_greeting.checked_patch({}, {"text": "x" * (discord_greeting.MAX_TEXT + 1)})
    with pytest.raises(discord_greeting.GreetingError):
        discord_greeting.checked_patch({}, {"everything": True})


def test_both_cards_are_valid_design_templates():
    for kind in (discord_greeting.WELCOME, discord_greeting.FAREWELL):
        assert discord_design.validate(kind, discord_design.default_template(kind)) == []


@pytest.mark.asyncio
async def test_channel_card_without_ping_and_with_link_hint(flow):
    db = flow.db
    await servers(db)
    await discord_guilds.update_guild(db, MAIN, {"greeting": {"channel": True, "channel_id": HALL,
                                                              "text": "Hallo {user}, auf {server} bist du Nr. {anzahl}! {emoji:loewe}"}})
    fake, mem = Bot(), discord_greeting.Memory(Clock())
    result = await join(db, fake, mem)
    assert result["channel"]["ok"] is True and result["dm"] is None and result["dm_handled"] is False
    assert len(fake.channel) == 1 and fake.dms == []
    sent = fake.channel[0]
    embed = sent["embed"]
    assert sent["channel_id"] == HALL
    assert embed["title"] == "Willkommen, Neu*ling!"
    assert embed["description"].startswith(f"Hallo <@{NEWCOMER}>, auf Haupt bist du Nr. 1.234! {{emoji:loewe}}"), \
        "Erwähnung nur in der Karte; das Emoji setzt der Versand je Server ein"
    assert embed["thumbnail"]["url"].startswith("https://cdn.discordapp.com/")
    fields = {field["name"]: field["value"] for field in embed["fields"]}
    assert fields["Mitglied Nr."] == "1.234"
    assert "customize-community" in fields["So geht's los"] and "Verknüpfe" in fields["So geht's los"]
    assert [button["label"] for button in sent["buttons"]] == ["Kanäle & Rollen", "Konto verknüpfen"]
    assert sent["buttons"][0]["url"] == f"https://discord.com/channels/{MAIN}/customize-community"
    assert "@everyone" not in str(embed) and "content" not in sent


@pytest.mark.asyncio
async def test_linked_account_sees_rank_and_club_role_instead_of_link_hint(flow):
    db = flow.db
    await servers(db)
    await discord_guilds.update_guild(db, SUB, {"greeting": {"dm": True}})
    user = await flow.add_user(name="paula")
    await db.platform_links.insert_one({"user_id": user["id"], "platform": "discord", "external_id": NEWCOMER})
    await db.user_xp.insert_one({"user_id": user["id"], "level": 25})
    await db.memberships.insert_one({"user_id": user["id"], "member_status": "active"})
    fake, mem = Bot(), discord_greeting.Memory(Clock())
    result = await join(db, fake, mem, guild_id=SUB, server="CoD")
    assert result["dm"]["ok"] is True and result["dm_handled"] is True and fake.channel == []
    dm = fake.dms[0]
    assert dm["to"] == NEWCOMER and dm["guild_id"] == SUB, "Emojis des Servers, auf dem die Person ankam"
    hint = {field["name"]: field["value"] for field in dm["embed"]["fields"]}["So geht's los"]
    assert "Löwenrang {emoji:rang_06_goldmaehne} **Goldmähne**" in hint and "Vereinsrolle **Mitglied**" in hint
    assert "Verknüpfe" not in hint
    assert [button["label"] for button in dm["buttons"]] == ["Kanäle & Rollen", "Mein Profil"]
    assert "<@" not in dm["embed"]["description"], "in der Direktnachricht steht der Name, keine Erwähnung"

    await discord_guilds.update_guild(db, SUB, {"greeting": {"channel": True, "channel_id": HALL}})
    from services.discord_rank_ups import PRIVACY_FIELD
    await db.users.update_one({"id": user["id"]}, {"$set": {PRIVACY_FIELD: False}})
    await join(db, fake, discord_greeting.Memory(Clock()), guild_id=SUB, server="CoD")
    public = {field["name"]: field["value"] for field in fake.channel[0]["embed"]["fields"]}["So geht's los"]
    private = {field["name"]: field["value"] for field in fake.dms[1]["embed"]["fields"]}["So geht's los"]
    assert "Löwenrang" not in public and "Vereinsrolle **Mitglied**" in public, "im Kanal ohne Löwenrang, wenn abgewählt"
    assert "Goldmähne" in private, "die eigene Direktnachricht zeigt ihn"


@pytest.mark.asyncio
async def test_no_bots_no_double_greeting_within_ten_minutes_and_off_servers_stay_quiet(flow):
    db = flow.db
    await servers(db)
    await discord_guilds.update_guild(db, MAIN, {"greeting": {"channel": True, "dm": True, "channel_id": HALL}})
    clock = Clock()
    fake, mem = Bot(), discord_greeting.Memory(clock)
    assert (await join(db, fake, mem, bot=True))["reason"] == "bot_account"
    await join(db, fake, mem)
    clock.now += 300
    again = await join(db, fake, mem)
    assert again["reason"] == "recently_greeted" and again["dm_handled"] is True, "auch die alte Willkommens-DM bleibt aus"
    assert len(fake.channel) == 1 and len(fake.dms) == 1
    clock.now += 301
    await join(db, fake, mem)
    assert len(fake.channel) == 2, "nach zehn Minuten wieder"
    quiet = await join(db, fake, mem, guild_id=SUB, discord_id="300000000000000002")
    assert quiet["reason"] == "disabled" and quiet["dm_handled"] is False
    await discord_guilds.update_guild(db, SUB, {"greeting": {"channel": True, "channel_id": HALL}, "enabled": False})
    assert (await join(db, fake, mem, guild_id=SUB, discord_id="300000000000000003"))["reason"] == "server_off"


@pytest.mark.asyncio
async def test_farewell_only_when_on_once_in_ten_minutes(flow):
    db = flow.db
    await servers(db)
    clock = Clock()
    fake, mem = Bot(), discord_greeting.Memory(clock)
    leave = discord_greeting.on_leave
    await discord_guilds.update_guild(db, MAIN, {"greeting": {"channel": True, "channel_id": HALL}})
    assert (await leave(db, member(), send_embed=fake.send_embed, mem=mem))["reason"] == "disabled"
    await discord_guilds.update_guild(db, MAIN, {"greeting": {"farewell": True, "farewell_text": "Tschüss {user} von {server}"}})
    assert (await leave(db, member(), send_embed=fake.send_embed, mem=mem))["ok"] is True
    assert (await leave(db, member(), send_embed=fake.send_embed, mem=mem))["reason"] == "recently_said"
    embed = fake.channel[0]["embed"]
    assert embed["description"] == "Tschüss **Neu\\*ling** von Haupt", "Name als Text, Markdown entschärft, kein Ping"
    assert "1.234 Mitglieder" in embed["footer"]["text"] and fake.channel[0]["buttons"] == []


@pytest.mark.asyncio
async def test_admin_saves_previews_and_sends_to_self(flow, monkeypatch):
    db = flow.db
    await servers(db)
    admin = await flow.add_user(role="club_admin", name="admin")
    flow.act_as(admin)
    saved = await flow.patch(f"/api/settings/discord/guilds/{SUB}", json={"greeting": {"channel": True, "channel_id": HALL}})
    assert saved.status_code == 200 and saved.json()["greeting"]["channel_id"] == HALL
    assert (await flow.patch(f"/api/settings/discord/guilds/{SUB}", json={"greeting": {"text": "@here"}})).status_code == 400
    listing = (await flow.get("/api/settings/discord/guilds")).json()["guilds"]
    sub = next(row for row in listing if row["guild_id"] == SUB)
    assert sub["greeting"]["channel"] is True and sub["greeting"]["default_text"] == discord_greeting.DEFAULT_TEXT

    preview = (await flow.post(f"/api/settings/discord/guilds/{SUB}/greeting/preview", json={"text": "Hey {user} auf {server}"})).json()
    assert preview["embed"]["description"].startswith("Hey @Paula auf CoD") and "Verknüpfe" in str(preview["embed"]["fields"])
    linked = (await flow.post(f"/api/settings/discord/guilds/{SUB}/greeting/preview", json={"linked": True})).json()
    assert "Goldmähne" in str(linked["embed"]["fields"])
    farewell = (await flow.post(f"/api/settings/discord/guilds/{SUB}/greeting/preview", json={"kind": "farewell"})).json()
    assert farewell["embed"]["description"] == "**Paula** hat CoD verlassen. Bis bald!"
    assert (await flow.post(f"/api/settings/discord/guilds/{SUB}/greeting/preview", json={"kind": "x"})).status_code == 400
    assert (await flow.post("/api/settings/discord/guilds/1/greeting/preview", json={})).status_code == 404

    from services import discord_runtime
    fake = Bot()
    monkeypatch.setattr(discord_runtime.bot, "send_dm", fake.send_dm)
    missing = (await flow.post(f"/api/settings/discord/guilds/{SUB}/greeting/test", json={})).json()
    assert missing["ok"] is False and missing["reason"] == "not_linked" and fake.dms == []
    await db.platform_links.insert_one({"user_id": admin["id"], "platform": "discord", "external_id": ADMIN_DISCORD})
    sent = (await flow.post(f"/api/settings/discord/guilds/{SUB}/greeting/test", json={"text": "Test {name}"})).json()
    assert sent == {"ok": True} and fake.dms[0]["to"] == ADMIN_DISCORD and fake.dms[0]["guild_id"] == SUB

    flow.act_as(await flow.add_user(role="player", name="paula"))
    assert (await flow.post(f"/api/settings/discord/guilds/{SUB}/greeting/preview", json={})).status_code == 403


@pytest.mark.asyncio
async def test_bot_join_uses_server_dm_instead_of_the_old_welcome(flow, monkeypatch):
    """Hat der Server die Begrüßung als DM an, kommt die alte Willkommens-DM (#574) nicht zusätzlich."""
    db = flow.db
    await servers(db)
    await discord_guilds.update_guild(db, MAIN, {"greeting": {"dm": True}})
    old = []

    async def old_greet(*args, **kwargs):
        old.append(args)
        return {"ok": True}

    monkeypatch.setattr(discord_welcome, "greet", old_greet)
    monkeypatch.setattr(discord_greeting, "memory", discord_greeting.Memory(Clock()))
    import discord
    from discord import app_commands

    fake = Bot()
    client = discord.Client(intents=discord.Intents.default())
    runner = NS(send_embed=fake.send_embed, send_dm=fake.send_dm, last_action="", connected=True)
    discord_bot.wire(runner, client, app_commands.CommandTree(client), {"guild_id": MAIN, "count_messages": True}, db)
    events = {"on_member_join": client.on_member_join}
    guild = NS(id=int(MAIN), name="Haupt", member_count=50)
    await events["on_member_join"](NS(id=int(NEWCOMER), display_name="Neu", name="neu", bot=False, guild=guild,
                                      display_avatar=NS(url="https://cdn.discordapp.com/a.png"), created_at=None))
    assert len(fake.dms) == 1 and old == [], "nur die Begrüßung des Servers"
    await discord_guilds.update_guild(db, MAIN, {"greeting": {"dm": False}})
    await events["on_member_join"](NS(id=int(ADMIN_DISCORD), display_name="Zwei", name="zwei", bot=False, guild=guild,
                                      display_avatar=None, created_at=None))
    assert len(old) == 1, "ohne Server-DM wie bisher die alte Willkommens-DM"
    await client.close()
