"""Vereinsstil der Discord-Nachrichten an einer Stelle (#2785): Akzent, Löwe, Fußzeile, Zeitstempel, Statusfarben."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from services import discord_announcements, discord_design, discord_style
from services.brand_colors import BRAND_INT, LEGACY_BRAND_HEX, LEGACY_BRAND_INT
from services.club_name import CLUB_NAME

LOGO = "https://lionsquad.example/assets/brand/tls-favicon.png"
NOW = datetime(2026, 12, 11, 18, 0, tzinfo=timezone.utc)


def test_the_footer_name_is_exactly_the_club_name():
    assert discord_style.FOOTER_TEXT == "THE LION SQUAD - eSPORTS" == CLUB_NAME
    assert discord_style.ACCENT == BRAND_INT == 0x23AAE1 == 2337505


def test_a_bare_embed_gets_accent_lion_footer_and_timestamp():
    styled = discord_style.apply_style({"title": "Hallo"}, LOGO, now=NOW)
    assert styled["color"] == 0x23AAE1
    assert styled["footer"] == {"text": CLUB_NAME, "icon_url": LOGO}
    assert styled["thumbnail"] == {"url": LOGO}
    assert styled["timestamp"] == NOW.isoformat()


def test_own_choices_stay_and_the_club_name_goes_in_front_of_a_footer():
    embed = {"title": "Live", "color": 0x9146FF, "thumbnail": {"url": "https://x.example/a.png"},
             "footer": {"text": "Twitch · live seit 19:15 Uhr", "icon_url": "https://x.example/f.png"}, "timestamp": "2026-12-01T10:00:00+00:00"}
    styled = discord_style.apply_style(embed, LOGO, now=NOW)
    assert styled["color"] == 0x9146FF and styled["thumbnail"] == {"url": "https://x.example/a.png"}
    assert styled["footer"] == {"text": f"{CLUB_NAME} · Twitch · live seit 19:15 Uhr", "icon_url": "https://x.example/f.png"}
    assert styled["timestamp"] == "2026-12-01T10:00:00+00:00"
    assert embed["footer"]["text"] == "Twitch · live seit 19:15 Uhr", "das Original bleibt unverändert"


def test_style_twice_changes_nothing_more():
    once = discord_style.apply_style({"title": "x", "footer": {"text": "Stand: heute"}}, LOGO, now=NOW)
    assert discord_style.apply_style(once, LOGO) == once


@pytest.mark.parametrize("legacy", [LEGACY_BRAND_HEX, LEGACY_BRAND_INT, LEGACY_BRAND_HEX[1:].lower(), None, ""])
def test_old_cyan_or_no_color_becomes_the_accent(legacy):
    assert discord_style.apply_style({"title": "x", "color": legacy}, LOGO, now=NOW)["color"] == 0x23AAE1


def test_without_a_public_address_there_is_no_lion_but_still_the_footer():
    assert discord_style.logo_url("") is None and discord_style.logo_url("lionsquad.at") is None
    assert discord_style.logo_url("https://lionsquad.example/") == LOGO
    styled = discord_style.apply_style({"title": "x"}, None, now=NOW)
    assert "thumbnail" not in styled and styled["footer"] == {"text": CLUB_NAME}


def test_a_long_footer_stays_inside_discords_limit():
    styled = discord_style.apply_style({"footer": {"text": "x" * 2100}}, LOGO, now=NOW)
    assert len(styled["footer"]["text"]) == 2048 and styled["footer"]["text"].startswith(CLUB_NAME)


def test_non_embeds_pass_through():
    assert discord_style.apply_style(None, LOGO) is None


@pytest.mark.parametrize("kind", sorted(discord_design.KINDS))
def test_every_design_kind_renders_in_club_style(kind):
    """Jede Vorlage der Verwaltung: nach dem Stil Pflichtfelder da, Fußzeile mit Vereinsnamen, kein altes Cyan."""
    values, rows = discord_design.sample(kind, "https://lionsquad.example")
    rendered = discord_design.render(kind, discord_design.default_template(kind), values, rows)
    styled = discord_style.apply_style(rendered["embed"], LOGO, now=NOW)
    assert styled.get("title"), kind
    assert styled["footer"]["text"].startswith(CLUB_NAME) or CLUB_NAME in styled["footer"]["text"]
    assert styled["footer"]["icon_url"] and styled["thumbnail"]["url"] and styled["timestamp"]
    color = styled["color"]
    assert isinstance(color, int) and 0 <= color <= 0xFFFFFF and color != LEGACY_BRAND_INT
    assert discord_design.embed_length(styled) <= discord_design.LIMITS["total"]


def test_status_colors_only_where_they_mean_something():
    assert discord_announcements.EVENT_COLOR == discord_announcements.NEWS_COLOR == discord_style.ACCENT
    allowed = {discord_style.ACCENT, *discord_style.STATUS.values()}
    assert {row["color"] for row in discord_announcements.TOURNAMENT_STATUS.values()} <= allowed
    assert discord_design.KINDS["event"]["default"]["color"] == "#23AAE1"


# ---------------------------------------------------------------- einstellbar in der Verwaltung

async def _default_style(db):
    return dict(discord_style.DEFAULT_STYLE)


def test_a_configured_style_replaces_accent_footer_and_image_but_not_status_colors():
    style = discord_style.resolved_style({"accent": "#112233", "footer": f"{CLUB_NAME} · Discord", "image": "/api/static/uploads/banner.png"},
                                         "https://lionsquad.example")
    assert style == {"accent": 0x112233, "footer": f"{CLUB_NAME} · Discord", "image": "https://lionsquad.example/api/static/uploads/banner.png"}
    plain = discord_style.apply_style({"title": "x", "footer": {"text": "Stand: heute"}}, LOGO, now=NOW, style=style)
    assert plain["color"] == 0x112233 and plain["footer"]["text"] == f"{CLUB_NAME} · Discord · Stand: heute"
    assert plain["thumbnail"]["url"] == plain["footer"]["icon_url"] == style["image"]
    assert discord_style.apply_style({"title": "x", "color": BRAND_INT}, None, style=style)["color"] == 0x112233, "Standard-Akzent folgt der Einstellung"
    gold = discord_style.STATUS["gold"]
    assert discord_style.apply_style({"title": "x", "color": gold}, None, style=style)["color"] == gold, "Statusfarben bleiben"
    assert discord_style.apply_style(plain, None, style=style) == plain, "zweimal angewendet ändert nichts"
    assert discord_style.resolved_style(None, "https://lionsquad.example")["image"] == LOGO, "ohne eigenes Bild der Löwe"
    assert discord_style.resolved_style({**discord_style.DEFAULT_STYLE, "image": "/x.png"}, None)["image"] is None, "ohne Adresse kein Bild"


def test_a_footer_that_already_names_the_club_gets_the_configured_footer_once():
    style = discord_style.resolved_style({**discord_style.DEFAULT_STYLE, "footer": f"{CLUB_NAME} · Discord"}, None)
    out = discord_style.apply_style({"title": "x", "footer": {"text": f"{CLUB_NAME} · Stand: heute"}}, None, now=NOW, style=style)
    assert out["footer"]["text"] == f"{CLUB_NAME} · Discord · Stand: heute"
    assert discord_style.apply_style(out, None, style=style) == out


@pytest.mark.parametrize("body, problem", [
    ({"accent": "blau"}, "#RRGGBB"),
    ({"accent": LEGACY_BRAND_HEX}, "abgelöst"),
    ({"footer": "Die Löwen"}, "Vereinsnamen exakt"),
    ({"footer": f"{CLUB_NAME} – das Rudel"}, "Rudel"),
    ({"footer": CLUB_NAME + "x" * 300}, "höchstens"),
    ({"image": "http://unsicher.example/x.png"}, "https-Adresse"),
    ({"image": "//fremd.example/x.png"}, "https-Adresse"),
    ({"image": "javascript:alert(1)"}, "https-Adresse"),
])
def test_the_style_checks_say_what_is_wrong(body, problem):
    _, errors = discord_style.clean_style(body)
    assert any(problem in error for error in errors), errors


def test_empty_fields_mean_the_default_and_a_broken_stored_style_falls_back():
    assert discord_style.clean_style({}) == (dict(discord_style.DEFAULT_STYLE), [])
    assert discord_style.clean_style({"accent": "#abcdef"})[0]["accent"] == "#ABCDEF"
    assert discord_style.stored_style({"style": {"accent": "kaputt"}}) == discord_style.DEFAULT_STYLE
    assert discord_style.stored_style(None) == discord_style.DEFAULT_STYLE


# ---------------------------------------------------------------- an den Sendestellen des Bots

class FakeMessage:
    id = 4242


class FakeChannel:
    id = 77
    name = "ankuendigungen"

    def __init__(self):
        self.sent: list[dict] = []
        self.message = FakeEditable()

    async def send(self, content=None, embed=None, **kwargs):
        self.sent.append(embed.to_dict())
        return FakeMessage()

    async def fetch_message(self, message_id):
        return self.message


class FakeEditable:
    id = 4242

    def __init__(self):
        self.edited: list[dict] = []

    async def edit(self, embed=None, **kwargs):
        self.edited.append(embed.to_dict())


class FakeUser:
    def __init__(self):
        self.sent: list[dict] = []

    async def send(self, embed=None, **kwargs):
        self.sent.append(embed.to_dict())
        return FakeMessage()


class FakeClient:
    def __init__(self, channel, user):
        self.channel, self.user = channel, user

    def get_channel(self, channel_id):
        return self.channel

    def get_user(self, user_id):
        return self.user


@pytest.mark.asyncio
async def test_channel_edit_and_dm_all_leave_in_club_style(monkeypatch):
    pytest.importorskip("discord")
    from services import discord_runtime

    monkeypatch.setenv("PUBLIC_BASE_URL", "https://lionsquad.example")
    monkeypatch.setattr(discord_style, "load_style", _default_style)
    channel, user = FakeChannel(), FakeUser()
    runner = discord_runtime.BotRunner()
    runner._client, runner.connected = FakeClient(channel, user), True
    embed = {"title": "Sommer-Cup", "description": "Anmeldung offen", "footer": {"text": "Stand: 18:00 Uhr"}}

    assert (await runner.send_embed("77", embed))["ok"] is True
    assert (await runner.edit_embed("77", "4242", embed))["ok"] is True
    assert (await runner.send_dm("99", embed))["ok"] is True
    for out in (channel.sent[0], channel.message.edited[0], user.sent[0]):
        assert out["color"] == 0x23AAE1
        assert out["footer"]["text"] == f"{CLUB_NAME} · Stand: 18:00 Uhr" and out["footer"]["icon_url"] == LOGO
        assert out["thumbnail"]["url"] == LOGO and out["timestamp"]


@pytest.mark.asyncio
async def test_command_answers_are_in_club_style(monkeypatch):
    pytest.importorskip("discord")
    from services import discord_runtime

    monkeypatch.setenv("PUBLIC_BASE_URL", "https://lionsquad.example")
    monkeypatch.setattr(discord_style, "load_style", _default_style)
    kwargs = await discord_runtime.answer_kwargs({"embed": {"title": "Rangliste", "description": "1. Paula"}})
    out = kwargs["embed"].to_dict()
    assert out["color"] == 0x23AAE1 and out["footer"]["text"] == CLUB_NAME and out["thumbnail"]["url"] == LOGO


# ---------------------------------------------------------------- Text-Regeln (#2785)

@pytest.mark.parametrize("text", ["Werde Teil unseres Rudels!", "Ein Verein mit Jugendlichen", "Komm zur Fast Lap am Samstag", "FAST LAP heute"])
def test_wording_rules_catch_what_the_brand_line_forbids(text):
    assert discord_style.wording_problems(text)


@pytest.mark.parametrize("text", ["Komm in die Community!", "Fast Lap Challenge am Samstag", "3 Fast Laps gefahren", ""])
def test_wording_rules_let_good_text_pass(text):
    assert discord_style.wording_problems(text) == []


@pytest.mark.parametrize("kind", sorted(discord_design.KINDS))
def test_every_default_template_keeps_the_wording_rules(kind):
    assert discord_design.validate(kind, discord_design.default_template(kind)) == []


def test_a_template_breaking_a_wording_rule_cannot_be_saved():
    template = {**discord_design.default_template("news"), "description": "Werde Teil des Rudels – {text}"}
    errors = discord_design.validate("news", template)
    assert any("Rudel" in error and "Text" in error for error in errors)
    fine = {**discord_design.default_template("news"), "description": "Komm in die Community – {text}"}
    assert discord_design.validate("news", fine) == []


def test_welcome_follows_the_wording_rules_and_links_the_linktree():
    from services import discord_welcome

    assert discord_style.wording_problems(discord_welcome.DEFAULT_TEXT) == []
    assert discord_style.INVITE in discord_welcome.DEFAULT_TEXT and discord_style.FAST_LAP in discord_welcome.DEFAULT_TEXT
    assert {"label": "Alle Links", "url": "https://linktr.ee/TheLionSquadeSports"} in discord_welcome.BUTTONS


def test_the_bot_calls_it_fast_lap_challenge():
    from services import discord_targets

    assert discord_targets.EVENTS["f1.new_leader"]["label"].startswith(discord_style.FAST_LAP)


def test_website_values_get_the_brand_wording_for_discord():
    assert discord_style.brand_wording("Fast Lap") == "Fast Lap Challenge"
    assert discord_style.brand_wording("Fast Lap Challenge") == "Fast Lap Challenge"
    assert discord_style.brand_wording("3 Fast Laps") == "3 Fast Laps" and discord_style.brand_wording(None) == ""
