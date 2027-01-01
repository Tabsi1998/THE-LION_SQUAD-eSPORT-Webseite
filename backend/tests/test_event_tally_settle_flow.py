"""Strichliste abrechnen (#3328): Rechnung ab der Grenze, Übertrag aufs Getränkekonto, nie etwas doppelt.

Entscheidung vom 01.01.2027. Dolibarr ist der Fake, nie echt.
"""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_event_tally_flow import (  # noqa: E402,F401
    BEGIN, clock, connect, fake, flow, handle_of, key_of, own_mark, person, terminal,
)
from services import billing_orders, billing_repair, event_tally_settle  # noqa: E402

TERMS = {"invoice_payment_term_id": 2, "invoice_payment_mode_id": 2, "invoice_bank_account_id": 1, "tax_confirmed_at": "2026-12-01T00:00:00+00:00"}


@pytest.fixture(autouse=True)
def same_clock(monkeypatch, clock):  # noqa: F811
    """Liste und Abrechnung lesen dieselbe Uhr, sie geht bei jedem Blick ein wenig weiter."""
    from datetime import timedelta
    from services import event_tally

    ticks = {"n": 0}

    def tick():
        ticks["n"] += 1
        return clock() + timedelta(milliseconds=ticks["n"])

    monkeypatch.setattr(event_tally, "now_utc", tick)
    monkeypatch.setattr(event_tally_settle, "now_utc", tick)


async def new_list(flow, leitung, name, guests):
    """Ein Event mit Strichliste und Bier aus Dolibarr (3,50 €), alle angemeldet."""
    flow.act_as(leitung)
    response = await flow.post("/api/events", json={"name": name, "status": "registration_open", "visibility": "public", "has_registration": True,
                                                    "max_participants": 20, "location": "Vereinsheim", "start_date": BEGIN.isoformat()})
    assert response.status_code == 200, response.text
    event = response.json()
    for user in guests:
        flow.act_as(user)
        assert (await flow.post(f"/api/events/{event['id']}/registrations", json={"companion_count": 0})).status_code == 200
    flow.act_as(leitung)
    assert (await flow.put(f"/api/admin/events/{event['id']}/tally", json={"enabled": True})).status_code == 200
    drinks = (await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 31})).json()["drinks"]
    return event, drinks[0]


async def world(flow, **settings):
    await connect(flow)
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {**TERMS, **settings}})
    leitung = await person(flow, "leitung", role="tournament_admin")
    kassier = await person(flow, "kassier", areas=["finance"])
    paula, maxi = await person(flow, "paula"), await person(flow, "max")
    event, bier = await new_list(flow, leitung, "Silvester", [paula, maxi])
    return leitung, kassier, paula, maxi, event, bier


async def drink(flow, user, event, bier, times=1):
    for _ in range(times):
        assert (await own_mark(flow, user, event, bier)).status_code == 200


async def cash(flow, kassier, event, user, cents, direction="in"):
    flow.act_as(kassier)
    return await flow.post(f"/api/admin/events/{event['id']}/tally/guests/{key_of(user)}/payments", json={"direction": direction, "cents": cents})


async def close(flow, leitung, event):
    flow.act_as(leitung)
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/close")).status_code == 200


async def look(flow, kassier, event):
    flow.act_as(kassier)
    return (await flow.get(f"/api/admin/events/{event['id']}/tally/settlement")).json()


async def settle(flow, kassier, event, token=None):
    token = token or (await look(flow, kassier, event))["token"]
    return await flow.post(f"/api/admin/events/{event['id']}/tally/settlement", json={"token": token})


async def sale_amount(flow, kassier, event):
    flow.act_as(kassier)
    return (await flow.get(f"/api/admin/events/{event['id']}/tally/sale")).json()


async def row_of(flow, kassier, event, user):
    flow.act_as(kassier)
    rows = (await flow.get(f"/api/admin/events/{event['id']}/tally")).json()["guests"]
    return next(row for row in rows if row["key"] == key_of(user))


async def own(flow, user, event):
    flow.act_as(user)
    return (await flow.get(f"/api/events/{event['id']}/tally")).json()["guests"][0]


async def accounts(flow, kassier):
    flow.act_as(kassier)
    return (await flow.get("/api/admin/tallies/accounts")).json()


@pytest.mark.asyncio
async def test_open_drinks_become_one_released_invoice_and_never_the_cash_sale(flow, fake):
    leitung, kassier, paula, maxi, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 3)                                       # 10,50 €
    assert (await cash(flow, kassier, event, paula, 400)).status_code == 200       # ein Bier ganz, vom zweiten 0,50 €
    await drink(flow, maxi, event, bier, 1)
    assert (await cash(flow, kassier, event, maxi, 350)).status_code == 200
    early = await look(flow, kassier, event)
    assert early["can_settle"] is False and "abschließen" in early["reason_text"]
    await close(flow, leitung, event)
    plan = await look(flow, kassier, event)
    [row] = plan["rows"]
    assert (row["name"], row["action"], row["cents"]) == ("paula", "invoice", 650) and plan["invoice_hint"] == ""
    assert sorted((line["label"], line["quantity"], line["total_cents"]) for line in row["lines"]) == [("Bier 0,5", 1, 350), ("Bier 0,5 (Rest)", 1, 300)]
    assert (await sale_amount(flow, kassier, event))["amount_cents"] == 750

    done = await settle(flow, kassier, event)
    assert done.status_code == 200, done.text
    assert done.json()["done"] == {"invoices": 1, "debts": 0, "credits": 0} and done.json()["rows"] == []
    await billing_orders.classify_due()
    await billing_orders.classify_due()
    [invoice] = fake.core_invoices.values()
    assert invoice["statut"] == 1, "gleich freigegeben - die Kasse hat sie gesehen"
    assert sum(line["qty"] * line["subprice"] for line in invoice["lines"]) == 6.5
    assert all("fk_product" not in line and line["product_type"] == 0 for line in invoice["lines"]), "das Lager hat schon jeder Strich gebucht"
    assert invoice["note_public"] == "Getränke Silvester"
    # Der Barverkauf bleibt, was bar bezahlt wurde.
    sale = await sale_amount(flow, kassier, event)
    assert (sale["amount_cents"], sale["open_cents"]) == (750, 0)
    shown = await row_of(flow, kassier, event, paula)
    assert shown["invoice"]["ref"] == invoice["ref"] and shown["invoice"]["paid"] is False
    assert (shown["balance_cents"], shown["invoiced_cents"], shown["cash_cents"]) == (0, 650, 400)
    # Die Person bekam „Deine Rechnung ist da“.
    notice = await flow.db.notifications.find_one({"user_id": paula["id"], "kind": "invoice_ready"}, {"_id": 0})
    assert notice and "Getränke Silvester: 6,50 €" in notice["body"]


@pytest.mark.asyncio
async def test_settling_twice_or_with_an_old_view_changes_nothing(flow, fake):
    leitung, kassier, paula, _max, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 2)
    await close(flow, leitung, event)
    token = (await look(flow, kassier, event))["token"]
    assert (await cash(flow, kassier, event, paula, 100)).status_code == 200
    stale = await settle(flow, kassier, event, token)
    assert stale.status_code == 409 and not await flow.db.billing_orders.count_documents({})
    assert (await settle(flow, kassier, event)).status_code == 200
    again = await settle(flow, kassier, event)
    assert again.status_code == 200 and again.json()["done"]["invoices"] == 0
    assert await flow.db.billing_orders.count_documents({}) == 1


@pytest.mark.asyncio
async def test_an_abort_before_the_orders_is_finished_by_the_job_exactly_once(flow, fake, monkeypatch):
    leitung, kassier, paula, _max, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 2)
    await close(flow, leitung, event)
    token = (await look(flow, kassier, event))["token"]
    real = event_tally_settle.finish

    async def dies(*_args):
        raise RuntimeError("Prozess weg")

    monkeypatch.setattr(event_tally_settle, "finish", dies)
    with pytest.raises(RuntimeError):
        await event_tally_settle.settle(flow.db, event, kassier, token)
    monkeypatch.setattr(event_tally_settle, "finish", real)
    assert not await flow.db.billing_orders.count_documents({})
    assert (await billing_repair.repair_missing_orders(flow.db))["repaired"] == 1
    assert (await billing_repair.repair_missing_orders(flow.db))["repaired"] == 0
    [order] = await flow.db.billing_orders.find({}, {"_id": 0}).to_list(5)
    assert (order["kind"], order["total_cents"], order["user_id"]) == ("tally", 700, paula["id"])


@pytest.mark.asyncio
async def test_credit_moves_to_the_next_list_and_is_sold_only_when_drunk(flow, fake):
    leitung, kassier, paula, _max, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 1)
    assert (await cash(flow, kassier, event, paula, 1000)).status_code == 200
    await close(flow, leitung, event)
    assert [(row["action"], row["cents"]) for row in (await look(flow, kassier, event))["rows"]] == [("carry_credit", 650)]
    assert (await settle(flow, kassier, event)).status_code == 200
    assert (await accounts(flow, kassier))["credit_cents"] == 650
    sale = await sale_amount(flow, kassier, event)
    assert sale["amount_cents"] == 350 and any("6,50 € Guthaben" in hint for hint in sale["hints"])

    nextup, bier2 = await new_list(flow, leitung, "Lan", [paula])
    before = await own(flow, paula, nextup)
    assert (before["overpaid_cents"], before["carry_cents"]) == (650, 650), "steht schon vor dem ersten Strich da"
    await drink(flow, paula, nextup, bier2, 1)
    after = await own(flow, paula, nextup)
    assert (after["overpaid_cents"], after["carry_cents"], after["account_cents"]) == (300, 650, 0)
    assert [entry["via_label"] for entry in after["payments"]] == ["vom letzten Mal"]
    assert (await accounts(flow, kassier))["rows"] == [], "nur auf einer Liste, nie zweimal"
    third, bier3 = await new_list(flow, leitung, "Grillen", [paula])
    await drink(flow, paula, third, bier3, 1)
    assert (await own(flow, paula, third))["balance_cents"] == 350
    await close(flow, leitung, nextup)
    assert (await sale_amount(flow, kassier, nextup))["amount_cents"] == 350
    row = await row_of(flow, kassier, nextup, paula)
    assert (row["cash_cents"], row["covered_cents"]) == (0, 350), "das Geld lag schon vom letzten Mal in der Kassa"
    # Der Rest geht wieder aufs Konto und ist zwischen den Events auszahlbar - der Barverkauf ändert sich dadurch nicht.
    assert (await settle(flow, kassier, nextup)).status_code == 200
    await close(flow, leitung, third)
    assert (await cash(flow, kassier, nextup, paula, 400, "out")).status_code == 409
    assert (await cash(flow, kassier, nextup, paula, 200, "out")).status_code == 200
    assert (await accounts(flow, kassier))["credit_cents"] == 100
    assert (await sale_amount(flow, kassier, nextup))["amount_cents"] == 350


@pytest.mark.asyncio
async def test_small_debts_add_up_until_they_are_worth_an_invoice(flow, fake):
    leitung, kassier, paula, maxi, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 1)
    await drink(flow, maxi, event, bier, 1)
    await close(flow, leitung, event)
    assert {row["action"] for row in (await look(flow, kassier, event))["rows"]} == {"carry_debt"}
    assert (await settle(flow, kassier, event)).status_code == 200
    assert (await accounts(flow, kassier))["open_cents"] == 700
    assert not await flow.db.billing_orders.count_documents({})
    assert (await sale_amount(flow, kassier, event))["amount_cents"] == 0

    nextup, bier2 = await new_list(flow, leitung, "Lan", [paula, maxi])
    assert (await own(flow, paula, nextup))["balance_cents"] == 350
    # Max zahlt nur das Alte, ohne neuen Strich: das ist jetzt Umsatz dieser Liste.
    term = await terminal(flow, leitung, nextup)
    handle = await handle_of(flow, nextup, maxi)
    flow.act_as(None)
    seen = (await flow.get(f"/api/events/{nextup['id']}/tally/terminal/guests/{handle}/cash", params={"key": term["token"]})).json()
    assert seen["balance_cents"] == 350
    paid = await flow.post(f"/api/events/{nextup['id']}/tally/terminal/payments", params={"key": term["token"]}, json={"guest_key": handle, "cents": 350})
    assert paid.status_code == 200 and (paid.json()["balance_cents"], paid.json()["overpaid_cents"]) == (0, 0)
    await drink(flow, paula, nextup, bier2, 1)
    await close(flow, leitung, nextup)
    sale = await sale_amount(flow, kassier, nextup)
    assert [(line["name"], line["price_cents"]) for line in sale["lines"]] == [("Getränke vom letzten Mal", 350)]
    [row] = (await look(flow, kassier, nextup))["rows"]
    assert (row["name"], row["action"], row["cents"]) == ("paula", "invoice", 700)
    assert [(line["label"], line["total_cents"]) for line in row["lines"]] == [("Getränke vom letzten Mal", 350), ("Bier 0,5", 350)]
    assert (await settle(flow, kassier, nextup)).status_code == 200
    assert (await accounts(flow, kassier))["rows"] == []


@pytest.mark.asyncio
async def test_guests_without_account_stay_for_the_till(flow, fake):
    leitung, kassier, _paula, _max, event, bier = await world(flow)
    flow.act_as(leitung)
    door = (await flow.post(f"/api/admin/events/{event['id']}/tally/guests", json={"name": "Tante Erna"})).json()["guest_key"]
    for _ in range(3):
        assert (await flow.post(f"/api/admin/events/{event['id']}/tally/guests/{door}/marks", json={"drink_id": bier["id"]})).status_code == 200
    await close(flow, leitung, event)
    plan = await look(flow, kassier, event)
    assert [(row["name"], row["action"], row["cents"]) for row in plan["rows"]] == [("Tante Erna", "onsite", 1050)]
    assert plan["can_settle"] is False


@pytest.mark.asyncio
async def test_an_invoice_is_taken_back_only_before_dolibarr_has_it(flow, fake):
    leitung, kassier, paula, _max, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 2)
    await close(flow, leitung, event)
    assert (await settle(flow, kassier, event)).status_code == 200
    base = f"/api/admin/events/{event['id']}/tally/guests/{key_of(paula)}"
    detail = (await flow.get(f"{base}/marks")).json()
    [entry] = detail["payments"]
    assert (entry["kind"], entry["kind_label"]) == ("invoice", "auf Rechnung")
    # Solange die Rechnung gilt: kein zweites Mal kassieren und kein Strich weg.
    twice = await cash(flow, kassier, event, paula, 700)
    assert twice.status_code == 409 and "schon eine Rechnung" in twice.json()["detail"]
    flow.act_as(leitung)
    gone = await flow.post(f"/api/admin/events/{event['id']}/tally/marks/{detail['marks'][0]['id']}/revoke", json={"reason": "vertippt"})
    assert gone.status_code == 409 and "Rechnung" in gone.json()["detail"]
    flow.act_as(kassier)
    back = await flow.post(f"{base}/payments/{entry['id']}/revoke", json={"reason": "zahlt doch bar"})
    assert back.status_code == 200 and back.json()["balance_cents"] == 700
    await billing_orders.classify_due()
    assert not fake.core_invoices, "der zurückgenommene Auftrag wird nie gebucht"
    assert (await billing_repair.repair_missing_orders(flow.db))["repaired"] == 0

    assert (await settle(flow, kassier, event)).status_code == 200
    await billing_orders.classify_due()
    [entry] = [row for row in (await flow.get(f"{base}/marks")).json()["payments"] if not row["revoked_at"]]
    late = await flow.post(f"{base}/payments/{entry['id']}/revoke", json={"reason": ""})
    assert late.status_code == 409 and "gutschreiben" in late.json()["detail"]


@pytest.mark.asyncio
async def test_a_moved_credit_can_be_called_back_only_while_nobody_used_it(flow, fake):
    leitung, kassier, paula, _max, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 1)
    assert (await cash(flow, kassier, event, paula, 1000)).status_code == 200
    await close(flow, leitung, event)
    assert (await settle(flow, kassier, event)).status_code == 200
    base = f"/api/admin/events/{event['id']}/tally/guests/{key_of(paula)}"
    entries = (await flow.get(f"{base}/marks")).json()["payments"]
    moved, paid = entries[0], entries[1]
    refused = await flow.post(f"{base}/payments/{paid['id']}/revoke", json={"reason": ""})
    assert refused.status_code == 409 and "nächste Liste" in refused.json()["detail"]
    back = await flow.post(f"{base}/payments/{moved['id']}/revoke", json={"reason": ""})
    assert back.status_code == 200 and back.json()["overpaid_cents"] == 650
    assert (await accounts(flow, kassier))["rows"] == []
    assert (await settle(flow, kassier, event)).status_code == 200
    nextup, bier2 = await new_list(flow, leitung, "Lan", [paula])
    await drink(flow, paula, nextup, bier2, 1)
    flow.act_as(kassier)
    moved = next(row for row in (await flow.get(f"{base}/marks")).json()["payments"] if not row["revoked_at"])
    used = await flow.post(f"{base}/payments/{moved['id']}/revoke", json={"reason": ""})
    assert used.status_code == 409 and "anderen Liste" in used.json()["detail"]


@pytest.mark.asyncio
async def test_reopening_brings_the_rest_back_and_settles_again_correctly(flow, fake):
    leitung, kassier, paula, _max, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 1)
    assert (await cash(flow, kassier, event, paula, 1000)).status_code == 200
    await close(flow, leitung, event)
    assert (await settle(flow, kassier, event)).status_code == 200
    flow.act_as(leitung)
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/reopen")).status_code == 200
    await drink(flow, paula, event, bier, 1)
    assert (await own(flow, paula, event))["overpaid_cents"] == 300
    await close(flow, leitung, event)
    assert (await sale_amount(flow, kassier, event))["amount_cents"] == 700
    assert (await settle(flow, kassier, event)).status_code == 200
    assert (await accounts(flow, kassier))["credit_cents"] == 300
    assert (await sale_amount(flow, kassier, event))["amount_cents"] == 700


@pytest.mark.asyncio
async def test_only_finance_settles_and_sets_the_limit(flow, fake):
    leitung, kassier, paula, _max, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 2)
    await close(flow, leitung, event)
    for user in (leitung, paula):
        flow.act_as(user)
        assert (await flow.get(f"/api/admin/events/{event['id']}/tally/settlement")).status_code == 403
        assert (await flow.post(f"/api/admin/events/{event['id']}/tally/settlement", json={"token": "x" * 32})).status_code == 403
        assert (await flow.get("/api/admin/tallies/accounts")).status_code == 403
        assert (await flow.put("/api/admin/tallies/accounts", json={"invoice_from_cents": 900})).status_code == 403
    flow.act_as(kassier)
    assert (await flow.put("/api/admin/tallies/accounts", json={"invoice_from_cents": 0})).status_code == 422
    assert (await flow.put("/api/admin/tallies/accounts", json={"invoice_from_cents": 900})).json()["invoice_from_cents"] == 900
    assert [row["action"] for row in (await look(flow, kassier, event))["rows"]] == ["carry_debt"]


@pytest.mark.asyncio
async def test_missing_terms_keep_the_invoice_a_draft_and_say_so(flow, fake):
    leitung, kassier, paula, _max, event, bier = await world(flow, tax_confirmed_at=None)
    await drink(flow, paula, event, bier, 2)
    await close(flow, leitung, event)
    assert "bleiben Entwurf" in (await look(flow, kassier, event))["invoice_hint"]
    assert (await settle(flow, kassier, event)).status_code == 200
    await billing_orders.classify_due()
    [invoice] = fake.core_invoices.values()
    assert invoice["statut"] == 0


@pytest.mark.asyncio
async def test_everyone_who_paid_gets_the_list_of_their_drinks_once(flow, fake):
    leitung, kassier, paula, maxi, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 2)
    await drink(flow, maxi, event, bier, 2)
    assert (await cash(flow, kassier, event, paula, 700)).status_code == 200
    await close(flow, leitung, event)
    plan = await look(flow, kassier, event)
    assert (plan["notices"], [row["action"] for row in plan["rows"]]) == (1, ["invoice"])
    assert (await settle(flow, kassier, event)).status_code == 200
    [job] = await flow.db.mail_jobs.find({"template_key": "tally_summary"}, {"_id": 0}).to_list(5)
    assert "2 × Bier 0,5 – 7,00 €" in job["html"] and "Damit ist alles bezahlt" in job["html"]
    notes = await flow.db.notifications.find({"kind": "tally_summary"}, {"_id": 0}).to_list(5)
    assert [note["user_id"] for note in notes] == [paula["id"]], "wer eine Rechnung bekommt, bekommt die"
    after = await look(flow, kassier, event)
    assert (after["notices"], after["can_settle"]) == (0, False)
    # Alle haben bar bezahlt: die Aufstellung geht trotzdem mit demselben Knopf hinaus, und nur einmal.
    nextup, bier2 = await new_list(flow, leitung, "Lan", [paula])
    await drink(flow, paula, nextup, bier2, 1)
    assert (await cash(flow, kassier, nextup, paula, 350)).status_code == 200
    await close(flow, leitung, nextup)
    plan = await look(flow, kassier, nextup)
    assert plan["rows"] == [] and plan["can_settle"] is True
    for _ in range(2):
        assert (await settle(flow, kassier, nextup, plan["token"])).status_code == 200
    assert await flow.db.mail_jobs.count_documents({"template_key": "tally_summary"}) == 2


@pytest.mark.asyncio
async def test_drinks_already_on_the_cash_receipt_never_become_an_invoice(flow, fake):
    leitung, kassier, paula, _max, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 2)
    assert (await cash(flow, kassier, event, paula, 700)).status_code == 200
    await close(flow, leitung, event)
    fake.bank_accounts.append({"id": "3", "ref": "KASSA", "label": "Kassa", "type": "2", "clos": "0"})
    sale = await sale_amount(flow, kassier, event)
    booked = await flow.post(f"/api/admin/events/{event['id']}/tally/sale", json={"account_id": sale["accounts"][0]["id"], "amount_cents": 700})
    assert booked.status_code == 200, booked.text
    base = f"/api/admin/events/{event['id']}/tally/guests/{key_of(paula)}"
    [entry] = (await flow.get(f"{base}/marks")).json()["payments"]
    assert (await flow.post(f"{base}/payments/{entry['id']}/revoke", json={"reason": ""})).status_code == 200
    plan = await look(flow, kassier, event)
    [row] = plan["rows"]
    assert row["action"] == "onsite" and "schon auf dem Beleg" in row["note"]
    await settle(flow, kassier, event)
    assert not await flow.db.billing_orders.count_documents({})
    [job] = await flow.db.mail_jobs.find({"template_key": "tally_summary"}, {"_id": 0}).to_list(5)
    assert "Offen sind noch 7,00 €" in job["html"] and "alles bezahlt" not in job["html"]
    # Bar nachkassiert ist alles wieder gut.
    assert (await cash(flow, kassier, event, paula, 700)).status_code == 200
    assert (await look(flow, kassier, event))["rows"] == []


@pytest.mark.asyncio
async def test_settling_waits_while_the_cash_sale_is_being_booked(flow, fake):
    from services import event_tally_sale

    leitung, kassier, paula, _max, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 2)
    await close(flow, leitung, event)
    await flow.db.mutation_locks.create_index("resource", unique=True)
    token = (await look(flow, kassier, event))["token"]
    async with event_tally_sale.lock(flow.db, event["id"]):
        assert (await settle(flow, kassier, event, token)).status_code == 409
    assert (await settle(flow, kassier, event, token)).status_code == 200


@pytest.mark.asyncio
async def test_an_abort_between_two_guests_is_finished_by_the_job(flow, fake, monkeypatch):
    leitung, kassier, paula, maxi, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 2)
    await drink(flow, maxi, event, bier, 2)
    await close(flow, leitung, event)
    token = (await look(flow, kassier, event))["token"]
    real, calls = event_tally_settle._settle_guest, []

    async def once(*args):
        if calls:
            raise RuntimeError("Prozess weg")
        calls.append(1)
        await real(*args)

    monkeypatch.setattr(event_tally_settle, "_settle_guest", once)
    with pytest.raises(RuntimeError):
        await event_tally_settle.settle(flow.db, event, kassier, token)
    monkeypatch.setattr(event_tally_settle, "_settle_guest", real)
    await billing_repair.repair_missing_orders(flow.db)
    assert sorted([order["total_cents"] for order in await flow.db.billing_orders.find({}, {"_id": 0}).to_list(5)]) == [700, 700]
    assert (await look(flow, kassier, event))["rows"] == []
    doc = await flow.db.event_tallies.find_one({"event_id": event["id"]}, {"_id": 0})
    assert "settle_pending" not in doc and "settle_plan" not in doc


@pytest.mark.asyncio
async def test_a_failed_summary_is_sent_by_the_next_run(flow, fake, monkeypatch):
    from services import notification_preferences

    leitung, kassier, paula, _max, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 1)
    assert (await cash(flow, kassier, event, paula, 350)).status_code == 200
    await close(flow, leitung, event)
    real = notification_preferences.send_user_template

    async def broken(*_args, **_kwargs):
        raise RuntimeError("Warteschlange weg")

    monkeypatch.setattr(notification_preferences, "send_user_template", broken)
    assert (await settle(flow, kassier, event)).status_code == 200
    monkeypatch.setattr(notification_preferences, "send_user_template", real)
    for _ in range(2):
        await billing_repair.repair_missing_orders(flow.db)
    assert await flow.db.mail_jobs.count_documents({"template_key": "tally_summary"}) == 1
    assert await flow.db.notifications.count_documents({"kind": "tally_summary"}) == 1


@pytest.mark.asyncio
async def test_the_job_finishes_only_what_was_really_confirmed(flow, fake, monkeypatch):
    leitung, kassier, paula, _max, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 2)
    await close(flow, leitung, event)
    token = (await look(flow, kassier, event))["token"]
    real = event_tally_settle._settle_guest

    async def dies(*_args):
        raise RuntimeError("Prozess weg")

    monkeypatch.setattr(event_tally_settle, "_settle_guest", dies)
    with pytest.raises(RuntimeError):
        await event_tally_settle.settle(flow.db, event, kassier, token)
    monkeypatch.setattr(event_tally_settle, "_settle_guest", real)
    # Gleicher Betrag, anderes Getränk: das hat niemand bestätigt.
    mark = await flow.db.event_tally_marks.find_one({"event_id": event["id"]}, {"_id": 0, "id": 1})
    await flow.db.event_tally_marks.update_one({"id": mark["id"]}, {"$set": {"drink_name": "Radler"}})
    await billing_repair.repair_missing_orders(flow.db)
    assert not await flow.db.billing_orders.count_documents({})
    assert [row["action"] for row in (await look(flow, kassier, event))["rows"]] == ["invoice"]
    assert (await settle(flow, kassier, event, token)).status_code == 409


@pytest.mark.asyncio
async def test_a_mail_refused_without_an_error_is_tried_again(flow, fake, monkeypatch):
    from services import notification_preferences

    leitung, kassier, paula, _max, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 1)
    assert (await cash(flow, kassier, event, paula, 350)).status_code == 200
    await close(flow, leitung, event)
    real = notification_preferences.send_user_template

    async def refused(*_args, **_kwargs):
        return {"ok": False, "error": "Vorlage kaputt"}

    monkeypatch.setattr(notification_preferences, "send_user_template", refused)
    assert (await settle(flow, kassier, event)).status_code == 200
    monkeypatch.setattr(notification_preferences, "send_user_template", real)
    await billing_repair.repair_missing_orders(flow.db)
    assert await flow.db.mail_jobs.count_documents({"template_key": "tally_summary"}) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("old_receipt", [False, True])
async def test_a_mark_revoked_after_the_cash_sale_never_moves_on_as_credit(flow, fake, old_receipt):
    leitung, kassier, paula, maxi, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 2)
    await drink(flow, maxi, event, bier, 1)
    assert (await cash(flow, kassier, event, paula, 700)).status_code == 200
    assert (await cash(flow, kassier, event, maxi, 1000)).status_code == 200
    await close(flow, leitung, event)
    fake.bank_accounts.append({"id": "3", "ref": "KASSA", "label": "Kassa", "type": "2", "clos": "0"})
    sale = await sale_amount(flow, kassier, event)
    booked = await flow.post(f"/api/admin/events/{event['id']}/tally/sale", json={"account_id": sale["accounts"][0]["id"], "amount_cents": 1050})
    assert booked.status_code == 200, booked.text
    assert "covered" not in booked.json()
    if old_receipt:   # ein Beleg von vor dieser Änderung kennt nur seinen Zeitpunkt (hier auf der Uhr der Liste)
        await flow.db.event_tallies.update_one({"event_id": event["id"]}, {
            "$unset": {"sale.covered": ""}, "$set": {"sale.booked_at": event_tally_settle.event_tally.now_utc().isoformat()}})
    # Max hat echtes Guthaben, das nie auf dem Beleg stand: das wandert weiter.
    assert [(row["action"], row["cents"]) for row in (await look(flow, kassier, event))["rows"]] == [("carry_credit", 650)]
    detail = (await flow.get(f"/api/admin/events/{event['id']}/tally/guests/{key_of(paula)}/marks")).json()
    flow.act_as(leitung)
    gone = await flow.post(f"/api/admin/events/{event['id']}/tally/marks/{detail['marks'][0]['id']}/revoke", json={"reason": "vertippt"})
    assert gone.status_code == 200, gone.text
    rows = {row["action"]: row for row in (await look(flow, kassier, event))["rows"]}
    assert set(rows) == {"carry_credit", "onsite"} and rows["onsite"]["credit"] is True
    assert "darum kein Übertrag" in rows["onsite"]["note"]
    assert (await settle(flow, kassier, event)).status_code == 200
    assert await event_tally_settle.account.cents_of(flow.db, key_of(paula)) == 0
    assert await event_tally_settle.account.cents_of(flow.db, key_of(maxi)) == 650


@pytest.mark.asyncio
async def test_a_payout_after_settling_keeps_what_is_on_the_receipt_here(flow, fake):
    leitung, kassier, paula, _max, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 2)
    assert (await cash(flow, kassier, event, paula, 700)).status_code == 200
    await close(flow, leitung, event)
    fake.bank_accounts.append({"id": "3", "ref": "KASSA", "label": "Kassa", "type": "2", "clos": "0"})
    sale = await sale_amount(flow, kassier, event)
    booked = await flow.post(f"/api/admin/events/{event['id']}/tally/sale", json={"account_id": sale["accounts"][0]["id"], "amount_cents": 700})
    assert booked.status_code == 200, booked.text
    assert (await settle(flow, kassier, event)).status_code == 200
    flow.act_as(leitung)
    detail = (await flow.get(f"/api/admin/events/{event['id']}/tally/guests/{key_of(paula)}/marks")).json()
    gone = await flow.post(f"/api/admin/events/{event['id']}/tally/marks/{detail['marks'][0]['id']}/revoke", json={"reason": "vertippt"})
    assert gone.status_code == 200, gone.text
    standing = event_tally_settle.account.cents_of
    # 3,50 € stehen auf dem Beleg: nach 1 € Auszahlung bleiben 2,50 € hier, nichts wandert.
    assert (await cash(flow, kassier, event, paula, 100, "out")).status_code == 200
    assert await standing(flow.db, key_of(paula)) == 0
    # Neu eingezahltes Geld stand nie auf dem Beleg und wandert.
    assert (await cash(flow, kassier, event, paula, 200)).status_code == 200
    assert await standing(flow.db, key_of(paula)) == 200
    [row] = (await look(flow, kassier, event))["rows"]
    assert (row["action"], row["cents"]) == ("onsite", 250)


@pytest.mark.asyncio
async def test_an_old_half_booked_receipt_remembers_its_own_moment(flow, fake):
    leitung, kassier, paula, _max, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 2)
    assert (await cash(flow, kassier, event, paula, 700)).status_code == 200
    await close(flow, leitung, event)
    fake.bank_accounts.append({"id": "3", "ref": "KASSA", "label": "Kassa", "type": "2", "clos": "0"})
    sale = await sale_amount(flow, kassier, event)
    body = {"account_id": sale["accounts"][0]["id"], "amount_cents": 700}
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/sale", json=body)).status_code == 200
    # Ein Abbruch von vor dieser Änderung: der Beleg liegt in Dolibarr, hier fehlt, wer darauf steht.
    for invoice in fake.core_invoices.values():
        invoice["date_creation"] = int(event_tally_settle.event_tally.now_utc().timestamp()) + 1
    await flow.db.event_tallies.update_one({"event_id": event["id"]}, {
        "$set": {"sale.state": "booking"}, "$unset": {"sale.covered": "", "sale.booked_at": ""}})
    flow.act_as(leitung)
    detail = (await flow.get(f"/api/admin/events/{event['id']}/tally/guests/{key_of(paula)}/marks")).json()
    gone = await flow.post(f"/api/admin/events/{event['id']}/tally/marks/{detail['marks'][0]['id']}/revoke", json={"reason": "vertippt"})
    assert gone.status_code == 200, gone.text
    flow.act_as(kassier)
    again = await flow.post(f"/api/admin/events/{event['id']}/tally/sale", json=body)
    assert again.status_code == 200, again.text
    [row] = (await look(flow, kassier, event))["rows"]
    assert (row["action"], row["cents"]) == ("onsite", 350)


@pytest.mark.asyncio
async def test_cash_on_a_closed_list_waits_for_the_cash_sale(flow, fake, monkeypatch):
    from services import event_tally_sale

    leitung, kassier, paula, _max, event, bier = await world(flow)
    await drink(flow, paula, event, bier, 2)
    await flow.db.mutation_locks.create_index("resource", unique=True)
    monkeypatch.setattr(event_tally_settle.account, "LOCK_WAIT", 0)
    # Offene Liste: dort wandert nichts, also auch kein Warten.
    async with event_tally_sale.lock(flow.db, event["id"]):
        assert (await cash(flow, kassier, event, paula, 100)).status_code == 200
    await close(flow, leitung, event)
    async with event_tally_sale.lock(flow.db, event["id"]):
        assert (await cash(flow, kassier, event, paula, 100)).status_code == 409
    assert (await cash(flow, kassier, event, paula, 100)).status_code == 200
