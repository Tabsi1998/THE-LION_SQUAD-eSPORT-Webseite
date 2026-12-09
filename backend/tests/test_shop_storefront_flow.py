"""Shop-Seiten (#1712) durch die echte Anwendung (flow_harness): wer welche Produkte sieht, welcher Preis, was nie
hinausgeht. Mitgliederprodukte werden nur an Mitglieder ausgeliefert - nicht nur im Browser versteckt.

Erfundene Testdaten, keine echten Personen."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402

LIST = "/api/shop/products"
BY = {"actor_id": "test", "reason": "Testdaten"}
CLEARED = {"at": "2026-10-27T10:00:00+00:00", "by": "test", "reason": "Testdaten"}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def stage(flow, value):
    from services import shop_config

    await flow.db.settings.update_one({"id": shop_config.SETTINGS_ID},
                                      {"$set": {"stage": value, "tax_cleared": CLEARED}}, upsert=True)


async def product(flow, slug, *, visibility, personalization="none", status="active", price=2490, markup=500):
    from services import shop_catalog, shop_schema
    from shop_testdata import publish_unchecked

    await shop_schema.apply(flow.db)
    item = await shop_catalog.create_product(flow.db, {
        "slug": slug, "title": f"Produkt {slug}", "description": "Schwarzes Shirt aus Bio-Baumwolle. " * 8,
        "base_price_cents": price, "markup_cents": markup, "personalization": personalization}, **BY)
    variant = await shop_catalog.create_variant(flow.db, item["id"], {
        "sku": f"{slug}-M", "label": "M, Schwarz", "size": "M", "color": "Black"}, **BY)
    await publish_unchecked(flow.db, item["id"], visibility=visibility)
    if status != "active":
        await flow.db.shop_products.update_one({"id": item["id"]}, {"$set": {"status": status}})
    return item, variant


async def catalog(flow):
    await product(flow, "oeffentlich", visibility="public")
    await product(flow, "mitglieder", visibility="members", personalization="gamertag")
    await product(flow, "intern", visibility="hidden")
    await product(flow, "entwurf", visibility="public", status="draft")


async def member(flow, name="mitglied"):
    user = await flow.add_user(role="player", name=name)
    await flow.db.memberships.insert_one({"user_id": user["id"], "member_status": "active"})
    flow.act_as(user)
    return user


def slugs(answer):
    assert answer.status_code == 200, answer.text
    return [row["slug"] for row in answer.json()["products"]]


@pytest.mark.asyncio
async def test_guests_see_only_public_products_and_member_products_are_404(flow):
    await catalog(flow)
    await stage(flow, "public")
    flow.act_as(None)
    answer = await flow.get(LIST)
    assert slugs(answer) == ["oeffentlich"]
    data = answer.json()
    assert data["signed_in"] is False and data["buyer_kind"] == "public" and data["price_label"] is None
    row = data["products"][0]
    # Öffentlich: Preis plus Aufschlag des Produkts.
    assert row["price_from_cents"] == 2490 + 500 and row["orderable"] is True and row["members_only"] is False
    assert len(row["teaser"]) <= 160 and row["teaser"].endswith("…")
    for slug in ("mitglieder", "intern", "entwurf", "gibt-es-nicht"):
        missing = await flow.get(f"{LIST}/{slug}")
        assert missing.status_code == 404 and "Mitglied" not in missing.text, slug
    page = await flow.get(f"{LIST}/oeffentlich")
    assert page.status_code == 200, page.text
    assert page.json()["notes"]["account"] and page.json()["variants"][0]["price_cents"] == 2990


@pytest.mark.asyncio
async def test_a_player_without_membership_sees_what_guests_see(flow):
    await catalog(flow)
    await stage(flow, "public")
    flow.act_as(await flow.add_user(role="player", name="spieler"))
    assert slugs(await flow.get(LIST)) == ["oeffentlich"]
    assert (await flow.get(f"{LIST}/mitglieder")).status_code == 404


@pytest.mark.asyncio
async def test_members_see_member_products_with_the_member_price(flow):
    await catalog(flow)
    await stage(flow, "members")
    await member(flow)
    answer = await flow.get(LIST)
    assert sorted(slugs(answer)) == ["mitglieder", "oeffentlich"]
    assert answer.json()["price_label"] == "Mitgliederpreis"
    page = (await flow.get(f"{LIST}/mitglieder")).json()
    assert page["product"]["members_only"] is True and page["product"]["personalization"]["gamertag"] is True
    variant = page["variants"][0]
    # Mitglieder zahlen keinen Aufschlag; Farbe auf Deutsch.
    assert variant["price_cents"] == 2490 and variant["orderable"] is True and variant["color_label"] == "Schwarz"
    # Einkauf, Aufschlag und Printful gehen nie hinaus.
    for secret in ("markup_cents", "base_price_cents", "printful", "sku", "status", "visibility"):
        assert secret not in page["product"] and secret not in variant, secret


@pytest.mark.asyncio
async def test_stage_members_hides_the_shop_from_guests_and_players(flow):
    await catalog(flow)
    await stage(flow, "members")
    flow.act_as(None)
    assert (await flow.get(LIST)).status_code == 404
    flow.act_as(await flow.add_user(role="player", name="spieler"))
    assert (await flow.get(f"{LIST}/oeffentlich")).status_code == 404


@pytest.mark.asyncio
async def test_admins_in_the_test_stage_see_public_products_without_membership(flow):
    # „Nur Admins“: der Club-Admin darf den Shop sehen; Mitgliederprodukte erst mit eigener Mitgliedschaft - wie im
    # Warenkorb, der sie sonst ablehnt.
    await catalog(flow)
    await stage(flow, "admins")
    flow.act_as(await flow.add_user(role="club_admin", name="vorstand"))
    assert slugs(await flow.get(LIST)) == ["oeffentlich"]


@pytest.mark.asyncio
async def test_variants_without_stock_or_price_are_shown_but_not_orderable(flow):
    # Printful hat die Variante zuletzt nicht als lieferbar gemeldet (Fail-closed wie die Bestellung, #1709).
    item, variant = await product(flow, "ohne-lager", visibility="public")
    await flow.db.shop_products.update_one({"id": item["id"]}, {"$set": {"printful": {"product_id": 71}}})
    await flow.db.shop_printful_variants.insert_one({"provider": "printful", "variant_id": variant["id"],
                                                     "printful_variant_id": 4012, "in_stock": False})
    await stage(flow, "public")
    flow.act_as(None)
    page = (await flow.get(f"{LIST}/ohne-lager")).json()
    assert page["product"]["orderable"] is False and page["product"]["price_from_cents"] is None
    assert page["variants"][0]["orderable"] is False and page["variants"][0]["price_cents"] is None


@pytest.mark.asyncio
async def test_slugs_of_shop_pages_are_reserved(flow):
    from services import shop_catalog, shop_schema
    from services.shop_common import ShopError

    await shop_schema.apply(flow.db)
    for slug in ("kasse", "bestellung"):
        with pytest.raises(ShopError, match="Seite des Shops"):
            await shop_catalog.create_product(flow.db, {"slug": slug, "title": "Test", "base_price_cents": 990}, **BY)
