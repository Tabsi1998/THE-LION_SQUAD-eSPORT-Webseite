"""Version vergleichen (#1707): jede Änderung am Aufbau legt die Fassung davor ab, und der Vergleich nennt, was sich an
Flächen, Ebenen und Motiven, Angebot, Preisen und Stand geändert hat.

Printful ist der Vertrags-Fake über den echten Adapter - kein echter Aufruf. Designs, Produkte und Personen sind
erfunden."""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from services import shop_catalog, shop_product_versions, shop_products  # noqa: E402
from services.shop_common import ShopError  # noqa: E402
from test_shop_products_unit import (  # noqa: E402,F401 - Fixtures und Helfer der Produktverwaltung
    BACK, BY, GAMERTAG, LION, PLACEMENTS, configured, db, design, design_dir, fake, provider)


def texts(view: dict, group: str | None = None) -> list[str]:
    return [item["text"] for item in view["changes"] if group is None or item["group"] == group]


@pytest.mark.asyncio
async def test_every_saved_step_keeps_the_version_before(db, provider):
    product = await configured(db, provider, accept=False, generate=False)
    rows = await shop_catalog.product_versions(db, product["id"])
    # Schritt 1 (Printful-Produkt), Schritt 2 (Angebot), Schritt 3 (Aufbau): je eine Fassung davor.
    assert [row["cause"] for row in rows] == ["layout", "offer", "setup"]
    assert rows[0]["version"] == product["version"] - 1 and rows[0]["setup"]["placements"] in (None, [])
    assert rows[0]["replaced_by"] == BY["actor_id"] and "_id" not in rows[0]


@pytest.mark.asyncio
async def test_a_refused_change_leaves_no_version(db, provider):
    product = await configured(db, provider, accept=False, generate=False)
    count = len(await shop_catalog.product_versions(db, product["id"]))
    with pytest.raises(ShopError):
        await shop_products.set_layout(db, product["id"], [{"key": "front", "layers": [{**LION, "offset_x_cm": -10}]}],
                                       included_placement=None, **BY)
    # Gleicher Aufbau noch einmal: nichts gespeichert, also auch keine Fassung.
    await shop_products.set_layout(db, product["id"], PLACEMENTS, included_placement="front", **BY)
    assert len(await shop_catalog.product_versions(db, product["id"])) == count


@pytest.mark.asyncio
async def test_the_comparison_names_moved_layers_new_motifs_areas_and_prices(db, provider):
    product = await configured(db, provider)
    await design(db, "loewe-gold", "front_right", [])
    changed = [{"key": "front", "layers": [{**LION, "width_cm": 9.5, "offset_x_cm": 1.25,
                                            "motif": {"key": "loewe-gold", "by_color": {"White": "loewe-schwarz"}}},
                                           GAMERTAG]}]
    await shop_products.set_layout(db, product["id"], changed, included_placement="front", **BY)
    view = await shop_product_versions.versions_view(db, product["id"])
    assert view["versions"][0]["cause"] == "layout" and view["against"] == view["versions"][0]["id"]
    assert texts(view, "areas") == ["Fläche „Rückseite“ entfernt"]
    layers = texts(view, "layers")
    assert "„Vorderseite“, Ebene 1: Motiv „loewe-weiss“ → „loewe-gold“" in layers
    assert any("Ausnahme für Weiß – → „loewe-schwarz“" in line for line in layers)
    assert any("Breite 8,9 cm → 9,5 cm" in line for line in layers)
    assert any("Versatz waagrecht 0 cm → 1,25 cm" in line for line in layers)
    assert not texts(view, "prices") and not texts(view, "status")


@pytest.mark.asyncio
async def test_accepted_prices_keep_the_old_prices_to_compare(db, provider, fake):
    product = await configured(db, provider, accept=False)
    await shop_products.accept_prices(db, product["id"], **BY)
    view = await shop_product_versions.versions_view(db, product["id"])
    assert view["versions"][0]["cause"] == "prices"
    prices = texts(view, "prices")
    assert len(prices) == 4 and all("kein Preis →" in line and "€" in line for line in prices), prices
    # Noch einmal übernehmen ändert keinen Preis - keine neue Fassung.
    count = len(view["versions"])
    await shop_products.accept_prices(db, product["id"], **BY)
    assert len((await shop_product_versions.versions_view(db, product["id"]))["versions"]) == count


@pytest.mark.asyncio
async def test_an_earlier_version_can_be_chosen_and_unknown_ones_are_refused(db, provider):
    product = await configured(db, provider, accept=False, generate=False)
    rows = await shop_catalog.product_versions(db, product["id"])
    oldest = rows[-1]
    view = await shop_product_versions.versions_view(db, product["id"], against=oldest["id"])
    assert view["against"] == oldest["id"]
    assert any(line.startswith("Farbe neu: ") for line in texts(view, "offer"))
    assert any(line.startswith("Fläche „Vorderseite“ neu") for line in texts(view, "areas"))
    with pytest.raises(LookupError):
        await shop_product_versions.versions_view(db, product["id"], against="gibt-es-nicht")


@pytest.mark.asyncio
async def test_only_the_latest_versions_are_kept(db, provider, monkeypatch):
    monkeypatch.setattr(shop_catalog, "MAX_VERSIONS", 3)
    product = await configured(db, provider, accept=False, generate=False)
    for width in (9.0, 9.2, 9.4):
        await shop_products.set_layout(db, product["id"], [{"key": "front", "layers": [{**LION, "width_cm": width}]},
                                                           {"key": "back", "layers": [BACK]}],
                                       included_placement="front", **BY)
    rows = await shop_catalog.product_versions(db, product["id"])
    assert len(rows) == 3 and await db.shop_product_versions.count_documents({"product_id": product["id"]}) == 3


def test_the_same_version_has_no_changes_and_status_is_named():
    snapshot = {"setup": {"status": "draft", "placements": [{"key": "front", "layers": [LION]}]}, "prices": []}
    assert shop_product_versions.compare(snapshot, snapshot) == []
    later = {**snapshot, "setup": {**snapshot["setup"], "status": "reviewed"}}
    assert shop_product_versions.compare(snapshot, later) == [{"group": "status", "text": "Entwurf → geprüft"}]
