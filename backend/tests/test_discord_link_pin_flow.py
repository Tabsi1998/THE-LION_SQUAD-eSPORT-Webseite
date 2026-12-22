"""Angepinnter Hinweis „So verknüpfst du dein Konto“ (#2240): einmal je Server im Kanal der Begrüßung, mit Knopf zu
Profil → Socials, aus dem Admin ausgelöst. Dazu „zuletzt verknüpft“ im Bot-Kasten."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import discord_guilds, discord_link_pin  # noqa: E402

MAIN = "500000000000000001"
SUB = "500000000000000002"
HALL = "100000000000000088"
ALL = {key: True for key, _, _ in discord_guilds.PERMISSIONS}


def seen(guild_id, name):
    return {"guild_id": guild_id, "name": name, "icon_url": None, "member_count": 12, "bot_permissions": dict(ALL)}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


class Bot:
    def __init__(self, pin_ok=True):
        self.sent, self.pins, self.unpins = [], [], []
        self.pin_ok = pin_ok

    async def send_embed(self, channel_id, embed, buttons=None, **_):
        self.sent.append({"channel_id": channel_id, "embed": embed, "buttons": buttons})
        return {"ok": True, "message_id": str(900 + len(self.sent)), "channel_id": channel_id}

    async def pin_message(self, channel_id, message_id):
        self.pins.append((channel_id, message_id))
        return {"ok": self.pin_ok} if self.pin_ok else {"ok": False, "reason": "forbidden"}

    async def unpin_message(self, channel_id, message_id):
        self.unpins.append((channel_id, message_id))
        return {"ok": True}


@pytest_asyncio.fixture
async def bot(monkeypatch):
    from services import discord_runtime

    fake = Bot()
    monkeypatch.setattr(discord_runtime.bot, "send_embed", fake.send_embed)
    monkeypatch.setattr(discord_runtime.bot, "pin_message", fake.pin_message)
    monkeypatch.setattr(discord_runtime.bot, "unpin_message", fake.unpin_message)
    return fake


async def admin(flow):
    user = await flow.add_user(role="club_admin", name="admin")
    flow.act_as(user)
    await discord_guilds.reconcile(flow.db, [seen(MAIN, "Haupt"), seen(SUB, "CoD")], configured_main=MAIN)
    return user


@pytest.mark.asyncio
async def test_pin_needs_greeting_channel_then_posts_once_with_button(flow, bot):
    await admin(flow)
    url = f"/api/settings/discord/guilds/{MAIN}/link-pin"
    missing = (await flow.post(url, json={})).json()
    assert missing["ok"] is False and missing["reason"] == "channel_missing" and bot.sent == []

    await discord_guilds.update_guild(flow.db, MAIN, {"greeting": {"channel_id": HALL}})
    posted = (await flow.post(url, json={})).json()
    assert posted["ok"] is True and posted["pinned"] is True and posted["channel_id"] == HALL
    assert bot.sent[0]["channel_id"] == HALL and bot.pins == [(HALL, posted["message_id"])]
    assert bot.sent[0]["embed"]["title"] == "🔗 So verknüpfst du dein Konto"
    labels = [button["label"] for button in bot.sent[0]["buttons"]]
    assert labels == ["Konto verknüpfen"] and bot.sent[0]["buttons"][0]["url"].endswith(discord_link_pin.LINK_PATH)

    twice = (await flow.post(url, json={})).json()
    assert twice["ok"] is False and twice["reason"] == "already" and len(bot.sent) == 1, "einmal je Server"
    again = (await flow.post(url, json={"again": True})).json()
    assert again["ok"] is True and len(bot.sent) == 2
    assert bot.unpins == [(HALL, posted["message_id"])], "der alte Pin wird gelöst, der Hinweis hängt nur einmal"

    listing = (await flow.get("/api/settings/discord/guilds")).json()["guilds"]
    main = next(row for row in listing if row["guild_id"] == MAIN)
    assert main["link_pin"]["message_id"] == again["message_id"] and main["link_pin"]["posted_at"]
    assert next(row for row in listing if row["guild_id"] == SUB)["link_pin"] is None


@pytest.mark.asyncio
async def test_pin_reports_missing_pin_right_and_switched_off_server(flow, bot):
    await admin(flow)
    bot.pin_ok = False
    await discord_guilds.update_guild(flow.db, MAIN, {"greeting": {"channel_id": HALL}})
    posted = (await flow.post(f"/api/settings/discord/guilds/{MAIN}/link-pin", json={})).json()
    assert posted["ok"] is True and posted["pinned"] is False, "die Nachricht steht, nur angepinnt ist sie nicht"

    off = (await flow.post(f"/api/settings/discord/guilds/{SUB}/link-pin", json={})).json()
    assert off["ok"] is False and off["reason"] == "guild_disabled"


@pytest.mark.asyncio
async def test_pin_preview_and_rights(flow, bot):
    await admin(flow)
    preview = (await flow.post(f"/api/settings/discord/guilds/{MAIN}/link-pin/preview")).json()
    assert preview["embed"]["title"] == "🔗 So verknüpfst du dein Konto" and preview["buttons"][0]["label"] == "Konto verknüpfen"
    assert bot.sent == [], "die Vorschau sendet nichts"
    assert (await flow.post("/api/settings/discord/guilds/1/link-pin", json={})).status_code == 404

    flow.act_as(await flow.add_user(role="player", name="paula"))
    assert (await flow.post(f"/api/settings/discord/guilds/{MAIN}/link-pin", json={})).status_code == 403


@pytest.mark.asyncio
async def test_bot_status_shows_when_the_newest_account_was_linked(flow):
    user = await admin(flow)
    status = (await flow.get("/api/settings/discord/bot/status")).json()
    assert status["linked_count"] == 0 and status["last_linked_at"] is None
    await flow.db.platform_links.insert_many([
        {"user_id": user["id"], "platform": "discord", "external_id": "300000000000000001", "linked_at": "2026-11-01T10:00:00+00:00"},
        {"user_id": "other", "platform": "discord", "external_id": "300000000000000002", "linked_at": "2026-12-20T18:30:00+00:00"},
        {"user_id": "other", "platform": "twitch", "external_id": "x", "linked_at": "2026-12-21T18:30:00+00:00"},
    ])
    status = (await flow.get("/api/settings/discord/bot/status")).json()
    assert status["linked_count"] == 2 and status["last_linked_at"] == "2026-12-20T18:30:00+00:00"
    panel = (await flow.get("/api/settings/discord")).json()["bot"]
    assert panel["linked_count"] == 2 and panel["last_linked_at"] == "2026-12-20T18:30:00+00:00", "der Bot-Kasten im Admin liest hier"
