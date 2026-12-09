"""Versand und Lieferzeit im Shop (#1715): Schätzung von Printful, Ersatzpauschale bei Ausfall, Einfrieren.

Der Versandpreis kommt aus der Kostenschätzung des ganzen Warenkorbs (#2135), die Lieferzeit aus
``POST /v2/shipping-rates`` (Versandart STANDARD). Printful ist der Vertrags-Fake über den echten Adapter - kein echter
Aufruf, nie Produktion. Erfundene Testdaten."""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from services import shop_orders, shop_pricing  # noqa: E402
from services.shop_fulfillment import (  # noqa: E402
    CatalogVariantId, DeliveryEstimate, DraftLine, FulfillmentInvalid, Placement)
from test_shop_pricing_unit import NAME, order, public_base, ready_product  # noqa: E402,F401
from test_shop_products_unit import BLACK_L, WHITE_M, db, design_dir, fake, provider, variant_for  # noqa: E402,F401

FILE = "https://lsw.example.test/druck/datei.png"


def line(variant=WHITE_M, quantity=1, options=()):
    return DraftLine(variant=CatalogVariantId(variant), quantity=quantity,
                     placements=(Placement(placement="front", technique="dtg", file_url=FILE),), options=options)


async def cart(db, provider):
    product = await ready_product(db, provider)
    white = await variant_for(db, product["id"], WHITE_M)
    black = await variant_for(db, product["id"], BLACK_L)
    return [{"variant_id": white["id"], "quantity": 2, "gamertag": NAME},
            {"variant_id": black["id"], "quantity": 1, "gamertag": NAME}]


# ---------------------------------------------------------------- Adapter

@pytest.mark.asyncio
async def test_the_delivery_estimate_sends_no_files_and_no_person_and_reads_standard(db, provider, fake):
    estimate = await provider.delivery_estimate((line(), line(BLACK_L, 2)), country_code="AT", zip_code="8010")
    assert estimate == DeliveryEstimate(shipping="STANDARD", min_days=3, max_days=5, min_date="2026-12-15",
                                        max_date="2026-12-19")
    (call,) = fake.calls_to("calculateShppingRates")
    assert call["body"]["recipient"] == {"country_code": "AT", "zip": "8010"}
    assert call["body"]["currency"] == "EUR"
    assert call["body"]["order_items"][0] == {"source": "catalog", "catalog_variant_id": WHITE_M, "quantity": 1,
                                              "placements": [{"placement": "front", "technique": "dtg"}]}
    assert FILE not in str(call["body"]), "keine Druckdatei an die Versandschätzung"


@pytest.mark.asyncio
async def test_missing_or_broken_delivery_fields_stay_empty_and_an_unoffered_method_is_none(db, provider, fake):
    fake.delivery = {}
    empty = await provider.delivery_estimate((line(),), country_code="AT", zip_code="8010")
    assert empty == DeliveryEstimate(shipping="STANDARD") and empty.known is False
    assert shop_pricing.delivery_view(empty, at="jetzt") is None
    # Nur paarweise und plausibel: verkehrte Reihenfolge oder ein halbes Paar bleibt leer.
    fake.delivery = {"min_delivery_days": 6, "max_delivery_days": 2, "min_delivery_date": "2026-12-15",
                     "max_delivery_date": "2026-12-19"}
    half = await provider.delivery_estimate((line(),), country_code="AT", zip_code="8010")
    assert (half.min_days, half.max_days, half.min_date, half.max_date) == (None, None, "2026-12-15", "2026-12-19")
    fake.shipping_methods = ("EXPRESS",)
    assert await provider.delivery_estimate((line(),), country_code="AT", zip_code="8010") is None


@pytest.mark.asyncio
async def test_the_delivery_estimate_refuses_bad_input_and_reports_printful_errors(db, provider, fake):
    with pytest.raises(ValueError):
        await provider.delivery_estimate((), country_code="AT", zip_code="8010")
    with pytest.raises(ValueError):
        await provider.delivery_estimate((line(),), country_code="Austria", zip_code="8010")
    with pytest.raises(ValueError):
        await provider.delivery_estimate((line(),), country_code="AT", zip_code="8010", shipping="standard")
    with pytest.raises(FulfillmentInvalid):
        await provider.delivery_estimate((line(variant=999999),), country_code="AT", zip_code="8010")


# ---------------------------------------------------------------- Kasse

@pytest.mark.asyncio
async def test_the_checkout_shows_printful_shipping_and_delivery_time(db, provider, fake):
    lines = await cart(db, provider)
    quote = await shop_orders.quote_cart(db, lines, provider=provider, country="AT", zip_code="8010")
    # Versand einmal 4,95 € netto + 20 % = 5,94 € - der Wert aus der Schätzung von Printful.
    assert quote["shipping_source"] == "estimate" and quote["shipping_cents"] == 594
    delivery = quote["delivery"]
    assert {key: delivery[key] for key in ("shipping", "min_days", "max_days", "min_date", "max_date")} == {
        "shipping": "STANDARD", "min_days": 3, "max_days": 5, "min_date": "2026-12-15", "max_date": "2026-12-19"}
    assert delivery["estimated_at"]


@pytest.mark.asyncio
async def test_a_failing_delivery_estimate_never_blocks_the_checkout(db, provider, fake):
    lines = await cart(db, provider)
    fake.fail(500, operation="calculateShppingRates", times=1)
    quote = await shop_orders.quote_cart(db, lines, provider=provider, country="AT", zip_code="8010")
    assert quote["source"] == "printful_estimate" and quote["shipping_cents"] == 594 and quote["delivery"] is None


@pytest.mark.asyncio
async def test_printful_down_uses_the_flat_rate_at_the_checkout(db, provider, fake):
    lines = await cart(db, provider)
    await db.settings.update_one({"id": "shop"}, {"$set": {"id": "shop", "fallback_shipping_cents": 690}}, upsert=True)
    fake.fail(500, operation="createOrderEstimationTask", times=1)
    quote = await shop_orders.quote_cart(db, lines, provider=provider, country="AT", zip_code="8010")
    assert quote["source"] == "fallback" and quote["shipping_source"] == "fallback"
    assert quote["shipping_cents"] == 690 and quote["delivery"] is None


# ---------------------------------------------------------------- Bestellung

@pytest.mark.asyncio
async def test_the_order_freezes_shipping_and_delivery_and_asks_printful_only_once(db, provider, fake):
    lines = await cart(db, provider)
    placed, created = await order(db, provider, lines)
    frozen = placed["frozen"]
    assert created and frozen["shipping_source"] == "estimate" and frozen["shipping_cents"] == 594
    assert (frozen["delivery"]["min_date"], frozen["delivery"]["max_date"]) == ("2026-12-15", "2026-12-19")
    # Die Rechnung zeigt genau den Versand aus der Schätzung von Printful.
    items = await shop_orders.items_for(db, placed["id"])
    (shipping_line,) = [row for row in shop_pricing.invoice_lines(placed, items) if row["kind"] == "shipping"]
    assert shipping_line["total_cents"] == 594
    # Eingefroren: eine spätere Antwort von Printful ändert die Bestellung nicht, derselbe Aufruf fragt nichts.
    fake.delivery = {"min_delivery_days": 9, "max_delivery_days": 12, "min_delivery_date": "2027-01-04",
                     "max_delivery_date": "2027-01-08"}
    fake.calls.clear()
    again, created = await order(db, provider, lines)
    assert created is False and again["frozen"] == frozen and fake.calls == []
    stored = await db.shop_orders.find_one({"id": placed["id"]}, {"_id": 0})
    assert stored["frozen"]["delivery"] == frozen["delivery"]
    events = await shop_orders.events_for(db, placed["id"])
    assert [event["kind"] for event in events] == ["order.placed"]


@pytest.mark.asyncio
async def test_printful_down_orders_with_the_flat_rate_and_marks_it_for_the_treasurer(db, provider, fake):
    lines = await cart(db, provider)
    await db.settings.update_one({"id": "shop"}, {"$set": {"id": "shop", "fallback_shipping_cents": 690}}, upsert=True)
    fake.fail(500, operation="createOrderEstimationTask", times=5)
    placed, created = await order(db, provider, lines, key="bestellung-1715-pauschale")
    frozen = placed["frozen"]
    assert created and frozen["shipping_source"] == "fallback" and frozen["shipping_cents"] == 690
    assert frozen["delivery"] is None
    events = await shop_orders.events_for(db, placed["id"])
    assert [event["kind"] for event in events] == ["order.placed", "order.shipping_fallback"]
    assert events[1]["data"] == {"shipping_cents": 690}
    # Mit einer Schätzung des Aufrufers ist es keine Pauschale - keine Markierung.
    plain, _ = await order(db, provider, lines, key="bestellung-1715-schaetzung", estimate=490, use_provider=False)
    assert plain["frozen"]["shipping_source"] == "estimate"
    assert [event["kind"] for event in await shop_orders.events_for(db, plain["id"])] == ["order.placed"]
