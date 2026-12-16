"""Discord-Aktivität gibt XP (#2237): Nachrichten mit Abstand und Tagesdeckel, Minuten im Sprachkanal, Kanäle und
Server ohne Wertung, nur verknüpfte Konten, Wiener Tag, Vorgaben im Admin - ohne Discord."""
import pathlib
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import discord_bot, discord_xp  # noqa: E402

MAIN, SUB, OFF = "700000000000000001", "700000000000000002", "700000000000000009"
ARCHIVE = "710000000000000001"
VIEW = {"count_messages": True}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def world(db):
    await db.discord_guilds.insert_many([
        {"guild_id": MAIN, "name": "Haupt", "role": "main", "enabled": True},
        {"guild_id": SUB, "name": "Rocket League", "role": "sub", "enabled": True},
        {"guild_id": OFF, "name": "Aus", "role": "sub", "enabled": False},
    ])


async def linked(flow, name: str, discord_id: str) -> dict:
    user = await flow.add_user(name=name)
    await flow.db.platform_links.insert_one({"id": f"l-{name}", "user_id": user["id"], "platform": "discord", "external_id": discord_id})
    return user


async def events(db, user_id: str, source: str) -> list[dict]:
    return await db.xp_events.find({"user_id": user_id, "source": source}, {"_id": 0}).sort("at", 1).to_list(500)


def cfg(**overrides) -> dict:
    return {**discord_xp.config({}), **overrides}


@pytest.mark.asyncio
async def test_three_messages_in_ten_seconds_give_one_xp(flow):
    await world(flow.db)
    anna = await linked(flow, "anna", "501")
    for _ in range(3):
        assert await discord_bot.handle_message(flow.db, VIEW, MAIN, "501", False, (MAIN,)) == anna["id"]
    rows = await events(flow.db, anna["id"], "discord_message")
    assert [row["amount"] for row in rows] == [1], "60 Sekunden Abstand: nur die erste zählt"
    user = await flow.db.users.find_one({"id": anna["id"]}, {"_id": 0, "discord_messages_count": 1})
    assert user["discord_messages_count"] == 3, "für die Erfolge zählt weiter jede Nachricht"
    assert (await flow.db.user_xp.find_one({"user_id": anna["id"]}))["total"] == 1


@pytest.mark.asyncio
async def test_message_gap_and_daily_cap(flow):
    anna = await linked(flow, "anna", "501")
    start = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
    settings = cfg()
    assert await discord_xp.credit_message(flow.db, anna["id"], settings, now=start)
    assert await discord_xp.credit_message(flow.db, anna["id"], settings, now=start + timedelta(seconds=30)) is None
    assert await discord_xp.credit_message(flow.db, anna["id"], settings, now=start + timedelta(seconds=61))
    capped = cfg(message_gap_seconds=0, message_cap=3)
    for second in range(5):
        await discord_xp.credit_message(flow.db, anna["id"], capped, now=start + timedelta(minutes=5, seconds=second))
    rows = await events(flow.db, anna["id"], "discord_message")
    assert len(rows) == 3, "Tagesdeckel 3"
    assert rows[-1]["note"] == discord_xp.CAP_NOTE and all(row["note"] is None for row in rows[:-1]), "der Deckel steht im Verlauf"
    day = await flow.db.discord_activity.find_one({"user_id": anna["id"], "day": "2026-12-15"}, {"_id": 0})
    assert day["xp_messages"] == 3 and set(day) >= {"user_id", "day", "xp_messages", "xp_message_at"}, "nur Zahlen"


@pytest.mark.asyncio
async def test_the_day_is_the_vienna_day(flow):
    anna = await linked(flow, "anna", "501")
    late = datetime(2026, 12, 15, 23, 30, tzinfo=timezone.utc)  # in Wien schon der 16.
    assert await discord_xp.credit_message(flow.db, anna["id"], cfg(), now=late)
    assert await flow.db.discord_activity.find_one({"user_id": anna["id"], "day": "2026-12-16"})


@pytest.mark.asyncio
async def test_thirty_minutes_of_voice_give_six_xp_and_the_cap_holds(flow):
    anna = await linked(flow, "anna", "501")
    start = datetime(2026, 12, 15, 18, 0, tzinfo=timezone.utc)
    for minute in range(30):
        await discord_xp.credit_voice_minute(flow.db, anna["id"], cfg(), now=start + timedelta(minutes=minute))
    rows = await events(flow.db, anna["id"], "discord_voice")
    assert [row["amount"] for row in rows] == [1] * 6, "1 XP je 5 Minuten"
    ben = await linked(flow, "ben", "502")
    for minute in range(20):
        await discord_xp.credit_voice_minute(flow.db, ben["id"], cfg(voice_cap=2), now=start + timedelta(minutes=minute))
    rows = await events(flow.db, ben["id"], "discord_voice")
    assert len(rows) == 2 and rows[-1]["note"] == discord_xp.CAP_NOTE
    day = await flow.db.discord_activity.find_one({"user_id": ben["id"]}, {"_id": 0})
    assert day["voice_minutes"] == 20, "Minuten zählen weiter, XP nicht"


def fake_client():
    def member(discord_id, bot=False):
        return SimpleNamespace(id=int(discord_id), bot=bot)

    talk = SimpleNamespace(id=801, category_id=None, members=[member("501"), member("599"), member("777", bot=True)])
    archived = SimpleNamespace(id=802, category_id=int(ARCHIVE), members=[member("502")])
    afk = SimpleNamespace(id=803, category_id=None, members=[member("503")])
    main = SimpleNamespace(id=int(MAIN), afk_channel=afk, voice_channels=[talk, archived, afk], stage_channels=[])
    sub = SimpleNamespace(id=int(SUB), afk_channel=None, voice_channels=[SimpleNamespace(id=804, category_id=None, members=[member("504")])], stage_channels=[])
    off = SimpleNamespace(id=int(OFF), afk_channel=None, voice_channels=[SimpleNamespace(id=805, category_id=None, members=[member("505")])], stage_channels=[])
    return SimpleNamespace(guilds=[main, sub, off])


@pytest.mark.asyncio
async def test_voice_tick_counts_only_linked_people_in_rated_channels(flow):
    await world(flow.db)
    people = {name: await linked(flow, name, did) for name, did in
              (("anna", "501"), ("ben", "502"), ("cleo", "503"), ("dora", "504"), ("emil", "505"))}
    await flow.db.settings.update_one({"id": "discord"}, {"$set": {"activity_xp": {"excluded_channels": [ARCHIVE], "disabled_guilds": [SUB], "voice_minutes": 1}}}, upsert=True)
    assert await discord_xp.voice_tick(flow.db, fake_client()) == 1
    assert len(await events(flow.db, people["anna"]["id"], "discord_voice")) == 1
    for name in ("ben", "cleo", "dora", "emil"):
        assert await events(flow.db, people[name]["id"], "discord_voice") == [], f"{name}: Archiv, AFK, Server ohne XP, ausgeschaltet"
    assert await flow.db.xp_events.count_documents({}) == 1, "unverknüpfte Konten und Bots erzeugen nichts"
    assert await discord_xp.voice_tick(flow.db, None) == 0, "Bot offline"
    await flow.db.settings.update_one({"id": "discord"}, {"$set": {"bot_count_messages": False}})
    assert await discord_xp.voice_tick(flow.db, fake_client()) == 0, "Zählen aus heißt auch keine Minuten"


@pytest.mark.asyncio
async def test_messages_in_an_archive_or_on_a_server_without_xp_count_but_give_no_xp(flow):
    await world(flow.db)
    anna = await linked(flow, "anna", "501")
    await flow.db.settings.update_one({"id": "discord"}, {"$set": {"activity_xp": {"excluded_channels": [ARCHIVE], "disabled_guilds": [SUB]}}}, upsert=True)
    assert await discord_bot.handle_message(flow.db, VIEW, MAIN, "501", False, ("720000000000000001", ARCHIVE)) == anna["id"]
    assert await discord_bot.handle_message(flow.db, VIEW, SUB, "501", False, ("720000000000000002",)) == anna["id"]
    assert await events(flow.db, anna["id"], "discord_message") == []
    assert (await flow.db.users.find_one({"id": anna["id"]}))["discord_messages_count"] == 2
    assert await discord_bot.handle_message(flow.db, VIEW, MAIN, "599", False, ()) is None, "unverknüpft"
    await flow.db.settings.update_one({"id": "discord"}, {"$set": {"activity_xp.enabled": False}})
    await discord_bot.handle_message(flow.db, VIEW, MAIN, "501", False, ())
    assert await events(flow.db, anna["id"], "discord_message") == [], "ausgeschaltet"


def test_channel_ids_of_a_thread_include_parent_and_category():
    parent = SimpleNamespace(id=11, category_id=12)
    thread = SimpleNamespace(id=10, parent_id=11, parent=parent, category_id=12)
    assert discord_bot.message_channel_ids(thread) == ("10", "11", "12")
    assert discord_bot.message_channel_ids(SimpleNamespace(id=20, category_id=None)) == ("20",)


@pytest.mark.asyncio
async def test_admin_reads_and_changes_the_rules(flow):
    await world(flow.db)
    chef = await flow.add_user(role="club_admin", name="chef")
    flow.act_as(chef)
    data = (await flow.get("/api/settings/discord/activity-xp")).json()
    assert {k: data[k] for k in ("message_xp", "message_cap", "message_gap_seconds", "voice_xp", "voice_minutes", "voice_cap")} == {
        "message_xp": 1, "message_cap": 20, "message_gap_seconds": 60, "voice_xp": 1, "voice_minutes": 5, "voice_cap": 24}
    assert data["enabled"] is True and data["defaults"]["message_cap"] == 20
    assert [g["guild_id"] for g in data["guilds"]] == [MAIN, SUB], "Hauptserver zuerst, ausgeschaltete fehlen"
    bad = await flow.put("/api/settings/discord/activity-xp", json={"message_cap": -1})
    assert bad.status_code == 400
    bad_id = await flow.put("/api/settings/discord/activity-xp", json={"excluded_channels": ["archiv"]})
    assert bad_id.status_code == 400
    saved = (await flow.put("/api/settings/discord/activity-xp", json={"message_cap": 10, "excluded_channels": [ARCHIVE, ARCHIVE], "disabled_guilds": [SUB]})).json()
    assert saved["message_cap"] == 10 and saved["excluded_channels"] == [ARCHIVE] and saved["disabled_guilds"] == [SUB]
    assert saved["voice_cap"] == 24, "nicht Gesendetes bleibt"
    assert await flow.db.audit_logs.find_one({"action": "settings.discord.activity_xp.update"})
    player = await flow.add_user(role="player", name="max")
    flow.act_as(player)
    assert (await flow.get("/api/settings/discord/activity-xp")).status_code == 403
    assert (await flow.put("/api/settings/discord/activity-xp", json={"message_cap": 99})).status_code == 403


def test_config_falls_back_on_broken_values():
    out = discord_xp.config({"activity_xp": {"message_cap": "viel", "voice_minutes": 0, "excluded_channels": ["1", "x", "1"]}})
    assert out["message_cap"] == 20 and out["voice_minutes"] == 1 and out["excluded_channels"] == ["1"]
