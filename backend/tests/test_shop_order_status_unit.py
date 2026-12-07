"""Bestellstatus als feste Statusmaschine (#1716): alle erlaubten und verbotenen Übergänge, doppelte Meldung,
gleichzeitige Zugriffe, Versionsprüfung und der Verlauf als Ereignis.

Gegen mongomock mit den echten Indizes aus ``services/shop_schema``. Erfundene Testdaten, keine echten Personen."""
import asyncio
import pathlib
import sys

import pytest
from mongomock_motor import AsyncMongoMockClient

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from services import shop_order_status as status_machine  # noqa: E402
from services import shop_orders, shop_pricing, shop_schema  # noqa: E402
from services.shop_common import ShopConflict, ShopError  # noqa: E402
from test_shop_model_unit import catalog, place  # noqa: E402

ACTOR = "finanzen-test"
ALL_PAIRS = [(a, b) for a in status_machine.LABELS for b in status_machine.LABELS if a != b]
ALLOWED = [(a, b) for a, b in ALL_PAIRS if b in status_machine.TRANSITIONS[a]]
FORBIDDEN = [(a, b) for a, b in ALL_PAIRS if b not in status_machine.TRANSITIONS[a]]


@pytest.fixture
def db():
    return AsyncMongoMockClient()["shop_status"]


async def order_in(db, state: str, *, order_id: str = "bestellung-1", version: int | None = 3,
                   paid: bool = True) -> dict:
    await shop_schema.apply(db)
    doc = {"id": order_id, "user_id": "konto-1", "status": state, "idempotency_key": f"konto-1:{order_id}",
           "printful_external_id": f"lsw-{order_id}"}
    if version is not None:
        doc["status_version"] = version
    if paid:
        doc["paid_at"] = "2026-12-01T10:00:00+00:00"
    await db.shop_orders.insert_one(dict(doc))
    return doc


async def status_events(db, order_id="bestellung-1"):
    return [event for event in await shop_orders.events_for(db, order_id) if event["kind"] == "order.status"]


# ---------------------------------------------------------------- Aufbau

def test_every_state_has_a_label_and_a_rule_and_the_graph_is_closed():
    assert set(status_machine.TRANSITIONS) == set(status_machine.LABELS)
    for targets in status_machine.TRANSITIONS.values():
        assert targets <= set(status_machine.LABELS)
    assert status_machine.PRICE_CHANGED == shop_pricing.STATUS_PRICE_CHANGED
    assert shop_orders.STATUS_LABELS is status_machine.LABELS
    assert status_machine.TERMINAL == {status_machine.RETURNED, status_machine.CANCELLED, status_machine.EXPIRED}


def test_every_state_is_reachable_from_placed_and_the_main_line_is_a_path():
    seen, todo = {status_machine.PLACED}, [status_machine.PLACED]
    while todo:
        for nxt in status_machine.TRANSITIONS[todo.pop()]:
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    assert seen == set(status_machine.LABELS)
    line = status_machine.MAIN_LINE
    assert all(status_machine.allowed(a, b) for a, b in zip(line, line[1:]))


def test_cancel_is_possible_until_printful_produces_but_not_afterwards():
    for state in (status_machine.PLACED, status_machine.AWAITING_PAYMENT, status_machine.PAID,
                  status_machine.AWAITING_RELEASE, status_machine.PRICE_CHANGED, status_machine.PRINTFUL_DRAFT,
                  status_machine.CONFIRMED, status_machine.FAILED):
        assert status_machine.allowed(state, status_machine.CANCELLED), state
    for state in (status_machine.IN_PRODUCTION, status_machine.SHIPPED, status_machine.DELIVERED):
        assert not status_machine.allowed(state, status_machine.CANCELLED), state


# ---------------------------------------------------------------- Übergänge

@pytest.mark.asyncio
@pytest.mark.parametrize(("start", "target"), ALLOWED)
async def test_allowed_transition_changes_the_state_and_writes_one_event(db, start, target):
    await order_in(db, start)
    updated, changed = await status_machine.transition(db, "bestellung-1", target, actor_id="system:test",
                                                       source="system", reason="Test")
    assert changed is True
    assert updated["status"] == target and updated["status_version"] == 4 and updated["status_changed_at"]
    (event,) = await status_events(db)
    assert event["event_key"] == "status:4" and event["actor_id"] == "system:test" and event["at"]
    assert event["data"] == {"from": start, "to": target, "source": "system", "reason": "Test", "version": 4}


@pytest.mark.asyncio
@pytest.mark.parametrize(("start", "target"), FORBIDDEN)
async def test_forbidden_transition_is_rejected_and_changes_nothing(db, start, target):
    await order_in(db, start)
    with pytest.raises(ShopError) as error:
        await status_machine.transition(db, "bestellung-1", target, actor_id="system:test", source="system")
    assert not isinstance(error.value, ShopConflict)
    stored = await shop_orders.get_order(db, "bestellung-1")
    assert stored["status"] == start and stored["status_version"] == 3
    assert await status_events(db) == []


@pytest.mark.asyncio
async def test_the_same_message_twice_changes_nothing_the_second_time(db):
    await order_in(db, status_machine.CONFIRMED)
    first, changed = await status_machine.transition(db, "bestellung-1", status_machine.SHIPPED, actor_id=None,
                                                     source="printful")
    again, changed_again = await status_machine.transition(db, "bestellung-1", status_machine.SHIPPED,
                                                           actor_id=None, source="printful")
    assert (changed, changed_again) == (True, False)
    assert again["status_version"] == first["status_version"] == 4
    assert len(await status_events(db)) == 1


@pytest.mark.asyncio
async def test_a_late_message_behind_the_current_state_is_ignored_only_when_asked(db):
    await order_in(db, status_machine.SHIPPED)
    with pytest.raises(ShopError):
        await status_machine.transition(db, "bestellung-1", status_machine.CONFIRMED, actor_id=None,
                                        source="printful")
    order, changed = await status_machine.transition(db, "bestellung-1", status_machine.CONFIRMED, actor_id=None,
                                                     source="printful", tolerate_behind=True)
    assert changed is False and order["status"] == status_machine.SHIPPED
    assert await status_events(db) == []


@pytest.mark.asyncio
async def test_a_stale_expected_version_is_a_conflict(db):
    await order_in(db, status_machine.PAID)
    with pytest.raises(ShopConflict):
        await status_machine.transition(db, "bestellung-1", status_machine.CANCELLED, actor_id=ACTOR,
                                        source="finance", reason="Kunde storniert", expected_version=2)
    stored = await shop_orders.get_order(db, "bestellung-1")
    assert stored["status"] == status_machine.PAID
    updated, changed = await status_machine.transition(db, "bestellung-1", status_machine.CANCELLED, actor_id=ACTOR,
                                                       source="finance", reason="Kunde storniert",
                                                       expected_version=3)
    assert changed is True and updated["status"] == status_machine.CANCELLED


@pytest.mark.asyncio
async def test_two_concurrent_transitions_only_one_wins(db, monkeypatch):
    await order_in(db, status_machine.PAID)
    real, arrived, both = status_machine._load, [], asyncio.Event()

    async def together(*args, **kwargs):
        result = await real(*args, **kwargs)
        if len(arrived) < 2:
            arrived.append(1)
            if len(arrived) == 2:
                both.set()
            await both.wait()  # beide haben gelesen, bevor einer schreibt
        return result

    monkeypatch.setattr(status_machine, "_load", together)
    results = await asyncio.gather(
        status_machine.transition(db, "bestellung-1", status_machine.AWAITING_RELEASE, actor_id="system:a",
                                  source="system"),
        status_machine.transition(db, "bestellung-1", status_machine.CANCELLED, actor_id=ACTOR, source="finance",
                                  reason="Storno"),
        return_exceptions=True)
    winners = [result for result in results if isinstance(result, tuple)]
    losers = [result for result in results if isinstance(result, Exception)]
    assert len(winners) == 1 and len(losers) == 1 and isinstance(losers[0], ShopConflict)
    stored = await shop_orders.get_order(db, "bestellung-1")
    assert stored["status"] == winners[0][0]["status"] and stored["status_version"] == 4
    assert len(await status_events(db)) == 1


@pytest.mark.asyncio
async def test_the_same_transition_twice_at_once_writes_one_event(db, monkeypatch):
    await order_in(db, status_machine.SHIPPED)
    real, arrived, both = status_machine._load, [], asyncio.Event()

    async def together(*args, **kwargs):
        result = await real(*args, **kwargs)
        if len(arrived) < 2:
            arrived.append(1)
            if len(arrived) == 2:
                both.set()
            await both.wait()
        return result

    monkeypatch.setattr(status_machine, "_load", together)
    results = await asyncio.gather(*[
        status_machine.transition(db, "bestellung-1", status_machine.DELIVERED, actor_id=None, source="printful")
        for _ in range(2)])
    assert sorted(changed for _order, changed in results) == [False, True]
    assert len(await status_events(db)) == 1


@pytest.mark.asyncio
async def test_orders_from_before_the_status_machine_count_as_version_zero(db):
    await order_in(db, status_machine.PLACED, version=None)
    updated, changed = await status_machine.transition(db, "bestellung-1", status_machine.AWAITING_PAYMENT,
                                                       actor_id=None, source="system", expected_version=0)
    assert changed is True and updated["status_version"] == 1


@pytest.mark.asyncio
async def test_finance_needs_a_reason_and_unknown_input_is_rejected(db):
    await order_in(db, status_machine.PAID)
    with pytest.raises(ShopError, match="Grund"):
        await status_machine.transition(db, "bestellung-1", status_machine.CANCELLED, actor_id=ACTOR,
                                        source="finance", reason="   ")
    with pytest.raises(ShopError, match="Stand"):
        await status_machine.transition(db, "bestellung-1", "verschickt", actor_id=ACTOR, source="system")
    with pytest.raises(ShopError, match="Quelle"):
        await status_machine.transition(db, "bestellung-1", status_machine.CANCELLED, actor_id=ACTOR,
                                        source="browser")
    with pytest.raises(ShopError, match="nicht gefunden"):
        await status_machine.transition(db, "gibt-es-nicht", status_machine.CANCELLED, actor_id=ACTOR,
                                        source="system")
    assert (await shop_orders.get_order(db, "bestellung-1"))["status"] == status_machine.PAID


# ---------------------------------------------------------------- Zusammenspiel mit der Bestellung

@pytest.mark.asyncio
async def test_a_placed_order_starts_at_version_zero_and_walks_the_whole_main_line(db):
    _product, variant = await catalog(db)
    order, _ = await place(db, variant)
    assert order["status"] == status_machine.PLACED and order["status_version"] == 0
    for target in status_machine.MAIN_LINE[1:]:
        await status_machine.transition(db, order["id"], target, actor_id=None, source="system")
    stored = await shop_orders.get_order(db, order["id"])
    assert stored["status"] == status_machine.DELIVERED
    assert stored["status_version"] == len(status_machine.MAIN_LINE) - 1
    history = [(event["data"]["from"], event["data"]["to"]) for event in await status_events(db, order["id"])]
    assert history == list(zip(status_machine.MAIN_LINE, status_machine.MAIN_LINE[1:]))
    kinds = [event["kind"] for event in await shop_orders.events_for(db, order["id"])]
    assert kinds[0] == "order.placed"


def test_gamertag_files_count_every_closed_state_as_done():
    from services import shop_gamertag

    for state in status_machine.CLOSED | {status_machine.SHIPPED}:
        assert state in shop_gamertag.CLOSED_ORDER_STATES
    for state in (status_machine.PAID, status_machine.PRINTFUL_DRAFT, status_machine.CONFIRMED,
                  status_machine.IN_PRODUCTION, status_machine.FAILED):
        assert state not in shop_gamertag.CLOSED_ORDER_STATES


# ---------------------------------------------------------------- Zur Produktion nur bezahlt (QA #2795)

@pytest.mark.asyncio
@pytest.mark.parametrize("path", [
    (status_machine.AWAITING_PAYMENT, status_machine.FAILED, status_machine.AWAITING_RELEASE),
    (status_machine.PLACED, status_machine.PRICE_CHANGED, status_machine.AWAITING_RELEASE),
    (status_machine.PLACED, status_machine.FAILED, status_machine.AWAITING_RELEASE),
])
async def test_an_unpaid_order_never_reaches_the_release_by_a_detour(db, path):
    await order_in(db, path[0], paid=False)
    for target in path[1:-1]:
        await status_machine.transition(db, "bestellung-1", target, actor_id=None, source="system")
    with pytest.raises(ShopError, match="noch nicht bezahlt"):
        await status_machine.transition(db, "bestellung-1", path[-1], actor_id=None, source="system")
    # Der Weg zurück zur Zahlung bleibt offen.
    back, changed = await status_machine.transition(db, "bestellung-1", status_machine.AWAITING_PAYMENT,
                                                    actor_id=None, source="system")
    assert changed is True and back["status"] == status_machine.AWAITING_PAYMENT


@pytest.mark.asyncio
async def test_paid_sets_paid_at_and_opens_the_release(db):
    await order_in(db, status_machine.AWAITING_PAYMENT, paid=False)
    paid, _ = await status_machine.transition(db, "bestellung-1", status_machine.PAID, actor_id=None,
                                              source="dolibarr")
    assert paid["paid_at"]
    await status_machine.transition(db, "bestellung-1", status_machine.FAILED, actor_id=None, source="system")
    again, changed = await status_machine.transition(db, "bestellung-1", status_machine.AWAITING_RELEASE,
                                                     actor_id=None, source="system")
    assert changed is True and again["status"] == status_machine.AWAITING_RELEASE
