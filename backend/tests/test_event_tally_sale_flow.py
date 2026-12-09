"""Barverkauf der Getränke-Strichliste in Dolibarr (#2633, Stufe 2, Teil 1).

Entscheidungen (07./08.12.2026): ein Barverkauf je Event, ohne Namen, mit Lagerabbuchung (die bucht schon jeder Strich -
der Beleg darf nicht ein zweites Mal abbuchen). Dolibarr ist der Fake, nie echt.
"""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_event_tally_flow import (  # noqa: E402,F401
    clock, fake, flow, key_of, own_mark, person,
)
from test_event_tally_stock_flow import ready  # noqa: E402


async def sale_setup(flow, fake, **kwargs):
    """Paula zwei Bier, Max ein Bier; Liste abgeschlossen; ein Kassier."""
    leitung, event, people, bier, _term = await ready(flow, fake, **kwargs)
    for name, taps in (("paula", 2), ("max", 1)):
        for _ in range(taps):
            assert (await own_mark(flow, people[name], event, bier)).status_code == 200
    kassier = await person(flow, "kassier", areas=["finance"])
    fake.bank_accounts.append({"id": "3", "ref": "KASSA", "label": "Kassa", "type": "2", "clos": "0"})
    return leitung, event, people, kassier


async def pay(flow, kassier, event, user, cents):
    flow.act_as(kassier)
    response = await flow.put(f"/api/admin/events/{event['id']}/tally/guests/{key_of(user)}/paid",
                              json={"paid": True, "amount_cents": cents})
    assert response.status_code == 200, response.text


async def close(flow, leitung, event):
    flow.act_as(leitung)
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/close")).status_code == 200


async def sale(flow, kassier, event):
    flow.act_as(kassier)
    return await flow.get(f"/api/admin/events/{event['id']}/tally/sale")


async def book(flow, kassier, event, amount_cents, account_id=3):
    flow.act_as(kassier)
    return await flow.post(f"/api/admin/events/{event['id']}/tally/sale",
                           json={"account_id": account_id, "amount_cents": amount_cents})


@pytest.mark.asyncio
async def test_one_paid_cash_sale_without_names_and_without_second_stock_booking(flow, fake):
    leitung, event, people, kassier = await sale_setup(flow, fake)
    await pay(flow, kassier, event, people["paula"], 700)
    before = (await sale(flow, kassier, event)).json()
    assert before["can_book"] is False and "abschließen" in before["reason_text"]
    await close(flow, leitung, event)
    shown = (await sale(flow, kassier, event)).json()
    assert shown["can_book"] is True, shown
    assert (shown["amount_cents"], shown["open_cents"]) == (700, 350)
    assert [(line["name"], line["qty"], line["price_cents"]) for line in shown["lines"]] == [("Bier 0,5", 2, 350)]

    response = await book(flow, kassier, event, 700)
    assert response.status_code == 200, response.text
    booked = response.json()["sale"]
    assert booked["state"] == "booked" and booked["invoice_ref"].startswith("FA") and booked["total_cents"] == 700
    [invoice] = fake.core_invoices.values()
    assert invoice["statut"] == 1 and invoice["paye"] == 1 and invoice["ref_ext"] == f"tls-strichliste-{event['id']}"
    [line] = invoice["lines"]
    # Kein Produkt an der Zeile: das Lager hat schon jeder Strich gebucht.
    assert "fk_product" not in line and (line["qty"], line["subprice"]) == (2, 3.5)
    [customer] = fake.thirdparties.values()
    assert customer["name"] == "Barverkauf Getränke"
    sent = str(invoice)
    assert "paula" not in sent and "max" not in sent
    assert [payment["accountid"] for payment in invoice["payments"]] == [3]


@pytest.mark.asyncio
async def test_a_second_booking_is_refused_and_later_payments_show_as_difference(flow, fake):
    leitung, event, people, kassier = await sale_setup(flow, fake)
    await pay(flow, kassier, event, people["paula"], 700)
    await close(flow, leitung, event)
    assert (await book(flow, kassier, event, 700)).status_code == 200
    await pay(flow, kassier, event, people["max"], 350)
    again = await book(flow, kassier, event, 1050)
    assert again.status_code == 409 and "Schon gebucht" in again.json()["detail"]
    assert (await sale(flow, kassier, event)).json()["sale"]["difference_cents"] == 350
    assert len(fake.core_invoices) == 1


@pytest.mark.asyncio
async def test_a_failed_payment_is_finished_by_the_next_try_without_a_second_invoice(flow, fake):
    leitung, event, people, kassier = await sale_setup(flow, fake)
    await pay(flow, kassier, event, people["paula"], 700)
    await close(flow, leitung, event)
    fake.payment_forbidden = True
    failed = await book(flow, kassier, event, 700)
    assert failed.status_code == 502, failed.text
    state = (await sale(flow, kassier, event)).json()
    assert state["sale"]["state"] == "booking" and state["sale"]["error"] and state["can_book"] is True
    fake.payment_forbidden = False
    assert (await book(flow, kassier, event, 700)).status_code == 200
    [invoice] = fake.core_invoices.values()
    assert len(invoice["payments"]) == 1


@pytest.mark.asyncio
async def test_partial_payments_are_one_line_and_a_changed_amount_books_nothing(flow, fake):
    leitung, event, people, kassier = await sale_setup(flow, fake)
    await pay(flow, kassier, event, people["paula"], 500)
    await pay(flow, kassier, event, people["max"], 350)
    await close(flow, leitung, event)
    stale = await book(flow, kassier, event, 700)
    assert stale.status_code == 409 and not fake.core_invoices
    assert (await book(flow, kassier, event, 850)).status_code == 200
    [invoice] = fake.core_invoices.values()
    assert [(line["desc"], line["qty"], line["subprice"]) for line in invoice["lines"]] == [
        ("Bier 0,5", 1, 3.5), ("Teilzahlungen Getränke", 1, 5.0)]


@pytest.mark.asyncio
async def test_only_finance_books_and_unknown_accounts_are_refused(flow, fake):
    leitung, event, people, kassier = await sale_setup(flow, fake)
    await pay(flow, kassier, event, people["paula"], 700)
    await close(flow, leitung, event)
    assert (await sale(flow, leitung, event)).status_code == 403
    assert (await book(flow, leitung, event, 700)).status_code == 403
    assert (await book(flow, people["paula"], event, 700)).status_code == 403
    assert (await book(flow, kassier, event, 700, account_id=99)).status_code == 400
    # Das Girokonto ist keine Kasse.
    assert (await book(flow, kassier, event, 700, account_id=1)).status_code == 400
    assert [row["id"] for row in (await sale(flow, kassier, event)).json()["accounts"]] == [3]
    assert not fake.core_invoices


@pytest.mark.asyncio
async def test_booking_is_refused_while_the_list_is_open(flow, fake):
    _leitung, event, people, kassier = await sale_setup(flow, fake)
    await pay(flow, kassier, event, people["paula"], 700)
    response = await book(flow, kassier, event, 700)
    assert response.status_code == 409 and "abschließen" in response.json()["detail"]
    assert not fake.core_invoices


@pytest.mark.asyncio
async def test_a_retry_books_exactly_the_amount_of_the_existing_invoice_and_says_so(flow, fake):
    leitung, event, people, kassier = await sale_setup(flow, fake)
    await pay(flow, kassier, event, people["paula"], 700)
    await close(flow, leitung, event)
    fake.payment_forbidden = True
    assert (await book(flow, kassier, event, 700)).status_code == 502
    fake.payment_forbidden = False
    await pay(flow, kassier, event, people["max"], 350)
    shown = (await sale(flow, kassier, event)).json()
    assert (shown["amount_cents"], shown["later_cents"], shown["pending_ref"] != "") == (700, 350, True), shown
    refused = await book(flow, kassier, event, 1050)
    assert refused.status_code == 409
    [invoice] = fake.core_invoices.values()
    assert not invoice["payments"]
    done = await book(flow, kassier, event, 700)
    assert done.status_code == 200, done.text
    assert done.json()["sale"]["amount_cents"] == 700 and done.json()["sale"]["difference_cents"] == 350


@pytest.mark.asyncio
async def test_a_partial_payment_made_in_dolibarr_is_not_reported_as_booked(flow, fake):
    leitung, event, people, kassier = await sale_setup(flow, fake)
    await pay(flow, kassier, event, people["paula"], 700)
    await close(flow, leitung, event)
    fake.payment_forbidden = True
    assert (await book(flow, kassier, event, 700)).status_code == 502
    fake.payment_forbidden = False
    [invoice] = fake.core_invoices.values()
    invoice["payments"] = [{"amount": "2.00", "type": "LIQ"}]
    response = await book(flow, kassier, event, 700)
    assert response.status_code == 409 and "Teilzahlung" in response.json()["detail"]
    assert (await sale(flow, kassier, event)).json()["sale"]["state"] == "booking"


@pytest.mark.asyncio
async def test_only_the_drinks_of_partial_payers_decide_the_tax_rate(flow, fake):
    fake.products[31]["tva_tx"] = "20"
    leitung, event, people, kassier = await sale_setup(flow, fake)
    flow.act_as(leitung)
    # Ein nie getippter eigener Eintrag (ohne Steuer) darf die Teilzahlung nicht blockieren.
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"name": "Punsch", "price": "3"})).status_code == 200
    await pay(flow, kassier, event, people["paula"], 500)
    await close(flow, leitung, event)
    response = await book(flow, kassier, event, 500)
    assert response.status_code == 200, response.text
    [invoice] = fake.core_invoices.values()
    assert [(line["desc"], line["tva_tx"]) for line in invoice["lines"]] == [("Teilzahlungen Getränke", 20.0)]
