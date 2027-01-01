"""„Deine Getränke“ (#3328): nach dem Abrechnen bekommt jede Person mit Konto ihre Aufstellung - was sie genommen hat, was sie
bezahlt hat und was mit dem Rest passiert. Im Postfach, per Push und per Mail; nie über Discord, dort gehören Beträge nicht hin.

Wer eine Rechnung bekommt, bekommt die statt der Aufstellung. Einmal je Stand: erst nach einer Korrektur (andere Summe oder anderer
bezahlter Betrag) geht beim nächsten Abrechnen eine neue hinaus. Die Aufstellung ist kein Beleg, und das steht auch dabei.
"""
from __future__ import annotations

import logging

from models import now_utc
from services import event_tally
from services import event_tally_account as account
from services.invoice_notice import CATEGORY, euro
from services.log_safe import log_safe

logger = logging.getLogger("tls.events.tally.summary")

KIND = "tally_summary"


async def due(db, event_id: str) -> list[dict]:
    """Wer noch keine Aufstellung zu seinem heutigen Stand hat - ohne Gäste ohne Konto und ohne gültige Rechnung."""
    marks: dict[str, list[dict]] = {}
    for mark in await event_tally._marks(db, event_id):
        if account.has_account(mark["guest_key"]):
            marks.setdefault(mark["guest_key"], []).append(mark)
    payments = await event_tally._payments(db, event_id)
    rows = []
    for key, own in marks.items():
        total = sum(int(mark.get("price_cents") or 0) for mark in own)
        payment = payments.get(key) or {}
        sums = account.moved(event_tally.payment_entries(payment))
        state = f"{total}:{sums['cash']}"
        if total <= 0 or sums["invoiced"] or payment.get("summary_state") == state:
            continue
        rows.append({"key": key, "state": state, "total_cents": total, "marks": own, "sums": sums})
    return rows


def lines(marks: list[dict]) -> list[str]:
    """„3 × Bier 0,5 – 10,50 €“ je Getränk und Preis, nach Namen."""
    grouped: dict[tuple, int] = {}
    for mark in marks:
        slot = (" ".join(str(mark.get("drink_name") or "Getränk").split()), int(mark.get("price_cents") or 0))
        grouped[slot] = grouped.get(slot, 0) + 1
    return [f"{count} × {name} – {euro(count * cents)}" for (name, cents), count in sorted(grouped.items(), key=lambda row: (row[0][0].lower(), row[0][1]))]


def money_text(total_cents: int, sums: dict) -> str:
    """Der Stand in einem Absatz: Summe, vom letzten Mal, bezahlt, Rest."""
    parts = [f"Zusammen {euro(total_cents)}"]
    if sums["credit_in"]:
        parts.append(f"Guthaben vom letzten Mal {euro(sums['credit_in'])}")
    if sums["debt_in"]:
        parts.append(f"vom letzten Mal offen {euro(sums['debt_in'])}")
    if sums["cash"] > 0:
        parts.append(f"bezahlt {euro(sums['cash'])}")
    text = ", ".join(parts) + "."
    if sums["credit_out"]:
        text += f" Dein Guthaben von {euro(sums['credit_out'])} zählt automatisch auf der nächsten Strichliste."
    elif sums["debt_out"]:
        text += f" Offen sind {euro(sums['debt_out'])} – sie stehen auf deiner nächsten Strichliste."
    rest = total_cents + sums["debt_in"] + sums["credit_out"] - sums["cash"] - sums["credit_in"] - sums["debt_out"] - sums["invoiced"]
    if rest > 0:
        text += f" Offen sind noch {euro(rest)} – bitte bei der Kasse bezahlen."
    elif rest < 0:
        text += f" Du hast noch {euro(-rest)} Guthaben – bitte bei der Kasse auszahlen lassen."
    elif not (sums["credit_out"] or sums["debt_out"]):
        text += " Damit ist alles bezahlt, danke!"
    return text


async def send(db, event: dict) -> dict:
    """Alle fälligen Aufstellungen schicken. Der Merker kommt erst danach: was scheitert, versucht der nächste Lauf wieder. Doppelt geht
    trotzdem nichts hinaus - Postfach und Mail erkennen denselben Schlüssel. Gibt ``sent`` und ``missed`` zurück."""
    from services.notification_preferences import send_user_template
    from services.user_notifications import build_public_url, create_user_notification

    async def done(row: dict) -> None:
        await db.event_tally_payments.update_one({"event_id": event["id"], "guest_key": row["key"]},
                                                 {"$set": {"summary_state": row["state"], "summary_at": now_utc().isoformat()}})

    counts = {"sent": 0, "missed": 0}
    for row in await due(db, event["id"]):
        user = await db.users.find_one({"id": row["key"][len(account.USER_PREFIX):], "anonymized_at": None, "is_active": {"$ne": False}},
                                       {"_id": 0, "id": 1, "email": 1, "display_name": 1, "username": 1, "notification_preferences": 1, "newsletter_consent": 1, "is_active": 1})
        if not user:
            await done(row)
            continue
        name, path = event.get("name") or "Event", f"/events/{event.get('slug') or event['id']}"
        text = money_text(row["total_cents"], row["sums"])
        dedupe = f"{KIND}:{event['id']}:{user['id']}:{row['state']}"
        try:
            await create_user_notification(user["id"], f"Deine Getränke: {name}", text, path, kind=KIND,
                                           meta={"category": CATEGORY, "dedupe_key": dedupe, "event_id": event["id"]})
            result = await send_user_template(
                user, KIND, category=CATEGORY, dedupe_key=dedupe, mail_meta={"kind": KIND, "user_id": user["id"], "event_id": event["id"]},
                display_name=user.get("display_name") or user.get("username") or "", source=name, items="\n".join(lines(row["marks"])), amount_text=text,
                url=await build_public_url(path), preferences_url=await build_public_url("/mein-bereich/benachrichtigungen"))
            if isinstance(result, dict) and result.get("ok") is False and not result.get("skipped"):
                counts["missed"] += 1
                continue
            await done(row)
            counts["sent"] += 1
        except Exception:  # noqa: BLE001 - eine Person hält die anderen nicht auf; auf der Event-Seite steht alles
            counts["missed"] += 1
            logger.warning("Aufstellung zur Strichliste %s nicht verschickt", log_safe(event["id"]), exc_info=True)
    return counts
