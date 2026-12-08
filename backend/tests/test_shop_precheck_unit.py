"""Vorab-Prüfung vor der Produktion (#1719): jede Regel mit gutem und schlechtem Fall, Toleranz bei Preisänderung,
Abgleich mit der Antwort von Printful, Abschalten nur durch den Superadmin. Abnahme: eine absichtlich falsche Bestellung
(falsche Datei, falsche Größe) wird blockiert.

Gegen mongomock und den Printful-Fake. Erfundene Testdaten, keine echten Personen."""
import pathlib
import sys
from datetime import timedelta
from decimal import Decimal

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from models import now_utc  # noqa: E402
from services import shop_config, shop_orders, shop_precheck  # noqa: E402
from services.shop_common import ShopError  # noqa: E402
from services.shop_fulfillment import (  # noqa: E402
    CatalogVariantId, Costs, FulfillmentOrder, OrderItem, PlacedFile, PrintfulOrderId)
from test_shop_pricing_unit import placed_order, public_base  # noqa: E402,F401
from test_shop_products_unit import db, design_dir, fake, provider  # noqa: E402,F401

ACTOR = "finanzen-test"
SUPER = {"id": "superadmin-test"}


def levels(result: dict) -> dict:
    return {rule["key"]: rule["level"] for rule in result["rules"]}


async def first_item(db, order_id: str) -> dict:
    return (await shop_orders.items_for(db, order_id))[0]


def answer_for(order: dict, item: dict, **changes) -> FulfillmentOrder:
    places = tuple(PlacedFile(placement=row["printful_placement"], technique=row["technique"],
                              file_urls=("https://files.cdn.printful.com/x.png",), status="ok", status_explanation="")
                   for row in item["print_files"])
    line = OrderItem(id=1, external_id=None, variant_id=CatalogVariantId(item["printful"]["variant_id"]),
                     quantity=item["quantity"], name="", price_cents=None,
                     placements=changes.pop("placements", places))
    costs = Costs(currency="EUR", calculation_status="done", subtotal_cents=None, discount_cents=None,
                  shipping_cents=None, tax_cents=None, vat_cents=None, total_cents=None)
    fields = {"id": PrintfulOrderId(9001), "external_id": order["printful_external_id"], "status": "draft",
              "shipping": "STANDARD", "costs": costs, "items": (line,)}
    fields.update(changes)
    return FulfillmentOrder(**fields)


# ---------------------------------------------------------------- Gute Bestellung

@pytest.mark.asyncio
async def test_a_correct_order_passes_every_rule_and_the_result_is_kept_with_an_event(db, provider):
    placed = await placed_order(db, provider)
    result = await shop_precheck.run(db, placed["id"], provider=provider, actor_id=ACTOR)
    assert levels(result) == {"variant": "ok", "print_files": "ok", "personal": "ok", "address": "ok", "price": "ok"}
    assert result["result"] == "passed" and result["at"]
    stored = await shop_orders.get_order(db, placed["id"])
    assert stored["precheck"] == result and stored["status"] == "placed", "die Prüfung ändert den Stand nicht"
    assert shop_precheck.passed_recently(stored, with_printful_answer=False)
    assert not shop_precheck.passed_recently(stored), "die Freigabe verlangt die geprüfte Printful-Antwort"
    assert not shop_precheck.passed_recently(stored, now=now_utc() + timedelta(minutes=31),
                                             with_printful_answer=False), "nur frisch zählt"
    events = [event for event in await shop_orders.events_for(db, placed["id"]) if event["kind"] == "order.precheck"]
    assert len(events) == 1 and events[0]["data"]["result"] == "passed"
    assert "Testlöwe" not in str(result) and "Probegasse" not in str(result), "kein Gamertag, keine Anschrift"
    again = await shop_precheck.run(db, placed["id"], provider=provider, actor_id=ACTOR)
    assert again["result"] == "passed"
    assert len([e for e in await shop_orders.events_for(db, placed["id"]) if e["kind"] == "order.precheck"]) == 2


# ---------------------------------------------------------------- Jede Regel mit schlechtem Fall

@pytest.mark.asyncio
async def test_a_wrong_size_is_blocked(db, provider):
    placed = await placed_order(db, provider)
    item = await first_item(db, placed["id"])
    await db.shop_order_items.update_one({"id": item["id"]}, {"$set": {"printful.variant_id": 99999}})
    result = await shop_precheck.run(db, placed["id"], provider=None, actor_id=ACTOR)
    assert levels(result)["variant"] == "error" and result["result"] == "failed"
    assert "Größe und Farbe" in result["rules"][0]["detail"]


@pytest.mark.asyncio
async def test_a_variant_out_of_stock_is_an_error_and_unknown_stock_a_warning(db, provider):
    placed = await placed_order(db, provider)
    item = await first_item(db, placed["id"])
    await db.shop_printful_variants.update_one({"variant_id": item["variant_id"]}, {"$set": {"in_stock": False}})
    assert levels(await shop_precheck.run(db, placed["id"], actor_id=ACTOR))["variant"] == "error"
    await db.shop_printful_variants.update_one({"variant_id": item["variant_id"]}, {"$set": {"in_stock": None}})
    assert levels(await shop_precheck.run(db, placed["id"], actor_id=ACTOR))["variant"] == "warn"


@pytest.mark.asyncio
async def test_a_wrong_or_missing_print_file_is_blocked(db, provider):
    placed = await placed_order(db, provider)
    item = await first_item(db, placed["id"])
    files = item["print_files"]
    await db.shop_order_items.update_one({"id": item["id"]},
                                         {"$set": {"print_files": [{**files[0], "sha256": "0" * 64}, *files[1:]]}})
    result = await shop_precheck.run(db, placed["id"], actor_id=ACTOR)
    assert levels(result)["print_files"] == "error" and "Prüfsumme" in result["rules"][1]["detail"]
    await db.shop_order_items.update_one({"id": item["id"]},
                                         {"$set": {"print_files": [{**files[0], "file_id": "weg"}, *files[1:]]}})
    result = await shop_precheck.run(db, placed["id"], actor_id=ACTOR)
    assert levels(result)["print_files"] == "error" and "Datei fehlt" in result["rules"][1]["detail"]
    await db.shop_order_items.update_one({"id": item["id"]}, {"$set": {"print_files": files}})
    await db.shop_print_files.update_one({"id": files[0]["file_id"]}, {"$set": {"public_disabled_at": "2026-12-01"}})
    assert levels(await shop_precheck.run(db, placed["id"], actor_id=ACTOR))["print_files"] == "error"


@pytest.mark.asyncio
async def test_the_gamertag_file_must_belong_to_this_line_and_match_the_order(db, provider):
    placed = await placed_order(db, provider)
    item = await first_item(db, placed["id"])
    personal = next(row for row in item["print_files"] if row.get("kind") == "personal")
    await db.shop_gamertag_files.update_one({"id": personal["gamertag_file_id"]},
                                            {"$set": {"order_item_id": "andere-position"}})
    result = await shop_precheck.run(db, placed["id"], actor_id=ACTOR)
    assert levels(result)["personal"] == "error" and "anderen Position" in result["rules"][2]["detail"]
    await db.shop_gamertag_files.update_one({"id": personal["gamertag_file_id"]},
                                            {"$set": {"order_item_id": item["id"]}})
    await db.shop_order_items.update_one({"id": item["id"]}, {"$set": {"gamertag": None}})
    assert levels(await shop_precheck.run(db, placed["id"], actor_id=ACTOR))["personal"] == "error"


@pytest.mark.asyncio
async def test_an_incomplete_foreign_or_erased_address_is_blocked_without_showing_it(db, provider):
    placed = await placed_order(db, provider)
    shipping = placed["shipping_address"]
    await db.shop_orders.update_one({"id": placed["id"]}, {"$set": {"shipping_address": {**shipping, "country": "DE"}}})
    result = await shop_precheck.run(db, placed["id"], actor_id=ACTOR)
    assert levels(result)["address"] == "error" and shipping["street"] not in str(result)
    await db.shop_orders.update_one({"id": placed["id"]}, {"$set": {"shipping_address": {**shipping, "zip": ""}}})
    assert levels(await shop_precheck.run(db, placed["id"], actor_id=ACTOR))["address"] == "error"
    await db.shop_orders.update_one({"id": placed["id"]}, {"$set": {"shipping_address": shipping,
                                                                    "anonymized_at": "2026-12-01"}})
    assert levels(await shop_precheck.run(db, placed["id"], actor_id=ACTOR))["address"] == "error"


@pytest.mark.asyncio
async def test_price_within_the_tolerance_warns_above_it_blocks_and_without_printful_stays_open(db, provider, fake):
    placed = await placed_order(db, provider)
    assert levels(await shop_precheck.run(db, placed["id"], provider=None, actor_id=ACTOR))["price"] == "warn"
    fake.shipping = Decimal("5.25")  # +0,36 € mit Steuer - unter der Toleranz von 0,50 €: der Verein trägt es
    within = await shop_precheck.run(db, placed["id"], provider=provider, actor_id=ACTOR)
    assert levels(within)["price"] == "warn" and "trägt" in within["rules"][4]["detail"]
    fake.shipping = Decimal("5.45")  # +0,60 € - über der Toleranz
    above = await shop_precheck.run(db, placed["id"], provider=provider, actor_id=ACTOR)
    assert levels(above)["price"] == "error" and above["result"] == "failed"
    stored = await shop_orders.get_order(db, placed["id"])
    assert stored["status"] == "placed", "die Vorab-Prüfung setzt nie „Preis geändert“ - das tut nur die Freigabe"


@pytest.mark.asyncio
async def test_printful_unreachable_is_a_warning_not_a_pass(db, provider, fake):
    placed = await placed_order(db, provider)
    fake.fail("timeout", operation="createOrderEstimationTask", times=5)
    result = await shop_precheck.run(db, placed["id"], provider=provider, actor_id=ACTOR)
    assert levels(result)["price"] == "warn" and result["result"] == "warning"
    assert not shop_precheck.passed_recently(await shop_orders.get_order(db, placed["id"]))


# ---------------------------------------------------------------- Nach dem Entwurf: Antwort von Printful

@pytest.mark.asyncio
async def test_the_printful_answer_must_match_what_was_sent(db, provider):
    placed = await placed_order(db, provider)
    item = await first_item(db, placed["id"])
    good = await shop_precheck.run(db, placed["id"], provider=provider, printful_answer=answer_for(placed, item),
                                   actor_id=ACTOR)
    assert levels(good)["printful_answer"] == "ok" and good["result"] == "passed" and good["with_printful_answer"]
    cases = {
        "keine Druckflächen": answer_for(placed, item, placements=()),
        "andere Kennung": answer_for(placed, item, external_id="lsw-fremd"),
        "statt Entwurf": answer_for(placed, item, status="pending"),
        "Versandart": answer_for(placed, item, shipping="EXPRESS"),
    }
    for text, answer in cases.items():
        result = await shop_precheck.run(db, placed["id"], printful_answer=answer, actor_id=ACTOR)
        rule = next(rule for rule in result["rules"] if rule["key"] == "printful_answer")
        assert rule["level"] == "error" and text in rule["detail"], text


# ---------------------------------------------------------------- Abschalten nur durch den Superadmin

@pytest.mark.asyncio
async def test_only_the_superadmin_switches_a_rule_off_with_a_reason_and_it_shows_as_off(db, provider):
    placed = await placed_order(db, provider)
    with pytest.raises(shop_config.ShopForbidden):
        await shop_precheck.set_rule(db, "variant", off=True, actor={"id": ACTOR}, is_superadmin=False,
                                     reason="Testlauf")
    with pytest.raises(ShopError, match="Grund"):
        await shop_precheck.set_rule(db, "variant", off=True, actor=SUPER, is_superadmin=True, reason="")
    with pytest.raises(ShopError, match="Unbekannte Regel"):
        await shop_precheck.set_rule(db, "alles", off=True, actor=SUPER, is_superadmin=True, reason="Testlauf")
    await shop_precheck.set_rule(db, "variant", off=True, actor=SUPER, is_superadmin=True,
                                 reason="Printful-Katalog im Umbau")
    item = await first_item(db, placed["id"])
    await db.shop_order_items.update_one({"id": item["id"]}, {"$set": {"printful.variant_id": 99999}})
    result = await shop_precheck.run(db, placed["id"], actor_id=ACTOR)
    assert levels(result)["variant"] == "off" and "Printful-Katalog im Umbau" in result["rules"][0]["detail"]
    assert "variant" not in [key for key, level in levels(result).items() if level == "error"]
    logged = await db.audit_logs.find({"action": "shop.precheck.rule"}, {"_id": 0}).to_list(5)
    assert len(logged) == 1 and logged[0]["actor_id"] == SUPER["id"]
    await shop_precheck.set_rule(db, "variant", off=False, actor=SUPER, is_superadmin=True, reason="wieder an")
    assert levels(await shop_precheck.run(db, placed["id"], actor_id=ACTOR))["variant"] == "error"


@pytest.mark.asyncio
async def test_acceptance_a_deliberately_wrong_order_wrong_file_and_size_is_blocked(db, provider):
    placed = await placed_order(db, provider)
    item = await first_item(db, placed["id"])
    files = item["print_files"]
    await db.shop_order_items.update_one({"id": item["id"]}, {"$set": {
        "printful.variant_id": 99999, "print_files": [{**files[0], "sha256": "f" * 64}, *files[1:]]}})
    result = await shop_precheck.run(db, placed["id"], provider=provider, actor_id=ACTOR)
    assert result["result"] == "failed"
    assert {"variant", "print_files"} <= {rule["key"] for rule in result["rules"] if rule["level"] == "error"}
    assert not shop_precheck.passed_recently(await shop_orders.get_order(db, placed["id"]))


# ---------------------------------------------------------------- Nachbesserung nach QA (#2810)

async def other_order_file(db, provider) -> dict:
    """Die Namens-Datei einer zweiten Bestellung mit anderem Gamertag."""
    from test_shop_pricing_unit import NAME, order, ready_product  # noqa: F401
    from test_shop_products_unit import WHITE_M, variant_for

    product = (await db.shop_products.find({}, {"_id": 0}).to_list(1))[0]
    white = await variant_for(db, product["id"], WHITE_M)
    other, _ = await order(db, provider, [{"variant_id": white["id"], "quantity": 1, "gamertag": "Fremdlöwe"}],
                           key="bestellung-fremd")
    item = await first_item(db, other["id"])
    return next(row for row in item["print_files"] if row.get("kind") == "personal")


async def replace_file(db, item: dict, kind: str, replacement: dict) -> None:
    files = [replacement if row.get("kind") == kind else row for row in item["print_files"]]
    await db.shop_order_items.update_one({"id": item["id"]}, {"$set": {"print_files": files}})


@pytest.mark.asyncio
async def test_a_name_file_from_another_order_is_blocked_even_with_its_own_checksum(db, provider):
    placed = await placed_order(db, provider)
    foreign = await other_order_file(db, provider)
    item = await first_item(db, placed["id"])
    await replace_file(db, item, "personal", foreign)
    result = await shop_precheck.run(db, placed["id"], actor_id=ACTOR)
    assert levels(result)["print_files"] == "error"
    assert "gehört nicht zu dieser Position" in result["rules"][1]["detail"]


@pytest.mark.asyncio
async def test_a_name_file_replaced_by_a_base_file_of_another_area_or_product_is_blocked(db, provider):
    placed = await placed_order(db, provider)
    item = await first_item(db, placed["id"])
    personal = next(row for row in item["print_files"] if row.get("kind") == "personal")
    base = await db.shop_print_files.find_one({"purpose": "base", "placement": {"$ne": personal["placement"]}},
                                              {"_id": 0})
    await replace_file(db, item, "personal", {**personal, "file_id": base["id"], "sha256": base["sha256"]})
    result = await shop_precheck.run(db, placed["id"], actor_id=ACTOR)
    assert levels(result)["print_files"] == "error" and "anderen Fläche" in result["rules"][1]["detail"]


@pytest.mark.asyncio
async def test_a_file_overwritten_on_disk_is_found_by_hashing_it_again(db, provider):
    from services import shop_designs

    placed = await placed_order(db, provider)
    item = await first_item(db, placed["id"])
    row = await db.shop_print_files.find_one({"id": item["print_files"][0]["file_id"]}, {"_id": 0})
    shop_designs._path_of(row["file_ref"]).write_bytes(b"nicht mehr dieselbe Datei")
    result = await shop_precheck.run(db, placed["id"], actor_id=ACTOR)
    assert levels(result)["print_files"] == "error" and "Platte" in result["rules"][1]["detail"]


@pytest.mark.asyncio
async def test_a_missing_area_or_a_missing_name_reference_is_blocked(db, provider):
    placed = await placed_order(db, provider)
    item = await first_item(db, placed["id"])
    files = item["print_files"]
    assert len(files) >= 2, "die Testbestellung hat vorne und hinten"
    await db.shop_order_items.update_one({"id": item["id"]}, {"$set": {"print_files": files[:-1]}})
    result = await shop_precheck.run(db, placed["id"], actor_id=ACTOR)
    assert levels(result)["print_files"] == "error" and "ohne Druckdatei" in result["rules"][1]["detail"]
    personal = next(row for row in files if row.get("kind") == "personal")
    await replace_file(db, {**item, "print_files": files}, "personal", {**personal, "gamertag_file_id": None})
    result = await shop_precheck.run(db, placed["id"], actor_id=ACTOR)
    assert levels(result)["personal"] == "error" and "keine Gamertag-Datei" in result["rules"][2]["detail"]


@pytest.mark.asyncio
async def test_an_unclear_or_different_printful_answer_is_never_confirmed(db, provider):
    placed = await placed_order(db, provider)
    item = await first_item(db, placed["id"])
    first = item["print_files"][0]
    good_places = answer_for(placed, item).items[0].placements

    def with_place(index, **changes):
        places = list(good_places)
        place = places[index]
        places[index] = PlacedFile(**{"placement": place.placement, "technique": place.technique,
                                      "file_urls": place.file_urls, "status": place.status,
                                      "status_explanation": "", **changes})
        return tuple(places)

    extra = PlacedFile(placement="sleeve_left", technique=first["technique"], file_urls=("https://x/y.png",),
                       status="ok", status_explanation="")
    cases = {
        "„unbekannt“ statt Entwurf": answer_for(placed, item, status=""),
        "Versandart „unbekannt“": answer_for(placed, item, shipping=""),
        "bei Printful „failed“": answer_for(placed, item, placements=with_place(0, status="failed")),
        "ohne Datei": answer_for(placed, item, placements=with_place(0, file_urls=())),
        "anderer Technik": answer_for(placed, item, placements=with_place(0, technique="embroidery")),
        "nicht gesendet": answer_for(placed, item, placements=(*good_places, extra)),
    }
    for text, answer in cases.items():
        result = await shop_precheck.run(db, placed["id"], printful_answer=answer, actor_id=ACTOR)
        rule = next(rule for rule in result["rules"] if rule["key"] == "printful_answer")
        assert rule["level"] == "error" and text in rule["detail"], (text, rule["detail"])
    # Printful hängt die Technik an die Fläche an (``front_dtfilm``) - das ist dieselbe Fläche.
    suffixed = tuple(PlacedFile(placement=f"{place.placement}_dtfilm", technique=place.technique,
                                file_urls=place.file_urls, status="ok", status_explanation="")
                     for place in good_places)
    result = await shop_precheck.run(db, placed["id"], printful_answer=answer_for(placed, item, placements=suffixed),
                                     actor_id=ACTOR)
    assert levels(result)["printful_answer"] == "ok"
    stored = await shop_orders.get_order(db, placed["id"])
    assert shop_precheck.passed_recently(stored) is (result["result"] == "passed")


@pytest.mark.asyncio
async def test_no_lines_fails_and_a_result_from_the_future_does_not_count(db, provider):
    placed = await placed_order(db, provider)
    await db.shop_order_items.delete_many({"order_id": placed["id"]})
    result = await shop_precheck.run(db, placed["id"], actor_id=ACTOR)
    assert result["result"] == "failed" and "keine Positionen" in result["rules"][0]["detail"]
    future = {"precheck": {"result": "passed", "with_printful_answer": True,
                           "at": (now_utc() + timedelta(minutes=5)).isoformat()}}
    assert not shop_precheck.passed_recently(future)


# ---------------------------------------------------------------- Nachbesserung nach QA (TAB-56)

@pytest.mark.asyncio
async def test_a_print_area_added_to_the_product_after_ordering_does_not_block_the_order(db, provider):
    placed = await placed_order(db, provider)
    item = await first_item(db, placed["id"])
    assert set(item["print_areas"]) == {row["placement"] for row in item["print_files"]}
    product = await db.shop_products.find_one({"id": item["product_id"]}, {"_id": 0})
    extra = {**product["placements"][0], "key": "sleeve_left"}
    await db.shop_products.update_one({"id": item["product_id"]},
                                      {"$set": {"placements": [*product["placements"], extra]}})
    result = await shop_precheck.run(db, placed["id"], actor_id=ACTOR)
    assert levels(result)["print_files"] == "ok", result["rules"][1]["detail"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("field", "value", "text"), [("group", "andere-gruppe", "Größengruppe"),
                                                      ("color_key", "pink", "Farbe")])
async def test_a_base_file_of_another_size_group_or_colour_is_blocked(db, provider, field, value, text):
    placed = await placed_order(db, provider)
    item = await first_item(db, placed["id"])
    base = next(row for row in item["print_files"] if row.get("kind") == "base")
    await db.shop_print_files.update_one({"id": base["file_id"]}, {"$set": {field: value}})
    result = await shop_precheck.run(db, placed["id"], actor_id=ACTOR)
    assert levels(result)["print_files"] == "error" and text in result["rules"][1]["detail"]


@pytest.mark.asyncio
async def test_different_product_options_in_the_printful_answer_are_an_error(db, provider):
    import dataclasses

    placed = await placed_order(db, provider)
    item = await first_item(db, placed["id"])
    answer = answer_for(placed, item)
    line = dataclasses.replace(answer.items[0], options=(("stitch_color", "pink"),))
    result = await shop_precheck.run(db, placed["id"], printful_answer=dataclasses.replace(answer, items=(line,)),
                                     actor_id=ACTOR)
    rule = next(rule for rule in result["rules"] if rule["key"] == "printful_answer")
    assert rule["level"] == "error" and "Produktoptionen" in rule["detail"]
