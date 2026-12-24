"""Shop im Betrieb (#1730): Merker für Webhook-Eingang und Reserveabgleich, die Sperre nach einer Wiederherstellung und
die Kennzahlen für Betrieb → Checks.

- **Webhook-Eingang:** jede gültig signierte Meldung von Printful setzt ``settings/shop_printful_webhook_seen`` (Zeit und
  Typ, sonst nichts). So sieht der Betrieb, ob Printful überhaupt noch zustellt.
- **Reserveabgleich:** jeder Lauf setzt ``settings/shop_printful_reconcile_last`` (Zeit und Zähler).
- **Sperre nach einer Wiederherstellung** (``settings/shop_restore_guard``): ``scripts/restore.sh`` setzt sie, bevor
  das Backend wieder startet. Solange sie gilt, bestätigt der Shop **keine** Bestellung bei Printful
  (``shop_config.require_printful_writes``) - die Datenbank kennt nach dem Restore womöglich nicht, was nach dem Backup
  bei Printful geschah, und ein zweites Bestätigen wäre eine Doppelbestellung. Aufgehoben wird sie nur durch einen
  vollständigen Abgleich ohne Fehler (``after_restore``: sofort über die Kommandozeile oder im täglichen Job) oder
  ausdrücklich mit Grund (``release``).
- **Kennzahlen** (``order_health``, ``mockup_health``): nur Zahlen je Stand, nie Namen, Anschriften oder Kennungen.

Kommandozeile (nur im Backend-Container)::

    docker compose exec -T backend python -m services.shop_operations status
    docker compose exec -T backend python -m services.shop_operations mark-restored
    docker compose exec -T backend python -m services.shop_operations reconcile
    docker compose exec -T backend python -m services.shop_operations release --reason "…"
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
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
RESTORE_RECONCILE_LIMIT = 5000
# Bestände, in denen nach dem Backup schon ein Auftrag bei Printful entstanden sein kann, ohne dass die Datenbank ihn kennt.
BEFORE_PRINTFUL = (status_machine.PAID, status_machine.AWAITING_RELEASE, status_machine.PRICE_CHANGED,
                   status_machine.FAILED, status_machine.PRINTFUL_DRAFT)
FOUND_AFTER_RESTORE = "Nach einer Wiederherstellung bei Printful gefunden – Stand und Zahlung prüfen."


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


async def _find_unknown_orders(db, provider) -> dict:
    """Bestellungen ohne Printful-Auftrag in einem Stand, in dem nach dem Backup einer entstanden sein kann: bei Printful
    über die ``external_id`` nachfragen. Gefunden heißt: Nummer übernehmen, markieren, Stand nachführen."""
    from services.shop_fulfillment import FulfillmentError, FulfillmentPermanent
    from services.shop_printful_webhooks import PRINTFUL_STATES, _flag, _move

    counts = {"looked_up": 0, "found": 0, "failed": 0}
    query = {"printful_order_id": {"$in": [None, ""]}, "status": {"$in": list(BEFORE_PRINTFUL)},
             "printful_external_id": {"$nin": [None, ""]}}
    for order in await db.shop_orders.find(query, {"_id": 0}).to_list(RESTORE_RECONCILE_LIMIT):
        counts["looked_up"] += 1
        try:
            remote = await provider.get_order(str(order["printful_external_id"]))
        except FulfillmentPermanent as exc:
            if exc.reason == "not_found":
                continue
            counts["failed"] += 1
            continue
        except (FulfillmentError, TypeError, ValueError):
            counts["failed"] += 1
            continue
        counts["found"] += 1
        await db.shop_orders.update_one({"id": order["id"], "printful_order_id": {"$in": [None, ""]}},
                                        {"$set": {"printful_order_id": remote.id.value}})
        key = f"restore:{order['id']}:{remote.id.value}"
        await _flag(db, order["id"], FOUND_AFTER_RESTORE, "restore", key=key)
        await _move(db, order, PRINTFUL_STATES.get(remote.status), reason="Abgleich nach Wiederherstellung",
                    key=key)
    return counts


async def after_restore(db, provider) -> dict:
    """Der Abgleich nach einer Wiederherstellung: alle offenen Bestellungen mit Printful-Auftrag nachführen und nach
    Aufträgen suchen, die nach dem Backup entstanden. Nur ohne einen einzigen Fehler fällt die Sperre."""
    from services.shop_printful_webhooks import reconcile

    counts = await reconcile(db, provider, limit=RESTORE_RECONCILE_LIMIT, record=False)
    unknown = await _find_unknown_orders(db, provider)
    counts = {**counts, "looked_up": unknown["looked_up"], "found": unknown["found"],
              "failed": counts["failed"] + unknown["failed"]}
    await record_reconcile(db, counts, after_restore=True)
    released = False
    if not counts["failed"]:
        released = await _release(db, by="reconcile", reason="Abgleich nach Wiederherstellung ohne Fehler")
    else:
        logger.warning("[shop-ops] reconcile after restore incomplete: failed=%s - guard stays", counts["failed"])
    return {**counts, "released": released, "guard": await restore_pending(db)}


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
    from services import shop_mockups

    now = now or now_utc()
    jobs = db[shop_mockups.JOBS]
    queued = await jobs.count_documents({"state": "queued"})
    submitted = await jobs.count_documents({"state": "submitted"})
    oldest = await jobs.find({"state": {"$in": list(shop_mockups.ACTIVE)}}, {"_id": 0, "created_at": 1}) \
        .sort("created_at", 1).to_list(1)
    oldest_minutes = None
    if oldest:
        hours = _hours_since(oldest[0].get("created_at"), now)
        oldest_minutes = None if hours is None else round(hours * 60)
    failed = await jobs.count_documents({"state": "failed", "finished_at": {"$gte": (now - timedelta(hours=24)).isoformat()}})
    return {"queued": queued, "submitted": submitted, "oldest_minutes": oldest_minutes, "failed_24h": failed}


# ---------------------------------------------------------------- Kommandozeile

def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m services.shop_operations",
                                     description="Shop im Betrieb: Sperre nach Wiederherstellung und Abgleich (#1730)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Sperre, letzter Webhook, letzter Abgleich")
    mark = sub.add_parser("mark-restored", help="Sperre setzen (macht scripts/restore.sh)")
    mark.add_argument("--note", default="restore")
    sub.add_parser("reconcile", help="Abgleich mit Printful jetzt; ohne Fehler fällt die Sperre")
    rel = sub.add_parser("release", help="Sperre ausdrücklich aufheben")
    rel.add_argument("--reason", required=True)
    return parser


async def run_command(db, argv: list[str], *, provider_factory=None) -> tuple[int, dict]:
    """Ein Befehl; liefert Rückgabewert und Ausgabe (JSON). ``provider_factory`` nur für Tests."""
    args = _parser().parse_args(argv)
    if args.command == "mark-restored":
        row = await mark_restored(db, note=args.note)
        return 0, {"guard": True, "since": row["since"]}
    if args.command == "release":
        try:
            released = await release(db, reason=args.reason)
        except ValueError as exc:
            return 2, {"error": str(exc)}
        return 0, {"released": released, "guard": await restore_pending(db)}
    if args.command == "reconcile":
        from services import printful_client, shop_config

        key = await shop_config.printful_api_key(db)
        if not key:
            return 3, {"error": "Kein lesbarer Printful-Schlüssel – ohne ihn ist kein Abgleich möglich.",
                       "guard": await restore_pending(db)}
        provider = provider_factory(key) if provider_factory else printful_client.PrintfulClient(key)
        report = await after_restore(db, provider)
        return (0 if not report["failed"] else 4), report
    guard = await restore_guard(db)
    return 0, {"guard": guard is not None, "guard_since": (guard or {}).get("since"), **await sync_health(db)}


async def _main(argv: list[str]) -> int:
    from motor.motor_asyncio import AsyncIOMotorClient

    client = AsyncIOMotorClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=10000)
    try:
        code, payload = await run_command(client[os.environ["DB_NAME"]], argv)
    finally:
        client.close()
    print(json.dumps(payload, ensure_ascii=False, default=str))
    return code


if __name__ == "__main__":  # pragma: no cover - Betriebsbefehl
    raise SystemExit(asyncio.run(_main(sys.argv[1:])))
