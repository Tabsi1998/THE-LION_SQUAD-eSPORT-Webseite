"""Löwenrang als Discord-Rolle (#2233) mit nachgestelltem Discord: zwölf Rollen, vom Bot angelegt (Farbe, Icon nur mit
Rollen-Icons am Server), genau eine Rang-Rolle je verknüpfter Person, die alte geht beim Aufstieg weg, Unverknüpfte
verlieren sie, Unterserver nur mit eigenem Schalter, fremde Rollen (MEE6) bleiben unberührt."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import discord_bot, discord_guilds, discord_rank_refresh, discord_rank_roles  # noqa: E402

MAIN, SUB = "820000000000000001", "820000000000000002"
PAULA, OTTO, FREMD = "220000000000000001", "220000000000000002", "220000000000000009"
ALL = {key: True for key, _, _ in discord_guilds.PERMISSIONS}


class FakeRole:
    def __init__(self, guild, name, colour=None, display_icon=None):
        self.guild, self.name, self.colour, self.display_icon = guild, name, colour, display_icon

    @property
    def members(self):
        return [member for member in self.guild.members.values() if self in member.roles]

    async def edit(self, *, display_icon=None, reason=None):
        self.display_icon = display_icon

    def __repr__(self):
        return f"<Rolle {self.name}>"


class FakeMember:
    def __init__(self, member_id):
        self.id = int(member_id)
        self.roles = []

    async def add_roles(self, *roles, reason=None):
        self.roles.extend(role for role in roles if role not in self.roles)

    async def remove_roles(self, *roles, reason=None):
        self.roles = [role for role in self.roles if role not in roles]

    def names(self):
        return sorted(role.name for role in self.roles)


class FakeGuild:
    def __init__(self, guild_id, name, roles, member_ids, *, features=()):
        self.id = int(guild_id)
        self.name = name
        self.features = list(features)
        self.roles = [FakeRole(self, role) for role in roles]
        self.members = {int(member_id): FakeMember(member_id) for member_id in member_ids}
        self.chunked = True

    def role(self, name):
        return next(role for role in self.roles if role.name == name)

    def member(self, member_id):
        return self.members[int(member_id)]

    def get_member(self, member_id):
        return self.members.get(int(member_id))

    async def fetch_member(self, member_id):
        raise RuntimeError("Unknown Member")

    async def create_role(self, *, name, mentionable=False, colour=None, display_icon=None, reason=None):
        role = FakeRole(self, name, colour, display_icon)
        self.roles.append(role)
        return role

    def rank_roles(self):
        return [role for role in self.roles if role.name.startswith(discord_rank_roles.PREFIX)]


class FakeClient:
    def __init__(self, guilds):
        self.guilds = guilds


def seen(guild_id, name):
    return {"guild_id": guild_id, "name": name, "icon_url": None, "member_count": 10, "bot_permissions": dict(ALL)}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def setup(flow, *, on=True):
    """Paula Level 7 (Rang 2), Otto ohne XP (Rang 1), dazu eine fremde Person mit einer Rang-Rolle von Hand."""
    db = flow.db
    await discord_guilds.reconcile(db, [seen(MAIN, "LION"), seen(SUB, "Spiel")], configured_main=MAIN)
    await discord_guilds.update_guild(db, SUB, {"enabled": True})
    await db.settings.update_one({"id": "discord"}, {"$set": {"rank_roles": on}}, upsert=True)
    people = {}
    for name, discord_id in (("paula", PAULA), ("otto", OTTO)):
        user = await flow.add_user(role="player", name=name)
        await db.platform_links.insert_one({"id": f"link-{name}", "user_id": user["id"], "platform": "discord", "external_id": discord_id, "handle": name})
        people[name] = user
    await db.user_xp.insert_one({"user_id": people["paula"]["id"], "total": 3000, "level": 7, "prestige": 0})
    main = FakeGuild(MAIN, "LION", ["MEE6 Level 10", discord_rank_roles.role_name(4)], [PAULA, OTTO, FREMD], features=["ROLE_ICONS"])
    sub = FakeGuild(SUB, "Spiel", [], [PAULA])
    main.member(PAULA).roles = [main.role("MEE6 Level 10")]
    main.member(FREMD).roles = [main.role(discord_rank_roles.role_name(4))]
    runner = discord_bot.BotRunner()
    runner._client, runner.connected = FakeClient([main, sub]), True
    return runner, main, sub, people


def test_names_colors_and_icons_match_the_website():
    assert discord_rank_roles.role_name(1) == "Löwenrang · Jungtier"
    assert discord_rank_roles.role_name(6) == "Löwenrang · Goldmähne"
    assert discord_rank_roles.role_name(12) == "Löwenrang · Löwenkönig"
    assert [discord_rank_roles.role_color(rank) for rank in (1, 5, 6, 12)] == [0x23AAE1, 0x23AAE1, 0xFFD700, 0xFFD700]
    for rank in discord_rank_roles.RANKS:
        png = discord_rank_roles.icon_png(rank)
        assert png and png.startswith(b"\x89PNG") and len(png) < 256 * 1024, "Discord nimmt Rollen-Icons bis 256 KB"
    preview = discord_rank_roles.preview(True)
    gold = {"rank": 6, "name": "Löwenrang · Goldmähne", "color": "#FFD700", "icon": "/assets/loewen-rang/rang-06-160.webp", "with_icon": True}
    assert len(preview) == 12 and preview[5] == gold


def test_backend_icons_are_the_website_frames():
    root = pathlib.Path(__file__).resolve().parents[2]
    for rank in discord_rank_roles.RANKS:
        name = f"rang-{rank:02d}-160.webp"
        web = root / "frontend" / "public" / "assets" / "loewen-rang" / name
        if web.exists():  # im Backend-Container gibt es das Frontend nicht
            assert (discord_rank_roles.ICON_DIR / name).read_bytes() == web.read_bytes(), f"{name}: Kopie im Backend veraltet"


def test_switch_main_server_by_default_sub_server_only_with_its_own():
    assert discord_rank_roles.applies({}, {"role": "main"}) is False, "Vorgabe aus"
    assert discord_rank_roles.applies({"rank_roles": True}, {"role": "main"}) is True
    assert discord_rank_roles.applies({"rank_roles": True}, None) is True, "ohne Verzeichnis der eine Server"
    assert discord_rank_roles.applies({"rank_roles": True}, {"role": "sub"}) is False
    assert discord_rank_roles.applies({"rank_roles": True}, {"role": "sub", "rank_roles": True}) is True
    assert discord_rank_roles.applies({"rank_roles": False}, {"role": "sub", "rank_roles": True}) is False


@pytest.mark.asyncio
async def test_sync_creates_twelve_roles_gives_one_rank_each_and_strips_strangers(flow):
    runner, main, sub, _ = await setup(flow)
    result = await runner.sync_roles()
    assert result["ok"] is True
    ranks = main.rank_roles()
    assert sorted(role.name for role in ranks) == sorted(discord_rank_roles.role_name(rank) for rank in discord_rank_roles.RANKS)
    created = {role.name: role for role in ranks}
    assert created["Löwenrang · Goldmähne"].colour == 0xFFD700 and created["Löwenrang · Jungtier"].colour == 0x23AAE1
    assert all(role.display_icon for role in ranks), "Hauptserver mit Rollen-Icons: jede Rang-Rolle hat den Rahmen"
    assert main.member(PAULA).names() == ["Löwenrang · Fährte", "MEE6 Level 10"], "Level 7 = Rang 2; MEE6 bleibt"
    assert main.member(OTTO).names() == ["Löwenrang · Jungtier"], "ohne XP Rang 1"
    assert main.member(FREMD).names() == [], "nicht verknüpft: die Rang-Rolle geht weg"
    assert sub.rank_roles() == [] and sub.member(PAULA).names() == [], "Unterserver ohne eigenen Schalter bleibt unberührt"
    row = await flow.db.discord_guilds.find_one({"guild_id": MAIN}, {"_id": 0})
    assert row["roles_sync"]["rank_roles"] == {"icons": True, "missing": []}


@pytest.mark.asyncio
async def test_rising_swaps_the_role_and_unlinking_removes_it(flow):
    runner, main, _, people = await setup(flow)
    await runner.sync_roles()
    await flow.db.user_xp.update_one({"user_id": people["paula"]["id"]}, {"$set": {"level": 27}})
    await runner.sync_roles()
    assert main.member(PAULA).names() == ["Löwenrang · Goldmähne", "MEE6 Level 10"], "Rang 6 - die alte Rang-Rolle ist weg"
    await flow.db.platform_links.delete_many({"user_id": people["otto"]["id"]})
    await runner.sync_roles()
    assert main.member(OTTO).names() == [], "Verknüpfung getrennt: Rolle weg"
    await flow.db.users.update_one({"id": people["paula"]["id"]}, {"$set": {"is_active": False}})
    await runner.sync_roles()
    assert main.member(PAULA).names() == ["MEE6 Level 10"], "gesperrtes Konto: keine Rang-Rolle"


@pytest.mark.asyncio
async def test_sub_server_switch_and_no_icons_without_boost(flow):
    runner, main, sub, _ = await setup(flow)
    await discord_guilds.update_guild(flow.db, SUB, {"rank_roles": True})
    await runner.sync_roles()
    assert len(sub.rank_roles()) == 12 and all(role.display_icon is None for role in sub.rank_roles()), "ohne ROLE_ICONS kein Icon"
    assert sub.member(PAULA).names() == ["Löwenrang · Fährte"]
    row = await flow.db.discord_guilds.find_one({"guild_id": SUB}, {"_id": 0})
    assert row["roles_sync"]["rank_roles"]["icons"] is False
    with pytest.raises(discord_guilds.GuildError):
        await discord_guilds.update_guild(flow.db, MAIN, {"rank_roles": True})


@pytest.mark.asyncio
async def test_switched_off_the_bot_touches_no_rank_role(flow):
    runner, main, _, _ = await setup(flow, on=False)
    await runner.sync_roles()
    assert len(main.rank_roles()) == 1, "nichts angelegt"
    assert main.member(FREMD).names() == ["Löwenrang · Jäger"], "aus heißt: der Bot fasst Rang-Rollen nicht an"
    row = await flow.db.discord_guilds.find_one({"guild_id": MAIN}, {"_id": 0})
    assert "rank_roles" not in row["roles_sync"]


@pytest.mark.asyncio
async def test_existing_role_without_icon_gets_one(flow):
    runner, main, _, _ = await setup(flow)
    await runner.sync_roles()
    role = main.role("Löwenrang · Jäger")
    assert role.display_icon and role.colour is None, "von Hand angelegt: Farbe bleibt, Icon kommt dazu"


@pytest.mark.asyncio
async def test_admin_switch_shows_the_preview_and_does_not_restart_the_bot(flow, monkeypatch):
    calls: list[str] = []

    async def fake_apply():
        calls.append("apply")
        return True

    monkeypatch.setattr(discord_bot.bot, "apply_settings", fake_apply)
    monkeypatch.setattr(discord_rank_refresh, "refresh_soon", lambda: calls.append("refresh"))
    admin = await flow.add_user(role="club_admin", name="admin")
    flow.act_as(admin)
    before = (await flow.get("/api/settings/discord")).json()["rank_roles"]
    assert before["enabled"] is False and len(before["roles"]) == 12 and before["icons"] is None, "noch kein Abgleich: Icons unbekannt"
    saved = await flow.put("/api/settings/discord", json={"rank_roles": True})
    assert saved.status_code == 200, saved.text
    assert calls == ["refresh"], "gleich abgleichen, nicht neu verbinden"
    assert (await flow.get("/api/settings/discord")).json()["rank_roles"]["enabled"] is True


@pytest.mark.asyncio
async def test_refresh_soon_bundles_many_level_ups_into_one_run(monkeypatch):
    import asyncio

    from services import discord_runtime

    runs: list[str] = []

    async def fake_sync():
        runs.append("sync")
        return {"ok": True}

    monkeypatch.setattr(discord_rank_refresh, "REFRESH_DELAY", 0.01)
    monkeypatch.setattr(discord_runtime.bot, "connected", True)
    monkeypatch.setattr(discord_runtime.bot, "_client", object())
    monkeypatch.setattr(discord_runtime.bot, "sync_roles", fake_sync)
    for _ in range(5):
        discord_rank_refresh.refresh_soon()
    await asyncio.sleep(0.1)
    assert runs == ["sync"]
    monkeypatch.setattr(discord_runtime.bot, "connected", False)
    discord_rank_refresh.refresh_soon()
    await asyncio.sleep(0.05)
    assert runs == ["sync"], "ohne Bot nichts"
