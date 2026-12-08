"""Kasse (#1714), ohne Anwendung: die Bestellung prüft die Sichtbarkeit selbst (QA #2802), Zahlungsziel und
Verwendungszweck. Gegen mongomock mit den echten Indizes. Erfundene Testdaten, keine echten Personen."""
import pathlib
import sys

import pytest
from mongomock_motor import AsyncMongoMockClient

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from services import shop_checkout, shop_orders  # noqa: E402
from services.shop_common import ShopError  # noqa: E402
from test_shop_model_unit import catalog, place  # noqa: E402


@pytest.fixture
def db():
    return AsyncMongoMockClient()["shop_kasse"]


async def with_visibility(db, visibility):
    product, variant = await catalog(db, personalization="none")
    await db.shop_products.update_one({"id": product["id"]}, {"$set": {"visibility": visibility}})
    return variant


@pytest.mark.asyncio
@pytest.mark.parametrize("visibility, member_ok, public_ok", [
    ("public", True, True), ("members", True, False), ("hidden", False, False)])
async def test_place_order_checks_visibility_itself(db, visibility, member_ok, public_ok):
    variant = await with_visibility(db, visibility)
    for kind, allowed in (("member", member_ok), ("public", public_ok)):
        if allowed:
            _order, created = await place(db, variant, key=f"sicht-{kind}-01", buyer_kind=kind, gamertag=None)
            assert created is True
        else:
            with pytest.raises(ShopError, match="für dein Konto nicht"):
                await place(db, variant, key=f"sicht-{kind}-01", buyer_kind=kind, gamertag=None)
    if not member_ok:
        assert await db.shop_order_items.count_documents({}) == 0  # nichts halb Geschriebenes


@pytest.mark.asyncio
async def test_only_an_explicitly_internal_order_may_use_a_hidden_product(db):
    variant = await with_visibility(db, "hidden")
    order, created = await shop_orders.place_order(
        db, user_id="konto-verein", idempotency_key="intern-0001", buyer_kind="member",
        lines=[{"variant_id": variant["id"], "quantity": 1}], shipping_estimate_cents=590,
        billing_address={"name": "Verein", "street": "Probegasse 1", "zip": "1010", "city": "Wien", "country": "AT",
                         "source": "checkout"},
        shipping_address={"recipient": "Verein", "street": "Probegasse 1", "zip": "1010", "city": "Wien",
                          "country": "AT", "source": "checkout"},
        actor_id="konto-verein", internal=True)
    assert created is True and order["id"]


@pytest.mark.asyncio
async def test_quote_cart_checks_visibility_too(db):
    variant = await with_visibility(db, "members")
    with pytest.raises(ShopError, match="für dein Konto nicht"):
        await shop_orders.quote_cart(db, [{"variant_id": variant["id"], "quantity": 1}], provider=None, country="AT",
                                     zip_code="1010", buyer_kind="public", shipping_estimate_cents=590)


def test_due_date_is_14_vienna_days_after_ordering():
    # 31.12. 23:30 UTC ist in Wien schon der 1.1. - das Ziel zählt ab dem Wiener Tag.
    order = {"id": "abcd-ef01-2345", "created_at": "2026-12-31T23:30:00+00:00"}
    assert shop_checkout.due_date(order) == "2027-01-15"
    assert shop_checkout.payment_reference(order) == "LSW-ABCDEF0123"


@pytest.mark.asyncio
async def test_the_checkout_record_holds_no_address(db):
    variant = await with_visibility(db, "public")
    with pytest.raises(ShopError, match="Anschriften"):
        await shop_orders.place_order(
            db, user_id="konto-1", idempotency_key="kasse-adr-01", buyer_kind="member",
            lines=[{"variant_id": variant["id"], "quantity": 1}], shipping_estimate_cents=590,
            billing_address={"name": "A", "street": "B 1", "zip": "1010", "city": "Wien", "country": "AT",
                             "source": "checkout"},
            shipping_address={"recipient": "A", "street": "B 1", "zip": "1010", "city": "Wien", "country": "AT",
                              "source": "checkout"},
            actor_id="konto-1", checkout={"terms_version": "x", "street": "C 2"})
