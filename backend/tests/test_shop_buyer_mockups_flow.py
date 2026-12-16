"""Gamertag-Mockup in der Kasse (#1710) durch die echte Anwendung (flow_harness): ohne Anmeldung 401, ohne Shop-Zugang
404; ist keine Vorschau möglich, bestellt die Kasse nicht; ein Bild bekommt nur das Konto, dem es gehört; das Anfordern
ist je Konto gedrosselt.

Erfundene Testdaten, synthetische Bilder, kein Printful."""
import pathlib
import sys
from io import BytesIO

import pytest
import pytest_asyncio
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from test_shop_checkout_flow import CART, CHECKOUT, ORDERS, QUOTE, SHIPPING, fill_cart, member, order_body, shop  # noqa: E402,E501

MOCKUPS = "/api/shop/checkout/mockups"


@pytest.fixture(autouse=True)
def upload_dir(monkeypatch, tmp_path):
    import storage

    monkeypatch.setattr(storage, "UPLOAD_DIR", tmp_path)
    return tmp_path


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def done_mockup(flow, user: dict) -> dict:
    """Ein fertiges Gamertag-Mockup, abgelegt wie nach einem Auftrag (WebP je Breite)."""
    from models import new_id, now_utc
    from services import shop_mockups

    out = BytesIO()
    Image.new("RGB", (800, 800), (20, 20, 20)).save(out, format="PNG")
    sizes, width, height = shop_mockups.render_sizes(out.getvalue())
    doc = {"id": new_id(), "user_id": user["id"], "key": "k" * 32, "product_id": "p", "variant_id": "v",
           "state": "done", "views": [{"view": "front", "files": shop_mockups.store_sizes(sizes), "width": width,
                                       "height": height}], "created_at": now_utc().isoformat(), "order_id": None}
    await flow.db.shop_buyer_mockups.insert_one(dict(doc))
    return doc


@pytest.mark.asyncio
async def test_guests_get_401_and_people_without_shop_access_get_404(flow):
    await shop(flow)
    flow.act_as(None)
    for method in ("get", "post"):
        assert (await getattr(flow, method)(MOCKUPS)).status_code == 401
    flow.act_as(await flow.add_user(role="player", name="kein-mitglied"))
    for method in ("get", "post"):
        assert (await getattr(flow, method)(MOCKUPS)).status_code == 404


@pytest.mark.asyncio
async def test_without_a_possible_preview_the_checkout_does_not_order(flow):
    # Das Testprodukt hat keine Druckflächen bei Printful - eine Vorschau mit Gamertag ist nicht möglich.
    product, variant = await shop(flow)
    await member(flow)
    await fill_cart(flow, variant)
    overview = (await flow.get(CHECKOUT)).json()
    assert overview["mockup_positions"] == [1]
    asked = await flow.post(MOCKUPS)
    assert asked.status_code == 200, asked.text
    (row,) = asked.json()["items"]
    assert row["state"] == "unavailable" and product["title"] in row["detail"] and asked.json()["ready"] is False
    assert (await flow.post(QUOTE, json={"shipping_address": dict(SHIPPING)})).status_code == 200
    refused = await flow.post(ORDERS, json=order_body())
    assert refused.status_code == 400 and "keine Vorschau mit Gamertag möglich" in refused.json()["detail"]
    assert await flow.db.shop_orders.count_documents({}) == 0
    assert (await flow.get(CART)).json()["items"]  # der Warenkorb bleibt


@pytest.mark.asyncio
async def test_a_mockup_picture_only_reaches_its_own_account(flow):
    await shop(flow)
    owner = await member(flow, name="besitzer")
    doc = await done_mockup(flow, owner)
    url = f"{MOCKUPS}/{doc['id']}/front/480.webp"
    answer = await flow.get(url)
    assert answer.status_code == 200 and answer.headers["content-type"] == "image/webp"
    assert answer.headers["x-content-type-options"] == "nosniff" and "no-store" in answer.headers["cache-control"]
    for wrong in (f"{MOCKUPS}/{doc['id']}/back/480.webp", f"{MOCKUPS}/{doc['id']}/front/481.webp",
                  f"{MOCKUPS}/{doc['id']}/front/480.png"):
        assert (await flow.get(wrong)).status_code == 404
    await member(flow, name="jemand-anderes")
    assert (await flow.get(url)).status_code == 404
    flow.act_as(None)
    assert (await flow.get(url)).status_code == 401


@pytest.mark.asyncio
async def test_requesting_mockups_is_rate_limited_per_account(flow, monkeypatch, still_rate_limit_clock):
    # Überlastung (Bedrohungsmodell #1729): jedes Anfordern kann bis zu Printful gehen - je Konto knapp gedrosselt.
    from routes import shop_buyer_routes

    monkeypatch.setattr(shop_buyer_routes, "LIMITS", {**shop_buyer_routes.LIMITS, "mockup": (2, 300)})
    _product, variant = await shop(flow)
    await member(flow)
    await fill_cart(flow, variant)
    for _ in range(2):
        assert (await flow.post(MOCKUPS)).status_code == 200
    assert (await flow.post(MOCKUPS)).status_code == 429
    await member(flow, name="zweites-mitglied")  # ein anderes Konto hat sein eigenes Kontingent
    assert (await flow.post(MOCKUPS)).status_code == 200
