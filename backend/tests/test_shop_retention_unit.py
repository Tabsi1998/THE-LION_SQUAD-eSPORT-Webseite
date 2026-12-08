"""Aufbewahrung im Shop (#1731): Druckdateien mit Name oder Nummer 90 Tage nach Abschluss der Bestellung löschen.

Gegen mongomock und den Printful-Fake. Erfundene Testdaten, keine echten Personen."""
import pathlib
import sys
from datetime import timedelta

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from models import now_utc  # noqa: E402
from services import shop_designs, shop_orders, shop_retention  # noqa: E402
from test_shop_pricing_unit import placed_order, public_base  # noqa: E402,F401
from test_shop_products_unit import db, design_dir, fake, provider  # noqa: E402,F401


async def close(db, order_id: str, status: str, days_ago: float) -> None:
    stamp = (now_utc() - timedelta(days=days_ago)).isoformat()
    await db.shop_orders.update_one({"id": order_id}, {"$set": {"status": status, "status_changed_at": stamp}})


async def order_files(db, order_id: str) -> tuple[list[dict], list[dict]]:
    query = {"order_id": order_id, "purpose": "order"}
    return (await db.shop_gamertag_files.find(query, {"_id": 0}).to_list(None),
            await db.shop_print_files.find(query, {"_id": 0}).to_list(None))


@pytest.mark.asyncio
async def test_name_files_go_90_days_after_delivery_and_base_files_stay(db, provider):
    placed = await placed_order(db, provider)
    names, prints = await order_files(db, placed["id"])
    assert names and prints, "die Testbestellung hat einen Gamertag"
    bases_before = await db.shop_print_files.count_documents({"purpose": "base", "file_deleted_at": {"$exists": False}})
    await close(db, placed["id"], "delivered", 89)
    assert (await shop_retention.purge_order_files(db))["orders"] == 0, "vor der Frist bleibt alles"
    await close(db, placed["id"], "delivered", 91)
    totals = await shop_retention.purge_order_files(db)
    assert totals == {"orders": 1, "gamertag_files": len(names), "print_files": len(prints)}
    names_after, prints_after = await order_files(db, placed["id"])
    for row in [*names_after, *prints_after]:
        assert row["file_deleted_at"] and row["public_disabled_at"] and not row.get("sha256")
        path = shop_designs._path_of(row.get("file_ref"))
        assert path is None or not path.exists()
    item = (await shop_orders.items_for(db, placed["id"]))[0]
    personal = [row for row in item["print_files"] if row.get("kind") == "personal"]
    assert personal and all(row["sha256"] is None for row in personal), "auch die Prüfsumme an der Position geht"
    assert await db.shop_print_files.count_documents({"purpose": "base", "file_deleted_at": {"$exists": False}}) \
        == bases_before, "Grunddateien ohne Namen bleiben"
    events = [event for event in await shop_orders.events_for(db, placed["id"]) if event["kind"] == "order.files_erased"]
    assert len(events) == 1 and events[0]["data"]["after_days"] == 90
    assert "Testlöwe" not in str(events)
    stored = await shop_orders.get_order(db, placed["id"])
    assert stored["frozen"] == placed["frozen"], "Beträge bleiben für die Buchhaltung"
    assert (await shop_retention.purge_order_files(db))["orders"] == 0, "ein zweiter Lauf findet nichts mehr"


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["returned", "cancelled", "expired"])
async def test_every_closed_state_counts(db, provider, status):
    placed = await placed_order(db, provider)
    await close(db, placed["id"], status, 100)
    assert (await shop_retention.purge_order_files(db))["orders"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["placed", "paid", "printful_draft", "in_production", "shipped", "failed"])
async def test_open_orders_keep_their_files_however_old(db, provider, status):
    placed = await placed_order(db, provider)
    await close(db, placed["id"], status, 400)
    assert (await shop_retention.purge_order_files(db))["orders"] == 0
    names, prints = await order_files(db, placed["id"])
    assert all(not row.get("file_deleted_at") for row in [*names, *prints])


@pytest.mark.asyncio
async def test_an_order_without_closing_time_is_left_alone(db, provider):
    placed = await placed_order(db, provider)
    await db.shop_orders.update_one({"id": placed["id"]}, {"$set": {"status": "delivered"},
                                                           "$unset": {"status_changed_at": ""}})
    assert (await shop_retention.purge_order_files(db))["orders"] == 0
