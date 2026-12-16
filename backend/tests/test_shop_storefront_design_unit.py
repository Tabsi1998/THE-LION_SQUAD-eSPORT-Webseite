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


# Vorschau im Browser (#3133, Hinweis aus der QA zu #3108): der Browser merkt sich gezeichnete Bilder je Seite. Damit
# nach einem Kontowechsel oder einer Produktänderung kein altes Bild kommt, gibt die Produktseite einen Stempel mit:
# Konto, Produktstand und gedruckte Vereinsnummer - als Prüfsumme, die Nummer steht nicht im Klartext darin.
PRODUCT = {"id": "p-1", "version": 3, "updated_at": "2026-12-01T10:00:00+00:00"}


def test_preview_stamp_changes_with_account_product_state_and_number():
    stamp = shop_storefront.preview_stamp({"id": "u-1"}, PRODUCT, "7")
    assert stamp == shop_storefront.preview_stamp({"id": "u-1"}, dict(PRODUCT), "7")
    assert stamp != shop_storefront.preview_stamp({"id": "u-2"}, PRODUCT, "7")
    assert stamp != shop_storefront.preview_stamp({"id": "u-1"}, {**PRODUCT, "updated_at": "2026-12-02T08:00:00+00:00"}, "7")
    assert stamp != shop_storefront.preview_stamp({"id": "u-1"}, {**PRODUCT, "version": 4}, "7")
    assert stamp != shop_storefront.preview_stamp({"id": "u-1"}, PRODUCT, "8")
    assert stamp != shop_storefront.preview_stamp({"id": "u-1"}, PRODUCT, None)
    assert len(stamp) == 16 and int(stamp, 16) >= 0, "nur eine Prüfsumme, nie die Nummer selbst"


@pytest.mark.asyncio
async def test_product_page_gives_members_a_preview_stamp_and_guests_none(monkeypatch):
    numbers = []

    async def areas(_db, _product):
        return [{"key": "back", "label": "Rückseite", "gamertag": False, "number": True}]

    async def number(_db, user_id):
        numbers.append(user_id)
        return "7"

    async def gamertag(_db, _user):
        return None

    from services import jersey_numbers

    monkeypatch.setattr(shop_storefront, "_text_areas", areas)
    monkeypatch.setattr(shop_storefront, "profile_gamertag", gamertag)
    monkeypatch.setattr(jersey_numbers, "print_number", number)
    member = await shop_storefront._personal(None, {"id": "u-1"}, PRODUCT, shop_storefront.MEMBER)
    assert member["preview_stamp"] == shop_storefront.preview_stamp({"id": "u-1"}, PRODUCT, "7") and numbers == ["u-1"]
    guest = await shop_storefront._personal(None, None, PRODUCT, "guest")
    assert guest["preview_stamp"] is None
