"""Barverkauf der Getränke-Strichliste in Dolibarr (#2633, Stufe 2, Teil 1).

Entscheidungen des Obmanns (07. und 08.12.2026): **ein Barverkauf je Event**, **ohne Namen**, mit Lagerabbuchung.

- Gebucht wird in das Dolibarr des Vereins (Einstellungen → Dolibarr): eine Rechnung an den Geschäftspartner
  „Barverkauf Getränke“, freigegeben und als bar bezahlt auf das gewählte Kassakonto. Nur die Kasse (Bereich Finanzen),
  nur nach dem Abschließen der Liste.
- **Gebucht wird, was abgehakt ist**: von Gästen, die ganz bezahlt haben, jeder Strich je Getränk und Preis; Teilzahlungen
  als eine Zeile „Teilzahlungen“. Offenes steht nicht auf dem Beleg. Bezahlt heißt mit Geld gedeckt (#3328): bar hier oder mit
  Guthaben von früher. Was auf einer Rechnung steht oder auf die nächste Liste geht, steht nie auch hier; vom letzten Mal
  Offenes, das hier bezahlt wurde, kommt als eigene Zeile dazu.
- **Lager**: das bucht schon jeder Strich (#2655). Die Zeilen tragen deshalb **kein** Produkt - sonst zöge Dolibarr
  denselben Verbrauch beim Freigeben ein zweites Mal ab.
- **Genau einmal**: Der Beleg trägt ``ref_ext`` ``tls-strichliste-<Event>``. Jeder neue Versuch sieht zuerst nach, was in
  Dolibarr schon da ist (Beleg, Freigabe, Zahlung), und macht nur den fehlenden Schritt. Liegt der Beleg schon da, zählt
  **sein** Betrag: Vorschau und Bestätigung nennen ihn, was seither abgehakt wurde, ist der Unterschied.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timezone

from models import new_id, now_utc
from services import event_tally, event_tally_stock
from services import event_tally_account as account
from services.date_text import as_utc
from services.dolibarr_client import DolibarrClient, DolibarrError, load_settings, write_capable
from services.dolibarr_policy import CLUB_TZ
from services.log_safe import log_safe
from services.mutation_lock import MutationLockBusy, mutation_lock

logger = logging.getLogger("tls.events.tally.sale")

CUSTOMER_NAME = "Barverkauf Getränke"
CASH_CODE = "LIQ"
# Dolibarrs Kontoart „Kasse“ (``llx_bank_account.courant``).
CASH_ACCOUNT_TYPE = "2"
PARTIAL_LABEL = "Teilzahlungen Getränke"
CARRIED_LABEL = "Getränke vom letzten Mal"

BOOKING, BOOKED = "booking", "booked"


def ref_ext_for(event_id: str) -> str:
    return f"tls-strichliste-{event_id}"


# ---------------------------------------------------------------- Was gebucht würde

async def bookable(db, event_id: str) -> dict:
    """Die Zeilen aus dem Abgehakten: je Getränk und Preis die Striche der ganz Bezahlten, dazu die Teilzahlungen."""
    marks = await db.event_tally_marks.find(
        {"event_id": event_id, "revoked_at": None},
        {"_id": 0, "guest_key": 1, "drink_id": 1, "drink_name": 1, "price_cents": 1},
    ).to_list(200000)
    # Aus den Zahlungszeilen (Teil 3): stornierte Zahlungen zählen nicht.
    payments = (await event_tally.entries_by_guest(db, [event_id])).get(event_id, {})
    totals: dict[str, int] = {}
    for mark in marks:
        totals[mark["guest_key"]] = totals.get(mark["guest_key"], 0) + int(mark.get("price_cents") or 0)
    covered = {key: account.covered_cents(totals.get(key, 0), payments.get(key, [])) for key in set(totals) | set(payments)}
    debts = {key: account.debt_parts(entries) for key, entries in payments.items()}
    full = {key for key, cents in covered.items() if cents >= totals.get(key, 0) + sum(part["cents"] for part in debts.get(key, []))}
    partial_cents = sum(cents for key, cents in covered.items() if key not in full)
    grouped: dict[tuple, dict] = {}
    for mark in marks:
        price = int(mark.get("price_cents") or 0)
        if mark["guest_key"] not in full or price <= 0:
            continue
        line = grouped.setdefault((mark.get("drink_id"), price), {
            "drink_id": mark.get("drink_id"), "name": mark.get("drink_name") or "Getränk", "price_cents": price, "qty": 0})
        line["qty"] += 1
    # Nur diese Getränke entscheiden über den Steuersatz der Teilzahlungen.
    partial_drinks = sorted({str(mark.get("drink_id")) for mark in marks
                             if mark["guest_key"] not in full and covered.get(mark["guest_key"], 0) > 0})
    lines = sorted(grouped.values(), key=lambda row: (row["name"].lower(), row["price_cents"]))
    for part in account.merge_parts([part for key in full for part in debts.get(key, [])]):
        lines.append({"drink_id": None, "name": CARRIED_LABEL, "price_cents": part["cents"], "qty": 1, "rate": part["rate"]})
    if partial_cents:
        lines.append({"drink_id": None, "name": PARTIAL_LABEL, "price_cents": partial_cents, "qty": 1})
    amount = sum(line["price_cents"] * line["qty"] for line in lines)
    # Offen ist, was weder gedeckt noch auf einer Rechnung oder der nächsten Liste ist.
    still_open = sum(max(totals.get(key, 0) - sum(int(entry.get("cents") or 0) for entry in payments.get(key, [])), 0) for key in covered)
    partial_rates = sorted({part["rate"] for key, cents in covered.items() if key not in full and cents > 0 for part in debts.get(key, [])})
    return {"lines": lines, "amount_cents": amount, "open_cents": still_open, "partial_drinks": partial_drinks, "partial_rates": partial_rates,
            "covered": [{"key": key, "cents": cents} for key, cents in sorted(covered.items()) if cents > 0]}


async def sold_by_guest(db, event_id: str, sale: dict | None) -> dict[str, int]:
    """Wie viel je Gast schon auf dem Barverkauf steht. Ist später weniger davon gedeckt (Zahlung oder Strich storniert), darf das
    Abrechnen daraus weder eine Rechnung noch einen Übertrag machen - es wäre derselbe Umsatz ein zweites Mal (#3328)."""
    sale = sale or {}
    if "covered" in sale:
        return {row["key"]: int(row["cents"]) for row in sale["covered"]}
    booked = str(sale.get("booked_at") or "")
    if not booked:
        return {}

    def then(row: dict, since: str) -> bool:
        return str(row.get(since) or "") <= booked and (not row.get("revoked_at") or str(row["revoked_at"]) > booked)

    # Belege von vor #3328 kennen nur ihren Zeitpunkt: den Stand von damals nachrechnen.
    totals = event_tally._totals([mark for mark in await event_tally._marks(db, event_id, active_only=False) if then(mark, "created_at")])
    sold = {}
    for key, payment in (await event_tally._payments(db, event_id)).items():
        entries = [{**entry, "revoked_at": None} for entry in event_tally.payment_entries(payment) if then(entry, "paid_at")]
        sold[key] = account.covered_cents(totals.get(key, {}).get("total_cents", 0), entries)
    return sold


async def _credit(db, event_id: str) -> int:
    totals = event_tally._totals(await event_tally._marks(db, event_id))
    paid = (await event_tally.entries_by_guest(db, [event_id])).get(event_id, {})
    return sum(max(sum(int(entry.get("cents") or 0) for entry in entries) - totals.get(key, {}).get("total_cents", 0), 0)
               for key, entries in paid.items())


def _cents(invoice: dict) -> int:
    return round(float(invoice.get("total_ttc") or 0) * 100)


async def _existing_invoice(client: DolibarrClient, event_id: str) -> dict | None:
    found = await client.invoices_by_ref_ext(ref_ext_for(event_id))
    return await client.invoice(int(found[0]["id"])) if found else None


def _sale_view(sale: dict | None, amount_cents: int) -> dict | None:
    if not sale:
        return None
    booked = sale.get("state") == BOOKED
    return {"state": sale.get("state"), "invoice_ref": sale.get("invoice_ref") or "", "amount_cents": sale.get("amount_cents") or 0,
            "total_cents": sale.get("total_cents"), "booked_at": sale.get("booked_at"), "error": sale.get("error") or "",
            # Nach der Buchung noch abgehakt (oder zurückgenommen): das trägt die Kasse in Dolibarr nach.
            "difference_cents": amount_cents - int(sale.get("amount_cents") or 0) if booked else 0}


async def _cash_accounts(client: DolibarrClient) -> list[dict] | None:
    rows = await client.bank_accounts()
    if rows is None:
        return None
    # Nur Kassakonten: Dolibarr nähme eine Barzahlung auch auf dem Girokonto an.
    accounts = [{"id": int(row["id"]), "label": str(row.get("label") or row.get("ref") or f"Konto {row['id']}")[:80]}
                for row in rows if str(row.get("id") or "").isdigit() and str(row.get("clos") or "0") != "1"
                and str(row.get("type", row.get("courant", ""))) == CASH_ACCOUNT_TYPE]
    return sorted(accounts, key=lambda row: (row["label"].lower(), row["id"]))


async def _settings_problem(settings: dict) -> str:
    if settings.get("mode") == "off":
        return "Dolibarr ist nicht eingerichtet."
    if not write_capable(settings):
        return "Schreiben in Dolibarr ist aus (Einstellungen → Dolibarr: Modus „live“ und Schreibzugriff)."
    return ""


async def preview(db, event: dict) -> dict:
    """Für die Kasse: was gebucht würde, die Kassakonten, Hinweise und der Stand einer schon begonnenen Buchung."""
    doc = await event_tally.tally_doc(db, event["id"]) or {}
    data = await bookable(db, event["id"])
    settings = await load_settings(db)
    sale = doc.get("sale")
    accounts: list[dict] = []
    reason = ""
    # Liegt aus einem abgebrochenen Versuch schon ein Beleg da, wird dieser fertig gebucht - mit seinem Betrag.
    pending = None
    if (sale or {}).get("state") == BOOKING and not await _settings_problem(settings):
        try:
            pending = await _existing_invoice(DolibarrClient(settings), event["id"])
        except DolibarrError as exc:
            reason = f"Dolibarr ist gerade nicht erreichbar ({exc.text})."
    later_cents = 0
    if pending:
        later_cents = data["amount_cents"] - _cents(pending)
        data = {**data, "amount_cents": _cents(pending), "lines": sale.get("lines") or []}
    if not reason and (sale or {}).get("state") != BOOKED:
        if not event_tally.is_closed(doc):
            reason = "Erst die Liste abschließen, dann buchen."
        elif data["amount_cents"] <= 0 and not pending:
            reason = "Noch nichts abgehakt – es gibt nichts zu buchen."
        else:
            reason = await _settings_problem(settings)
        if not reason:
            try:
                found = await _cash_accounts(DolibarrClient(settings))
                if found:
                    accounts = found
                else:
                    reason = ("In Dolibarr ist kein Kassakonto zu sehen – es braucht ein offenes Konto der Art „Kasse“ und für den "
                              "Website-Benutzer das Recht „Bankkonten einsehen“.")
            except DolibarrError as exc:
                reason = f"Dolibarr ist gerade nicht erreichbar ({exc.text})."
    hints = []
    # Bezahlt, aber nicht vertrunken: das steht auf keinem Beleg, liegt aber in der Kassa.
    credit_cents = await _credit(db, event["id"])
    if credit_cents:
        hints.append(f"In der Kassa liegen noch {event_tally._euro(credit_cents)} € Guthaben von Gästen. Das kommt nicht auf den Beleg – "
                     "auszahlen oder unter „Abrechnen“ auf die nächste Liste mitgeben.")
    elsewhere = sum(state["cents"] for state in (await account.states(db)).values() if state["cents"] > 0)
    if elsewhere:
        hints.append(f"Auf Getränkekonten stehen insgesamt {event_tally._euro(elsewhere)} € Guthaben – dieses Geld liegt in der Kassa, gehört aber "
                     "den Gästen. Auf einen Beleg kommt es erst, wenn es vertrunken ist.")
    if not event_tally_stock.warehouse_of(doc):
        hints.append("Kein Lager gewählt – vom Lager wurde nichts abgebucht.")
    elif await db.event_tally_stock_moves.count_documents(
            {"event_id": event["id"], "state": {"$in": list(event_tally_stock.OPEN_STATES)}}):
        hints.append("Es sind noch Lagerbuchungen offen oder fehlgeschlagen – siehe Bestand.")
    data.pop("partial_drinks")
    data.pop("partial_rates")
    data.pop("covered")
    return {**data, "pending_ref": str((pending or {}).get("ref") or ""), "later_cents": later_cents, "can_book": not reason and (sale or {}).get("state") != BOOKED, "reason_text": reason, "accounts": accounts,
            "hints": hints, "sale": _sale_view(sale, data["amount_cents"])}


# ---------------------------------------------------------------- Buchen

def _day_timestamp(event: dict) -> int:
    """Der Tag des Events (Ende, Wiener Zeit) mittags - nie in der Zukunft."""
    moment = as_utc(event.get("end_date")) or as_utc(event.get("start_date"))
    today: date = now_utc().astimezone(CLUB_TZ).date()
    day = min(moment.astimezone(CLUB_TZ).date(), today) if moment else today
    return int(datetime.combine(day, time(12, 0), tzinfo=CLUB_TZ).timestamp())


async def _tax_rates(client: DolibarrClient, drinks: list[dict], lines: list[dict], partial_drinks: list[str],
                     partial_rates: list[float]) -> dict:
    """Der Steuersatz je Getränk, wie ihn das Produkt in Dolibarr führt; eigene Einträge ohne Produkt sind ohne Steuer.
    Teilzahlungen gehören zu keinem einzelnen Getränk: sie gehen nur, wenn die Getränke der Teilzahler denselben Satz haben."""
    products = {drink["id"]: int(drink["product_id"]) for drink in drinks if event_tally_stock.tracked(drink)}
    partial = any(line["name"] == PARTIAL_LABEL and line["drink_id"] is None for line in lines)
    cache: dict[int, float] = {}
    rates: dict = {}
    wanted = {line["drink_id"] for line in lines if line["drink_id"]} | (set(partial_drinks) if partial else set())
    for drink_id in wanted:
        product_id = products.get(drink_id)
        if product_id and product_id not in cache:
            cache[product_id] = float((await client.product(product_id)).get("tva_tx") or 0)
        rates[drink_id] = cache.get(product_id, 0.0) if product_id else 0.0
    if partial:
        found = {rates[drink_id] for drink_id in partial_drinks} | set(partial_rates)
        if len(found) > 1:
            raise event_tally.TallyError(409, (
                "Die Getränke der Teilzahlungen haben verschiedene Steuersätze – sie lassen sich keinem zuordnen. "
                "Bitte erst diese Teilzahlungen fertig abhaken oder zurücknehmen."))
        rates[None] = found.pop() if found else 0.0
    return rates


def _invoice_line(line: dict, rate: float) -> dict:
    gross = line["price_cents"] / 100
    return {"desc": line["name"][:1000], "qty": line["qty"], "tva_tx": rate, "product_type": 0,
            "subprice": gross if rate == 0 else round(gross / (1 + rate / 100), 6)}


async def _customer(client: DolibarrClient) -> int:
    found = await client.thirdparties_by_name(CUSTOMER_NAME)
    if found:
        return min(int(row["id"]) for row in found)
    return await client.create_thirdparty(
        name=CUSTOMER_NAME, email=None, note="Von der Website angelegt: Barverkauf der Getränke-Strichliste, ohne Namen.")


async def _cash_type(client: DolibarrClient) -> int:
    for row in await client.payment_types() or []:
        if str(row.get("code") or "").upper() == CASH_CODE and str(row.get("id") or "").isdigit():
            return int(row["id"])
    raise event_tally.TallyError(409, "In Dolibarr fehlt die Zahlungsart „Bar“ (LIQ), oder sie ist nicht lesbar.")


async def _store(db, event_id: str, fields: dict) -> None:
    await db.event_tallies.update_one({"event_id": event_id}, {"$set": {f"sale.{key}": value for key, value in fields.items()}})


def lock(db, event_id: str, wait_seconds: float = 0):
    """Eine Buchung je Event zur selben Zeit. Auch das Abrechnen und Zahlungen auf einer abgeschlossenen Liste (#3328) nehmen sie:
    solange der Beleg entsteht, wandert kein Guthaben weiter. Immer vor der Sperre der Liste."""
    return mutation_lock(db, f"event_tally_sale:{event_id}", wait_seconds=wait_seconds)


async def book(db, event: dict, me: dict, *, account_id: int, amount_cents: int) -> dict:
    """Den Barverkauf anlegen, freigeben und als bar bezahlt buchen - oder eine abgebrochene Buchung fertig machen.
    ``amount_cents`` ist der Betrag, den die Kasse gesehen hat: hat er sich geändert, wird nichts gebucht."""
    try:
        async with lock(db, event["id"]):
            await _book(db, event, me, account_id=account_id, amount_cents=amount_cents)
    except MutationLockBusy as exc:
        raise event_tally.TallyError(409, "Die Buchung läuft gerade schon – bitte kurz warten.") from exc
    return await preview(db, event)


async def _book(db, event: dict, me: dict, *, account_id: int, amount_cents: int) -> None:
    doc = await event_tally.tally_doc(db, event["id"]) or {}
    sale = doc.get("sale") or {}
    if sale.get("state") == BOOKED:
        raise event_tally.TallyError(409, f"Schon gebucht ({sale.get('invoice_ref')}) – je Event gibt es einen Barverkauf.")
    if not event_tally.is_closed(doc):
        raise event_tally.TallyError(409, "Erst die Liste abschließen, dann buchen.")
    settings = await load_settings(db)
    problem = await _settings_problem(settings)
    if problem:
        raise event_tally.TallyError(409, problem)
    # Unter der Sperre der Liste: Striche und Zahlungen gehören zum selben Stand, und genau der steht je Gast auf dem Beleg.
    async with event_tally._lock(db, event["id"]):
        data = await bookable(db, event["id"])
    covered = data["covered"]
    ref_ext = ref_ext_for(event["id"])
    try:
        client = DolibarrClient(settings)
        if not any(row["id"] == account_id for row in await _cash_accounts(client) or []):
            raise event_tally.TallyError(400, "Dieses Konto gibt es in Dolibarr nicht (oder es ist geschlossen).")
        cash_type = await _cash_type(client)
        invoice = await _existing_invoice(client, event["id"])
        # Gebucht wird nur, was die Kasse bestätigt hat: den Betrag des vorhandenen Belegs, sonst den des Abgehakten.
        booked_cents = _cents(invoice) if invoice else data["amount_cents"]
        if booked_cents <= 0:
            raise event_tally.TallyError(409, "Noch nichts abgehakt – es gibt nichts zu buchen.")
        if booked_cents != amount_cents:
            raise event_tally.TallyError(409, "Der Betrag hat sich geändert – bitte neu laden und prüfen.")
        if invoice:
            invoice_id = int(invoice["id"])
            # Der Beleg ist von damals, also auch sein Stand. Ein Versuch von vor #3328 kennt nur den Zeitpunkt des Belegs.
            if "covered" in sale:
                covered = sale["covered"]
            elif str(invoice.get("date_creation") or "").isdigit():
                made = datetime.fromtimestamp(int(invoice["date_creation"]), tz=timezone.utc).isoformat()
                covered = [{"key": key, "cents": cents} for key, cents in (await sold_by_guest(db, event["id"], {"booked_at": made})).items() if cents > 0]
        else:
            lines = data["lines"]
            rates = await _tax_rates(client, doc.get("drinks") or [], lines, data["partial_drinks"], data["partial_rates"])
            socid = await _customer(client)
            # Vor dem Beleg festhalten, was darauf steht - ein Abbruch ab hier verliert das nicht.
            await db.event_tallies.update_one({"event_id": event["id"]}, {"$set": {"sale": {
                "state": BOOKING, "ref_ext": ref_ext, "amount_cents": data["amount_cents"], "lines": lines, "error": "", "covered": covered}}})
            note = f"Getränke-Strichliste: {event.get('name') or 'Event'} – Barverkauf ohne Namen"
            invoice_id = await client.create_invoice({
                "socid": socid, "type": 0, "date": _day_timestamp(event), "ref_ext": ref_ext, "note_public": note[:1000],
                "fk_account": account_id, "mode_reglement_id": cash_type,
                "lines": [_invoice_line(line, line["rate"] if "rate" in line else rates[line["drink_id"]]) for line in lines]})
        invoice = await client.invoice(invoice_id)
        if str(invoice.get("statut", invoice.get("status"))) == "0":
            await client.validate_invoice(invoice_id)
            invoice = await client.invoice(invoice_id)
        total = _cents(invoice)
        # Nie ein zweites Mal kassieren. Liegt nur ein Teil als bezahlt da, entscheidet ein Mensch in Dolibarr.
        if str(invoice.get("paye") or "0") != "1":
            paid = round(sum(float(row.get("amount") or 0) for row in await client.invoice_payments(invoice_id)) * 100)
            if 0 < paid < total:
                raise event_tally.TallyError(409, (
                    f"Auf dem Beleg {invoice.get('ref')} liegt in Dolibarr schon eine Teilzahlung – bitte dort fertig kassieren "
                    "und danach noch einmal buchen."))
        else:
            paid = total
        if paid < total:
            await client.add_invoice_payment(invoice_id, {
                "datepaye": _day_timestamp(event), "paymentid": cash_type, "closepaidinvoices": "yes", "accountid": account_id,
                "num_payment": "", "comment": f"Barverkauf Getränke – {event.get('name') or 'Event'}"[:250]})
    except DolibarrError as exc:
        detail = str((exc.server_detail or exc.detail or {}).get("message") or "")[:200]
        text = f"Dolibarr: {exc.text}" + (f" ({detail})" if detail else "")
        logger.warning("[tally] Barverkauf für Event %s nicht gebucht: %s", log_safe(event["id"]), exc.kind)
        await db.event_tallies.update_one({"event_id": event["id"], "sale": {"$exists": True}}, {"$set": {"sale.error": text}})
        raise event_tally.TallyError(502, f"{text} – noch einmal buchen setzt fort, es wird nichts doppelt angelegt.") from exc
    now = now_utc().isoformat()
    await _store(db, event["id"], {
        "state": BOOKED, "ref_ext": ref_ext, "amount_cents": booked_cents, "covered": covered,
        "invoice_id": invoice_id, "invoice_ref": str(invoice.get("ref") or ""), "total_cents": total, "account_id": account_id,
        "booked_at": now, "booked_by": me["id"], "error": ""})
    await db.audit_logs.insert_one({"id": new_id(), "action": "event.tally.sale", "actor_id": me["id"], "target_id": event["id"],
                                    "data": {"invoice_id": invoice_id, "amount_cents": booked_cents}, "created_at": now})
