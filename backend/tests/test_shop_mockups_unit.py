"""Mockups (#1710) gegen den Vertrags-Fake von Printful: Warteschlange mit Drosselung, langsamer Anbieter, 429 und 5xx,
gescheiterte Aufgaben, lokale Ablage als WebP, Veralten nach geändertem Aufbau und die Mockup-Prüfung vor dem
Veröffentlichen. Kein echter Aufruf, erfundene Testdaten, synthetische Bilder."""
import hashlib
import pathlib
import sys
from datetime import timedelta
from io import BytesIO

import httpx
import pytest
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from models import now_utc  # noqa: E402
import printful_fake  # noqa: E402
from printful_fake import API_KEY  # noqa: E402
from services import shop_mockups, shop_products  # noqa: E402
from services.printful_client import PrintfulClient  # noqa: E402
from services.shop_common import ShopError  # noqa: E402
from services.shop_fulfillment import (  # noqa: E402
    CatalogVariantId, MockupImage, MockupStyle, MockupTask, Placement)
import test_shop_products_unit as products  # noqa: E402
from test_shop_products_unit import BACK, BY, GAMERTAG, LION, check_item, configured  # noqa: E402

# Dieselben Fixtures wie die Produktverwaltung: Testshirt, Fake, Adapter, eigener Ordner je Test.
db, fake, provider, design_dir = products.db, products.fake, products.provider, products.design_dir

PNG_HOST = "files.cdn.printful.com"


def mockup_png(width: int = 1200, height: int = 1200) -> bytes:
    img = Image.new("RGB", (width, height), (40, 40, 40))
    out = BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


@pytest.fixture(autouse=True)
def images(monkeypatch):
    """Die Bilder von Printful kommen aus einem eigenen Transport - je Abruf gezählt."""
    monkeypatch.setenv("PUBLIC_BACKEND_URL", "https://lsw.example.test")
    monkeypatch.delenv("SHOP_MOCKUP_TASKS_PER_MINUTE", raising=False)
    fetched: list[str] = []
    payload = mockup_png()

    def handle(request: httpx.Request) -> httpx.Response:
        fetched.append(str(request.url))
        if request.url.host != PNG_HOST:
            return httpx.Response(404)
        return httpx.Response(200, content=payload, headers={"content-type": "image/png"})

    monkeypatch.setattr(shop_mockups, "IMAGE_TRANSPORT", httpx.MockTransport(handle))
    return fetched


async def ready(database, client, **fields) -> dict:
    return await configured(database, client, **fields)


async def run(database, client, *, ticks: int = 1, now=None) -> list[dict]:
    out = []
    for _ in range(ticks):
        out.append(await shop_mockups.process(database, client, now=now or now_utc()))
    return out


@pytest.mark.asyncio
async def test_mockups_are_requested_per_color_stored_locally_and_pass_the_check(db, provider, fake, images):
    product = await ready(db, provider)
    assert (await shop_mockups.check(db, product))["state"] == "open"
    result = await shop_mockups.enqueue(db, product["id"], **BY)
    assert [row["result"] for row in result["colors"]] == ["queued", "queued"]
    # Vor dem Lauf fragt niemand Printful.
    assert fake.calls_to("createMockupGeneratorTasks") == []
    await run(db, provider, ticks=2)
    sent = fake.calls_to("createMockupGeneratorTasks")
    assert len(sent) == 2
    for call in sent:
        (item,) = call["body"]["products"]
        assert len(item["catalog_variant_ids"]) == 1
        assert {place["placement"] for place in item["placements"]} == {"front", "back"}
        assert all(layer["url"].startswith("https://lsw.example.test/api/shop/print-files/")
                   for place in item["placements"] for layer in place["layers"])
    check = await shop_mockups.check(db, product)
    assert check["ok"] is True and check["state"] == "ok", check
    rows = await db.shop_product_images.find({"product_id": product["id"]}, {"_id": 0}).to_list(None)
    assert sorted((row["color"], row["view"]) for row in rows) == [
        ("Black", "back"), ("Black", "front"), ("White", "back"), ("White", "front")]
    for row in rows:
        assert row["alt"] and row["published"] is True and shop_mockups.files_exist(row)
        assert set(row["files"]) == {"480", "960", "1200"}  # nie größer als das Original
        with Image.open(shop_mockups.path_of(row["files"]["480"])) as stored:
            assert stored.format == "WEBP" and stored.width == 480
    # Beispieldateien mit Beispiel-Gamertag sind nach dem Auftrag wieder weg.
    assert await db.shop_print_files.count_documents({"user_id": shop_mockups.SAMPLE_ACTOR}) == 0
    assert await db.shop_gamertag_files.count_documents({"user_id": shop_mockups.SAMPLE_ACTOR}) == 0
    # Ein zweites „erzeugen“ ohne Änderung schickt nichts.
    again = await shop_mockups.enqueue(db, product["id"], **BY)
    assert [row["result"] for row in again["colors"]] == ["current", "current"]


def style_of(fake, product_id: int, placement: str) -> int:
    (row,) = [row for row in fake.print_areas[product_id] if row["placement"] == placement]
    return row["mockup_styles"][0]["id"]


@pytest.mark.asyncio
async def test_front_and_back_get_their_own_view_not_the_same_picture(db, provider, fake, monkeypatch):
    """#3010: Printful liefert ein Bild je Stil (Ansicht) und Platzierung - gleiches Bild, gleiche Adresse. Vorne
    muss das Bild des Vorderansicht-Stils sein, hinten das des Rückansicht-Stils, nie zweimal dasselbe."""
    def picture(url: str) -> bytes:
        shade = int(hashlib.sha256(url.encode()).hexdigest()[:2], 16)
        img = Image.new("RGB", (600, 600), (shade, 255 - shade, 90))
        out = BytesIO()
        img.save(out, format="PNG")
        return out.getvalue()

    monkeypatch.setattr(shop_mockups, "IMAGE_TRANSPORT", httpx.MockTransport(
        lambda request: httpx.Response(200, content=picture(str(request.url)), headers={"content-type": "image/png"})))
    product = await ready(db, provider)
    await shop_mockups.enqueue(db, product["id"], **BY)
    await run(db, provider, ticks=2)
    printful_id = int(product["printful"]["product_id"])
    front, back = style_of(fake, printful_id, "front"), style_of(fake, printful_id, "back")
    sent = fake.calls_to("createMockupGeneratorTasks")
    assert len(sent) == 2
    for call in sent:
        (item,) = call["body"]["products"]
        assert sorted(item["mockup_style_ids"]) == sorted([front, back])
    jobs = {job["color"]: job for job in await db.shop_mockup_jobs.find({}, {"_id": 0}).to_list(None)}
    rows = await db.shop_product_images.find({"product_id": product["id"]}, {"_id": 0}).to_list(None)
    assert sorted((row["color"], row["view"]) for row in rows) == [
        ("Black", "back"), ("Black", "front"), ("White", "back"), ("White", "front")]
    for row in rows:
        job = jobs[row["color"]]
        style = front if row["view"] == "front" else back
        url = printful_fake.mockup_url(job["task_id"], job["printful_variant_id"], style)
        assert row["sha256"] == hashlib.sha256(picture(url)).hexdigest(), (row["color"], row["view"])
        assert row["alt"].endswith("Ansicht " + shop_mockups.view_label(row["view"]))
    for color in ("Black", "White"):
        assert len({row["sha256"] for row in rows if row["color"] == color}) == 2


def test_each_area_gets_the_style_that_shows_it():
    """#3010: Die Rückseite bekommt den „Back“-Stil, auch wenn ein anderer zuerst steht; Stile anderer Technik oder
    Variante zählen nicht; zwei Flächen nie derselbe Stil, solange es einen anderen gibt."""
    styles = (MockupStyle(1, "back", "dtg", "Front", "Men's"), MockupStyle(2, "back", "dtg", "Back", "Men's"),
              MockupStyle(3, "front", "dtg", "Front", "Men's"), MockupStyle(4, "front", "embroidery", "Front", "Flat"),
              MockupStyle(5, "sleeve_left", "dtg", "Left", "Flat", variant_ids=(99,)))
    url = "https://lsw.example.test/druck/a.png"
    places = [Placement(name, "dtg", url) for name in ("front", "back", "sleeve_left")]
    assert shop_mockups.pick_styles(styles, places, 4012) == {"front": 3, "back": 2}
    assert shop_mockups.pick_styles(styles, places, 99) == {"front": 3, "back": 2, "sleeve_left": 5}
    same = (MockupStyle(7, "front", "dtg", "Ghost", "Flat"), MockupStyle(8, "front", "dtg", "Ghost", "Flat"))
    assert shop_mockups.pick_styles(same, [places[0]], 1) == {"front": 7}


def test_the_same_picture_never_lands_under_two_views():
    """#3010: Ohne Stile (alter Auftrag) nach Platzierung - ein Bild unter mehreren Platzierungen ist mehrdeutig und
    zählt nicht. Mit Stilen nach Stil; dieselbe Adresse nie unter zwei Ansichten."""
    variant = CatalogVariantId(4012)
    shared = "https://files.cdn.printful.com/mockups/1-4012-back.png"
    task = MockupTask(id=1, status="completed", failures=(), mockups=(
        MockupImage(variant, "front", shared, 2), MockupImage(variant, "back", shared, 2),
        MockupImage(variant, "front", "https://files.cdn.printful.com/mockups/1-4012-front.png", 3)))
    assert shop_mockups.choose_images(task, 4012, {}) == {
        "front": "https://files.cdn.printful.com/mockups/1-4012-front.png"}
    assert shop_mockups.choose_images(task, 4012, {"front": 3, "back": 2}) == {
        "front": "https://files.cdn.printful.com/mockups/1-4012-front.png", "back": shared}
    assert shop_mockups.choose_images(task, 4013, {"front": 3}) == {}


@pytest.mark.asyncio
async def test_a_slow_provider_keeps_the_job_waiting_and_the_check_pending(db, provider, fake):
    fake.mockup_polls = 4
    product = await ready(db, provider)
    await shop_mockups.enqueue(db, product["id"], colors=["Black"], **BY)
    await run(db, provider, ticks=3)
    check = await shop_mockups.check(db, product)
    assert check["ok"] is False and check["state"] == "pending" and "Printful erzeugt" in check["detail"]
    await run(db, provider, ticks=2)
    states = {row["color"]: row["state"] for row in await shop_mockups.color_states(db, product)}
    assert states == {"Black": "ok", "White": "missing"}


@pytest.mark.asyncio
async def test_the_queue_sends_at_most_the_limit_per_minute(db, provider, fake, monkeypatch):
    monkeypatch.setenv("SHOP_MOCKUP_TASKS_PER_MINUTE", "1")
    product = await ready(db, provider)
    await shop_mockups.enqueue(db, product["id"], **BY)
    start = now_utc()
    await run(db, provider, ticks=3, now=start)
    assert len(fake.calls_to("createMockupGeneratorTasks")) == 1
    states = {row["color"]: row["state"] for row in await shop_mockups.color_states(db, product)}
    assert states == {"Black": "ok", "White": "queued"}
    await run(db, provider, ticks=2, now=start + timedelta(seconds=61))
    assert len(fake.calls_to("createMockupGeneratorTasks")) == 2
    assert (await shop_mockups.check(db, product))["ok"] is True


@pytest.mark.asyncio
async def test_429_pauses_the_whole_queue_until_retry_after(db, provider, fake):
    product = await ready(db, provider)
    await shop_mockups.enqueue(db, product["id"], **BY)
    fake.fail(429, operation="createMockupGeneratorTasks", retry_after="90")
    start = now_utc()
    await run(db, provider, now=start)
    job = await db.shop_mockup_jobs.find_one({"state": "queued", "attempts": 1}, {"_id": 0})
    assert job and "Zu viele Anfragen" in job["error"]
    tried = len(fake.calls_to("createMockupGeneratorTasks"))
    await run(db, provider, now=start + timedelta(seconds=60))
    assert len(fake.calls_to("createMockupGeneratorTasks")) == tried  # angehalten
    await run(db, provider, ticks=3, now=start + timedelta(seconds=200))
    assert (await shop_mockups.check(db, product))["ok"] is True


@pytest.mark.asyncio
async def test_server_errors_are_retried_and_then_fail_with_the_color_named(db, provider, fake):
    product = await ready(db, provider)
    await shop_mockups.enqueue(db, product["id"], colors=["White"], **BY)
    fake.fail(502, operation="createMockupGeneratorTasks", times=shop_mockups.MAX_ATTEMPTS)
    moment = now_utc()
    for _ in range(shop_mockups.MAX_ATTEMPTS):
        await run(db, provider, now=moment)
        moment += timedelta(hours=1)
    job = await db.shop_mockup_jobs.find_one({}, {"_id": 0})
    assert job["state"] == "failed" and job["attempts"] == shop_mockups.MAX_ATTEMPTS and "active_key" not in job
    check = await shop_mockups.check(db, product)
    assert check["state"] == "failed" and "Weiß: Fehlgeschlagen" in check["detail"]
    assert await db.shop_print_files.count_documents({"user_id": shop_mockups.SAMPLE_ACTOR}) == 0


@pytest.mark.asyncio
async def test_a_task_printful_reports_as_failed_fails_the_job(db, provider, fake):
    fake.mockup_failure = "Placement not available"
    product = await ready(db, provider)
    await shop_mockups.enqueue(db, product["id"], colors=["Black"], **BY)
    await run(db, provider, ticks=2)
    job = await db.shop_mockup_jobs.find_one({}, {"_id": 0})
    assert job["state"] == "failed" and "Placement not available" in job["error"]


@pytest.mark.asyncio
async def test_images_only_from_printful_hosts(db, provider, fake, monkeypatch, images):
    monkeypatch.setattr("printful_fake.mockup_url",
                        lambda task, variant, style: f"https://evil.example.test/{task}.png")
    product = await ready(db, provider)
    await shop_mockups.enqueue(db, product["id"], colors=["Black"], **BY)
    await run(db, provider, ticks=2)
    assert images == []  # nie abgerufen
    job = await db.shop_mockup_jobs.find_one({}, {"_id": 0})
    assert job["state"] == "queued" and "nicht von Printful" in job["error"]
    assert await db.shop_product_images.count_documents({}) == 0


@pytest.mark.asyncio
async def test_a_changed_layout_makes_the_mockup_outdated_and_a_new_one_replaces_it(db, provider, fake):
    product = await ready(db, provider)
    await shop_mockups.enqueue(db, product["id"], **BY)
    await run(db, provider, ticks=2)
    old = await db.shop_product_images.find_one({"color": "Black", "view": "front"}, {"_id": 0})
    bigger = {**LION, "width_cm": 10.0}
    await shop_products.set_layout(db, product["id"], [{"key": "front", "layers": [bigger, GAMERTAG]},
                                                       {"key": "back", "layers": [BACK]}],
                                   included_placement="front", **BY)
    await shop_products.generate_print_files(db, product["id"], **BY)
    product = await shop_products._product(db, product["id"])
    states = {row["color"]: row["state"] for row in await shop_mockups.color_states(db, product)}
    assert states == {"Black": "outdated", "White": "outdated"}
    assert "Mockup neu erzeugen" in (await shop_mockups.check(db, product))["detail"]
    await shop_mockups.enqueue(db, product["id"], **BY)
    # Die ersten zwei Aufgaben zählen noch im Fenster - eine Minute später geht es weiter.
    await run(db, provider, ticks=2, now=now_utc() + timedelta(seconds=61))
    assert (await shop_mockups.check(db, product))["ok"] is True
    replaced = await db.shop_product_images.find_one({"id": old["id"]}, {"_id": 0})
    assert replaced["superseded_at"] and not shop_mockups.files_exist(replaced)
    current = await db.shop_product_images.find_one({"color": "Black", "view": "front", "superseded_at": None},
                                                    {"_id": 0})
    assert current["id"] != old["id"] and current["position"] == old["position"]


@pytest.mark.asyncio
async def test_without_valid_print_files_there_is_nothing_to_send(db, provider):
    product = await ready(db, provider, generate=False)
    result = await shop_mockups.enqueue(db, product["id"], **BY)
    assert {row["result"] for row in result["colors"]} == {"blocked"}
    assert "Druckdateien" in (await shop_mockups.check(db, product))["detail"]
    with pytest.raises(ShopError):
        await shop_mockups.enqueue(db, product["id"], colors=["Rosa"], **BY)


@pytest.mark.asyncio
async def test_the_mockup_check_blocks_publishing_until_every_color_has_a_mockup(db, provider, fake):
    product = await ready(db, provider)
    await shop_products.set_status(db, product["id"], "reviewed", **BY)
    with pytest.raises(ShopError):
        await shop_products.set_status(db, product["id"], "active", actor_id=BY["actor_id"], reason="Freigabe Test")
    await shop_mockups.enqueue(db, product["id"], colors=["Black"], **BY)
    await run(db, provider, ticks=2)
    view = await shop_products.admin_view(db, product["id"])
    assert check_item(view, "mockup")["ok"] is False and "Weiß" in check_item(view, "mockup")["detail"]
    await shop_mockups.enqueue(db, product["id"], **BY)
    await run(db, provider, ticks=2, now=now_utc() + timedelta(seconds=61))
    published = await shop_products.set_status(db, product["id"], "active", actor_id=BY["actor_id"],
                                               reason="Freigabe Test")
    assert published["status"] == "active"


@pytest.mark.asyncio
async def test_the_layout_changing_while_printful_works_queues_one_more_round(db, provider, fake):
    product = await ready(db, provider)
    await shop_mockups.enqueue(db, product["id"], colors=["Black"], **BY)
    await run(db, provider)  # geschickt, noch nicht fertig
    bigger = {**LION, "width_cm": 10.0}
    await shop_products.set_layout(db, product["id"], [{"key": "front", "layers": [bigger, GAMERTAG]},
                                                       {"key": "back", "layers": [BACK]}],
                                   included_placement="front", **BY)
    await shop_products.generate_print_files(db, product["id"], **BY)
    again = await shop_mockups.enqueue(db, product["id"], colors=["Black"], **BY)
    assert again["colors"][0]["result"] == "running"
    await run(db, provider)  # abgeholt - das Bild ist schon veraltet, also gleich der nächste Auftrag
    jobs = await db.shop_mockup_jobs.find({}, {"_id": 0}).to_list(None)
    assert sorted(job["state"] for job in jobs) in (["done", "queued"], ["done", "submitted"])


@pytest.mark.asyncio
async def test_purge_drops_old_jobs_replaced_rows_and_stray_sample_files(db, provider, fake):
    product = await ready(db, provider)
    await shop_mockups.enqueue(db, product["id"], colors=["Black"], **BY)
    await run(db, provider, ticks=2)
    await shop_mockups.enqueue(db, product["id"], colors=["Black"], force=True, **BY)
    await run(db, provider, ticks=2, now=now_utc() + timedelta(seconds=61))
    assert await db.shop_product_images.count_documents({"superseded_at": {"$ne": None}}) == 2
    totals = await shop_mockups.purge(db, now=now_utc() + timedelta(days=31))
    assert totals["jobs"] == 2 and totals["images"] == 2
    assert await db.shop_product_images.count_documents({}) == 2


def test_the_limit_per_minute_is_bounded(monkeypatch):
    for raw, expected in (("0", 1), ("5", 5), ("99", 10), ("viel", 2)):
        monkeypatch.setenv("SHOP_MOCKUP_TASKS_PER_MINUTE", raw)
        assert shop_mockups.tasks_per_minute() == expected


@pytest.mark.asyncio
async def test_only_finance_reads_and_requests_through_the_adapter_without_a_key_nothing_happens(db, fake):
    """Ohne Schlüssel läuft der Job gar nicht (``scheduler._safe_shop_mockups``) - hier: ein Auftrag ohne Arbeit."""
    assert await shop_mockups.has_work(db) is False
    counts = await shop_mockups.process(db, PrintfulClient(API_KEY, transport=fake.transport()))
    assert counts == {} and fake.calls == []
