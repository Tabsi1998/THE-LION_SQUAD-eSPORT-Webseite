"""Shop im Betrieb (#1730): Merker für Webhook-Eingang und Reserveabgleich, die Sperre nach einer Wiederherstellung und
die Kennzahlen für Betrieb → Checks.

- **Webhook-Eingang:** jede gültig signierte Meldung von Printful setzt ``settings/shop_printful_webhook_seen`` (Zeit und
  Typ, sonst nichts). So sieht der Betrieb, ob Printful überhaupt noch zustellt.
- **Reserveabgleich:** jeder Lauf setzt ``settings/shop_printful_reconcile_last`` (Zeit und Zähler).
- **Sperre nach einer Wiederherstellung** (``settings/shop_restore_guard``): ``scripts/restore.sh`` setzt sie, bevor
  das Backend wieder startet. Solange sie gilt, bestätigt der Shop **keine** Bestellung bei Printful
  (``shop_config.require_printful_writes``) - die Datenbank kennt nach dem Restore womöglich nicht, was nach dem Backup
  bei Printful geschah, und ein zweites Bestätigen wäre eine Doppelbestellung. Aufgehoben wird sie nur durch einen
  vollständigen Abgleich ohne Fehler (``services/shop_restore.py``: sofort über die Kommandozeile oder im täglichen
  Job) oder ausdrücklich mit Grund (``release``).
- **Kennzahlen** (``order_health``, ``sync_health``, ``mockup_health``): nur Zahlen je Stand, nie Namen, Anschriften
  oder Kennungen.

Ein Blatt-Modul: ``shop_config`` fragt hier die Sperre, darum importiert es nichts aus dem übrigen Shop außer der
Statusmaschine (``test_import_cycles_unit.py``).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from models import now_utc
from services import shop_order_status as status_machine
from services.date_text import as_utc
from services.log_safe import log_safe

logger = logging.getLogger("tls-arena.shop-operations")

WEBHOOK_SEEN_ID = "shop_printful_webhook_seen"
RECONCILE_ID = "shop_printful_reconcile_last"
RESTORE_GUARD_ID = "shop_restore_guard"
RESTORE_BLOCKED = ("Nach einer Wiederherstellung bestätigt der Shop erst wieder, wenn der Abgleich mit Printful "
                   "gelaufen ist (docs/SHOP.md, „Betrieb und Wiederherstellung“).")
REASON_MAX = 300
# Nach so vielen Stunden im selben Stand gilt eine Bestellung als hängend (Rot, Alarm über den Auto-Check).
# „Wartet auf Zahlung“ fehlt bewusst: dafür gibt es Erinnerungen und das Storno nach Frist.
STUCK_AFTER_HOURS = {
    status_machine.PLACED: 24,            # die Rechnung entsteht im Rechnungs-Job binnen Minuten
    status_machine.PAID: 24,              # geht von selbst in die Freigabe
    status_machine.AWAITING_RELEASE: 72,  # offene Freigabe der Leitung
    status_machine.PRICE_CHANGED: 72,     # wartet auf die Entscheidung der Leitung
    status_machine.PRINTFUL_DRAFT: 24,    # angelegt, aber nicht bestätigt
    status_machine.CONFIRMED: 7 * 24,     # Printful hat nicht mit der Produktion begonnen
    status_machine.IN_PRODUCTION: 14 * 24,
    status_machine.FAILED: 48,
}
OPEN_APPROVAL_STATES = (status_machine.AWAITING_RELEASE, status_machine.PRICE_CHANGED)
WEBHOOK_QUIET_HOURS = 72      # so lange darf Printful schweigen, solange Aufträge bei Printful offen sind
RECONCILE_STALE_HOURS = 48    # der Abgleich läuft täglich - zwei Tage ohne Lauf heißt: der Job steht
MOCKUP_WAIT_WARN_MINUTES = 60
# = shop_mockups.JOBS und .ACTIVE - hier ohne Import, damit dieses Modul ein Blatt bleibt (shop_config fragt die Sperre).
MOCKUP_JOBS = "shop_mockup_jobs"
MOCKUP_ACTIVE = ("queued", "submitted")


def _hours_since(value: Any, now: datetime) -> float | None:
    at = as_utc(value) if value else None
    return None if at is None else max(0.0, (now - at).total_seconds() / 3600)


# ---------------------------------------------------------------- Merker

async def record_webhook(db, kind: str) -> None:
    """Eine gültig signierte Meldung ist angekommen. Fehler hier halten die Meldung nie auf."""
    try:
        await db.settings.update_one({"id": WEBHOOK_SEEN_ID}, {"$set": {
            "id": WEBHOOK_SEEN_ID, "at": now_utc().isoformat(), "type": str(kind or "")[:60]}}, upsert=True)
    except Exception:  # noqa: BLE001 - nur ein Merker für den Betrieb
        logger.warning("[shop-ops] could not record webhook arrival", exc_info=True)


async def record_reconcile(db, counts: dict, *, after_restore: bool = False) -> None:
    try:
        await db.settings.update_one({"id": RECONCILE_ID}, {"$set": {
            "id": RECONCILE_ID, "at": now_utc().isoformat(), "after_restore": after_restore,
            **{key: int(counts.get(key) or 0) for key in ("checked", "changed", "skipped", "failed", "found")}}},
            upsert=True)
    except Exception:  # noqa: BLE001
        logger.warning("[shop-ops] could not record reconcile run", exc_info=True)


# ---------------------------------------------------------------- Sperre nach einer Wiederherstellung

async def restore_guard(db) -> dict | None:
    """Die gültige Sperre oder ``None``."""
    row = await db.settings.find_one({"id": RESTORE_GUARD_ID}, {"_id": 0})
    return row if row and row.get("active") is True else None


async def restore_pending(db) -> bool:
    return await restore_guard(db) is not None


async def mark_restored(db, *, note: str = "restore") -> dict:
    now = now_utc().isoformat()
    row = {"id": RESTORE_GUARD_ID, "active": True, "since": now, "note": str(note or "restore")[:REASON_MAX],
           "released_at": None, "released_by": None, "release_reason": None}
    await db.settings.update_one({"id": RESTORE_GUARD_ID}, {"$set": row}, upsert=True)
    logger.warning("[shop-ops] restore guard set - no confirmation at Printful until the reconcile ran")
    return row


async def release_after_reconcile(db) -> bool:
    """Der Abgleich nach der Wiederherstellung lief ohne Fehler (``shop_restore.after_restore``)."""
    return await _release(db, by="reconcile", reason="Abgleich nach Wiederherstellung ohne Fehler")


async def _release(db, *, by: str, reason: str) -> bool:
    result = await db.settings.update_one({"id": RESTORE_GUARD_ID, "active": True}, {"$set": {
        "active": False, "released_at": now_utc().isoformat(), "released_by": by, "release_reason": reason[:REASON_MAX]}})
    if result.modified_count:
        logger.info("[shop-ops] restore guard released by=%s", log_safe(by))
    return bool(result.modified_count)


async def release(db, *, reason: Any) -> bool:
    """Ausdrücklich aufheben (etwa: Printful-Konto neu, nichts abzugleichen) - nur mit Grund."""
    text = str(reason or "").strip()
    if len(text) < 5:
        raise ValueError("Grund fehlt (mindestens 5 Zeichen).")
    return await _release(db, by="manual", reason=text)


# ---------------------------------------------------------------- Kennzahlen für die Checks

async def order_health(db, *, now: datetime | None = None) -> dict:
    """Offene Freigaben und hängende Bestellungen - je Stand nur Zahlen."""
    now = now or now_utc()
    open_approvals = await db.shop_orders.count_documents({"status": {"$in": list(OPEN_APPROVAL_STATES)}})
    rows = await db.shop_orders.find({"status": {"$in": list(STUCK_AFTER_HOURS)}},
                                     {"_id": 0, "status": 1, "status_changed_at": 1, "created_at": 1}).to_list(5000)
    stuck: dict[str, int] = {}
    for row in rows:
        hours = _hours_since(row.get("status_changed_at") or row.get("created_at"), now)
        if hours is not None and hours >= STUCK_AFTER_HOURS[row["status"]]:
            stuck[row["status"]] = stuck.get(row["status"], 0) + 1
    at_printful = await db.shop_orders.count_documents({"printful_order_id": {"$nin": [None, ""]},
                                                        "status": {"$nin": sorted(status_machine.CLOSED)}})
    return {"open_approvals": open_approvals, "stuck": stuck, "at_printful": at_printful}


async def sync_health(db, *, now: datetime | None = None) -> dict:
    now = now or now_utc()
    seen = await db.settings.find_one({"id": WEBHOOK_SEEN_ID}, {"_id": 0}) or {}
    last = await db.settings.find_one({"id": RECONCILE_ID}, {"_id": 0}) or {}
    return {"webhook_at": seen.get("at"), "webhook_hours": _hours_since(seen.get("at"), now),
            "reconcile_at": last.get("at"), "reconcile_hours": _hours_since(last.get("at"), now),
            "reconcile_failed": int(last.get("failed") or 0)}


async def mockup_health(db, *, now: datetime | None = None) -> dict:
    """Mockup-Warteschlange: wartend, bei Printful, ältester offener Auftrag, Fehlschläge in 24 Stunden."""
    now = now or now_utc()
    jobs = db[MOCKUP_JOBS]
    queued = await jobs.count_documents({"state": "queued"})
    submitted = await jobs.count_documents({"state": "submitted"})
    oldest = await jobs.find({"state": {"$in": list(MOCKUP_ACTIVE)}}, {"_id": 0, "created_at": 1}) \
        .sort("created_at", 1).to_list(1)
    oldest_minutes = None
    if oldest:
        hours = _hours_since(oldest[0].get("created_at"), now)
        oldest_minutes = None if hours is None else round(hours * 60)
    failed = await jobs.count_documents({"state": "failed", "finished_at": {"$gte": (now - timedelta(hours=24)).isoformat()}})
    return {"queued": queued, "submitted": submitted, "oldest_minutes": oldest_minutes, "failed_24h": failed}
