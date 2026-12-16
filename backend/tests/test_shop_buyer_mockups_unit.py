"""Gamertag-Mockup in der Kasse (#1710, #1711) gegen den Printful-Fake: mit dem eigenen Namen und der eigenen
Variante, über die gemeinsame gedrosselte Warteschlange (Käufer zuerst), ohne fertiges Mockup keine Bestellung, nach
dem Auftrag kein Gamertag-Text und keine Druckdatei mehr, Deckel je Käufer, Löschen und Aufräumen.

Erfundene Testdaten, synthetische Bilder, kein echtes Printful."""
import pathlib
import sys
from datetime import timedelta

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from models import now_utc  # noqa: E402
from services import shop_buyer_mockups as buyer_mockups  # noqa: E402
from services import shop_catalog, shop_mockups, shop_products  # noqa: E402
import test_shop_mockups_unit as mockups  # noqa: E402
import test_shop_products_unit as products  # noqa: E402
from test_shop_products_unit import BACK, BLACK_M, BY, GAMERTAG, LION  # noqa: E402

db, fake, provider, design_dir = products.db, products.fake, products.provider, products.design_dir
images = mockups.images  # Bilder von Printful über einen eigenen Transport, öffentliche Adresse gesetzt

BUYER = {"id": "kaeufer-test-1"}
OTHER = {"id": "kaeufer-test-2"}


async def cart_row(database, product, *, color="Black", size="M", gamertag="Testlöwe", position=1) -> dict:
    """Eine Warenkorbzeile, wie ``shop_cart.view`` sie liefert."""
    (variant,) = [row for row in await shop_catalog.variants_of(database, product["id"])
                  if row.get("color") == color and row.get("size") == size]
    return {"position": position, "orderable": True, "gamertag": gamertag, "product_id": product["id"],
            "variant_id": variant["id"], "product_title": product.get("title"), "variant_label": variant.get("label")}


async def run(database, client, *, ticks=1, now=None):
    for _ in range(ticks):
        await buyer_mockups.process(database, client, now=now or now_utc())


@pytest.mark.asyncio
async def test_the_buyer_gets_a_mockup_with_the_own_gamertag_and_then_may_order(db, provider, fake, images):
    product = await mockups.ready(db, provider)
    items = [await cart_row(db, product)]
    assert await buyer_mockups.missing_for_order(db, BUYER, items) == buyer_mockups.ASK
    state = await buyer_mockups.request(db, BUYER, items)
    assert [row["state"] for row in state["items"]] == ["queued"] and state["pending"] is True
    assert await buyer_mockups.missing_for_order(db, BUYER, items) == buyer_mockups.WAIT
    assert fake.calls_to("createMockupGeneratorTasks") == []  # erst der Job fragt Printful
    await run(db, provider)
    # Gesendet: genau die Variante aus dem Warenkorb, die Druckdatei mit dem Namen gehört dem Käufer.
    (call,) = fake.calls_to("createMockupGeneratorTasks")
    (item,) = call["body"]["products"]
    assert item["catalog_variant_ids"] == [BLACK_M]
    await run(db, provider)
    state = await buyer_mockups.status(db, BUYER, items)
    (row,) = state["items"]
    assert row["state"] == "done" and state["ready"] is True, row
    assert {image["view"] for image in row["images"]} == {"front", "back"}
    assert all(image["src"].startswith("/api/shop/checkout/mockups/") and "480w" in image["srcset"]
               and "Gamertag" in image["alt"] for image in row["images"])
    assert await buyer_mockups.missing_for_order(db, BUYER, items) is None
    stored = await db.shop_buyer_mockups.find_one({}, {"_id": 0})
    assert "gamertag" not in stored and stored["user_id"] == BUYER["id"]  # der Text ist weg, der Schlüssel bleibt
    assert await db.shop_print_files.count_documents({"user_id": BUYER["id"]}) == 0
    assert await db.shop_gamertag_files.count_documents({"user_id": BUYER["id"]}) == 0
    # Nur das eigene Konto bekommt die Datei.
    (front,) = [image for image in row["images"] if image["view"] == "front"]
    mockup_id = front["src"].split("/")[5]
    assert await buyer_mockups.file_for(db, BUYER, mockup_id, "front", "480.webp") is not None
    assert await buyer_mockups.file_for(db, OTHER, mockup_id, "front", "480.webp") is None
    assert await buyer_mockups.file_for(db, BUYER, mockup_id, "front", "481.webp") is None
    # Ein zweites Anfordern schickt nichts Neues.
    await buyer_mockups.request(db, BUYER, items)
    await run(db, provider)
    assert len(fake.calls_to("createMockupGeneratorTasks")) == 1


@pytest.mark.asyncio
async def test_another_gamertag_or_a_changed_layout_needs_a_new_mockup(db, provider, fake, images):
    product = await mockups.ready(db, provider)
    items = [await cart_row(db, product)]
    await buyer_mockups.request(db, BUYER, items)
    await run(db, provider, ticks=2)
    assert await buyer_mockups.missing_for_order(db, BUYER, items) is None
    renamed = [await cart_row(db, product, gamertag="Andere Löwin")]
    assert await buyer_mockups.missing_for_order(db, BUYER, renamed) == buyer_mockups.ASK
    bigger = {**LION, "width_cm": 10.0}  # größerer Löwe vorne: anderer Aufbau
    await shop_products.set_layout(db, product["id"], [{"key": "front", "layers": [bigger, GAMERTAG]},
                                                       {"key": "back", "layers": [BACK]}],
                                   included_placement="front", **BY)
    await shop_products.generate_print_files(db, product["id"], **BY)
    assert await buyer_mockups.missing_for_order(db, BUYER, items) == buyer_mockups.ASK


@pytest.mark.asyncio
async def test_a_slow_provider_keeps_the_order_waiting(db, provider, fake, images):
    fake.mockup_polls = 4
    product = await mockups.ready(db, provider)
    items = [await cart_row(db, product)]
    await buyer_mockups.request(db, BUYER, items)
    await run(db, provider, ticks=3)
    assert (await buyer_mockups.status(db, BUYER, items))["items"][0]["state"] == "submitted"
    assert await buyer_mockups.missing_for_order(db, BUYER, items) == buyer_mockups.WAIT
    await run(db, provider, ticks=2)
    assert await buyer_mockups.missing_for_order(db, BUYER, items) is None


@pytest.mark.asyncio
async def test_buyers_go_first_and_share_the_limit_with_the_product_mockups(db, provider, fake, images, monkeypatch):
    monkeypatch.setenv("SHOP_MOCKUP_TASKS_PER_MINUTE", "1")
    product = await mockups.ready(db, provider)
    await shop_mockups.enqueue(db, product["id"], colors=["White"], **BY)
    items = [await cart_row(db, product)]
    await buyer_mockups.request(db, BUYER, items)
    start = now_utc()
    await buyer_mockups.process(db, provider, now=start)
    await shop_mockups.process(db, provider, now=start)
    # Eine Aufgabe je Minute: die des Käufers; das Produkt-Mockup wartet.
    assert len(fake.calls_to("createMockupGeneratorTasks")) == 1
    assert (await db.shop_mockup_jobs.find_one({}, {"_id": 0}))["state"] == "queued"
    await buyer_mockups.process(db, provider, now=start + timedelta(seconds=61))
    await shop_mockups.process(db, provider, now=start + timedelta(seconds=61))
    assert len(fake.calls_to("createMockupGeneratorTasks")) == 2
    assert await buyer_mockups.missing_for_order(db, BUYER, items) is None


@pytest.mark.asyncio
async def test_a_failed_mockup_blocks_the_order_until_a_new_one_is_ready(db, provider, fake, images):
    product = await mockups.ready(db, provider)
    items = [await cart_row(db, product)]
    await buyer_mockups.request(db, BUYER, items)
    fake.fail(502, operation="createMockupGeneratorTasks", times=shop_mockups.MAX_ATTEMPTS)
    moment = now_utc()
    for _ in range(shop_mockups.MAX_ATTEMPTS):
        await run(db, provider, now=moment)
        moment += timedelta(hours=1)
    message = await buyer_mockups.missing_for_order(db, BUYER, items)
    assert message == buyer_mockups.FAILED.format(title=product["title"])
    assert (await buyer_mockups.status(db, BUYER, items))["items"][0]["state"] == "failed"
    assert await db.shop_print_files.count_documents({"user_id": BUYER["id"]}) == 0
    # Noch einmal anfordern: ein neuer Auftrag, der diesmal klappt.
    state = await buyer_mockups.request(db, BUYER, items)
    assert state["items"][0]["state"] == "queued"
    await run(db, provider, ticks=2, now=moment)
    assert await buyer_mockups.missing_for_order(db, BUYER, items) is None


@pytest.mark.asyncio
async def test_without_a_possible_preview_the_order_is_blocked(db, provider):
    product = await mockups.ready(db, provider, generate=False)  # Druckdateien fehlen
    items = [await cart_row(db, product)]
    state = await buyer_mockups.request(db, BUYER, items)
    assert state["items"][0]["state"] == "unavailable" and state["ready"] is False
    assert await db.shop_buyer_mockups.count_documents({}) == 0
    assert await buyer_mockups.missing_for_order(db, BUYER, items) == buyer_mockups.UNAVAILABLE.format(
        title=product["title"])
    # Positionen ohne Gamertag brauchen kein Mockup.
    assert await buyer_mockups.missing_for_order(db, BUYER, [{**items[0], "gamertag": None}]) is None


@pytest.mark.asyncio
async def test_each_buyer_has_at_most_a_few_open_requests(db, provider, monkeypatch):
    monkeypatch.setattr(buyer_mockups, "OPEN_PER_BUYER", 2)
    product = await mockups.ready(db, provider)
    rows = [await cart_row(db, product, gamertag=f"Löwe {index}", position=index) for index in (1, 2, 3)]
    with pytest.raises(buyer_mockups.ShopError) as refused:
        await buyer_mockups.request(db, BUYER, rows)
    assert str(refused.value) == buyer_mockups.TOO_MANY
    assert await db.shop_buyer_mockups.count_documents({"user_id": BUYER["id"]}) == 2
    # Ein anderer Käufer hat sein eigenes Kontingent.
    await buyer_mockups.request(db, OTHER, rows[:1])
    assert await db.shop_buyer_mockups.count_documents({"user_id": OTHER["id"]}) == 1


@pytest.mark.asyncio
async def test_erasure_and_purge_remove_pictures_and_rows(db, provider, fake, images):
    product = await mockups.ready(db, provider)
    items = [await cart_row(db, product)]
    await buyer_mockups.request(db, BUYER, items)
    await buyer_mockups.request(db, OTHER, items)
    await run(db, provider, ticks=2)
    ordered = await db.shop_buyer_mockups.find_one({"user_id": OTHER["id"]}, {"_id": 0})
    assert await buyer_mockups.mark_ordered(db, OTHER["id"], items, "bestellung-test-1") == 1
    paths = [shop_mockups.path_of(ref) for doc in await db.shop_buyer_mockups.find({}, {"_id": 0}).to_list(None)
             for view in doc["views"] for ref in view["files"].values()]
    assert paths and all(path.is_file() for path in paths)
    # Ohne Bestellung nach zwei Tagen weg; das bestellte bleibt, solange die Bestellung läuft.
    await db.shop_orders.insert_one({"id": "bestellung-test-1", "status": "paid",
                                     "status_changed_at": now_utc().isoformat()})
    totals = await buyer_mockups.purge(db, now=now_utc() + timedelta(days=3))
    assert totals["unordered"] == 1 and totals["ordered"] == 0
    left = await db.shop_buyer_mockups.find({}, {"_id": 0}).to_list(None)
    assert [doc["id"] for doc in left] == [ordered["id"]]
    # Die Kontolöschung nimmt auch das bestellte mit.
    assert await buyer_mockups.erase_for_user(db, OTHER["id"]) == 1
    assert await db.shop_buyer_mockups.count_documents({}) == 0
    assert not any(path.is_file() for path in paths)
