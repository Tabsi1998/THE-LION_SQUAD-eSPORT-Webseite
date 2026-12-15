"""Shop-Übersicht nach dem Entwurf (#3100): Art für die Filter-Chips, zweites Bild für die Karte, Vorschau aus dem
Zwischenspeicher. Erfundene Testdaten."""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from services import shop_storefront  # noqa: E402


@pytest.mark.parametrize("printful, title, key", [
    ({"type": "T-SHIRT", "name": "Unisex Staple T-Shirt"}, "Vereinsmitgliedershirt", "shirts"),
    ({"type": "CUT-SEW", "name": "All-Over Print Jersey"}, "Pro-Trikot", "trikots"),
    ({"name": "Unisex Hoodie"}, "Squad Hoodie", "hoodies"),
    ({"type": "HAT", "name": "Snapback"}, "Kappe", "accessoires"),
    (None, "Vereinstrikot 2027", "trikots"),
])
def test_category_comes_from_printful_type_name_or_title(printful, title, key):
    product = {"title": title, **({"printful": printful} if printful else {})}
    assert shop_storefront.category(product)["key"] == key


def test_hover_image_prefers_the_back_in_the_cover_colour():
    front = {"id": "1", "view": "front", "color": "Black"}
    back_white = {"id": "2", "view": "back", "color": "White"}
    back_black = {"id": "3", "view": "back", "color": "Black"}
    detail = {"id": "4", "view": "front", "color": "White"}
    assert shop_storefront._hover_image([front, back_white, back_black])["id"] == "3"
    assert shop_storefront._hover_image([front, back_white])["id"] == "2"
    assert shop_storefront._hover_image([front, detail])["id"] == "4"
    assert shop_storefront._hover_image([front]) is None


@pytest.mark.asyncio
async def test_preview_is_drawn_once_for_the_same_print(monkeypatch):
    calls = []

    async def draw(_db, product, *, placement, color, texts):
        calls.append((placement, color, dict(texts)))
        return f"png-{len(calls)}".encode()

    async def member(_db, _user):
        return "member"

    async def areas(_db, _product):
        return [{"key": "back", "label": "Rückseite", "gamertag": False, "number": False}]

    class Products:
        async def find_one(self, *_args, **_kwargs):
            return {"id": "p-1", "slug": "shirt", "status": "active", "visibility": "public", "version": 3,
                    "updated_at": "2026-12-01T10:00:00+00:00"}

    class Db:
        shop_products = Products()

    monkeypatch.setattr(shop_storefront.shop_print_files, "preview_png", draw)
    monkeypatch.setattr(shop_storefront, "buyer_kind", member)
    monkeypatch.setattr(shop_storefront, "_text_areas", areas)
    shop_storefront._PREVIEWS.clear()
    first = await shop_storefront.preview(Db(), {"id": "u-1"}, "shirt", placement="back", color="Black", gamertag=None)
    again = await shop_storefront.preview(Db(), {"id": "u-1"}, "shirt", placement="back", color="Black", gamertag=None)
    other = await shop_storefront.preview(Db(), {"id": "u-1"}, "shirt", placement="back", color="White", gamertag=None)
    assert first == again == b"png-1" and other == b"png-2" and len(calls) == 2
    shop_storefront._PREVIEWS.clear()
