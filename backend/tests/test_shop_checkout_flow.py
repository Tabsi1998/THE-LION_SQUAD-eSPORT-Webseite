"""Kasse des Shops (#1714) durch die echte Anwendung (flow_harness): Anmeldung und Shop-Zugang, Positionen nur aus dem
eigenen Warenkorb, Anschriften getrennt und nur Österreich, Vorschau und Bedingungen, Doppelklick und Reload ohne
zweite Bestellung, leerer Warenkorb danach, Zusammenfassung mit Überweisung und Zahlungsziel.

Erfundene Testdaten, keine echten Personen."""
import asyncio
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402

CART, CHECKOUT, QUOTE, ORDERS = "/api/shop/cart", "/api/shop/checkout", "/api/shop/checkout/quote", \
    "/api/shop/checkout/orders"
BILLING = {"name": "Testperson Eins", "street": "Probegasse 1", "zip": "1010", "city": "Wien", "country": "AT"}
SHIPPING = {"recipient": "Testperson Zwei", "street": "Musterweg 2/3", "zip": "8010", "city": "Graz", "country": "AT"}


@pytest.fixture(autouse=True)
def mockups_ready(monkeypatch):
    """Die Kasse sperrt ohne Gamertag-Mockup (#1710) - das prüfen ``test_shop_buyer_mockups_*``. Hier geht es um den
    Rest der Kasse, daher gilt jedes Mockup als fertig."""
    from services import shop_buyer_mockups

    async def nothing_missing(*_args, **_kwargs):
        return None

    monkeypatch.setattr(shop_buyer_mockups, "missing_for_order", nothing_missing)


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def shop(flow, *, stage="members", visibility="members", personalization="gamertag"):
    from services import shop_config
    from test_shop_model_unit import catalog

    product, variant = await catalog(flow.db, personalization=personalization)
    await flow.db.shop_products.update_one({"id": product["id"]}, {"$set": {"visibility": visibility}})
    await flow.db.settings.update_one({"id": shop_config.SETTINGS_ID},
                                      {"$set": {"stage": stage, "fallback_shipping_cents": 590}}, upsert=True)
    return product, variant


async def member(flow, name="mitglied"):
    user = await flow.add_user(role="player", name=name)
    await flow.db.memberships.insert_one({"user_id": user["id"], "member_status": "active"})
    flow.act_as(user)
    return user


# Fallback ohne Printful: 2 × 24,90 € plus Ersatzpauschale 5,90 € - was die Kasse vor dem Knopf zeigt.
TOTAL = 2 * 2490 + 590


def order_body(key="kasse-0001", **extra):
    from services import shop_checkout

    return {"idempotency_key": key, "billing_address": dict(BILLING), "shipping_address": dict(SHIPPING),
            "terms_version": shop_checkout.TERMS["version"], "preview_confirmed": True,
            "expected_total_cents": TOTAL, **extra}


async def fill_cart(flow, variant, *, gamertag="Testlöwe", quantity=2):
    answer = await flow.put(CART, json={"items": [{"variant_id": variant["id"], "quantity": quantity,
                                                   "gamertag": gamertag}]})
    assert answer.status_code == 200, answer.text
    return answer.json()


# ---------------------------------------------------------------- Zugang

@pytest.mark.asyncio
async def test_guests_get_401_and_people_without_shop_access_get_404(flow):
    await shop(flow, stage="members")
    flow.act_as(None)
    for method, url in (("get", CART), ("get", CHECKOUT), ("post", ORDERS), ("get", "/api/shop/orders/mine/x")):
        answer = await getattr(flow, method)(url, **({"json": order_body()} if method == "post" else {}))
        assert answer.status_code == 401, (url, answer.status_code)
    player = await flow.add_user(role="player", name="spieler")  # angemeldet, aber kein Mitglied
    flow.act_as(player)
    for url in (CART, CHECKOUT):
        answer = await flow.get(url)
        assert answer.status_code == 404 and "Mitglied" not in answer.text
    await member(flow)
    assert (await flow.get(CHECKOUT)).status_code == 200


@pytest.mark.asyncio
async def test_with_the_shop_off_even_members_get_404(flow):
    await shop(flow, stage="off")
    await member(flow)
    assert (await flow.get(CART)).status_code == 404


# ---------------------------------------------------------------- Bestellen

@pytest.mark.asyncio
async def test_member_orders_from_the_cart_and_gets_a_transfer_summary(flow):
    _product, variant = await shop(flow)
    me = await member(flow)
    await fill_cart(flow, variant)
    overview = (await flow.get(CHECKOUT)).json()
    assert overview["preview_positions"] == [1] and overview["terms"]["draft"] is True
    assert overview["payment"]["due_days"] == 14 and overview["countries"] == ["AT"]
    quote = await flow.post(QUOTE, json={"shipping_address": dict(SHIPPING)})
    assert quote.status_code == 200, quote.text
    answer = await flow.post(ORDERS, json=order_body())
    assert answer.status_code == 200, answer.text
    data = answer.json()
    assert data["created"] is True
    order = data["order"]
    assert order["amounts"]["total_cents"] == quote.json()["total_cents"]
    assert order["items"][0]["gamertag"] == "Testlöwe" and order["items"][0]["quantity"] == 2
    assert order["shipping_address"]["recipient"] == "Testperson Zwei"
    assert order["billing_address"]["name"] == "Testperson Eins"
    payment = order["payment"]
    assert payment["method"] == "transfer" and payment["due_days"] == 14 and payment["due_date"]
    assert payment["reference"].startswith("LSW-") and payment["amount_cents"] == order["amounts"]["total_cents"]
    assert payment["bank"] is None and payment["bank_note"]  # ohne Dolibarr: Hinweis auf die Rechnung
    assert "Zahlung" in payment["note"]
    # Der Warenkorb ist danach leer.
    assert (await flow.get(CART)).json()["items"] == []
    stored = await flow.db.shop_orders.find_one({"id": order["id"]}, {"_id": 0})
    assert stored["user_id"] == me["id"] and stored["frozen"]["buyer_kind"] == "member"
    assert stored["checkout"]["terms_version"] and stored["checkout"]["preview_confirmed"] is True
    assert stored["frozen"]["payment_rules"] == {"reminder_days": [10, 17], "overdue_after_days": 14,
                                                 "cancel_procedure": "manual"}
    assert stored["billing_address"]["source"] == "checkout" and stored["shipping_address"]["city"] == "Graz"
    mine = await flow.get(f"/api/shop/orders/mine/{order['id']}")
    assert mine.status_code == 200 and mine.json()["id"] == order["id"]


@pytest.mark.asyncio
async def test_double_click_and_reload_make_one_order(flow):
    _product, variant = await shop(flow)
    await member(flow)
    await fill_cart(flow, variant)
    first, second = await asyncio.gather(flow.post(ORDERS, json=order_body()), flow.post(ORDERS, json=order_body()))
    assert first.status_code == 200 and second.status_code == 200, (first.text, second.text)
    assert first.json()["order"]["id"] == second.json()["order"]["id"]
    assert sorted([first.json()["created"], second.json()["created"]]) == [False, True]
    reload = await flow.post(ORDERS, json=order_body())  # Reload: Warenkorb leer, derselbe Schlüssel
    assert reload.status_code == 200 and reload.json()["created"] is False
    assert reload.json()["order"]["id"] == first.json()["order"]["id"]
    assert await flow.db.shop_orders.count_documents({}) == 1
    assert await flow.db.shop_order_items.count_documents({}) == 1
    fresh = await flow.post(ORDERS, json=order_body(key="kasse-0002"))  # neuer Versuch ohne Warenkorb
    assert fresh.status_code == 400 and "leer" in fresh.json()["detail"]


@pytest.mark.asyncio
async def test_terms_preview_and_country_are_required(flow):
    _product, variant = await shop(flow)
    await member(flow)
    await fill_cart(flow, variant)
    cases = (
        ({"terms_version": "alt"}, "Bedingungen"),
        ({"preview_confirmed": False}, "Vorschau"),
        ({"shipping_address": {**SHIPPING, "country": "DE"}}, "Österreich"),
        ({"billing_address": {**BILLING, "country": "DE"}}, "Österreich"),
        ({"shipping_address": {**SHIPPING, "street": ""}}, "Lieferanschrift"),
    )
    cases += (
        ({"shipping_address": {**SHIPPING, "zip": "80100"}}, "vier Ziffern"),
        ({"billing_address": {**BILLING, "zip": "10a0"}}, "vier Ziffern"),
        ({"expected_total_cents": None}, "Gesamtbetrag"),
    )
    for extra, word in cases:
        answer = await flow.post(ORDERS, json=order_body(**extra))
        assert answer.status_code == 400 and word in answer.json()["detail"], (extra, answer.text)
    assert await flow.db.shop_orders.count_documents({}) == 0
    assert len((await flow.get(CART)).json()["items"]) == 1  # der Warenkorb bleibt


@pytest.mark.asyncio
async def test_the_request_can_not_bring_lines_prices_or_a_role(flow):
    _product, variant = await shop(flow)
    await member(flow)
    await fill_cart(flow, variant)
    for extra in ({"lines": [{"variant_id": variant["id"], "quantity": 20}]}, {"buyer_kind": "member"},
                  {"total_cents": 1}, {"billing_address": {**BILLING, "source": "dolibarr"}}):
        answer = await flow.post(ORDERS, json=order_body(**extra))
        assert answer.status_code == 422, (extra, answer.status_code)
    assert await flow.db.shop_orders.count_documents({}) == 0


@pytest.mark.asyncio
async def test_a_foreign_order_is_404(flow):
    _product, variant = await shop(flow)
    await member(flow)
    await fill_cart(flow, variant)
    order = (await flow.post(ORDERS, json=order_body())).json()["order"]
    await member(flow, name="anderes-mitglied")
    assert (await flow.get(f"/api/shop/orders/mine/{order['id']}")).status_code == 404



@pytest.mark.asyncio
async def test_a_different_total_than_shown_orders_nothing(flow):
    _product, variant = await shop(flow)
    await member(flow)
    await fill_cart(flow, variant)
    answer = await flow.post(ORDERS, json=order_body(expected_total_cents=TOTAL - 1))
    assert answer.status_code == 409 and "Gesamtbetrag" in answer.json()["detail"]
    assert await flow.db.shop_orders.count_documents({}) == 0
    quote = (await flow.post(QUOTE, json={"shipping_address": dict(SHIPPING)})).json()
    assert quote["total_cents"] == TOTAL  # die Kasse zeigt genau diesen Betrag


@pytest.mark.asyncio
async def test_an_old_key_never_empties_a_new_cart(flow):
    _product, variant = await shop(flow)
    await member(flow)
    await fill_cart(flow, variant)
    first = (await flow.post(ORDERS, json=order_body())).json()["order"]
    # Neuer Warenkorb mit anderem Inhalt, dann ein alter Tab mit dem alten Schlüssel: 409, der Warenkorb bleibt.
    await fill_cart(flow, variant, quantity=1, gamertag="Neuer Löwe")
    again = await flow.post(ORDERS, json=order_body())
    assert again.status_code == 409 and "neu laden" in again.json()["detail"]
    cart = (await flow.get(CART)).json()
    assert [(row["quantity"], row["gamertag"]) for row in cart["items"]] == [(1, "Neuer Löwe")]
    # Nach dem Reload führt die Kasse mit dem alten Schlüssel zur Bestellung.
    overview = (await flow.get(CHECKOUT, params={"key": "kasse-0001"})).json()
    assert overview["placed_order_id"] == first["id"]
    assert (await flow.get(CHECKOUT, params={"key": "kasse-unbekannt"})).json()["placed_order_id"] is None
    assert await flow.db.shop_orders.count_documents({}) == 1


@pytest.mark.asyncio
async def test_the_repeated_call_empties_the_same_cart_again(flow):
    _product, variant = await shop(flow)
    await member(flow)
    await fill_cart(flow, variant)
    first = (await flow.post(ORDERS, json=order_body())).json()["order"]
    # Derselbe Inhalt kommt zurück (etwa ein zweiter Tab speichert den alten Stand): der wiederholte Aufruf leert ihn.
    await fill_cart(flow, variant)
    again = await flow.post(ORDERS, json=order_body())
    assert again.status_code == 200 and again.json()["created"] is False
    assert again.json()["order"]["id"] == first["id"]
    assert (await flow.get(CART)).json()["items"] == []
    assert await flow.db.shop_orders.count_documents({}) == 1


@pytest.mark.asyncio
async def test_double_click_fallback_returns_the_winners_order(flow, monkeypatch):
    # Der zweite Klick sah noch keine Bestellung, findet dann aber einen leeren Warenkorb - die erste Anfrage hat in
    # der Zwischenzeit bestellt. Er bekommt deren Bestellung statt „Warenkorb leer“.
    from services import shop_checkout

    _product, variant = await shop(flow)
    me = await member(flow)
    await fill_cart(flow, variant)
    winner = (await flow.post(ORDERS, json=order_body())).json()["order"]
    await fill_cart(flow, variant)
    await flow.db.shop_carts.delete_many({"user_id": me["id"]})
    original, calls = shop_checkout._order_for_key, []

    async def first_none(db, key):
        calls.append(key)
        return None if len(calls) == 1 else await original(db, key)

    monkeypatch.setattr(shop_checkout, "_order_for_key", first_none)
    answer = await flow.post(ORDERS, json=order_body())
    assert answer.status_code == 200 and answer.json()["created"] is False, answer.text
    assert answer.json()["order"]["id"] == winner["id"] and len(calls) == 2


@pytest.mark.asyncio
async def test_cart_quote_and_order_are_rate_limited_per_account(flow, monkeypatch, still_rate_limit_clock):
    # Überlastung (Bedrohungsmodell): Schreiben in Warenkorb und Kasse ist je Konto gedrosselt - hier auf 2 gesenkt.
    from routes import shop_buyer_routes

    monkeypatch.setattr(shop_buyer_routes, "LIMITS", {"cart": (2, 60), "quote": (2, 60), "order": (2, 300)})
    _product, variant = await shop(flow)
    await member(flow)
    for _ in range(2):
        await fill_cart(flow, variant)
    busy = await flow.put(CART, json={"items": [{"variant_id": variant["id"], "quantity": 1}]})
    assert busy.status_code == 429
    for _ in range(2):
        assert (await flow.post(QUOTE, json={"shipping_address": dict(SHIPPING)})).status_code == 200
    assert (await flow.post(QUOTE, json={"shipping_address": dict(SHIPPING)})).status_code == 429
    for index in range(2):
        await flow.post(ORDERS, json=order_body(key=f"kasse-drossel-{index}"))
    assert (await flow.post(ORDERS, json=order_body(key="kasse-drossel-9"))).status_code == 429
    other = await member(flow, name="zweites-mitglied")  # ein anderes Konto hat sein eigenes Kontingent
    assert other and (await flow.get(CART)).status_code == 200
    assert (await flow.post(QUOTE, json={"shipping_address": dict(SHIPPING)})).status_code != 429
