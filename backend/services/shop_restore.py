"""Abgleich nach einer Wiederherstellung (#1730) und die Kommandozeile dazu.

Die Sperre selbst liegt im Blatt-Modul ``shop_operations`` (``shop_config`` fragt sie vor jedem Bestätigen). Hier
steht, was sie aufhebt: ``after_restore`` führt alle offenen Bestellungen mit Printful-Auftrag nach (``reconcile``) und
sucht für bezahlte Bestellungen ohne Auftrag über die ``external_id``, ob nach dem Backup einer entstand. Nur ein Lauf
ohne einzige gescheiterte Abfrage hebt die Sperre auf; einen Auftrag, den Printful nicht mehr kennt, markiert er nur.
Ablauf: docs/SHOP.md, „Betrieb und Wiederherstellung“.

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
from services.log_safe import log_safe
from services.shop_common import ShopConflict, ShopError
from services.shop_fulfillment import FulfillmentError, FulfillmentPermanent
from services.shop_printful_webhooks import PRINTFUL_STATES, flag, reconcile, steps, transition

logger = logging.getLogger("tls-arena.shop-restore")

RESTORE_RECONCILE_LIMIT = 5000
# Ohne Printful-Nummer kann nach dem Backup schon ein Auftrag entstanden sein - außer unbezahlt (nie bei Printful) und
# abgeschlossen. Auch Stände hinter „bei Printful angelegt“ zählen: Ein Webhook während der Sperre führt den Stand nach,
# trägt aber keine Nummer ein.
NOT_AT_PRINTFUL = sorted(status_machine.CLOSED | {status_machine.PLACED, status_machine.AWAITING_PAYMENT})
# Von diesen Ständen ging die Bestellung nach dem Backup wieder in die Freigabe, bevor sie zu Printful kam.
BACK_TO_RELEASE = (status_machine.PAID, status_machine.PRICE_CHANGED, status_machine.FAILED)
FOUND_AFTER_RESTORE = "Nach einer Wiederherstellung bei Printful gefunden – Stand und Zahlung prüfen."


def restore_path(current: str | None, target: str | None) -> list[str]:
    """Der Weg für einen Auftrag, den es erst nach dem Backup gab. Liegt das Ziel ab „bei Printful angelegt“ auf dem
    Hauptweg, geht es über die Freigabe und „bei Printful angelegt“ dorthin - so wie die Bestellung nach dem Backup
    wirklich lief. Sonst (storniert, Fehler) direkt."""
    line = status_machine.MAIN_LINE
    if target is None or current == target:
        return []
    if target not in line or line.index(target) < line.index(status_machine.PRINTFUL_DRAFT) \
            or status_machine.allowed(current, target):
        return [target]
    path, here = [], current
    if here in BACK_TO_RELEASE:
        path.append(status_machine.AWAITING_RELEASE)
        here = status_machine.AWAITING_RELEASE
    if here == status_machine.AWAITING_RELEASE:
        path.append(status_machine.PRINTFUL_DRAFT)
        here = status_machine.PRINTFUL_DRAFT
    return path + (steps(here, target) if here != target else [])


async def _follow(db, order: dict, target: str | None, *, key: str) -> str:
    """Den Stand über ``restore_path`` nachführen; ``changed``, ``unchanged`` oder ``skipped`` (markiert).
    ``ShopConflict`` geht weiter."""
    fresh = await db.shop_orders.find_one({"id": order["id"]}, {"_id": 0, "status": 1}) or order
    changed = False
    try:
        for step in restore_path(fresh.get("status"), target):
            changed = await transition(db, order["id"], step, reason="Abgleich nach Wiederherstellung") or changed
    except ShopConflict:
        raise
    except ShopError as exc:
        current = (await db.shop_orders.find_one({"id": order["id"]}, {"_id": 0, "status": 1}) or order).get("status")
        logger.warning("[shop-restore] transition skipped: order=%s target=%s reason=%s", log_safe(order["id"]),
                       log_safe(target), log_safe(str(exc)))
        await flag(db, order["id"], f"{FOUND_AFTER_RESTORE} Printful meldet „{status_machine.label(target)}“, das "
                                    f"passt nicht zum Stand „{status_machine.label(current)}“.", "restore",
                   key=f"{key}:state")
        return "skipped"
    return "changed" if changed else "unchanged"


async def _find_unknown_orders(db, provider) -> dict:
    """Offene, bezahlte Bestellungen ohne Printful-Nummer: bei Printful über die ``external_id`` nachfragen. Gefunden
    heißt: Stand nachführen, Nummer übernehmen, markieren. Die Nummer kommt erst nach dem Stand - bricht der Lauf
    dazwischen ab, findet ihn der nächste wieder."""
    counts = {"looked_up": 0, "found": 0, "skipped": 0, "failed": 0}
    query = {"printful_order_id": {"$in": [None, ""]}, "status": {"$nin": NOT_AT_PRINTFUL},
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
        key = f"restore:{order['id']}:{remote.id.value}"
        try:
            result = await _follow(db, order, PRINTFUL_STATES.get(remote.status), key=key)
        except ShopConflict:
            counts["failed"] += 1  # ein Wettrennen verloren - der nächste Lauf versucht es wieder
            logger.warning("[shop-restore] transition conflict: order=%s", log_safe(order["id"]))
            continue
        counts["found"] += 1
        await db.shop_orders.update_one({"id": order["id"], "printful_order_id": {"$in": [None, ""]}},
                                        {"$set": {"printful_order_id": remote.id.value}})
        if result == "skipped":
            counts["skipped"] += 1  # schon markiert, mit dem Stand, der nicht passt
        else:
            await flag(db, order["id"], FOUND_AFTER_RESTORE, "restore", key=key)
    return counts


async def after_restore(db, provider) -> dict:
    """Der Abgleich nach einer Wiederherstellung: alle offenen Bestellungen mit Printful-Auftrag nachführen und nach
    Aufträgen suchen, die nach dem Backup entstanden. Nur ohne einen einzigen Fehler fällt die Sperre."""
    try:
        counts = await reconcile(db, provider, limit=RESTORE_RECONCILE_LIMIT, record=False, missing_ok=True)
    except ShopConflict:
        counts = {"checked": 0, "changed": 0, "skipped": 0, "failed": 1, "missing": 0}
        logger.warning("[shop-restore] reconcile aborted by a conflict - guard stays")
    unknown = await _find_unknown_orders(db, provider)
    counts = {**counts, "looked_up": unknown["looked_up"], "found": unknown["found"],
              "skipped": counts["skipped"] + unknown["skipped"], "failed": counts["failed"] + unknown["failed"]}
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
    health = await shop_operations.sync_health(db)
    return 0, {"guard": guard is not None, "guard_since": (guard or {}).get("since"), **health}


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
