"""Startgeld vor Ort (#2869): bar oder Karte beim Check-in statt Rechnung vorab - mit bezahltem Beleg je Person in Dolibarr,
Kasse der Turnierleitung und Kassenabschluss. Dolibarr ist die Attrappe aus ``dolibarr_fake``."""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dolibarr_fake import API_KEY, BASE_URL, FakeDolibarr  # noqa: E402
from flow_harness import make_flow  # noqa: E402
from models import now_utc  # noqa: E402
from services import billing_orders, dolibarr_client, tournament_onsite_fees  # noqa: E402
from services.secret_store import encrypt_secret  # noqa: E402

CASH_ACCOUNT, BANK_ACCOUNT = 7, 3


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


@pytest.fixture
def fake(monkeypatch):
    instance = FakeDolibarr()
    monkeypatch.setattr(dolibarr_client, "_transport", instance.transport())
    monkeypatch.setattr(dolibarr_client, "RETRY_PAUSES", (0, 0))
    return instance


async def connect(flow, **extra):
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {
        "id": "dolibarr", "mode": "live", "environment": "production", "base_url": BASE_URL, "api_key": encrypt_secret(API_KEY),
        "instance": "verein", "entity": 1, "write_enabled": True, "tax_confirmed_at": now_utc().isoformat(),
        "onsite_cash_account_id": CASH_ACCOUNT, "invoice_bank_account_id": BANK_ACCOUNT, **extra}}, upsert=True)


async def person(flow, name, *, role="player"):
    user = await flow.add_user(role=role, name=name)
    fields = {"email": f"{name}@example.test", "display_name": name.capitalize()}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    user.update(fields)
    return user


def fee(mode):
    return {"enabled": True, "payment_mode": mode, "positions": [{"key": "startgeld", "label": "Startgeld", "amount": "15", "basis": "per_registration"}]}


async def tournament(flow, admin, mode):
    flow.act_as(admin)
    if not await flow.db.games.find_one({"id": "g1"}):
        await flow.db.games.insert_one({"id": "g1", "name": "Rocket League", "slug": "rocket-league"})
    response = await flow.post("/api/tournaments", json={
        "title": "Lions Cup", "game_id": "g1", "status": "registration_open", "visibility": "public", "is_public": True,
        "format": "single_elim", "team_mode": "solo", "team_size": 1, "max_participants": 32, "event_mode": "local",
        "start_date": (now_utc() + timedelta(days=10)).isoformat(), "billing": fee(mode)})
    assert response.status_code == 200, response.text
    return response.json()


async def register(flow, user, tournament_id, **body):
    flow.act_as(user)
    response = await flow.post(f"/api/tournaments/{tournament_id}/register",
                               json={"accept_rules": True, "accept_privacy": True, "accept_costs": True, **body})
    assert response.status_code == 200, response.text
    return response.json()


async def pay(flow, lead, tid, rid, method="cash", amount=1500, **extra):
    flow.act_as(lead)
    return await flow.post(f"/api/tournaments/{tid}/lead/cash/{rid}", json={"method": method, "amount_cents": amount, **extra})


@pytest.mark.asyncio
async def test_payment_mode_decides_whether_an_invoice_comes_ahead(flow):
    kassier = await person(flow, "kassier", role="club_admin")
    onsite = await tournament(flow, kassier, "onsite")
    assert onsite["offer"]["payment_mode"] == "onsite"
    paula = await person(flow, "paula")
    reg = await register(flow, paula, onsite["id"])
    stored = await flow.db.tournament_registrations.find_one({"id": reg["id"]}, {"_id": 0})
    assert stored["billing_status"] == "onsite" and stored["price_snapshot"]["total_cents"] == 1500
    assert await flow.db.billing_orders.count_documents({}) == 0, "vor Ort: keine Rechnung bei der Anmeldung"
    flow.act_as(paula)
    own = next(r for r in (await flow.get(f"/api/tournaments/{onsite['id']}/bracket")).json()["registrations"] if r.get("user_id") == paula["id"])
    assert own["price"]["pay_onsite"] is True and own["price"]["onsite_method"] is None

    # Wählbar: die Person entscheidet - ohne Wahl gilt die Rechnung.
    choice = await tournament(flow, kassier, "choice")
    anna, ben = await person(flow, "anna"), await person(flow, "ben")
    on = await register(flow, anna, choice["id"], pay_onsite=True)
    off = await register(flow, ben, choice["id"])
    assert (await flow.db.tournament_registrations.find_one({"id": on["id"]}))["billing_status"] == "onsite"
    assert (await flow.db.tournament_registrations.find_one({"id": off["id"]}))["billing_status"] == "pending"
    orders = await flow.db.billing_orders.find({}, {"_id": 0}).to_list(10)
    assert [order["registration_id"] for order in orders] == [off["id"]]

    # Unbekannte Zahlweise wird abgelehnt.
    flow.act_as(kassier)
    bad = await flow.client.put(f"/api/tournaments/{onsite['id']}", json={"billing": fee("paypal")})
    assert bad.status_code == 400 and "Zahlweise" in bad.json()["detail"]


@pytest.mark.asyncio
async def test_cash_at_checkin_becomes_a_paid_receipt_in_dolibarr(flow, fake):
    await connect(flow)
    kassier = await person(flow, "kassier", role="club_admin")
    t = await tournament(flow, kassier, "onsite")
    gast = await person(flow, "gast")
    reg = await register(flow, gast, t["id"])

    flow.act_as(kassier)
    board = (await flow.get(f"/api/tournaments/{t['id']}/lead/checkin")).json()
    row = next(r for r in board["rows"] if r["id"] == reg["id"])
    assert row["fee"] == "onsite" and row["fee_cents"] == 1500 and board["counts"]["fee_onsite"] == 1

    changed = await pay(flow, kassier, t["id"], reg["id"], amount=1000)
    assert changed.status_code == 409 and "Betrag" in changed.json()["detail"]
    paid = await pay(flow, kassier, t["id"], reg["id"])
    assert paid.status_code == 200, paid.text
    again = await pay(flow, kassier, t["id"], reg["id"], method="card")
    assert again.status_code == 409, "zweimal kassieren geht nicht"
    stored = await flow.db.tournament_registrations.find_one({"id": reg["id"]}, {"_id": 0})
    assert stored["billing_status"] == "paid" and stored["onsite_payment"]["method"] == "cash"
    order = await flow.db.billing_orders.find_one({"kind": "tournament"}, {"_id": 0})
    assert order["onsite"]["method"] == "cash" and order["status"] == "pending" and order["user_id"] == gast["id"]

    counts = await billing_orders.classify_due()
    assert counts["invoiced"] == 1
    order = await flow.db.billing_orders.find_one({"kind": "tournament"}, {"_id": 0})
    invoice = fake.core_invoices[order["invoice_id"]]
    assert int(invoice["statut"]) == 1 and int(invoice["paye"]) == 1, "gleich freigegeben und bezahlt"
    assert invoice["mode_reglement_id"] == 4 and invoice["fk_account"] == CASH_ACCOUNT
    assert len(invoice["payments"]) == 1 and invoice["payments"][0]["accountid"] == CASH_ACCOUNT
    stored = await flow.db.tournament_registrations.find_one({"id": reg["id"]}, {"_id": 0})
    assert stored["billing_status"] == "paid" and stored["invoice_ref"] == invoice["ref"]

    # Ein zweiter Lauf bucht nichts doppelt.
    await flow.db.billing_orders.update_one({"id": order["id"]}, {"$set": {"status": "pending"}})
    await billing_orders.classify_due()
    assert len(fake.core_invoices[order["invoice_id"]]["payments"]) == 1

    # Zurücknehmen geht nicht mehr - der Beleg liegt in Dolibarr.
    flow.act_as(kassier)
    undo = await flow.client.delete(f"/api/tournaments/{t['id']}/lead/cash/{reg['id']}")
    assert undo.status_code == 409 and "Dolibarr" in undo.json()["detail"]
    cash = (await flow.get(f"/api/tournaments/{t['id']}/lead/cash")).json()
    assert cash["paid"][0]["receipt"] == "booked" and cash["paid"][0]["can_undo"] is False


@pytest.mark.asyncio
async def test_card_goes_to_the_bank_account_and_missing_cash_account_waits(flow, fake):
    await connect(flow, onsite_cash_account_id=None)
    kassier = await person(flow, "kassier", role="club_admin")
    t = await tournament(flow, kassier, "onsite")
    karl, bea = await person(flow, "karl"), await person(flow, "bea")
    card = await register(flow, karl, t["id"])
    cash = await register(flow, bea, t["id"])
    response = await pay(flow, kassier, t["id"], card["id"], method="card", send_receipt=False)
    assert response.status_code == 200, response.text
    response = await pay(flow, kassier, t["id"], cash["id"], method="cash")
    assert response.status_code == 200, response.text
    await billing_orders.classify_due()
    card_order = await flow.db.billing_orders.find_one({"registration_id": card["id"]}, {"_id": 0})
    invoice = fake.core_invoices[card_order["invoice_id"]]
    assert invoice["mode_reglement_id"] == 6 and invoice["payments"][0]["accountid"] == BANK_ACCOUNT
    assert not await flow.db.notifications.find_one({"user_id": karl["id"], "kind": "invoice_ready"}), "ohne Wunsch keine Mail"
    cash_order = await flow.db.billing_orders.find_one({"registration_id": cash["id"]}, {"_id": 0})
    assert cash_order["status"] == "waiting_write_access" and "Kassakonto" in cash_order["note"] and "invoice_id" not in cash_order


@pytest.mark.asyncio
async def test_undo_then_close_the_day(flow):
    kassier = await person(flow, "kassier", role="club_admin")
    t = await tournament(flow, kassier, "onsite")
    regs = [await register(flow, await person(flow, name), t["id"]) for name in ("ada", "bob", "cem")]
    response = await pay(flow, kassier, t["id"], regs[0]["id"])
    assert response.status_code == 200, response.text
    response = await pay(flow, kassier, t["id"], regs[1]["id"], method="card")
    assert response.status_code == 200, response.text

    # Falsch getippt: zurück auf offen - danach geht es mit der richtigen Zahlart.
    flow.act_as(kassier)
    undone = await flow.client.delete(f"/api/tournaments/{t['id']}/lead/cash/{regs[1]['id']}")
    assert undone.status_code == 200, undone.text
    stored = await flow.db.tournament_registrations.find_one({"id": regs[1]["id"]}, {"_id": 0})
    assert stored["billing_status"] == "onsite" and "onsite_payment" not in stored
    response = await pay(flow, kassier, t["id"], regs[1]["id"], method="cash")
    assert response.status_code == 200, response.text
    assert await flow.db.billing_orders.count_documents({"registration_id": regs[1]["id"], "status": {"$ne": "cancelled"}}) == 1

    cash = (await flow.get(f"/api/tournaments/{t['id']}/lead/cash")).json()
    today = tournament_onsite_fees.club_day()
    assert cash["payment_mode"] == "onsite" and cash["today"] == today
    assert [row["name"] for row in cash["open"]] == [regs[2]["display_name"]]
    assert cash["days"] == [{"day": today, "cash_cents": 3000, "card_cents": 0, "count": 2, "total_cents": 3000, "closed": False}]
    assert {row["recorded_by_name"] for row in cash["paid"]} == {"Kassier"}

    closing = await flow.post(f"/api/tournaments/{t['id']}/lead/cash-closing", json={"day": today, "counted_cash_cents": 2950, "note": "5 Cent fehlen"})
    assert closing.status_code == 200, closing.text
    assert closing.json()["difference_cents"] == -50 and closing.json()["cash_cents"] == 3000
    twice = await flow.post(f"/api/tournaments/{t['id']}/lead/cash-closing", json={"day": today})
    assert twice.status_code == 409
    locked = await flow.client.delete(f"/api/tournaments/{t['id']}/lead/cash/{regs[0]['id']}")
    assert locked.status_code == 409 and "abgeschlossen" in locked.json()["detail"]
    late = await pay(flow, kassier, t["id"], regs[2]["id"])
    assert late.status_code == 409 and "abgeschlossen" in late.json()["detail"]
    cash = (await flow.get(f"/api/tournaments/{t['id']}/lead/cash")).json()
    assert cash["days"][0]["closed"] is True and cash["closings"][0]["closed_by_name"] == "Kassier"


@pytest.mark.asyncio
async def test_withdrawal_keeps_money_already_taken(flow):
    kassier = await person(flow, "kassier", role="club_admin")
    t = await tournament(flow, kassier, "onsite")
    paid_user, open_user = await person(flow, "zahlt"), await person(flow, "offen")
    paid = await register(flow, paid_user, t["id"])
    still_open = await register(flow, open_user, t["id"])
    response = await pay(flow, kassier, t["id"], paid["id"])
    assert response.status_code == 200, response.text
    for user, reg in ((paid_user, paid), (open_user, still_open)):
        flow.act_as(user)
        withdrawn = await flow.client.delete(f"/api/tournaments/{t['id']}/registrations/{reg['id']}")
        assert withdrawn.status_code == 200
    order = await flow.db.billing_orders.find_one({"registration_id": paid["id"]}, {"_id": 0})
    assert order["status"] == "pending", "das Geld ist in der Kasse - der Beleg entsteht trotzdem"


@pytest.mark.asyncio
async def test_only_checkin_staff_handles_the_cash(flow):
    kassier = await person(flow, "kassier", role="club_admin")
    t = await tournament(flow, kassier, "onsite")
    player = await person(flow, "spieler")
    reg = await register(flow, player, t["id"])
    denied = await pay(flow, player, t["id"], reg["id"])
    assert denied.status_code == 403
    flow.act_as(player)
    assert (await flow.get(f"/api/tournaments/{t['id']}/lead/cash")).status_code == 403
    closing = await flow.post(f"/api/tournaments/{t['id']}/lead/cash-closing", json={"day": tournament_onsite_fees.club_day()})
    assert closing.status_code == 403


@pytest.mark.asyncio
async def test_cash_closing_only_for_organizer_or_club(flow):
    """Entscheidung zur QA (TAB-477): kassieren und zurücknehmen dürfen alle Check-in-Rollen, den Kassenabschluss nur die
    Turnierleitung des Turniers (organizer) oder die Vereinsverwaltung."""
    from models import new_id

    kassier = await person(flow, "kassier", role="club_admin")
    t = await tournament(flow, kassier, "onsite")
    schiri, orga = await person(flow, "schiri"), await person(flow, "orga")
    for helper, role in ((schiri, "referee"), (orga, "organizer")):
        await flow.db.tournament_staff_assignments.insert_one({"id": new_id(), "tournament_id": t["id"], "user_id": helper["id"],
                                                               "role": role, "scope": "tournament", "is_active": True})
    reg = await register(flow, await person(flow, "gast"), t["id"])
    response = await pay(flow, schiri, t["id"], reg["id"])
    assert response.status_code == 200, response.text
    view = (await flow.get(f"/api/tournaments/{t['id']}/lead/cash")).json()
    assert view["can_close"] is False
    day = tournament_onsite_fees.club_day()
    denied = await flow.post(f"/api/tournaments/{t['id']}/lead/cash-closing", json={"day": day})
    assert denied.status_code == 403 and "Kassenabschluss" in denied.json()["detail"]

    flow.act_as(orga)
    assert (await flow.get(f"/api/tournaments/{t['id']}/lead/cash")).json()["can_close"] is True
    closing = await flow.post(f"/api/tournaments/{t['id']}/lead/cash-closing", json={"day": day})
    assert closing.status_code == 200, closing.text
    assert closing.json()["closed_by"] == orga["id"]


# ---------------------------------------------------------------- Befunde der QA (TAB-477)

async def withdraw(flow, user, tid, rid):
    flow.act_as(user)
    response = await flow.client.delete(f"/api/tournaments/{tid}/registrations/{rid}")
    assert response.status_code == 200, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("job_first", [False, True])
async def test_reregistration_takes_over_the_cash_already_taken(flow, fake, job_first):
    """B1: bezahlt, abgemeldet, wieder angemeldet - die Zahlung gilt weiter, es wird nicht ein zweites Mal kassiert."""
    await connect(flow)
    kassier = await person(flow, "kassier", role="club_admin")
    t = await tournament(flow, kassier, "onsite")
    gast = await person(flow, "gast")
    reg = await register(flow, gast, t["id"])
    response = await pay(flow, kassier, t["id"], reg["id"])
    assert response.status_code == 200, response.text
    if job_first:
        await billing_orders.classify_due()
    await withdraw(flow, gast, t["id"], reg["id"])
    again = await register(flow, gast, t["id"])
    assert again["id"] == reg["id"], "dieselbe Anmeldung kommt zurück"
    stored = await flow.db.tournament_registrations.find_one({"id": again["id"]}, {"_id": 0})
    assert stored["billing_status"] == "paid" and stored["onsite_payment"]["method"] == "cash"
    second = await pay(flow, kassier, t["id"], again["id"])
    assert second.status_code == 409
    await billing_orders.classify_due()
    orders = await flow.db.billing_orders.find({"kind": "tournament", "status": {"$ne": "cancelled"}}, {"_id": 0}).to_list(10)
    assert len(orders) == 1 and orders[0].get("booking_state") != "cancelled"
    assert len(fake.core_invoices) == 1 and len(fake.core_invoices[orders[0]["invoice_id"]]["payments"]) == 1
    flow.act_as(kassier)
    cash = (await flow.get(f"/api/tournaments/{t['id']}/lead/cash")).json()
    assert cash["days"][0]["cash_cents"] == 1500 and cash["open"] == []
    # Lag der Beleg schon vor der Abmeldung da, schließt der Abgleich den Storno-Fall (Rückkehr nach Storno, #2250).
    await billing_orders.sync_due(full=True)
    open_cases = await flow.db.billing_cases.find({"status": "open", "kind": "cancelled_after_invoice"}, {"_id": 0}).to_list(5)
    assert open_cases == [], "zurück und bezahlt - nichts zu erstatten"


@pytest.mark.asyncio
async def test_withdrawal_after_cash_opens_the_refund_case_once_the_receipt_exists(flow, fake):
    """B3: abgemeldet, bevor der Beleg in Dolibarr liegt - der Beleg entsteht, die Finanzverwaltung bekommt den Fall."""
    await connect(flow)
    kassier = await person(flow, "kassier", role="club_admin")
    t = await tournament(flow, kassier, "onsite")
    gast = await person(flow, "gast")
    reg = await register(flow, gast, t["id"])
    response = await pay(flow, kassier, t["id"], reg["id"])
    assert response.status_code == 200, response.text
    await withdraw(flow, gast, t["id"], reg["id"])
    order = await flow.db.billing_orders.find_one({"registration_id": reg["id"]}, {"_id": 0})
    assert order["status"] == "pending" and order["booking_state"] == "cancelled" and order["paid_cents_at_cancel"] == 1500
    await billing_orders.classify_due()
    await billing_orders.sync_due(full=True)
    order = await flow.db.billing_orders.find_one({"registration_id": reg["id"]}, {"_id": 0})
    assert order["status"] == "invoiced" and int(fake.core_invoices[order["invoice_id"]]["paye"]) == 1
    cases = await flow.db.billing_cases.find({"order_id": order["id"], "status": "open"}, {"_id": 0}).to_list(5)
    assert [case["kind"] for case in cases] == ["cancelled_after_invoice"]
    assert not await flow.db.notifications.find_one({"user_id": gast["id"], "kind": "invoice_ready"}), "keine „Rechnung ist da“ nach Abmeldung"


@pytest.mark.asyncio
async def test_undo_waits_while_the_job_books(flow, fake, monkeypatch):
    """B2: solange der Rechnungs-Job am Auftrag bucht, lässt er sich nicht zurücknehmen - und ein zurückgenommener wird nie gebucht."""
    await connect(flow)
    kassier = await person(flow, "kassier", role="club_admin")
    t = await tournament(flow, kassier, "onsite")
    regs = [await register(flow, await person(flow, name), t["id"]) for name in ("ada", "bob")]
    for reg in regs:
        response = await pay(flow, kassier, t["id"], reg["id"])
        assert response.status_code == 200, response.text
    original = dolibarr_client.DolibarrClient.create_invoice
    seen = []

    async def undo_meanwhile(self, payload):
        flow.act_as(kassier)
        seen.append((await flow.client.delete(f"/api/tournaments/{t['id']}/lead/cash/{regs[0]['id']}")).status_code)
        return await original(self, payload)

    monkeypatch.setattr(dolibarr_client.DolibarrClient, "create_invoice", undo_meanwhile)
    # Nur der erste Auftrag läuft durch den Job; den zweiten nimmt die Leitung vorher zurück.
    flow.act_as(kassier)
    undone = await flow.client.delete(f"/api/tournaments/{t['id']}/lead/cash/{regs[1]['id']}")
    assert undone.status_code == 200, undone.text
    await billing_orders.classify_due()
    assert seen == [409], "während des Buchens: zurücknehmen geht nicht"
    first = await flow.db.billing_orders.find_one({"registration_id": regs[0]["id"]}, {"_id": 0})
    assert first["status"] == "invoiced" and "onsite_claim_at" not in first
    stored = await flow.db.tournament_registrations.find_one({"id": regs[0]["id"]}, {"_id": 0})
    assert stored["billing_status"] == "paid" and stored["onsite_payment"]["method"] == "cash"
    second = await flow.db.billing_orders.find_one({"registration_id": regs[1]["id"]}, {"_id": 0})
    assert second["status"] == "cancelled" and "invoice_id" not in second
    assert len(fake.core_invoices) == 1


# ---------------------------------------------------------------- Auftrag hängt fest (TAB-490): gescheitert oder angehalten

# Ein kassierter Auftrag zählt in jedem Zustand außer „storniert“ - auch wenn der Job aufgegeben hat (5 Fehlversuche ohne
# Dolibarr) oder der Auftrag angehalten ist. Der Zustand wird hier direkt gesetzt, wie ihn der Job hinterlässt.
STUCK = ("failed", "held")


async def paid_and_stuck(flow, status):
    kassier = await person(flow, "kassier", role="club_admin")
    t = await tournament(flow, kassier, "onsite")
    gast = await person(flow, "gast")
    reg = await register(flow, gast, t["id"])
    response = await pay(flow, kassier, t["id"], reg["id"])
    assert response.status_code == 200, response.text
    await flow.db.billing_orders.update_one({"registration_id": reg["id"]}, {"$set": {"status": status, "attempts": 5, "note": "Dolibarr: weg"}})
    return kassier, t, gast, reg


async def resume(flow, order_id):
    """„Erneut versuchen“ bzw. Freigabe - der Auftrag läuft wieder durch den Job."""
    await flow.db.billing_orders.update_one({"id": order_id}, {"$set": {"status": "pending", "attempts": 0, "note": ""}})
    await billing_orders.classify_due()
    return await flow.db.billing_orders.find_one({"id": order_id}, {"_id": 0})


@pytest.mark.asyncio
@pytest.mark.parametrize("status", STUCK)
async def test_reregistration_takes_over_the_cash_while_the_order_is_stuck(flow, fake, status):
    await connect(flow)
    kassier, t, gast, reg = await paid_and_stuck(flow, status)
    await withdraw(flow, gast, t["id"], reg["id"])
    order = await flow.db.billing_orders.find_one({"registration_id": reg["id"]}, {"_id": 0})
    assert order["status"] == status and order["booking_state"] == "cancelled"
    again = await register(flow, gast, t["id"])
    assert again["id"] == reg["id"], "dieselbe Anmeldung kommt zurück"
    stored = await flow.db.tournament_registrations.find_one({"id": again["id"]}, {"_id": 0})
    assert stored["billing_status"] == "paid" and stored["onsite_payment"]["method"] == "cash"
    second = await pay(flow, kassier, t["id"], again["id"])
    assert second.status_code == 409, "nicht ein zweites Mal kassieren"
    order = await resume(flow, order["id"])
    assert order["status"] == "invoiced" and order.get("booking_state") != "cancelled"
    assert await flow.db.billing_orders.count_documents({"kind": "tournament", "status": {"$ne": "cancelled"}}) == 1
    assert len(fake.core_invoices) == 1
    assert not await flow.db.billing_cases.find_one({"status": "open", "kind": "cancelled_after_invoice"}), "zurück und bezahlt"


@pytest.mark.asyncio
@pytest.mark.parametrize("status", STUCK)
async def test_withdrawal_while_the_order_is_stuck_still_opens_the_refund_case(flow, fake, status):
    await connect(flow)
    _, t, gast, reg = await paid_and_stuck(flow, status)
    await withdraw(flow, gast, t["id"], reg["id"])
    order = await flow.db.billing_orders.find_one({"registration_id": reg["id"]}, {"_id": 0})
    assert order["status"] == status and order["booking_state"] == "cancelled" and order["paid_cents_at_cancel"] == 1500
    order = await resume(flow, order["id"])
    assert order["status"] == "invoiced"
    cases = await flow.db.billing_cases.find({"order_id": order["id"], "status": "open"}, {"_id": 0}).to_list(5)
    assert [case["kind"] for case in cases] == ["cancelled_after_invoice"]


@pytest.mark.asyncio
@pytest.mark.parametrize("status", STUCK)
async def test_undo_works_while_the_order_is_stuck_without_receipt(flow, status):
    kassier, t, _, reg = await paid_and_stuck(flow, status)
    flow.act_as(kassier)
    cash = (await flow.get(f"/api/tournaments/{t['id']}/lead/cash")).json()
    assert [row["can_undo"] for row in cash["paid"]] == [True]
    undone = await flow.client.delete(f"/api/tournaments/{t['id']}/lead/cash/{reg['id']}")
    assert undone.status_code == 200, undone.text
    order = await flow.db.billing_orders.find_one({"registration_id": reg["id"]}, {"_id": 0})
    assert order["status"] == "cancelled"
    stored = await flow.db.tournament_registrations.find_one({"id": reg["id"]}, {"_id": 0})
    assert stored["billing_status"] == "onsite" and "onsite_payment" not in stored


async def staff_add(flow, lead, tid, **body):
    flow.act_as(lead)
    return await flow.post(f"/api/tournaments/{tid}/registrations", json=body)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["onsite", "choice"])
async def test_staff_added_latecomer_pays_at_the_cash_desk(flow, mode):
    """#2903: Nachzügler, die die Turnierleitung einträgt, führen das Startgeld offen vor Ort - in der Kasse und kassierbar."""
    kassier = await person(flow, "kassier", role="club_admin")
    t = await tournament(flow, kassier, mode)
    nina = await person(flow, "nina")
    added = await staff_add(flow, kassier, t["id"], user_id=nina["id"], status="checked_in", collect_fee_onsite=True)
    assert added.status_code == 200, added.text
    reg = added.json()["registration"]
    stored = await flow.db.tournament_registrations.find_one({"id": reg["id"]}, {"_id": 0})
    assert stored["billing_status"] == "onsite" and stored["price_snapshot"]["total_cents"] == 1500
    assert stored["price_snapshot"]["recipient"]["user_id"] == nina["id"]
    assert await flow.db.billing_orders.count_documents({}) == 0, "vor Ort: keine Rechnung beim Eintragen"
    cash = (await flow.get(f"/api/tournaments/{t['id']}/lead/cash")).json()
    assert [row["registration_id"] for row in cash["open"]] == [reg["id"]]
    paid = await pay(flow, kassier, t["id"], reg["id"])
    assert paid.status_code == 200, paid.text


@pytest.mark.asyncio
async def test_staff_added_without_fee_stays_free_and_guests_cannot_collect(flow):
    kassier = await person(flow, "kassier", role="club_admin")
    t = await tournament(flow, kassier, "onsite")
    olaf = await person(flow, "olaf")
    added = await staff_add(flow, kassier, t["id"], user_id=olaf["id"], status="checked_in")
    assert added.status_code == 200, added.text
    stored = await flow.db.tournament_registrations.find_one({"id": added.json()["registration"]["id"]}, {"_id": 0})
    assert not stored.get("price_snapshot") and not stored.get("billing_status"), "ohne Wahl: wie bisher ohne Startgeld"

    guest = await staff_add(flow, kassier, t["id"], display_name="Gast Eins", status="checked_in", collect_fee_onsite=True)
    assert guest.status_code == 400 and "Konto" in guest.json()["detail"]

    invoice = await tournament(flow, kassier, "invoice")
    refused = await staff_add(flow, kassier, invoice["id"], user_id=olaf["id"], status="checked_in", collect_fee_onsite=True)
    assert refused.status_code == 400 and "vor Ort" in refused.json()["detail"]
    assert not await flow.db.tournament_registrations.find_one({"tournament_id": invoice["id"]})
