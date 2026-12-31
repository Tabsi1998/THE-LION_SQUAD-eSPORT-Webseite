"""Getränke-Strichliste: Jede Person zahlt selbst - Geld in die Kassa werfen und am Terminal oder Handy eintragen.

- Passend oder mehr (Guthaben), mitten am Abend und vor dem ersten Getränk; ein Doppeltipp bucht einmal.
- Was offen ist, nennt das Terminal erst bei „Geld einwerfen“ - die Namensliste und der Name allein bleiben ohne Summen.
- Zurücknehmen: am Terminal nur dort Eingetragenes, zwei Minuten lang; am Handy nur selbst am Handy Eingetragenes.
- Herausnehmen kann niemand selbst. Nach dem Abschluss und außerhalb des Zeitfensters geht nichts mehr.
- Die Kasse sieht an jeder Zahlung, dass sie selbst eingetragen wurde und wo.
"""
import asyncio
import pathlib
import sys
from datetime import timedelta

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_event_tally_flow import (  # noqa: E402,F401
    admin, clock, enable, flow, handle_of, key_of, own_mark, row_of, setup_event, terminal, terminal_mark,
)


async def start(flow):
    leitung, event, people = await setup_event(flow, max_participants=10)
    drinks = await enable(flow, leitung, event)
    bar = await terminal(flow, leitung, event)
    return leitung, event, people, drinks, bar


async def throw(flow, event, token, handle, cents, tap=None):
    flow.act_as(None)
    return await flow.post(f"/api/events/{event['id']}/tally/terminal/payments", params={"key": token},
                           json={"guest_key": handle, "cents": cents, **({"tap_id": tap} if tap else {})})


async def cash(flow, event, token, handle):
    flow.act_as(None)
    return await flow.get(f"/api/events/{event['id']}/tally/terminal/guests/{handle}/cash", params={"key": token})


async def undo(flow, event, token, handle, payment_id):
    flow.act_as(None)
    return await flow.post(f"/api/events/{event['id']}/tally/terminal/payments/{payment_id}/revoke", params={"key": token},
                           json={"guest_key": handle})


@pytest.mark.asyncio
async def test_at_the_terminal_everyone_pays_the_open_amount_or_more(flow):
    leitung, event, people, drinks, bar = await start(flow)
    paula = await handle_of(flow, event, people["paula"])
    marked = (await terminal_mark(flow, event, bar["token"], people["paula"], drinks["Bier"], handle=paula)).json()
    assert marked["balance_cents"] == 350 and marked["overpaid_cents"] == 0

    seen = (await cash(flow, event, bar["token"], paula)).json()
    assert seen["balance_cents"] == 350 and seen["last_payment"] is None
    exact = (await throw(flow, event, bar["token"], paula, 350)).json()
    assert exact["balance_cents"] == 0 and exact["overpaid_cents"] == 0 and exact["guest"]["name"] == "paula"
    more = (await throw(flow, event, bar["token"], paula, 1000)).json()
    assert more["overpaid_cents"] == 1000
    after = (await terminal_mark(flow, event, bar["token"], people["paula"], drinks["Cola"], handle=paula)).json()
    assert after["overpaid_cents"] == 800, "das nächste Getränk geht vom Guthaben ab"

    view = await admin(flow, leitung, event)
    row = row_of(view, people["paula"])
    assert row["paid_cents"] == 1350 and row["paid_by_name"] == "selbst am Terminal (Tablet Bar)"
    assert view["totals"]["cash_cents"] == 1350 and view["totals"]["credit_cents"] == 800
    detail = (await flow.get(f"/api/admin/events/{event['id']}/tally/guests/{key_of(people['paula'])}/marks")).json()
    assert all(payment["self_paid"] for payment in detail["payments"])
    lines = (await flow.get(f"/api/admin/events/{event['id']}/tally/export?view=payments")).text
    assert "selbst am Terminal (Tablet Bar)" in lines


@pytest.mark.asyncio
async def test_the_terminal_names_no_sum_before_someone_wants_to_pay(flow):
    _leitung, event, people, drinks, bar = await start(flow)
    paula = await handle_of(flow, event, people["paula"])
    await terminal_mark(flow, event, bar["token"], people["paula"], drinks["Bier"], handle=paula)
    base = f"/api/events/{event['id']}/tally/terminal"
    for url in (base, f"{base}/guests/{paula}"):
        text = (await flow.get(url, params={"key": bar["token"]})).text
        assert "balance" not in text and "paid" not in text and "total" not in text


@pytest.mark.asyncio
async def test_double_tap_and_two_devices_at_once(flow):
    leitung, event, people, _drinks, bar = await start(flow)
    paula = await handle_of(flow, event, people["paula"])
    first = await throw(flow, event, bar["token"], paula, 1000, tap="tipp-0001")
    again = await throw(flow, event, bar["token"], paula, 1000, tap="tipp-0001")
    assert first.json()["duplicate"] is False and again.json()["duplicate"] is True
    assert (await throw(flow, event, bar["token"], paula, 2000, tap="tipp-0001")).status_code == 409
    done = await asyncio.gather(*[throw(flow, event, bar["token"], paula, 100) for _ in range(5)])
    assert [item.status_code for item in done] == [200] * 5
    assert row_of(await admin(flow, leitung, event), people["paula"])["paid_cents"] == 1500


@pytest.mark.asyncio
async def test_undo_at_the_terminal_only_here_and_for_two_minutes(flow, clock):
    leitung, event, people, _drinks, bar = await start(flow)
    garage = await terminal(flow, leitung, event, label="Garage")
    paula, max_ = await handle_of(flow, event, people["paula"]), await handle_of(flow, event, people["max"])
    paid = (await throw(flow, event, bar["token"], paula, 5000)).json()["payment"]
    assert (await cash(flow, event, bar["token"], paula)).json()["last_payment"]["id"] == paid["id"]
    assert (await cash(flow, event, garage["token"], paula)).json()["last_payment"] is None
    assert (await undo(flow, event, garage["token"], paula, paid["id"])).status_code == 403
    assert (await undo(flow, event, bar["token"], max_, paid["id"])).status_code == 404, "nicht bei einer anderen Person"
    assert (await undo(flow, event, bar["token"], paula, paid["id"])).status_code == 200
    assert (await cash(flow, event, bar["token"], paula)).json()["overpaid_cents"] == 0

    late = (await throw(flow, event, bar["token"], paula, 500)).json()["payment"]
    clock.moment += timedelta(minutes=3)
    assert (await undo(flow, event, bar["token"], paula, late["id"])).status_code == 409


@pytest.mark.asyncio
async def test_on_the_phone_only_for_oneself_and_only_own_entries_back(flow):
    leitung, event, people, drinks, bar = await start(flow)
    paula = people["paula"]
    await own_mark(flow, paula, event, drinks["Bier"])
    url = f"/api/events/{event['id']}/tally/payments"
    flow.act_as(paula)
    data = (await flow.post(url, json={"cents": 1000})).json()
    own = data["tally"]["guests"][0]
    assert own["overpaid_cents"] == 650 and own["payments"][0]["via_label"] == "Handy/Website" and own["payments"][0]["can_revoke"]

    at_bar = (await throw(flow, event, bar["token"], await handle_of(flow, event, paula), 200)).json()["payment"]
    flow.act_as(paula)
    assert (await flow.post(f"{url}/{at_bar['id']}/revoke", json={})).status_code == 403
    back = await flow.post(f"{url}/{data['payment']['id']}/revoke", json={})
    assert back.status_code == 200 and back.json()["tally"]["guests"][0]["paid_cents"] == 200

    for wrong in (0, -500, 50001, 3.5):
        assert (await flow.post(url, json={"cents": wrong})).status_code in (400, 422)
    flow.act_as(people["fremd"])
    assert (await flow.post(url, json={"cents": 500})).status_code == 403
    flow.act_as(None)
    assert (await flow.post(url, json={"cents": 500})).status_code == 401
    assert row_of(await admin(flow, leitung, event), paula)["paid_cents"] == 200


@pytest.mark.asyncio
async def test_what_was_paid_out_cannot_be_taken_back_by_oneself(flow):
    leitung, event, people, _drinks, _bar = await start(flow)
    paula = people["paula"]
    flow.act_as(paula)
    paid = (await flow.post(f"/api/events/{event['id']}/tally/payments", json={"cents": 1000})).json()["payment"]
    flow.act_as(leitung)
    out = await flow.post(f"/api/admin/events/{event['id']}/tally/guests/{key_of(paula)}/payments", json={"direction": "out", "cents": 1000})
    assert out.status_code == 200
    flow.act_as(paula)
    assert (await flow.post(f"/api/events/{event['id']}/tally/payments/{paid['id']}/revoke", json={})).status_code == 409


@pytest.mark.asyncio
async def test_closed_list_time_window_and_wrong_access(flow, clock):
    leitung, event, people, _drinks, bar = await start(flow)
    paula = await handle_of(flow, event, people["paula"])
    assert (await throw(flow, event, "falsch", paula, 500)).status_code == 403
    paid = (await throw(flow, event, bar["token"], paula, 500)).json()["payment"]
    url = f"/api/events/{event['id']}/tally/payments"

    flow.act_as(leitung)
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/close", json={})).status_code == 200
    flow.act_as(people["paula"])
    closed = await flow.post(url, json={"cents": 500})
    assert closed.status_code == 409 and "Verwaltung" in closed.json()["detail"]
    assert (await undo(flow, event, bar["token"], paula, paid["id"])).status_code in (403, 409)

    flow.act_as(leitung)
    await flow.post(f"/api/admin/events/{event['id']}/tally/reopen", json={})
    clock.moment += timedelta(days=3)
    flow.act_as(people["paula"])
    assert (await flow.post(url, json={"cents": 500})).status_code == 409
