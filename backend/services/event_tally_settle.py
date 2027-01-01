"""Die Strichliste abrechnen (#3328): was nach dem Abschließen offen oder Guthaben ist, bekommt seinen Platz.

Entscheidung des Obmanns (01.01.2027). Die Kasse sieht nach dem Abschließen je Person, was passiert, und löst es mit **einer**
Bestätigung aus:

- **offen ab der Grenze** (Vorgabe 5 €, einstellbar), mit Konto → eine Rechnung in Dolibarr mit den Getränken, über denselben
  Weg wie Anmeldungen und Shop (``billing_orders``, Art ``tally``): Geschäftspartner, PDF, „Deine Rechnung ist da“, Zahlungsstand,
- **offen darunter**, mit Konto → auf die nächste Strichliste,
- **Guthaben**, mit Konto → auf die nächste Strichliste,
- **alle mit Konto ohne Rechnung** → ihre Aufstellung „Deine Getränke“ (``event_tally_summary``),
- **ohne Konto** (Tür, Begleitung, gelöschtes Konto) → bleibt stehen, das rechnet die Kasse vor Ort ab.

**Genau einmal**: Jeder Schritt ist eine Zeile bei den Zahlungen des Gasts, in einem Schreibvorgang mit der Summe. Danach ist
der Gast ausgeglichen - eine Wiederholung findet nichts mehr zu tun. Der bestätigte Plan steht an der Liste: bricht es mittendrin
ab, macht der Rechnungs-Job die übrigen Personen fertig, aber nur, wo der Stand noch der bestätigte ist. Fehlt ein Auftrag, legt er ihn nach (``repair_missing``); ihre Kennung ist die Buchung des Auftrags, es gibt also nie zwei.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import timedelta

from models import new_id, now_utc
from services import billing_orders, event_tally, event_tally_sale, event_tally_summary
from services import event_tally_account as account
from services.billing_amounts import onsite_claim_free
from services.log_safe import log_safe
from services.mutation_lock import MutationLockBusy

logger = logging.getLogger("tls.events.tally.settle")

KIND = "tally"
SETTINGS_ID = "event_tally"
INVOICE_FROM_CENTS = 500
INVOICE_FROM_MAX = 100_00
TO_INVOICE, TO_NEXT_DEBT, TO_NEXT_CREDIT, ON_SITE = "invoice", "carry_debt", "carry_credit", "onsite"
CARRIED_LABEL = "Getränke vom letzten Mal"
SOLD_TEXT = ("Nach dem Barverkauf wurde hier storniert. Diese Getränke stehen schon auf dem Beleg – darum keine Rechnung: "
             "bitte bar kassieren oder den Beleg in Dolibarr richtigstellen.")
SOLD_CREDIT_TEXT = ("Nach dem Barverkauf wurde hier storniert. Dieses Geld steht schon auf dem Beleg – darum kein Übertrag: "
                    "bitte bar auszahlen und den Beleg in Dolibarr richtigstellen.")
RETRY_HOURS = 24
# Solange kein Beleg da ist, lässt sich eine Rechnung zurücknehmen; danach erst, wenn sie in Dolibarr nicht mehr gilt.
UNDO_STATUSES = (*billing_orders.OPEN_STATUSES, "held", "failed")
GONE_STATES = ("credited", "abandoned")


async def invoice_from_cents(db) -> int:
    doc = await db.settings.find_one({"id": SETTINGS_ID}, {"_id": 0, "invoice_from_cents": 1}) or {}
    value = doc.get("invoice_from_cents")
    return value if isinstance(value, int) and 0 < value <= INVOICE_FROM_MAX else INVOICE_FROM_CENTS


async def set_invoice_from(db, me: dict, cents: int) -> None:
    now = now_utc().isoformat()
    before = await invoice_from_cents(db)
    await db.settings.update_one({"id": SETTINGS_ID}, {"$set": {"invoice_from_cents": int(cents), "updated_at": now, "updated_by": me["id"]}}, upsert=True)
    await db.audit_logs.insert_one({"id": new_id(), "action": "event.tally.invoice_from", "actor_id": me["id"], "target_id": SETTINGS_ID,
                                    "data": {"before": before, "after": int(cents)}, "created_at": now})


# ---------------------------------------------------------------- Was offen ist

def _open_items(marks: list[dict], entries: list[dict], rates: dict[str, float], balance_cents: int) -> list[dict]:
    """Die offenen Getränke, älteste zuerst bezahlt: was mit Geld gedeckt ist oder schon auf einer Rechnung steht, fällt vorne
    weg. Ein angebrochenes Getränk bleibt mit seinem Rest."""
    items = [{"drink_id": None, "name": CARRIED_LABEL, "rate": part["rate"], "cents": part["cents"], "full": part["cents"]}
             for part in account.debt_parts(entries)]
    items += [{"drink_id": mark.get("drink_id"), "name": mark.get("drink_name") or "Getränk", "rate": rates.get(mark.get("drink_id"), 0.0),
               "cents": int(mark["price_cents"]), "full": int(mark["price_cents"])}
              for mark in marks if int(mark.get("price_cents") or 0) > 0]
    return account.skip_parts(items, sum(item["cents"] for item in items) - balance_cents)


def _positions(items: list[dict], settings: dict) -> list[dict]:
    """Die Zeilen der Rechnung: gleiche Getränke zum gleichen Preis zusammen. Kein Dolibarr-Produkt - das Lager hat schon jeder
    Strich gebucht."""
    grouped: dict[tuple, dict] = {}
    for item in items:
        name = item["name"] if item["cents"] == item["full"] or item["drink_id"] is None else f"{item['name']} (Rest)"
        line = grouped.setdefault((item["drink_id"], name, item["cents"], item["rate"]), {
            "label": name, "quantity": 0, "unit_cents": item["cents"], "tax_profile": tax_profile(settings, item["rate"])})
        line["quantity"] += 1
    return [{"key": f"drink:{index}", **line, "total_cents": line["unit_cents"] * line["quantity"], "basis": "per_order", "product_type": 0}
            for index, line in enumerate(grouped.values())]


def tax_profile(settings: dict, rate: float) -> str:
    from services.dolibarr_billing import DEFAULT_TAX_RATES, tax_rate_for

    for profile in DEFAULT_TAX_RATES:
        if abs(tax_rate_for(settings, profile) - float(rate or 0)) < 0.01:
            return profile
    raise event_tally.TallyError(409, f"Ein Getränk hat in Dolibarr {float(rate):g} % Steuer – dieser Satz ist bei den Rechnungsangaben nicht eingerichtet.")


async def _plan(db, event: dict, doc: dict) -> list[dict]:
    """Je Gast mit Rest eine Zeile: was offen oder Guthaben ist und wohin es geht."""
    marks: dict[str, list[dict]] = {}
    for mark in await event_tally._marks(db, event["id"]):
        marks.setdefault(mark["guest_key"], []).append(mark)
    payments = await event_tally._payments(db, event["id"])
    keys = [key for key in set(marks) | set(payments)
            if sum(int(mark.get("price_cents") or 0) for mark in marks.get(key, [])) != int((payments.get(key) or {}).get("paid_cents") or 0)]
    if not keys:
        return []
    user_ids = [key[len(account.USER_PREFIX):] for key in keys if account.has_account(key)]
    living = {user["id"] async for user in db.users.find({"id": {"$in": user_ids}, "anonymized_at": None, "is_active": {"$ne": False}}, {"_id": 0, "id": 1})}
    limit = await invoice_from_cents(db)
    rates = {drink["id"]: float(drink.get("tax_rate") or 0) for drink in doc.get("drinks") or []}
    guests = {guest["key"]: guest for guest in await event_tally.guests(db, event)}
    on_receipt = await event_tally_sale.sold_by_guest(db, event["id"], doc.get("sale"))
    rows = []
    for key in keys:
        own = marks.get(key, [])
        payment = payments.get(key) or {}
        entries = event_tally.payment_entries(payment)
        total = sum(int(mark.get("price_cents") or 0) for mark in own)
        balance = total - int(payment.get("paid_cents") or 0)
        if not (account.has_account(key) and key[len(account.USER_PREFIX):] in living):
            action = ON_SITE
        elif balance < 0:
            action = TO_NEXT_CREDIT
        else:
            action = TO_INVOICE if balance >= limit else TO_NEXT_DEBT
        # Auf dem Beleg steht mehr, als jetzt noch gedeckt ist: nichts davon darf weiterwandern.
        sold = on_receipt.get(key, 0) > account.covered_cents(total, entries)
        guest = guests.get(key) or {}
        rows.append({"key": key, "action": ON_SITE if sold else action, "note": (SOLD_TEXT if balance > 0 else SOLD_CREDIT_TEXT) if sold else "", "balance_cents": balance, "tag": guest.get("tag") or "",
                     "name": guest.get("name") or next((mark.get("guest_name") for mark in own if mark.get("guest_name")), "") or payment.get("guest_name") or "Teilnehmer",
                     "items": _open_items(own, entries, rates, balance) if balance > 0 else []})
    return sorted(rows, key=lambda row: (event_tally._normalized(row["name"]), row["tag"], row["key"]))


def _state(row: dict) -> str:
    """Was für eine Person bestätigt wird: wohin, wie viel und welche Getränke mit welchem Steuersatz."""
    seen = [row["action"], row["balance_cents"], [[item["name"], item["cents"], item["full"], item["rate"]] for item in row["items"]]]
    return hashlib.sha256(json.dumps(seen, ensure_ascii=False).encode("utf-8")).hexdigest()[:32]


def _token(rows: list[dict]) -> str:
    """Was die Kasse gesehen hat - ändert sich dazwischen etwas, wird nichts ausgelöst."""
    seen = sorted([row["key"], _state(row)] for row in rows if row["action"] != ON_SITE)
    return hashlib.sha256(json.dumps(seen).encode("utf-8")).hexdigest()[:32]


async def _settings(db) -> dict:
    from services.dolibarr_client import load_settings

    return await load_settings(db)


def _invoice_hint(settings: dict) -> str:
    """Was den Rechnungen noch fehlt, damit sie gleich hinausgehen - sonst leer."""
    from services.dolibarr_billing import tax_confirmed, terms_complete
    from services.dolibarr_client import write_capable

    if settings.get("mode") == "off" or not write_capable(settings):
        return "Dolibarr nimmt gerade keine Rechnungen an – sie werden vorgemerkt und entstehen, sobald der Schreibzugriff da ist."
    if not (terms_complete(settings) and tax_confirmed(settings)):
        return "Die Rechnungen bleiben Entwurf und gehen erst nach der Freigabe in Dolibarr hinaus: Bei den Rechnungsangaben fehlen Zahlungsziel, Konto oder die Bestätigung der Steuersätze."
    return ""


async def preview(db, event: dict) -> dict:
    doc = await event_tally.tally_doc(db, event["id"]) or {}
    rows = await _plan(db, event, doc)
    settings = await _settings(db)
    reason = "" if event_tally.is_closed(doc) else "Erst die Liste abschließen, dann abrechnen."
    shown = []
    for row in rows:
        lines = []
        if row["action"] == TO_INVOICE:
            try:
                lines = [{"label": line["label"], "quantity": line["quantity"], "total_cents": line["total_cents"]} for line in _positions(row["items"], settings)]
            except event_tally.TallyError as exc:
                reason = reason or exc.detail
        shown.append({**{key: row[key] for key in ("key", "name", "tag", "action", "note")}, "cents": abs(row["balance_cents"]),
                      "credit": row["balance_cents"] < 0, "lines": lines})
    due = [row for row in rows if row["action"] != ON_SITE]
    invoiced = {row["key"] for row in rows if row["action"] == TO_INVOICE}
    notices = len([row for row in await event_tally_summary.due(db, event["id"]) if row["key"] not in invoiced])
    return {"rows": shown, "token": _token(rows), "can_settle": bool(due or notices) and not reason, "reason_text": reason if due else "", "notices": notices,
            "invoice_hint": _invoice_hint(settings) if any(row["action"] == TO_INVOICE for row in rows) else "",
            "invoice_from_cents": await invoice_from_cents(db), "settled_at": doc.get("settled_at"), "closed": event_tally.is_closed(doc)}


# ---------------------------------------------------------------- Abrechnen

async def settle(db, event: dict, me: dict, token: str) -> dict:
    counts = {TO_INVOICE: 0, TO_NEXT_DEBT: 0, TO_NEXT_CREDIT: 0}
    try:
        async with event_tally_sale.lock(db, event["id"]), event_tally._lock(db, event["id"]):
            doc = await event_tally.tally_doc(db, event["id"]) or {}
            if not event_tally.is_enabled(doc):
                raise event_tally.TallyError(409, event_tally.OFF_TEXT)
            if not event_tally.is_closed(doc):
                raise event_tally.TallyError(409, "Erst die Liste abschließen, dann abrechnen.")
            rows = await _plan(db, event, doc)
            if _token(rows) != token:
                raise event_tally.TallyError(409, "Inzwischen hat sich etwas geändert – bitte neu laden und prüfen.")
            settings = await _settings(db)
            # Erst alles rechnen, dann schreiben: ein unbekannter Steuersatz hält die ganze Abrechnung an, nicht die halbe.
            due = [(row, _positions(row["items"], settings) if row["action"] == TO_INVOICE else []) for row in rows if row["action"] != ON_SITE]
            # Vor der ersten Zeile merken: ab hier sucht der Rechnungs-Job nach Zeilen ohne Auftrag.
            await event_tally._store(db, event, {"settled_at": now_utc().isoformat(), "settled_by": me["id"], "settle_pending": True,
                                                 "settle_plan": [{"key": row["key"], "state": _state(row)} for row, _lines in due]}, me)
            for row, lines in due:
                await _settle_guest(db, event, me, row, lines)
                counts[row["action"]] += 1
    except MutationLockBusy as exc:
        raise event_tally.TallyError(409, event_tally.BUSY_TEXT) from exc
    await event_tally._audit(db, "event.tally.settle", me["id"], event, {
        "invoices": counts[TO_INVOICE], "debts_moved": counts[TO_NEXT_DEBT], "credits_moved": counts[TO_NEXT_CREDIT],
        "cents": sum(row["balance_cents"] for row, _lines in due if row["action"] == TO_INVOICE)})
    try:
        await finish(db, event["id"])
    except MutationLockBusy:   # jemand schreibt gerade an der Liste - die Zeilen stehen, den Rest macht der Rechnungs-Job
        logger.info("Abrechnung der Strichliste %s macht der Rechnungs-Job fertig", log_safe(event["id"]))
    return {**await preview(db, event), "done": {"invoices": counts[TO_INVOICE], "debts": counts[TO_NEXT_DEBT], "credits": counts[TO_NEXT_CREDIT]}}


async def _settle_guest(db, event: dict, me: dict, row: dict, lines: list[dict]) -> None:
    """Eine Zeile, ein Schreibvorgang - der Gast ist danach ausgeglichen."""
    key, now = row["key"], now_utc().isoformat()
    kind, ref = event_tally.split_key(key)
    existing = await db.event_tally_payments.find_one({"event_id": event["id"], "guest_key": key}, {"_id": 0}) or {}
    entries = event_tally.payment_entries(existing)
    if row["action"] == TO_INVOICE:
        entries.append({"id": new_id(), "kind": account.INVOICE, "cents": row["balance_cents"], "paid_at": now, "paid_by": me["id"],
                        "positions": lines, "revoked_at": None, "revoked_by": None, "revoke_reason": ""})
    else:
        parts = [{"rate": item["rate"], "cents": item["cents"]} for item in row["items"]]
        entries.append(account.entry_out(row["balance_cents"], parts, now, me["id"]))
    guest = event_tally._guest_for_key(await event_tally._registration_for_key(db, event, key), key) or {"name": row["name"]}
    await event_tally._save_payments(db, event, key, kind, ref, guest, existing, entries, now)


# ---------------------------------------------------------------- Rechnungsaufträge

async def _snapshot(db, event_id: str, user_id: str, entry: dict) -> dict:
    user = await db.users.find_one({"id": user_id}, {"_id": 0, "display_name": 1, "username": 1, "email": 1}) or {}
    stable = {"entry": entry["id"], "positions": entry.get("positions") or [], "total_cents": int(entry["cents"])}
    return {"currency": "EUR", "positions": stable["positions"], "total_cents": stable["total_cents"],
            "recipient": {"user_id": user_id, "display_name": user.get("display_name") or user.get("username"), "email": user.get("email")},
            "source": {"kind": KIND, "id": event_id, "registration_id": entry["id"]}, "accepted_at": entry.get("paid_at"), "tax_open": False,
            "hash": hashlib.sha256(json.dumps(stable, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()}


async def create_missing_orders(db, event_id: str) -> int:
    """Jede gültige Rechnungs-Zeile ohne Auftrag bekommt genau einen - unter der Sperre der Liste, damit eine gleichzeitige
    Rücknahme nicht dazwischenkommt."""
    created = 0
    async with event_tally._lock(db, event_id):
        async for payment in db.event_tally_payments.find({"event_id": event_id, "entries.kind": account.INVOICE}, {"_id": 0}):
            for entry in account.active(payment.get("entries")):
                if entry.get("kind") != account.INVOICE or await db.billing_orders.find_one({"kind": KIND, "registration_id": entry["id"]}, {"_id": 0, "id": 1}):
                    continue
                user_id = payment["guest_key"][len(account.USER_PREFIX):]
                await billing_orders.create_order(db, kind=KIND, source_id=event_id, registration_id=entry["id"], user_id=user_id,
                                                  snapshot=await _snapshot(db, event_id, user_id, entry), timing="on_confirm")
                created += 1
    return created


async def _resume(db, event: dict, doc: dict) -> None:
    """Was vom bestätigten Plan noch fehlt (Abbruch mittendrin): nur, wer seither weder abgerechnet wurde noch sich geändert hat."""
    approved = {row["key"]: row["state"] for row in doc.get("settle_plan") or []}
    async with event_tally_sale.lock(db, event["id"]), event_tally._lock(db, event["id"]):
        now = await event_tally.tally_doc(db, event["id"]) or {}
        if now.get("settled_at") != doc.get("settled_at") or not event_tally.is_closed(now):
            return
        payments = await event_tally._payments(db, event["id"])
        # Auch eine wieder zurückgenommene Zeile dieser Abrechnung zählt: die Kasse hat danach anders entschieden.
        done = {key for key, row in payments.items() for entry in event_tally.payment_entries(row)
                if entry.get("kind") in (account.INVOICE, account.CARRY_OUT) and str(entry.get("paid_at")) >= str(doc.get("settled_at"))}
        if not set(approved) - done:
            return
        settings = await _settings(db)
        for row in await _plan(db, event, now):
            if row["key"] not in done and approved.get(row["key"]) == _state(row):
                lines = _positions(row["items"], settings) if row["action"] == TO_INVOICE else []
                await _settle_guest(db, event, {"id": now.get("settled_by")}, row, lines)


async def finish(db, event_id: str) -> int:
    """Nach den Zeilen: Liegengebliebenes, Aufträge, Aufstellungen - dann ist die Abrechnung fertig. Darf beliebig oft laufen."""
    doc = await event_tally.tally_doc(db, event_id) or {}
    event = await db.events.find_one({"id": event_id}, {"_id": 0})
    if event and doc.get("settle_plan"):
        await _resume(db, event, doc)
    created = await create_missing_orders(db, event_id)
    missed = (await event_tally_summary.send(db, event))["missed"] if event else 0
    if missed and str(doc.get("settled_at") or "") > (now_utc() - timedelta(hours=RETRY_HOURS)).isoformat():
        return created   # der nächste Lauf versucht die Aufstellungen noch einmal
    # Nur den Merker dieser Abrechnung: eine neue, die inzwischen begonnen hat, räumt selbst auf.
    await db.event_tallies.update_one({"event_id": event_id, "settled_at": doc.get("settled_at")}, {"$unset": {"settle_pending": "", "settle_plan": ""}})
    return created


async def repair_missing(db, counts: dict) -> None:
    """Für den Rechnungs-Job: eine Abrechnung, die vor den Aufträgen abgebrochen ist."""
    async for doc in db.event_tallies.find({"settle_pending": True}, {"_id": 0, "event_id": 1}):
        counts["looked"] += 1
        try:
            counts["repaired"] += await finish(db, doc["event_id"])
        except Exception:  # noqa: BLE001 - ein Event hält die anderen nicht auf; der nächste Lauf versucht es wieder
            counts["errors"] += 1
            logger.warning("Rechnungsaufträge zur Strichliste %s nicht angelegt", log_safe(doc["event_id"]), exc_info=True)


async def require_revocable(db, key: str, entry: dict) -> None:
    """Ob sich Übertrag oder Rechnung zurücknehmen lässt. Ein Übertrag nur, solange ihn keine Liste geholt hat; eine Rechnung nur
    ohne Beleg (der Auftrag wird dabei storniert) oder wenn sie in Dolibarr nicht mehr gilt."""
    if entry.get("kind") == account.CARRY_IN:
        raise event_tally.TallyError(409, "Das kommt von der letzten Liste – hier gibt es nichts zu stornieren.")
    if entry.get("kind") == account.CARRY_OUT:
        async for row in db.event_tally_payments.find({"guest_key": key, "entries.kind": account.CARRY_IN}, {"_id": 0, "entries": 1}):
            if any(item.get("kind") == account.CARRY_IN and str(item.get("paid_at")) > str(entry.get("paid_at")) for item in account.active(row["entries"])):
                raise event_tally.TallyError(409, "Dieser Übertrag ist schon auf einer anderen Liste angekommen – bitte dort ausgleichen.")
        return
    order = await db.billing_orders.find_one({"kind": KIND, "registration_id": entry["id"]}, {"_id": 0, "id": 1, "status": 1, "payment_state": 1})
    if not order or order.get("status") == "cancelled" or (order.get("status") == "invoiced" and order.get("payment_state") in GONE_STATES):
        return
    done = await db.billing_orders.update_one(
        {"id": order["id"], "status": {"$in": list(UNDO_STATUSES)}, "invoice_id": {"$in": [None, ""]}, **onsite_claim_free()},
        {"$set": {"status": "cancelled", "cancel_reason": "Strichliste: Rechnung zurückgenommen", "updated_at": now_utc().isoformat()}})
    if done.modified_count != 1:
        raise event_tally.TallyError(409, "Die Rechnung liegt schon in Dolibarr – bitte dort gutschreiben. Sobald die Website das gelesen hat (höchstens zehn Minuten), geht es hier.")


# ---------------------------------------------------------------- Stand aller Personen

async def accounts_view(db) -> dict:
    """Alle Getränkekonten mit Stand - für die Kasse. Das Guthaben liegt als fremdes Geld in der Kassa."""
    found = await account.states(db)
    names: dict[str, str] = {}
    last: dict[str, dict] = {}
    async for row in db.event_tally_payments.find({"guest_key": {"$in": list(found)}, "entries.kind": account.CARRY_OUT},
                                                  {"_id": 0, "guest_key": 1, "guest_name": 1, "event_id": 1, "updated_at": 1}):
        if str(row.get("updated_at") or "") >= str(last.get(row["guest_key"], {}).get("updated_at") or ""):
            last[row["guest_key"]] = row
            names[row["guest_key"]] = row.get("guest_name") or "Teilnehmer"
    rows = [{"key": key, "name": names.get(key, "Teilnehmer"), "cents": state["cents"], "event_id": last.get(key, {}).get("event_id")}
            for key, state in found.items()]
    rows.sort(key=lambda row: (event_tally._normalized(row["name"]), row["key"]))
    return {"rows": rows, "credit_cents": sum(row["cents"] for row in rows if row["cents"] > 0),
            "open_cents": -sum(row["cents"] for row in rows if row["cents"] < 0), "invoice_from_cents": await invoice_from_cents(db)}
