"""Warenkorb und serverseitige Preisberechnung (#1713): Prüfung bei jeder Änderung, Preise nur vom Server, Sichtbarkeit
je Konto, einstellbare Menge und Verfall, Wechsel Mitglied ↔ Nicht-Mitglied.

Gegen mongomock mit den echten Indizes. Erfundene Testdaten, keine echten Personen."""
import pathlib
import sys
from datetime import timedelta

import pytest
from mongomock_motor import AsyncMongoMockClient

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from models import now_utc  # noqa: E402
from services import shop_cart, shop_config, shop_orders  # noqa: E402
from services.shop_common import ShopError  # noqa: E402
from test_shop_model_unit import BILLING, SHIPPING, catalog, place  # noqa: E402

MEMBER = {"id": "konto-mitglied", "is_club_member": True}
GUEST = {"id": "konto-gast"}


@pytest.fixture
def db():
    return AsyncMongoMockClient()["shop_warenkorb"]


async def shop(db, *, visibility="members", personalization="gamertag"):
    product, variant = await catalog(db, personalization=personalization)
    await db.shop_products.update_one({"id": product["id"]}, {"$set": {"visibility": visibility}})
    return product, variant


async def settings(db, **fields):
    await db.settings.update_one({"id": shop_config.SETTINGS_ID}, {"$set": fields}, upsert=True)


# ---------------------------------------------------------------- Speichern und Preise

@pytest.mark.asyncio
async def test_member_cart_is_priced_by_the_server_in_whole_cents(db):
    _product, variant = await shop(db)
    cart = await shop_cart.save(db, MEMBER, [{"variant_id": variant["id"], "quantity": 3, "gamertag": "Testlöwe"}])
    (line,) = cart["items"]
    assert cart["buyer_kind"] == "member" and line["orderable"] is True and line["gamertag"] == "Testlöwe"
    assert line["price"]["markup_cents"] == 0  # Mitglieder zahlen keinen Aufschlag
    assert line["line_total_cents"] == 3 * line["price"]["price_cents"]
    assert cart["items_total_cents"] == line["line_total_cents"] and cart["item_count"] == 3
    stored = await db.shop_carts.find_one({"user_id": MEMBER["id"]}, {"_id": 0})
    assert stored["items"] == [{"variant_id": variant["id"], "quantity": 3, "gamertag": "Testlöwe"}]
    assert stored["buyer_kind"] == "member"


@pytest.mark.asyncio
async def test_the_browser_can_not_send_a_price_or_a_role(db):
    _product, variant = await shop(db)
    for extra in ({"price_cents": 1}, {"buyer_kind": "member"}, {"markup_cents": 0}):
        with pytest.raises(ShopError):
            await shop_cart.save(db, GUEST, [{"variant_id": variant["id"], "quantity": 1, **extra}])
    assert await db.shop_carts.count_documents({}) == 0


@pytest.mark.asyncio
async def test_public_buyer_pays_the_markup_and_gets_no_gamertag(db):
    _product, variant = await shop(db, visibility="public", personalization="none")
    await settings(db, public_markup_cents=300)
    cart = await shop_cart.save(db, GUEST, [{"variant_id": variant["id"], "quantity": 2}])
    member = await shop_cart.save(db, MEMBER, [{"variant_id": variant["id"], "quantity": 2}])
    assert cart["buyer_kind"] == "public"
    assert cart["items"][0]["price"]["markup_cents"] > 0
    assert cart["items_total_cents"] == member["items_total_cents"] + 2 * cart["items"][0]["price"]["markup_cents"]
    with pytest.raises(ShopError, match="Gamertag"):
        await shop_cart.save(db, GUEST, [{"variant_id": variant["id"], "quantity": 1, "gamertag": "Fremder"}])


@pytest.mark.asyncio
async def test_visibility_decides_who_may_put_a_product_in_the_cart(db):
    _product, variant = await shop(db, visibility="members")
    with pytest.raises(ShopError, match="für dein Konto nicht"):
        await shop_cart.save(db, GUEST, [{"variant_id": variant["id"], "quantity": 1}])
    await db.shop_products.update_many({}, {"$set": {"visibility": "hidden"}})
    with pytest.raises(ShopError, match="für dein Konto nicht"):
        await shop_cart.save(db, MEMBER, [{"variant_id": variant["id"], "quantity": 1}])
    assert await db.shop_carts.count_documents({}) == 0


@pytest.mark.asyncio
async def test_a_failing_line_rejects_the_whole_change_and_keeps_the_old_cart(db):
    _product, variant = await shop(db)
    await shop_cart.save(db, MEMBER, [{"variant_id": variant["id"], "quantity": 1}])
    with pytest.raises(ShopError):
        await shop_cart.save(db, MEMBER, [{"variant_id": variant["id"], "quantity": 1},
                                          {"variant_id": "gibt-es-nicht", "quantity": 1}])
    stored = await db.shop_carts.find_one({"user_id": MEMBER["id"]}, {"_id": 0})
    assert len(stored["items"]) == 1


@pytest.mark.asyncio
async def test_empty_cart_and_no_account(db):
    await shop(db)
    cart = await shop_cart.save(db, MEMBER, [])
    assert cart["items"] == [] and cart["items_total_cents"] == 0 and cart["limits"]["max_quantity"] == 20
    with pytest.raises(ShopError, match="Konto"):
        await shop_cart.save(db, None, [])


# ---------------------------------------------------------------- Einstellbare Grenzen

@pytest.mark.asyncio
async def test_the_quantity_limit_is_configurable_and_holds_for_cart_and_order(db):
    _product, variant = await shop(db)
    await settings(db, cart_max_quantity=2)
    with pytest.raises(ShopError, match="höchstens 2 Stück"):
        await shop_cart.save(db, MEMBER, [{"variant_id": variant["id"], "quantity": 3}])
    with pytest.raises(ShopError, match="höchstens 2 Stück"):
        await place(db, variant, quantity=3)
    cart = await shop_cart.save(db, MEMBER, [{"variant_id": variant["id"], "quantity": 2}])
    assert cart["limits"] == {"max_quantity": 2, "expiry_days": 30}


@pytest.mark.asyncio
async def test_cart_settings_are_checked_when_saved(db):
    actor = {"id": "finanzen-test"}
    for field, value in (("cart_max_quantity", 0), ("cart_max_quantity", 21), ("cart_expiry_days", 0),
                         ("cart_expiry_days", 400), ("cart_expiry_days", True)):
        with pytest.raises(ShopError):
            await shop_config.update(db, {field: value}, actor=actor, is_superadmin=False, reason="Test")
    config, changed = await shop_config.update(db, {"cart_max_quantity": 5, "cart_expiry_days": 7}, actor=actor,
                                               is_superadmin=False, reason="Test")
    assert changed == ["cart_expiry_days", "cart_max_quantity"]
    assert (config["cart_max_quantity"], config["cart_expiry_days"]) == (5, 7)
    assert shop_config.normalized({"cart_max_quantity": "viel"})["cart_max_quantity"] == 20


@pytest.mark.asyncio
async def test_an_unused_cart_expires_after_the_configured_days(db):
    _product, variant = await shop(db)
    await settings(db, cart_expiry_days=7)
    await shop_cart.save(db, MEMBER, [{"variant_id": variant["id"], "quantity": 1}])
    stamp = (now_utc() - timedelta(days=6)).isoformat()
    await db.shop_carts.update_one({"user_id": MEMBER["id"]}, {"$set": {"updated_at": stamp}})
    assert len((await shop_cart.view(db, MEMBER))["items"]) == 1
    stamp = (now_utc() - timedelta(days=8)).isoformat()
    await db.shop_carts.update_one({"user_id": MEMBER["id"]}, {"$set": {"updated_at": stamp}})
    cart = await shop_cart.view(db, MEMBER)
    assert cart["expired"] is True and cart["items"] == [] and cart["notices"] == [shop_cart.EXPIRED]
    assert await db.shop_carts.count_documents({}) == 0


# ---------------------------------------------------------------- Mitgliederstatus und Katalog ändern sich

@pytest.mark.asyncio
async def test_losing_the_membership_recalculates_and_drops_the_gamertag(db):
    _product, variant = await shop(db, visibility="public", personalization="none")
    await db.shop_products.update_many({}, {"$set": {"personalization": "gamertag", "visibility": "members"}})
    await settings(db, public_markup_cents=300)
    await shop_cart.save(db, MEMBER, [{"variant_id": variant["id"], "quantity": 1, "gamertag": "Testlöwe"}])
    former = {"id": MEMBER["id"]}  # Mitgliedschaft nicht mehr aktiv
    cart = await shop_cart.view(db, former)
    assert cart["buyer_kind"] == "public" and cart["buyer_kind_changed"] is True
    assert cart["notices"] == [shop_cart.CHANGED_TO["public"], shop_cart.GAMERTAG_DROPPED]
    (line,) = cart["items"]
    assert line["gamertag"] is None
    assert line["orderable"] is False and "für dein Konto nicht" in line["problem"]  # Mitgliederprodukt
    assert cart["items_total_cents"] == 0 and cart["all_orderable"] is False
    stored = await db.shop_carts.find_one({"user_id": MEMBER["id"]}, {"_id": 0})
    assert stored["buyer_kind"] == "public" and stored["items"][0]["gamertag"] is None
    again = await shop_cart.view(db, former)
    assert again["buyer_kind_changed"] is False and again["notices"] == []


@pytest.mark.asyncio
async def test_becoming_a_member_drops_the_markup(db):
    _product, variant = await shop(db, visibility="public", personalization="none")
    await settings(db, public_markup_cents=300)
    before = await shop_cart.save(db, GUEST, [{"variant_id": variant["id"], "quantity": 1}])
    after = await shop_cart.view(db, {**GUEST, "is_club_member": True})
    assert after["buyer_kind_changed"] is True and after["notices"] == [shop_cart.CHANGED_TO["member"]]
    assert after["items_total_cents"] < before["items_total_cents"]
    assert after["items"][0]["price"]["markup_cents"] == 0


@pytest.mark.asyncio
async def test_a_product_taken_offline_stays_in_the_cart_but_does_not_count(db):
    product, variant = await shop(db)
    await shop_cart.save(db, MEMBER, [{"variant_id": variant["id"], "quantity": 2}])
    await db.shop_products.update_one({"id": product["id"]}, {"$set": {"status": "archived"}})
    cart = await shop_cart.view(db, MEMBER)
    (line,) = cart["items"]
    assert line["orderable"] is False and line["problem"] and line["line_total_cents"] is None
    assert cart["items_total_cents"] == 0 and cart["item_count"] == 0 and cart["all_orderable"] is False


# ---------------------------------------------------------------- Nachbesserung nach QA (#2802)

@pytest.mark.asyncio
async def test_the_quantity_limit_counts_the_same_variant_over_all_lines(db):
    _product, variant = await shop(db)
    await settings(db, cart_max_quantity=3)
    two_lines = [{"variant_id": variant["id"], "quantity": 2}, {"variant_id": variant["id"], "quantity": 2}]
    with pytest.raises(ShopError, match="höchstens 3 Stück"):
        await shop_cart.save(db, MEMBER, two_lines)
    with pytest.raises(ShopError, match="höchstens 3 Stück"):
        await shop_orders.place_order(
            db, user_id="konto-1", idempotency_key="zwei-zeilen-1", buyer_kind="member", lines=two_lines,
            shipping_estimate_cents=590, billing_address=dict(BILLING), shipping_address=dict(SHIPPING),
            actor_id="konto-1")
    cart = await shop_cart.save(db, MEMBER, [{"variant_id": variant["id"], "quantity": 1},
                                             {"variant_id": variant["id"], "quantity": 2}])
    assert cart["item_count"] == 3


@pytest.mark.asyncio
async def test_saving_after_a_status_change_still_tells_the_buyer(db):
    _product, variant = await shop(db, visibility="public", personalization="none")
    await shop_cart.save(db, GUEST, [{"variant_id": variant["id"], "quantity": 1}])
    now_member = {**GUEST, "is_club_member": True}
    cart = await shop_cart.save(db, now_member, [{"variant_id": variant["id"], "quantity": 2}])
    assert cart["buyer_kind"] == "member" and cart["buyer_kind_changed"] is True
    assert cart["notices"][0] == shop_cart.CHANGED_TO["member"]
    again = await shop_cart.save(db, now_member, [{"variant_id": variant["id"], "quantity": 1}])
    assert again["buyer_kind_changed"] is False and again["notices"] == []


# ---------------------------------------------------------------- Seitenleiste (#3100)

@pytest.mark.asyncio
async def test_cart_line_has_german_variant_name_link_and_sizes_to_switch(db):
    product, variant = await shop(db)
    await db.shop_variants.update_one({"id": variant["id"]}, {"$set": {"color": "Black", "label": "Black / M"}})
    cart = await shop_cart.save(db, MEMBER, [{"variant_id": variant["id"], "quantity": 1, "gamertag": None}])
    (line,) = cart["items"]
    assert line["variant_label"] == "Black / M"  # gespeicherter Schlüssel bleibt
    assert line["variant_display"] == "Schwarz / M"
    assert line["product_slug"] == "loewen-shirt" and line["image"] is None
    assert line["color"] == "Black" and line["size"] == "M"
    assert [row["variant_id"] for row in line["size_choices"]] == [variant["id"]]
    assert line["size_choices"][0]["label"] == "M"
