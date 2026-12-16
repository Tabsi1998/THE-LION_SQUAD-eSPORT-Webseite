"""Aufstiegs-Meldung (#2238) durch die echte Anwendung: neuer Löwenrang → nach zehn Minuten Sammeln eine Meldung im
Kanalziel „Aufstiege“, ohne Ping, ab Rang 6 mit dem Sticker „TLS Pokal“. Genannt wird nur, wer ein öffentliches Profil
hat und „Aufstiege im Discord melden“ nicht abgewählt hat; fehlt das Rang-Emoji am Server, steht der Name ohne Emoji da."""
import pathlib
import sys
from datetime import timedelta
from types import SimpleNamespace

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import now_utc  # noqa: E402
from services import achievement_core, discord_bot, discord_design, discord_emojis, discord_rank_ups, levels, xp  # noqa: E402

COMMUNITY, RANK_UPS = "100000000000000001", "100000000000000007"
TOKEN = "test" * 6 + ".fake." + "token" * 8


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
        self.posted.append({"channel_id": channel_id, "embed": embed, "content": content, "mentions": mention_role_ids, "stickers": sticker_names})
        return {"ok": True, "message_id": f"9000000000000000{len(self.posted):02d}", "channel_id": channel_id}


@pytest.fixture
def bot(monkeypatch):
    fake = FakeBot()

    async def fake_apply():
        return True

    monkeypatch.setattr(discord_bot.bot, "send_embed", fake.send_embed)
    monkeypatch.setattr(discord_bot.bot, "apply_settings", fake_apply)
    return fake


async def setup(flow, *, on=True, channel=RANK_UPS):
    admin = await flow.add_user(role="superadmin", name="admin")
    flow.act_as(admin)
    channels = {"community": COMMUNITY, **({"rank_ups": channel} if channel else {})}
    response = await flow.put("/api/settings/discord", json={"bot_token": TOKEN, "bot_enabled": True, "channels": channels,
                                                              **({"events": {"level.rank_up": on}} if on is not None else {})})
    assert response.status_code == 200, response.text
    return admin


async def person(flow, name, *, public=True, **extra):
    user = await flow.add_user(name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"privacy_public_profile": public, "display_name": name.title(), **extra}})
    return user


async def at_level(flow, user, level):
    """Den Stand auf genau dieses Level setzen, ohne über die Gutschrift zu gehen."""
    total = levels.xp_for_level(level)
    await flow.db.user_xp.update_one({"user_id": user["id"]}, {"$set": {"user_id": user["id"], "total": total, "level": level, "prestige": 0}}, upsert=True)


async def rise(user, to_level, ref="probe"):
    """Über die echte Gutschrift auf ``to_level`` steigen (Admin-Korrektur)."""
    now = (await xp.state(user["id"]))["total"]
    return await xp.grant(user["id"], "correction", f"{ref}:{to_level}", amount=levels.xp_for_level(to_level) - now)


async def flush(flow, minutes=11):
    return await discord_rank_ups.flush_due(flow.db, now=now_utc() + timedelta(minutes=minutes))


@pytest.mark.asyncio
async def test_from_level_24_to_25_comes_one_message_with_goldmaehne_after_ten_minutes(flow, bot):
    await setup(flow)
    paula = await person(flow, "paula")
    await at_level(flow, paula, 24)
    result = await rise(paula, 25)
    assert result["level"] == 25

    assert (await flush(flow, minutes=0))["waiting"] is True, "erst sammeln"
    assert bot.posted == []
    outcome = await flush(flow)
    assert outcome["outcome"] == "sent"
    assert len(bot.posted) == 1
    sent = bot.posted[0]
    assert sent["channel_id"] == RANK_UPS
    assert sent["embed"]["description"] == "GG **Paula** – ab heute {emoji:rang_06_goldmaehne} **Goldmähne**! (Level 25)"
    assert sent["stickers"] == ["TLS Pokal"], "ab Rang 6 mit Sticker"
    assert not sent["mentions"] and "<@" not in str(sent), "niemand wird gepingt"
    # Einmal ist einmal: der nächste Lauf sendet nichts mehr.
    assert (await flush(flow, minutes=30))["pending"] == 0
    assert len(bot.posted) == 1


@pytest.mark.asyncio
async def test_switched_off_by_default_nothing_is_remembered(flow, bot):
    await setup(flow, on=None)
    paula = await person(flow, "paula")
    await at_level(flow, paula, 24)
    await rise(paula, 25)
    assert await flow.db.discord_rank_ups.count_documents({}) == 0
    assert (await flush(flow))["pending"] == 0 and bot.posted == []


@pytest.mark.asyncio
async def test_a_level_up_inside_the_same_rank_says_nothing(flow, bot):
    await setup(flow)
    paula = await person(flow, "paula")
    await at_level(flow, paula, 25)
    await rise(paula, 27)
    assert await flow.db.discord_rank_ups.count_documents({}) == 0


@pytest.mark.asyncio
async def test_the_profile_switch_and_a_private_profile_keep_the_name_out(flow, bot):
    await setup(flow)
    quiet = await person(flow, "stille", privacy_rank_ups_public=False)
    hidden = await person(flow, "versteckt", public=False)
    for user in (quiet, hidden):
        await at_level(flow, user, 24)
        await rise(user, 25)
    outcome = await flush(flow)
    assert outcome["named"] == 0 and outcome["outcome"] == "nobody_named"
    assert bot.posted == [], "niemand genannt - keine Meldung"
    assert await flow.db.discord_rank_ups.count_documents({"sent_at": None}) == 0, "abgearbeitet, nicht später nachgereicht"


@pytest.mark.asyncio
async def test_the_switch_is_saved_in_the_profile(flow, bot):
    paula = await person(flow, "paula")
    flow.act_as(paula)
    response = await flow.patch("/api/users/me", json={"privacy_rank_ups_public": False})
    assert response.status_code == 200, response.text
    stored = await flow.db.users.find_one({"id": paula["id"]}, {"_id": 0, "privacy_rank_ups_public": 1})
    assert stored["privacy_rank_ups_public"] is False


@pytest.mark.asyncio
async def test_several_rank_ups_in_ten_minutes_share_one_message_and_the_higher_rank_counts(flow, bot):
    await setup(flow)
    paula, leon = await person(flow, "paula"), await person(flow, "leon")
    await at_level(flow, paula, 24)
    await rise(paula, 25)
    await rise(paula, 30, ref="zweimal")  # in denselben zehn Minuten weiter auf Rang 7
    await at_level(flow, leon, 9)
    await rise(leon, 10)
    await flush(flow)
    assert len(bot.posted) == 1
    lines = bot.posted[0]["embed"]["description"].split("\n")
    assert lines == ["GG **Paula** – ab heute {emoji:rang_07_loewenhaupt} **Löwenhaupt**! (Level 30)",
                     "GG **Leon** – ab heute {emoji:rang_03_rudel} **Rudel**! (Level 10)"]


@pytest.mark.asyncio
async def test_below_rank_6_there_is_no_sticker(flow, bot):
    await setup(flow)
    leon = await person(flow, "leon")
    await at_level(flow, leon, 9)
    await rise(leon, 10)
    await flush(flow)
    assert bot.posted[0]["stickers"] is None


@pytest.mark.asyncio
async def test_the_same_rank_is_announced_once_even_after_a_correction(flow, bot):
    await setup(flow)
    paula = await person(flow, "paula")
    await at_level(flow, paula, 24)
    await rise(paula, 25)
    await flush(flow)
    await xp.grant(paula["id"], "correction", "zurueck", amount=-(levels.xp_for_level(25) - levels.xp_for_level(24)))
    await rise(paula, 25, ref="wieder")
    assert (await flush(flow, minutes=30))["pending"] == 0
    assert len(bot.posted) == 1


@pytest.mark.asyncio
async def test_a_quiet_recalculation_announces_nothing(flow, bot):
    await setup(flow)
    paula = await person(flow, "paula")
    await at_level(flow, paula, 24)
    with achievement_core.quiet_scope():
        await rise(paula, 25)
    assert await flow.db.discord_rank_ups.count_documents({}) == 0


@pytest.mark.asyncio
async def test_without_an_own_channel_it_goes_to_community(flow, bot):
    await setup(flow, channel=None)
    paula = await person(flow, "paula")
    await at_level(flow, paula, 24)
    await rise(paula, 25)
    await flush(flow)
    assert bot.posted[0]["channel_id"] == COMMUNITY


@pytest.mark.asyncio
async def test_the_preview_lists_the_rank_up_with_its_target(flow, bot):
    await setup(flow)
    response = await flow.get("/api/settings/discord/samples")
    assert response.status_code == 200, response.text
    entries = {entry["key"]: entry for entry in response.json()["entries"]}
    entry = entries["level.rank_up"]
    assert entry["target"] == "rank_ups" and entry["delivers_to"] == "rank_ups" and entry["enabled"] is True
    assert "Goldmähne" in entry["embed"]["description"]


# ---------------------------------------------------------------- Server: Emoji und Sticker

class FakeMessage:
    id = 4343


class FakeChannel:
    def __init__(self, channel_id, guild):
        self.id, self.name, self.guild = channel_id, "aufstiege", guild
        self.sent: list[dict] = []

    async def send(self, content=None, embed=None, **kwargs):
        self.sent.append({"content": content, "embed": embed.to_dict(), "stickers": kwargs.get("stickers")})
        return FakeMessage()


class FakeClient:
    def __init__(self, channels):
        self.channels = channels

    def get_channel(self, channel_id):
        return self.channels[int(channel_id)]


@pytest.mark.asyncio
async def test_on_a_server_without_the_emoji_and_sticker_the_name_stands_alone(flow, monkeypatch):
    pytest.importorskip("discord")
    from services import discord_runtime

    async def remember(guild_id, rows):
        return None
    monkeypatch.setattr(discord_runtime, "_remember_emojis", remember)
    discord_emojis.forget()
    pokal = SimpleNamespace(name="TLS Pokal", id=6060)
    with_all = SimpleNamespace(id=1, emojis=[SimpleNamespace(name="rang_06_goldmaehne", id=555555, animated=False, available=True)], stickers=[pokal])
    bare = SimpleNamespace(id=2, emojis=[], stickers=[SimpleNamespace(name="Anderer", id=7070)])
    channel_a, channel_b = FakeChannel(10, with_all), FakeChannel(20, bare)
    runner = discord_runtime.BotRunner()
    runner._client, runner.connected = FakeClient({10: channel_a, 20: channel_b}), True
    _values, rows = discord_design.sample(discord_rank_ups.KIND, "https://lionsquad.example")
    rendered = discord_design.render(discord_rank_ups.KIND, discord_design.default_template(discord_rank_ups.KIND), _values, rows[:1])

    for channel in (channel_a, channel_b):
        sent = await runner.send_embed(str(channel.id), rendered["embed"], sticker_names=["TLS Pokal"])
        assert sent["ok"] is True, sent
    on_a, on_b = channel_a.sent[0], channel_b.sent[0]
    assert on_a["embed"]["description"].startswith("GG **Paula** – ab heute <:rang_06_goldmaehne:555555> **Goldmähne**!")
    assert on_a["stickers"] == [pokal]
    assert on_b["embed"]["description"].startswith("GG **Paula** – ab heute **Goldmähne**!")
    assert on_b["stickers"] is None, "fehlt der Sticker, geht die Meldung ohne"
    assert "{emoji" not in str(on_b) and "rang_06" not in str(on_b)
    discord_emojis.forget()


def test_stickers_are_found_by_name_regardless_of_case():
    pokal = SimpleNamespace(name="TLS Pokal", id=1)
    guild = SimpleNamespace(stickers=[pokal, SimpleNamespace(name="Krone", id=2)])
    assert discord_emojis.guild_stickers(guild, ["tls pokal"]) == [pokal]
    assert discord_emojis.guild_stickers(guild, ["Fehlt"]) == []
    assert discord_emojis.guild_stickers(None, ["TLS Pokal"]) == []
