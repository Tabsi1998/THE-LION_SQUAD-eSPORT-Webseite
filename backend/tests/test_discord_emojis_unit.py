"""Server-Emojis per Name (#2239): {emoji:name}, {rang_emoji}, {spiel_emoji} - je Zielserver aufgelöst, nie <:name:0>."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from services import discord_announcements, discord_design, discord_embeds, discord_emojis

SERVER_A = {"turnier": "<:turnier:111111>", "event": "<:event:222222>", "game_rl": "<:game_rl:333333>",
            "anmeldung_offen": "<a:anmeldung_offen:444444>", "rang_06_goldmaehne": "<:rang_06_goldmaehne:555555>"}


def emoji(name, emoji_id, *, animated=False, available=True):
    return SimpleNamespace(name=name, id=emoji_id, animated=animated, available=available)


@pytest.fixture(autouse=True)
def _fresh_cache():
    discord_emojis.forget()
    yield
    discord_emojis.forget()


# ---------------------------------------------------------------- Namen

@pytest.mark.parametrize("level, name", [(1, "rang_01_jungtier"), (14, "rang_03_rudel"), (25, "rang_06_goldmaehne"), (60, "rang_12_loewenkoenig")])
def test_rank_emojis_are_named_like_the_set_on_the_server(level, name):
    assert discord_emojis.rank_emoji_name(level) == name
    assert discord_emojis.rank_emoji(level) == "{emoji:" + name + "}"


def test_without_a_level_there_is_no_rank_emoji():
    assert discord_emojis.rank_emoji(None) == ""


@pytest.mark.parametrize("game, name", [
    ({"short_name": "RL", "name": "Rocket League"}, "game_rl"),
    ({"name": "Rocket League"}, "game_rocket_league"),
    ({"short_name": "Pokémon Unite"}, "game_pokemon_unite"),
    ({"short_name": "RL", "discord_emoji_name": "rl_logo"}, "rl_logo"),
    ({}, ""),
])
def test_the_game_emoji_comes_from_the_game_or_its_short_name(game, name):
    assert discord_emojis.game_emoji_name(game) == name


# ---------------------------------------------------------------- Auflösen

def test_a_known_emoji_is_set_in_with_the_id_of_this_server():
    assert discord_emojis.resolve("{emoji:turnier} Sommer-Cup", SERVER_A) == "<:turnier:111111> Sommer-Cup"
    assert discord_emojis.resolve("{emoji:anmeldung_offen}", SERVER_A) == "<a:anmeldung_offen:444444>"


@pytest.mark.parametrize("text, expected", [
    ("{emoji:fehlt} Sommer-Cup", "Sommer-Cup"),
    ("Sommer-Cup {emoji:fehlt}", "Sommer-Cup"),
    ("Sommer {emoji:fehlt} Cup", "Sommer Cup"),
    ("{emoji:fehlt}", ""),
    ("Zeile eins\n{emoji:fehlt} Zeile zwei", "Zeile eins\nZeile zwei"),
])
def test_a_missing_emoji_leaves_nothing_behind(text, expected):
    out = discord_emojis.resolve(text, {})
    assert out == expected
    assert "<:" not in out and "{emoji" not in out


def test_an_emoji_with_id_zero_or_not_available_is_never_used():
    found = discord_emojis.mapping([emoji("turnier", 0), emoji("event", 222222, available=False), emoji("x", 1)])
    assert found == {}
    assert discord_emojis.resolve("{emoji:turnier} Cup", found) == "Cup"


def test_author_and_footer_lose_their_emojis_and_empty_parts_fall_away():
    embed = {"title": "{emoji:turnier} Sommer-Cup", "description": "{emoji:fehlt}", "author": {"name": "{emoji:turnier}"},
             "footer": {"text": "{emoji:turnier} Stand"}, "fields": [{"name": "Spiel", "value": "{emoji:fehlt}"}, {"name": "Format", "value": "{emoji:game_rl} 2v2"}]}
    content, out = discord_emojis.resolve_message("{emoji:fehlt}", embed, SERVER_A)
    assert content is None
    assert out["title"] == "<:turnier:111111> Sommer-Cup"
    assert "description" not in out and "author" not in out
    assert out["footer"]["text"] == "Stand"
    assert out["fields"] == [{"name": "Format", "value": "<:game_rl:333333> 2v2"}]
    assert embed["title"] == "{emoji:turnier} Sommer-Cup", "das Original bleibt unverändert"


# ---------------------------------------------------------------- Liste je Server

@pytest.mark.asyncio
async def test_the_emoji_list_is_cached_ten_minutes():
    remembered = []

    async def remember(guild_id, rows):
        remembered.append((guild_id, rows))
    guild = SimpleNamespace(id=9001, emojis=[emoji("turnier", 111111)])
    now = [1000.0]

    async def read():
        return await discord_emojis.guild_emojis(guild, clock=lambda: now[0], on_change=remember)
    assert await read() == {"turnier": "<:turnier:111111>"}
    guild.emojis = [emoji("turnier", 999999)]
    now[0] += discord_emojis.REFRESH_SECONDS - 1
    assert (await read())["turnier"] == "<:turnier:111111>"
    now[0] += 2
    assert (await read())["turnier"] == "<:turnier:999999>"
    assert remembered == [("9001", [{"name": "turnier", "id": "111111", "animated": False}]),
                          ("9001", [{"name": "turnier", "id": "999999", "animated": False}])]
    assert discord_emojis.mapping(remembered[-1][1]) == {"turnier": "<:turnier:999999>"}, "die gespeicherte Liste liest sich wieder"


# ---------------------------------------------------------------- Vorlagen

def test_rendering_keeps_the_placeholder_for_the_send_step():
    values, rows = discord_design.sample("tournament", "https://lionsquad.example")
    rendered = discord_design.render("tournament", discord_design.default_template("tournament"), values, rows)
    assert "{emoji:turnier}" in rendered["embed"]["description"]
    assert rendered["embed"]["fields"][0]["value"] == "{emoji:game_rl} Rocket League"


def test_a_value_from_the_website_never_sets_in_an_emoji():
    values, rows = discord_design.sample("tournament", "https://lionsquad.example")
    values["title"] = "{emoji:turnier} Trick"
    rendered = discord_design.render("tournament", {"title": "{title}"}, values, rows)
    _, out = discord_emojis.resolve_message(None, rendered["embed"], SERVER_A)
    assert "<:turnier" not in out["title"]


@pytest.mark.parametrize("kind", list(discord_design.KINDS))
def test_every_default_template_still_validates(kind):
    assert discord_design.validate(kind, discord_design.default_template(kind)) == []


@pytest.mark.parametrize("template, word", [
    ({"title": "x", "footer": {"text": "{emoji:turnier} Stand"}}, "Fußzeile"),
    ({"title": "x", "author": {"name": "{spiel_emoji} Turnier"}}, "Autorzeile"),
    ({"title": "{emoji:a-b}"}, "Emoji-Name"),
])
def test_validation_names_wrong_emoji_places(template, word):
    errors = discord_design.validate("tournament", template)
    assert any(word in error for error in errors), errors


def test_the_editor_lists_the_emoji_placeholders():
    names = {row["name"] for row in discord_design.placeholder_list("tournament", "https://x.example")}
    assert {"emoji:name", "spiel_emoji", "status_emoji"} <= names
    assert "rang_emoji" in {row["name"] for row in discord_design.placeholder_list("ranking", "https://x.example")}


@pytest.mark.asyncio
async def test_tournament_values_carry_game_and_status_emoji(monkeypatch):
    async def public(path, image=False):
        return f"https://lionsquad.example{path or ''}"
    monkeypatch.setattr(discord_announcements, "_public", public)
    tournament = {"id": "t1", "slug": "sommer-cup", "title": "Sommer-Cup", "registration_open_until": None}
    values = await discord_announcements.tournament_values(tournament, "registration_open", {"name": "Rocket League", "short_name": "RL"})
    assert values["spiel_emoji"] == "{emoji:game_rl}" and values["status_emoji"] == "{emoji:anmeldung_offen}"
    live = await discord_announcements.tournament_values(tournament, "live", None)
    assert live["spiel_emoji"] == "" and live["status_emoji"] == "{emoji:live_pulse_blau}"
    done = await discord_announcements.tournament_values(tournament, "completed", None)
    assert done["status_emoji"] == ""


def test_the_ranking_shows_the_rank_emoji_only_for_shown_profiles():
    season = {"id": "s", "slug": "2026", "title": "Saison 2026"}
    standings = [{"user_id": "u1", "username": "paula", "display_name": "Paula", "points": 120},
                 {"user_id": "ersatz-1", "username": None, "display_name": "leon", "points": 80}]
    _, rows = discord_embeds.ranking_context(season, standings, "https://x.example", levels={"u1": 25, "ersatz-1": 60})
    assert rows[0]["rang_emoji"] == "{emoji:rang_06_goldmaehne}"
    assert rows[1]["rang_emoji"] == ""


# ---------------------------------------------------------------- Abnahme: zwei Server, eine Vorlage

class FakeMessage:
    id = 4242


class FakeChannel:
    def __init__(self, channel_id, guild):
        self.id, self.name, self.guild = channel_id, "ankuendigungen", guild
        self.sent: list[dict] = []

    async def send(self, content=None, embed=None, **kwargs):
        self.sent.append({"content": content, "embed": embed.to_dict()})
        return FakeMessage()


class FakeClient:
    def __init__(self, channels):
        self.channels = channels

    def get_channel(self, channel_id):
        return self.channels[int(channel_id)]


@pytest.mark.asyncio
async def test_the_same_template_shows_the_emoji_on_server_a_and_nothing_on_server_b(monkeypatch):
    pytest.importorskip("discord")
    from services import discord_runtime

    async def remember(guild_id, rows):
        return None
    monkeypatch.setattr(discord_runtime, "_remember_emojis", remember)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://lionsquad.example")
    server_a = SimpleNamespace(id=1, emojis=[emoji("turnier", 111111), emoji("game_rl", 333333)])
    server_b = SimpleNamespace(id=2, emojis=[emoji("anderes", 777777)])
    channel_a, channel_b = FakeChannel(10, server_a), FakeChannel(20, server_b)
    runner = discord_runtime.BotRunner()
    runner._client, runner.connected = FakeClient({10: channel_a, 20: channel_b}), True
    values, rows = discord_design.sample("tournament", "https://lionsquad.example")
    rendered = discord_design.render("tournament", discord_design.default_template("tournament"), values, rows)

    for channel in (channel_a, channel_b):
        assert (await runner.send_embed(str(channel.id), rendered["embed"], content="{emoji:turnier} Neu!"))["ok"] is True
    on_a, on_b = channel_a.sent[0], channel_b.sent[0]
    assert on_a["content"] == "<:turnier:111111> Neu!"
    assert on_a["embed"]["description"].startswith("<:turnier:111111>")
    assert on_a["embed"]["fields"][0]["value"] == "<:game_rl:333333> Rocket League"
    assert on_b["content"] == "Neu!"
    assert on_b["embed"]["fields"][0]["value"] == "Rocket League"
    for text in (str(on_b), str(on_a)):
        assert "{emoji" not in text and ":0>" not in text
    assert "<:" not in str(on_b)
