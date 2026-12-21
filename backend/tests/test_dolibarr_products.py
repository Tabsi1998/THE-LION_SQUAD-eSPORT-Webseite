"""Shop-Produkte als Dolibarr-Produkte (#3035): anlegen, aktuell halten, deaktivieren, nie doppelt, fremde Referenzen unberührt.
Erfundene Daten, Dolibarr-Attrappe."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dolibarr_fake import API_KEY, BASE_URL, FakeDolibarr  # noqa: E402
from flow_harness import make_flow  # noqa: E402
from shop_testdata import publish_unchecked  # noqa: E402

from services import dolibarr_client, dolibarr_products, shop_catalog  # noqa: E402
from services.secret_store import encrypt_secret  # noqa: E402

BY = {"actor_id": "finanzen-test", "reason": "Testdaten"}


@pytest_asyncio.fixture
async def flow():
    from services import shop_schema

    instance, shutdown = make_flow()
    try:
        await shop_schema.apply(instance.db)
        yield instance
    finally:
        await shutdown()


@pytest.fixture
def fake(monkeypatch):
    instance = FakeDolibarr()
    monkeypatch.setattr(dolibarr_client, "_transport", instance.transport())
    monkeypatch.setattr(dolibarr_client, "RETRY_PAUSES", (0, 0))
    return instance


async def settings(flow, *, write=True):
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {
        "id": "dolibarr", "mode": "live", "environment": "production", "base_url": BASE_URL,
        "api_key": encrypt_secret(API_KEY), "instance": "verein", "entity": 1, "write_enabled": write}}, upsert=True)


async def shop_product(flow, slug="logo-shirt", price=2490, tax="none", sku=None):
    product = await shop_catalog.create_product(flow.db, {"slug": slug, "title": "Logo-Shirt", "base_price_cents": price,
                                                          "tax_profile": tax}, **BY)
    variant = {"sku": sku or f"{slug}-m", "label": "M", "size": "M", "price_cents": price}
    await shop_catalog.create_variant(flow.db, product["id"], variant, **BY)
    await publish_unchecked(flow.db, product["id"], visibility="public")
    return product


@pytest.mark.asyncio
async def test_active_product_is_created_once_and_kept_current(flow, fake):
    await settings(flow)
    product = await shop_product(flow)
    first = await dolibarr_products.sync_all(flow.db)
    assert first["created"] == 1
    row = next(iter(fake.products.values()))
    assert row["ref"] == "SHOP-LOGO-SHIRT" and row["status"] == 1 and row["status_buy"] == 0 and row["tva_tx"] == 0
    assert row["price"] == "24.90" and row["price_base_type"] == "TTC"
    # Wiederholung ohne Änderung: kein Schreibzugriff, kein zweites Produkt.
    writes = len(fake.product_writes)
    counts = await dolibarr_products.sync_all(flow.db)
    assert counts["unchanged"] == 1
    assert len(fake.product_writes) == writes and len(fake.products) == 1
    # Preisänderung: dasselbe Produkt wird aktualisiert.
    await flow.db.shop_variants.update_many({"product_id": product["id"]}, {"$set": {"price_cents": 2990}})
    counts = await dolibarr_products.sync_all(flow.db)
    assert counts["updated"] == 1
    assert len(fake.products) == 1 and next(iter(fake.products.values()))["price"] == "29.90"


@pytest.mark.asyncio
async def test_existing_reference_is_adopted_not_duplicated(flow, fake):
    await settings(flow)
    fake.products[900] = {"id": 900, "ref": "SHOP-LOGO-SHIRT", "label": "alt", "fk_product_type": 0}
    await shop_product(flow)
    await dolibarr_products.sync_all(flow.db)
    assert len(fake.products) == 1 and fake.products[900]["label"] == "Logo-Shirt"


@pytest.mark.asyncio
async def test_archived_product_is_deactivated_never_deleted(flow, fake):
    await settings(flow)
    product = await shop_product(flow)
    await dolibarr_products.sync_all(flow.db)
    await flow.db.shop_products.update_one({"id": product["id"]}, {"$set": {"status": "archived"}})
    counts = await dolibarr_products.sync_all(flow.db)
    assert counts["deactivated"] == 1
    row = next(iter(fake.products.values()))
    assert row["status"] == 0 and row["status_buy"] == 0


@pytest.mark.asyncio
async def test_draft_never_published_creates_nothing(flow, fake):
    await settings(flow)
    await shop_catalog.create_product(flow.db, {"slug": "entwurf", "title": "Entwurf"}, **BY)
    counts = await dolibarr_products.sync_all(flow.db)
    assert counts["skipped"] == 1
    assert not fake.products


@pytest.mark.asyncio
async def test_nothing_is_written_without_the_switch(flow, fake):
    await settings(flow, write=False)
    await shop_product(flow)
    counts = await dolibarr_products.sync_all(flow.db)
    assert counts == {"skipped": "write_off"}
    assert not fake.product_writes


@pytest.mark.asyncio
async def test_foreign_references_stay_untouched_and_shirt_is_only_found(flow, fake):
    await settings(flow)
    fake.products[7] = {"id": 7, "ref": "MB-TSHIRT", "label": "Vereins-T-Shirt", "fk_product_type": 0, "price": "25.00"}
    await shop_product(flow)
    await dolibarr_products.sync_all(flow.db)
    assert fake.products[7] == {"id": 7, "ref": "MB-TSHIRT", "label": "Vereins-T-Shirt", "fk_product_type": 0, "price": "25.00"}
    found = await dolibarr_products.shirt_product(await dolibarr_client.DolibarrClient.from_db(flow.db))
    assert found and found["id"] == 7


def test_reference_is_clean_and_short():
    assert dolibarr_products.ref_for({"id": "x", "slug": "hoodie-ä/öl"}) == "SHOP-HOODIE-L"
    assert len(dolibarr_products.ref_for({"id": "x", "slug": "a" * 80})) <= dolibarr_products.MAX_REF


@pytest.mark.asyncio
async def test_every_change_lands_in_the_admin_log_without_secrets(flow, fake):
    await settings(flow)
    product = await shop_product(flow)
    await dolibarr_products.sync_all(flow.db)
    await flow.db.shop_products.update_one({"id": product["id"]}, {"$set": {"title": "Logo-Shirt neu"}})
    await dolibarr_products.sync_all(flow.db)
    await flow.db.shop_products.update_one({"id": product["id"]}, {"$set": {"status": "archived"}})
    await dolibarr_products.sync_all(flow.db)
    rows = await flow.db.audit_logs.find({"action": {"$regex": "^shop.dolibarr_product"}}, {"_id": 0}).sort("created_at", 1).to_list(None)
    assert [r["action"] for r in rows] == ["shop.dolibarr_product.created", "shop.dolibarr_product.updated",
                                           "shop.dolibarr_product.deactivated"]
    assert all(r["actor_id"] == dolibarr_products.ACTOR and r["target_id"] == product["id"] and r["created_at"] for r in rows)
    assert all(set(r["data"]) == {"ref", "dolibarr_product_id", "reason"} and r["data"]["ref"] == "SHOP-LOGO-SHIRT" for r in rows)
    assert API_KEY not in str(rows)


@pytest.mark.asyncio
async def test_unchanged_run_writes_no_log(flow, fake):
    await settings(flow)
    await shop_product(flow)
    await dolibarr_products.sync_all(flow.db)
    await dolibarr_products.sync_all(flow.db)
    assert await flow.db.audit_logs.count_documents({"action": {"$regex": "^shop.dolibarr_product"}}) == 1


@pytest.mark.asyncio
async def test_dolibarr_error_does_not_stop_the_shop(flow, fake):
    await settings(flow)
    product = await shop_product(flow)
    fake.fail_with = 503
    counts = await dolibarr_products.sync_all(flow.db)   # wirft nicht
    assert counts["errors"] == 1 and counts["created"] == 0
    stored = await flow.db.shop_products.find_one({"id": product["id"]}, {"_id": 0})
    assert stored["status"] == "active" and stored["dolibarr_sync"]["error"]
    shown = await shop_catalog.get_product(flow.db, product["id"])
    assert shown["status"] == "active"   # der Shop verkauft weiter
    assert await flow.db.audit_logs.count_documents({"action": "shop.dolibarr_product.created"}) == 0
    fake.fail_with = None
    counts = await dolibarr_products.sync_all(flow.db)
    assert counts["created"] == 1   # der nächste Lauf holt es nach


@pytest.mark.asyncio
async def test_invoice_line_points_to_the_dolibarr_product(flow, fake):
    from services import shop_billing

    await settings(flow)
    product = await shop_product(flow)
    await dolibarr_products.sync_all(flow.db)
    product_id = (await flow.db.shop_products.find_one({"id": product["id"]}))["dolibarr_sync"]["product_id"]
    items = [{"position": 1, "product_id": product["id"], "tax_profile": "none"}]
    order = {"frozen": {"tax_profile": "none"}}
    rows = []

    async def fake_view(db, its):
        return its
    from unittest import mock
    with mock.patch.object(shop_billing.shop_orders, "items_view", fake_view), \
            mock.patch.object(shop_billing.shop_pricing, "invoice_lines",
                              lambda *a, **k: [{"kind": "item", "label": "Logo-Shirt", "quantity": 1, "total_cents": 2490}]):
        rows = await shop_billing.positions(flow.db, order, items)
    assert rows[0]["dolibarr_product_id"] == product_id


async def age_check(flow, product_id):
    """Den letzten Rücklese-Zeitpunkt in die Vergangenheit legen - statt die Uhr zu verstellen."""
    await flow.db.shop_products.update_one({"id": product_id}, {"$set": {"dolibarr_sync.checked_at": "2000-01-01T00:00:00+00:00"}})


@pytest.mark.asyncio
async def test_change_in_dolibarr_is_read_back_and_repaired(flow, fake):
    await settings(flow)
    product = await shop_product(flow, tax="standard")
    await dolibarr_products.sync_all(flow.db)
    row = next(iter(fake.products.values()))
    row.update({"label": "von Hand", "price_ttc": "19.00000000", "tva_tx": "20.000", "status": "1", "status_buy": "0"})
    # Innerhalb der Frist wird nicht nachgelesen.
    counts = await dolibarr_products.sync_all(flow.db)
    assert counts["unchanged"] == 1 and row["label"] == "von Hand"
    await age_check(flow, product["id"])
    counts = await dolibarr_products.sync_all(flow.db)
    assert counts["repaired"] == 1
    assert row["label"] == "Logo-Shirt" and row["price_ttc"] == "24.90000000" and len(fake.products) == 1
    assert await flow.db.audit_logs.count_documents({"action": "shop.dolibarr_product.repaired"}) == 1


@pytest.mark.asyncio
async def test_matching_product_after_the_check_writes_nothing(flow, fake):
    await settings(flow)
    product = await shop_product(flow, tax="standard")
    await dolibarr_products.sync_all(flow.db)
    row = next(iter(fake.products.values()))
    row.update({"tva_tx": "20.000", "status": "1", "status_buy": "0"})   # so liefert Dolibarr Zahlen: als Text
    writes = len(fake.product_writes)
    await age_check(flow, product["id"])
    counts = await dolibarr_products.sync_all(flow.db)
    assert counts["unchanged"] == 1
    assert len(fake.product_writes) == writes
    stored = await flow.db.shop_products.find_one({"id": product["id"]}, {"_id": 0})
    assert stored["dolibarr_sync"]["checked_at"] > "2000-01-02"


@pytest.mark.asyncio
async def test_product_deleted_in_dolibarr_is_created_again(flow, fake):
    await settings(flow)
    product = await shop_product(flow)
    await dolibarr_products.sync_all(flow.db)
    fake.products.clear()
    await age_check(flow, product["id"])
    counts = await dolibarr_products.sync_all(flow.db)
    assert counts["created"] == 1
    assert [r["ref"] for r in fake.products.values()] == ["SHOP-LOGO-SHIRT"]


@pytest.mark.asyncio
async def test_new_slug_keeps_the_linked_reference(flow, fake):
    await settings(flow)
    product = await shop_product(flow)
    await dolibarr_products.sync_all(flow.db)
    writes = len(fake.product_writes)
    await flow.db.shop_products.update_one({"id": product["id"]}, {"$set": {"slug": "logo-shirt-2027"}})
    counts = await dolibarr_products.sync_all(flow.db)
    assert counts["unchanged"] == 1
    await flow.db.shop_products.update_one({"id": product["id"]}, {"$set": {"title": "Logo-Shirt 2027"}})
    counts = await dolibarr_products.sync_all(flow.db)
    assert counts["updated"] == 1
    assert [r["ref"] for r in fake.products.values()] == ["SHOP-LOGO-SHIRT"]
    assert [w[0] for w in fake.product_writes[writes:]] == ["PUT"]


@pytest.mark.asyncio
async def test_reference_of_another_shop_product_is_never_adopted(flow, fake):
    await settings(flow)
    long_slug = "a" * 60
    await shop_product(flow, slug=long_slug + "-rot", sku="rot-m")
    await dolibarr_products.sync_all(flow.db)
    other = await shop_product(flow, slug=long_slug + "-blau", sku="blau-m")   # gekürzt dieselbe Referenz
    counts = await dolibarr_products.sync_all(flow.db)
    assert counts["errors"] == 1 and len(fake.products) == 1
    stored = await flow.db.shop_products.find_one({"id": other["id"]}, {"_id": 0})
    assert stored["dolibarr_sync"]["error"] == "ref_conflict" and not stored["dolibarr_sync"].get("product_id")


@pytest.mark.asyncio
async def test_error_is_logged_once_per_kind(flow, fake):
    await settings(flow)
    product = await shop_product(flow)
    fake.fail_with = 503
    await dolibarr_products.sync_all(flow.db)
    await dolibarr_products.sync_all(flow.db)
    fake.fail_with = 403
    await dolibarr_products.sync_all(flow.db)
    rows = await flow.db.audit_logs.find({"action": "shop.dolibarr_product.failed"}, {"_id": 0}).sort("created_at", 1).to_list(None)
    assert [r["data"]["error"] for r in rows] == ["unavailable", "forbidden"]
    assert all(r["target_id"] == product["id"] and r["data"]["ref"] == "SHOP-LOGO-SHIRT" for r in rows)
    assert API_KEY not in str(rows)


@pytest.mark.asyncio
async def test_bare_404_from_a_proxy_never_creates_a_second_product(flow, fake):
    await settings(flow)
    product = await shop_product(flow)
    await dolibarr_products.sync_all(flow.db)
    product_id = next(iter(fake.products))
    await age_check(flow, product["id"])
    fake.bare_404_paths = {f"/products/{product_id}", "/products/ref/SHOP-LOGO-SHIRT"}
    counts = await dolibarr_products.sync_all(flow.db)
    assert counts["errors"] == 1 and counts["created"] == 0
    assert len(fake.products) == 1 and not [w for w in fake.product_writes if w[0] == "POST"][1:]


@pytest.mark.asyncio
async def test_error_after_a_new_slug_names_the_linked_reference(flow, fake):
    await settings(flow)
    product = await shop_product(flow)
    await dolibarr_products.sync_all(flow.db)
    await flow.db.shop_products.update_one({"id": product["id"]}, {"$set": {"slug": "logo-shirt-2027", "title": "Neu"}})
    fake.fail_with = 503
    await dolibarr_products.sync_all(flow.db)
    row = await flow.db.audit_logs.find_one({"action": "shop.dolibarr_product.failed"}, {"_id": 0})
    assert row["data"]["ref"] == "SHOP-LOGO-SHIRT"


@pytest.mark.asyncio
async def test_reference_changed_in_dolibarr_is_set_back(flow, fake):
    await settings(flow)
    product = await shop_product(flow)
    await dolibarr_products.sync_all(flow.db)
    row = next(iter(fake.products.values()))
    row.update({"ref": "VON-HAND", "status": "1", "status_buy": "0"})
    await age_check(flow, product["id"])
    counts = await dolibarr_products.sync_all(flow.db)
    assert counts["repaired"] == 1
    assert row["ref"] == "SHOP-LOGO-SHIRT" and len(fake.products) == 1
