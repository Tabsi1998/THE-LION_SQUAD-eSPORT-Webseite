"""Bestellübersicht im Admin (#1723): wer sie sieht, Filter, Schnellfilter, Aktionen, Notizen, Export und Protokoll.

Durch die echte Anwendung (flow_harness). Erfundene Daten, keine echten Personen."""
import csv
import io
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from shop_testdata import publish_unchecked  # noqa: E402

BASE = "/api/admin/shop"
BY = {"actor_id": "test", "reason": "Testdaten"}
BILLING = {"name": "Testperson Eins", "street": "Probegasse 1", "zip": "1010", "city": "Wien", "country": "AT",
           "source": "dolibarr"}
SHIPPING = {"recipient": "Testperson Zwei", "street": "Musterweg 2", "zip": "8010", "city": "Graz", "country": "AT",
            "source": "checkout"}


@pytest_asyncio.fixture
async def flow():
    from services import shop_schema

    instance, shutdown = make_flow()
    try:
        await shop_schema.apply(instance.db)
        yield instance
    finally:
        await shutdown()


async def people(flow) -> dict:
    player = await flow.add_user(role="player", name="spieler")
    lead = await flow.add_user(role="tournament_admin", name="turnierleitung")
    finance = await flow.add_user(role="player", name="kassier")
    await flow.db.users.update_one({"id": finance["id"]}, {"$set": {"areas": ["finance"]}})
    finance["areas"] = ["finance"]
    return {"spieler": player, "turnierleitung": lead, "finanzen": finance}


async def catalog(flow) -> dict:
    from services import shop_catalog

    out = {}
    for slug in ("shirt", "kappe"):
        product = await shop_catalog.create_product(flow.db, {"slug": slug, "title": slug.title(),
                                                              "base_price_cents": 2000}, **BY)
        variant = await shop_catalog.create_variant(flow.db, product["id"], {"sku": f"{slug}-m", "label": "M"}, **BY)
        await publish_unchecked(flow.db, product["id"], visibility="public")
        out[slug] = {"product": product["id"], "variant": variant["id"]}
    return out


async def order(flow, variant_id: str, key: str, *, buyer_kind: str = "member", **fields) -> dict:
    from services import shop_orders

    placed, _ = await shop_orders.place_order(
        flow.db, user_id=f"konto-{key}", idempotency_key=f"flow-{key}", buyer_kind=buyer_kind,
        lines=[{"variant_id": variant_id, "quantity": 1}], shipping_estimate_cents=590,
        billing_address=dict(BILLING), shipping_address=dict(SHIPPING), actor_id="konto-test")
    if fields:
        await flow.db.shop_orders.update_one({"id": placed["id"]}, {"$set": fields})
    return {**placed, **fields}


def ids(answer) -> set[str]:
    return {row["id"] for row in answer.json()["orders"]}


@pytest.mark.asyncio
async def test_only_finance_sees_the_overview_and_its_actions(flow):
    who = await people(flow)
    shop = await catalog(flow)
    placed = await order(flow, shop["shirt"]["variant"], "0001")
    for name in ("spieler", "turnierleitung"):
        flow.act_as(who[name])
        for answer in (await flow.get(f"{BASE}/orders"), await flow.get(f"{BASE}/orders/export.csv"),
                       await flow.get(f"{BASE}/orders/{placed['id']}"),
                       await flow.post(f"{BASE}/orders/{placed['id']}/notes", json={"text": "Hallo"}),
                       await flow.post(f"{BASE}/orders/{placed['id']}/action",
                                       json={"target": "cancelled", "reason": "x", "expected_version": 0})):
            assert answer.status_code == 403, (name, answer.request.url)
    flow.act_as(who["finanzen"])
    assert (await flow.get(f"{BASE}/orders")).status_code == 200


@pytest.mark.asyncio
async def test_filters_and_quick_filters(flow):
    who = await people(flow)
    shop = await catalog(flow)
    old = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()
    normal = await order(flow, shop["shirt"]["variant"], "0001")
    public = await order(flow, shop["kappe"]["variant"], "0002", buyer_kind="public", created_at=old)
    release = await order(flow, shop["shirt"]["variant"], "0003", status="awaiting_release", paid_at=old)
    failed = await order(flow, shop["shirt"]["variant"], "0004", status="failed", paid_at=old,
                         attention={"reason": "Fehler", "source": "printful:order_failed", "at": old})
    held = await order(flow, shop["shirt"]["variant"], "0005", status="failed", paid_at=old,
                       attention={"reason": "Angehalten", "source": "printful:order_put_hold", "at": old})
    review = await order(flow, shop["shirt"]["variant"], "0006", precheck={"result": "warning", "at": old})
    prize = await order(flow, shop["kappe"]["variant"], "0007", order_source="prize")
    flow.act_as(who["finanzen"])

    everything = await flow.get(f"{BASE}/orders")
    assert everything.status_code == 200
    body = everything.json()
    assert len(body["orders"]) == 7
    assert body["quick"] == {"release": 1, "failed": 1, "review": 1, "held": 1}
    assert body["quick_labels"]["held"] == "angehalten"
    assert "Testperson" not in everything.text and "Probegasse" not in everything.text
    assert "konto-" not in everything.text  # keine Konto-Kennung in der Liste

    assert ids(await flow.get(f"{BASE}/orders?quick=release")) == {release["id"]}
    assert ids(await flow.get(f"{BASE}/orders?quick=failed")) == {failed["id"]}
    assert ids(await flow.get(f"{BASE}/orders?quick=held")) == {held["id"]}
    assert ids(await flow.get(f"{BASE}/orders?quick=review")) == {review["id"]}
    assert ids(await flow.get(f"{BASE}/orders?status=failed")) == {failed["id"], held["id"]}
    assert ids(await flow.get(f"{BASE}/orders?buyer_kind=public")) == {public["id"]}
    assert ids(await flow.get(f"{BASE}/orders?product={shop['kappe']['product']}")) == {public["id"], prize["id"]}
    assert ids(await flow.get(f"{BASE}/orders?source=prize")) == {prize["id"]}
    assert prize["id"] not in ids(await flow.get(f"{BASE}/orders?source=buyer"))
    assert normal["id"] in ids(await flow.get(f"{BASE}/orders?source=buyer"))
    recent = (datetime.now(timezone.utc) - timedelta(days=5)).date().isoformat()
    assert public["id"] not in ids(await flow.get(f"{BASE}/orders?from={recent}"))
    old_day = (datetime.now(timezone.utc) - timedelta(days=41)).date().isoformat()
    assert ids(await flow.get(f"{BASE}/orders?from={old_day}&to={recent}")) == {public["id"]}

    for bad in ("quick=alles", "status=gibts", "buyer_kind=firma", "source=fremd", "from=2026-02-30"):
        assert (await flow.get(f"{BASE}/orders?{bad}")).status_code in (400, 422), bad
    assert (await flow.get(f"{BASE}/orders?from=2026-05-02&to=2026-05-01")).status_code == 400


@pytest.mark.asyncio
async def test_detail_is_logged_and_actions_go_through_the_status_machine(flow):
    who = await people(flow)
    shop = await catalog(flow)
    paid = datetime.now(timezone.utc).isoformat()
    failed = await order(flow, shop["shirt"]["variant"], "0001", status="failed", paid_at=paid,
                         attention={"reason": "Angehalten", "source": "printful:order_put_hold", "at": paid})
    flow.act_as(who["finanzen"])
    detail = await flow.get(f"{BASE}/orders/{failed['id']}")
    assert detail.status_code == 200
    data = detail.json()
    assert data["order"]["billing_address"]["name"] == "Testperson Eins"
    assert data["number"].startswith("LSW-")
    # Bezahlt: zurück in die Freigabe, nie zurück zur Zahlung (QA #2836).
    assert [action["target"] for action in data["actions"]] == ["awaiting_release", "cancelled"]
    assert await flow.db.audit_logs.count_documents({"action": "shop.order.view", "target_id": failed["id"],
                                                     "actor_id": who["finanzen"]["id"]}) == 1

    url = f"{BASE}/orders/{failed['id']}/action"
    assert (await flow.post(url, json={"target": "awaiting_payment", "reason": "Doch nicht bezahlt",
                                       "expected_version": 0})).status_code == 400
    # Ohne Grund nicht, mit veralteter Version nicht, und nur, was angeboten wird.
    assert (await flow.post(url, json={"target": "awaiting_release", "reason": "",
                                       "expected_version": 0})).status_code == 400
    assert (await flow.post(url, json={"target": "awaiting_release", "reason": "Printful hat freigegeben",
                                       "expected_version": 7})).status_code == 409
    assert (await flow.post(url, json={"target": "shipped", "reason": "Einfach so",
                                       "expected_version": 0})).status_code == 400
    moved = await flow.post(url, json={"target": "awaiting_release", "reason": "Printful hat freigegeben",
                                       "expected_version": 0})
    assert moved.status_code == 200, moved.text
    assert moved.json()["order"]["status"] == "awaiting_release"
    stored = await flow.db.shop_orders.find_one({"id": failed["id"]})
    assert stored["status"] == "awaiting_release" and "attention" not in stored
    kinds = [event["kind"] async for event in flow.db.shop_order_events.find({"order_id": failed["id"]})]
    assert "order.status" in kinds and "order.attention_resolved" in kinds
    assert await flow.db.audit_logs.count_documents({"action": "shop.order.status", "target_id": failed["id"]}) == 1


@pytest.mark.asyncio
async def test_cancel_only_before_printful_and_notes(flow):
    who = await people(flow)
    shop = await catalog(flow)
    fresh = await order(flow, shop["shirt"]["variant"], "0001")
    at_printful = await order(flow, shop["shirt"]["variant"], "0002", status="failed", paid_at="2026-01-01T00:00:00",
                              printful_order_id=123)
    flow.act_as(who["finanzen"])
    cancelled = await flow.post(f"{BASE}/orders/{fresh['id']}/action",
                                json={"target": "cancelled", "reason": "Doppelt bestellt", "expected_version": 0})
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["actions"] == []
    assert await flow.db.audit_logs.count_documents({"action": "shop.order.cancel", "target_id": fresh["id"]}) == 1
    refused = await flow.post(f"{BASE}/orders/{at_printful['id']}/action",
                              json={"target": "cancelled", "reason": "Zu spät", "expected_version": 0})
    assert refused.status_code == 400 and "Printful" in refused.json()["detail"]
    detail = (await flow.get(f"{BASE}/orders/{at_printful['id']}")).json()
    assert "cancelled" not in [action["target"] for action in detail["actions"]]

    note = await flow.post(f"{BASE}/orders/{fresh['id']}/notes",
                           json={"text": "Rückruf an test@example.test erledigt"})
    assert note.status_code == 200, note.text
    assert "test@example.test" not in note.json()["event"]["data"]["text"]
    assert (await flow.post(f"{BASE}/orders/{fresh['id']}/notes", json={"text": " "})).status_code in (400, 422)
    assert (await flow.post(f"{BASE}/orders/gibt-es-nicht/notes", json={"text": "Hallo"})).status_code == 404


@pytest.mark.asyncio
async def test_export_has_no_personal_fields_and_is_logged(flow):
    who = await people(flow)
    shop = await catalog(flow)
    await order(flow, shop["shirt"]["variant"], "0001", invoice_ref="=SUMME(A1)")
    await order(flow, shop["kappe"]["variant"], "0002", buyer_kind="public")
    flow.act_as(who["finanzen"])
    answer = await flow.get(f"{BASE}/orders/export.csv")
    assert answer.status_code == 200
    assert answer.headers["x-export-rows"] == "2"
    text = answer.text.lstrip("﻿")
    for personal in ("Testperson", "Probegasse", "Musterweg", "Wien", "konto-", "IBAN"):
        assert personal not in text, personal
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    assert rows[0][0] == "Bestellung" and len(rows) == 3
    assert "'=SUMME(A1)" in text  # keine Formel in der Tabellenkalkulation
    assert {row[3] for row in rows[1:]} == {"Mitglied", "öffentlich"}
    only_public = await flow.get(f"{BASE}/orders/export.csv?buyer_kind=public")
    assert only_public.headers["x-export-rows"] == "1"
    logged = await flow.db.audit_logs.find_one({"action": "shop.order.export", "data.rows": 2})
    assert logged is not None


@pytest.mark.asyncio
async def test_dashboard_shows_shop_tasks_only_for_finance(flow):
    who = await people(flow)
    shop = await catalog(flow)
    await order(flow, shop["shirt"]["variant"], "0001", status="awaiting_release",
                paid_at=datetime.now(timezone.utc).isoformat())
    flow.act_as(who["finanzen"])
    board = (await flow.get("/api/admin/dashboard")).json()
    assert board["shop_orders"]["release"] == 1
    flow.act_as(who["turnierleitung"])
    board = (await flow.get("/api/admin/dashboard")).json()
    assert "shop_orders" not in board


@pytest.mark.asyncio
async def test_unpaid_failed_order_goes_back_to_payment_not_to_release(flow):
    who = await people(flow)
    shop = await catalog(flow)
    unpaid = await order(flow, shop["shirt"]["variant"], "0001", status="failed")
    flow.act_as(who["finanzen"])
    detail = (await flow.get(f"{BASE}/orders/{unpaid['id']}")).json()
    assert [action["target"] for action in detail["actions"]] == ["awaiting_payment", "cancelled"]
    moved = await flow.post(f"{BASE}/orders/{unpaid['id']}/action",
                            json={"target": "awaiting_payment", "reason": "Zahlung fehlt noch", "expected_version": 0})
    assert moved.status_code == 200, moved.text
    assert moved.json()["order"]["status"] == "awaiting_payment"
