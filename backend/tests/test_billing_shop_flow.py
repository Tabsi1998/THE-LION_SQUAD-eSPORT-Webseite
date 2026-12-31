"""Shop-Bestellungen als Dolibarr-Rechnung (#1717): jede Bestellung ergibt genau einen Beleg - auch nach Wiederholung,
Ausfall oder verlorener Antwort. Die Zeilen ergeben den Betrag der Bestellung, nie steht ein Gamertag darauf, ohne
Steuerprofil und ohne Zahlungsziel des Shops bleibt der Beleg Entwurf. Erfundene Konten und Anschriften."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dolibarr_fake import API_KEY, BASE_URL, FakeDolibarr  # noqa: E402
from flow_harness import make_flow  # noqa: E402
from models import now_utc  # noqa: E402
from services import billing_orders, billing_repair, dolibarr_client, shop_order_status  # noqa: E402
from services.dolibarr_client import DolibarrError  # noqa: E402
from services.secret_store import encrypt_secret  # noqa: E402

TERMS = {"invoice_payment_term_id": 2, "invoice_payment_mode_id": 2, "invoice_bank_account_id": 1}
SHOP_TERM = 7
GAMERTAG = "LionTagXY"
READY = {**TERMS, "invoice_shop_payment_term_id": SHOP_TERM, "invoice_auto_validate": True, "tax_confirmed_at": "2026-12-01T10:00:00+00:00"}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


@pytest.fixture
def fake(monkeypatch):
    instance = FakeDolibarr()
    monkeypatch.setattr(dolibarr_client, "_transport", instance.transport())
    monkeypatch.setattr(dolibarr_client, "RETRY_PAUSES", (0, 0))
    return instance


async def connect(flow, **extra):
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {
        "id": "dolibarr", "mode": "live", "environment": "production", "base_url": BASE_URL,
        "api_key": encrypt_secret(API_KEY), "instance": "verein", "entity": 1, "write_enabled": True, **extra,
    }}, upsert=True)


async def buyer(flow, name="kaeufer"):
    user = await flow.add_user(role="player", name=name)
    # Der Anzeigename ist der Gamertag - er darf weder Geschäftspartner noch Rechnungszeile werden.
    fields = {"email": f"{name}@example.test", "display_name": GAMERTAG}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    return {**user, **fields}


async def shop_order(flow, user, *, buyer_kind="public", tax="standard", quantity=2, goods=5001, markup=300, shipping=495, fees=0,
                     order_id="11111111-2222-3333-4444-555555555555", tax_note=None):
    """Eine eingefrorene Bestellung wie aus ``shop_orders.place_order``: eine Position mit Gamertag und Vereinsnummer."""
    markup_total = markup * quantity if buyer_kind == "public" else 0
    item = {"id": "item-1", "order_id": order_id, "user_id": user["id"], "position": 1, "product_id": "p-1", "variant_id": "v-1",
            "product_title": "Vereinsshirt", "variant_label": "Black / M", "sku": "SKU-1", "quantity": quantity,
            "unit_price_cents": goods // quantity, "markup_cents": markup if buyer_kind == "public" else 0,
            "line_total_cents": goods + markup_total, "gamertag": GAMERTAG, "print_number": 42, "tax_profile": tax}
    total = goods + markup_total + shipping + fees
    order = {"id": order_id, "user_id": user["id"], "status": "placed", "status_version": 0, "created_at": now_utc().isoformat(),
             "frozen": {"currency": "EUR", "markup_cents": markup_total, "items_cents": goods, "shipping_cents": shipping, "fees_cents": fees,
                        "total_cents": total, "tax_profile": tax, "buyer_kind": buyer_kind, "payment_rules": None,
                        **({"tax_note": tax_note} if tax_note else {})},
             "billing_address": {"name": "Erika Probe", "street": "Probegasse 1", "zip": "1010", "city": "Wien", "country": "AT",
                                 "source": "checkout", "confirmed_at": now_utc().isoformat()},
             "shipping_address": {"recipient": "Erika Probe", "street": "Probegasse 1", "zip": "1010", "city": "Wien", "country": "AT"},
             "item_count": 1}
    await flow.db.shop_order_items.insert_one(dict(item))
    await flow.db.shop_orders.insert_one(dict(order))
    return order


async def billing_of(flow, order):
    return await flow.db.billing_orders.find({"kind": "shop", "registration_id": order["id"]}, {"_id": 0}).to_list(10)


def invoice_posts(fake):
    return [body for path, body in fake.posts if path == "/invoices"]


@pytest.mark.asyncio
async def test_one_order_one_billing_order_with_lines_equal_to_the_cart(flow, fake):
    user = await buyer(flow)
    order = await shop_order(flow, user)
    assert (await billing_repair.repair_missing_orders(flow.db))["repaired"] == 1
    assert (await billing_repair.repair_missing_orders(flow.db))["repaired"] == 0, "zweiter Lauf: kein zweiter Auftrag"
    rows = await billing_of(flow, order)
    assert len(rows) == 1
    snap = rows[0]["snapshot"]
    assert rows[0]["source_id"] == "shop" and rows[0]["total_cents"] == order["frozen"]["total_cents"]
    assert sum(line["total_cents"] for line in snap["positions"]) == order["frozen"]["total_cents"]
    labels = [line["label"] for line in snap["positions"]]
    # Vertrag aus #2135: der Aufschlag steckt in der Artikelzeile. 56,01 € gehen nicht in zwei Stück auf - die Menge steht
    # im Text, die Zeile zählt einmal.
    assert labels == ["2 × Vereinsshirt - Schwarz / M", "Versand"]
    assert snap["positions"][0]["total_cents"] == 5001 + 600
    assert [line["product_type"] for line in snap["positions"]] == [0, 1]
    assert (await flow.db.shop_orders.find_one({"id": order["id"]}))["billing_order_id"] == rows[0]["id"]


@pytest.mark.asyncio
async def test_member_orders_have_no_markup_and_even_quantities_stay(flow, fake):
    user = await buyer(flow)
    order = await shop_order(flow, user, buyer_kind="member", goods=5000)
    await billing_repair.repair_missing_orders(flow.db)
    snap = (await billing_of(flow, order))[0]["snapshot"]
    assert [(line["label"], line["quantity"], line["unit_cents"]) for line in snap["positions"]] == [
        ("Vereinsshirt - Schwarz / M", 2, 2500), ("Versand", 1, 495)]


@pytest.mark.asyncio
async def test_invoice_has_no_gamertag_and_uses_the_billing_address_for_a_new_customer(flow, fake):
    await connect(flow, **READY)
    user = await buyer(flow)
    order = await shop_order(flow, user)
    await billing_repair.repair_missing_orders(flow.db)
    assert (await billing_orders.classify_due())["invoiced"] == 1
    party = [body for path, body in fake.posts if path == "/thirdparties"]
    assert len(party) == 1 and party[0]["name"] == "Erika Probe" and party[0]["zip"] == "1010" and party[0]["town"] == "Wien"
    [payload] = invoice_posts(fake)
    text = repr(payload)
    assert GAMERTAG not in text and "42" not in [str(line.get("qty")) for line in payload["lines"]]
    assert "Shop-Bestellung LSW-1111111122" in payload["note_public"]
    assert payload["cond_reglement_id"] == SHOP_TERM, "Zahlungsziel des Shops, nicht das der Events"
    assert [line["product_type"] for line in payload["lines"]] == [0, 1]
    # Steuerprofil überall gesetzt, Zahlungsziel da, Steuersätze bestätigt: gleich freigegeben.
    billing = (await billing_of(flow, order))[0]
    assert billing["invoice_status"] == "validated"
    # Gesamtbetrag in Dolibarr gleich dem Warenkorb.
    assert round(fake.core_invoices[billing["invoice_id"]]["total_ttc"] * 100) == order["frozen"]["total_cents"]
    await billing_repair.repair_missing_orders(flow.db)   # der Job trägt den Stand an die Bestellung
    stored = await flow.db.shop_orders.find_one({"id": order["id"]}, {"_id": 0})
    assert stored["status"] == "awaiting_payment" and stored["invoice_id"] == billing["invoice_id"]


@pytest.mark.asyncio
async def test_the_frozen_tax_note_of_the_tax_rules_is_on_the_invoice(flow, fake):
    """#1701: der Pflichttext der Steuerregeln, beim Bestellen eingefroren, steht im öffentlichen Vermerk."""
    await connect(flow, **READY)
    user = await buyer(flow)
    order = await shop_order(flow, user, tax_note="Pflichthinweis laut Vereinsbuchhaltung")
    await billing_repair.repair_missing_orders(flow.db)
    assert (await billing_of(flow, order))[0]["snapshot"]["tax_note"] == "Pflichthinweis laut Vereinsbuchhaltung"
    assert (await billing_orders.classify_due())["invoiced"] == 1
    [payload] = invoice_posts(fake)
    assert payload["note_public"].endswith("\nPflichthinweis laut Vereinsbuchhaltung")


@pytest.mark.asyncio
async def test_without_tax_profile_or_shop_term_the_invoice_stays_a_draft(flow, fake):
    await connect(flow, **READY)
    user = await buyer(flow)
    open_tax = await shop_order(flow, user, tax=None)
    await billing_repair.repair_missing_orders(flow.db)
    assert (await billing_orders.classify_due())["invoiced"] == 1
    assert (await billing_of(flow, open_tax))[0]["invoice_status"] == "draft"
    assert (await billing_of(flow, open_tax))[0]["snapshot"]["tax_open"] is True
    await billing_repair.repair_missing_orders(flow.db)
    assert (await flow.db.shop_orders.find_one({"id": open_tax["id"]}))["status"] == "placed", "Entwurf: noch keine Zahlungsaufforderung"

    await connect(flow, **{**READY, "invoice_shop_payment_term_id": None})
    no_term = await shop_order(flow, user, order_id="99999999-2222-3333-4444-555555555555")
    await billing_repair.repair_missing_orders(flow.db)
    assert (await billing_orders.classify_due())["invoiced"] == 1
    assert (await billing_of(flow, no_term))[0]["invoice_status"] == "draft"
    assert "cond_reglement_id" not in invoice_posts(fake)[-1], "nie das Zahlungsziel der Events"


@pytest.mark.asyncio
async def test_outage_retries_without_a_second_invoice(flow, fake):
    await connect(flow, **READY)
    user = await buyer(flow)
    order = await shop_order(flow, user)
    await billing_repair.repair_missing_orders(flow.db)
    fake.fail_with = 503
    assert (await billing_orders.classify_due())["pending"] == 1
    fake.fail_with = None
    assert (await billing_orders.classify_due())["invoiced"] == 1
    assert (await billing_orders.classify_due())["looked"] == 0
    assert len(invoice_posts(fake)) == 1 and len(await billing_of(flow, order)) == 1


@pytest.mark.asyncio
async def test_lost_response_finds_the_invoice_again(flow, fake, monkeypatch):
    await connect(flow, **READY)
    user = await buyer(flow)
    order = await shop_order(flow, user)
    await billing_repair.repair_missing_orders(flow.db)
    real = dolibarr_client.DolibarrClient.create_invoice

    async def lost(self, payload):
        await real(self, payload)
        raise DolibarrError("unavailable", 504)

    monkeypatch.setattr(dolibarr_client.DolibarrClient, "create_invoice", lost)
    assert (await billing_orders.classify_due())["pending"] == 1
    monkeypatch.setattr(dolibarr_client.DolibarrClient, "create_invoice", real)
    assert (await billing_orders.classify_due())["invoiced"] == 1
    assert len(invoice_posts(fake)) == 1, "die verlorene Antwort erzeugt keinen zweiten Beleg"
    billing = (await billing_of(flow, order))[0]
    assert billing["status"] == "invoiced" and fake.core_invoices[billing["invoice_id"]]["ref_ext"] == f"tls-{billing['id']}"


@pytest.mark.asyncio
async def test_payment_in_dolibarr_marks_the_order_paid(flow, fake):
    await connect(flow, **READY)
    user = await buyer(flow)
    order = await shop_order(flow, user)
    await billing_repair.repair_missing_orders(flow.db)
    await billing_orders.classify_due()
    billing = (await billing_of(flow, order))[0]
    fake.pay(billing["invoice_id"])
    assert (await billing_orders.sync_due())["paid"] == 1
    await billing_repair.repair_missing_orders(flow.db)   # der Job trägt den Stand an die Bestellung
    stored = await flow.db.shop_orders.find_one({"id": order["id"]}, {"_id": 0})
    assert stored["status"] == "paid" and stored["paid_at"] and stored["billing_status"] == "paid"
    assert stored["invoice_ref"] == fake.core_invoices[billing["invoice_id"]]["ref"]


@pytest.mark.asyncio
async def test_cancelled_order_gets_no_invoice_and_an_invoiced_one_becomes_a_case(flow, fake):
    await connect(flow, **READY)
    user = await buyer(flow)
    early = await shop_order(flow, user)
    await billing_repair.repair_missing_orders(flow.db)
    await shop_order_status.transition(flow.db, early["id"], "cancelled", actor_id=None, source="system", reason="Kunde storniert")
    await billing_repair.repair_missing_orders(flow.db)   # der Job schließt den Auftrag
    assert (await billing_of(flow, early))[0]["status"] == "cancelled"
    assert (await billing_orders.classify_due())["looked"] == 0 and not invoice_posts(fake)
    assert (await billing_repair.repair_missing_orders(flow.db))["repaired"] == 0

    late = await shop_order(flow, user, order_id="77777777-2222-3333-4444-555555555555")
    await billing_repair.repair_missing_orders(flow.db)
    await billing_orders.classify_due()
    await shop_order_status.transition(flow.db, late["id"], "cancelled", actor_id=None, source="system", reason="Kunde storniert")
    await billing_repair.repair_missing_orders(flow.db)   # der Job schließt den Auftrag
    billing = (await billing_of(flow, late))[0]
    assert billing["status"] == "invoiced" and billing["booking_state"] == "cancelled"
    case = await flow.db.billing_cases.find_one({"order_id": billing["id"], "kind": "cancelled_after_invoice"}, {"_id": 0})
    assert case and case["status"] == "open"


@pytest.mark.asyncio
async def test_lines_not_matching_the_total_make_no_billing_order(flow, fake):
    user = await buyer(flow)
    order = await shop_order(flow, user)
    await flow.db.shop_orders.update_one({"id": order["id"]}, {"$set": {"frozen.total_cents": order["frozen"]["total_cents"] + 1}})
    assert (await billing_repair.repair_missing_orders(flow.db))["errors"] == 1
    assert await billing_of(flow, order) == []
    assert "Gesamtbetrag" in (await flow.db.shop_orders.find_one({"id": order["id"]}))["billing_error"]
    assert (await billing_repair.repair_missing_orders(flow.db))["errors"] == 0, "einmal gemeldet, dann von Hand"


@pytest.mark.asyncio
async def test_finance_sets_the_shop_payment_term_and_sees_shop_orders(flow, fake):
    await connect(flow, **TERMS)
    kassier = await flow.add_user(role="club_admin", name="kassier")
    flow.act_as(kassier)
    response = await flow.put("/api/admin/finance/invoice-details", json={"invoice_shop_payment_term_id": SHOP_TERM})
    assert response.status_code == 200, response.text
    assert response.json()["terms"]["shop_payment_term_id"] == SHOP_TERM
    assert response.json()["terms"]["payment_term_id"] == 2, "Event-Ziel bleibt"

    user = await buyer(flow)
    await shop_order(flow, user)
    await billing_repair.repair_missing_orders(flow.db)
    flow.act_as(kassier)
    overview = (await flow.get("/api/admin/finance/overview", params={"kind": "shop"})).json()
    assert [row["source"]["name"] for row in overview["open"]] == ["Vereinsshop"]
    assert GAMERTAG not in "".join(overview["open"][0]["invoice_text"])
