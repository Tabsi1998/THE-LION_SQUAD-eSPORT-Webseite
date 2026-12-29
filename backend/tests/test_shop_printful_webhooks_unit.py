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
CONTRACTS = pathlib.Path(__file__).resolve().parent / "contracts" / "printful" / "webhooks"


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
    assert order["status"] == "delivered", order["status"]
    assert order["shipments"][0]["tracking_url"] == "https://track.example/TEST123", "nur https, der sichere bleibt"


@pytest.mark.asyncio
async def test_the_account_shows_tracking_link_and_expected_delivery_but_no_canceled_parcel(db):
    from services import shop_checkout

    await order_in(db, "in_production")
    shipment = {"id": 77, "carrier": "DHL", "tracking_number": "TEST123",
                "tracking_url": "https://track.example/TEST123",
                "estimated_delivery": "2026-12-12"}
    await deliver(db, event("shipment_sent", shipment=shipment))
    await deliver(db, event("shipment_canceled", occurred="2026-12-08T11:00:00Z", shipment={"id": 78}))
    mine = await shop_checkout.own_order(db, {"id": "konto-1"}, "bestellung-1")
    assert mine["shipments"] == [{"carrier": "DHL", "tracking_number": "TEST123",
                                  "tracking_url": "https://track.example/TEST123", "estimated_delivery": "2026-12-12"}]
    assert shop_checkout.public_shipments([{"tracking_url": "javascript:alert(1)"}]) == [{}], "nur https-Links"


@pytest.mark.asyncio
async def test_the_real_v2_shape_reaches_the_account_without_internal_fields(db):
    """Der Vertragsrumpf von Printful v2: ohne Versanddienst und voraussichtliche Zustellung, mit Versandtag."""
    from services import shop_checkout

    await order_in(db, "in_production")
    payload = json.loads((CONTRACTS / "shipment_sent.json").read_text(encoding="utf-8"))
    payload["data"]["order"]["external_id"] = EXTERNAL
    await deliver(db, json.dumps(payload).encode())
    (shipment,) = (await shop_checkout.own_order(db, {"id": "konto-1"}, "bestellung-1"))["shipments"]
    assert shipment == {"tracking_number": "TEST0000000001", "tracking_url": "https://track.example/TEST0000000001",
                        "shipped_at": "2026-12-04T14:30:00Z"}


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
    await order_in(db, "awaiting_release")  # noch nicht bei Printful - eine Sendung passt nicht dazu
    result = await deliver(db, event("shipment_delivered"))
    assert result["status"] == "skipped" and await status_of(db) == "awaiting_release"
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


# ---------------------------------------------------------------- QA #2819 (TAB-144)

@pytest.mark.asyncio
async def test_a_retry_after_an_abort_is_applied_not_dropped_as_duplicate(db, monkeypatch):
    await order_in(db, "in_production")
    original = webhooks._store_shipment
    calls = {"n": 0}

    async def flaky(db_, order_id, shipment, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("Datenbank weg")
        return await original(db_, order_id, shipment, **kwargs)

    monkeypatch.setattr(webhooks, "_store_shipment", flaky)
    body = event("shipment_sent", shipment={"id": 77, "tracking_number": "TEST123"})
    with pytest.raises(RuntimeError):
        await deliver(db, body)  # die Route antwortet 500, Printful wiederholt
    retry = await deliver(db, body)
    assert retry["result"] == "applied" and await status_of(db) == "shipped"
    assert (await shop_orders.get_order(db, "bestellung-1"))["shipments"][0]["tracking_number"] == "TEST123"
    assert (await deliver(db, body))["result"] == "duplicate"


@pytest.mark.asyncio
async def test_a_lost_race_is_retried_instead_of_skipped(db, monkeypatch):
    from services import shop_order_status as machine

    await order_in(db, "confirmed")
    original = machine._load
    raced = {"done": False}

    async def load_then_lose(db_, order_id):
        order = await original(db_, order_id)
        if not raced["done"]:  # zwischen Lesen und Schreiben gewinnt „order_updated“ (in Produktion)
            raced["done"] = True
            await db_.shop_orders.update_one({"id": order_id}, {"$set": {"status": "in_production"},
                                                                "$inc": {"status_version": 1}})
        return order

    monkeypatch.setattr(machine, "_load", load_then_lose)
    result = await deliver(db, event("shipment_sent"))
    assert result["status"] == "changed" and await status_of(db) == "shipped"
    assert "attention" not in await shop_orders.get_order(db, "bestellung-1"), "keine falsche Markierung"


@pytest.mark.asyncio
async def test_delivered_before_shipped_is_caught_up(db):
    await order_in(db, "in_production")
    result = await deliver(db, event("shipment_delivered", shipment={"id": 77, "tracking_number": "TEST123"}))
    assert result["status"] == "changed" and await status_of(db) == "delivered"
    late = await deliver(db, event("shipment_sent", occurred="2026-12-07T10:00:00Z", shipment={"id": 77}))
    assert late["status"] == "unchanged" and await status_of(db) == "delivered"
    statuses = [row["data"]["to"] for row in await shop_orders.events_for(db, "bestellung-1")
                if row["kind"] == "order.status"]
    assert statuses == ["shipped", "delivered"], "über „versendet“, wie die Statusmaschine es verlangt"


@pytest.mark.asyncio
async def test_reconcile_catches_up_delivered_when_every_shipment_arrived(db):
    await order_in(db, "shipped", order_id="angekommen", external="lsw-a", printful_order_id=1)
    await db.shop_orders.update_one({"id": "angekommen"}, {"$set": {"shipments": [{"id": 1, "delivered": True}]}})
    await order_in(db, "shipped", order_id="unterwegs", external="lsw-b", printful_order_id=2)
    await db.shop_orders.update_one({"id": "unterwegs"}, {"$set": {"shipments": [
        {"id": 2, "delivered": True}, {"id": 3}]}})
    await webhooks.reconcile(db, StubProvider({1: "fulfilled", 2: "fulfilled"}))
    assert await status_of(db, "angekommen") == "delivered"
    assert await status_of(db, "unterwegs") == "shipped"


@pytest.mark.asyncio
async def test_reconcile_asks_the_longest_unchecked_orders_first(db):
    for number in range(1, 4):
        await order_in(db, "failed", order_id=f"haengt-{number}", external=f"lsw-{number}", printful_order_id=number)
    provider = StubProvider({}, fail={1, 2, 3})
    for _ in range(2):
        await webhooks.reconcile(db, provider, limit=2)
    assert sorted(set(provider.asked)) == [1, 2, 3], "auch die dritte Bestellung kommt dran"


@pytest.mark.asyncio
async def test_erasing_the_account_removes_tracking_number_and_link(db):
    await order_in(db, "in_production")
    await deliver(db, event("shipment_sent", shipment={"id": 77, "carrier": "DHL", "tracking_number": "TEST123",
                                                       "tracking_url": "https://track.example/TEST123"}))
    await shop_orders.anonymize_user(db, "konto-1")
    (stored,) = (await shop_orders.get_order(db, "bestellung-1"))["shipments"]
    assert "tracking_number" not in stored and "tracking_url" not in stored
    assert stored["carrier"] == "DHL", "Versanddienst und Stand bleiben für die Buchhaltung"


@pytest.mark.asyncio
async def test_a_message_after_the_erasure_stores_no_tracking_number_or_link(db):
    await order_in(db, "in_production")
    await deliver(db, event("shipment_sent", shipment={"id": 77, "carrier": "DHL", "tracking_number": "TEST123",
                                                       "tracking_url": "https://track.example/TEST123"}))
    await shop_orders.anonymize_user(db, "konto-1")
    await deliver(db, event("shipment_delivered", occurred="2026-12-11T09:00:00Z", shipment={
        "id": 77, "carrier": "DHL", "tracking_number": "TEST123", "tracking_url": "https://track.example/TEST123"}))
    await deliver(db, event("shipment_sent", occurred="2026-12-11T10:00:00Z", shipment={
        "id": 78, "tracking_number": "TEST456", "tracking_url": "https://track.example/TEST456"}))
    order = await shop_orders.get_order(db, "bestellung-1")
    for stored in order["shipments"]:
        assert "tracking_number" not in stored and "tracking_url" not in stored, stored
    assert order["shipments"][0]["delivered"] is True, "der Stand der Sendung wird weiter nachgeführt"


class _FirstShipmentDuringErasure:
    """Stellt den Wettlauf aus #2821 nach: Die Kontolöschung hat die Bestellung schon gelesen, dann speichert eine
    Sendungsmeldung ihr Paket - erst danach schreibt die Löschung ``anonymized_at``. Mit ``crash=True`` bricht die
    Löschung direkt nach diesem Schreiben ab (#2823)."""

    def __init__(self, db, body: bytes, *, crash: bool = False):
        self._db, self._body, self._crash, self.raced = db, body, crash, False

    def __getattr__(self, name):
        return getattr(self._db, name)

    @property
    def shop_orders(self):
        outer, orders = self, self._db.shop_orders

        class Orders:
            def __getattr__(self, name):
                return getattr(orders, name)

            async def update_one(self, query, update, *args, **kwargs):
                if not outer.raced and "anonymized_at" in update.get("$set", {}):
                    outer.raced = True
                    await deliver(outer._db, outer._body)
                    if outer._crash:
                        await orders.update_one(query, update, *args, **kwargs)
                        raise RuntimeError("Prozess bricht nach dem Setzen von anonymized_at ab")
                return await orders.update_one(query, update, *args, **kwargs)

        return Orders()


@pytest.mark.asyncio
async def test_a_first_shipment_racing_the_erasure_keeps_no_tracking_number_or_link(db):
    await order_in(db, "in_production")
    racing = _FirstShipmentDuringErasure(db, event("shipment_sent", shipment={
        "id": 77, "carrier": "DHL", "tracking_number": "TEST123", "tracking_url": "https://track.example/TEST123"}))
    await shop_orders.anonymize_user(racing, "konto-1")
    assert racing.raced, "die Sendung kam zwischen Lesen und Schreiben der Löschung"
    order = await shop_orders.get_order(db, "bestellung-1")
    (stored,) = order["shipments"]
    assert "tracking_number" not in stored and "tracking_url" not in stored, stored
    assert stored["carrier"] == "DHL" and order["anonymized_at"]


@pytest.mark.asyncio
async def test_a_message_racing_the_erasure_keeps_new_shipments_and_delivered(db):
    """#2823: Die Löschung schreibt die Sendungen nicht aus ihrem alten Stand zurück."""
    await order_in(db, "in_production")
    await deliver(db, event("shipment_sent", shipment={"id": 77, "carrier": "DHL", "tracking_number": "TEST123",
                                                       "tracking_url": "https://track.example/TEST123"}))
    for racing_message in (
            event("shipment_delivered", occurred="2026-12-10T09:00:00Z", shipment={"id": 77, "carrier": "DHL"}),
            event("shipment_sent", occurred="2026-12-10T10:00:00Z", shipment={
                "id": 78, "tracking_number": "TEST456", "tracking_url": "https://track.example/TEST456"})):
        await db.shop_orders.update_one({"id": "bestellung-1"}, {"$unset": {"anonymized_at": ""}})
        racing = _FirstShipmentDuringErasure(db, racing_message)
        await shop_orders.anonymize_user(racing, "konto-1")
        assert racing.raced, "die Meldung kam zwischen Lesen und Schreiben der Löschung"
    order = await shop_orders.get_order(db, "bestellung-1")
    assert [row.get("id") for row in order["shipments"]] == [77, 78], "die neue Sendung bleibt"
    assert order["shipments"][0].get("delivered") is True, "„zugestellt“ bleibt"
    for stored in order["shipments"]:
        assert "tracking_number" not in stored and "tracking_url" not in stored, stored


@pytest.mark.asyncio
async def test_a_repeated_erasure_finishes_an_order_left_after_a_crash(db):
    """#2823: Bricht die Löschung nach dem Setzen von ``anonymized_at`` ab, räumt der nächste Lauf die Sendung auf."""
    await order_in(db, "in_production")
    crashing = _FirstShipmentDuringErasure(db, event("shipment_sent", shipment={
        "id": 77, "carrier": "DHL", "tracking_number": "TEST123", "tracking_url": "https://track.example/TEST123"}),
        crash=True)
    with pytest.raises(RuntimeError):
        await shop_orders.anonymize_user(crashing, "konto-1")
    first = await shop_orders.get_order(db, "bestellung-1")
    assert first["anonymized_at"] and first["shipments"][0].get("tracking_number"), "Stand nach dem Abbruch"
    await shop_orders.anonymize_user(db, "konto-1")
    order = await shop_orders.get_order(db, "bestellung-1")
    (stored,) = order["shipments"]
    assert "tracking_number" not in stored and "tracking_url" not in stored, stored
    assert order["anonymized_at"] == first["anonymized_at"], "der erste Löschzeitpunkt bleibt"


@pytest.mark.asyncio
async def test_a_canceled_and_replaced_shipment_does_not_block_delivered(db):
    await order_in(db, "in_production")
    await deliver(db, event("shipment_sent", shipment={"id": 77}))
    await deliver(db, event("shipment_canceled", occurred="2026-12-08T11:00:00Z", shipment={"id": 77}))
    await deliver(db, event("shipment_sent", occurred="2026-12-08T12:00:00Z", shipment={"id": 78}))
    assert await status_of(db) == "shipped"
    await deliver(db, event("shipment_delivered", occurred="2026-12-10T09:00:00Z", order={"status": "fulfilled"},
                            shipment={"id": 78}))
    order = await shop_orders.get_order(db, "bestellung-1")
    assert order["status"] == "delivered", "die stornierte Sendung zählt nicht mehr als offen"
    assert [row.get("canceled") for row in order["shipments"]] == [True, None]


@pytest.mark.asyncio
async def test_reconcile_ignores_a_canceled_shipment(db):
    await order_in(db, "shipped", printful_order_id=1)
    await db.shop_orders.update_one({"id": "bestellung-1"}, {"$set": {"shipments": [
        {"id": 1, "canceled": True}, {"id": 2, "delivered": True}]}})
    await webhooks.reconcile(db, StubProvider({1: "fulfilled"}))
    assert await status_of(db) == "delivered"


@pytest.mark.asyncio
async def test_a_shipment_without_id_is_stored_not_a_server_error(db):
    await order_in(db, "in_production")
    result = await deliver(db, event("shipment_sent", shipment={"carrier": "DHL", "tracking_number": "T1"}))
    assert result["status"] == "changed" and await status_of(db) == "shipped"
    await deliver(db, event("shipment_delivered", occurred="2026-12-10T09:00:00Z",
                            shipment={"carrier": "DHL", "tracking_number": "T1"}))
    order = await shop_orders.get_order(db, "bestellung-1")
    assert len(order["shipments"]) == 1 and order["status"] == "delivered"


@pytest.mark.asyncio
async def test_two_parcels_are_both_kept_and_only_both_delivered_close_the_order(db):
    await order_in(db, "in_production")
    for parcel in (77, 78):
        result = await deliver(db, event("shipment_sent", shipment={"id": parcel, "tracking_number": f"T{parcel}"}))
        assert result["result"] == "applied", "gleicher Zeitpunkt, andere Sendung: kein Duplikat"
    assert [row["id"] for row in (await shop_orders.get_order(db, "bestellung-1"))["shipments"]] == [77, 78]
    first = await deliver(db, event("shipment_delivered", occurred="2026-12-10T09:00:00Z", shipment={"id": 77}))
    assert first["status"] == "unchanged" and await status_of(db) == "shipped", "ein Paket ist noch unterwegs"
    await deliver(db, event("shipment_delivered", occurred="2026-12-10T09:00:00Z", shipment={"id": 78}))
    assert await status_of(db) == "delivered"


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
