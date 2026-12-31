"""Discord über Prozesse hinweg (#1803, Teil 4): Prozesse ohne Bot fragen den Leader, Vormerkungen landen bei ihm."""
import asyncio
import pathlib
import sys

import pytest
from mongomock_motor import AsyncMongoMockClient

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services import (  # noqa: E402
    discord_bracket_state, discord_embed_queue, discord_marks, discord_relay, discord_runtime, leader,
)


class _Election:
    def __init__(self, is_leader: bool):
        self.is_leader = is_leader

    def running(self) -> bool:
        return True


class _LeaderBot(discord_runtime.BotRunner):
    """Der Bot im Leader - verbunden, ohne Netz."""

    def __init__(self):
        super().__init__()
        self.dms = []

    async def send_dm(self, discord_user_id, embed, buttons=None, image=None, guild_id=None):
        self.dms.append((discord_user_id, embed, buttons, image, guild_id))
        return {"ok": True, "message_id": "77"}

    def status(self):
        return {"connected": True, "guild_name": "Leader", "running": True}

    def connected_guild_ids(self):
        return {"1", "2"}


@pytest.fixture
def db(monkeypatch):
    database = AsyncMongoMockClient()["relay_test"]
    monkeypatch.setattr(discord_relay, "_db", lambda: database)
    monkeypatch.setattr(discord_marks, "_db", lambda: database)
    monkeypatch.setattr(discord_relay, "POLL_SECONDS", 0.02)
    monkeypatch.setattr(discord_relay, "SERVE_IDLE_SECONDS", 0.02)
    monkeypatch.delenv("DISCORD_RELAY", raising=False)
    yield database
    leader.set_election(None)


def _as_follower():
    leader.set_election(_Election(is_leader=False))


def test_a_follower_sends_a_direct_message_through_the_leader(db):
    async def scenario():
        _as_follower()
        leader_bot = _LeaderBot()
        server = discord_relay.RelayServer(lambda: db, lambda: leader_bot)
        server.start()
        try:
            follower = discord_runtime.BotRunner()
            result = await follower.send_dm("123", {"title": "Erfolg"}, [{"label": "Ansehen", "url": "https://x"}], image=b"\x89PNG")
            status = await discord_relay.ask(follower, "status")
            guilds = await discord_relay.ask(follower, "connected_guild_ids")
        finally:
            await server.stop()
        return leader_bot, result, status, guilds, await db[discord_relay.COLLECTION].find({}).to_list(10)

    leader_bot, result, status, guilds, rows = asyncio.run(scenario())
    assert result == {"ok": True, "message_id": "77"}
    assert leader_bot.dms == [("123", {"title": "Erfolg"}, [{"label": "Ansehen", "url": "https://x"}], b"\x89PNG", None)]
    assert status["guild_name"] == "Leader"
    assert guilds == {"1", "2"}, "Mengen kommen als Menge zurück"
    assert {row["status"] for row in rows} == {"done"}


def test_without_a_leader_the_follower_answers_bot_offline_and_withdraws_the_call(db, monkeypatch):
    monkeypatch.setattr(discord_relay, "DEFAULT_TIMEOUT", 0.1)

    async def scenario():
        _as_follower()
        result = await discord_runtime.BotRunner().send_embed("1", {"title": "x"})
        return result, await db[discord_relay.COLLECTION].count_documents({})

    result, left = asyncio.run(scenario())
    assert result == {"ok": False, "reason": "bot_offline"}
    assert left == 0, "ein nicht abgeholter Auftrag darf später nicht doch noch laufen"


@pytest.mark.parametrize("election", [None, _Election(is_leader=True)])
def test_a_single_process_and_the_leader_never_relay(db, election):
    leader.set_election(election)
    runner = discord_runtime.BotRunner()
    assert discord_relay.forwarding(runner) is False
    assert asyncio.run(runner.send_embed("1", {"title": "x"})) == {"ok": False, "reason": "bot_offline"}
    assert asyncio.run(db[discord_relay.COLLECTION].count_documents({})) == 0


def test_the_emergency_brake_keeps_calls_local(db, monkeypatch):
    monkeypatch.setenv("DISCORD_RELAY", "0")
    _as_follower()
    assert discord_relay.forwarding(discord_runtime.BotRunner()) is False


def test_a_test_double_is_asked_directly(db):
    class _Fake:
        RELAY_CAPABLE = None  # kein echter Bot

        def status(self):
            return {"connected": False}

    _as_follower()
    assert asyncio.run(discord_relay.ask(_Fake(), "status")) == {"connected": False}


def test_every_relayed_method_is_wrapped_and_known():
    wrapped = {name for name, value in vars(discord_runtime.BotRunner).items() if getattr(value, "relayed_to_leader", False)}
    synchronous = {"status", "connected_guild_ids", "system_channel_id", "role_id"}
    assert wrapped | synchronous == set(discord_relay.RELAYED)
    assert not wrapped & synchronous


def test_every_bot_method_that_needs_the_connection_is_relayed():
    """Eine neue Bot-Methode mit Verbindung (wie ``unpin_message`` aus #2240) bliebe sonst im Prozess ohne Bot offline."""
    import inspect

    local = {"stop", "live_client"}  # Herunterfahren und Planer-Jobs, beide nur im eigenen Prozess
    needs_connection = set()
    for name, value in vars(discord_runtime.BotRunner).items():
        if name.startswith("_") or not callable(value):
            continue
        source = inspect.getsource(getattr(value, "__wrapped__", value))
        if "self._client" in source or "self.connected" in source:
            needs_connection.add(name)
    assert needs_connection - local <= set(discord_relay.RELAYED), sorted(needs_connection - local - set(discord_relay.RELAYED))


def test_the_leader_rejects_unknown_calls_and_runs_ticket_functions(monkeypatch):
    from services import discord_ticket_rooms

    async def fake_delete(channel_id):
        return {"ok": True, "deleted": channel_id}

    monkeypatch.setattr(discord_ticket_rooms, "delete_room", fake_delete)
    runner = discord_runtime.BotRunner()
    assert asyncio.run(discord_relay.execute(runner, "stop", [], {}))["reason"] == "error"
    assert asyncio.run(discord_relay.execute(runner, "ticket_rooms.delete_room", ["9"], {})) == {"ok": True, "deleted": "9"}
    with pytest.raises(ValueError):
        asyncio.run(discord_relay.call("stop"))


def test_marks_of_a_follower_reach_the_leader_sweep(db, monkeypatch):
    monkeypatch.setattr(discord_embed_queue, "_dirty", set())
    monkeypatch.setattr(discord_bracket_state, "_dirty", {})
    monkeypatch.setattr(discord_bracket_state, "_revise", set())
    monkeypatch.setattr(discord_bracket_state, "_version", {})

    async def scenario():
        _as_follower()
        discord_embed_queue.request_refresh("ranking", "unbekannt")
        discord_bracket_state.request_refresh("t1", final=True)
        discord_bracket_state.request_refresh("t1", revise=True)
        await discord_marks.flush()
        # Jetzt der Leader mit leerem Speicher (ein anderer Prozess).
        discord_embed_queue._dirty.clear()
        discord_bracket_state._dirty.clear()
        discord_bracket_state._revise.clear()
        leader.set_election(_Election(is_leader=True))
        from services import scheduler
        await scheduler._pull_discord_marks(db)
        return await db[discord_marks.COLLECTION].count_documents({})

    left = asyncio.run(scenario())
    assert discord_embed_queue.pending() == {"ranking"}
    assert discord_bracket_state.pending() == {"t1": True}
    assert discord_bracket_state.revising("t1")
    assert left == 0


def test_marks_stay_in_memory_without_an_election(db, monkeypatch):
    monkeypatch.setattr(discord_embed_queue, "_dirty", set())
    leader.set_election(None)

    async def scenario():
        discord_embed_queue.request_refresh("events")
        await discord_marks.flush()
        return await db[discord_marks.COLLECTION].count_documents({})

    assert asyncio.run(scenario()) == 0
    assert discord_embed_queue.pending() == {"events"}


def test_an_unclaimed_call_gives_up_after_the_pickup_window_not_the_full_timeout(db, monkeypatch):
    monkeypatch.setattr(discord_relay, "PICKUP_SECONDS", 0.1)

    async def scenario():
        _as_follower()
        loop = asyncio.get_running_loop()
        started = loop.time()
        result = await discord_relay.call("sync_roles")
        return result, loop.time() - started, await db[discord_relay.COLLECTION].count_documents({})

    result, waited, left = asyncio.run(scenario())
    assert result is discord_relay.NO_ANSWER
    assert waited < 5, "ohne Leader nicht die volle Frist von 120 s warten"
    assert left == 0


def test_a_claimed_call_waits_past_the_pickup_window_for_the_answer(db, monkeypatch):
    monkeypatch.setattr(discord_relay, "PICKUP_SECONDS", 0.05)

    async def scenario():
        _as_follower()

        async def slow_leader():
            while (row := await discord_relay.RelayServer(lambda: db, lambda: None).claim()) is None:
                await asyncio.sleep(0.01)
            await asyncio.sleep(0.2)
            await db[discord_relay.COLLECTION].update_one({"_id": row["_id"]}, {"$set": {"status": "done", "result": {"ok": True}}})

        worker = asyncio.create_task(slow_leader())
        result = await discord_relay.call("send_embed", ("1", {"title": "x"}))
        await worker
        return result

    assert asyncio.run(scenario()) == {"ok": True}


def test_rank_refresh_in_a_follower_runs_role_sync_through_the_leader(db, monkeypatch):
    from services import discord_rank_refresh

    monkeypatch.setattr(discord_rank_refresh, "REFRESH_DELAY", 0.01)
    synced = []

    class _Leader(_LeaderBot):
        async def sync_roles(self, *args, **kwargs):
            synced.append(True)
            return {"ok": True}

    async def scenario():
        _as_follower()
        follower = discord_runtime.BotRunner()
        monkeypatch.setattr(discord_runtime, "bot", follower)
        server = discord_relay.RelayServer(lambda: db, lambda: _Leader())
        server.start()
        try:
            discord_rank_refresh.refresh_soon()
            for _ in range(200):
                if synced:
                    break
                await asyncio.sleep(0.02)
        finally:
            await server.stop()
            discord_rank_refresh._pending.clear()

    asyncio.run(scenario())
    assert synced == [True], "Rangwechsel im Prozess ohne Bot stößt den Rollenabgleich beim Leader an"


def test_rank_refresh_without_bot_and_without_election_does_nothing(db, monkeypatch):
    from services import discord_rank_refresh

    leader.set_election(None)
    monkeypatch.setattr(discord_runtime, "bot", discord_runtime.BotRunner())

    async def scenario():
        discord_rank_refresh.refresh_soon()
        return set(discord_rank_refresh._pending)

    assert asyncio.run(scenario()) == set()


def test_the_leader_skips_a_stale_call_whose_asker_is_gone(db):
    from datetime import datetime, timedelta, timezone

    async def scenario():
        old = datetime.now(timezone.utc) - timedelta(seconds=discord_relay.STALE_SECONDS + 5)
        await db[discord_relay.COLLECTION].insert_one({
            "_id": "old", "method": "send_dm", "args": ["9", {"title": "spät"}], "kwargs": {}, "status": "pending",
            "created_at": old, "expires_at": old + timedelta(seconds=discord_relay.KEEP_SECONDS),
        })
        server = discord_relay.RelayServer(lambda: db, lambda: _LeaderBot())
        claimed = await server.claim()
        row = await db[discord_relay.COLLECTION].find_one({"_id": "old"})
        return claimed, row["status"]

    claimed, status = asyncio.run(scenario())
    assert claimed is None, "ein liegengebliebener Auftrag wird nicht Minuten später noch ausgeführt"
    assert status == "pending"
