"""Galerie je Produkt (#1710) durch die echte Anwendung: eigene Fotos mit Bildprüfung, Alt-Text Pflicht, Farbe und
Ansicht, Freigabe, Reihenfolge, Titelbild, Löschen - nur Finanzen, alles im Protokoll, Käufer sehen nur Freigegebenes.
Erfundene Testdaten, synthetische Bilder, kein Printful."""
import pathlib
import sys
from io import BytesIO

import pytest
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_shop_admin_flow import REFUSED, people  # noqa: E402
import test_shop_mockups_flow as mockups_flow  # noqa: E402
from test_shop_mockups_flow import image_of  # noqa: E402
from test_shop_storefront_flow import product, stage  # noqa: E402

UPLOAD = "/api/admin/shop/product-images/upload"
# Dieselben Fixtures wie die Mockups: echte Anwendung, eigener Upload-Ordner je Test.
flow, upload_dir = mockups_flow.flow, mockups_flow.upload_dir


def photo(width: int = 1200, height: int = 900, fmt: str = "JPEG") -> bytes:
    out = BytesIO()
    img = Image.new("RGB", (width, height), (200, 160, 30))
    img.save(out, format=fmt, exif=Image.Exif()) if fmt == "JPEG" else img.save(out, format=fmt)
    return out.getvalue()


async def offered(flow, item: dict) -> None:
    await flow.db.shop_products.update_one({"id": item["id"]}, {"$set": {
        "offer": {"colors": ["Black", "White"], "sizes": ["M"]}, "placements": [{"key": "front"}, {"key": "back"}]}})


async def upload(flow, item: dict, **fields):
    data = fields.pop("data", None) or photo()
    form = {"product_id": item["id"], "alt": "Vereinsshirt vorne, getragen", **fields}
    return await flow.post(UPLOAD, data=form, files={"file": ("foto.jpg", data, "image/jpeg")})


@pytest.mark.asyncio
async def test_photos_need_an_alt_text_and_pass_the_image_check(flow):
    item, _ = await product(flow, "galerie", visibility="public")
    await offered(flow, item)
    who = await people(flow)
    flow.act_as(who["finanzen"])
    for alt in ("", "  ", "ab"):
        refused = await upload(flow, item, alt=alt)
        assert refused.status_code == 400 and "Alt-Text" in refused.json()["detail"], alt
    svg = await flow.post(UPLOAD, data={"product_id": item["id"], "alt": "Logo als SVG"},
                          files={"file": ("logo.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml")})
    assert svg.status_code == 400
    small = await upload(flow, item, data=photo(300, 300))
    assert small.status_code == 400 and "zu klein" in small.json()["detail"]
    wrong = await upload(flow, item, color="Rosa")
    assert wrong.status_code == 400 and "Farbe" in wrong.json()["detail"]
    assert await flow.db.shop_product_images.count_documents({}) == 0

    done = await upload(flow, item, color="Black", view="front")
    assert done.status_code == 200, done.text
    (image,) = done.json()["images"]
    assert image["source"] == "photo" and image["published"] is True and image["alt"] == "Vereinsshirt vorne, getragen"
    assert image["color_label"] == "Schwarz" and image["view"] == "front"
    stored = await flow.db.shop_product_images.find_one({}, {"_id": 0})
    from services import shop_mockups

    with Image.open(shop_mockups.path_of(stored["files"]["960"])) as webp:
        assert webp.format == "WEBP" and not webp.info.get("exif")
    log = await flow.db.audit_logs.find_one({"action": "shop.product.images"}, {"_id": 0})
    assert log["data"]["kind"] == "upload" and log["actor_id"] == who["finanzen"]["id"]


@pytest.mark.asyncio
async def test_alt_text_release_order_cover_and_delete(flow):
    item, _ = await product(flow, "galerie2", visibility="public")
    await offered(flow, item)
    mockup = await image_of(flow, item)
    who = await people(flow)
    flow.act_as(who["finanzen"])
    first = (await upload(flow, item)).json()["images"]
    photo_id = next(row["id"] for row in first if row["source"] == "photo")
    base = f"/api/admin/shop/products/{item['id']}/images"

    emptied = await flow.patch(f"{base}/{photo_id}", json={"alt": " "})
    assert emptied.status_code == 400 and "Alt-Text" in emptied.json()["detail"]
    moved = await flow.patch(f"{base}/{mockup['id']}", json={"color": "White"})
    assert moved.status_code == 400 and "Printful" in moved.json()["detail"]
    renamed = await flow.patch(f"{base}/{mockup['id']}", json={"alt": "Shirt schwarz, Löwe auf der Brust"})
    assert renamed.status_code == 200
    hidden = await flow.patch(f"{base}/{photo_id}", json={"published": False})
    assert hidden.status_code == 200
    unpublished_cover = await flow.post(f"{base}/{photo_id}/cover", json={})
    assert unpublished_cover.status_code == 400  # nicht freigegeben

    stale = await flow.put(f"{base}/order", json={"ids": [photo_id]})
    assert stale.status_code == 400
    ordered = await flow.put(f"{base}/order", json={"ids": [photo_id, mockup["id"]]})
    assert [row["id"] for row in ordered.json()["images"]] == [photo_id, mockup["id"]]
    await flow.patch(f"{base}/{photo_id}", json={"published": True})
    covered = await flow.post(f"{base}/{mockup['id']}/cover", json={})
    assert covered.json()["images"][0]["id"] == mockup["id"] and covered.json()["images"][0]["cover"] is True

    await stage(flow, "public")
    flow.act_as(None)
    page = (await flow.get("/api/shop/products/galerie2")).json()
    assert [row["id"] for row in page["images"]] == [mockup["id"], photo_id]
    assert page["images"][0]["alt"] == "Shirt schwarz, Löwe auf der Brust"

    flow.act_as(who["finanzen"])
    await flow.patch(f"{base}/{photo_id}", json={"published": False})
    flow.act_as(None)
    page = (await flow.get("/api/shop/products/galerie2")).json()
    assert [row["id"] for row in page["images"]] == [mockup["id"]]
    assert (await flow.get(f"/api/shop/products/galerie2/images/{photo_id}/480.webp")).status_code == 404

    flow.act_as(who["finanzen"])
    gone = await flow.delete(f"{base}/{photo_id}")
    assert gone.status_code == 200 and [row["id"] for row in gone.json()["images"]] == [mockup["id"]]
    kinds = [row["data"]["kind"] for row in await flow.db.audit_logs.find(
        {"action": "shop.product.images"}, {"_id": 0}).sort("created_at", 1).to_list(None)]
    assert kinds == ["upload", "update", "update", "order", "update", "cover", "update", "delete"]


@pytest.mark.asyncio
async def test_only_finance_changes_the_gallery(flow):
    item, _ = await product(flow, "galerie3", visibility="public")
    await offered(flow, item)
    stored = await image_of(flow, item)
    who = await people(flow)
    base = f"/api/admin/shop/products/{item['id']}/images"
    for name in REFUSED:
        flow.act_as(who[name])
        answers = [
            await upload(flow, item),
            await flow.patch(f"{base}/{stored['id']}", json={"published": False}),
            await flow.put(f"{base}/order", json={"ids": [stored["id"]]}),
            await flow.post(f"{base}/{stored['id']}/cover", json={}),
            await flow.delete(f"{base}/{stored['id']}"),
        ]
        assert [answer.status_code for answer in answers] == [403] * 5
    assert await flow.db.shop_product_images.count_documents({}) == 1
    assert await flow.db.audit_logs.count_documents({"action": "shop.product.images"}) == 0
