"""Shop-Seiten, Rest von #1712, durch die echte Anwendung (flow_harness): Größentabelle aus dem Admin, Gamertag-Vorgabe
aus dem Vereinsprofil, die Vorschau mit dem eigenen Gamertag und der Menüeintrag nur bei sichtbarem Shop.

Printful ist der Vertrags-Fake (kein echter Aufruf, kein Konto). Erfundene Testdaten, keine echten Personen."""
import logging
import pathlib
import sys
from io import BytesIO

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_shop_admin_flow import people  # noqa: E402
from test_shop_products_flow import BASE, build, club_designs, design_dir, fake, flow, with_key  # noqa: E402,F401

CLEARED = {"at": "2026-10-27T10:00:00+00:00", "by": "test", "reason": "Testdaten"}
CHART = {"measures": ["Brustweite", "Länge"], "note": "Liegend gemessen, ± 2 cm.",
         "rows": [{"size": "M", "values": [51, 71.04]}, {"size": "L", "values": [56, None]}]}


async def stage(flow, value):
    from services import shop_config

    await flow.db.settings.update_one({"id": shop_config.SETTINGS_ID},
                                      {"$set": {"stage": value, "tax_cleared": CLEARED}}, upsert=True)


async def simple_product(flow, slug="shirt", *, visibility="public", personalization="none"):
    from services import shop_catalog, shop_schema
    from shop_testdata import publish_unchecked

    await shop_schema.apply(flow.db)
    item = await shop_catalog.create_product(flow.db, {
        "slug": slug, "title": f"Produkt {slug}", "base_price_cents": 2490, "personalization": personalization},
        actor_id="test", reason="Testdaten")
    await shop_catalog.create_variant(flow.db, item["id"], {"sku": f"{slug}-M", "label": "M", "size": "M"},
                                      actor_id="test", reason="Testdaten")
    await publish_unchecked(flow.db, item["id"], visibility=visibility)
    return item


async def as_member(flow, user):
    await flow.db.memberships.insert_one({"user_id": user["id"], "member_status": "active"})


def top_keys(answer):
    assert answer.status_code == 200, answer.text
    return [item.get("key") for item in answer.json()["items"]]


# ---------------------------------------------------------------- Größentabelle

@pytest.mark.asyncio
async def test_the_size_chart_is_kept_in_the_admin_and_shown_on_the_product_page(flow):
    who = await people(flow)
    item = await simple_product(flow)
    await stage(flow, "public")
    flow.act_as(who["finanzen"])
    saved = await flow.patch(f"/api/admin/shop/products/{item['id']}", json={"size_chart": CHART, "reason": "Maße"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["changed"] == ["size_chart"]
    product = await flow.db.shop_products.find_one({"id": item["id"]}, {"_id": 0})
    assert product["status"] == "active", "eine Größentabelle ändert weder Druck noch Preis - bleibt veröffentlicht"
    assert product["size_chart"]["rows"][0] == {"size": "M", "values": [51.0, 71.0]}
    flow.act_as(None)
    page = (await flow.get("/api/shop/products/shirt")).json()
    assert page["size_chart"] == {"measures": ["Brustweite", "Länge"], "note": "Liegend gemessen, ± 2 cm.",
                                  "rows": [{"size": "M", "values": [51.0, 71.0]}, {"size": "L", "values": [56.0, None]}]}
    flow.act_as(who["finanzen"])
    removed = await flow.patch(f"/api/admin/shop/products/{item['id']}", json={"size_chart": None, "reason": "weg"})
    assert removed.status_code == 200, removed.text
    flow.act_as(None)
    assert (await flow.get("/api/shop/products/shirt")).json()["size_chart"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("chart, hint", [
    ({"measures": ["Brust"], "rows": [{"size": "M", "values": [51]}, {"size": "m", "values": [52]}]}, "zweimal"),
    ({"measures": ["Brust"], "rows": [{"size": "M", "values": [500]}]}, "400 cm"),
    ({"measures": ["Brust"], "rows": [{"size": "M", "values": [0]}]}, "400 cm"),
    ({"measures": ["Brust", "Länge"], "rows": [{"size": "M", "values": [51]}]}, "je Maß ein Wert"),
    ({"measures": ["Brust", "brust"], "rows": [{"size": "M", "values": [51, 52]}]}, "jedes Maß nur einmal"),
    ({"measures": [""], "rows": [{"size": "M", "values": [51]}]}, "Maß fehlt"),
])
async def test_a_broken_size_chart_is_refused_with_a_reason(flow, chart, hint):
    who = await people(flow)
    item = await simple_product(flow)
    flow.act_as(who["finanzen"])
    answer = await flow.patch(f"/api/admin/shop/products/{item['id']}", json={"size_chart": chart})
    assert answer.status_code == 400 and hint in answer.json()["detail"], answer.text


@pytest.mark.asyncio
async def test_only_finance_may_change_the_size_chart(flow):
    who = await people(flow)
    item = await simple_product(flow)
    for name in ("spieler", "mitglied", "turnierleitung"):
        flow.act_as(who[name])
        answer = await flow.patch(f"/api/admin/shop/products/{item['id']}", json={"size_chart": CHART})
        assert answer.status_code == 403, (name, answer.status_code)


# ---------------------------------------------------------------- Menüeintrag

@pytest.mark.asyncio
async def test_the_shop_is_in_the_menu_only_for_people_who_may_see_it(flow):
    who = await people(flow)
    flow.act_as(None)
    assert "shop" not in top_keys(await flow.get("/api/nav")), "Vorgabe „Aus“: niemand"
    await stage(flow, "admins")
    assert "shop" not in top_keys(await flow.get("/api/nav"))
    flow.act_as(who["mitglied"])
    assert "shop" not in top_keys(await flow.get("/api/nav")), "Test-Betrieb: Mitglieder noch nicht"
    flow.act_as(who["finanzen"])
    keys = top_keys(await flow.get("/api/nav"))
    assert "shop" in keys and keys[-1] == "faq", "FAQ bleibt der letzte Eintrag"
    await stage(flow, "members")
    flow.act_as(who["mitglied"])
    assert "shop" in top_keys(await flow.get("/api/nav"))
    flow.act_as(who["spieler"])
    assert "shop" not in top_keys(await flow.get("/api/nav"))
    flow.act_as(None)
    assert "shop" not in top_keys(await flow.get("/api/nav"))
    await stage(flow, "public")
    assert "shop" in top_keys(await flow.get("/api/nav")), "öffentlich: auch Gäste"


@pytest.mark.asyncio
async def test_the_menu_tells_the_cart_whether_it_may_ask(flow):
    """Der Warenkorb im Kopf fragt nur mit Zugang (#3134) - sonst stünde auf jeder Seite eine 404 in der Konsole."""
    who = await people(flow)
    flow.act_as(who["mitglied"])
    answer = await flow.get("/api/nav")
    assert answer.json()["shop"] is False, "Vorgabe „Aus“"
    await stage(flow, "members")
    answer = await flow.get("/api/nav")
    assert answer.json()["shop"] is True
    await flow.db.cms_nav.insert_one({"id": "main_nav", "items": [
        {"key": "shop", "to": "/shop", "label": "Fanshop", "visible": False, "order": 7}]})
    answer = await flow.get("/api/nav")
    assert "shop" not in top_keys(answer) and answer.json()["shop"] is True, "ausgeblendeter Eintrag, Shop bleibt offen"


@pytest.mark.asyncio
async def test_a_shop_entry_hidden_in_the_editor_stays_hidden_and_an_old_menu_gets_it(flow):
    await stage(flow, "public")
    flow.act_as(None)
    await flow.db.cms_nav.insert_one({"id": "main_nav", "items": [
        {"key": "home", "to": "/", "label": "Start", "visible": True, "order": 0},
        {"key": "faq", "to": "/faq", "label": "FAQ", "visible": True, "order": 7}]})
    keys = top_keys(await flow.get("/api/nav"))
    assert "shop" in keys and keys[-1] == "faq", "ein gespeichertes Menü bekommt den Eintrag vor der FAQ dazu"
    await flow.db.cms_nav.update_one({"id": "main_nav"}, {"$push": {"items": {
        "key": "shop", "to": "/shop", "label": "Fanshop", "visible": False, "order": 7}}})
    assert "shop" not in top_keys(await flow.get("/api/nav"))


# ---------------------------------------------------------------- Gamertag-Vorgabe und Vorschau

async def club_profile(flow, user, gamertag, *, dolibarr=True):
    await flow.db.club_member_profiles.insert_one({
        "id": f"profil-{user['id']}", "user_id": user["id"], "gamertag": gamertag, "display_name": "Testmitglied",
        "dolibarr_member_id": 4711 if dolibarr else None, "source": "member"})


@pytest.fixture(autouse=True)
def template_images(monkeypatch):
    """Vorlagenbilder von Printful nie aus dem Netz - ein leeres PNG über den Transport des Adapters."""
    import httpx
    from PIL import Image

    from services import shop_print_templates

    out = BytesIO()
    Image.new("RGBA", (1000, 1000), (0, 0, 0, 0)).save(out, format="PNG")
    monkeypatch.setattr(shop_print_templates, "IMAGE_TRANSPORT", httpx.MockTransport(
        lambda request: httpx.Response(200, content=out.getvalue(), headers={"content-type": "image/png"})))


async def built_shop(flow) -> tuple[dict, str]:
    """Das Testshirt mit Gamertag auf der Vorderseite (aus der Produktverwaltung), veröffentlicht für Mitglieder."""
    from shop_testdata import publish_unchecked

    await with_key(flow)
    await club_designs(flow)
    who = await people(flow)
    flow.act_as(who["finanzen"])
    product_id = await build(flow)
    await publish_unchecked(flow.db, product_id, visibility="members")
    await stage(flow, "members")
    slug = (await flow.db.shop_products.find_one({"id": product_id}, {"_id": 0, "slug": 1}))["slug"]
    return who, slug


@pytest.mark.asyncio
async def test_members_get_their_gamertag_from_the_club_profile_as_a_suggestion(flow, fake):
    who, slug = await built_shop(flow)
    await club_profile(flow, who["mitglied"], "  Loewe   Eins ")
    flow.act_as(who["mitglied"])
    page = (await flow.get(f"/api/shop/products/{slug}")).json()
    assert page["gamertag_default"] == "Loewe Eins"
    assert page["preview_areas"] == [{"key": "front", "label": "Vorderseite", "gamertag": True, "number": False}]
    other = await flow.add_user(role="player", name="anderes-mitglied")
    await as_member(flow, other)
    await club_profile(flow, other, "Nur Website", dolibarr=False)
    flow.act_as(other)
    page = (await flow.get(f"/api/shop/products/{slug}")).json()
    assert page["gamertag_default"] is None, "nur das Profil aus dem Dolibarr-Abgleich - nie ein fremdes"


@pytest.mark.asyncio
async def test_the_preview_shows_the_own_gamertag_as_png_only_for_members(flow, fake):
    from PIL import Image

    who, slug = await built_shop(flow)
    url = f"/api/shop/products/{slug}/preview"
    flow.act_as(who["mitglied"])
    first = await flow.post(url, json={"placement": "front", "color": "Black", "gamertag": "Loewe Eins"})
    assert first.status_code == 200, first.text
    assert first.headers["content-type"] == "image/png" and first.headers["cache-control"] == "private, no-store"
    with Image.open(BytesIO(first.content)) as img:
        assert img.format == "PNG"
    second = await flow.post(url, json={"placement": "front", "color": "Black", "gamertag": "Rudel Zwei"})
    empty = await flow.post(url, json={"placement": "front", "color": "Black", "gamertag": None})
    assert second.status_code == 200 and empty.status_code == 200
    assert len({first.content, second.content, empty.content}) == 3, "jeder Name sein eigenes Druckbild"
    # Kein Platz für einen Namen, eine fremde Farbe, ein Emoji - klar abgelehnt.
    assert (await flow.post(url, json={"placement": "back", "color": "Black", "gamertag": "X1"})).status_code == 404
    assert (await flow.post(url, json={"placement": "front", "color": "Pink", "gamertag": "X1"})).status_code == 404
    emoji = await flow.post(url, json={"placement": "front", "color": "Black", "gamertag": "Löwe 🦁"})
    assert emoji.status_code == 400 and "Emojis" in emoji.json()["detail"]
    wide = await flow.post(url, json={"placement": "front", "color": "Black", "gamertag": "WWWWWWWWWWWWWWW"})
    assert wide.status_code == 400 and "zu breit" in wide.json()["detail"], "wie die Bestelldatei: passt nicht"
    unknown = await flow.post(url, json={"placement": "front", "color": "Black", "price_cents": 1})
    assert unknown.status_code == 422, "nur Fläche, Farbe und Gamertag"
    # Finanzen ohne Mitgliedschaft sehen den Shop, aber die Vorschau mit Gamertag ist Mitgliedersache.
    flow.act_as(who["finanzen"])
    members_only = await flow.post(url, json={"placement": "front", "color": "Black", "gamertag": "X1"})
    assert members_only.status_code == 403 and "nur für Mitglieder" in members_only.json()["detail"]
    flow.act_as(who["spieler"])
    assert (await flow.post(url, json={"placement": "front", "color": "Black", "gamertag": "X1"})).status_code == 404
    flow.act_as(None)
    assert (await flow.post(url, json={"placement": "front", "color": "Black", "gamertag": "X1"})).status_code == 401


@pytest.mark.asyncio
async def test_the_word_filter_runs_before_the_preview_and_the_name_never_reaches_the_log(flow, fake, caplog,
                                                                                         monkeypatch):
    from services import shop_gamertag

    async def blocked(_db, _text, _rules):
        raise shop_gamertag.ShopError(shop_gamertag.FILTERED)

    who, slug = await built_shop(flow)
    flow.act_as(who["mitglied"])
    caplog.set_level(logging.DEBUG)
    ok = await flow.post(f"/api/shop/products/{slug}/preview",
                         json={"placement": "front", "color": "White", "gamertag": "Geheim Neun"})
    assert ok.status_code == 200, ok.text
    monkeypatch.setattr(shop_gamertag, "check_words", blocked)
    refused = await flow.post(f"/api/shop/products/{slug}/preview",
                              json={"placement": "front", "color": "White", "gamertag": "Geheim Neun"})
    assert refused.status_code == 400 and "Wortfilter" in refused.json()["detail"]
    assert "Geheim Neun" not in caplog.text, [line for line in caplog.text.splitlines() if "Geheim Neun" in line]
    assert not await flow.db.shop_gamertag_files.count_documents({}), "die Vorschau legt nichts ab"


@pytest.mark.asyncio
async def test_the_preview_is_rate_limited_per_account(flow, fake, monkeypatch, still_rate_limit_clock):
    from routes import shop_buyer_routes

    monkeypatch.setitem(shop_buyer_routes.LIMITS, "preview", (2, 60))
    who, slug = await built_shop(flow)
    flow.act_as(who["mitglied"])
    body = {"placement": "front", "color": "Black", "gamertag": "Loewe Eins"}
    codes = [(await flow.post(f"/api/shop/products/{slug}/preview", json=body)).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
