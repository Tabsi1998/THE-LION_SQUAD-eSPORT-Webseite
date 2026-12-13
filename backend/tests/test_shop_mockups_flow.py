"""Mockups und Produktbilder (#1710) durch die echte Anwendung (flow_harness): nur Finanzen erreichen die Admin-Routen,
Käufer bekommen nur freigegebene Bilder von Produkten, die sie sehen dürfen - Bilder von Mitgliederprodukten nie für
Gäste. Erfundene Testdaten, synthetische Bilder, kein Printful."""
import pathlib
import sys
from io import BytesIO

import pytest
import pytest_asyncio
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from test_shop_admin_flow import ALLOWED, REFUSED, people, without_second_factor  # noqa: E402
from test_shop_storefront_flow import member, product, stage  # noqa: E402


@pytest.fixture(autouse=True)
def upload_dir(monkeypatch, tmp_path):
    import storage

    monkeypatch.setattr(storage, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(storage, "SHOP_DESIGN_DIR", tmp_path / "shop-designs")
    return tmp_path


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def png() -> bytes:
    out = BytesIO()
    Image.new("RGB", (1000, 1000), (30, 30, 30)).save(out, format="PNG")
    return out.getvalue()


async def image_of(flow, item: dict, *, published: bool = True, superseded: bool = False, view: str = "front") -> dict:
    """Ein Bild wie nach einem fertigen Mockup-Auftrag - über denselben Weg abgelegt (WebP je Breite)."""
    from models import new_id, now_utc
    from services import shop_mockups

    sizes, width, height = shop_mockups.render_sizes(png())
    row = {"id": new_id(), "product_id": item["id"], "source": "mockup", "color": "Black", "color_key": "black",
           "view": view, "alt": f"{item['title']} in Schwarz, Ansicht vorne", "position": 0, "cover": False,
           "published": published, "fingerprint": "f" * 32, "files": shop_mockups.store_sizes(sizes), "width": width,
           "height": height, "created_at": now_utc().isoformat(),
           "superseded_at": now_utc().isoformat() if superseded else None}
    await flow.db.shop_product_images.insert_one(dict(row))
    return row


@pytest.mark.asyncio
async def test_buyers_get_released_images_and_member_product_images_never_reach_guests(flow):
    public, _ = await product(flow, "oeffentlich", visibility="public")
    members, _ = await product(flow, "mitglieder", visibility="members", personalization="gamertag")
    shown = await image_of(flow, public)
    hidden = await image_of(flow, public, published=False, view="back")
    replaced = await image_of(flow, public, superseded=True, view="left")
    member_image = await image_of(flow, members)
    await stage(flow, "public")

    flow.act_as(None)
    listed = (await flow.get("/api/shop/products")).json()["products"]
    (row,) = listed
    assert row["image"]["id"] == shown["id"] and row["image"]["cover"] is True and row["image"]["alt"]
    page = (await flow.get("/api/shop/products/oeffentlich")).json()
    assert [image["id"] for image in page["images"]] == [shown["id"]]
    image = page["images"][0]
    assert image["src"].endswith("/960.webp") and "480w" in image["srcset"] and "1000w" in image["srcset"]
    answer = await flow.get(image["src"])
    assert answer.status_code == 200 and answer.headers["content-type"] == "image/webp"
    assert answer.headers["x-content-type-options"] == "nosniff"
    for other in (hidden, replaced):
        assert (await flow.get(f"/api/shop/products/oeffentlich/images/{other['id']}/480.webp")).status_code == 404
    # Ein Bild eines anderen Produkts über diese Adresse: 404.
    assert (await flow.get(f"/api/shop/products/oeffentlich/images/{member_image['id']}/480.webp")).status_code == 404
    guest = await flow.get(f"/api/shop/products/mitglieder/images/{member_image['id']}/480.webp")
    assert guest.status_code == 404
    for name in ("481.webp", "480.png", "..%2F480.webp"):
        assert (await flow.get(f"/api/shop/products/oeffentlich/images/{shown['id']}/{name}")).status_code == 404

    await member(flow)
    seen = await flow.get(f"/api/shop/products/mitglieder/images/{member_image['id']}/480.webp")
    assert seen.status_code == 200
    # Shop aus: auch die Bilder sind weg.
    await stage(flow, "off")
    assert (await flow.get(f"/api/shop/products/mitglieder/images/{member_image['id']}/480.webp")).status_code == 404


@pytest.mark.asyncio
async def test_only_finance_with_second_factor_reaches_the_mockup_routes(flow):
    item, _ = await product(flow, "admin-bild", visibility="public")
    stored = await image_of(flow, item, published=False)
    who = await people(flow)
    base = f"/api/admin/shop/products/{item['id']}"
    routes = [("get", f"{base}/mockups", None), ("post", f"{base}/mockups", {"force": False}),
              ("get", f"{base}/images/{stored['id']}/480.webp", None)]
    for name in REFUSED:
        flow.act_as(who[name])
        for method, url, body in routes:
            answer = await getattr(flow, method)(url, **({"json": body} if body is not None else {}))
            assert answer.status_code == 403, (name, url)
    for name in ALLOWED:
        flow.act_as(without_second_factor(who[name]))
        for method, url, body in routes:
            answer = await getattr(flow, method)(url, **({"json": body} if body is not None else {}))
            assert answer.status_code == 403, (name, url)
    flow.act_as(who["finanzen"])
    overview = await flow.get(f"{base}/mockups")
    assert overview.status_code == 200, overview.text
    assert [image["id"] for image in overview.json()["images"]] == [stored["id"]]
    assert overview.json()["images"][0]["published"] is False
    assert (await flow.get(f"{base}/images/{stored['id']}/480.webp")).status_code == 200
    # Ohne Printful-Produkt gibt es nichts zu erzeugen - klare Meldung, kein Auftrag.
    refused = await flow.post(f"{base}/mockups", json={})
    assert refused.status_code == 400 and "Printful-Produkt" in refused.json()["detail"]
    assert await flow.db.shop_mockup_jobs.count_documents({}) == 0
    assert (await flow.get("/api/admin/shop/products/gibt-es-nicht/mockups")).status_code == 404
