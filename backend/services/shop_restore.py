"""Abgleich nach einer Wiederherstellung (#1730) und die Kommandozeile dazu.

Die Sperre selbst liegt im Blatt-Modul ``shop_operations`` (``shop_config`` fragt sie vor jedem Bestätigen). Hier steht,
was sie aufhebt: ``after_restore`` führt alle offenen Bestellungen mit Printful-Auftrag nach (``reconcile``) und sucht für
bezahlte Bestellungen ohne Auftrag über die ``external_id``, ob nach dem Backup einer entstand. Nur ein Lauf ohne einzige
gescheiterte Abfrage hebt die Sperre auf. Ablauf: docs/SHOP.md, „Betrieb und Wiederherstellung“.

Kommandozeile (nur im Backend-Container)::

    docker compose exec -T backend python -m services.shop_restore status
    docker compose exec -T backend python -m services.shop_restore mark-restored
    docker compose exec -T backend python -m services.shop_restore reconcile
    docker compose exec -T backend python -m services.shop_restore release --reason "…"
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys

from services import printful_client, shop_config, shop_operations
from services import shop_order_status as status_machine
from services.shop_fulfillment import FulfillmentError, FulfillmentPermanent
from services.shop_printful_webhooks import PRINTFUL_STATES, _flag, _move, reconcile

logger = logging.getLogger("tls-arena.shop-restore")

RESTORE_RECONCILE_LIMIT = 5000
# Stände, in denen nach dem Backup schon ein Auftrag bei Printful entstanden sein kann, ohne dass die Datenbank ihn kennt.
BEFORE_PRINTFUL = (status_machine.PAID, status_machine.AWAITING_RELEASE, status_machine.PRICE_CHANGED,
                   status_machine.FAILED, status_machine.PRINTFUL_DRAFT)
FOUND_AFTER_RESTORE = "Nach einer Wiederherstellung bei Printful gefunden – Stand und Zahlung prüfen."


async def _find_unknown_orders(db, provider) -> dict:
    """Bestellungen ohne Printful-Auftrag in einem Stand, in dem nach dem Backup einer entstanden sein kann: bei Printful
    über die ``external_id`` nachfragen. Gefunden heißt: Nummer übernehmen, markieren, Stand nachführen."""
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
    counts = await reconcile(db, provider, limit=RESTORE_RECONCILE_LIMIT, record=False)
    unknown = await _find_unknown_orders(db, provider)
    counts = {**counts, "looked_up": unknown["looked_up"], "found": unknown["found"],
              "failed": counts["failed"] + unknown["failed"]}
    await shop_operations.record_reconcile(db, counts, after_restore=True)
    released = False
    if not counts["failed"]:
        released = await shop_operations.release_after_reconcile(db)
    else:
        logger.warning("[shop-ops] reconcile after restore incomplete: failed=%s - guard stays", counts["failed"])
    return {**counts, "released": released, "guard": await shop_operations.restore_pending(db)}


# ---------------------------------------------------------------- Kommandozeile

def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m services.shop_restore",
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
        row = await shop_operations.mark_restored(db, note=args.note)
        return 0, {"guard": True, "since": row["since"]}
    if args.command == "release":
        try:
            released = await shop_operations.release(db, reason=args.reason)
        except ValueError as exc:
            return 2, {"error": str(exc)}
        return 0, {"released": released, "guard": await shop_operations.restore_pending(db)}
    if args.command == "reconcile":
        key = await shop_config.printful_api_key(db)
        if not key:
            return 3, {"error": "Kein lesbarer Printful-Schlüssel – ohne ihn ist kein Abgleich möglich.",
                       "guard": await shop_operations.restore_pending(db)}
        provider = provider_factory(key) if provider_factory else printful_client.PrintfulClient(key)
        report = await after_restore(db, provider)
        return (0 if not report["failed"] else 4), report
    guard = await shop_operations.restore_guard(db)
    return 0, {"guard": guard is not None, "guard_since": (guard or {}).get("since"), **await shop_operations.sync_health(db)}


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
