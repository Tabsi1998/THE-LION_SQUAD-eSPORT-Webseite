"""Kurzer Zwischenspeicher der Live-Warteschlange (#1804): geteilt, kurz, nach jedem Schreiben sofort frisch."""
import asyncio
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services import live_queue_cache as cache  # noqa: E402


@pytest.fixture(autouse=True)
def clean():
    cache.reset()
    yield
    cache.reset()


def counting(result=None, delay=0.0):
    calls = []

    async def load():
        calls.append(1)
        if delay:
            await asyncio.sleep(delay)
        return result if result is not None else ({"n": len(calls)}, {})

    return load, calls


def test_a_second_read_within_the_window_is_not_computed_again():
    load, calls = counting()

    async def run():
        first = await cache.cached("t1", load)
        second = await cache.cached("t1", load)
        return first, second

    first, second = asyncio.run(run())
    assert len(calls) == 1
    assert first is second


def test_tournaments_are_kept_apart():
    load, calls = counting()

    async def run():
        await cache.cached("t1", load)
        await cache.cached("t2", load)

    asyncio.run(run())
    assert len(calls) == 2


def test_after_the_window_it_computes_again(monkeypatch):
    load, calls = counting()
    clock = [100.0]
    monkeypatch.setattr(cache.time, "monotonic", lambda: clock[0])

    async def run():
        await cache.cached("t1", load)
        clock[0] += cache.QUEUE_CACHE_SECONDS + 0.01
        return await cache.cached("t1", load)

    assert asyncio.run(run())[0] == {"n": 2}


def test_a_write_makes_it_fresh_at_once():
    load, calls = counting()

    async def run():
        await cache.cached("t1", load)
        cache.invalidate()
        return await cache.cached("t1", load)

    assert asyncio.run(run())[0] == {"n": 2}


def test_parallel_reads_share_one_computation():
    load, calls = counting(delay=0.02)

    async def run():
        return await asyncio.gather(*[cache.cached("t1", load) for _ in range(20)])

    results = asyncio.run(run())
    assert len(calls) == 1
    assert all(result is results[0] for result in results)


def test_a_computation_during_a_write_is_not_kept_and_not_shared_after_it():
    load, calls = counting(delay=0.02)

    async def run():
        early = asyncio.create_task(cache.cached("t1", load))
        await asyncio.sleep(0)
        cache.invalidate()  # geschrieben, während die erste Rechnung läuft
        late = await cache.cached("t1", load)
        await early
        again = await cache.cached("t1", load)
        return late, again

    late, again = asyncio.run(run())
    assert len(calls) == 2
    assert again is late


def test_a_failure_is_not_kept():
    calls = []

    async def failing():
        calls.append(1)
        raise RuntimeError("Datenbank weg")

    async def run():
        with pytest.raises(RuntimeError):
            await cache.cached("t1", failing)
        with pytest.raises(RuntimeError):
            await cache.cached("t1", failing)

    asyncio.run(run())
    assert len(calls) == 2
