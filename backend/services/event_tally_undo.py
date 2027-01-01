"""Übertrag und Rechnung der Getränke-Strichliste zurücknehmen (#3328).

Ein Blatt neben ``event_tally_account``: Die Liste fragt hier nach, das Abrechnen (``event_tally_settle``) baut auf der Liste auf -
so importiert keines der beiden das andere im Kreis (#1420).
"""
from __future__ import annotations

from models import now_utc
from services import billing_orders
from services import event_tally_account as account
from services.billing_amounts import onsite_claim_free

KIND = "tally"
# Solange kein Beleg da ist, lässt sich eine Rechnung zurücknehmen; danach erst, wenn sie in Dolibarr nicht mehr gilt.
UNDO_STATUSES = (*billing_orders.OPEN_STATUSES, "held", "failed")
GONE_STATES = ("credited", "abandoned")


async def problem(db, key: str, entry: dict) -> str:
    """Ob sich Übertrag oder Rechnung zurücknehmen lässt. Ein Übertrag nur, solange ihn keine Liste geholt hat; eine Rechnung nur
    ohne Beleg (der Auftrag wird dabei storniert) oder wenn sie in Dolibarr nicht mehr gilt. Leer: es geht, sonst der Grund."""
    if entry.get("kind") == account.CARRY_IN:
        return "Das kommt von der letzten Liste – hier gibt es nichts zu stornieren."
    if entry.get("kind") == account.CARRY_OUT:
        async for row in db.event_tally_payments.find({"guest_key": key, "entries.kind": account.CARRY_IN}, {"_id": 0, "entries": 1}):
            if any(item.get("kind") == account.CARRY_IN and str(item.get("paid_at")) > str(entry.get("paid_at")) for item in account.active(row["entries"])):
                return "Dieser Übertrag ist schon auf einer anderen Liste angekommen – bitte dort ausgleichen."
        return ""
    order = await db.billing_orders.find_one({"kind": KIND, "registration_id": entry["id"]}, {"_id": 0, "id": 1, "status": 1, "payment_state": 1})
    if not order or order.get("status") == "cancelled" or (order.get("status") == "invoiced" and order.get("payment_state") in GONE_STATES):
        return ""
    done = await db.billing_orders.update_one(
        {"id": order["id"], "status": {"$in": list(UNDO_STATUSES)}, "invoice_id": {"$in": [None, ""]}, **onsite_claim_free()},
        {"$set": {"status": "cancelled", "cancel_reason": "Strichliste: Rechnung zurückgenommen", "updated_at": now_utc().isoformat()}})
    if done.modified_count != 1:
        return "Die Rechnung liegt schon in Dolibarr – bitte dort gutschreiben. Sobald die Website das gelesen hat (höchstens zehn Minuten), geht es hier."
    return ""
