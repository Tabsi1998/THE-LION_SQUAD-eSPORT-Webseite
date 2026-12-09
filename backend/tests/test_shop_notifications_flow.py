"""Benachrichtigungen zu Shop-Bestellungen (#1722): je Schritt die erwartete Meldung an Käufer und Finanzen, je Ereignis
genau einmal, abschaltbar über das Thema „Shop-Bestellungen“ - außer den Pflicht-Mails (Bestätigung, Storno,
Erinnerung). Zahlungserinnerung nach den eingefrorenen Tagen, gezählt ab dem Rechnungstag laut Dolibarr, nie bei
bezahlt, Prüffall oder veraltetem Abgleich. Erfundene Konten, keine Beträge und keine Anschriften in den Texten."""
import pathlib
import sys
from datetime import date, timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import now_utc  # noqa: E402
from services import shop_notifications as notices  # noqa: E402
from services import shop_order_status as status  # noqa: E402
from services import shop_schema  # noqa: E402
from services.dolibarr_policy import club_today  # noqa: E402
from services.shop_order_events import append_event  # noqa: E402

ORDER = "aaaabbbb-cccc-dddd-eeee-ffff00001111"
NUMBER = "LSW-AAAABBBBCC"
RULES = {"reminder_days": [10, 17], "overdue_after_days": 14, "cancel_procedure": "manual"}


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
    obmann = await flow.add_user(role="club_admin", name="obmann")
    await flow.add_user(role="player", name="unbeteiligt")
    return buyer, kassier, obmann


async def placed_order(flow, buyer, *, state=status.PLACED, rules=None, order_id=ORDER, created_at=None):
    await shop_schema.apply(flow.db)
    now = created_at or now_utc().isoformat()
    await flow.db.shop_orders.insert_one({
        "id": order_id, "user_id": buyer["id"], "status": state, "status_version": 0, "status_changed_at": now,
        "idempotency_key": f"{buyer['id']}:{order_id}", "printful_external_id": f"lsw-{order_id[:8]}",
        "frozen": {"total_cents": 4990, "payment_rules": dict(RULES if rules is None else rules)},
        "created_at": now, "updated_at": now, **({"paid_at": now} if state == status.PAID else {}),
    })
    await append_event(flow.db, order_id, "order.placed", event_key="placed", actor_id=buyer["id"],
                       data={"total_cents": 4990, "item_count": 1})


async def walk(flow, *targets, actor=None, source="system"):
    for target in targets:
        await status.transition(flow.db, ORDER, target, actor_id=actor, source=source,
                                reason="Testgrund" if source == "finance" else None)


async def shop_notices(flow, user_id=None, kind=None):
    query = {"kind": {"$in": [notices.KIND_BUYER, notices.KIND_FINANCE, notices.KIND_REMINDER]}}
    if kind:
        query["kind"] = kind
    if user_id:
        query["user_id"] = user_id
    return await flow.db.notifications.find(query, {"_id": 0}).sort("created_at", 1).to_list(100)


async def shop_mails(flow):
    return await flow.db.mail_jobs.find({"template_key": {"$in": [notices.MAIL_REQUIRED, notices.MAIL_OPTIONAL]}},
                                        {"_id": 0}).to_list(100)


def no_money_or_address(rows):
    for row in rows:
        text = f"{row.get('title')} {row.get('body')}"
        assert "€" not in text and "49,90" not in text and "4990" not in text, text


# ---------------------------------------------------------------- Käufer


@pytest.mark.asyncio
async def test_placed_order_tells_the_buyer_once_with_a_required_mail(flow):
    buyer, _kassier, _obmann = await people(flow)
    await placed_order(flow, buyer)

    counts = await notices.send_pending(flow.db)
    assert counts["buyer"] == 1
    rows = await shop_notices(flow, buyer["id"])
    assert [row["title"] for row in rows] == ["Bestellung eingegangen"]
    assert NUMBER in rows[0]["body"] and rows[0]["url"] == f"/shop/bestellung/{ORDER}"
    assert rows[0]["meta"]["category"] == "shop_orders"
    no_money_or_address(rows)
    mails = await shop_mails(flow)
    assert [mail["template_key"] for mail in mails] == ["shop_order_notice"]
    assert NUMBER in mails[0]["subject"] and "€" not in mails[0]["html"]

    # Ein zweiter Lauf schickt nichts doppelt.
    assert (await notices.send_pending(flow.db))["buyer"] == 0
    assert len(await shop_notices(flow, buyer["id"])) == 1 and len(await shop_mails(flow)) == 1


@pytest.mark.asyncio
async def test_every_step_of_a_test_order_reaches_the_right_people(flow):
    buyer, kassier, obmann = await people(flow)
    await placed_order(flow, buyer)
    await walk(flow, status.AWAITING_PAYMENT, status.PAID, status.AWAITING_RELEASE)
    await walk(flow, status.PRINTFUL_DRAFT, actor=kassier["id"], source="finance")
    await walk(flow, status.CONFIRMED, status.IN_PRODUCTION, status.SHIPPED, status.DELIVERED)
    await notices.send_pending(flow.db)

    titles = [row["title"] for row in await shop_notices(flow, buyer["id"])]
    assert titles == ["Bestellung eingegangen", "Zahlung eingegangen", "Deine Bestellung ist unterwegs",
                      "Bestellung zugestellt"]
    for person in (kassier, obmann):
        rows = await shop_notices(flow, person["id"])
        assert [row["title"] for row in rows] == ["Shop: Bestellung wartet auf Freigabe"]
        assert rows[0]["url"] == "/admin/shop" and rows[0]["kind"] == "shop_finance"
    unbeteiligt = await flow.db.users.find_one({"username": "unbeteiligt"}, {"_id": 0, "id": 1})
    assert await shop_notices(flow, unbeteiligt["id"]) == []
    no_money_or_address(await shop_notices(flow))
    mails = sorted(mail["template_key"] for mail in await shop_mails(flow))
    # Bestätigung als Pflicht, bezahlt und versendet abbestellbar, zugestellt ohne Mail.
    assert mails == ["shop_order_notice", "shop_order_update", "shop_order_update"]


@pytest.mark.asyncio
async def test_cancel_is_a_required_mail_and_finance_hears_about_errors_and_price_changes(flow):
    buyer, kassier, obmann = await people(flow)
    await placed_order(flow, buyer, state=status.PAID)
    await walk(flow, status.PRICE_CHANGED, status.AWAITING_RELEASE, status.FAILED)
    # Wer selbst storniert, bekommt keine Meldung an Finanzen - der Käufer erfährt es.
    await walk(flow, status.CANCELLED, actor=kassier["id"], source="finance")
    await notices.send_pending(flow.db)

    assert [row["title"] for row in await shop_notices(flow, obmann["id"])] == [
        "Shop: Preis geändert", "Shop: Bestellung wartet auf Freigabe", "Shop: Bestellung angehalten"]
    buyer_rows = await shop_notices(flow, buyer["id"])
    assert [row["title"] for row in buyer_rows] == ["Bestellung eingegangen", "Bestellung storniert"]
    assert sorted(mail["template_key"] for mail in await shop_mails(flow)) == ["shop_order_notice", "shop_order_notice"]


@pytest.mark.asyncio
async def test_the_actor_of_a_finance_step_is_not_told_about_it(flow):
    buyer, kassier, obmann = await people(flow)
    await placed_order(flow, buyer, state=status.PAID)
    await walk(flow, status.AWAITING_RELEASE, actor=kassier["id"], source="finance")
    await notices.send_pending(flow.db)
    assert await shop_notices(flow, kassier["id"]) == []
    assert len(await shop_notices(flow, obmann["id"])) == 1


@pytest.mark.asyncio
async def test_the_topic_can_be_switched_off_but_required_mails_still_come(flow):
    buyer, _kassier, _obmann = await people(flow)
    off = {f"{channel}:shop_orders": False for channel in ("in_app", "push", "browser", "email")}
    await flow.db.users.update_one({"id": buyer["id"]}, {"$set": {"notification_preferences": off}})
    await placed_order(flow, buyer)
    await walk(flow, status.AWAITING_PAYMENT, status.PAID)
    await notices.send_pending(flow.db)

    assert await shop_notices(flow, buyer["id"]) == []
    # Die Bestätigung ist Pflicht, „Zahlung eingegangen“ ist abbestellt.
    assert [mail["template_key"] for mail in await shop_mails(flow)] == ["shop_order_notice"]


@pytest.mark.asyncio
async def test_events_from_before_the_update_stay_silent(flow):
    buyer, _kassier, _obmann = await people(flow)
    await placed_order(flow, buyer)
    old = (now_utc() - timedelta(hours=notices.WINDOW_HOURS + 2)).isoformat()
    await flow.db.shop_order_events.update_many({"order_id": ORDER}, {"$set": {"at": old}})
    assert (await notices.send_pending(flow.db))["buyer"] == 0
    assert await shop_notices(flow) == [] and await shop_mails(flow) == []


@pytest.mark.asyncio
async def test_finance_hears_about_a_repeated_error_and_price_change(flow):
    """QA #2837: Ein zweiter „Fehler“ nach erneuter Freigabe und ein zweites „Preis geändert“ melden sich wieder."""
    buyer, _kassier, obmann = await people(flow)
    await placed_order(flow, buyer, state=status.PAID)
    await walk(flow, status.AWAITING_RELEASE, status.FAILED)
    await notices.send_pending(flow.db)
    await walk(flow, status.AWAITING_RELEASE, status.PRINTFUL_DRAFT, status.FAILED)
    await notices.send_pending(flow.db)
    await walk(flow, status.AWAITING_RELEASE, status.PRICE_CHANGED, status.AWAITING_RELEASE, status.PRICE_CHANGED)
    counts = await notices.send_pending(flow.db)
    assert counts["finance"] > 0
    titles = [row["title"] for row in await shop_notices(flow, obmann["id"])]
    assert titles.count("Shop: Bestellung angehalten") == 2
    assert titles.count("Shop: Preis geändert") == 2
    assert titles.count("Shop: Bestellung wartet auf Freigabe") == 4
    # Je Ereignis trotzdem nur einmal.
    assert (await notices.send_pending(flow.db))["finance"] == 0


@pytest.mark.asyncio
async def test_finance_recipients_come_from_role_and_grant(flow):
    buyer, kassier, obmann = await people(flow)
    gesperrt = await flow.add_user(role="player", name="gesperrt")
    await flow.db.users.update_one({"id": gesperrt["id"]}, {"$set": {"areas": ["finance"], "is_banned": True}})
    redaktion = await flow.add_user(role="player", name="redaktion")
    await flow.db.users.update_one({"id": redaktion["id"]}, {"$set": {"areas": ["content"]}})
    ids = await notices.finance_user_ids(flow.db)
    assert kassier["id"] in ids and obmann["id"] in ids
    assert not {buyer["id"], gesperrt["id"], redaktion["id"]} & ids


# ---------------------------------------------------------------- Zahlungserinnerung


TODAY = date.fromisoformat(club_today())


def noon(day: date) -> str:
    return f"{day.isoformat()}T11:00:00+00:00"


async def invoice(flow, *, due_in_days: int, payment_state="open", synced_hours_ago=0, invoice_status="validated",
                  invoiced_on: date | None = None):
    invoiced_on = invoiced_on or TODAY + timedelta(days=due_in_days - 14)
    await flow.db.billing_orders.insert_one({
        "invoiced_at": noon(invoiced_on), "invoice_notice_due_at": noon(invoiced_on),
        "id": "beleg-1", "kind": "shop", "registration_id": ORDER, "status": "invoiced", "invoice_status": invoice_status,
        "payment_state": payment_state, "due_on": (TODAY + timedelta(days=due_in_days)).isoformat(),
        "synced_at": (now_utc() - timedelta(hours=synced_hours_ago)).isoformat(), "invoice_id": 501,
    })


async def awaiting(flow, *, rules=None, ordered_on: date | None = None, **invoice_args):
    """Standard: Bestellung und Beleg am Rechnungstag (Zahlungsziel minus 14 Tage)."""
    buyer, _kassier, _obmann = await people(flow)
    ordered_on = ordered_on or invoice_args.get("invoiced_on") or TODAY + timedelta(days=invoice_args["due_in_days"] - 14)
    await placed_order(flow, buyer, state=status.AWAITING_PAYMENT, rules=rules, created_at=noon(ordered_on))
    await invoice(flow, **invoice_args)
    return buyer


async def reminders(flow):
    return await shop_notices(flow, kind=notices.KIND_REMINDER)


async def reminder_mails(flow):
    return [mail for mail in await shop_mails(flow) if "Erinnerung" in mail["subject"]]


@pytest.mark.asyncio
async def test_reminder_after_ten_days_comes_once_before_the_due_date(flow):
    # Zahlungsziel 14 Tage: am Tag 10 ist die Rechnung noch 4 Tage offen.
    buyer = await awaiting(flow, due_in_days=4)
    assert (await notices.send_payment_reminders(flow.db, today=TODAY))["sent"] == 1
    rows = await reminders(flow)
    assert len(rows) == 1 and rows[0]["user_id"] == buyer["id"] and rows[0]["title"] == "Erinnerung: Zahlung offen"
    assert NUMBER in rows[0]["body"] and "fällig" in rows[0]["body"] and "war" not in rows[0]["body"]
    no_money_or_address(rows)
    assert len(await reminder_mails(flow)) == 1
    # Erneuter Lauf am selben oder nächsten Tag: nichts Neues.
    await notices.send_payment_reminders(flow.db, today=TODAY)
    await notices.send_payment_reminders(flow.db, today=TODAY + timedelta(days=1))
    assert len(await reminders(flow)) == 1
    events = await flow.db.shop_order_events.find({"order_id": ORDER, "kind": "order.payment_reminder"}).to_list(10)
    assert [event["data"]["day"] for event in events] == [10]


@pytest.mark.asyncio
async def test_second_reminder_after_seventeen_days_names_the_passed_due_date(flow):
    await awaiting(flow, due_in_days=4)
    await notices.send_payment_reminders(flow.db, today=TODAY)
    await notices.send_payment_reminders(flow.db, today=TODAY + timedelta(days=6))
    assert len(await reminders(flow)) == 1
    await notices.send_payment_reminders(flow.db, today=TODAY + timedelta(days=7))
    rows = await reminders(flow)
    assert len(rows) == 2 and "war am" in rows[1]["body"]
    assert len(await reminder_mails(flow)) == 2


@pytest.mark.asyncio
async def test_no_reminder_before_the_day(flow):
    await awaiting(flow, due_in_days=5)  # Tag 9
    assert (await notices.send_payment_reminders(flow.db, today=TODAY))["sent"] == 0
    assert await reminders(flow) == []


@pytest.mark.asyncio
async def test_a_missed_stage_sends_only_the_latest(flow):
    await awaiting(flow, due_in_days=-5)  # Tag 19: 10 und 17 sind erreicht
    await notices.send_payment_reminders(flow.db, today=TODAY)
    await notices.send_payment_reminders(flow.db, today=TODAY + timedelta(days=1))
    events = await flow.db.shop_order_events.find({"order_id": ORDER, "kind": "order.payment_reminder"}).to_list(10)
    assert [event["data"]["day"] for event in events] == [17]


@pytest.mark.asyncio
@pytest.mark.parametrize("payment_state", ["paid", "paid_reduced", "credited", "abandoned", "overpaid"])
async def test_no_reminder_when_the_invoice_is_settled(flow, payment_state):
    await awaiting(flow, due_in_days=4, payment_state=payment_state)
    assert (await notices.send_payment_reminders(flow.db, today=TODAY))["sent"] == 0


@pytest.mark.asyncio
async def test_paid_one_day_before_the_reminder_gets_none(flow):
    await awaiting(flow, due_in_days=5)
    await notices.send_payment_reminders(flow.db, today=TODAY)
    await flow.db.billing_orders.update_one({"id": "beleg-1"}, {"$set": {"payment_state": "paid"}})
    await walk(flow, status.PAID)
    await notices.send_payment_reminders(flow.db, today=TODAY + timedelta(days=1))
    assert await reminders(flow) == []


@pytest.mark.asyncio
async def test_late_payment_after_the_first_reminder_stops_the_second(flow):
    await awaiting(flow, due_in_days=4)
    await notices.send_payment_reminders(flow.db, today=TODAY)
    await flow.db.billing_orders.update_one({"id": "beleg-1"}, {"$set": {"payment_state": "paid"}})
    await walk(flow, status.PAID)
    await notices.send_payment_reminders(flow.db, today=TODAY + timedelta(days=7))
    assert len(await reminders(flow)) == 1


@pytest.mark.asyncio
async def test_partial_payment_reminds_of_the_rest_without_an_amount(flow):
    await awaiting(flow, due_in_days=4, payment_state="partial")
    await notices.send_payment_reminders(flow.db, today=TODAY)
    rows = await reminders(flow)
    assert len(rows) == 1 and "Rest" in rows[0]["body"]
    no_money_or_address(rows)


@pytest.mark.asyncio
async def test_no_reminder_when_dolibarr_was_not_read_lately(flow):
    await awaiting(flow, due_in_days=4, synced_hours_ago=notices.SYNC_MAX_AGE_HOURS + 1)
    counts = await notices.send_payment_reminders(flow.db, today=TODAY)
    assert counts["sent"] == 0 and counts["skipped"] == 1


@pytest.mark.asyncio
async def test_no_reminder_with_an_open_review_case(flow):
    await awaiting(flow, due_in_days=4)
    await flow.db.billing_cases.insert_one({"id": "fall-1", "order_id": "beleg-1", "kind": "amount_mismatch", "status": "open"})
    assert (await notices.send_payment_reminders(flow.db, today=TODAY))["sent"] == 0


@pytest.mark.asyncio
async def test_no_reminder_for_a_draft_invoice(flow):
    await awaiting(flow, due_in_days=4, invoice_status="draft", payment_state="draft")
    assert (await notices.send_payment_reminders(flow.db, today=TODAY))["sent"] == 0


@pytest.mark.asyncio
async def test_a_short_due_date_in_dolibarr_never_reminds_before_invoice_day_plus_stage(flow):
    """QA #2837: Von Hand freigegeben, Ziel = Rechnungstag. Nicht am selben Tag erinnern, sondern ab Freigabe + 10."""
    await awaiting(flow, due_in_days=0, invoiced_on=TODAY)
    assert (await notices.send_payment_reminders(flow.db, today=TODAY))["sent"] == 0
    assert (await notices.send_payment_reminders(flow.db, today=TODAY + timedelta(days=9)))["sent"] == 0
    assert (await notices.send_payment_reminders(flow.db, today=TODAY + timedelta(days=10)))["sent"] == 1
    rows = await reminders(flow)
    assert "war am" in rows[0]["body"]
    events = await flow.db.shop_order_events.find({"order_id": ORDER, "kind": "order.payment_reminder"}).to_list(10)
    assert [event["data"]["day"] for event in events] == [10]


@pytest.mark.asyncio
async def test_the_order_day_counts_when_the_invoice_is_older_on_paper(flow):
    # Zahlungsziel ergäbe Tag 12, bestellt wurde aber erst vor 5 Tagen.
    await awaiting(flow, due_in_days=2, ordered_on=TODAY - timedelta(days=5), invoiced_on=TODAY - timedelta(days=12))
    assert (await notices.send_payment_reminders(flow.db, today=TODAY))["sent"] == 0
    assert (await notices.send_payment_reminders(flow.db, today=TODAY + timedelta(days=5)))["sent"] == 1


@pytest.mark.asyncio
async def test_reminders_switched_off_or_on_another_day(flow):
    await awaiting(flow, due_in_days=4, rules={**RULES, "reminder_days": []})
    assert (await notices.send_payment_reminders(flow.db, today=TODAY))["sent"] == 0


@pytest.mark.asyncio
async def test_reminder_day_comes_from_the_order_not_from_the_code(flow):
    await awaiting(flow, due_in_days=11, rules={**RULES, "reminder_days": [3]})  # Tag 3
    assert (await notices.send_payment_reminders(flow.db, today=TODAY))["sent"] == 1


@pytest.mark.asyncio
async def test_the_reminder_mail_is_required(flow):
    buyer = await awaiting(flow, due_in_days=4)
    off = {f"{channel}:shop_orders": False for channel in ("in_app", "push", "browser", "email")}
    await flow.db.users.update_one({"id": buyer["id"]}, {"$set": {"notification_preferences": {**off, "email": False}}})
    await notices.send_payment_reminders(flow.db, today=TODAY)
    assert await reminders(flow) == []
    assert len(await reminder_mails(flow)) == 1


@pytest.mark.asyncio
async def test_the_jobs_are_scheduled():
    import inspect

    from services import scheduler
    source = inspect.getsource(scheduler.start_scheduler)
    assert '"shop_notices"' in source and '"shop_payment_reminders"' in source
