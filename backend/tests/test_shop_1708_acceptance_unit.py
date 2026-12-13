"""Die Tests aus #1708 (Ergänzung vom 15.10.2026) an einem Ort, über den Weg der Produktverwaltung (Schritt 3):
verschobene Ebene, zu niedrige Auflösung, fehlende Farbvariante, Druckflächenverletzung, weißes und schwarzes Logo
und dass eine alte Bestellung ihre Fassung behält.

Printful ist der Vertrags-Fake über den echten Adapter - kein echter Aufruf, keine echte Datei an Printful. Ob Printful
die Dateien als gültig annimmt, prüft erst das echte Konto (#1700). Designs, Produkte und Personen sind erfunden."""
import pathlib
import sys

import pytest
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from services import shop_catalog, shop_designs, shop_orders, shop_print_files, shop_products  # noqa: E402
from services.shop_common import ShopConflict, ShopError  # noqa: E402
from shop_testdata import publish_unchecked  # noqa: E402
from test_shop_products_unit import (  # noqa: E402,F401 - Fixtures und Helfer der Produktverwaltung
    BACK, BILLING, BY, GAMERTAG, LION, PLACEMENTS, SHIPPING, WHITE_M, check_item, configured, db, design, design_dir,
    fake, provider, variant_for)

# 1 cm bei den 150 DPI der Vorlage des Testshirts.
PX_PER_CM = 150 / 2.54


def motif_box(file_row: dict) -> tuple[int, int, int, int]:
    """Wo in der Druckdatei etwas Deckendes liegt (links, oben, rechts, unten)."""
    with Image.open(shop_designs._path_of(file_row["file_ref"])) as img:
        return img.getchannel("A").getbbox()


def center_pixel(file_row: dict, box: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    with Image.open(shop_designs._path_of(file_row["file_ref"])) as img:
        return img.convert("RGBA").getpixel(((box[0] + box[2]) // 2, (box[1] + box[3]) // 2))


@pytest.mark.asyncio
async def test_a_moved_layer_makes_a_new_file_with_the_motif_moved_by_exactly_that_much(db, provider):
    product = await configured(db, provider, accept=False)
    before = await shop_print_files.latest_base(db, product["id"], "front", "all", "Black")
    moved = [{"key": "front", "layers": [{**LION, "offset_x_cm": 2.0, "offset_y_cm": 1.0}, GAMERTAG]}, PLACEMENTS[1]]
    await shop_products.set_layout(db, product["id"], moved, included_placement="front", **BY)
    assert "Vorderseite / Schwarz: veraltet" in check_item(await shop_products.admin_view(db, product["id"]),
                                                           "files")["detail"]
    await shop_products.generate_print_files(db, product["id"], **BY)
    after = await shop_print_files.latest_base(db, product["id"], "front", "all", "Black")
    assert after["version"] == before["version"] + 1 and after["sha256"] != before["sha256"]
    assert after["layout_hash"] != before["layout_hash"]
    old_box, new_box = motif_box(before), motif_box(after)
    assert abs((new_box[0] - old_box[0]) - 2.0 * PX_PER_CM) <= 1, (old_box, new_box)
    assert abs((new_box[1] - old_box[1]) - 1.0 * PX_PER_CM) <= 1, (old_box, new_box)
    assert (new_box[2] - new_box[0], new_box[3] - new_box[1]) == (old_box[2] - old_box[0], old_box[3] - old_box[1])
    # Die Rückseite ist nicht betroffen: dieselbe Datei.
    back = await shop_print_files.latest_base(db, product["id"], "back", "all", "Black")
    assert back["version"] == 1


@pytest.mark.asyncio
async def test_too_little_resolution_is_refused_and_creates_no_file(db, provider):
    product = await configured(db, provider, accept=False, generate=False)
    await design(db, "klein", "back", [], width=300, height=300)
    await shop_products.set_layout(db, product["id"], [PLACEMENTS[0], {"key": "back", "layers": [
        {**BACK, "motif": {"key": "klein"}}]}], included_placement="front", **BY)
    result = await shop_products.generate_print_files(db, product["id"], **BY)
    refused = {(item["placement"], item["color"]) for item in result["failed"]}
    assert refused == {("back", "Black"), ("back", "White")}
    # 300 px auf 28 cm sind rund 27 DPI - weit unter 2/3 der 150 DPI der Vorlage.
    assert "Zu wenig Auflösung" in result["failed"][0]["detail"] and "DPI" in result["failed"][0]["detail"]
    assert await shop_print_files.latest_base(db, product["id"], "back", "all", "Black") is None
    with pytest.raises(ShopConflict):
        await shop_products.set_status(db, product["id"], "reviewed", **BY)


@pytest.mark.asyncio
async def test_a_missing_color_variant_blocks_review_and_orders(db, provider):
    """Für Weiß gibt es keine Rückseiten-Datei: die Prüfung nennt Fläche und Farbe, bestellen geht nicht."""
    product = await configured(db, provider, white_back=False, generate=False)
    files = check_item(await shop_products.admin_view(db, product["id"]), "files")
    assert files["ok"] is False and "Rückseite / Weiß: fehlt" in files["detail"]
    with pytest.raises(ShopConflict, match="Prüfung"):
        await shop_products.set_status(db, product["id"], "reviewed", **BY)
    await publish_unchecked(db, product["id"])
    white = await variant_for(db, product["id"], WHITE_M)
    with pytest.raises(ShopError):
        await shop_orders.place_order(
            db, user_id="konto-1", idempotency_key="bestellung-1708-a", buyer_kind="member",
            lines=[{"variant_id": white["id"], "quantity": 1, "gamertag": "Testlöwe"}], shipping_estimate_cents=490,
            billing_address=dict(BILLING), shipping_address=dict(SHIPPING), actor_id="konto-1")
    assert await db.shop_orders.count_documents({}) == 0
    # Eine Ausnahme für eine Farbe, die das Produkt nicht anbietet, lehnt das Speichern ab.
    with pytest.raises(ShopError):
        await shop_products.set_layout(db, product["id"], [{"key": "front", "layers": [
            {**LION, "motif": {"key": "loewe-weiss", "by_color": {"Pink": "loewe-schwarz"}}}]}],
            included_placement=None, **BY)


@pytest.mark.asyncio
async def test_a_layer_outside_the_print_area_or_its_safety_margin_is_refused(db, provider):
    product = await configured(db, provider, accept=False, generate=False)
    saved = (await shop_catalog.get_product(db, product["id"]))["placements"]
    for layer, words in (({**LION, "offset_x_cm": -10}, "ragt links"), ({**LION, "offset_y_cm": 40}, "ragt unten"),
                         ({**LION, "width_cm": 35}, None)):
        with pytest.raises(ShopError) as refused:
            await shop_products.set_layout(db, product["id"], [{"key": "front", "layers": [layer]}],
                                           included_placement=None, **BY)
        if words:
            assert words in str(refused.value) and "Zoll" in str(refused.value)
    assert (await shop_catalog.get_product(db, product["id"]))["placements"] == saved


@pytest.mark.asyncio
async def test_black_shirts_print_the_white_logo_and_white_shirts_the_dark_one(db, provider):
    product = await configured(db, provider, accept=False)
    black = await shop_print_files.latest_base(db, product["id"], "front", "all", "Black")
    white = await shop_print_files.latest_base(db, product["id"], "front", "all", "White")
    box = motif_box(black)
    assert motif_box(white) == box, "dieselbe Lage und Größe"
    on_black, on_white = center_pixel(black, box), center_pixel(white, box)
    assert on_black[3] == 255 and min(on_black[:3]) > 200, on_black
    assert on_white[3] == 255 and max(on_white[:3]) < 100, on_white
    sources = {(state["color"], layer["source"]["variant"])
               for row in (await shop_products.admin_view(db, product["id"]))["placements"] if row["key"] == "front"
               for state in row["files"] for layer in state["plan"]["layers"] if layer.get("source")}
    assert sources == {("Black", "dark"), ("White", "light")}


@pytest.mark.asyncio
async def test_an_old_order_keeps_its_files_after_the_layout_and_the_motif_change(db, provider):
    product = await configured(db, provider)
    await publish_unchecked(db, product["id"])
    white = await variant_for(db, product["id"], WHITE_M)
    order, _ = await shop_orders.place_order(
        db, user_id="konto-1", idempotency_key="bestellung-1708-b", buyer_kind="member",
        lines=[{"variant_id": white["id"], "quantity": 1, "gamertag": "Testlöwe"}], shipping_estimate_cents=490,
        billing_address=dict(BILLING), shipping_address=dict(SHIPPING), actor_id="konto-1")
    (item,) = await shop_orders.items_for(db, order["id"])
    frozen = {row["placement"]: (row["file_id"], row["version"], row["sha256"]) for row in item["print_files"]}
    designs = sorted((row["placement"], row["design_key"], row["variant"], row["version"]) for row in item["designs"])
    # Danach: neues Rückenmotiv, verschobener Löwe, neue Druckdateien.
    await db.shop_products.update_one({"id": product["id"]}, {"$set": {"status": "draft"}})
    await design(db, "ruecken-weiss", "back", ["Black"], width=3100, height=3100)
    product = await shop_catalog.get_product(db, product["id"])
    await shop_products.set_layout(db, product["id"], [{"key": "front", "layers": [{**LION, "offset_x_cm": 1.5},
                                                                                   GAMERTAG]}, PLACEMENTS[1]],
                                   included_placement="front", **BY)
    await shop_products.generate_print_files(db, product["id"], **BY)
    newest = await shop_print_files.latest_base(db, product["id"], "back", "all", "White")
    assert newest["version"] == 2, "die neue Fassung hat eine neue Datei"
    (again,) = await shop_orders.items_for(db, order["id"])
    assert {row["placement"]: (row["file_id"], row["version"], row["sha256"]) for row in again["print_files"]} == frozen
    assert sorted((row["placement"], row["design_key"], row["variant"], row["version"])
                  for row in again["designs"]) == designs
    # Die eingefrorenen Dateien liegen weiter auf der Platte.
    for file_id, _version, sha256 in frozen.values():
        row = await db.shop_print_files.find_one({"id": file_id}, {"_id": 0})
        assert row and row["sha256"] == sha256 and shop_designs._path_of(row["file_ref"]).exists()
