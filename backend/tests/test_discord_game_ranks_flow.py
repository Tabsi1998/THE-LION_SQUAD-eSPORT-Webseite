"""Spiel-Ränge aus den Rangfragen (#2243): ein höherer Rang am Server wird eine kurze Meldung in Community dieses
Servers - mit Rang-Emoji (Top 2 animiert), ohne Ping, je Server einschaltbar; ein tieferer Rang meldet nichts."""
import pathlib
import sys
from types import SimpleNamespace

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import discord_bot, discord_design, discord_emojis, discord_game_ranks as ranks, discord_guilds  # noqa: E402

MAIN, SUB = "600000000000000001", "600000000000000002"
COMMUNITY, SUB_COMMUNITY = "100000000000000001", "100000000000000009"
TOKEN = "test" * 6 + ".fake." + "token" * 8
EMOJIS = ["V_Rank_Gold", "V_Rank_Immortal", "V_Rank_Immortal_anim", "V_Rank_Radiant", "V_Rank_Radiant_anim", "al_rank_master",
          "al_rank_predator_anim", "RL_Rank_Grand_Champion", "CS2_Rank_30000_anim", "LoL_Rank_Gold"]


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


class FakeBot:
    def __init__(self):
        self.posted: list[dict] = []

    async def send_embed(self, channel_id, embed, buttons=None, *, content=None, mention_role_ids=None, sticker_names=None):
        self.posted.append({"channel_id": channel_id, "embed": embed, "content": content, "mentions": mention_role_ids})
        return {"ok": True, "message_id": f"9000000000000000{len(self.posted):02d}", "channel_id": channel_id}


@pytest.fixture
def bot(monkeypatch):
    fake = FakeBot()

    async def fake_apply():
        return True

    monkeypatch.setattr(discord_bot.bot, "send_embed", fake.send_embed)
    monkeypatch.setattr(discord_bot.bot, "apply_settings", fake_apply)
    return fake


async def setup(flow, *, main_on=True, sub_on=False):
    admin = await flow.add_user(role="superadmin", name="admin")
    flow.act_as(admin)
    response = await flow.put("/api/settings/discord", json={"bot_token": TOKEN, "bot_enabled": True, "channels": {"community": COMMUNITY}})
    assert response.status_code == 200, response.text
    await flow.db.discord_guilds.insert_many([
        {"guild_id": MAIN, "name": "Haupt", "role": "main", "enabled": True, "left_at": None, "channels": {"community": COMMUNITY}},
        {"guild_id": SUB, "name": "Unter", "role": "sub", "enabled": True, "left_at": None, "channels": {"community": SUB_COMMUNITY}},
    ])
    for guild_id, on in ((MAIN, main_on), (SUB, sub_on)):
        if on:
            response = await flow.patch(f"/api/settings/discord/guilds/{guild_id}", json={"game_rank_posts": True})
            assert response.status_code == 200, response.text
    return admin


async def change(flow, before, after, *, guild=MAIN, member="700000000000000001", name="Paula", mem=None, is_bot=False):
    return await ranks.handle(flow.db, guild, member, name, before, after, EMOJIS, is_bot=is_bot, mem=mem or ranks.Memory())


# ---------------------------------------------------------------- Erkennen und Emoji

def test_rank_roles_are_recognised_by_the_naming_scheme():
    assert ranks.parse_role("V_Radiant Rang").rank == "Radiant"
    assert ranks.parse_role("R6_Champion Rang").game.name == "Rainbow Six"
    assert ranks.parse_role("CS2_Premier 30.000+ Rang").rank == "Premier 30.000+"
    assert ranks.parse_role("RL_Grand-Champion Rang").rank == "Grand Champion"
    assert ranks.parse_role("AL_Apex Predator Rang").top is True
    assert ranks.parse_role("TFT_Challenger Rang").top and ranks.parse_role("TFT_Grandmaster Rang").top
    assert not ranks.parse_role("TFT_Master Rang").top
    for other in ("Mitglied", "V_Unbekannt Rang", "XY_Gold Rang", "rang_06_goldmaehne", "Valorant", "CoD_MP_Diamond Rang", None):
        assert ranks.parse_role(other) is None, other


def test_top_two_get_the_animated_emoji_others_the_static_one():
    radiant, gold = ranks.parse_role("V_Radiant Rang"), ranks.parse_role("V_Gold Rang")
    assert ranks.emoji_name(radiant, EMOJIS) == "V_Rank_Radiant_anim"
    assert ranks.emoji_name(ranks.parse_role("V_Immortal Rang"), EMOJIS) == "V_Rank_Immortal_anim"
    assert ranks.emoji_name(gold, EMOJIS) == "V_Rank_Gold"
    assert ranks.emoji_name(radiant, ["V_Rank_Radiant"]) == "V_Rank_Radiant", "ohne Glanz-Fassung die statische"
    assert ranks.emoji_name(ranks.parse_role("AL_Master Rang"), EMOJIS) == "al_rank_master"
    assert ranks.emoji_name(ranks.parse_role("AL_Apex Predator Rang"), EMOJIS) == "al_rank_predator_anim"
    assert ranks.emoji_name(ranks.parse_role("RL_Grand-Champion Rang"), EMOJIS) == "RL_Rank_Grand_Champion"
    assert ranks.emoji_name(ranks.parse_role("CS2_Premier 30.000+ Rang"), EMOJIS) == "CS2_Rank_30000_anim"
    assert ranks.emoji_name(ranks.parse_role("TFT_Gold Rang"), EMOJIS) == "", "LoL-Emoji zählt nicht für TFT"
    assert ranks.emoji_name(ranks.parse_role("V_Silver Rang"), EMOJIS) == ""


def test_only_a_higher_rank_is_announced():
    mem = ranks.Memory()
    assert [p.rank for p in ranks.announcements(MAIN, "1", ["Mitglied"], ["Mitglied", "V_Gold Rang"], mem)] == ["Gold"], "erste Wahl"
    assert ranks.announcements(MAIN, "1", ["V_Gold Rang"], ["V_Silver Rang"], mem) == [], "nach unten still"
    assert [p.rank for p in ranks.announcements(MAIN, "1", ["V_Silver Rang"], ["V_Diamond Rang"], mem)] == ["Diamond"]
    # Abwahl und neue Wahl als zwei Wechsel: der abgewählte Rang zählt als bisheriger.
    assert ranks.announcements(MAIN, "1", ["V_Diamond Rang"], [], mem) == []
    assert ranks.announcements(MAIN, "1", [], ["V_Bronze Rang"], mem) == []
    # Andere Person, anderer Server: eigenes Gedächtnis.
    assert [p.rank for p in ranks.announcements(SUB, "1", [], ["V_Bronze Rang"], mem)] == ["Bronze"]


def test_memory_forgets_a_drop_after_ten_minutes():
    now = [1000.0]
    mem = ranks.Memory(clock=lambda: now[0])
    ranks.announcements(MAIN, "1", ["V_Diamond Rang"], [], mem)
    now[0] += ranks.RECENT + 1
    assert [p.rank for p in ranks.announcements(MAIN, "1", [], ["V_Bronze Rang"], mem)] == ["Bronze"]


# ---------------------------------------------------------------- Ablauf

@pytest.mark.asyncio
async def test_a_new_rank_goes_to_community_of_that_server_with_emoji_and_no_ping(flow, bot):
    await setup(flow)
    sent = await change(flow, ["Mitglied", "V_Immortal Rang"], ["Mitglied", "V_Radiant Rang"])
    assert [row["ok"] for row in sent] == [True]
    assert len(bot.posted) == 1
    post = bot.posted[0]
    assert post["channel_id"] == COMMUNITY
    assert post["embed"]["description"] == "{emoji:V_Rank_Radiant_anim} **Paula** ist jetzt **Valorant Radiant**!"
    assert not post["mentions"] and "<@" not in str(post), "niemand wird gepingt"
    log = await flow.db.email_logs.find_one({"event_key": ranks.EVENT_KEY}, {"_id": 0})
    assert log["status"] == "sent" and log["guild_id"] == MAIN


@pytest.mark.asyncio
async def test_switched_off_per_server_by_default(flow, bot):
    await setup(flow, main_on=False, sub_on=False)
    assert await change(flow, [], ["V_Radiant Rang"]) == []
    assert await change(flow, [], ["V_Radiant Rang"], guild=SUB) == []
    assert bot.posted == []


@pytest.mark.asyncio
async def test_sub_server_posts_into_its_own_community(flow, bot):
    await setup(flow, main_on=False, sub_on=True)
    await change(flow, [], ["R6_Champion Rang"], guild=SUB)
    assert [post["channel_id"] for post in bot.posted] == [SUB_COMMUNITY]
    assert "**Rainbow Six Champion**" in bot.posted[0]["embed"]["description"]
    assert await change(flow, [], ["R6_Champion Rang"]) == [], "der Hauptserver ist aus"


@pytest.mark.asyncio
async def test_a_switched_off_sub_server_gets_nothing_even_with_the_flag(flow, bot):
    await setup(flow, sub_on=True)
    await flow.db.discord_guilds.update_one({"guild_id": SUB}, {"$set": {"enabled": False}})
    assert await change(flow, [], ["R6_Champion Rang"], guild=SUB) == []
    assert bot.posted == []


@pytest.mark.asyncio
async def test_downgrades_bots_and_other_roles_say_nothing(flow, bot):
    await setup(flow)
    assert await change(flow, ["V_Radiant Rang"], ["V_Gold Rang"]) == []
    assert await change(flow, [], ["V_Radiant Rang"], is_bot=True) == []
    assert await change(flow, [], ["Valorant", "Mitglied"]) == []
    assert bot.posted == []


@pytest.mark.asyncio
async def test_back_and_forth_announces_a_rank_only_once_a_day(flow, bot):
    await setup(flow)
    mem = ranks.Memory()
    await change(flow, [], ["V_Gold Rang"], mem=mem)
    await change(flow, ["V_Gold Rang"], ["V_Silver Rang"], mem=mem)
    await change(flow, ["V_Silver Rang"], ["V_Gold Rang"], mem=mem)
    assert len(bot.posted) == 1


@pytest.mark.asyncio
async def test_name_is_plain_text_and_without_emoji_the_line_stands_alone(flow, bot):
    await setup(flow)
    await ranks.handle(flow.db, MAIN, "1", "**@everyone** {emoji:x}", [], ["V_Silver Rang"], EMOJIS, mem=ranks.Memory())
    description = bot.posted[0]["embed"]["description"]
    assert description.startswith("{emoji:") is False, "kein Silber-Emoji am Server"
    assert "\\*\\*" in description and "@​everyone" in description and "{emoji:x}" not in description


@pytest.mark.asyncio
async def test_template_is_editable_in_the_design(flow, bot):
    await setup(flow)
    template = {**discord_design.default_template(ranks.KIND), "description": "{rang_emoji} GG {name} – {spiel}: {rang}"}
    response = await flow.put(f"/api/settings/discord/design/{ranks.KIND}", json={"template": template})
    assert response.status_code == 200, response.text
    await change(flow, [], ["LoL_Gold Rang"])
    assert bot.posted[0]["embed"]["description"] == "{emoji:LoL_Rank_Gold} GG Paula – League of Legends: Gold"


@pytest.mark.asyncio
async def test_server_switch_is_saved_on_main_and_sub(flow, bot):
    await setup(flow, main_on=True, sub_on=True)
    rows = {row["guild_id"]: row for row in await discord_guilds.list_guilds(flow.db)}
    assert rows[MAIN]["game_rank_posts"] is True and rows[SUB]["game_rank_posts"] is True
    await discord_guilds.update_guild(flow.db, MAIN, {"game_rank_posts": False})
    assert (await flow.db.discord_guilds.find_one({"guild_id": MAIN}))["game_rank_posts"] is False


@pytest.mark.asyncio
async def test_the_real_runner_resolves_the_animated_emoji(flow, monkeypatch):
    pytest.importorskip("discord")
    from services import discord_runtime

    async def remember(guild_id, rows):
        return None
    monkeypatch.setattr(discord_runtime, "_remember_emojis", remember)
    discord_emojis.forget()
    guild = SimpleNamespace(id=1, emojis=[SimpleNamespace(name="V_Rank_Radiant_anim", id=555555, animated=True, available=True)], stickers=[])
    sent_rows: list = []

    class Channel:
        id, name = 10, "community"

        def __init__(self):
            self.guild = guild

        async def send(self, content=None, embed=None, **kwargs):
            sent_rows.append(embed.to_dict())
            return SimpleNamespace(id=1)

    channel = Channel()
    runner = discord_runtime.BotRunner()
    runner._client = SimpleNamespace(get_channel=lambda channel_id: channel)
    runner.connected = True
    rendered = discord_design.render(ranks.KIND, discord_design.default_template(ranks.KIND),
                                     {"name": "Paula", "spiel": "Valorant", "rang": "Radiant", "rang_emoji": "{emoji:V_Rank_Radiant_anim}"})
    result = await runner.send_embed("10", rendered["embed"])
    assert result["ok"] is True, result
    assert sent_rows[0]["description"] == "<a:V_Rank_Radiant_anim:555555> **Paula** ist jetzt **Valorant Radiant**!"
    discord_emojis.forget()
