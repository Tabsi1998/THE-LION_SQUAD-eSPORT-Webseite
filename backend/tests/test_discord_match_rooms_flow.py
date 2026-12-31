"""Matchräume im Discord (#1672) durch die echte Anwendung - ohne Netz: der Bot und die Räume sind nachgestellt.

Geprüft: ein Raum nur mit Schalter, Kategorie und verknüpftem Konto in beiden Teams; nur Verknüpfte kommen hinein, gesperrte nie;
höchstens einer je Spiel, auch bei zwei Läufen; kein Raum ohne Termin oder weit vor dem Termin; erste Nachricht mit Matchseite und
Ergebnis; gescheiterter Versuch wird nach der Frist wiederholt, höchstens dreimal, Speichern gibt ihn wieder frei, Bot offline zählt
nicht; die Spieler im Raum werden abgeglichen; nach dem Ergebnis oder dem Ende des Turniers archiviert, nach der Frist gelöscht;
Online-Turnier ohne Liga; Einstellung nur mit dem Recht „Season konfigurieren“ bzw. Bereich Turniere; die Rechte im Kanal
(Discord-Schicht). Erfundene Namen."""
import pathlib
import sys
from datetime import timedelta
from types import SimpleNamespace

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from database import unique_index  # noqa: E402
from flow_harness import make_flow, new_id  # noqa: E402
from league_match_world import world as league_world  # noqa: E402
from models import now_utc  # noqa: E402
from services import discord_match_rooms, match_rooms  # noqa: E402

GUILD = "100000000000000001"
CATEGORY = "100000000000000002"
ROLE = "100000000000000003"
ADMIN = "/api/admin"


class Target(SimpleNamespace):
    """Rolle oder Mitglied - wie bei discord.py als Schlüssel der Rechte nutzbar."""

    __hash__ = object.__hash__


class FakeRooms:
    def __init__(self):
        self.created: list[dict] = []
        self.archived: list[dict] = []
        self.deleted: list[tuple] = []
        self.joined: list[list[str]] = []
        self.removed: list[list[str]] = []
        self.inside: set[str] = set()
        self.fail_with: str | None = None
        self.counter = 0

    async def create_room(self, **kwargs):
        if self.fail_with:
            return {"ok": False, "reason": self.fail_with}
        self.counter += 1
        self.created.append(kwargs)
        self.inside |= set(kwargs["discord_user_ids"])
        return {"ok": True, "guild_id": kwargs["guild_id"], "text_channel_id": f"50000000000000{self.counter:02d}1",
                "voice_channel_id": f"50000000000000{self.counter:02d}2", "role_id": kwargs["role_id"] or ROLE, "missing": []}

    async def add_members(self, **kwargs):
        # Wie Discord: wer schon Rechte hat, zählt nicht noch einmal; wer keine hat, wird nicht entfernt.
        new = [uid for uid in kwargs["discord_user_ids"] if uid not in self.inside]
        gone = [uid for uid in kwargs.get("remove_ids") or [] if uid in self.inside]
        if new:
            self.joined.append(new)
        if gone:
            self.removed.append(gone)
        self.inside = (self.inside | set(new)) - set(gone)
        return {"ok": True, "added": len(new), "removed": len(gone)}

    async def archive_room(self, **kwargs):
        self.archived.append(kwargs)
        return {"ok": True}

    async def delete_room(self, text_channel_id, voice_channel_id=""):
        self.deleted.append((text_channel_id, voice_channel_id))
        return {"ok": True}


class FakeBot:
    def __init__(self):
        self.posts: list[dict] = []

    async def send_embed(self, channel_id, embed, buttons=None, **kwargs):
        self.posts.append({"channel_id": channel_id, "embed": embed, "buttons": buttons or []})
        return {"ok": True, "message_id": "1", "channel_id": channel_id}


@pytest_asyncio.fixture
async def flow(monkeypatch):
    monkeypatch.setenv("FRONTEND_URL", "https://lionsquad.at")
    instance, shutdown = make_flow()
    from services import discord_runtime

    rooms, fake_bot = FakeRooms(), FakeBot()
    for name in ("create_room", "add_members", "archive_room", "delete_room"):
        monkeypatch.setattr(discord_match_rooms, name, getattr(rooms, name))
    monkeypatch.setattr(discord_runtime.bot, "send_embed", fake_bot.send_embed)
    instance.rooms, instance.bot = rooms, fake_bot
    # Derselbe Index wie im Betrieb (database.py) - auf echter MongoDB legt make_flow ihn schon an, ein zweiter Name scheitert.
    await unique_index(instance.db.discord_match_rooms, "match_id", "discord_match_rooms_match")
    await instance.db.settings.update_one({"id": "discord"}, {"$set": {"enabled": True, "bot_enabled": True, "bot_guild_id": GUILD}},
                                          upsert=True)
    try:
        yield instance
    finally:
        await shutdown()


async def link(flow, user: dict, discord_id: str) -> None:
    await flow.db.platform_links.insert_one({"id": new_id(), "user_id": user["id"], "platform": "discord", "external_id": discord_id})


async def setup(flow, *, enabled=True, link_both=True, scheduled_in_hours: float = 2) -> dict:
    """Zwei Co-Teams, ein Spiel in zwei Stunden; Season mit eingeschalteten Matchräumen; Kapitän und Mila (Löwen) und Falke1 verknüpft."""
    w = await league_world(flow)
    await flow.db.leagues.insert_one({"id": "liga", "name": "Probe-Liga", "slug": "probe-liga"})
    settings = {"enabled": enabled, "category_id": CATEGORY, "lead_hours": 72, "keep_hours": 24}
    await flow.db.league_seasons.insert_one({"id": w["season_id"], "league_id": "liga", "status": "active", match_rooms.FIELD: settings})
    when = (now_utc() + timedelta(hours=scheduled_in_hours)).isoformat() if scheduled_in_hours is not None else None
    await flow.db.matches_v2.update_one({"id": w["match"]["id"]}, {"$set": {"scheduled_at": when, "status": "scheduled"}})
    await link(flow, w["users"]["Kapitaen"], "300000000000000001")
    await link(flow, w["users"]["Mila"], "300000000000000002")
    if link_both:
        await link(flow, w["users"]["Falke1"], "300000000000000003")
    return w


async def room(flow, w) -> dict | None:
    return await flow.db.discord_match_rooms.find_one({"match_id": w["match"]["id"]}, {"_id": 0})


# ---------------------------------------------------------------- Anlegen

@pytest.mark.asyncio
async def test_room_opens_once_for_both_teams_and_the_lead(flow):
    w = await setup(flow)
    first = await match_rooms.sweep(flow.db)
    assert first["opened"] == 1
    second = await match_rooms.sweep(flow.db)
    assert second["opened"] == 0
    assert len(flow.rooms.created) == 1
    created = flow.rooms.created[0]
    assert created["guild_id"] == GUILD and created["category_id"] == CATEGORY
    assert sorted(created["discord_user_ids"]) == ["300000000000000001", "300000000000000002", "300000000000000003"]
    # Ohne eigene Rolle: die Bot-Rolle „Turnierleitung“.
    assert created["role_id"] == "" and created["role_name"] == "Turnierleitung"
    stored = await room(flow, w)
    assert stored["state"] == "open" and stored["text_channel_id"] and stored["voice_channel_id"]
    post = flow.bot.posts[0]
    assert post["channel_id"] == stored["text_channel_id"]
    urls = [button["url"] for button in post["buttons"]]
    assert urls == [f"https://lionsquad.at/matches/{w['match']['id']}", f"https://lionsquad.at/matches/{w['match']['id']}#ergebnis"]
    assert "gegen" in post["embed"]["title"]


@pytest.mark.asyncio
async def test_no_room_without_switch_link_or_schedule(flow):
    w = await setup(flow, enabled=False)
    assert (await match_rooms.sweep(flow.db))["opened"] == 0
    await flow.db.league_seasons.update_one({"id": w["season_id"]}, {"$set": {f"{match_rooms.FIELD}.enabled": True}})
    await flow.db.matches_v2.update_one({"id": w["match"]["id"]}, {"$set": {"scheduled_at": None}})
    assert (await match_rooms.sweep(flow.db))["opened"] == 0
    far = (now_utc() + timedelta(days=10)).isoformat()
    await flow.db.matches_v2.update_one({"id": w["match"]["id"]}, {"$set": {"scheduled_at": far}})
    assert (await match_rooms.sweep(flow.db))["opened"] == 0
    # Ein laufendes Spiel bekommt den Raum auch ohne passenden Termin.
    await flow.db.matches_v2.update_one({"id": w["match"]["id"]}, {"$set": {"scheduled_at": None, "status": "in_progress"}})
    assert (await match_rooms.sweep(flow.db))["opened"] == 1
    assert flow.rooms.created


@pytest.mark.asyncio
async def test_no_room_when_one_team_has_no_linked_account(flow):
    w = await setup(flow, link_both=False)
    assert (await match_rooms.sweep(flow.db))["opened"] == 0
    assert flow.rooms.created == [] and await room(flow, w) is None
    # Verknüpft das Team später, entsteht der Raum beim nächsten Lauf.
    await link(flow, w["users"]["Falke2"], "300000000000000004")
    assert (await match_rooms.sweep(flow.db))["opened"] == 1


@pytest.mark.asyncio
async def test_banned_account_stays_outside(flow):
    w = await setup(flow)
    await flow.db.users.update_one({"id": w["users"]["Mila"]["id"]}, {"$set": {"is_banned": True}})
    await match_rooms.sweep(flow.db)
    assert "300000000000000002" not in flow.rooms.created[0]["discord_user_ids"]


@pytest.mark.asyncio
async def test_nothing_happens_with_discord_off(flow):
    await setup(flow)
    await flow.db.settings.update_one({"id": "discord"}, {"$set": {"bot_enabled": False}})
    assert await match_rooms.sweep(flow.db) == {"opened": 0, "joined": 0, "archived": 0, "deleted": 0}
    assert flow.rooms.created == []


@pytest.mark.asyncio
async def test_failed_attempt_is_retried_given_up_after_three_and_freed_by_saving(flow):
    w = await setup(flow)
    flow.rooms.fail_with = "forbidden"
    now = now_utc()
    await match_rooms.sweep(flow.db, now=now)
    stored = await room(flow, w)
    assert stored["state"] == "failed" and stored["reason"] == "forbidden" and stored["attempts"] == 1
    await match_rooms.sweep(flow.db, now=now + timedelta(minutes=5))
    assert (await room(flow, w))["attempts"] == 1
    await match_rooms.sweep(flow.db, now=now + timedelta(minutes=31))
    await match_rooms.sweep(flow.db, now=now + timedelta(minutes=62))
    stored = await room(flow, w)
    assert stored["attempts"] == 3 and stored["state"] == "given_up"
    flow.rooms.fail_with = None
    await match_rooms.sweep(flow.db, now=now + timedelta(minutes=120))
    assert flow.rooms.created == []
    flow.act_as(w["staff"])
    url = f"{ADMIN}/leagues/seasons/{w['season_id']}/discord/match-rooms"
    answer = (await flow.get(url)).json()
    assert answer["counts"]["given_up"] == 1 and "Rechte" in answer["problem"]
    # Die Leitung hat die Rechte gerichtet und speichert einmal (auch ohne Änderung): das Spiel ist wieder frei.
    saved = (await flow.put(url, json={})).json()
    assert saved["counts"]["given_up"] == 0 and saved["problem"] is None
    assert (await match_rooms.sweep(flow.db))["opened"] == 1
    assert (await room(flow, w))["state"] == "open"
    assert (await flow.get(url)).json()["problem"] is None


@pytest.mark.asyncio
async def test_bot_offline_and_full_category_use_no_attempt(flow):
    w = await setup(flow)
    now = now_utc()
    for step, reason in enumerate(["bot_offline", "category_full"] * 3):
        flow.rooms.fail_with = reason
        await match_rooms.sweep(flow.db, now=now + timedelta(minutes=31 * step))
        stored = await room(flow, w)
        assert stored["state"] == "failed" and stored["attempts"] == 0 and stored["reason"] == reason
    flow.rooms.fail_with = None
    assert (await match_rooms.sweep(flow.db, now=now + timedelta(hours=4)))["opened"] == 1


@pytest.mark.asyncio
async def test_a_run_asks_discord_only_a_few_times(flow, monkeypatch):
    w = await setup(flow)
    second = {**w["match"], "id": new_id(), "scheduled_at": w["match"].get("scheduled_at")}
    match = await flow.db.matches_v2.find_one({"id": w["match"]["id"]}, {"_id": 0})
    await flow.db.matches_v2.insert_one({**match, "id": second["id"]})
    calls = []
    original = flow.rooms.create_room

    async def counting(**kwargs):
        calls.append(kwargs["name"])
        return await original(**kwargs)

    monkeypatch.setattr(discord_match_rooms, "create_room", counting)
    monkeypatch.setattr(match_rooms, "MAX_TRIES_PER_RUN", 1)
    flow.rooms.fail_with = "http"
    await match_rooms.sweep(flow.db)
    assert len(calls) == 1
    flow.rooms.fail_with = None
    monkeypatch.setattr(match_rooms, "MAX_TRIES_PER_RUN", 20)
    assert (await match_rooms.sweep(flow.db, now=now_utc() + timedelta(minutes=31)))["opened"] == 2


async def _stuck(flow, w, *, minutes_ago: int, attempts: int = 1) -> None:
    """Ein Eintrag, der nach einem Absturz mitten im Anlegen auf „creating“ liegen blieb."""
    at = (now_utc() - timedelta(minutes=minutes_ago)).isoformat()
    await flow.db.discord_match_rooms.insert_one({"id": new_id(), "match_id": w["match"]["id"], "tournament_id": w["match"]["tournament_id"],
                                                  "season_id": w["season_id"], "state": "creating", "attempts": attempts,
                                                  "created_at": at, "updated_at": at})


@pytest.mark.asyncio
async def test_stuck_creating_entry_is_taken_over_after_the_wait(flow):
    w = await setup(flow)
    await _stuck(flow, w, minutes_ago=5)
    counts = await match_rooms.sweep(flow.db)
    assert counts["opened"] == 0 and flow.rooms.created == []
    await flow.db.discord_match_rooms.delete_many({})
    await _stuck(flow, w, minutes_ago=match_rooms.STALE_MINUTES + 1)
    counts = await match_rooms.sweep(flow.db)
    assert counts["opened"] == 1 and len(flow.rooms.created) == 1
    stored = await room(flow, w)
    assert stored["state"] == "open" and stored["attempts"] == 2


@pytest.mark.asyncio
async def test_stuck_creating_entry_without_attempts_left_is_given_up(flow):
    w = await setup(flow)
    await _stuck(flow, w, minutes_ago=match_rooms.STALE_MINUTES + 1, attempts=match_rooms.MAX_ATTEMPTS)
    counts = await match_rooms.sweep(flow.db)
    assert counts["opened"] == 0 and flow.rooms.created == []
    stored = await room(flow, w)
    assert stored["state"] == "given_up" and stored["reason"] == "stale"


# ---------------------------------------------------------------- Später verknüpft

@pytest.mark.asyncio
async def test_player_who_links_later_joins_the_open_room(flow):
    w = await setup(flow)
    assert (await match_rooms.sweep(flow.db))["opened"] == 1
    assert (await match_rooms.sweep(flow.db))["joined"] == 0
    await link(flow, w["users"]["Falke2"], "300000000000000004")
    assert (await match_rooms.sweep(flow.db))["joined"] == 1
    assert flow.rooms.joined == [["300000000000000004"]]
    assert (await room(flow, w))["members"] == 4
    # Gesperrt oder Konto getrennt: raus aus dem Raum. Wen die Leitung von Hand dazunahm, fasst der Job nicht an.
    flow.rooms.inside.add("399999999999999999")
    await flow.db.users.update_one({"id": w["users"]["Mila"]["id"]}, {"$set": {"is_banned": True}})
    await flow.db.platform_links.delete_one({"user_id": w["users"]["Falke2"]["id"]})
    await match_rooms.sweep(flow.db)
    assert flow.rooms.removed == [["300000000000000002", "300000000000000004"]]
    assert "399999999999999999" in flow.rooms.inside
    stored = await room(flow, w)
    assert stored["members"] == 2 and stored["discord_user_ids"] == ["300000000000000001", "300000000000000003"]
    assert (await match_rooms.sweep(flow.db))["joined"] == 0 and len(flow.rooms.removed) == 1
    # Nach dem Ergebnis kommt niemand mehr dazu.
    await flow.db.matches_v2.update_one({"id": w["match"]["id"]}, {"$set": {"status": "completed"}})
    await link(flow, w["users"]["Tom"], "300000000000000005")
    assert (await match_rooms.sweep(flow.db))["joined"] == 0
    assert len(flow.rooms.joined) == 1


# ---------------------------------------------------------------- Archivieren und Löschen

@pytest.mark.asyncio
async def test_room_is_archived_after_the_result_and_deleted_after_the_wait(flow):
    w = await setup(flow)
    now = now_utc()
    await match_rooms.sweep(flow.db, now=now)
    stored = await room(flow, w)
    # Noch offen: nichts archiviert.
    assert (await match_rooms.sweep(flow.db, now=now))["archived"] == 0
    await flow.db.matches_v2.update_one({"id": w["match"]["id"]}, {"$set": {"status": "completed"}})
    later = now + timedelta(minutes=5)
    assert (await match_rooms.sweep(flow.db, now=later))["archived"] == 1
    archived = flow.rooms.archived[0]
    assert archived["text_channel_id"] == stored["text_channel_id"] and archived["voice_channel_id"] == stored["voice_channel_id"]
    assert archived["name"].startswith("archiv-")
    assert flow.bot.posts[-1]["embed"]["title"] == "Raum archiviert"
    assert (await room(flow, w))["state"] == "archived"
    # Kein zweites Archivieren, kein neuer Raum für das fertige Spiel.
    assert (await match_rooms.sweep(flow.db, now=later + timedelta(hours=1)))["archived"] == 0
    assert len(flow.rooms.created) == 1 and flow.rooms.deleted == []
    assert (await match_rooms.sweep(flow.db, now=later + timedelta(hours=25)))["deleted"] == 1
    assert flow.rooms.deleted == [(stored["text_channel_id"], stored["voice_channel_id"])]
    gone = await room(flow, w)
    # Nach dem Löschen bleibt kein Bezug zu Personen: die Discord-Kennungen der Spieler sind weg (Kontolöschung, Auskunft).
    assert gone["state"] == "deleted" and stored["discord_user_ids"] and gone["discord_user_ids"] == []


@pytest.mark.asyncio
async def test_room_of_a_deleted_match_is_archived(flow):
    w = await setup(flow)
    await match_rooms.sweep(flow.db)
    await flow.db.matches_v2.delete_one({"id": w["match"]["id"]})
    assert (await match_rooms.sweep(flow.db))["archived"] == 1


@pytest.mark.asyncio
async def test_room_of_a_never_played_match_is_archived_when_the_tournament_ends(flow):
    w = await setup(flow)
    await match_rooms.sweep(flow.db)
    assert (await match_rooms.sweep(flow.db))["archived"] == 0
    await flow.db.tournaments.update_one({"id": w["tournament"]["id"]}, {"$set": {"status": "completed"}})
    assert (await match_rooms.sweep(flow.db))["archived"] == 1
    assert (await room(flow, w))["state"] == "archived"


# ---------------------------------------------------------------- Online-Turnier

@pytest.mark.asyncio
async def test_online_tournament_without_league(flow):
    w = await setup(flow, enabled=False)
    await flow.db.tournaments.update_one({"id": w["tournament"]["id"]}, {"$unset": {"league_context": ""}})
    flow.act_as(w["staff"])
    url = f"{ADMIN}/tournaments/{w['tournament']['id']}/discord/match-rooms"
    response = await flow.put(url, json={"enabled": True, "category_id": CATEGORY, "lead_role_id": ROLE})
    assert response.status_code == 200, response.text
    assert response.json()["settings"]["lead_role_id"] == ROLE
    assert (await match_rooms.sweep(flow.db))["opened"] == 1
    assert flow.rooms.created[0]["role_id"] == ROLE
    # Vor Ort: keine Matchräume.
    await flow.db.tournaments.update_one({"id": w["tournament"]["id"]}, {"$set": {"event_mode": "local"}})
    assert (await flow.get(url)).status_code == 422


# ---------------------------------------------------------------- Einstellung und Rechte

@pytest.mark.asyncio
async def test_season_setting_rights_and_checks(flow):
    w = await setup(flow, enabled=False)
    url = f"{ADMIN}/leagues/seasons/{w['season_id']}/discord/match-rooms"
    reader = await flow.add_user(name="Nur Kader")
    await flow.db.league_staff.insert_one({"id": new_id(), "league_id": "liga", "user_id": reader["id"], "capabilities": ["roster"],
                                           "created_at": now_utc().isoformat()})
    flow.act_as(reader)
    assert (await flow.get(url)).status_code == 200
    assert (await flow.put(url, json={"enabled": True})).status_code == 403
    player = w["users"]["Kapitaen"]
    flow.act_as(player)
    assert (await flow.get(url)).status_code == 403
    configurer = await flow.add_user(name="Season-Leitung")
    await flow.db.league_staff.insert_one({"id": new_id(), "league_id": "liga", "user_id": configurer["id"], "capabilities": ["season"],
                                           "created_at": now_utc().isoformat()})
    flow.act_as(configurer)
    await flow.db.league_seasons.update_one({"id": w["season_id"]}, {"$unset": {match_rooms.FIELD: ""}})
    missing = await flow.put(url, json={"enabled": True})
    assert missing.status_code == 422 and "Kategorie" in missing.json()["detail"]
    wrong = await flow.put(url, json={"enabled": True, "category_id": "kanal"})
    assert wrong.status_code == 422
    saved = await flow.put(url, json={"enabled": True, "category_id": CATEGORY, "keep_hours": 0})
    assert saved.status_code == 200 and saved.json()["settings"]["enabled"] is True
    logged = await flow.db.audit_logs.find_one({"action": "match_rooms.settings"}, {"_id": 0})
    assert logged["actor_id"] == configurer["id"] and logged["data"]["to"]["category_id"] == CATEGORY


# ---------------------------------------------------------------- Rechte im Kanal (Discord-Schicht)

def test_overwrites_hide_the_room_from_everyone_else():
    import discord

    everyone, me, lead, player = (Target(name=name) for name in ("everyone", "bot", "lead", "player"))
    guild = SimpleNamespace(default_role=everyone, me=me)
    overwrites = discord_match_rooms.room_overwrites(discord, guild, [player], lead)
    assert overwrites[everyone].view_channel is False and overwrites[everyone].connect is False
    for target in (player, lead):
        rights = overwrites[target]
        assert rights.view_channel and rights.send_messages and rights.connect and rights.speak
        assert rights.mention_everyone is False
    assert overwrites[me].manage_channels is True
    archived = discord_match_rooms.archived_rights(discord)
    assert archived.view_channel is True and archived.send_messages is False


@pytest.mark.asyncio
async def test_archive_locks_players_but_not_the_lead(monkeypatch):
    import discord

    everyone, me = Target(id=1), Target(id=2)
    lead, player = Target(id=int(ROLE)), Target(id=4)
    guild = SimpleNamespace(default_role=everyone, me=me)
    edits, deleted = [], []

    class Channel:
        def __init__(self, kind):
            self.kind = kind
            self.guild = guild
            self.overwrites = {everyone: discord.PermissionOverwrite(view_channel=False), lead: discord_match_rooms.team_rights(discord),
                               player: discord_match_rooms.team_rights(discord)}

        async def delete(self, reason=None):
            deleted.append(self.kind)

        async def edit(self, **kwargs):
            edits.append(kwargs)

    channels = {"11": Channel("text"), "12": Channel("voice")}

    async def fake_room(_client, channel_id):
        return channels.get(channel_id), None if channel_id in channels else {"ok": False, "reason": "unknown_channel"}

    monkeypatch.setattr(discord_match_rooms, "_client", lambda: object())
    monkeypatch.setattr(discord_match_rooms, "_room", fake_room)
    result = await discord_match_rooms.archive_room(text_channel_id="11", voice_channel_id="12", name="archiv-a-vs-b", role_id=ROLE)
    assert result == {"ok": True}
    assert deleted == ["voice"]
    overwrites = edits[0]["overwrites"]
    assert edits[0]["name"] == "archiv-a-vs-b"
    assert overwrites[player].send_messages is False and overwrites[player].view_channel is True
    assert overwrites[lead].send_messages is True
    assert overwrites[everyone].view_channel is False


@pytest.mark.asyncio
async def test_add_members_only_touches_who_is_missing(monkeypatch):
    import discord

    present, newcomer, leaver = Target(id=4), Target(id=5), Target(id=7)
    calls = []

    class Channel:
        def __init__(self, kind, targets):
            self.kind = kind
            self.overwrites = {target: discord_match_rooms.team_rights(discord) for target in targets}

        async def set_permissions(self, target, overwrite=None, reason=None):
            if overwrite is None:
                calls.append((self.kind, target.id, "weg"))
                self.overwrites.pop(target, None)
                return
            calls.append((self.kind, target.id, overwrite.view_channel, overwrite.connect))
            self.overwrites[target] = overwrite

    # Ein halb gescheiterter Lauf: der Neue hat schon Rechte im Text-, aber nicht im Sprachkanal.
    channels = {"11": Channel("text", [present, newcomer, leaver]), "12": Channel("voice", [present, leaver])}
    guild = SimpleNamespace(id=int(GUILD))
    client = SimpleNamespace(get_guild=lambda _id: guild)

    async def fake_room(_client, channel_id):
        return channels.get(channel_id), None

    async def fake_member(_guild, discord_user_id):
        return {"4": present, "5": newcomer}.get(str(discord_user_id))

    monkeypatch.setattr(discord_match_rooms, "_client", lambda: client)
    monkeypatch.setattr(discord_match_rooms, "_room", fake_room)
    monkeypatch.setattr(discord_match_rooms, "_member", fake_member)
    same = await discord_match_rooms.add_members(text_channel_id="11", voice_channel_id="12", guild_id=GUILD, discord_user_ids=["4"])
    assert same == {"ok": True, "added": 0, "removed": 0} and calls == []
    result = await discord_match_rooms.add_members(text_channel_id="11", voice_channel_id="12", guild_id=GUILD,
                                                   discord_user_ids=["4", "5", "6"], remove_ids=["7", "4"])
    # 4 ist noch im Spiel und bleibt trotz ``remove_ids``; 6 ist nicht auf dem Server.
    assert result == {"ok": True, "added": 1, "removed": 1}
    assert calls == [("text", 7, "weg"), ("voice", 5, True, True), ("voice", 7, "weg")]
