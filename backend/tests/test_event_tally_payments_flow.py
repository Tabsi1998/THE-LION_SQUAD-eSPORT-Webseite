"""Getränke-Strichliste, Stufe 2, Teil 3 (#2633): Zahlungen als eigene Zeilen mit Storno.

- Jedes Abhaken ist eine Zahlung (Betrag, Zeit, wer). Kommt nach einer Zahlung ein Strich dazu, bucht das nächste
  Abhaken nur den Rest - die erste Zahlung bleibt.
- „Haken weg“ storniert nur die letzte Zahlung, nie frühere Teilzahlungen. Storniert wird nie gelöscht.
- Die Kasse storniert eine bestimmte Zahlung mit Grund - wer abhaken darf (Finanzen, Turnierleitung vor Ort), Mitglieder nicht.
- Ein Stand von vor Teil 3 (nur die Summe) gilt als eine Zahlung und lässt sich stornieren.
- Übersicht, Statistik, CSV, Auskunft und der Barverkauf in Dolibarr rechnen aus den Zahlungen.

Namen sind erfunden; Dolibarr ist nicht im Spiel. Die Uhr steht (jeder Aufruf eine Sekunde weiter).
"""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_event_tally_flow import (  # noqa: E402,F401
    admin, clock, enable, flow, key_of, own_mark, person, row_of, setup_event,
)


def paid_url(event, user):
    return f"/api/admin/events/{event['id']}/tally/guests/{key_of(user)}/paid"


def revoke_url(event, user, payment_id):
    return f"/api/admin/events/{event['id']}/tally/guests/{key_of(user)}/payments/{payment_id}/revoke"


async def two_payments(flow):
    """paula: zwei Bier (7 €) bezahlt, dann eine Cola (2 €) - und auch die bezahlt."""
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    for _ in range(2):
        await own_mark(flow, people["paula"], event, drinks["Bier"])
    kassier = await person(flow, "kassier", areas=["finance"])
    flow.act_as(kassier)
    first = await flow.put(paid_url(event, people["paula"]), json={"paid": True, "amount_cents": 700})
    assert first.status_code == 200, first.text
    await own_mark(flow, people["paula"], event, drinks["Cola"])
    flow.act_as(kassier)
    second = await flow.put(paid_url(event, people["paula"]), json={"paid": True, "amount_cents": 900})
    assert second.status_code == 200, second.text
    return leitung, event, people, kassier, drinks, second.json()


@pytest.mark.asyncio
async def test_each_tick_is_its_own_payment_and_only_the_rest_is_booked(flow):
    _leitung, event, people, kassier, _drinks, detail = await two_payments(flow)
    assert detail["pay_status"] == "paid" and detail["paid_cents"] == 900
    assert [(row["cents"], row["paid_by_name"], row["revoked_at"]) for row in detail["payments"]] == [
        (200, "kassier", None), (700, "kassier", None)], "neueste zuerst, die zweite Zahlung ist nur der Rest"

    # Doppeltipp oder zweite Kasse mit demselben Betrag: keine dritte Zahlung.
    flow.act_as(kassier)
    again = (await flow.put(paid_url(event, people["paula"]), json={"paid": True, "amount_cents": 900})).json()
    assert len(again["payments"]) == 2
    row = row_of(await admin(flow, kassier, event), people["paula"])
    assert row["payment_count"] == 2 and row["paid_cents"] == 900 and row["paid_by_name"] == "kassier"


@pytest.mark.asyncio
async def test_unticking_revokes_only_the_last_payment(flow):
    _leitung, event, people, kassier, _drinks, _detail = await two_payments(flow)
    flow.act_as(kassier)
    detail = (await flow.put(paid_url(event, people["paula"]), json={"paid": False})).json()
    assert detail["pay_status"] == "open" and detail["paid_cents"] == 700 and detail["balance_cents"] == 200, \
        "die frühere Teilzahlung bleibt bezahlt"
    latest, earlier = detail["payments"]
    assert latest["cents"] == 200 and latest["revoked_at"] and latest["revoked_by_name"] == "kassier" and not latest["can_revoke"]
    assert earlier["cents"] == 700 and earlier["revoked_at"] is None

    # Noch einmal „Haken weg“: jetzt die erste - beide bleiben als storniert stehen.
    detail = (await flow.put(paid_url(event, people["paula"]), json={"paid": False})).json()
    assert detail["paid_cents"] == 0 and len(detail["payments"]) == 2 and all(row["revoked_at"] for row in detail["payments"])
    stored = await flow.db.event_tally_payments.find_one({"guest_key": key_of(people["paula"])}, {"_id": 0})
    assert stored["paid_cents"] == 0 and stored["paid_at"] is None and len(stored["entries"]) == 2

    flow.act_as(people["paula"])
    own = (await flow.get(f"/api/events/{event['id']}/tally")).json()["guests"][0]
    assert own["paid_cents"] == 0 and own["balance_cents"] == 900
    actions = [row["action"] async for row in flow.db.audit_logs.find({"target_id": event["id"], "action": {"$regex": "^event.tally.(un)?paid"}})]
    assert actions == ["event.tally.paid", "event.tally.paid", "event.tally.unpaid", "event.tally.unpaid"]


@pytest.mark.asyncio
async def test_the_cashier_revokes_one_payment_with_reason_others_cannot(flow):
    _leitung, event, people, kassier, _drinks, detail = await two_payments(flow)
    first = detail["payments"][-1]

    for who in (people["paula"], people["max"]):
        flow.act_as(who)
        assert (await flow.post(revoke_url(event, people["paula"], first["id"]), json={"reason": "falsch"})).status_code == 403

    flow.act_as(kassier)
    response = await flow.post(revoke_url(event, people["paula"], first["id"]), json={"reason": "an der Bar doppelt"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["paid_cents"] == 200 and data["pay_status"] == "open"
    revoked = next(row for row in data["payments"] if row["id"] == first["id"])
    assert revoked["revoke_reason"] == "an der Bar doppelt" and revoked["revoked_by_name"] == "kassier"

    assert (await flow.post(revoke_url(event, people["paula"], first["id"]), json={})).status_code == 409, "schon storniert"
    assert (await flow.post(revoke_url(event, people["paula"], "gibtsnicht"), json={})).status_code == 404
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/guests/user:gibtsnicht/payments/x/revoke", json={})).status_code == 404
    logged = await flow.db.audit_logs.find_one({"action": "event.tally.payment_revoke", "target_id": event["id"]}, {"_id": 0})
    assert logged["data"]["cents"] == 700 and logged["data"]["reason"] == "an der Bar doppelt"


@pytest.mark.asyncio
async def test_a_payment_from_before_part_3_counts_as_one_payment(flow):
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    await own_mark(flow, people["paula"], event, drinks["Bier"])
    await own_mark(flow, people["paula"], event, drinks["Cola"])
    # So sah ein Stand aus Stufe 1 aus: nur Summe, Zeit und wer.
    await flow.db.event_tally_payments.insert_one({
        "id": "alt1", "event_id": event["id"], "guest_key": key_of(people["paula"]), "guest_kind": "user",
        "user_id": people["paula"]["id"], "guest_name": "paula", "paid_cents": 350, "paid_at": "2026-12-31T20:30:00+00:00",
        "paid_by": leitung["id"], "updated_at": "2026-12-31T20:30:00+00:00"})
    kassier = await person(flow, "kassier", areas=["finance"])
    flow.act_as(kassier)
    detail = (await flow.get(f"/api/admin/events/{event['id']}/tally/guests/{key_of(people['paula'])}/marks")).json()
    assert [(row["id"], row["cents"], row["paid_by_name"]) for row in detail["payments"]] == [("alt-alt1", 350, "leitung")]
    assert detail["paid_cents"] == 350 and detail["balance_cents"] == 200

    detail = (await flow.put(paid_url(event, people["paula"]), json={"paid": True, "amount_cents": 550})).json()
    assert [row["cents"] for row in detail["payments"]] == [200, 350], "die alte Zahlung bleibt, der Rest kommt dazu"
    detail = (await flow.post(revoke_url(event, people["paula"], "alt-alt1"), json={})).json()
    assert detail["paid_cents"] == 200
    stored = await flow.db.event_tally_payments.find_one({"guest_key": key_of(people["paula"])}, {"_id": 0})
    assert stored["id"] == "alt1" and [row["id"] for row in stored["entries"]][0] == "alt-alt1"


@pytest.mark.asyncio
async def test_overview_statistics_csv_export_and_cash_sale_read_the_payments(flow):
    from services import event_tally_sale

    _leitung, event, people, kassier, _drinks, _detail = await two_payments(flow)
    flow.act_as(kassier)
    await flow.put(paid_url(event, people["paula"]), json={"paid": False})   # die Cola-Zahlung (2 €) storniert

    overview = (await flow.get("/api/admin/tallies")).json()["events"]
    assert overview[0]["paid_cents"] == 700 and overview[0]["open_cents"] == 200

    stats = (await flow.get(f"/api/admin/events/{event['id']}/tally/stats")).json()
    assert {key: stats["totals"][key] for key in ("paid_cents", "payments", "payments_revoked", "split_payers")} == {
        "paid_cents": 700, "payments": 1, "payments_revoked": 1, "split_payers": 0}
    row = next(row for row in stats["people"] if row["name"] == "paula")
    assert row["paid_cents"] == 700 and row["payments"] == 1

    response = await flow.get(f"/api/admin/events/{event['id']}/tally/export", params={"view": "payments"})
    assert response.status_code == 200, response.text
    lines = response.text.lstrip("﻿").splitlines()
    assert lines[0] == "Name;Betrag €;Bezahlt am;Abgehakt von;Storniert am;Storniert von;Grund;Art"
    assert [line.split(";")[:2] + [line.split(";")[5]] for line in lines[1:]] == [["paula", "7,00", ""], ["paula", "2,00", "kassier"]]
    assert people["paula"]["id"] not in response.text and kassier["id"] not in response.text

    sale = await event_tally_sale.bookable(flow.db, event["id"])
    assert sale["amount_cents"] == 700 and sale["lines"] == [
        {"drink_id": None, "name": event_tally_sale.PARTIAL_LABEL, "price_cents": 700, "qty": 1}], "die stornierte Zahlung bucht nichts"

    flow.act_as(people["paula"])
    export = (await flow.get("/api/dsgvo/export-my-data")).json()["event_tally_payments"][0]
    assert export["paid_cents"] == 700 and [(row["cents"], bool(row["revoked_at"])) for row in export["payments"]] == [(700, False), (200, True)]
    assert kassier["id"] not in str(export), "keine Kennung der Kasse in der Auskunft"
