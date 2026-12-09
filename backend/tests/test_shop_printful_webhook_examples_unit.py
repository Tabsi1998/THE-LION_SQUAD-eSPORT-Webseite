"""Beispielmeldungen von Printful gegen die Webhook-Route (#1728, Stufe 1 der Shop-Teststrategie).

Die Meldungen liegen in ``contracts/printful/webhooks/`` (Quelle und Stand in ``manifest.json``, „webhook_examples“) und
haben die Form aus dem Vertrag (``x-webhooks``) - anders als die knappen Meldungen in
``test_shop_printful_webhooks_unit.py``, die nur die Felder tragen, die der jeweilige Fall braucht. Der Fake signiert
sie (``FakePrintful.webhook``), die Tests spielen sie über ``POST /api/shop/printful/webhook``. Erfundene Werte.
"""
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from printful_fake import (  # noqa: E402
    MANIFEST, SPEC, WEBHOOK_EXAMPLES, WEBHOOK_SECRET_HEX, ContractViolation, FakePrintful, validate_webhook,
    webhook_example)
from services import shop_config, shop_orders, shop_schema  # noqa: E402
from services import shop_printful_webhooks as webhooks  # noqa: E402

ROUTE = "/api/shop/printful/webhook"


def example_files() -> set[str]:
    return {f"webhooks/{path.name}" for path in WEBHOOK_EXAMPLES.glob("*.json")}


# ---------------------------------------------------------------- Beispiele und Vertrag

def test_every_example_is_listed_in_the_manifest_with_source_and_date():
    listed = MANIFEST["webhook_examples"]
    assert set(listed["files"]) == example_files(), "jede Beispieldatei steht im Manifest und umgekehrt"
    assert listed["source"].startswith(MANIFEST["source"])
    assert len(listed["retrieved"]) == 10 and listed["retrieved"][4] == "-"
    assert {"shipment_sent", "order_updated", "order_failed"} <= {pathlib.Path(name).stem for name in listed["files"]}


@pytest.mark.parametrize("name", sorted(example_files()))
def test_every_example_matches_the_contract_and_is_handled_by_the_shop(name):
    kind = pathlib.Path(name).stem
    payload = webhook_example(kind)
    assert payload["type"] == kind, "der Dateiname ist der Ereignistyp"
    validate_webhook(payload)
    assert kind in SPEC["x-webhooks"]["events"]
    assert kind in webhooks.EVENT_TARGETS, "die Website kennt den Typ"


@pytest.mark.parametrize("change, hint", [
    (lambda p: p.pop("retries"), "Pflichtfeld retries"),
    (lambda p: p["data"]["shipment"].pop("tracking_number"), "Pflichtfeld tracking_number"),
    (lambda p: p["data"]["order"].update(id="4711"), "Ganzzahl"),
    (lambda p: p.update(type="shipment_teleported"), "steht nicht in x-webhooks.events"),
])
def test_the_contract_check_rejects_a_broken_message(change, hint):
    payload = webhook_example("shipment_sent")
    change(payload)
    with pytest.raises(ContractViolation, match=hint):
        validate_webhook(payload)


def test_changes_are_checked_against_the_contract_too():
    with pytest.raises(ContractViolation, match="Ganzzahl"):
        FakePrintful.webhook("order_updated", retries="0")
    body, signature = FakePrintful.webhook("order_updated", retries=2, order={"status": "pending"})
    payload = json.loads(body)
    assert payload["retries"] == 2 and payload["data"]["order"]["status"] == "pending"
    assert payload["data"]["order"]["external_id"] == "lsw-beispiel-0001", "nur das genannte Feld ändert sich"
    assert signature == FakePrintful.sign(body)


# ---------------------------------------------------------------- Über die Route

async def order_in(db, order_id: str, external: str, printful_order_id: int) -> None:
    await db.shop_orders.insert_one({"id": order_id, "user_id": "konto-1", "status": "confirmed", "status_version": 3,
                                     "paid_at": "2026-12-01T10:00:00+00:00", "idempotency_key": f"k:{order_id}",
                                     "printful_external_id": external, "printful_order_id": printful_order_id})


async def post(flow, body: bytes, signature: str):
    return await flow.post(ROUTE, content=body, headers={"content-type": "application/json",
                                                         "x-pf-webhook-signature": signature})


@pytest.mark.asyncio
async def test_the_examples_replayed_against_the_route_move_the_orders():
    from flow_harness import make_flow

    flow, shutdown = make_flow()
    try:
        await shop_schema.apply(flow.db)
        await order_in(flow.db, "bestellung-1", "lsw-beispiel-0001", 4711)
        await order_in(flow.db, "bestellung-2", "lsw-beispiel-0002", 4712)
        await shop_config.set_webhook_secret(flow.db, WEBHOOK_SECRET_HEX, actor={"id": "system-test"},
                                             reason="Einrichtung")
        flow.act_as(None)

        # Stand geändert: Printful produziert.
        response = await post(flow, *FakePrintful.webhook("order_updated"))
        assert response.status_code == 200 and response.json() == {"ok": True}
        assert (await shop_orders.get_order(flow.db, "bestellung-1"))["status"] == "in_production"

        # Sendung: Stand „versendet“, Sendungsnummer und Link an der Bestellung, sonst nichts aus der Meldung.
        body, signature = FakePrintful.webhook("shipment_sent")
        assert (await post(flow, body, signature)).status_code == 200
        order = await shop_orders.get_order(flow.db, "bestellung-1")
        assert order["status"] == "shipped"
        (shipment,) = order["shipments"]
        assert shipment["id"] == 9001 and shipment["tracking_number"] == "TEST0000000001"
        assert shipment["tracking_url"] == "https://track.example/TEST0000000001"
        assert not {"store_id", "reshipment", "ship_date", "created_at"} & set(shipment), "nur die bekannten Felder"
        events = len(await shop_orders.events_for(flow.db, "bestellung-1"))

        # Printful stellt dieselbe Meldung noch einmal zu: 200, keine Änderung.
        assert (await post(flow, body, signature)).status_code == 200
        again, _ = FakePrintful.webhook("shipment_sent", retries=1)
        assert (await post(flow, again, FakePrintful.sign(again))).status_code == 200
        assert len(await shop_orders.events_for(flow.db, "bestellung-1")) == events

        # Fehler: Stand „Fehler“ und Markierung für Finanzen - an der richtigen Bestellung.
        assert (await post(flow, *FakePrintful.webhook("order_failed"))).status_code == 200
        failed = await shop_orders.get_order(flow.db, "bestellung-2")
        assert failed["status"] == "failed" and failed["attention"]["source"] == "printful:order_failed"
        assert (await shop_orders.get_order(flow.db, "bestellung-1"))["status"] == "shipped"
    finally:
        await shutdown()


@pytest.mark.asyncio
async def test_a_changed_example_with_the_old_signature_is_refused():
    from flow_harness import make_flow

    flow, shutdown = make_flow()
    try:
        await shop_schema.apply(flow.db)
        await order_in(flow.db, "bestellung-1", "lsw-beispiel-0001", 4711)
        await shop_config.set_webhook_secret(flow.db, WEBHOOK_SECRET_HEX, actor={"id": "system-test"},
                                             reason="Einrichtung")
        flow.act_as(None)
        body, signature = FakePrintful.webhook("order_updated")
        forged = body.replace(b'"inprocess"', b'"canceled"')
        assert forged != body
        assert (await post(flow, forged, signature)).status_code == 401
        _, foreign = FakePrintful.webhook("order_updated", secret_hex="ab" * 32)
        assert (await post(flow, body, foreign)).status_code == 401
        assert (await shop_orders.get_order(flow.db, "bestellung-1"))["status"] == "confirmed"
        assert await shop_orders.events_for(flow.db, "bestellung-1") == []
    finally:
        await shutdown()
