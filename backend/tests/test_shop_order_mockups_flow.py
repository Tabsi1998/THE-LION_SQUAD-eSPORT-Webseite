"""Mockup in der Einzelansicht der Bestellübersicht (#1723) durch die echte Anwendung (flow_harness): eine Position mit
Gamertag zeigt genau das Mockup, das der Käufer bestätigt hat; ohne Gamertag (oder wenn es nach der Aufbewahrung weg
ist) die Bilder des Produkts in der Farbe. Die Bilder bekommen nur Finanzen, und nur über die Bestellung, zu der sie
gehören.

Erfundene Testdaten, synthetische Bilder, kein Printful."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from test_shop_mockups_flow import image_of, png  # noqa: E402
from test_shop_order_overview_flow import BASE, catalog, order, people  # noqa: E402


@pytest.fixture(autouse=True)
def upload_dir(monkeypatch, tmp_path):
    import storage

    monkeypatch.setattr(storage, "UPLOAD_DIR", tmp_path)
    return tmp_path


@pytest_asyncio.fixture
async def flow():
    from services import shop_schema

    instance, shutdown = make_flow()
    try:
        await shop_schema.apply(instance.db)
        yield instance
    finally:
        await shutdown()


async def gamertag_mockup(flow, *, order_id: str | None, variant_id: str, gamertag: str) -> dict:
    """Ein fertiges Gamertag-Mockup, wie es die Kasse beim Bestellen der Bestellung zuordnet."""
    from models import new_id, now_utc
    from services import shop_buyer_mockups, shop_mockups

    sizes, width, height = shop_mockups.render_sizes(png())
    fingerprint = "a" * 32
    doc = {"id": new_id(), "user_id": "konto-test", "product_id": "p", "variant_id": variant_id, "state": "done",
           "key": shop_buyer_mockups.line_key(variant_id, gamertag, fingerprint), "fingerprint": fingerprint,
           "views": [{"view": "front", "files": shop_mockups.store_sizes(sizes), "width": width, "height": height}],
           "created_at": now_utc().isoformat(), "order_id": order_id}
    await flow.db.shop_buyer_mockups.insert_one(dict(doc))
    return doc


async def setup(flow) -> dict:
    who = await people(flow)
    shop = await catalog(flow)
    shirt = shop["shirt"]
    await flow.db.shop_variants.update_one({"id": shirt["variant"]}, {"$set": {"color": "Black"}})
    personal = await order(flow, shirt["variant"], "0001")
    plain = await order(flow, shirt["variant"], "0002")
    await flow.db.shop_order_items.update_one({"order_id": personal["id"]}, {"$set": {"gamertag": "TestTag"}})
    standard = await image_of(flow, {"id": shirt["product"], "title": "Shirt"})
    other_color = await image_of(flow, {"id": shirt["product"], "title": "Shirt"}, view="back")
    await flow.db.shop_product_images.update_one({"id": other_color["id"]}, {"$set": {"color": "White"}})
    mine = await gamertag_mockup(flow, order_id=personal["id"], variant_id=shirt["variant"], gamertag="TestTag")
    # Ein Mockup mit anderem Namen derselben Variante (etwa ein früherer Versuch) gehört nicht zu dieser Position.
    await gamertag_mockup(flow, order_id=personal["id"], variant_id=shirt["variant"], gamertag="AndererTag")
    return {"who": who, "personal": personal, "plain": plain, "standard": standard, "mine": mine}


@pytest.mark.asyncio
async def test_detail_shows_the_confirmed_gamertag_mockup_or_the_product_images(flow):
    data = await setup(flow)
    flow.act_as(data["who"]["finanzen"])

    (item,) = (await flow.get(f"{BASE}/orders/{data['personal']['id']}")).json()["items"]
    assert item["mockup"]["kind"] == "gamertag"
    (view,) = item["mockup"]["views"]
    assert view["src"] == f"{BASE}/orders/{data['personal']['id']}/mockups/{data['mine']['id']}/front/960.webp"
    answer = await flow.get(view["src"])
    assert answer.status_code == 200 and answer.headers["content-type"] == "image/webp"
    assert "no-store" in answer.headers["cache-control"] and answer.headers["x-content-type-options"] == "nosniff"

    (item,) = (await flow.get(f"{BASE}/orders/{data['plain']['id']}")).json()["items"]
    assert item["mockup"]["kind"] == "standard" and item["mockup"]["gamertag_missing"] is False
    # Nur die Farbe der Variante, über die Bildadresse des Admins.
    assert [row["id"] for row in item["mockup"]["views"]] == [data["standard"]["id"]]
    assert (await flow.get(item["mockup"]["views"][0]["src"])).status_code == 200


@pytest.mark.asyncio
async def test_a_deleted_gamertag_mockup_falls_back_to_the_product_images_and_says_so(flow):
    data = await setup(flow)
    await flow.db.shop_buyer_mockups.delete_many({})
    flow.act_as(data["who"]["finanzen"])
    (item,) = (await flow.get(f"{BASE}/orders/{data['personal']['id']}")).json()["items"]
    assert item["mockup"]["kind"] == "standard" and item["mockup"]["gamertag_missing"] is True
    await flow.db.shop_product_images.delete_many({})
    (item,) = (await flow.get(f"{BASE}/orders/{data['personal']['id']}")).json()["items"]
    assert item["mockup"] == {"kind": "none", "views": [], "gamertag_missing": True}
    (item,) = (await flow.get(f"{BASE}/orders/{data['plain']['id']}")).json()["items"]
    assert item["mockup"] is None


@pytest.mark.asyncio
async def test_mockup_pictures_only_for_finance_and_only_through_their_order(flow):
    data = await setup(flow)
    url = f"{BASE}/orders/{data['personal']['id']}/mockups/{data['mine']['id']}/front/480.webp"
    for role in ("spieler", "turnierleitung"):
        flow.act_as(data["who"][role])
        assert (await flow.get(url)).status_code == 403
    flow.act_as(None)
    assert (await flow.get(url)).status_code == 401
    flow.act_as(data["who"]["finanzen"])
    assert (await flow.get(url)).status_code == 200
    # Über eine fremde Bestellung, eine andere Ansicht oder Breite: nicht gefunden.
    for wrong in (f"{BASE}/orders/{data['plain']['id']}/mockups/{data['mine']['id']}/front/480.webp",
                  f"{BASE}/orders/{data['personal']['id']}/mockups/{data['mine']['id']}/back/480.webp",
                  f"{BASE}/orders/{data['personal']['id']}/mockups/{data['mine']['id']}/front/481.webp",
                  f"{BASE}/orders/{data['personal']['id']}/mockups/{data['mine']['id']}/front/480.png"):
        assert (await flow.get(wrong)).status_code == 404
