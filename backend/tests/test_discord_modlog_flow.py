"""Moderations-Protokoll je Server (#2254): Ereignisse aus Discord werden kompakte Meldungen im eingestellten Kanal,
nie mit Inhalt einer Nachricht und ohne Ping; Bann, Entbann, Kick und Timeout eines verknüpften Kontos stehen zwei
Jahre in der Personen-Ansicht der Moderation und in der Auskunft (ohne wer es war)."""
import pathlib
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import discord_bot, discord_guilds, discord_modlog, discord_style, personal_data  # noqa: E402

MAIN = "500000000000000001"
SUB = "500000000000000002"
LOG = "100000000000000077"
MEMBER = "300000000000000001"
MOD = "300000000000000002"
ALL = {key: True for key, _, _ in discord_guilds.PERMISSIONS}


def seen(guild_id, name):
    return {"guild_id": guild_id, "name": name, "icon_url": None, "member_count": 42, "bot_permissions": dict(ALL)}


def audit(action, target=None, user=None, reason=None, before=None, after=None):
    return NS(action=NS(name=action), target=target, user=user, reason=reason,
              changes=NS(before=NS(**(before or {})), after=NS(**(after or {}))))


def person(discord_id, name, bot=False):
    return NS(id=int(discord_id), display_name=name, bot=bot)


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


class Sender:
    def __init__(self):
        self.sent = []

    async def __call__(self, channel_id, embed):
        self.sent.append({"channel_id": channel_id, **embed})
        return {"ok": True, "message_id": "1", "channel_id": channel_id}


async def servers(db):
    await discord_guilds.reconcile(db, [seen(MAIN, "Haupt"), seen(SUB, "CoD")], configured_main=MAIN)
    await discord_guilds.update_guild(db, SUB, {"enabled": True})


def test_settings_default_off_every_kind_switchable_and_checked():
    cfg = discord_modlog.config({})
    assert cfg["channel_id"] is None and all(entry["on"] for entry in cfg["events"])
    assert [entry["key"] for entry in cfg["events"]] == list(discord_modlog.KEYS)
    patched = discord_modlog.checked_patch({}, {"channel_id": LOG, "events": {"message_edit": False, "invites": False}})
    assert patched == {"channel_id": LOG, "off": ["invites", "message_edit"]}
    again = discord_modlog.checked_patch({"modlog": patched}, {"events": {"invites": True}})
    assert again == {"channel_id": LOG, "off": ["message_edit"]}, "nur die genannte Art ändert sich, der Kanal bleibt"
    with pytest.raises(discord_modlog.ModlogError, match="Kanal-ID"):
        discord_modlog.checked_patch({}, {"channel_id": "abc"})
    with pytest.raises(discord_modlog.ModlogError, match="kennt das Protokoll nicht"):
        discord_modlog.checked_patch({}, {"events": {"everything": True}})
    row = {"enabled": True, "modlog": again}
    assert discord_modlog.wants(row, "ban") == LOG and discord_modlog.wants(row, "message_edit") is None
    assert discord_modlog.wants({**row, "enabled": False}, "ban") is None, "ausgeschalteter Server schreibt nichts"
    assert discord_modlog.wants({**row, "left_at": "2026-12-01"}, "ban") is None


def test_audit_entries_become_events_with_actor_and_reason():
    target, mod = person(MEMBER, "Spieler"), person(MOD, "Moderatorin")
    ban = discord_modlog.from_audit(audit("ban", target, mod, "Spam"))
    assert ban["kind"] == "ban" and ban["target"]["id"] == MEMBER and ban["actor"]["name"] == "Moderatorin" and ban["reason"] == "Spam"
    until = datetime(2026, 12, 20, 12, tzinfo=timezone.utc)
    timeout = discord_modlog.from_audit(audit("member_update", target, mod, before={"timed_out_until": None}, after={"timed_out_until": until}))
    assert timeout["kind"] == "timeout" and timeout["until"] == until.isoformat() and timeout["lifted"] is False
    lifted = discord_modlog.from_audit(audit("member_update", target, mod, before={"timed_out_until": until}, after={"timed_out_until": None}))
    assert lifted["kind"] == "timeout" and lifted["lifted"] is True
    nick = discord_modlog.from_audit(audit("member_update", target, mod, before={"nick": "Alt"}, after={"nick": "Neu"}))
    assert nick["kind"] == "nick" and (nick["before"], nick["after"]) == ("Alt", "Neu")
    roles = discord_modlog.from_audit(audit("member_role_update", target, mod, before={"roles": [NS(name="Gast")]}, after={"roles": [NS(name="Mitglied")]}))
    assert roles["kind"] == "member_roles" and roles["added"] == ["Mitglied"] and roles["removed"] == ["Gast"]
    channel = discord_modlog.from_audit(audit("channel_delete", NS(id=1, name="alt"), mod))
    assert channel["kind"] == "channels" and channel["step"] == "delete"
    invite = discord_modlog.from_audit(audit("invite_create", None, mod, after={"code": "abc123"}))
    assert invite["kind"] == "invites" and invite["name"] == "abc123"
    assert discord_modlog.from_audit(audit("emoji_create", None, mod)) is None, "was das Protokoll nicht führt, fällt weg"
    uncached = audit("kick", target, None)
    uncached.user_id = int(MOD)
    assert discord_modlog.from_audit(uncached)["actor"]["id"] == MOD, "Moderator nicht im Speicher: wenigstens die Kennung"


def test_join_shows_account_age_and_flags_new_accounts():
    now = datetime(2026, 12, 17, tzinfo=timezone.utc)
    fresh = discord_modlog.from_join(NS(id=1, display_name="Neu", bot=False, created_at=now - timedelta(days=2)), now=now)
    assert fresh["account_age_days"] == 2 and fresh["new_account"] is True
    assert "Neues Konto" in discord_modlog.embed(fresh)["description"]
    old = discord_modlog.from_join(NS(id=1, display_name="Alt", bot=False, created_at=now - timedelta(days=400)), now=now)
    assert old["new_account"] is False and "Neues Konto" not in discord_modlog.embed(old)["description"]


def test_messages_never_carry_content_and_preview_updates_are_no_edits():
    cached = NS(author=person(MEMBER, "Spieler"), content="geheim")
    deleted = discord_modlog.from_raw_delete(NS(channel_id=5, message_id=6, cached_message=cached))
    text = discord_modlog.embed(deleted)["description"]
    assert "geheim" not in text and "Inhalt wird nicht gelesen" in text and "<#5>" in text
    assert discord_modlog.from_raw_edit(NS(channel_id=5, message_id=6, cached_message=None, data={"embeds": []})) is None
    edited = discord_modlog.from_raw_edit(NS(channel_id=5, message_id=6, cached_message=None,
                                             data={"edited_timestamp": "2026-12-17T10:00:00+00:00", "content": "geheim",
                                                   "author": {"id": MEMBER, "username": "spieler"}}))
    assert edited["target"]["id"] == MEMBER and "geheim" not in str(discord_modlog.embed(edited))


def test_embeds_are_compact_coloured_and_without_thumbnail():
    out = discord_modlog.embed({"kind": "ban", "target": {"id": MEMBER, "name": "Spieler"}, "actor": None, "reason": None})
    assert out["color"] == discord_modlog.COLORS["ban"] and out["compact"] is True
    styled = discord_style.apply_style(out, logo="https://example.org/logo.png")
    assert "thumbnail" not in styled and "compact" not in styled and styled["color"] == discord_modlog.COLORS["ban"]
    assert discord_style.apply_style({"title": "x"}, logo="https://example.org/logo.png")["thumbnail"], "andere Meldungen unverändert"


@pytest.mark.asyncio
async def test_events_go_to_the_servers_channel_and_measures_into_the_record(flow):
    db = flow.db
    await servers(db)
    user = await flow.add_user(name="spieler")
    await db.platform_links.insert_one({"user_id": user["id"], "platform": "discord", "external_id": MEMBER})
    send = Sender()
    ban = discord_modlog.from_audit(audit("ban", person(MEMBER, "Spieler"), person(MOD, "Moderatorin"), "Spam"))

    # Ohne Kanal: nichts im Discord, aber die Maßnahme steht in der Akte.
    result = await discord_modlog.handle(db, SUB, ban, send)
    assert result["sent"] is False and result["user_id"] == user["id"] and send.sent == []
    row = await db.discord_moderation_log.find_one({"user_id": user["id"]}, {"_id": 0})
    assert row["kind"] == "ban" and row["guild_name"] == "CoD" and row["reason"] == "Spam" and row["actor_name"] == "Moderatorin"
    expires = row["expires_at"] if row["expires_at"].tzinfo else row["expires_at"].replace(tzinfo=timezone.utc)
    assert timedelta(days=729) < expires - datetime.fromisoformat(row["created_at"]) <= timedelta(days=730), "zwei Jahre"

    await discord_guilds.update_guild(db, SUB, {"modlog": {"channel_id": LOG, "events": {"member_join": False}}})
    assert (await discord_modlog.handle(db, SUB, ban, send))["sent"] is True
    assert send.sent[-1]["channel_id"] == LOG and send.sent[-1]["title"] == "Bann"
    join = discord_modlog.from_join(NS(id=int(MEMBER), display_name="Spieler", bot=False, created_at=None))
    assert (await discord_modlog.handle(db, SUB, join, send))["sent"] is False, "Art abgeschaltet"
    bot_join = discord_modlog.from_join(NS(id=1, display_name="Bot", bot=True, created_at=None))
    await discord_guilds.update_guild(db, SUB, {"modlog": {"events": {"member_join": True}}})
    assert (await discord_modlog.handle(db, SUB, bot_join, send))["reason"] == "skipped", "Bots rauschen nicht"
    # Nicht verknüpft: Meldung ja, Akte nein. Auf dem Hauptserver ohne Kanal: nichts.
    stranger = discord_modlog.from_audit(audit("kick", person("300000000000000009", "Fremd"), person(MOD, "Mod")))
    assert (await discord_modlog.handle(db, SUB, stranger, send))["user_id"] is None
    assert (await discord_modlog.handle(db, MAIN, stranger, send))["sent"] is False
    assert await db.discord_moderation_log.count_documents({}) == 2


@pytest.mark.asyncio
async def test_record_shows_in_moderation_people_and_in_the_export_without_moderator(flow):
    db = flow.db
    await servers(db)
    user = await flow.add_user(name="spieler")
    await db.platform_links.insert_one({"user_id": user["id"], "platform": "discord", "external_id": MEMBER})
    until = datetime.now(timezone.utc) + timedelta(hours=1)
    event = discord_modlog.from_audit(audit("member_update", person(MEMBER, "Spieler"), person(MOD, "Moderatorin"), "Ton",
                                            before={"timed_out_until": None}, after={"timed_out_until": until}))
    await discord_modlog.handle(db, SUB, event, Sender())

    admin = await flow.add_user(role="moderator", name="mod")
    flow.act_as(admin)
    people = (await flow.get("/api/moderation/people")).json()
    row = next(entry for entry in people if entry["user_id"] == user["id"])
    assert row["discord"] == 1
    detail = (await flow.get(f"/api/moderation/people/{user['id']}")).json()
    assert [(entry["label"], entry["guild_name"], entry["actor_name"]) for entry in detail["discord"]] == [("Timeout", "CoD", "Moderatorin")]

    exported = discord_modlog.export_row(await db.discord_moderation_log.find_one({}, {"_id": 0}))
    assert exported["kind"] == "timeout" and "actor_name" not in exported and "actor_user_id" not in exported


@pytest.mark.asyncio
async def test_guild_route_saves_the_log_and_lists_kinds(flow):
    db = flow.db
    await servers(db)
    admin = await flow.add_user(role="club_admin", name="admin")
    flow.act_as(admin)
    saved = await flow.patch(f"/api/settings/discord/guilds/{MAIN}", json={"modlog": {"channel_id": LOG, "events": {"invites": False}}})
    assert saved.status_code == 200 and saved.json()["modlog"] == {"channel_id": LOG, "off": ["invites"]}
    assert (await flow.patch(f"/api/settings/discord/guilds/{MAIN}", json={"modlog": {"channel_id": "x"}})).status_code == 400
    listing = (await flow.get("/api/settings/discord/guilds")).json()["guilds"]
    main = next(row for row in listing if row["guild_id"] == MAIN)
    assert main["modlog"]["channel_id"] == LOG
    assert {entry["key"]: entry["on"] for entry in main["modlog"]["events"]}["invites"] is False


def test_the_record_is_registered_with_its_deadline():
    entry = personal_data.PERSONAL[discord_modlog.COLLECTION]
    assert entry.erasure == personal_data.EXPIRES and "zwei Jahre" in entry.note and entry.export == ("discord_moderation",)


@pytest.mark.asyncio
async def test_bot_helper_never_raises(flow, monkeypatch):
    async def broken(*args, **kwargs):
        raise RuntimeError("weg")

    monkeypatch.setattr(discord_modlog, "handle", broken)
    runner = NS(send_embed=None, last_action="")
    await discord_bot.modlog(runner, flow.db, MAIN, {"kind": "ban"})
    await discord_bot.modlog(runner, flow.db, None, {"kind": "ban"})
    assert runner.last_action == ""
