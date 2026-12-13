"""Benachrichtigungen zu Shop-Bestellungen, Rest aus #1722: Rückfrage an den Käufer, Prüffälle an Finanzen und die
Erinnerungstage aus den Shop-Einstellungen.

- Rückfrage: von Finanzen aus der Bestellansicht, je Anlass höchstens einmal, im Verlauf protokolliert, Pflicht-Mail
  mit Link ins Konto - auch wenn der Käufer das Thema „Shop-Bestellungen“ abbestellt hat.
- Prüffälle: Vorab-Prüfung mit Warnung oder Fehler (nicht doppelt bei gleichem Ergebnis), Preis nicht prüfbar und
  Markierungen von Printful - ohne Doppelmeldung zu „Fehler“ und „Retoure“, die der Statuswechsel schon meldet.
- Erinnerungstage: Finanzen stellt sie ein (mit Prüfung und Protokoll), sie gelten nur für neue Bestellungen.

Erfundene Konten, keine Beträge und keine Anschriften in den Texten. Printful nur über ``printful_fake``."""
import json
import pathlib
import sys
from datetime import date, timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from printful_fake import WEBHOOK_SECRET_HEX, FakePrintful  # noqa: E402
from models import now_utc  # noqa: E402
from services import shop_checkout, shop_config, shop_order_admin, shop_schema  # noqa: E402
from services import shop_notifications as notices  # noqa: E402
from services import shop_order_status as status  # noqa: E402
from services import shop_printful_webhooks as webhooks  # noqa: E402
from services.dolibarr_policy import club_today  # noqa: E402
from services.shop_common import ShopConflict, ShopError  # noqa: E402
from services.shop_fulfillment import Costs, FulfillmentOrder  # noqa: E402
from services.shop_order_events import append_event  # noqa: E402

ORDER = "aaaabbbb-cccc-dddd-eeee-ffff00002222"
NUMBER = "LSW-AAAABBBBCC"
EXTERNAL = "lsw-aaaabbbb"
TODAY = date.fromisoformat(club_today())


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def people(flow):
    buyer = await flow.add_user(role="player", name="kaeufer")
    kassier = await flow.add_user(role="player", name="kassier")
    await flow.db.users.update_one({"id": kassier["id"]}, {"$set": {"areas": ["finance"]}})
    kassier["areas"] = ["finance"]
    obmann = await flow.add_user(role="club_admin", name="obmann")
    return buyer, kassier, obmann


async def order(flow, buyer, *, state=status.AWAITING_PAYMENT, rules=None, created_at=None):
    await shop_schema.apply(flow.db)
    now = created_at or now_utc().isoformat()
    await flow.db.shop_orders.insert_one({
        "id": ORDER, "user_id": buyer["id"], "status": state, "status_version": 3, "status_changed_at": now,
        "idempotency_key": f"{buyer['id']}:{ORDER}", "printful_external_id": EXTERNAL, "printful_order_id": 4711,
        "paid_at": None if state == status.AWAITING_PAYMENT else now,
        "frozen": {"total_cents": 4990, "payment_rules": rules or {"reminder_days": [10, 17], "overdue_after_days": 14}},
        "created_at": now, "updated_at": now,
    })


async def notices_of(flow, user_id=None, kind=None):
    query = {"kind": kind or {"$in": [notices.KIND_BUYER, notices.KIND_FINANCE, notices.KIND_REMINDER]}}
    if user_id:
        query["user_id"] = user_id
    return await flow.db.notifications.find(query, {"_id": 0}).sort("created_at", 1).to_list(100)


async def required_mails(flow):
    return await flow.db.mail_jobs.find({"template_key": notices.MAIL_REQUIRED}, {"_id": 0}).to_list(100)


def no_money_or_address(rows):
    for row in rows:
        text = f"{row.get('title')} {row.get('body')}"
        assert "€" not in text and "49,90" not in text and "4990" not in text, text
        assert "Teststraße" not in text and "1010" not in text, text


# ---------------------------------------------------------------- Rückfrage


@pytest.mark.asyncio
async def test_a_query_reaches_the_buyer_once_per_topic_with_a_link_and_a_required_mail(flow):
    buyer, kassier, _obmann = await people(flow)
    await order(flow, buyer)
    await shop_order_admin.ask_buyer(flow.db, ORDER, "address", actor_id=kassier["id"])
    counts = await notices.send_pending(flow.db)
    assert counts["buyer"] == 1

    rows = await notices_of(flow, buyer["id"])
    assert [row["title"] for row in rows] == ["Rückfrage zu deiner Bestellung"]
    assert NUMBER in rows[0]["body"] and "Lieferanschrift" in rows[0]["body"]
    assert rows[0]["url"] == f"/shop/bestellung/{ORDER}" and rows[0]["meta"]["category"] == "shop_orders"
    no_money_or_address(rows)
    mails = await required_mails(flow)
    assert len(mails) == 1 and NUMBER in mails[0]["subject"] and "€" not in mails[0]["html"]

    # Derselbe Anlass ein zweites Mal: abgelehnt, nichts Neues.
    with pytest.raises(ShopConflict):
        await shop_order_admin.ask_buyer(flow.db, ORDER, "address", actor_id=kassier["id"])
    assert (await notices.send_pending(flow.db))["buyer"] == 0
    # Ein anderer Anlass geht.
    await shop_order_admin.ask_buyer(flow.db, ORDER, "gamertag", actor_id=kassier["id"])
    await notices.send_pending(flow.db)
    assert len(await notices_of(flow, buyer["id"])) == 2 and len(await required_mails(flow)) == 2

    events = await flow.db.shop_order_events.find({"order_id": ORDER, "kind": "order.query"}, {"_id": 0}).to_list(10)
    assert sorted(event["data"]["topic"] for event in events) == ["address", "gamertag"]
    assert all(event["actor_id"] == kassier["id"] for event in events)
    # Die Käufer-Ansicht zeigt die Rückfragen - ohne wer gefragt hat.
    summary = await shop_checkout.summary(flow.db, await flow.db.shop_orders.find_one({"id": ORDER}, {"_id": 0}))
    assert [row["label"] for row in summary["queries"]] == ["Anschrift unvollständig", "Gamertag nicht bestätigt"]
    assert kassier["id"] not in str(summary["queries"])


@pytest.mark.asyncio
async def test_a_query_is_a_required_mail_even_when_the_topic_is_switched_off(flow):
    buyer, kassier, _obmann = await people(flow)
    off = {f"{channel}:shop_orders": False for channel in ("in_app", "push", "browser", "email")}
    await flow.db.users.update_one({"id": buyer["id"]}, {"$set": {"notification_preferences": off}})
    await order(flow, buyer)
    await shop_order_admin.ask_buyer(flow.db, ORDER, "printful_data", actor_id=kassier["id"])
    await notices.send_pending(flow.db)
    assert await notices_of(flow, buyer["id"]) == []
    assert len(await required_mails(flow)) == 1


@pytest.mark.asyncio
async def test_no_query_for_unknown_topics_closed_orders_or_erased_accounts(flow):
    buyer, kassier, _obmann = await people(flow)
    await order(flow, buyer, state=status.DELIVERED)
    with pytest.raises(ShopError):
        await shop_order_admin.ask_buyer(flow.db, ORDER, "irgendwas", actor_id=kassier["id"])
    with pytest.raises(ShopConflict):
        await shop_order_admin.ask_buyer(flow.db, ORDER, "address", actor_id=kassier["id"])
    await flow.db.shop_orders.update_one({"id": ORDER}, {"$set": {"status": status.AWAITING_PAYMENT,
                                                                  "anonymized_at": now_utc().isoformat()}})
    with pytest.raises(ShopConflict):
        await shop_order_admin.ask_buyer(flow.db, ORDER, "address", actor_id=kassier["id"])
    with pytest.raises(LookupError):
        await shop_order_admin.ask_buyer(flow.db, "gibt-es-nicht", "address", actor_id=kassier["id"])
    assert await flow.db.shop_order_events.count_documents({"kind": "order.query"}) == 0


@pytest.mark.asyncio
async def test_only_finance_asks_through_the_route_and_it_is_logged(flow):
    buyer, kassier, _obmann = await people(flow)
    await order(flow, buyer)
    url = f"/api/admin/shop/orders/{ORDER}/query"
    flow.act_as(buyer)
    assert (await flow.post(url, json={"topic": "address"})).status_code == 403
    flow.act_as(kassier)
    answer = await flow.post(url, json={"topic": "address"})
    assert answer.status_code == 200, answer.text
    asked = {row["key"]: row["asked_at"] for row in answer.json()["query_topics"]}
    assert asked["address"] and asked["gamertag"] is None and asked["printful_data"] is None
    assert (await flow.post(url, json={"topic": "address"})).status_code == 409
    assert (await flow.post(url, json={"topic": "address", "text": "frei"})).status_code == 422
    detail = (await flow.get(f"/api/admin/shop/orders/{ORDER}")).json()
    assert [row["key"] for row in detail["query_topics"]] == ["address", "gamertag", "printful_data"]
    logged = await flow.db.audit_logs.find({"action": "shop.order.query"}, {"_id": 0}).to_list(10)
    assert len(logged) == 1


# ---------------------------------------------------------------- Prüffälle an Finanzen


async def precheck_event(flow, result, *, actor_id=None, failed=(), warn=0):
    await append_event(flow.db, ORDER, "order.precheck", actor_id=actor_id,
                       data={"result": result, "failed": list(failed),
                             "counts": {"ok": 1, "warn": warn, "error": len(failed), "off": 0}})


@pytest.mark.asyncio
async def test_a_precheck_with_errors_or_warnings_reaches_finance_once_per_result(flow):
    buyer, kassier, obmann = await people(flow)
    await order(flow, buyer, state=status.AWAITING_RELEASE)
    # Der Kassier prüft selbst: der Obmann erfährt es, der Kassier nicht.
    await precheck_event(flow, "failed", actor_id=kassier["id"], failed=["address"])
    await notices.send_pending(flow.db)
    # Gleiches Ergebnis noch einmal: keine zweite Meldung.
    await precheck_event(flow, "failed", actor_id=kassier["id"], failed=["address"])
    await notices.send_pending(flow.db)
    await precheck_event(flow, "warning", actor_id=kassier["id"], warn=1)
    await precheck_event(flow, "passed", actor_id=kassier["id"])
    await notices.send_pending(flow.db)

    titles = [row["title"] for row in await notices_of(flow, obmann["id"])]
    assert titles == ["Shop: Vorab-Prüfung mit Fehler", "Shop: Vorab-Prüfung mit Warnung"]
    assert await notices_of(flow, kassier["id"]) == []
    assert await notices_of(flow, buyer["id"]) == []
    no_money_or_address(await notices_of(flow))
    # Prüffälle gehen ohne Mail.
    assert await flow.db.mail_jobs.count_documents({}) == 0


@pytest.mark.asyncio
async def test_a_price_check_that_cannot_run_reaches_finance(flow):
    buyer, kassier, obmann = await people(flow)
    await order(flow, buyer, state=status.PAID)
    await append_event(flow.db, ORDER, "order.price_check_blocked", actor_id="system:shop",
                       data={"reason": "Datei fehlt"})
    await notices.send_pending(flow.db)
    for person in (kassier, obmann):
        rows = await notices_of(flow, person["id"])
        assert [row["title"] for row in rows] == ["Shop: Preis nicht prüfbar"]
        assert rows[0]["url"] == "/admin/shop" and rows[0]["kind"] == notices.KIND_FINANCE
        assert "Datei" not in rows[0]["body"]


async def webhook(flow, kind, **data):
    payload = {"type": kind, "occurred_at": now_utc().isoformat(), "retries": 0, "store_id": 1,
               "data": {"order": {"external_id": EXTERNAL}, **data}}
    body = json.dumps(payload).encode()
    return await webhooks.handle(flow.db, body, FakePrintful.sign(body), WEBHOOK_SECRET_HEX)


@pytest.mark.asyncio
async def test_a_printful_flag_reaches_finance_but_a_failure_is_told_only_once(flow):
    buyer, _kassier, obmann = await people(flow)
    await order(flow, buyer, state=status.CONFIRMED)
    # „Nicht auf Lager“ ändert den Stand nicht - das meldet nur der Prüffall.
    await webhook(flow, "shipment_out_of_stock", shipment={"id": 9001})
    await notices.send_pending(flow.db)
    rows = await notices_of(flow, obmann["id"])
    assert [row["title"] for row in rows] == ["Shop: Prüffall"]
    assert NUMBER in rows[0]["body"] and "nicht auf Lager" in rows[0]["body"]

    # Angehalten setzt den Stand „Fehler“ - das meldet der Statuswechsel, kein zweiter Prüffall.
    assert (await webhook(flow, "order_put_hold"))["result"] == "applied"
    await notices.send_pending(flow.db)
    titles = [row["title"] for row in await notices_of(flow, obmann["id"])]
    assert titles == ["Shop: Prüffall", "Shop: Bestellung angehalten"]
    events = await flow.db.shop_order_events.find({"order_id": ORDER, "kind": "order.attention"}, {"_id": 0}) \
        .sort("at", 1).to_list(10)
    assert [event["data"]["covered"] for event in events] == [False, True]
    no_money_or_address(await notices_of(flow))


class Remote:
    """Printful meldet „versendet“, die Bestellung wartet aber noch auf Zahlung - das passt nicht zusammen."""

    async def get_order(self, order_id):
        costs = Costs(currency="EUR", calculation_status="done", subtotal_cents=None, discount_cents=None,
                      shipping_cents=None, tax_cents=None, vat_cents=None, total_cents=None)
        return FulfillmentOrder(id=order_id, external_id=None, status="fulfilled", shipping="STANDARD", costs=costs,
                                items=())


@pytest.mark.asyncio
async def test_a_flag_from_the_daily_reconcile_is_told_once_not_every_day(flow):
    buyer, _kassier, obmann = await people(flow)
    await order(flow, buyer, state=status.AWAITING_PAYMENT)
    for _day in range(2):
        assert (await webhooks.reconcile(flow.db, Remote()))["skipped"] == 1
        await notices.send_pending(flow.db)
    rows = await notices_of(flow, obmann["id"])
    assert [row["title"] for row in rows] == ["Shop: Prüffall"]
    assert "passt nicht" in rows[0]["body"]


# ---------------------------------------------------------------- Erinnerungstage in den Einstellungen


@pytest.mark.asyncio
async def test_finance_sets_reminder_days_with_checks_and_log(flow):
    _buyer, kassier, _obmann = await people(flow)
    flow.act_as(kassier)
    config = (await flow.get("/api/admin/shop/config")).json()
    assert config["config"]["payment_reminder_days"] == [10, 17]
    assert config["limits"]["payment_reminders"] == 3 and config["limits"]["payment_reminder_day"] == 60
    for wrong in ([0], [61], [5, 5], [1, 2, 3, 4], ["7"], [True]):
        answer = await flow.patch("/api/admin/shop/config", json={"payment_reminder_days": wrong, "reason": "Test"})
        assert answer.status_code in (400, 422), (wrong, answer.text)
    answer = await flow.patch("/api/admin/shop/config", json={"payment_reminder_days": [21, 7], "reason": "Test"})
    assert answer.status_code == 200, answer.text
    assert answer.json()["config"]["payment_reminder_days"] == [7, 21]
    assert answer.json()["changed"] == ["payment_reminder_days"]
    logged = await flow.db.audit_logs.find({"action": "shop.config"}, {"_id": 0}).to_list(10)
    assert logged[-1]["data"]["before"] == {"payment_reminder_days": [10, 17]}
    assert logged[-1]["data"]["after"] == {"payment_reminder_days": [7, 21]}
    # Keine Erinnerung ist erlaubt.
    answer = await flow.patch("/api/admin/shop/config", json={"payment_reminder_days": [], "reason": "Test"})
    assert answer.status_code == 200 and answer.json()["config"]["payment_reminder_days"] == []


@pytest.mark.asyncio
async def test_unusable_reminder_days_in_the_database_fall_back_to_the_default(flow):
    await flow.db.settings.insert_one({"id": "shop", "payment_reminder_days": [0, "x"]})
    assert (await shop_config.load(flow.db))["payment_reminder_days"] == [10, 17]


async def invoice(flow, *, invoiced_on):
    await flow.db.billing_orders.insert_one({
        "id": "beleg-2", "kind": "shop", "registration_id": ORDER, "status": "invoiced", "invoice_status": "validated",
        "payment_state": "open", "due_on": (invoiced_on + timedelta(days=14)).isoformat(),
        "invoiced_at": f"{invoiced_on.isoformat()}T11:00:00+00:00",
        "invoice_notice_due_at": f"{invoiced_on.isoformat()}T11:00:00+00:00",
        "synced_at": now_utc().isoformat(), "invoice_id": 502,
    })


@pytest.mark.asyncio
async def test_a_freely_set_day_applies_to_new_orders_only(flow):
    buyer, kassier, _obmann = await people(flow)
    await shop_config.update(flow.db, {"payment_reminder_days": [3]}, actor=kassier, is_superadmin=False, reason="Test")
    rules = await shop_checkout.payment_rules(flow.db)
    assert rules["reminder_days"] == [3] and rules["overdue_after_days"] == 14

    # Die neue Bestellung friert Tag 3 ein und wird am dritten Tag nach der Rechnung erinnert.
    invoiced_on = TODAY - timedelta(days=3)
    await order(flow, buyer, rules=rules, created_at=f"{invoiced_on.isoformat()}T11:00:00+00:00")
    await invoice(flow, invoiced_on=invoiced_on)
    assert (await notices.send_payment_reminders(flow.db, today=TODAY - timedelta(days=1)))["sent"] == 0
    assert (await notices.send_payment_reminders(flow.db, today=TODAY))["sent"] == 1
    events = await flow.db.shop_order_events.find({"order_id": ORDER, "kind": "order.payment_reminder"}).to_list(10)
    assert [event["data"]["day"] for event in events] == [3]

    # Eine spätere Änderung ändert die eingefrorenen Tage der Bestellung nicht.
    await shop_config.update(flow.db, {"payment_reminder_days": []}, actor=kassier, is_superadmin=False, reason="Test")
    stored = await flow.db.shop_orders.find_one({"id": ORDER}, {"_id": 0, "frozen.payment_rules": 1})
    assert stored["frozen"]["payment_rules"]["reminder_days"] == [3]
    assert (await shop_checkout.payment_rules(flow.db))["reminder_days"] == []
