"""Vereins-T-Shirt beim Erstbeitritt (#2963): ist die erste Beitragsrechnung bezahlt, entsteht genau eine Shop-Bestellung -
ohne Shop-Rechnung, auch bei zwei Läufen gleichzeitig, wiederholtem Abgleich oder Neustart mitten im Bestellen.
Erfundene Konten, Anschriften und Rechnungen."""
import asyncio
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dolibarr_fake import API_KEY, BASE_URL, FakeDolibarr, invoice, member  # noqa: E402
from flow_harness import make_flow  # noqa: E402
from shop_testdata import publish_unchecked  # noqa: E402

import database  # noqa: E402
from models import now_utc  # noqa: E402
from services import billing_repair, club_shirts, dolibarr_client, shop_billing, shop_orders  # noqa: E402
from services.secret_store import encrypt_secret  # noqa: E402

BY = {"actor_id": "finanzen-test", "reason": "Testdaten"}
MEMBER_ID = 501
ONEOFF = {"label": "Vereins-T-Shirt (einmalig)", "amount": 25.0, "prorated": False}
PERSON = {"firstname": "Testperson", "lastname": "Eins", "email": "eins@example.test", "address": "Probegasse 1",
          "zip": "1010", "town": "Wien", "country_code": "AT"}
APPLIED = "2026-12-01T09:00:00+00:00"
BASE = "/api/admin/shop/club-shirts"


@pytest_asyncio.fixture
async def flow():
    from services import shop_schema

    instance, shutdown = make_flow()
    try:
        await shop_schema.apply(instance.db)
        for collection, keys, name, options in database.AUDIT_UNIQUE_INDEXES:
            if collection == "club_shirts":
                await database.unique_index(instance.db.club_shirts, keys, name, **options)
        yield instance
    finally:
        await shutdown()


@pytest.fixture
def fake(monkeypatch):
    instance = FakeDolibarr()
    monkeypatch.setattr(dolibarr_client, "_transport", instance.transport())
    monkeypatch.setattr(dolibarr_client, "RETRY_PAUSES", (0, 0))
    return instance


async def setup(flow, *, enabled=True, sizes=("M", "L")) -> dict:
    from services import shop_catalog

    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {
        "id": "dolibarr", "mode": "live", "environment": "production", "base_url": BASE_URL,
        "api_key": encrypt_secret(API_KEY), "instance": "verein", "entity": 1, "write_enabled": True}}, upsert=True)
    product = await shop_catalog.create_product(flow.db, {"slug": "vereinsshirt", "title": "Vereinsshirt",
                                                          "base_price_cents": 1800}, **BY)
    variants = {}
    for size in sizes:
        variants[size] = await shop_catalog.create_variant(flow.db, product["id"], {"sku": f"shirt-{size}", "label": size,
                                                                                    "size": size}, **BY)
    await publish_unchecked(flow.db, product["id"], visibility="internal")
    await flow.db.settings.update_one({"id": club_shirts.SETTINGS_ID},
                                      {"$set": {"id": club_shirts.SETTINGS_ID, "enabled": enabled,
                                                "product_id": product["id"]}}, upsert=True)
    return {"product": product, "variants": variants}


async def applicant(flow, *, size="M", linked=True, name="neu", member_id=MEMBER_ID, applied=APPLIED) -> dict:
    user = await flow.add_user(role="player", name=name)
    application = {"id": f"antrag-{name}", "user_id": user["id"], "source": "dolibarr", "status": "approved",
                   "person": dict(PERSON), "created_at": applied}
    await flow.db.membership_applications.insert_one(dict(application))
    if linked:
        await flow.db.dolibarr_links.insert_one({"user_id": user["id"], "instance": "verein:1", "member_id": member_id,
                                                 "member_key": f"verein:1:{member_id}", "status": "verified"})
    row = await club_shirts.note_application(flow.db, application, size=size, oneoff=ONEOFF)
    return {"user": user, "application": application, "shirt": row}


def first_invoice(fake, *, status="paid", date="2026-12-02", member_id=MEMBER_ID, invoice_id=9001, **extra):
    if member_id not in fake.members:
        fake.add(member(member_id, member_since="2026-12-01"))
    return fake.add_invoice(member_id, invoice(invoice_id, ref=f"FA-{invoice_id}", status=status, date=date, total=100,
                                               **extra))


async def orders_of(flow, user_id):
    return await flow.db.shop_orders.find({"user_id": user_id}, {"_id": 0}).to_list(10)


async def shirt(flow, user_id):
    return await flow.db.club_shirts.find_one({"user_id": user_id}, {"_id": 0})


async def hours_later(flow, hours=club_shirts.ORDERED_RECHECK_HOURS + 1):
    """Der letzte Abgleich liegt ``hours`` zurück - bestellte Einträge prüft der Job erst danach wieder."""
    from datetime import timedelta

    stamp = (now_utc() - timedelta(hours=hours)).isoformat()
    await flow.db.club_shirts.update_many({}, {"$set": {"checked_at": stamp}})


@pytest.mark.asyncio
async def test_paid_first_fee_invoice_orders_exactly_one_shirt_without_shop_invoice(flow, fake):
    await setup(flow)
    who = await applicant(flow)
    first_invoice(fake, status="open", remaining=100)
    counts = await club_shirts.sweep(flow.db)
    assert counts.get("open") == 1
    assert await orders_of(flow, who["user"]["id"]) == [], "offen: noch keine Bestellung"

    fake.invoices[MEMBER_ID][0].update(status="paid", remaining=0)
    counts = await club_shirts.sweep(flow.db)
    assert counts.get("ordered") == 1
    orders = await orders_of(flow, who["user"]["id"])
    assert len(orders) == 1
    order = orders[0]
    assert order["status"] == "paid" and order["paid_at"]
    assert order["order_source"] == "club"
    assert order["covered_by"] == {"kind": "membership_fee", "invoice_ref": "FA-9001", "invoice_id": 9001,
                                   "club_shirt_id": who["shirt"]["id"]}
    assert order["shipping_address"]["recipient"] == "Testperson Eins"
    row = await shirt(flow, who["user"]["id"])
    assert row["status"] == "ordered" and row["order_id"] == order["id"] and row["invoice"]["ref"] == "FA-9001"

    # Keine Doppelverrechnung: der Rechnungs-Job legt für die Vereinsbestellung keinen Beleg an.
    await billing_repair.repair_missing_orders(flow.db)
    assert await flow.db.billing_orders.count_documents({"registration_id": order["id"]}) == 0
    billed = await shop_billing.ensure_order(flow.db, order)
    assert billed is None


@pytest.mark.asyncio
async def test_regression_no_double_order_on_repeat_retry_or_parallel_runs(flow, fake):
    """Pflicht-Regressionstest (#2963): wiederholter Abgleich, Webhook-Retry und zwei Läufe zugleich - eine Bestellung."""
    await setup(flow)
    who = await applicant(flow)
    first_invoice(fake)
    await asyncio.gather(club_shirts.sweep(flow.db), club_shirts.sweep(flow.db), club_shirts.sweep(flow.db))
    for _ in range(3):
        await club_shirts.sweep(flow.db)
    row = await shirt(flow, who["user"]["id"])
    # Finanzen klicken danach noch „Jetzt bestellen“, das Mitglied ändert die Größe - beides nach der Bestellung zwecklos.
    finance = await flow.add_user(role="player", name="kassier")
    with pytest.raises(club_shirts.ClubShirtError):
        await club_shirts.act(flow.db, row["id"], "order", actor=finance, reason="nochmal")
    with pytest.raises(club_shirts.ClubShirtError):
        await club_shirts.set_size(flow.db, who["user"]["id"], "L", actor_id=who["user"]["id"])
    assert len(await orders_of(flow, who["user"]["id"])) == 1
    assert await flow.db.shop_order_items.count_documents({}) == 1


@pytest.mark.asyncio
async def test_regression_restart_between_order_and_note_reuses_the_same_order(flow, fake, monkeypatch):
    """Abbruch nach dem Anlegen, vor dem Vermerk: der nächste Lauf findet dieselbe Bestellung (fester Schlüssel)."""
    await setup(flow)
    who = await applicant(flow)
    first_invoice(fake)
    original = club_shirts._order_for

    async def crash_after_order(db, row, **kwargs):
        await original(db, row, **kwargs)
        raise RuntimeError("Neustart mitten im Lauf")

    monkeypatch.setattr(club_shirts, "_order_for", crash_after_order)
    await club_shirts.sweep(flow.db)
    assert len(await orders_of(flow, who["user"]["id"])) == 1
    assert (await shirt(flow, who["user"]["id"]))["status"] == "waiting_payment"
    monkeypatch.setattr(club_shirts, "_order_for", original)
    # Der Anspruch des abgebrochenen Laufs ist abgelaufen.
    await flow.db.club_shirts.update_one({"user_id": who["user"]["id"]}, {"$set": {"claim.at": "2000-01-01T00:00:00+00:00"}})
    await club_shirts.sweep(flow.db)
    orders = await orders_of(flow, who["user"]["id"])
    assert len(orders) == 1
    assert (await shirt(flow, who["user"]["id"]))["order_id"] == orders[0]["id"]


@pytest.mark.asyncio
async def test_one_member_one_shirt_even_with_a_second_account(flow, fake):
    await setup(flow)
    first = await applicant(flow, name="erstes")
    first_invoice(fake)
    await club_shirts.sweep(flow.db)
    # Ein zweites Konto wird später an dasselbe Mitglied gebunden (alte Bindung aufgehoben).
    await flow.db.dolibarr_links.update_one({"user_id": first["user"]["id"]}, {"$set": {"status": "released"},
                                                                              "$unset": {"member_key": ""}})
    second = await applicant(flow, name="zweites")
    result = await club_shirts.sweep(flow.db)
    assert result.get("duplicate_member") == 1
    assert (await shirt(flow, second["user"]["id"]))["status"] == "stopped"
    assert await flow.db.shop_orders.count_documents({}) == 1


@pytest.mark.asyncio
async def test_rejoining_member_with_an_older_fee_invoice_gets_no_shirt(flow, fake):
    await setup(flow)
    who = await applicant(flow)
    first_invoice(fake, invoice_id=1000, date="2024-02-01")
    first_invoice(fake, invoice_id=9001, date="2026-12-02")
    counts = await club_shirts.sweep(flow.db)
    assert counts.get("not_first") == 1
    assert (await shirt(flow, who["user"]["id"]))["status"] == "stopped"
    assert await orders_of(flow, who["user"]["id"]) == []


@pytest.mark.asyncio
async def test_missing_size_waits_and_orders_once_the_member_names_it(flow, fake):
    await setup(flow)
    who = await applicant(flow, size=None)
    first_invoice(fake)
    counts = await club_shirts.sweep(flow.db)
    assert counts.get("waiting_size") == 1
    assert await orders_of(flow, who["user"]["id"]) == []
    flow.act_as(who["user"])
    view = (await flow.get("/api/membership/club-shirt")).json()["club_shirt"]
    assert view["status"] == "waiting_size" and view["sizes"] == ["M", "L"] and view["can_set_size"]
    wrong = await flow.put("/api/membership/club-shirt/size", json={"size": "XXL"})
    assert wrong.status_code == 400
    answer = await flow.put("/api/membership/club-shirt/size", json={"size": "l"})
    assert answer.status_code == 200, answer.text
    assert answer.json()["club_shirt"]["status"] == "ordered"
    orders = await orders_of(flow, who["user"]["id"])
    assert len(orders) == 1
    item = await flow.db.shop_order_items.find_one({"order_id": orders[0]["id"]})
    assert item["sku"] == "shirt-L"


@pytest.mark.asyncio
async def test_paid_while_switched_off_is_not_ordered_retroactively(flow, fake):
    await setup(flow)
    who = await applicant(flow)
    await flow.db.settings.update_one({"id": club_shirts.SETTINGS_ID}, {"$set": {"enabled": False}})
    first_invoice(fake)
    counts = await club_shirts.sweep(flow.db)
    assert counts.get("paid_while_off") == 1
    await flow.db.settings.update_one({"id": club_shirts.SETTINGS_ID}, {"$set": {"enabled": True}})
    await club_shirts.sweep(flow.db)
    row = await shirt(flow, who["user"]["id"])
    assert row["status"] == "waiting_payment" and row["attention"] == "switch_off"
    assert await orders_of(flow, who["user"]["id"]) == []
    finance = await flow.add_user(role="player", name="kassier")
    await flow.db.users.update_one({"id": finance["id"]}, {"$set": {"areas": ["finance"]}})
    flow.act_as({**finance, "areas": ["finance"]})
    answer = await flow.post(f"{BASE}/{row['id']}/action", json={"action": "order", "reason": "nachträglich bestellt"})
    assert answer.status_code == 200, answer.text
    assert answer.json()["shirt"]["status"] == "ordered"
    assert len(await orders_of(flow, who["user"]["id"])) == 1


@pytest.mark.asyncio
async def test_refund_before_order_stops_and_after_order_cancels_before_printful(flow, fake):
    await setup(flow)
    early = await applicant(flow, name="frueh", member_id=601)
    first_invoice(fake, member_id=601, invoice_id=6001, status="abandoned")
    late = await applicant(flow, name="spaet", member_id=602)
    first_invoice(fake, member_id=602, invoice_id=6002)
    await club_shirts.sweep(flow.db)
    assert (await shirt(flow, early["user"]["id"]))["status"] == "stopped"
    assert await orders_of(flow, early["user"]["id"]) == []
    assert (await shirt(flow, late["user"]["id"]))["status"] == "ordered"

    fake.add_invoice(602, invoice(6003, kind="credit_note", status="paid", date="2026-12-05", total=-100))
    await hours_later(flow)
    counts = await club_shirts.sweep(flow.db)
    assert counts.get("refund_cancelled") == 1
    order = (await orders_of(flow, late["user"]["id"]))[0]
    assert order["status"] == "cancelled"
    assert (await shirt(flow, late["user"]["id"]))["status"] == "stopped"


@pytest.mark.asyncio
async def test_leaving_after_payment_only_notes_it(flow, fake):
    await setup(flow)
    who = await applicant(flow)
    first_invoice(fake)
    await club_shirts.sweep(flow.db)
    await flow.db.memberships.insert_one({"user_id": who["user"]["id"], "member_status": "former"})
    await hours_later(flow)
    await club_shirts.sweep(flow.db)
    row = await shirt(flow, who["user"]["id"])
    assert row["status"] == "ordered" and row["attention"] == "left"
    assert (await orders_of(flow, who["user"]["id"]))[0]["status"] == "paid"


@pytest.mark.asyncio
async def test_switch_is_off_by_default_and_finance_only(flow, fake):
    assert (await club_shirts.load_config(flow.db))["enabled"] is False
    shop = await setup(flow, enabled=False)
    await flow.db.settings.update_one({"id": club_shirts.SETTINGS_ID}, {"$unset": {"enabled": ""}})
    player = await flow.add_user(role="player", name="spieler")
    flow.act_as(player)
    assert (await flow.get(BASE)).status_code == 403
    refused = await flow.patch(f"{BASE}/config", json={"enabled": True, "reason": "los"})
    assert refused.status_code == 403
    finance = await flow.add_user(role="player", name="kassier")
    await flow.db.users.update_one({"id": finance["id"]}, {"$set": {"areas": ["finance"]}})
    flow.act_as({**finance, "areas": ["finance"]})
    no_reason = await flow.patch(f"{BASE}/config", json={"enabled": True})
    assert no_reason.status_code == 400, "Einschalten nur mit Grund"
    answer = await flow.patch(f"{BASE}/config", json={"enabled": True, "reason": "Printful-Konto steht",
                                                      "product_id": shop["product"]["id"]})
    assert answer.status_code == 200, answer.text
    assert answer.json()["config"]["enabled"] is True
    listing = (await flow.get(BASE)).json()
    assert listing["sizes"] == ["M", "L"] and listing["shirts"] == []


@pytest.mark.asyncio
async def test_without_oneoff_or_switch_nothing_is_noted(flow, fake):
    await setup(flow, enabled=False)
    user = await flow.add_user(role="player", name="ohne")
    application = {"id": "antrag-ohne", "user_id": user["id"], "person": dict(PERSON), "created_at": now_utc().isoformat()}
    noted = await club_shirts.note_application(flow.db, application, size="M", oneoff=ONEOFF)
    assert noted is None
    await flow.db.settings.update_one({"id": club_shirts.SETTINGS_ID}, {"$set": {"enabled": True}})
    noted = await club_shirts.note_application(flow.db, application, size="M", oneoff=None)
    assert noted is None
    assert await flow.db.club_shirts.count_documents({}) == 0


@pytest.mark.asyncio
async def test_club_order_needs_its_cover_and_buyer_orders_stay_unchanged(flow):
    shop = await setup(flow)
    common = {"user_id": "konto-1", "buyer_kind": "member", "shipping_estimate_cents": 0, "actor_id": "test",
              "lines": [{"variant_id": shop["variants"]["M"]["id"], "quantity": 1}], "internal": True,
              "billing_address": {"name": "A B", "street": "Probegasse 1", "zip": "1010", "city": "Wien", "country": "AT",
                                  "source": "account"},
              "shipping_address": {"recipient": "A B", "street": "Probegasse 1", "zip": "1010", "city": "Wien",
                                   "country": "AT", "source": "account"}}
    with pytest.raises(shop_orders.ShopError):
        await shop_orders.place_order(flow.db, idempotency_key="club-test-1", order_source="club", **common)
    with pytest.raises(shop_orders.ShopError):
        await shop_orders.place_order(flow.db, idempotency_key="club-test-2", order_source="prize",
                                      covered_by={"kind": "x"}, **common)
    plain, _ = await shop_orders.place_order(flow.db, idempotency_key="buyer-test-1", **common)
    assert "order_source" not in plain and "covered_by" not in plain


@pytest.mark.asyncio
async def test_application_asks_for_the_size_and_notes_the_shirt(flow, fake, monkeypatch):
    from services import dolibarr_applications

    await setup(flow)
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {"applications_enabled": True,
                                                                     "type_map": {"2": "ordinary", "3": "youth"}}})
    original = dolibarr_applications.form_bundle

    async def with_oneoff(client):
        bundle = await original(client)
        for fee in bundle["fees"]:
            fee["oneoff"] = dict(ONEOFF) if fee["id"] == 2 else None
        return bundle

    monkeypatch.setattr(dolibarr_applications, "form_bundle", with_oneoff)
    user = await flow.add_user(role="player", name="amelie")
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"email": "amelie@example.test", "email_verified": True}})
    flow.act_as(user)
    form = (await flow.get("/api/membership/apply/form")).json()
    assert form["club_shirt"] == {"sizes": ["M", "L"]}
    body = {"accept_statutes": True, "accept_privacy": True, "type_id": 2, "firstname": "Amelie", "lastname": "Beispiel",
            "address": "Hauptplatz 1", "zip": "6020", "town": "Innsbruck", "birth": "2001-04-30",
            "consents": [{"code": "fotos", "version": 2}]}
    wrong = await flow.post("/api/membership/apply", json={**body, "shirt_size": "XXL"})
    assert wrong.status_code == 422
    sent = await flow.post("/api/membership/apply", json={**body, "shirt_size": "m"})
    assert sent.status_code == 200, sent.text
    application = await flow.db.membership_applications.find_one({"user_id": user["id"]})
    assert application["club_shirt"] == {"size": "M", "oneoff": ONEOFF}
    row = await shirt(flow, user["id"])
    assert row["status"] == "waiting_payment" and row["size"] == "M" and row["application_id"] == application["id"]
    assert (await flow.get("/api/membership/club-shirt")).json()["club_shirt"]["status"] == "waiting_payment"


@pytest.mark.asyncio
async def test_regression_queue_never_starves_behind_members_who_do_not_pay(flow, fake):
    """QA TAB-610: mehr als ``BATCH`` Anträge ohne Zahlung dürfen ein zahlendes Mitglied nicht ewig warten lassen."""
    await setup(flow)
    waiting = club_shirts.BATCH + 5
    for number in range(waiting):
        await applicant(flow, name=f"wartet{number}", member_id=700 + number)
        first_invoice(fake, member_id=700 + number, invoice_id=7000 + number, status="open", remaining=100)
    payer = await applicant(flow, name="zahlt", member_id=900)
    first_invoice(fake, member_id=900, invoice_id=9900)
    looked = []
    for _ in range(2):  # zwei Läufe decken BATCH + 6 Einträge ab
        looked.append((await club_shirts.sweep(flow.db))["looked"])
    assert looked == [club_shirts.BATCH, club_shirts.BATCH]
    row = await shirt(flow, payer["user"]["id"])
    assert row["status"] == "ordered", "spätestens im zweiten Lauf ist das zahlende Mitglied dran"
    assert len(await orders_of(flow, payer["user"]["id"])) == 1


@pytest.mark.asyncio
async def test_ordered_shirts_are_rechecked_at_most_every_few_hours(flow, fake):
    """QA TAB-610: eine bestellte, noch nicht freigegebene Bestellung fragt Dolibarr nicht alle 10 Minuten ab."""
    await setup(flow)
    await applicant(flow)
    first_invoice(fake)
    assert (await club_shirts.sweep(flow.db)).get("ordered") == 1
    assert (await club_shirts.sweep(flow.db))["looked"] == 0, "gerade geprüft - kein neuer Abruf"
    await hours_later(flow, hours=1)
    assert (await club_shirts.sweep(flow.db))["looked"] == 0
    await hours_later(flow)
    assert (await club_shirts.sweep(flow.db))["looked"] == 1


@pytest.mark.asyncio
async def test_reason_is_required_for_order_and_stop_only(flow, fake):
    """Grund Pflicht bei „Jetzt bestellen“ und „Stoppen“; „Wieder aufnehmen“ und „Größe ändern“ ohne Grund (Obmann
    27.10.2026), aber immer im Protokoll."""
    await setup(flow)
    who = await applicant(flow, size=None)
    finance = await flow.add_user(role="player", name="kassier")
    row = await shirt(flow, who["user"]["id"])
    for action in ("order", "stop"):
        with pytest.raises(club_shirts.ShopError):
            await club_shirts.act(flow.db, row["id"], action, actor=finance, reason="")
    await club_shirts.act(flow.db, row["id"], "size", actor=finance, reason="", size="L")
    await club_shirts.act(flow.db, row["id"], "stop", actor=finance, reason="Mitglied will keins")
    await club_shirts.act(flow.db, row["id"], "resume", actor=finance, reason=None)
    assert (await shirt(flow, who["user"]["id"]))["size"] == "L"
    logged = await flow.db.audit_logs.find({"action": "shop.club_shirt.action"}, {"_id": 0}).to_list(10)
    assert sorted(entry["data"]["action"] for entry in logged) == ["resume", "size", "stop"]
