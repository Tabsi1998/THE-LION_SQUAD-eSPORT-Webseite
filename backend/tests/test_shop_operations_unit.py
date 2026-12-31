"""Shop im Betrieb (#1730): Sperre nach einer Wiederherstellung mit Abgleich, hängende Bestellung löst Rot (und damit
den Alarm) aus, Webhook-Eingang, Mockup-Warteschlange, Kommandozeile.

Gegen mongomock. Erfundene Testdaten, keine echten Personen."""
import json
import pathlib
import sys
from datetime import timedelta

import pytest
from mongomock_motor import AsyncMongoMockClient

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from models import now_utc  # noqa: E402
from printful_fake import WEBHOOK_SECRET_HEX, FakePrintful  # noqa: E402
from services import ops_alerts, ops_checks, shop_config, shop_operations, shop_restore, shop_schema  # noqa: E402
from services import shop_printful_webhooks as webhooks  # noqa: E402
from services.shop_common import ShopConflict  # noqa: E402
from services.shop_fulfillment import (  # noqa: E402
    Costs, FulfillmentOrder, FulfillmentPermanent, FulfillmentTransient, PrintfulOrderId)


@pytest.fixture
def db():
    return AsyncMongoMockClient()["shop_operations"]


@pytest.fixture
def writes_on(monkeypatch):
    """Notschalter an und Schlüssel lesbar - geprüft wird hier nur die Sperre nach der Wiederherstellung."""
    async def allowed(_db):
        return True
    monkeypatch.setattr(shop_config, "printful_writes_allowed", allowed)


async def order_in(db, status: str, *, order_id: str, printful_order_id: int | None = None,
                   hours_ago: float = 1.0) -> None:
    await shop_schema.apply(db)
    at = (now_utc() - timedelta(hours=hours_ago)).isoformat()
    await db.shop_orders.insert_one({"id": order_id, "user_id": "konto-1", "status": status, "status_version": 3,
                                     "paid_at": "2026-12-01T10:00:00+00:00", "idempotency_key": f"k:{order_id}",
                                     "printful_external_id": f"lsw-{order_id}", "printful_order_id": printful_order_id,
                                     "created_at": at, "status_changed_at": at})


class StubProvider:
    """Printful nach dem Restore: kennt Aufträge über Nummer und ``external_id``."""

    def __init__(self, by_id: dict[int, str], by_external: dict[str, tuple[int, str]] | None = None,
                 fail: set = frozenset()):
        self.by_id, self.by_external, self.fail = by_id, by_external or {}, set(fail)

    async def get_order(self, order) -> FulfillmentOrder:
        key = order.value if type(order) is PrintfulOrderId else order
        if key in self.fail:
            raise FulfillmentTransient("timeout")
        if type(order) is PrintfulOrderId:
            if key not in self.by_id:
                raise FulfillmentPermanent("not_found")
            number, state = key, self.by_id[key]
        else:
            if key not in self.by_external:
                raise FulfillmentPermanent("not_found")
            number, state = self.by_external[key]
        costs = Costs(currency="EUR", calculation_status="done", subtotal_cents=None, discount_cents=None,
                      shipping_cents=None, tax_cents=None, vat_cents=None, total_cents=None)
        return FulfillmentOrder(id=PrintfulOrderId(number), external_id=None, status=state, shipping="STANDARD",
                                costs=costs, items=())


async def status_of(db, order_id: str) -> dict:
    return await db.shop_orders.find_one({"id": order_id}, {"_id": 0})


# ---------------------------------------------------------------- Wiederherstellung

@pytest.mark.asyncio
async def test_after_a_restore_nothing_is_confirmed_until_the_reconcile_ran(db, writes_on):
    # Im Backup noch „bei Printful angelegt“ - bei Printful nach dem Backup schon bestätigt.
    await order_in(db, "printful_draft", order_id="b1", printful_order_id=11)
    await shop_config.require_printful_writes(db)  # vor dem Restore offen

    await shop_operations.mark_restored(db)
    with pytest.raises(shop_config.PrintfulWritesBlocked, match="Wiederherstellung"):
        await shop_config.require_printful_writes(db)

    report = await shop_restore.after_restore(db, StubProvider({11: "pending"}))
    assert report["failed"] == 0 and report["released"] is True and report["guard"] is False
    assert (await status_of(db, "b1"))["status"] == "confirmed", "kein zweites Bestätigen: der Stand ist nachgeführt"
    await shop_config.require_printful_writes(db)
    last = await db.settings.find_one({"id": shop_operations.RECONCILE_ID})
    assert last["after_restore"] is True and last["checked"] == 1


@pytest.mark.asyncio
async def test_a_failed_lookup_keeps_the_guard(db, writes_on):
    await order_in(db, "confirmed", order_id="b1", printful_order_id=11)
    await order_in(db, "printful_draft", order_id="b2", printful_order_id=12)
    await shop_operations.mark_restored(db)
    report = await shop_restore.after_restore(db, StubProvider({11: "inprocess"}, fail={12}))
    assert report["failed"] == 1 and report["released"] is False and report["guard"] is True
    with pytest.raises(shop_config.PrintfulWritesBlocked):
        await shop_config.require_printful_writes(db)
    # Printful wieder erreichbar: der nächste Abgleich hebt die Sperre auf.
    report = await shop_restore.after_restore(db, StubProvider({11: "inprocess", 12: "pending"}))
    assert report["released"] is True


@pytest.mark.asyncio
async def test_an_order_created_at_printful_after_the_backup_is_found_and_flagged(db, writes_on):
    await order_in(db, "awaiting_release", order_id="neu")
    await order_in(db, "awaiting_release", order_id="offen")
    await shop_operations.mark_restored(db)
    provider = StubProvider({}, by_external={"lsw-neu": (77, "draft")})
    report = await shop_restore.after_restore(db, provider)
    assert report["looked_up"] == 2 and report["found"] == 1 and report["released"] is True
    found = await status_of(db, "neu")
    assert found["printful_order_id"] == 77 and found["status"] == "printful_draft"
    assert found["attention"]["reason"] == shop_restore.FOUND_AFTER_RESTORE
    untouched = await status_of(db, "offen")
    assert untouched["printful_order_id"] is None and untouched["status"] == "awaiting_release"


@pytest.mark.parametrize("start, remote, expected", [
    ("awaiting_release", "pending", "confirmed"),
    ("awaiting_release", "inprocess", "in_production"),
    ("paid", "pending", "confirmed"),
    ("paid", "draft", "printful_draft"),
    ("price_changed", "inprocess", "in_production"),
    ("failed", "pending", "confirmed"),
])
@pytest.mark.asyncio
async def test_an_order_confirmed_at_printful_after_the_backup_is_caught_up(db, writes_on, start, remote, expected):
    # Der Gefahrenfall: nach dem Backup freigegeben, angelegt und schon bestätigt - im Backup noch davor.
    await order_in(db, start, order_id="neu")
    await shop_operations.mark_restored(db)
    report = await shop_restore.after_restore(db, StubProvider({}, by_external={"lsw-neu": (78, remote)}))
    assert report["found"] == 1 and report["skipped"] == 0 and report["released"] is True
    found = await status_of(db, "neu")
    assert found["status"] == expected and found["printful_order_id"] == 78
    assert found["attention"]["reason"] == shop_restore.FOUND_AFTER_RESTORE
    open_releases = await db.shop_orders.count_documents({"status": "awaiting_release"})
    assert open_releases == 0, "keine offene Freigabe mehr - kein zweites Freigeben"
    # Ein zweiter Abgleich ändert nichts mehr: die Bestellung läuft jetzt über ihre Nummer.
    again = await shop_restore.after_restore(db, StubProvider({78: remote}))
    assert again["looked_up"] == 0 and again["changed"] == 0
    assert (await status_of(db, "neu"))["status"] == expected


@pytest.mark.asyncio
async def test_a_found_order_that_cannot_follow_keeps_the_restore_mark(db, writes_on):
    # Unbezahlt geht keine Bestellung in die Freigabe - der Stand bleibt, die Markierung sagt beides.
    await order_in(db, "price_changed", order_id="neu")
    await db.shop_orders.update_one({"id": "neu"}, {"$set": {"paid_at": None}})
    await shop_operations.mark_restored(db)
    report = await shop_restore.after_restore(db, StubProvider({}, by_external={"lsw-neu": (79, "pending")}))
    assert report["found"] == 1 and report["skipped"] == 1 and report["released"] is True
    found = await status_of(db, "neu")
    assert found["status"] == "price_changed" and found["printful_order_id"] == 79
    assert found["attention"]["reason"].startswith(shop_restore.FOUND_AFTER_RESTORE)
    assert "bestätigt" in found["attention"]["reason"]


@pytest.mark.asyncio
async def test_a_webhook_during_the_guard_without_a_number_is_still_found(db, writes_on):
    # Ein Webhook führte während der Sperre den Stand nach, trug aber keine Nummer ein.
    await order_in(db, "confirmed", order_id="neu")
    await shop_operations.mark_restored(db)
    report = await shop_restore.after_restore(db, StubProvider({}, by_external={"lsw-neu": (80, "inprocess")}))
    assert report["found"] == 1 and report["released"] is True
    found = await status_of(db, "neu")
    assert found["status"] == "in_production" and found["printful_order_id"] == 80


@pytest.mark.asyncio
async def test_an_order_printful_no_longer_knows_is_flagged_not_blocking(db, writes_on):
    # Ein Entwurf, nach dem Backup bei Printful gelöscht: markieren, die Sperre fällt trotzdem.
    await order_in(db, "printful_draft", order_id="weg", printful_order_id=13)
    await shop_operations.mark_restored(db)
    report = await shop_restore.after_restore(db, StubProvider({}))
    assert report["missing"] == 1 and report["failed"] == 0 and report["released"] is True
    gone = await status_of(db, "weg")
    assert gone["status"] == "printful_draft" and gone["attention"]["reason"] == webhooks.MISSING_AT_PRINTFUL


@pytest.mark.asyncio
async def test_a_conflict_keeps_the_guard_and_the_command_reports_it(db, writes_on, monkeypatch):
    await order_in(db, "awaiting_release", order_id="neu")
    await shop_operations.mark_restored(db)

    original = shop_restore.transition

    async def lost(*_args, **_kwargs):
        raise ShopConflict("veraltet")
    monkeypatch.setattr(shop_restore, "transition", lost)
    monkeypatch.setattr(shop_config, "printful_api_key", lambda _db: _key())
    provider = StubProvider({}, by_external={"lsw-neu": (81, "pending")})
    code, out = await shop_restore.run_command(db, ["reconcile"], provider_factory=lambda _key: provider)
    assert code == 4 and out["failed"] == 1 and out["guard"] is True
    assert (await status_of(db, "neu"))["printful_order_id"] is None, "ohne Stand keine Nummer - der nächste Lauf sucht"
    monkeypatch.setattr(shop_restore, "transition", original)
    report = await shop_restore.after_restore(db, provider)
    assert report["released"] is True and (await status_of(db, "neu"))["status"] == "confirmed"


async def _key():
    return "test-key"


@pytest.mark.asyncio
async def test_the_daily_job_reconciles_even_if_an_earlier_step_fails(monkeypatch):
    import database
    from services import ops_alerts, scheduler

    calls: list[str] = []

    async def broken(_db, **_kwargs):
        raise RuntimeError("Protokoll nicht erreichbar")

    async def pending(_db):
        return True

    async def after_restore(_db, _provider):
        calls.append("after_restore")
        return {"changed": 0, "failed": 0, "released": True}

    monkeypatch.setattr(database, "get_db", lambda: object())
    monkeypatch.setattr(ops_alerts, "purge_old_logs", broken)
    monkeypatch.setattr(shop_config, "printful_api_key", lambda _db: _key())
    monkeypatch.setattr(shop_operations, "restore_pending", pending)
    monkeypatch.setattr(shop_restore, "after_restore", after_restore)
    await scheduler._safe_ops_retention()
    assert calls == ["after_restore"]


@pytest.mark.asyncio
async def test_the_guard_is_released_only_with_a_reason(db):
    await shop_operations.mark_restored(db)
    with pytest.raises(ValueError):
        await shop_operations.release(db, reason="  ")
    assert await shop_operations.restore_pending(db)
    released = await shop_operations.release(db, reason="Printful-Konto neu, nichts abzugleichen")
    assert released is True
    assert not await shop_operations.restore_pending(db)


@pytest.mark.asyncio
async def test_command_line(db):
    code, out = await shop_restore.run_command(db, ["mark-restored"])
    assert code == 0 and out["guard"] is True
    code, out = await shop_restore.run_command(db, ["reconcile"])
    assert code == 3 and out["guard"] is True, "ohne Schlüssel kein Abgleich - die Sperre bleibt"
    code, out = await shop_restore.run_command(db, ["status"])
    assert code == 0 and out["guard"] is True and out["webhook_at"] is None
    code, out = await shop_restore.run_command(db, ["release", "--reason", "x"])
    assert code == 2
    code, out = await shop_restore.run_command(db, ["release", "--reason", "nach Prüfung bei Printful"])
    assert code == 0 and out == {"released": True, "guard": False}


# ---------------------------------------------------------------- Checks

def by_key(checks: list[dict], key: str) -> dict:
    return {check["key"]: check for check in checks}[key]


@pytest.mark.asyncio
async def test_shop_checks_stay_green_while_the_shop_is_off_and_empty(db):
    for check in (ops_checks.check_shop_orders, ops_checks.check_shop_printful_sync, ops_checks.check_shop_mockups):
        assert (await check(db))["status"] == "ok"


@pytest.mark.asyncio
async def test_a_hanging_order_turns_the_check_red_and_raises_the_alarm(db, monkeypatch):
    await order_in(db, "awaiting_release", order_id="frisch", hours_ago=2)
    check = await ops_checks.check_shop_orders(db)
    assert check["status"] == "ok" and check["value"].startswith("1 offene Freigaben · 0 hängend")

    await order_in(db, "printful_draft", order_id="haengt", printful_order_id=5, hours_ago=30)
    check = await ops_checks.check_shop_orders(db)
    assert check["status"] == "crit"
    assert "1× bei Printful angelegt" in check["detail"]
    assert "haengt" not in check["detail"] and "konto-1" not in check["detail"], "keine Kennungen im Check"

    # Rot ist der vorhandene Alarmweg (Auto-Check rot, docs/BETRIEB.md): der Lauf meldet die Prüfung als auffällig.
    run = await ops_checks.run_checks(db, [("shop_orders", "Shop-Bestellungen",
                                            lambda: ops_checks.check_shop_orders(db))])
    assert run["status"] == "crit" and run["failing"] == ["shop_orders"]
    sent: list[tuple[str, str]] = []

    async def notify(_db, kind, title, *_args, key=None, **_kwargs):
        sent.append((kind, key))
        return {"sent": True, "channels": ["discord"]}
    monkeypatch.setattr(ops_alerts, "notify", notify)
    assert await ops_alerts.alert_red_checks(db, run) == ["check:shop_orders"]
    assert sent == [("check_red", "check:shop_orders")], "der Alarm „Auto-Check rot“ geht raus"


@pytest.mark.asyncio
async def test_the_restore_guard_shows_in_the_checks(db):
    await shop_operations.mark_restored(db)
    check = await ops_checks.check_shop_orders(db)
    assert check["status"] == "warn" and "Sperre nach Wiederherstellung" in check["value"]
    assert "services.shop_restore reconcile" in check["detail"]


@pytest.mark.asyncio
async def test_printful_sync_warns_without_reconcile_and_records_webhooks(db):
    await order_in(db, "confirmed", order_id="b1", printful_order_id=11)
    check = await ops_checks.check_shop_printful_sync(db)
    assert check["status"] == "warn" and "Abgleich" in check["detail"]

    await webhooks.reconcile(db, StubProvider({11: "pending"}))
    body = json.dumps({"type": "order_updated", "occurred_at": "2026-12-20T10:00:00Z", "retries": 0, "store_id": 1,
                       "data": {"order": {"external_id": "lsw-b1", "status": "inprocess"}}}).encode()
    await webhooks.handle(db, body, FakePrintful.sign(body), WEBHOOK_SECRET_HEX)
    seen = await db.settings.find_one({"id": shop_operations.WEBHOOK_SEEN_ID}, {"_id": 0})
    assert set(seen) == {"id", "at", "type"} and seen["type"] == "order_updated", "nur Zeit und Typ, kein Inhalt"
    check = await ops_checks.check_shop_printful_sync(db)
    assert check["value"].startswith("Webhook vor < 1 h · Abgleich vor < 1 h")


@pytest.mark.asyncio
async def test_mockup_queue_warns_on_old_and_failed_jobs(db):
    await order_in(db, "placed", order_id="b1")  # Shop in Gebrauch
    now = now_utc()
    await db.shop_mockup_jobs.insert_many([
        {"id": "m1", "state": "queued", "created_at": (now - timedelta(hours=2)).isoformat()},
        {"id": "m2", "state": "failed", "created_at": now.isoformat(), "finished_at": now.isoformat()},
    ])
    check = await ops_checks.check_shop_mockups(db)
    assert check["status"] == "warn"
    assert check["value"] == "1 wartend · 0 bei Printful · 1 gescheitert (24 h)"
