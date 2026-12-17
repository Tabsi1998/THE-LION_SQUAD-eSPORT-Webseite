"""Änderungsstrom über Prozesse (#1803, Teil 2): Protokoll in MongoDB, jeder Prozess liest mit."""
import asyncio
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services import change_bus, change_events  # noqa: E402


class _Cursor:
    def __init__(self, log, tailing):
        self._log = log
        self._tailing = tailing
        self._index = 0
        self._newest_only = False
        self.alive = True

    def sort(self, *_args):
        self._newest_only = True
        return self

    def max_await_time_ms(self, _ms):
        return self

    def limit(self, _count):
        return self

    def __aiter__(self):
        return self._iterate()

    async def _iterate(self):
        if self._newest_only:
            if self._log.documents:
                yield self._log.documents[-1]
            return
        while self._index < len(self._log.documents):
            self._index += 1
            yield self._log.documents[self._index - 1]
        await asyncio.sleep(0)  # leerer Stapel: die Schleife des Lesers beginnt von vorn, der Cursor lebt weiter


class _Log:
    """Die gedeckelte Sammlung ``change_event_log`` für mehrere „Prozesse“."""

    def __init__(self, capacity=1000):
        self.documents = []
        self.capacity = capacity
        self.created = None
        self.fail_inserts = False
        self._ids = 0

    async def create_collection(self, name, **kwargs):
        assert name == change_bus.COLLECTION
        self.created = kwargs

    async def insert_one(self, document):
        if self.fail_inserts:
            raise RuntimeError("db weg")
        self._ids += 1
        self.documents.append({**document, "_id": self._ids})
        del self.documents[:-self.capacity]

    def find(self, _query=None, _projection=None, *, cursor_type=None):  # wie Motor: kein max_await_time_ms hier
        return _Cursor(self, bool(cursor_type))

    def __getitem__(self, name):
        assert name == change_bus.COLLECTION
        return self


def _bus(log, name, received, resets=None, gaps=None):
    return change_bus.ChangeBus(
        lambda: log, received.append, (resets if resets is not None else []).append and (lambda: resets.append(name)),
        (lambda: gaps.append(name)) if gaps is not None else (lambda: None), process_id=name,
    )


async def _settle(times=20):
    for _ in range(times):
        await asyncio.sleep(0.01)


@pytest.mark.asyncio
async def test_event_reaches_every_process_in_the_same_order():
    log, a_seen, b_seen = _Log(), [], []
    a, b = _bus(log, "a", a_seen), _bus(log, "b", b_seen)
    await a.start()
    await b.start()
    try:
        assert log.created["capped"] is True
        assert await a.publish({"event_id": "1"})
        assert await b.publish({"event_id": "2"})
        assert await a.publish({"event_id": "3"})
        await _settle()
    finally:
        await a.stop()
        await b.stop()
    assert [e["event_id"] for e in a_seen] == ["1", "2", "3"]
    assert [e["event_id"] for e in b_seen] == ["1", "2", "3"]


@pytest.mark.asyncio
async def test_events_before_start_are_not_replayed():
    log, seen = _Log(), []
    first = _bus(log, "a", [])
    await first.start()
    await first.publish({"event_id": "old"})
    late = _bus(log, "b", seen)
    await late.start()
    try:
        await first.publish({"event_id": "new"})
        await _settle()
    finally:
        await first.stop()
        await late.stop()
    assert [e["event_id"] for e in seen] == ["new"]


@pytest.mark.asyncio
async def test_scope_reset_reaches_only_the_other_processes():
    log, resets = _Log(), []
    a = _bus(log, "a", [], resets)
    b = _bus(log, "b", [], resets)
    await a.start()
    await b.start()
    try:
        a.publish_scope_reset()
        await _settle()
    finally:
        await a.stop()
        await b.stop()
    assert resets == ["b"]


@pytest.mark.asyncio
async def test_failed_insert_reports_false_and_inactive_bus_refuses():
    log = _Log()
    bus = _bus(log, "a", [])
    assert await bus.publish({"event_id": "x"}) is False  # nicht gestartet
    await bus.start()
    try:
        log.fail_inserts = True
        assert await bus.publish({"event_id": "x"}) is False
    finally:
        await bus.stop()
    assert bus.active is False


@pytest.mark.asyncio
async def test_gap_when_position_fell_out_of_the_capped_collection():
    log, seen, gaps = _Log(capacity=3), [], []
    bus = _bus(log, "a", seen, gaps=gaps)
    await bus.start()
    # Der Leser kennt den Eintrag mit _id 1 (Startmarke) - bis er wieder liest, sind 10 neue Einträge eingefügt.
    bus._task.cancel()
    await asyncio.gather(bus._task, return_exceptions=True)
    for number in range(10):
        await log.insert_one({"kind": change_bus.KIND_EVENT, "event": {"event_id": str(number)}, "origin": "x"})
    bus._task = asyncio.create_task(bus._run(1))
    await _settle()
    await bus.stop()
    assert gaps == ["a"]
    assert seen == []


@pytest.fixture
def fresh_events(monkeypatch):
    monkeypatch.setattr(change_events, "_event_buffer", change_events.deque(maxlen=change_events.EVENT_BUFFER_SIZE))
    monkeypatch.setattr(change_events, "_subscribers", set())
    monkeypatch.setattr(change_events, "_version", 0)
    monkeypatch.setattr(change_events, "_scope_cache", {})
    yield
    change_bus.set_bus(None)


@pytest.mark.asyncio
async def test_publish_goes_through_the_bus_and_arrives_via_accept(fresh_events):
    log, received = _Log(), []
    bus = change_bus.ChangeBus(lambda: log, lambda event: (received.append(event), change_events.accept_bus_event(event)),
                               change_events._clear_scope_cache, change_events.accept_bus_gap, process_id="a")
    await bus.start()
    change_bus.set_bus(bus)
    queue = asyncio.Queue()
    change_events._subscribers.add((queue, "public", None))
    try:
        await change_events.publish_user_change(["u1"], "notifications")
        assert not change_events._event_buffer  # erst das Protokoll liefert aus
        await _settle()
    finally:
        await bus.stop()
    assert len(received) == 1
    stored = log.documents[-1]["event"]
    assert stored[change_events.TARGETS_KEY] == ["u1"]  # BSON-tauglich
    assert change_events._event_buffer[-1][change_events.TARGETS_KEY] == frozenset({"u1"})
    assert queue.empty()  # öffentlicher Zuschauer bekommt eine private Meldung nicht
    assert change_events.current_version() >= 1  # die Nummer ändert sich mit jeder Meldung (Zwischenspeicher)


@pytest.mark.asyncio
async def test_remote_event_reaches_local_subscriber_and_replay(fresh_events):
    remote = {"event_id": "r1", "event_type": "api.changed", "entity_type": "news", "entity_id": None, "version": 99,
              "visibility_scope": "public", "dedupe_key": "k", "id": "r1", "path": "/api/news", "resource": "news",
              "method": "POST", "status": 200, "ts": 1, "_id": "mongo"}
    queue = asyncio.Queue()
    change_events._subscribers.add((queue, "public", None))
    change_events.accept_bus_event(remote)
    kind, event = queue.get_nowait()
    assert kind == "change" and event["event_id"] == "r1" and "_id" not in event
    assert event["version"] == 1  # lokal neu nummeriert, aufsteigend im Puffer
    replay, reset = change_events._replay_after("r1", "public")
    assert replay == [] and reset is False


@pytest.mark.asyncio
async def test_fallback_to_local_delivery_when_insert_fails(fresh_events):
    log = _Log()
    bus = change_bus.ChangeBus(lambda: log, change_events.accept_bus_event, change_events._clear_scope_cache,
                               change_events.accept_bus_gap, process_id="a")
    await bus.start()
    change_bus.set_bus(bus)
    try:
        log.fail_inserts = True
        await change_events.publish_user_change(["u1"], "notifications")
    finally:
        await bus.stop()
    assert change_events._event_buffer[-1][change_events.TARGETS_KEY] == frozenset({"u1"})


@pytest.mark.asyncio
async def test_gap_resets_all_subscribers_and_clears_buffer(fresh_events):
    change_events._event_buffer.append({"event_id": "old"})
    queue = asyncio.Queue()
    change_events._subscribers.add((queue, "public", None))
    change_events.accept_bus_gap()
    kind, event = queue.get_nowait()
    assert kind == "reset" and event["reason"] == "queue_overflow"
    assert not change_events._event_buffer
    assert change_events._replay_after("old", "public") == ([], True)


@pytest.mark.asyncio
async def test_reset_scope_cache_tells_the_bus(fresh_events):
    log, resets = _Log(), []
    a = _bus(log, "a", [], resets)
    b = _bus(log, "b", [], resets)
    await a.start()
    await b.start()
    change_bus.set_bus(a)
    try:
        change_events.reset_scope_cache()
        await _settle()
    finally:
        await a.stop()
        await b.stop()
    assert resets == ["b"]


def test_bus_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("CHANGE_EVENT_BUS", "0")
    assert change_bus.enabled() is False
    monkeypatch.delenv("CHANGE_EVENT_BUS")
    assert change_bus.enabled() is True
