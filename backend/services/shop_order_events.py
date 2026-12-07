"""Ereignisse einer Shop-Bestellung (#1703): nur anhängen, nie ändern oder löschen, nie eine Anschrift.

Ein Blatt-Modul ohne Abhängigkeit zu ``shop_orders`` - so können Bestellung und Statusmaschine (#1716) es beide
benutzen, ohne Import-Kreis. ``shop_orders`` reicht ``append_event`` und ``events_for`` weiter.
"""
from __future__ import annotations

import re

from pymongo.errors import DuplicateKeyError

from models import new_id, now_utc
from services.shop_common import ShopError, assert_no_address

EVENT_KIND = re.compile(r"^[a-z][a-z0-9_.]{1,63}$")


async def append_event(db, order_id: str, kind: str, *, actor_id: str | None, event_key: str | None = None,
                       data: dict | None = None) -> tuple[dict, bool]:
    """Ein Ereignis anhängen. Mit ``event_key`` höchstens einmal je Bestellung - ein zweiter Aufruf liefert das
    erste."""
    if not EVENT_KIND.match(str(kind or "")):
        raise ShopError("Unbekannte Art von Ereignis.")
    payload = dict(data or {})
    assert_no_address(payload, where="Ereignis")
    if not await db.shop_orders.find_one({"id": order_id}, {"_id": 1}):
        raise ShopError("Bestellung nicht gefunden.")
    event = {"id": new_id(), "order_id": order_id, "event_key": event_key or f"once:{new_id()}", "kind": kind,
             "at": now_utc().isoformat(), "actor_id": actor_id, "data": payload}
    try:
        await db.shop_order_events.insert_one(dict(event))
    except DuplicateKeyError:
        first = await db.shop_order_events.find_one({"order_id": order_id, "event_key": event_key}, {"_id": 0})
        if first:
            return first, False
        raise
    return event, True


async def events_for(db, order_id: str) -> list[dict]:
    rows = await db.shop_order_events.find({"order_id": order_id}).sort([("at", 1), ("_id", 1)]).to_list(500)
    return [{key: value for key, value in row.items() if key != "_id"} for row in rows]
