"""Startgeld vor Ort (#2869): bar oder mit Karte beim Check-in statt Rechnung vorab.

Die Zahlweise steht im Startgeld-Block des Turniers (``billing.payment_mode``):

- ``invoice``  Rechnung vorab - wie bisher (Vorgabe, auch für alte Turniere ohne Angabe)
- ``onsite``   vor Ort - bar oder Karte beim Check-in
- ``choice``   beides; die anmeldende Person wählt (``fee_payment`` an der Anmeldung)

**Vor Ort** friert die verbindliche Anmeldung den Preis ein wie sonst, legt aber keinen Rechnungsauftrag an - die
Anmeldung steht auf ``billing_status`` „onsite“ (offen, zahlbar vor Ort). Am Turniertag markiert die Turnierleitung im
Reiter „Check-in“ „bar bezahlt“ oder „Karte bezahlt“. Erst daraus entsteht der Rechnungsauftrag, mit dem Vermerk
``onsite`` (Zahlart, Zeitpunkt, Tag, wer kassiert hat). Der Rechnungs-Job macht daraus in Dolibarr eine Rechnung an die
zahlende Person, gibt sie sofort frei und bucht die Zahlung - bar auf das Kassakonto, Karte auf das Bankkonto
(``dolibarr_billing.settle_onsite``). Das ist der Beleg je Person: bezahlt, mit PDF, auf Wunsch per Mail. Nicht-Mitglieder aus
der QR-Anmeldung bekommen dabei - wie bei jeder Rechnung - einen eigenen Kunden.

Die Kasse der Turnierleitung (``cash_view``) liest die Aufträge mit Vermerk: wer bezahlt hat, wer noch offen ist, Summe bar
und Karte je Wiener Tag. Der **Kassenabschluss** (``close_day``) hält je Turnier und Tag die Summen und den gezählten
Bargeldbetrag fest; danach lässt sich an diesem Tag nichts mehr zurücknehmen. Zurücknehmen (falsch getippt) geht nur, solange
noch kein Beleg in Dolibarr liegt.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from models import new_id, now_utc
from services import billing_orders
from services.billing_amounts import onsite_claim_free
from services.dolibarr_policy import CLUB_TZ

PAYMENT_MODES = ("invoice", "onsite", "choice")
METHODS = {"cash": "bar", "card": "Karte"}
ONSITE_OPEN = "onsite"
# Bis zum Beleg in Dolibarr lässt sich eine Zahlung zurücknehmen - danach nur über die Finanzverwaltung (Gutschrift). Auch ein
# gescheiterter oder angehaltener Auftrag hat keinen Beleg (TAB-490); ob doch einer da ist, sagt ``invoice_id``.
UNDO_STATUSES = (*billing_orders.OPEN_STATUSES, "held", "failed")
MAX_NOTE = 300


def payment_mode(offer: dict | None) -> str:
    mode = str((offer or {}).get("payment_mode") or "invoice")
    return mode if mode in PAYMENT_MODES else "invoice"


def normalize_mode(value) -> str:
    mode = str(value or "invoice")
    if mode not in PAYMENT_MODES:
        raise HTTPException(status_code=400, detail="Unbekannte Zahlweise – erlaubt sind Rechnung vorab, vor Ort oder wählbar.")
    return mode


def choice_for(offer: dict | None, pay_onsite: bool | None) -> str | None:
    """Was an der neuen Anmeldung steht: ``onsite`` oder ``invoice`` - nur bei „wählbar“; sonst gilt das Turnier."""
    if payment_mode(offer) != "choice":
        return None
    return "onsite" if pay_onsite else "invoice"


def pays_onsite(offer: dict | None, registration: dict) -> bool:
    """Zahlt diese Anmeldung vor Ort? Bei „wählbar“ entscheidet ihre Wahl; ohne Wahl gilt die Rechnung."""
    mode = payment_mode(offer)
    if mode == "onsite":
        return True
    return mode == "choice" and registration.get("fee_payment") == "onsite"


def club_day(moment: datetime | None = None) -> str:
    return (moment or now_utc()).astimezone(CLUB_TZ).date().isoformat()


def _amount(registration: dict) -> int:
    return int((registration.get("price_snapshot") or {}).get("total_cents") or 0)


def _payer_id(registration: dict) -> str | None:
    snapshot = registration.get("price_snapshot") or {}
    return (snapshot.get("recipient") or {}).get("user_id") or registration.get("costs_accepted_by") or registration.get("user_id")


async def _closed(db, tournament_id: str, day: str) -> dict | None:
    return await db.tournament_cash_closings.find_one({"tournament_id": tournament_id, "day": day}, {"_id": 0})


async def record_payment(db, tournament: dict, registration: dict, me: dict, *, method: str, amount_cents: int,
                         send_receipt: bool) -> dict:
    """„Bar bezahlt“ bzw. „Karte bezahlt“: Rechnungsauftrag mit Vermerk anlegen, die Anmeldung gilt als bezahlt.

    ``amount_cents`` ist der Betrag, den die Turnierleitung gesehen hat - hat er sich geändert, wird nichts gebucht."""
    if method not in METHODS:
        raise HTTPException(status_code=400, detail="Zahlart ist bar oder Karte.")
    if registration.get("billing_status") != ONSITE_OPEN:
        if (registration.get("onsite_payment") or {}).get("method"):
            raise HTTPException(status_code=409, detail="Das Startgeld ist schon als bezahlt vermerkt.")
        raise HTTPException(status_code=409, detail="Diese Anmeldung zahlt nicht vor Ort.")
    if registration.get("status") not in ("approved", "checked_in"):
        raise HTTPException(status_code=409, detail="Bezahlt wird erst mit verbindlicher Teilnahme.")
    total = _amount(registration)
    if total <= 0:
        raise HTTPException(status_code=409, detail="Für diese Anmeldung ist kein Startgeld offen.")
    if int(amount_cents) != total:
        raise HTTPException(status_code=409, detail="Der Betrag hat sich geändert – bitte neu laden und prüfen.")
    payer_id = _payer_id(registration)
    if not payer_id:
        raise HTTPException(status_code=409, detail="Zur Anmeldung gibt es keine zahlende Person – bitte in der Finanzverwaltung klären.")
    now = now_utc()
    day = club_day(now)
    if await _closed(db, tournament["id"], day):
        raise HTTPException(status_code=409, detail="Die Kasse für heute ist schon abgeschlossen.")
    # Nur die Kennung, wer kassiert hat - der Name entsteht beim Lesen (nach einer Kontolöschung „Gelöschter User“).
    onsite = {"method": method, "paid_at": now.isoformat(), "day": day, "recorded_by": me["id"], "send_receipt": bool(send_receipt)}
    # Erst die Anmeldung umstellen - nur wer sie im Stand „offen vor Ort“ erwischt, legt den Auftrag an (kein Doppel).
    claimed = await db.tournament_registrations.update_one(
        {"id": registration["id"], "billing_status": ONSITE_OPEN},
        {"$set": {"billing_status": "paid", "payment_state": "paid", "onsite_payment": {k: onsite[k] for k in ("method", "paid_at", "day")},
                  "updated_at": now.isoformat()}})
    if claimed.modified_count != 1:
        raise HTTPException(status_code=409, detail="Das Startgeld ist schon als bezahlt vermerkt.")
    try:
        order = await billing_orders.create_order(db, kind="tournament", source_id=tournament["id"], registration_id=registration["id"],
                                                  user_id=payer_id, snapshot=registration["price_snapshot"], timing="on_confirm", onsite=onsite)
    except Exception:
        # Ohne Auftrag kein Beleg: die Anmeldung bleibt offen, ein neuer Tipp versucht es wieder.
        await db.tournament_registrations.update_one({"id": registration["id"], "billing_status": "paid"}, {
            "$set": {"billing_status": ONSITE_OPEN, "payment_state": None}, "$unset": {"onsite_payment": ""}})
        raise
    await db.tournament_registrations.update_one({"id": registration["id"]}, {"$set": {"onsite_payment.order_id": (order or {}).get("id")}})
    await db.audit_logs.insert_one({"id": new_id(), "action": "tournament.onsite_fee.paid", "actor_id": me["id"], "target_id": tournament["id"],
                                    "data": {"registration_id": registration["id"], "method": method, "amount_cents": total, "order_id": (order or {}).get("id")},
                                    "created_at": now.isoformat()})
    return {"registration_id": registration["id"], "method": method, "amount_cents": total, "paid_at": onsite["paid_at"], "day": day}


async def undo_payment(db, tournament: dict, registration: dict, me: dict) -> dict:
    """Falsch getippt: zurück auf „offen vor Ort“ - nur, solange kein Beleg in Dolibarr liegt und der Tag offen ist."""
    paid = registration.get("onsite_payment") or {}
    if not paid.get("method"):
        raise HTTPException(status_code=409, detail="Für diese Anmeldung ist keine Zahlung vor Ort vermerkt.")
    if await _closed(db, tournament["id"], paid.get("day") or ""):
        raise HTTPException(status_code=409, detail="Die Kasse für diesen Tag ist abgeschlossen – Korrektur über die Finanzverwaltung.")
    now = now_utc().isoformat()
    # Nur ohne Beleg und nur, solange der Rechnungs-Job nicht gerade daran bucht (QA B2): sonst stünde „zurückgenommen“ da,
    # und der Job legte den Beleg trotzdem an.
    order_filter = {"kind": "tournament", "registration_id": registration["id"], "onsite": {"$exists": True}, "status": {"$in": list(UNDO_STATUSES)},
                    "invoice_id": {"$exists": False}}
    result = await db.billing_orders.update_one({**order_filter, **onsite_claim_free()},
                                                {"$set": {"status": "cancelled", "cancel_reason": "Zahlung vor Ort zurückgenommen", "updated_at": now}})
    if result.modified_count != 1:
        if await db.billing_orders.find_one(order_filter, {"_id": 0, "id": 1}):
            raise HTTPException(status_code=409, detail="Der Beleg wird gerade in Dolibarr angelegt – bitte in einer Minute neu laden. "
                                                        "Liegt er dann vor, geht Zurücknehmen nur noch über die Finanzverwaltung (Gutschrift).")
        raise HTTPException(status_code=409, detail="Der Beleg liegt schon in Dolibarr – zurücknehmen geht nur noch über die Finanzverwaltung (Gutschrift).")
    await db.tournament_registrations.update_one({"id": registration["id"]}, {
        "$set": {"billing_status": ONSITE_OPEN, "payment_state": None, "updated_at": now}, "$unset": {"onsite_payment": ""}})
    await db.audit_logs.insert_one({"id": new_id(), "action": "tournament.onsite_fee.undo", "actor_id": me["id"], "target_id": tournament["id"],
                                    "data": {"registration_id": registration["id"], "method": paid.get("method")}, "created_at": now})
    return {"registration_id": registration["id"], "undone": True}


def _same_payer(order: dict, payer_id: str, registration: dict) -> bool:
    source = (order.get("snapshot") or {}).get("source") or {}
    return order.get("user_id") == payer_id and (source.get("team_id") or None) == (registration.get("team_id") or None)


async def returning_payment(db, registration: dict, payer: dict) -> dict | None:
    """Vor Ort bezahlt, abgemeldet (oder abgelehnt, nicht erschienen) und wieder da (QA B1): die Zahlung liegt schon in der Kasse.
    Die Anmeldung übernimmt sie - Preis, „bezahlt“ und Zahlart -, statt ein zweites Mal kassiert zu werden. Der Auftrag gilt wieder
    als gebucht; liegt sein Beleg schon in Dolibarr, läuft das wie jede Rückkehr nach Storno (``billing_orders.rebook_after_invoice``,
    Prüffall „Wieder angemeldet, Beleg gilt weiter“). Nur dieselbe zahlende Person mit demselben Team; gibt den Preis zurück."""
    order = await db.billing_orders.find_one(
        {"kind": "tournament", "registration_id": registration["id"], "onsite": {"$exists": True}, "booking_state": "cancelled",
         "status": {"$ne": "cancelled"}}, {"_id": 0}, sort=[("created_at", -1)])
    if not order or not _same_payer(order, payer["id"], registration):
        return None
    now = now_utc().isoformat()
    if order.get("status") == "invoiced":
        if not await billing_orders.rebook_after_invoice(db, order, reason=billing_orders.REBOOKED_SELF,
                                                         new_total_cents=int(order.get("total_cents") or 0)):
            return None
        fields = billing_orders.rebooked_fields(order)
    else:
        restored = await db.billing_orders.update_one(
            {"id": order["id"], "booking_state": "cancelled", "status": {"$nin": billing_orders.ONSITE_SETTLED}},
            {"$set": {"updated_at": now}, "$unset": {"booking_state": "", "paid_cents_at_cancel": "", "credit_note_due_at": ""},
             "$push": {"booking_events": {"state": "restored", "at": now, "reason": "Nach Abmeldung wieder angemeldet - vor Ort schon bezahlt"}}})
        if restored.modified_count != 1:
            return None
        fields = {"price_snapshot": order["snapshot"], "billing_status": "paid", "payment_state": "paid"}
    onsite = order.get("onsite") or {}
    fields["onsite_payment"] = {"method": onsite.get("method"), "paid_at": onsite.get("paid_at"), "day": onsite.get("day"), "order_id": order["id"]}
    await db.tournament_registrations.update_one({"id": registration["id"]}, {"$set": {**fields, "updated_at": now}})
    registration.update(fields)
    return registration.get("price_snapshot")


async def returning_registration_id(db, tournament: dict, *, payer_id: str, team_id: str | None) -> str | None:
    """Die Kennung einer gelöschten Anmeldung, zu der vor Ort schon kassiert wurde (QA B1) - damit die neue Anmeldung dieselbe ist
    und ``returning_payment`` die Zahlung findet. Lebt die Anmeldung noch, ist es keine Rückkehr über diesen Weg."""
    order = await db.billing_orders.find_one(
        {"kind": "tournament", "source_id": tournament["id"], "user_id": payer_id, "snapshot.source.team_id": team_id,
         "onsite": {"$exists": True}, "booking_state": "cancelled", "status": {"$ne": "cancelled"}},
        {"_id": 0, "registration_id": 1}, sort=[("created_at", -1)])
    if not order or await db.tournament_registrations.find_one({"id": order["registration_id"]}, {"_id": 0, "id": 1}):
        return None
    return order["registration_id"]


def _receipt_state(order: dict) -> str:
    """Wie weit der Beleg ist: ``waiting`` (noch nicht in Dolibarr), ``booked`` (bezahlt gebucht), ``check`` (Beleg da,
    Zahlung noch nicht gebucht) oder ``problem`` (der Job kommt nicht weiter - Hinweis in der Finanzübersicht)."""
    if order.get("status") == "invoiced":
        return "booked" if order.get("paid") or order.get("payment_state") in ("paid", "paid_reduced", "overpaid") else "check"
    if order.get("status") in ("failed", "waiting_link", "waiting_review") or (order.get("status") == "waiting_write_access" and order.get("note")):
        return "problem"
    return "waiting"


async def cash_view(db, tournament: dict, *, day: str | None = None) -> dict:
    """Die Kasse der Turnierleitung: bezahlt (je Zahlung), offen vor Ort, Summen je Tag und die Abschlüsse."""
    orders = await db.billing_orders.find(
        {"kind": "tournament", "source_id": tournament["id"], "onsite": {"$exists": True}, "status": {"$ne": "cancelled"}},
        {"_id": 0, "id": 1, "registration_id": 1, "total_cents": 1, "currency": 1, "onsite": 1, "status": 1, "note": 1, "paid": 1,
         "payment_state": 1, "invoice_id": 1, "invoice_ref": 1, "snapshot.source.display_name": 1}).sort("onsite.paid_at", 1).to_list(2000)
    open_rows = await db.tournament_registrations.find(
        {"tournament_id": tournament["id"], "billing_status": ONSITE_OPEN, "status": {"$in": ["approved", "checked_in"]}},
        {"_id": 0, "id": 1, "display_name": 1, "team_name": 1, "status": 1, "price_snapshot.total_cents": 1, "price_snapshot.currency": 1},
    ).to_list(2000)
    closings = await db.tournament_cash_closings.find({"tournament_id": tournament["id"]}, {"_id": 0, "tournament_id": 0}).sort("day", 1).to_list(400)
    closed_days = {row["day"] for row in closings}
    staff_ids = sorted(({(order.get("onsite") or {}).get("recorded_by") for order in orders} | {row.get("closed_by") for row in closings}) - {None})
    staff = {row["id"]: row.get("display_name") or row.get("username") or "" for row in await db.users.find(
        {"id": {"$in": staff_ids}}, {"_id": 0, "id": 1, "display_name": 1, "username": 1}).to_list(len(staff_ids) + 1)} if staff_ids else {}
    for row in closings:
        row["closed_by_name"] = staff.get(row.get("closed_by"), "Gelöschter User")
    days: dict[str, dict] = {}
    paid = []
    for order in orders:
        onsite = order.get("onsite") or {}
        paid_day = onsite.get("day") or ""
        totals = days.setdefault(paid_day, {"day": paid_day, "cash_cents": 0, "card_cents": 0, "count": 0})
        cents = int(order.get("total_cents") or 0)
        totals["cash_cents" if onsite.get("method") == "cash" else "card_cents"] += cents
        totals["count"] += 1
        if day and paid_day != day:
            continue
        paid.append({
            "registration_id": order.get("registration_id"), "name": (order.get("snapshot") or {}).get("source", {}).get("display_name") or "Anmeldung",
            "amount_cents": cents, "currency": order.get("currency") or "EUR", "method": onsite.get("method"), "paid_at": onsite.get("paid_at"),
            "day": paid_day, "recorded_by_name": staff.get(onsite.get("recorded_by"), "Gelöschter User"), "receipt": _receipt_state(order),
            "invoice_ref": order.get("invoice_ref") or "", "send_receipt": bool(onsite.get("send_receipt")),
            "can_undo": order.get("status") in UNDO_STATUSES and not order.get("invoice_id") and paid_day not in closed_days,
        })
    for totals in days.values():
        totals["total_cents"] = totals["cash_cents"] + totals["card_cents"]
        totals["closed"] = totals["day"] in closed_days
    return {
        "payment_mode": payment_mode(tournament.get("billing")),
        "today": club_day(),
        "paid": paid,
        "open": sorted(({"registration_id": row["id"], "name": row.get("team_name") or row.get("display_name") or "Anmeldung",
                         "amount_cents": _amount(row), "currency": (row.get("price_snapshot") or {}).get("currency") or "EUR",
                         "checked_in": row.get("status") == "checked_in"} for row in open_rows), key=lambda row: row["name"].casefold()),
        "days": sorted(days.values(), key=lambda row: row["day"]),
        "closings": closings,
    }


async def close_day(db, tournament: dict, me: dict, *, day: str, counted_cash_cents: int | None, note: str) -> dict:
    """Kassenabschluss eines Tages: Summen bar und Karte festhalten, dazu das gezählte Bargeld. Einmal je Tag."""
    if day > club_day():
        raise HTTPException(status_code=400, detail="Ein Tag in der Zukunft lässt sich nicht abschließen.")
    if await _closed(db, tournament["id"], day):
        raise HTTPException(status_code=409, detail="Dieser Tag ist schon abgeschlossen.")
    view = await cash_view(db, tournament)
    totals = next((row for row in view["days"] if row["day"] == day), {"cash_cents": 0, "card_cents": 0, "count": 0, "total_cents": 0})
    doc = {
        "id": new_id(), "tournament_id": tournament["id"], "day": day,
        "cash_cents": totals["cash_cents"], "card_cents": totals["card_cents"], "total_cents": totals["total_cents"], "count": totals["count"],
        "counted_cash_cents": counted_cash_cents,
        "difference_cents": None if counted_cash_cents is None else int(counted_cash_cents) - totals["cash_cents"],
        "note": (note or "").strip()[:MAX_NOTE],
        "closed_by": me["id"], "closed_at": now_utc().isoformat(),
    }
    try:
        await db.tournament_cash_closings.insert_one(doc)
    except DuplicateKeyError as exc:
        raise HTTPException(status_code=409, detail="Dieser Tag ist schon abgeschlossen.") from exc
    doc.pop("_id", None)
    doc["closed_by_name"] = str(me.get("display_name") or me.get("username") or "")
    await db.audit_logs.insert_one({"id": new_id(), "action": "tournament.onsite_fee.close_day", "actor_id": me["id"], "target_id": tournament["id"],
                                    "data": {"day": day, "cash_cents": doc["cash_cents"], "card_cents": doc["card_cents"],
                                             "difference_cents": doc["difference_cents"]}, "created_at": doc["closed_at"]})
    return doc
