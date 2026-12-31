"""Getränke-Strichliste: freier Betrag, Guthaben, Auszahlung und Gäste, die ohne Anmeldung dazukommen.

- Die Kasse nimmt mitten am Abend jeden Betrag an - weniger als offen oder mehr. Was darüber liegt, ist Guthaben und wird
  von den nächsten Strichen aufgezehrt.
- Ausgezahlt wird höchstens das Guthaben; eine Einzahlung mit Auszahlung dahinter lässt sich nicht zuerst stornieren.
- Ein Doppeltipp bucht einmal. Mitglieder und Fremde buchen nichts.
- Wer ohne Anmeldung kommt, wird in der Strichliste aufgenommen und hat gleich eine Kachel am Terminal.

Namen sind erfunden; Dolibarr ist nicht im Spiel. Die Uhr steht (jeder Aufruf eine Sekunde weiter).
"""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from services import event_tally_sale  # noqa: E402
from test_event_tally_flow import (  # noqa: E402,F401
    admin, clock, enable, flow, key_of, own_mark, person, row_of, setup_event, terminal, terminal_mark,
)


async def book(flow, who, event, key, direction, cents, tap=None):
    flow.act_as(who)
    return await flow.post(f"/api/admin/events/{event['id']}/tally/guests/{key}/payments",
                           json={"direction": direction, "cents": cents, **({"tap_id": tap} if tap else {})})


async def start(flow):
    leitung, event, people = await setup_event(flow, max_participants=10)
    drinks = await enable(flow, leitung, event)
    kassier = await person(flow, "kassier", areas=["finance"])
    return leitung, event, people, drinks, kassier


@pytest.mark.asyncio
async def test_paying_more_than_open_leaves_credit_that_the_next_marks_use_up(flow):
    leitung, event, people, drinks, kassier = await start(flow)
    paula, key = people["paula"], key_of(people["paula"])
    for _ in range(2):
        await own_mark(flow, paula, event, drinks["Bier"])

    part = (await book(flow, kassier, event, key, "in", 500)).json()
    assert part["pay_status"] == "open" and part["balance_cents"] == 200, "weniger als offen: der Rest bleibt offen"

    full = (await book(flow, kassier, event, key, "in", 1500)).json()
    assert full["pay_status"] == "paid" and full["overpaid_cents"] == 1300 and full["balance_cents"] == 0
    totals = (await admin(flow, leitung, event))["totals"]
    assert totals["cash_cents"] == 2000 and totals["credit_cents"] == 1300 and totals["credit_guests"] == 1
    assert totals["paid_cents"] == 700 and totals["open_cents"] == 0, "Guthaben zählt nicht als Einnahme"

    await own_mark(flow, paula, event, drinks["Cola"])
    flow.act_as(paula)
    own = (await flow.get(f"/api/events/{event['id']}/tally")).json()["guests"][0]
    assert own["overpaid_cents"] == 1100 and own["pay_status"] == "paid", "die Person sieht ihr Guthaben selbst"

    for _ in range(4):
        await own_mark(flow, paula, event, drinks["Bier"])
    row = row_of(await admin(flow, leitung, event), paula)
    assert row["pay_status"] == "open" and row["balance_cents"] == 300 and row["overpaid_cents"] == 0


@pytest.mark.asyncio
async def test_credit_before_the_first_mark(flow):
    leitung, event, people, drinks, kassier = await start(flow)
    data = (await book(flow, kassier, event, key_of(people["max"]), "in", 1000)).json()
    assert data["overpaid_cents"] == 1000 and data["count"] == 0
    await own_mark(flow, people["max"], event, drinks["Bier"])
    assert row_of(await admin(flow, leitung, event), people["max"])["overpaid_cents"] == 650


@pytest.mark.asyncio
async def test_payout_gives_back_at_most_the_credit_and_can_be_revoked(flow):
    leitung, event, people, drinks, kassier = await start(flow)
    paula, key = people["paula"], key_of(people["paula"])
    await own_mark(flow, paula, event, drinks["Bier"])
    first = (await book(flow, kassier, event, key, "in", 2000)).json()["payments"][0]

    too_much = await book(flow, kassier, event, key, "out", 1651)
    assert too_much.status_code == 409 and "16,50" in too_much.json()["detail"]
    done = (await book(flow, kassier, event, key, "out", 1650)).json()
    assert done["overpaid_cents"] == 0 and done["paid_cents"] == 350 and done["pay_status"] == "paid"
    payout = done["payments"][0]
    assert payout["payout"] is True and payout["cents"] == -1650
    row = row_of(await admin(flow, leitung, event), paula)
    assert row["payment_count"] == 1, "eine Auszahlung ist keine Zahlung"

    flow.act_as(kassier)
    base = f"/api/admin/events/{event['id']}/tally/guests/{key}/payments"
    refused = await flow.post(f"{base}/{first['id']}/revoke", json={})
    assert refused.status_code == 409 and "Auszahlung" in refused.json()["detail"]
    back = await flow.post(f"{base}/{payout['id']}/revoke", json={"reason": "doch noch geblieben"})
    assert back.status_code == 200 and back.json()["overpaid_cents"] == 1650
    assert (await flow.post(f"{base}/{first['id']}/revoke", json={})).status_code == 200


@pytest.mark.asyncio
async def test_unticking_never_takes_away_money_that_was_paid_out(flow):
    _leitung, event, people, _drinks, kassier = await start(flow)
    key = key_of(people["paula"])
    a = (await book(flow, kassier, event, key, "in", 2000)).json()["payments"][0]
    await book(flow, kassier, event, key, "out", 800)
    await book(flow, kassier, event, key, "in", 1000)
    flow.act_as(kassier)
    base = f"/api/admin/events/{event['id']}/tally/guests/{key}"
    await book(flow, kassier, event, key, "out", 2200)
    held = await flow.put(f"{base}/paid", json={"paid": False})
    assert held.status_code == 409 and "ausgezahlt" in held.json()["detail"], "der Haken holt keine Auszahlung zurück"
    payout = (await flow.get(f"{base}/marks")).json()["payments"][0]
    assert payout["payout"] and not payout["revoked_at"]
    assert (await flow.post(f"{base}/payments/{payout['id']}/revoke", json={})).status_code == 200
    assert (await flow.post(f"{base}/payments/{a['id']}/revoke", json={})).status_code == 200
    refused = await flow.put(f"{base}/paid", json={"paid": False})
    assert refused.status_code == 409, "sonst stünden -8 € da"


@pytest.mark.asyncio
async def test_double_tap_limits_and_rights(flow):
    _leitung, event, people, _drinks, kassier = await start(flow)
    key = key_of(people["paula"])
    for _ in range(2):
        data = (await book(flow, kassier, event, key, "in", 1000, tap="tipp-0001")).json()
    assert data["paid_cents"] == 1000 and len(data["payments"]) == 1
    assert (await book(flow, kassier, event, key, "in", 2000, tap="tipp-0001")).status_code == 409
    assert (await book(flow, kassier, event, key, "in", 50001)).status_code == 400
    assert (await book(flow, kassier, event, key, "in", 0)).status_code == 422
    assert (await book(flow, kassier, event, "user:gibtsnicht", "in", 100)).status_code == 404
    for who in (people["paula"], people["max"]):
        assert (await book(flow, who, event, key, "in", 100)).status_code == 403
    actions = [row["action"] async for row in flow.db.audit_logs.find({"target_id": event["id"], "action": "event.tally.pay_in"})]
    assert len(actions) == 1


@pytest.mark.asyncio
async def test_sale_books_only_what_was_drunk_and_names_the_credit(flow):
    leitung, event, people, drinks, kassier = await start(flow)
    await own_mark(flow, people["paula"], event, drinks["Bier"])
    await book(flow, kassier, event, key_of(people["paula"]), "in", 1000)
    sale = await event_tally_sale.bookable(flow.db, event["id"])
    assert sale["amount_cents"] == 350 and sale["open_cents"] == 0
    flow.act_as(kassier)
    hints = (await flow.get(f"/api/admin/events/{event['id']}/tally/sale")).json()["hints"]
    assert any("6,50 € Guthaben" in hint for hint in hints)
    await book(flow, kassier, event, key_of(people["paula"]), "out", 650)
    hints = (await flow.get(f"/api/admin/events/{event['id']}/tally/sale")).json()["hints"]
    assert not any("Guthaben" in hint for hint in hints)
    text = (await flow.get(f"/api/admin/events/{event['id']}/tally/export", params={"view": "payments"})).text
    assert [line.split(";")[1] for line in text.splitlines()[1:]] == ["10,00", "-6,50"], "auch die Auszahlung bleibt eine Zahl"
    stats = (await flow.get(f"/api/admin/events/{event['id']}/tally/stats")).json()["totals"]
    assert stats["paid_cents"] == 350 and stats["payments"] == 1 and stats["split_payers"] == 0


@pytest.mark.asyncio
async def test_someone_without_registration_is_added_and_can_be_marked_at_the_terminal(flow):
    leitung, event, people, drinks, kassier = await start(flow)
    url = f"/api/admin/events/{event['id']}/tally/guests"
    for who in (people["paula"], kassier):
        flow.act_as(who)
        assert (await flow.post(url, json={"name": "Toni"})).status_code == 403
    flow.act_as(leitung)
    assert (await flow.post(url, json={"name": " x "})).status_code == 400
    added = await flow.post(url, json={"name": "  Toni   Test "})
    assert added.status_code == 200, added.text
    key = added.json()["guest_key"]
    row = next(row for row in added.json()["guests"] if row["key"] == key)
    assert row["name"] == "Toni Test" and row["kind"] == "door" and row["registered"]

    link = await terminal(flow, leitung, event)
    response = await terminal_mark(flow, event, link["token"], None, drinks["Bier"], handle=f"r:{key.partition(':')[2]}")
    assert response.status_code == 200 and response.json()["total_cents"] == 350
    paid = (await book(flow, kassier, event, key, "in", 350)).json()
    assert paid["pay_status"] == "paid" and paid["name"] == "Toni Test"


@pytest.mark.asyncio
async def test_adding_a_guest_respects_places_and_the_closed_list(flow):
    leitung, event, _people = await setup_event(flow)   # drei Plätze, alle vergeben
    await enable(flow, leitung, event)
    url = f"/api/admin/events/{event['id']}/tally/guests"
    full = await flow.post(url, json={"name": "Toni"})
    assert full.status_code == 400 and "voll" in full.json()["detail"]
    await flow.post(f"/api/admin/events/{event['id']}/tally/close")
    closed = await flow.post(url, json={"name": "Toni"})
    assert closed.status_code == 409 and "abgeschlossen" in closed.json()["detail"]
