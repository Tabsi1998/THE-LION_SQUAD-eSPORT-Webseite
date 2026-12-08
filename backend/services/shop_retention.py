"""Aufbewahrung im Shop (#1731): Druckdateien mit Name oder Nummer nicht länger als nötig.

Eine Bestelldatei zeigt den Gamertag bzw. die Vereinsnummer. Printful braucht sie nur bis zur Produktion; für eine
Reklamation hält der Verein sie noch eine Weile. Entscheidung Obmann (08.12.2026): **90 Tage nach Zustellung**.

- Abgeschlossen ist eine Bestellung in einem Endzustand der Statusmaschine (``shop_order_status.CLOSED``: zugestellt,
  Retoure, storniert, abgelaufen). Die Frist läuft ab dem Zeitpunkt dieses Übergangs (``status_changed_at``).
- Nach der Frist: Adresse abschalten, Datei löschen, Inhaltsangaben entfernen - genau wie bei der Kontolöschung
  (``shop_gamertag._take_off_line``, ``shop_print_files._take_off_line``). Die Zeile bleibt als Nachweis „Datei war da,
  gelöscht am“.
- Grunddateien (ohne Name) und Testdateien der Finanzen bleiben; sie gehören zu keiner Bestellung.
- Jeder Lauf hängt je Bestellung das Ereignis ``order.files_erased`` an (nur Anzahlen) und schreibt die Summe ins
  Serverprotokoll. Ein zweiter Lauf findet nichts mehr.

Aufgerufen vom täglichen Job ``ops_retention`` (``services/scheduler.py``).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from models import now_utc
from services import shop_gamertag, shop_order_status, shop_print_files
from services.date_text import as_utc
from services.shop_order_events import append_event

logger = logging.getLogger("tls-arena.shop-retention")

PRINT_FILE_RETENTION_DAYS = 90


async def purge_order_files(db, *, now: datetime | None = None, days: int = PRINT_FILE_RETENTION_DAYS) -> dict:
    """Bestelldateien abgeschlossener Bestellungen nach ``days`` Tagen löschen. Liefert die Anzahlen."""
    now = now or now_utc()
    cutoff = now - timedelta(days=days)
    stamp = now.isoformat()
    totals = {"orders": 0, "gamertag_files": 0, "print_files": 0}
    query = {"status": {"$in": sorted(shop_order_status.CLOSED)}}
    async for order in db.shop_orders.find(query, {"_id": 0, "id": 1, "status_changed_at": 1}):
        closed_at = as_utc(order.get("status_changed_at"))
        if closed_at is None or closed_at > cutoff:
            continue
        open_files = {"order_id": order["id"], "purpose": "order", "file_deleted_at": {"$exists": False}}
        names = await db.shop_gamertag_files.find(open_files, {"_id": 0}).to_list(None)
        prints = await db.shop_print_files.find(open_files, {"_id": 0}).to_list(None)
        if not names and not prints:
            continue
        for row in names:
            await shop_gamertag._take_off_line(db, row, stamp)
        for row in prints:
            await shop_print_files._take_off_line(db, row, stamp)
        await append_event(db, order["id"], "order.files_erased", actor_id="system:retention",
                           data={"gamertag_files": len(names), "print_files": len(prints), "after_days": days})
        totals["orders"] += 1
        totals["gamertag_files"] += len(names)
        totals["print_files"] += len(prints)
    if totals["orders"]:
        logger.info("[shop-retention] order files erased: orders=%s gamertag_files=%s print_files=%s",
                    totals["orders"], totals["gamertag_files"], totals["print_files"])
    return totals
