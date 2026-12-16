"""Leader-Sperre (#1803): genau ein Prozess betreibt Planer und Discord-Bot."""
import asyncio
import pathlib
import sys

import pytest
from pymongo.errors import DuplicateKeyError

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services import leader  # noqa: E402


class _Leases:
    """Eine geteilte Sammlung ``leader_leases`` für mehrere „Prozesse“ in einem Test."""

    def __init__(self):
        self.document = None
        self.fail_renewals = False

    async def find_one_and_update(self, query, update, **_kwargs):
        current = self.document
        now = query["$or"][0]["expires_at"]["$lte"]
        owner = query["$or"][1]["owner"]
        if current is not None and current["expires_at"] > now and current["owner"] != owner:
            raise DuplicateKeyError("busy")
        self.document = dict(update["$set"])
        return dict(self.document)

    async def update_one(self, query, update):
        if self.fail_renewals:
            raise RuntimeError("db weg")
        matched = bool(self.document and self.document["owner"] == query["owner"])
        if matched:
            self.document.update(update["$set"])
        return type("Result", (), {"matched_count": int(matched)})()

    async def delete_one(self, query):
        if self.document and self.document["owner"] == query["owner"]:
            self.document = None


class _Db:
    def __init__(self, leases):
        self.leader_leases = leases

    @property
    def mutation_locks(self):  # die Backup-Pause wartet auf diese Sammlung - die Leader-Sperre darf nie hinein
        raise AssertionError("Leader-Sperre gehört nicht in mutation_locks")


def _process(leases, log, name, **kwargs):
    async def gain():
        log.append(f"{name}+")

    async def lose():
        log.append(f"{name}-")

    return leader.LeaderElection(lambda: _Db(leases), gain, lose, **kwargs)


def test_only_one_of_two_processes_leads():
    async def scenario():
        leases, log = _Leases(), []
        first, second = _process(leases, log, "a", retry_seconds=0.01), _process(leases, log, "b", retry_seconds=0.01)
        await first.start()
        await second.start()
        await asyncio.sleep(0.05)
        assert (first.is_leader, second.is_leader) == (True, False)
        assert log == ["a+"]
        assert second.running()  # bewirbt sich weiter
        await first.stop()  # Herunterfahren gibt frei, der andere übernimmt beim nächsten Versuch
        await asyncio.sleep(0.05)
        assert second.is_leader and log == ["a+", "a-", "b+"]
        await second.stop()
        assert leases.document is None

    asyncio.run(scenario())


def test_start_waits_for_the_first_attempt_so_a_single_process_leads_at_once():
    async def scenario():
        leases, log = _Leases(), []
        only = _process(leases, log, "a", retry_seconds=60)
        await only.start()
        assert only.is_leader and log == ["a+"]
        await only.stop()
        assert log == ["a+", "a-"]

    asyncio.run(scenario())


async def _until(condition, timeout=2.0):
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while not condition():
        assert loop.time() < end, "Zustand nicht erreicht"
        await asyncio.sleep(0.005)


def test_a_lost_lease_stops_the_singletons_and_the_process_applies_again():
    async def scenario():
        leases, log = _Leases(), []
        proc = _process(leases, log, "a", lease_seconds=0.2, retry_seconds=0.05)
        await proc.start()
        leases.fail_renewals = True
        # Ohne bestätigte Erneuerung hört der Leader vor dem Ablauf auf: Planer und Bot halten an.
        await _until(lambda: "a-" in log)
        assert log == ["a+", "a-"] and not proc.is_leader
        leases.fail_renewals = False
        await _until(lambda: proc.is_leader)
        assert log == ["a+", "a-", "a+"]
        await proc.stop()

    asyncio.run(scenario())


def test_a_failing_start_hook_keeps_the_lease_and_the_stop_hook_still_runs():
    async def scenario():
        leases, log = _Leases(), []

        async def gain():
            raise RuntimeError("planer kaputt")

        async def lose():
            log.append("stop")

        proc = leader.LeaderElection(lambda: _Db(leases), gain, lose, retry_seconds=60)
        await proc.start()
        assert proc.is_leader
        await proc.stop()
        assert log == ["stop"] and leases.document is None

    asyncio.run(scenario())


@pytest.fixture
def no_election():
    leader.set_election(None)
    yield
    leader.set_election(None)


def test_without_an_election_the_process_counts_as_the_only_one(no_election):
    assert leader.may_run_singletons() is True
    assert leader.status() == {"election": False, "running": False, "leader": True}


def test_a_follower_may_not_run_singletons(no_election):
    async def scenario():
        leases, log = _Leases(), []
        first, second = _process(leases, log, "a", retry_seconds=60), _process(leases, log, "b", retry_seconds=60)
        await first.start()
        await second.start()
        leader.set_election(second)
        assert leader.may_run_singletons() is False
        assert leader.status() == {"election": True, "running": True, "leader": False}
        leader.set_election(first)
        assert leader.may_run_singletons() is True
        await second.stop()
        await first.stop()

    asyncio.run(scenario())


def test_the_discord_bot_does_not_connect_in_a_follower(monkeypatch, no_election):
    from services import discord_runtime, outbound_guard

    class _Follower:
        is_leader = False

    monkeypatch.setattr(outbound_guard, "discord_bot_allowed", lambda: True)
    monkeypatch.setattr(discord_runtime, "get_db", lambda: pytest.fail("ein Folger liest keine Bot-Einstellungen"))
    leader.set_election(_Follower())
    runner = discord_runtime.BotRunner()
    assert asyncio.run(runner.start_if_enabled()) is False
    assert not runner.status()["running"]


@pytest.mark.parametrize("bewirbt_sich", [True, False])
def test_readiness_counts_a_follower_as_ready_while_it_applies(monkeypatch, no_election, bewirbt_sich):
    """Nur der Leader betreibt den Planer - ein Folger ist bereit, solange seine Wahl läuft."""
    import json

    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    from flow_harness import load_application

    # Über das Harness, nicht per „import server“: Sonst steht die App ohne Testhost fest, und jeder Ablauf-Test danach
    # im selben Prozess scheitert mit „Invalid host header“ (gesehen in PR #3095, Backend-Teil 4/6, Worker gw2).
    _, server, _, _ = load_application()

    class _Follower:
        is_leader = False

        def running(self):
            return bewirbt_sich

    monkeypatch.delenv("DISABLE_SCHEDULER", raising=False)
    leader.set_election(_Follower())
    response = asyncio.run(server.readiness())
    assert json.loads(response.body)["checks"]["scheduler"] is bewirbt_sich
