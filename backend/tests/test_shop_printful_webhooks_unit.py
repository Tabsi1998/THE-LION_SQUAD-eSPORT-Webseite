"""Statusmeldungen von Printful (#1720): gültige und ungültige Signatur, doppelte Zustellung, vertauschte Reihenfolge,
unbekanntes Ereignis, Sendung, Markierung für Finanzen, Reserveabgleich.

Gegen mongomock. Signiert wird wie Printful (``FakePrintful.sign``). Erfundene Testdaten, keine echten Personen."""
import json
import pathlib
import sys

import pytest
from mongomock_motor import AsyncMongoMockClient

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from printful_fake import WEBHOOK_SECRET_HEX, FakePrintful  # noqa: E402
from services import shop_config, shop_orders, shop_schema  # noqa: E402
from services import shop_printful_webhooks as webhooks  # noqa: E402
from services.shop_common import ShopError  # noqa: E402
from services.shop_fulfillment import (  # noqa: E402
    Costs, FulfillmentOrder, FulfillmentPermanent, PrintfulOrderId)

EXTERNAL = "lsw-webhook-0001"


@pytest.fixture
def db():
    return AsyncMongoMockClient()["shop_webhooks"]


async def order_in(db, status: str, *, order_id: str = "bestellung-1", external: str = EXTERNAL,
                   printful_order_id: int | None = 4711) -> None:
    await shop_schema.apply(db)
    await db.shop_orders.insert_one({"id": order_id, "user_id": "konto-1", "status": status, "status_version": 3,
                                     "paid_at": "2026-12-01T10:00:00+00:00", "idempotency_key": f"k:{order_id}",
                                     "printful_external_id": external, "printful_order_id": printful_order_id})


def event(kind: str, *, external: str = EXTERNAL, occurred: str = "2026-12-08T10:00:00Z", retries: int = 0,
          **data) -> bytes:
    payload = {"type": kind, "occurred_at": occurred, "retries": retries, "store_id": 1,
               "data": {"order": {"external_id": external, **data.pop("order", {})}, **data}}
    return json.dumps(payload).encode()


async def deliver(db, body: bytes, *, signature: str | None = None) -> dict:
    sig = FakePrintful.sign(body) if signature is None else signature
    return await webhooks.handle(db, body, sig, WEBHOOK_SECRET_HEX)


async def status_of(db, order_id: str = "bestellung-1") -> str:
    return (await shop_orders.get_order(db, order_id))["status"]


# ---------------------------------------------------------------- Signatur

@pytest.mark.asyncio
async def test_unsigned_or_wrongly_signed_messages_change_nothing(db):
    await order_in(db, "confirmed")
    body = event("shipment_sent")
    for signature in ("", "00" * 32, FakePrintful.sign(body, "ab" * 32)):
        assert (await deliver(db, body, signature=signature)) == {"result": "rejected", "reason": "signature"}
    assert (await webhooks.handle(db, body, FakePrintful.sign(body), None))["reason"] == "not_configured"
    assert (await deliver(db, b"x" * (webhooks.MAX_BODY_BYTES + 1)))["reason"] == "too_large"
    assert (await deliver(db, b"{kein json"))["reason"] == "malformed"
    assert await status_of(db) == "confirmed"
    assert await shop_orders.events_for(db, "bestellung-1") == []


# ---------------------------------------------------------------- Ereignisse

@pytest.mark.asyncio
async def test_shipment_sent_moves_to_shipped_and_keeps_only_safe_tracking(db):
    await order_in(db, "in_production")
    shipment = {"id": 77, "carrier": "DHL", "tracking_number": "TEST123", "tracking_url": "https://track.example/TEST123",
                "estimated_delivery": "2026-12-12", "recipient": "darf nicht rein"}
    result = await deliver(db, event("shipment_sent", shipment=shipment))
    assert result == {"result": "applied", "type": "shipment_sent", "status": "changed"}
    order = await shop_orders.get_order(db, "bestellung-1")
    assert order["status"] == "shipped"
    (stored,) = order["shipments"]
    assert stored["tracking_url"] == "https://track.example/TEST123" and stored["carrier"] == "DHL"
    assert "recipient" not in stored, "keine Anschrift an der Sendung"
    await deliver(db, event("shipment_delivered", occurred="2026-12-11T09:00:00Z",
                            shipment={"id": 77, "tracking_url": "http://unsicher.example"}))
    order = await shop_orders.get_order(db, "bestellung-1")
    assert order["status"] == "delivered" and "tracking_url" not in order["shipments"][0], "nur https"


@pytest.mark.asyncio
async def test_the_same_message_twice_changes_nothing_the_second_time(db):
    await order_in(db, "confirmed")
    first = await deliver(db, event("shipment_sent"))
    again = await deliver(db, event("shipment_sent", retries=1))  # Printful wiederholt mit höherem Zähler
    assert first["result"] == "applied" and again == {"result": "duplicate", "type": "shipment_sent"}
    kinds = [row["kind"] for row in await shop_orders.events_for(db, "bestellung-1")]
    assert kinds.count("printful.shipment_sent") == 1 and kinds.count("order.status") == 1


@pytest.mark.asyncio
async def test_a_late_message_does_not_move_the_order_back(db):
    await order_in(db, "delivered")
    result = await deliver(db, event("order_updated", order={"status": "inprocess"}))
    assert result["status"] == "unchanged" and await status_of(db) == "delivered"


@pytest.mark.asyncio
async def test_hold_and_failure_set_the_failed_state_and_flag_finance(db):
    await order_in(db, "confirmed")
    result = await deliver(db, event("order_put_hold"))
    assert result["status"] == "changed" and await status_of(db) == "failed"
    order = await shop_orders.get_order(db, "bestellung-1")
    assert order["attention"]["reason"] == "Printful hat den Auftrag angehalten."


@pytest.mark.asyncio
async def test_a_transition_the_state_machine_forbids_is_noted_and_flagged(db):
    await order_in(db, "printful_draft")
    result = await deliver(db, event("shipment_delivered"))
    assert result["status"] == "skipped" and await status_of(db) == "printful_draft"
    assert "passt nicht zum Stand" in (await shop_orders.get_order(db, "bestellung-1"))["attention"]["reason"]


@pytest.mark.asyncio
async def test_order_updated_follows_the_printful_state(db):
    await order_in(db, "printful_draft")
    await deliver(db, event("order_updated", order={"status": "pending"}))
    assert await status_of(db) == "confirmed"
    await deliver(db, event("order_updated", occurred="2026-12-08T11:00:00Z", order={"status": "inprocess"}))
    assert await status_of(db) == "in_production"


@pytest.mark.asyncio
async def test_unknown_types_and_unknown_orders_are_ignored(db):
    await order_in(db, "confirmed")
    assert (await deliver(db, event("catalog_price_changed")))["result"] == "ignored"
    assert (await deliver(db, event("mockup_task_finished")))["result"] == "ignored"
    assert (await deliver(db, event("shipment_sent", external="lsw-fremd")))["reason"] == "unknown_order"
    assert await status_of(db) == "confirmed"


# ---------------------------------------------------------------- Reserveabgleich

class StubProvider:
    def __init__(self, states: dict[int, str], fail: set[int] = frozenset()):
        self.states, self.fail, self.asked = states, set(fail), []

    async def get_order(self, order_id: PrintfulOrderId) -> FulfillmentOrder:
        self.asked.append(order_id.value)
        if order_id.value in self.fail:
            raise FulfillmentPermanent("not_found")
        costs = Costs(currency="EUR", calculation_status="done", subtotal_cents=None, discount_cents=None,
                      shipping_cents=None, tax_cents=None, vat_cents=None, total_cents=None)
        return FulfillmentOrder(id=order_id, external_id=None, status=self.states[order_id.value], shipping="STANDARD",
                                costs=costs, items=())


@pytest.mark.asyncio
async def test_reconcile_catches_up_a_missed_message_and_skips_closed_orders(db):
    await order_in(db, "confirmed", order_id="offen", external="lsw-a", printful_order_id=1)
    await order_in(db, "delivered", order_id="fertig", external="lsw-b", printful_order_id=2)
    await order_in(db, "awaiting_release", order_id="ohne-auftrag", external="lsw-c", printful_order_id=None)
    await order_in(db, "in_production", order_id="weg", external="lsw-d", printful_order_id=4)
    provider = StubProvider({1: "fulfilled", 4: "inprocess"}, fail={4})
    counts = await webhooks.reconcile(db, provider)
    assert counts == {"checked": 2, "changed": 1, "skipped": 0, "failed": 1}
    assert sorted(provider.asked) == [1, 4], "abgeschlossene und Bestellungen ohne Auftrag nicht abfragen"
    assert await status_of(db, "offen") == "shipped"
    assert (await webhooks.reconcile(db, StubProvider({1: "fulfilled"}, fail={4})))["changed"] == 0


# ---------------------------------------------------------------- Geheimnis in den Einstellungen

@pytest.mark.asyncio
async def test_the_webhook_secret_is_stored_encrypted_and_checked(db):
    actor = {"id": "systemadmin-test"}
    with pytest.raises(ShopError, match="Hex-Text"):
        await shop_config.set_webhook_secret(db, "kein-hex", actor=actor, reason="Einrichtung")
    await shop_config.set_webhook_secret(db, WEBHOOK_SECRET_HEX.upper(), actor=actor, reason="Einrichtung")
    stored = await db.settings.find_one({"id": shop_config.SETTINGS_ID}, {"_id": 0})
    assert WEBHOOK_SECRET_HEX not in str(stored), "nur verschlüsselt gespeichert"
    assert await shop_config.printful_webhook_secret(db) == WEBHOOK_SECRET_HEX
    with pytest.raises(ShopError, match="Grund"):
        await shop_config.set_webhook_secret(db, "", actor=actor, reason="")
    await shop_config.set_webhook_secret(db, "", actor=actor, reason="Webhook bei Printful gelöscht")
    assert await shop_config.printful_webhook_secret(db) is None


# ---------------------------------------------------------------- Route

@pytest.mark.asyncio
async def test_the_route_is_closed_without_secret_rejects_bad_signatures_and_applies_good_ones():
    import pytest_asyncio  # noqa: F401 - nur damit der Harness geladen ist

    from flow_harness import make_flow

    flow, shutdown = make_flow()
    try:
        await order_in(flow.db, "in_production")
        flow.act_as(None)
        body = event("shipment_sent")
        headers = {"content-type": "application/json", "x-pf-webhook-signature": FakePrintful.sign(body)}
        closed = await flow.post("/api/shop/printful/webhook", content=body, headers=headers)
        assert closed.status_code == 503
        await shop_config.set_webhook_secret(flow.db, WEBHOOK_SECRET_HEX, actor={"id": "system-test"},
                                             reason="Einrichtung")
        bad = await flow.post("/api/shop/printful/webhook", content=body,
                              headers={**headers, "x-pf-webhook-signature": "00" * 32})
        assert bad.status_code == 401 and await status_of(flow.db) == "in_production"
        good = await flow.post("/api/shop/printful/webhook", content=body, headers=headers)
        assert good.status_code == 200 and good.json() == {"ok": True}
        assert await status_of(flow.db) == "shipped"
        again = await flow.post("/api/shop/printful/webhook", content=body, headers=headers)
        assert again.status_code == 200, "eine Wiederholung bekommt 200, damit Printful aufhört"
        huge = b"{" + b" " * (webhooks.MAX_BODY_BYTES + 10) + b"}"
        too_big = await flow.post("/api/shop/printful/webhook", content=huge,
                                  headers={**headers, "x-pf-webhook-signature": FakePrintful.sign(huge)})
        assert too_big.status_code == 413
    finally:
        await shutdown()
