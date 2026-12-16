"""Turniere: nach Storno wieder dabei, obwohl es zur Anmeldung schon einen Beleg gibt (#2368) - wie bei Events (#2184).

Die Abmeldung löscht die Turnier-Anmeldung; ihr Auftrag mit Beleg bleibt „storniert“. Meldet sich dieselbe Person (bei Teams:
dieselbe zahlende Person mit demselben Team) wieder an, kommt dieselbe Anmeldung zurück: kein zweiter Auftrag, kein neuer Preis,
ein Prüffall mit alt und neu für die Finanzverwaltung - direkt, beim Nachrücken von der Warteliste und wenn die Turnierleitung
eine abgelehnte Anmeldung wieder bestätigt. Gilt der Beleg nicht mehr (voll gutgeschrieben, aufgegeben), gilt der aktuelle Preis
mit eigenem Auftrag. Nachrichten nennen dann keinen Betrag, sondern die bestehende Rechnung. Dolibarr ist nur der Fake, Namen
sind erfunden."""
import pathlib
import sys
import time
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dolibarr_fake import FakeDolibarr  # noqa: E402
from flow_harness import make_flow  # noqa: E402
from services import billing_cases, billing_orders, discord_registration, dolibarr_billing, dolibarr_client  # noqa: E402
from services.event_notifications import KEPT_INVOICE  # noqa: E402
from services.registration_notifications import registration_message  # noqa: E402
from test_billing_dolibarr_flow import TERMS, connect  # noqa: E402
from test_event_rebooking_after_invoice_flow import assert_no_contradicting_credit_case, open_cases, settle  # noqa: E402
from test_tournament_fees_flow import FEE, person, register, tournament  # noqa: E402

SELF_REASON = "Nach Storno selbst neu angemeldet"
LEAD_REASON = "Anmeldung wieder aktiviert"
MOVED_UP_REASON = "Nach Storno von der Warteliste nachgerückt"
# Der Prüffall der Rückkehr (#2250): „Wieder angemeldet, Beleg gilt weiter“.
REBOOKED = "rebooked_after_invoice"
# Das Startgeld steigt nach dem Beleg: Der Prüffall nennt alt (10 €) und neu (15 €), der Beleg wird nie still ersetzt.
DEARER = {"enabled": True, "positions": [{"key": "startgeld", "label": "Startgeld", "amount": "15", "basis": "per_person"}]}
DISCORD_ID = "300000000000002368"


def later(seconds: int) -> int:
    """Ein Zeitpunkt für eine Gutschrift im Fake (Unix-Sekunden), von jetzt aus - nach oder vor der Rückkehr (#2250)."""
    return int(time.time()) + seconds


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


async def booked_with_invoice(flow, fake, *, how="validated", credit_draft=False, max_participants=32):
    """Paula meldet sich mit Startgeld (10 €) an, der Beleg entsteht in Dolibarr und wird wie angegeben weitergebracht."""
    await connect(flow, **TERMS, **({"credit_note_draft_on_cancel": True} if credit_draft else {}))
    kassier = await person(flow, "kassier", role="club_admin")
    cup = await tournament(flow, kassier, billing=FEE, max_participants=max_participants)
    paula = await person(flow, "paula")
    response = await register(flow, paula, cup["id"], accept_costs=True)
    assert response.status_code == 200, response.text
    booked = response.json()
    assert booked["status"] == "approved"
    assert (await billing_orders.classify_due())["invoiced"] == 1
    order = await settle(flow, fake, await order_of(flow, booked), how)
    return kassier, cup, paula, booked, order


async def order_of(flow, registration):
    return await flow.db.billing_orders.find_one({"registration_id": registration["id"]}, {"_id": 0}, sort=[("created_at", 1)])


async def orders_of(flow, user):
    return await flow.db.billing_orders.find({"kind": "tournament", "user_id": user["id"]}, {"_id": 0}).sort("created_at", 1).to_list(10)


async def stored(flow, order):
    return await flow.db.billing_orders.find_one({"id": order["id"]}, {"_id": 0})


async def registration_of(flow, cup, user):
    return await flow.db.tournament_registrations.find_one({"tournament_id": cup["id"], "user_id": user["id"]}, {"_id": 0})


async def unregister(flow, cup, who, registration):
    flow.act_as(who)
    gone = await flow.delete(f"/api/tournaments/{cup['id']}/registrations/{registration['id']}")
    assert gone.status_code == 200, gone.text


async def set_status(flow, lead, cup, registration, status):
    flow.act_as(lead)
    # Die Turniere hier sind oft auf einen Platz beschränkt, damit es eine Warteliste gibt - die Leitung bestätigt bewusst
    # darüber hinaus (#2904); um die Höchstzahl geht es in test_registration_overbooking_flow.
    response = await flow.put(f"/api/tournaments/{cup['id']}/registrations/{registration['id']}",
                              json={"status": status, "allow_overbooking": True})
    assert response.status_code == 200, response.text
    return response.json()


async def raise_fee(flow, kassier, cup):
    flow.act_as(kassier)
    response = await flow.put(f"/api/tournaments/{cup['id']}", json={"billing": DEARER})
    assert response.status_code == 200, response.text


async def cancel(flow, cup, kassier, paula, booked, *, by_lead):
    if by_lead:
        await set_status(flow, kassier, cup, booked, "rejected")
    else:
        await unregister(flow, cup, paula, booked)


async def come_back(flow, cup, kassier, paula, booked, *, by_lead):
    if by_lead:
        return await set_status(flow, kassier, cup, booked, "approved")
    response = await register(flow, paula, cup["id"], accept_costs=True)
    assert response.status_code == 200, response.text
    return response.json()


async def last_note(flow, user):
    rows = await flow.db.notifications.find({"kind": "tournament_registration", "user_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(1)
    return rows[0]


async def last_mail(flow, user):
    rows = await flow.db.mail_jobs.find({"template_key": "registration_approved", "to": user["email"]}, {"_id": 0}).to_list(20)
    return rows[-1]


async def assert_review(flow, booked, order, *, reason, new_cents, billing_status):
    """Kein zweiter Auftrag, kein neuer Preis - ein Prüffall mit alt und neu, die Anmeldung trägt wieder den Beleg."""
    orders = await flow.db.billing_orders.find({"kind": "tournament", "user_id": order["user_id"]}, {"_id": 0}).to_list(5)
    assert [row["id"] for row in orders] == [order["id"]], "kein zweiter Auftrag"
    current = orders[0]
    assert current["status"] == "invoiced" and current["booking_change"] == reason and "booking_state" not in current
    changed = (await open_cases(flow, current)).get(REBOOKED)
    assert changed, "Finanzen bekommt einen Prüffall"
    assert changed["detail"]["reason"] == reason
    assert changed["detail"]["invoiced_cents"] == 1000 and changed["detail"]["new_total_cents"] == new_cents
    classified = await billing_orders.classify_due()
    assert classified["looked"] == 0, "nichts wird neu abgerechnet"

    reg = await flow.db.tournament_registrations.find_one({"id": booked["id"]}, {"_id": 0})
    assert reg["status"] in ("approved", "checked_in")
    assert reg["price_snapshot"]["hash"] == current["snapshot"]["hash"], "der Preis ist der des Belegs, kein neuer"
    assert reg["billing_status"] == billing_status
    assert reg["invoice_ref"] == current["invoice_ref"] and reg["payment_state"] == current["payment_state"]
    assert "invoice_kept" not in reg, "der Merker für die Nachricht wird nie gespeichert"
    return current


# ---------------------------------------------------------------- Selbst-Weg und Leitungsweg

@pytest.mark.asyncio
@pytest.mark.parametrize("how,billing_status", [("draft", "invoiced"), ("validated", "invoiced"), ("paid", "paid")])
@pytest.mark.parametrize("synced_between", [False, True])
async def test_selbst_abgemeldet_und_neu_angemeldet_mit_beleg_ergibt_einen_prueffall(flow, fake, how, billing_status, synced_between):
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake, how=how)
    await unregister(flow, cup, paula, booked)
    assert await registration_of(flow, cup, paula) is None, "die Abmeldung löscht die Turnier-Anmeldung"
    assert "cancelled_after_invoice" in await open_cases(flow, order)
    if synced_between:
        await billing_orders.sync_due()
    await raise_fee(flow, kassier, cup)

    again = await come_back(flow, cup, kassier, paula, booked, by_lead=False)
    assert again["id"] == booked["id"] and again["status"] == "approved", "dieselbe Anmeldung kommt zurück"
    assert again["price_snapshot"]["total_cents"] == 1000 and again.get("invoice_kept") is True
    await assert_review(flow, booked, order, reason=SELF_REASON, new_cents=1500, billing_status=billing_status)

    note = await last_note(flow, paula)
    assert note["title"].startswith("Du bist dabei") and KEPT_INVOICE in note["body"], "kein Betrag, aber der Hinweis auf die Rechnung"
    assert "schon eine Rechnung" in (await last_mail(flow, paula))["html"]

    flow.act_as(paula)
    own = next(r for r in (await flow.get(f"/api/tournaments/{cup['id']}/bracket")).json()["registrations"] if r.get("user_id") == paula["id"])
    assert own["price"]["total_cents"] == 1000 and own["price"]["billing_status"] == billing_status

    # Der nächste Abgleich ändert daran nichts: kein zweiter Beleg, der Prüffall bleibt offen.
    await billing_orders.sync_due()
    assert len(await orders_of(flow, paula)) == 1
    assert REBOOKED in await open_cases(flow, order)


@pytest.mark.asyncio
async def test_noch_kein_beleg_neue_anmeldung_mit_eigenem_auftrag(flow, fake):
    """Der Auftrag war noch nicht in Dolibarr: Er ist mit der Abmeldung zu, die neue Anmeldung hat ihren eigenen - nichts zu prüfen."""
    await connect(flow, **TERMS)
    kassier = await person(flow, "kassier", role="club_admin")
    cup = await tournament(flow, kassier, billing=FEE)
    paula = await person(flow, "paula")
    booked = (await register(flow, paula, cup["id"], accept_costs=True)).json()
    await unregister(flow, cup, paula, booked)
    again = await come_back(flow, cup, kassier, paula, booked, by_lead=False)

    assert again["id"] != booked["id"] and "invoice_kept" not in again
    assert [(row["status"], row["registration_id"]) for row in await orders_of(flow, paula)] == [("cancelled", booked["id"]), ("pending", again["id"])]
    assert await flow.db.billing_cases.count_documents({}) == 0
    assert KEPT_INVOICE not in (await last_note(flow, paula))["body"]


@pytest.mark.asyncio
@pytest.mark.parametrize("by_lead", [False, True])
async def test_zurueck_nach_storno_gilt_am_auftrag_wieder_als_gebucht(flow, fake, by_lead):
    """Der Auftrag vergisst den Storno, sobald die Person zurück ist: kein vorgemerkter Gutschrift-Entwurf mehr, eine Zahlung ist
    keine „Zahlung auf stornierte Buchung“, und die Summe des Turniers zählt die Buchung wieder."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake, credit_draft=True)
    await cancel(flow, cup, kassier, paula, booked, by_lead=by_lead)
    cancelled = await stored(flow, order)
    assert cancelled["booking_state"] == "cancelled" and cancelled.get("credit_note_due_at"), "Gutschrift-Entwurf ist vorgemerkt"

    back = await come_back(flow, cup, kassier, paula, booked, by_lead=by_lead)
    assert back["id"] == booked["id"] and back.get("invoice_kept") is True
    current = await assert_review(flow, booked, order, reason=LEAD_REASON if by_lead else SELF_REASON, new_cents=1000, billing_status="invoiced")
    assert "credit_note_due_at" not in current and current.get("booking_cancelled_at")
    assert [entry["state"] for entry in current["booking_events"]] == ["cancelled", "restored"]
    assert KEPT_INVOICE in (await last_note(flow, paula))["body"]

    fake.pay(order["invoice_id"])
    counts = await billing_orders.sync_due()
    assert counts["credit_drafts"] == 0, "keine Gutschrift für eine Buchung, die wieder gilt"
    cases = await open_cases(flow, order)
    # Der Beleg gilt in Dolibarr unverändert, der Preis ist derselbe (#2250): Beide Fälle erledigen sich von selbst.
    assert "paid_after_cancel" not in cases and REBOOKED not in cases and "cancelled_after_invoice" not in cases
    summary = await billing_orders.source_summary(flow.db, "tournament", cup["id"])
    assert summary["booked_cents"] == 1000 and summary["paid_cents"] == 1000


@pytest.mark.asyncio
async def test_leitung_bestaetigt_wieder_ohne_storno_kein_prueffall(flow, fake):
    """Gegenprobe: Ohne vorherigen Storno bleibt eine zweite Freigabe ohne Folgen - kein Prüffall, kein Hinweis."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake)
    await set_status(flow, kassier, cup, booked, "pending")
    back = await set_status(flow, kassier, cup, booked, "approved")
    assert "invoice_kept" not in back
    assert REBOOKED not in await open_cases(flow, order)
    assert len(await orders_of(flow, paula)) == 1
    assert KEPT_INVOICE not in (await last_note(flow, paula))["body"]


async def checkin_status(flow, lead, cup, registration, status):
    flow.act_as(lead)
    # Wie ``set_status``: auf einen Platz beschränkt, die Leitung bestätigt bewusst darüber hinaus (#2938).
    response = await flow.post(f"/api/tournaments/{cup['id']}/registrations/{registration['id']}/checkin",
                               json={"status": status, "allow_overbooking": True})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.asyncio
@pytest.mark.parametrize("no_show_via", ["status", "checkin"])
@pytest.mark.parametrize("back_via", ["status", "checkin"])
async def test_von_der_leitung_eingetragen_nicht_erschienen_dann_dabei_kein_startgeld(flow, fake, no_show_via, back_via):
    """Von der Turnierleitung eingetragen (ohne Startgeld, ohne Kostenübernahme), „nicht erschienen“, dann doch dabei: Die Rückkehr
    aus „nicht erschienen“ legt keine neue Rechnung an - auf keinem der beiden Wege."""
    await connect(flow, **TERMS)
    kassier = await person(flow, "kassier", role="club_admin")
    cup = await tournament(flow, kassier, billing=FEE)
    gast = await person(flow, "gast")
    flow.act_as(kassier)
    added = await flow.post(f"/api/tournaments/{cup['id']}/registrations", json={"user_id": gast["id"], "status": "approved"})
    assert added.status_code == 200, added.text
    reg = added.json()["registration"]
    assert "price_snapshot" not in reg
    if no_show_via == "status":
        await set_status(flow, kassier, cup, reg, "no_show")
    else:
        await checkin_status(flow, kassier, cup, reg, "no_show")
    if back_via == "status":
        back = await set_status(flow, kassier, cup, reg, "approved")
    else:
        back = await checkin_status(flow, kassier, cup, reg, "checked_in")
    assert back["status"] in ("approved", "checked_in") and "price_snapshot" not in back
    assert await flow.db.billing_orders.count_documents({}) == 0, "kein Auftrag für ein Startgeld, das es nie gab"
    assert "price_snapshot" not in await flow.db.tournament_registrations.find_one({"id": reg["id"]}, {"_id": 0})


@pytest.mark.asyncio
@pytest.mark.parametrize("start", ["waitlist", "pending", "rejected"])
async def test_check_in_dienst_bestaetigt_wie_der_weg_ueber_den_status(flow, fake, start):
    """Selbst angemeldet mit Kostenübernahme, noch ohne Preis (Warteliste, ausstehend, vor der Freigabe abgelehnt): Bestätigt der
    Check-in-Dienst, friert er das Startgeld ein und legt den Auftrag an - wie der Weg über den Status."""
    await connect(flow, **TERMS)
    kassier = await person(flow, "kassier", role="club_admin")
    cup = await tournament(flow, kassier, billing=FEE, max_participants=1)
    erste, paula = await person(flow, "erste"), await person(flow, "paula")
    assert (await register(flow, erste, cup["id"], accept_costs=True)).json()["status"] == "approved"
    waiting = (await register(flow, paula, cup["id"], accept_costs=True)).json()
    assert waiting["status"] == "waitlist"
    if start != "waitlist":
        await set_status(flow, kassier, cup, waiting, start)
    approved = await checkin_status(flow, kassier, cup, waiting, "approved")
    assert approved["price_snapshot"]["total_cents"] == 1000 and approved["billing_status"] == "pending"
    [order] = await orders_of(flow, paula)
    assert order["status"] == "pending" and order["registration_id"] == waiting["id"]


@pytest.mark.asyncio
async def test_selbst_angemeldet_abgelehnt_vor_der_freigabe_dann_bestaetigt_zahlt_startgeld(flow, fake):
    """Gegenstück: Wer selbst angemeldet und die Kosten übernommen hat, zahlt auch nach einer Ablehnung vor der Freigabe - die
    Freigabe danach friert das Startgeld ein wie sonst."""
    await connect(flow, **TERMS)
    kassier = await person(flow, "kassier", role="club_admin")
    cup = await tournament(flow, kassier, billing=FEE, max_participants=1)
    erste, paula = await person(flow, "erste"), await person(flow, "paula")
    assert (await register(flow, erste, cup["id"], accept_costs=True)).json()["status"] == "approved"
    waiting = (await register(flow, paula, cup["id"], accept_costs=True)).json()
    assert waiting["status"] == "waitlist" and "price_snapshot" not in waiting
    await set_status(flow, kassier, cup, waiting, "rejected")
    approved = await set_status(flow, kassier, cup, waiting, "approved")
    assert approved["price_snapshot"]["total_cents"] == 1000
    [order] = await orders_of(flow, paula)
    assert order["status"] == "pending" and order["registration_id"] == waiting["id"]


@pytest.mark.asyncio
@pytest.mark.parametrize("no_show_via", ["status", "checkin"])
@pytest.mark.parametrize("back_to", ["checked_in", "approved"])
async def test_nicht_erschienen_dann_doch_eingecheckt_gilt_wieder_als_gebucht(flow, fake, no_show_via, back_to):
    """„Nicht erschienen“ über den Status oder den Check-in-Dienst schließt den Auftrag; checkt der Check-in-Dienst die Person
    danach doch ein (oder setzt sie zurück), gilt die Buchung wieder - wie im Weg über den Status, ohne Gutschrift-Entwurf."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake, credit_draft=True)
    if no_show_via == "status":
        await set_status(flow, kassier, cup, booked, "no_show")
    else:
        await checkin_status(flow, kassier, cup, booked, "no_show")
    cancelled = await stored(flow, order)
    assert cancelled["booking_state"] == "cancelled" and cancelled.get("credit_note_due_at"), "Nicht erschienen schließt den Auftrag"

    back = await checkin_status(flow, kassier, cup, booked, back_to)
    assert back["status"] == back_to and back.get("invoice_kept") is True
    current = await assert_review(flow, booked, order, reason=LEAD_REASON, new_cents=1000, billing_status="invoiced")
    assert "credit_note_due_at" not in current
    assert (await billing_orders.sync_due())["credit_drafts"] == 0, "keine Gutschrift für eine Buchung, die wieder gilt"


@pytest.mark.asyncio
async def test_ersetzte_person_ist_nicht_erschienen_und_ihr_auftrag_schliesst(flow, fake):
    """Die Turnierleitung trägt einen Ersatz für Paula ein: Paula gilt als „nicht erschienen“, und ihr Startgeld-Auftrag schließt
    wie im Weg über den Status - mit Beleg als Storno samt Prüffall und vorgemerktem Gutschrift-Entwurf."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake, credit_draft=True)
    ersatz = await person(flow, "ersatz")
    flow.act_as(kassier)
    added = await flow.post(f"/api/tournaments/{cup['id']}/registrations",
                            json={"user_id": ersatz["id"], "status": "approved", "replace_registration_id": booked["id"]})
    assert added.status_code == 200, added.text
    assert (await flow.db.tournament_registrations.find_one({"id": booked["id"]}, {"_id": 0}))["status"] == "no_show"
    closed = await stored(flow, order)
    assert closed["booking_state"] == "cancelled" and closed["cancel_reason"] == "Anmeldung: no_show" and closed.get("credit_note_due_at")
    assert "cancelled_after_invoice" in await open_cases(flow, order)


# ---------------------------------------------------------------- Warteliste nach Abgleich

@pytest.mark.asyncio
@pytest.mark.parametrize("by_lead", [False, True])
async def test_warteliste_nach_abgleich_dann_nachgerueckt_ein_prueffall(flow, fake, by_lead):
    """Storno, der Abgleich setzt den Stand des Belegs, dann über die Warteliste zurück: Entscheidend ist die Buchung am Auftrag -
    beim Nachrücken bucht die Freigabe zurück, statt einen zweiten Auftrag anzulegen."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake, max_participants=1)
    if by_lead:
        await set_status(flow, kassier, cup, booked, "rejected")
        await billing_orders.sync_due()
        assert (await flow.db.tournament_registrations.find_one({"id": booked["id"]}, {"_id": 0}))["billing_status"] == "invoiced"
        await set_status(flow, kassier, cup, booked, "waitlist")
        await set_status(flow, kassier, cup, booked, "approved")
        reason = LEAD_REASON
    else:
        await unregister(flow, cup, paula, booked)
        otto = await person(flow, "otto")
        taken = (await register(flow, otto, cup["id"], accept_costs=True)).json()
        assert taken["status"] == "approved"
        await billing_orders.sync_due()
        waiting = await come_back(flow, cup, kassier, paula, booked, by_lead=False)
        assert waiting["id"] == booked["id"] and waiting["status"] == "waitlist" and "price_snapshot" not in waiting
        assert len(await orders_of(flow, paula)) == 1, "die Warteliste zahlt nichts"
        await unregister(flow, cup, otto, taken)
        reason = MOVED_UP_REASON
    await assert_review(flow, booked, order, reason=reason, new_cents=1000, billing_status="invoiced")
    note = await last_note(flow, paula)
    assert note["title"].startswith("Nachgerückt") and KEPT_INVOICE in note["body"]


@pytest.mark.asyncio
async def test_leitung_holt_selbst_zurueckgekehrte_von_der_warteliste_grund_selbst_neu_angemeldet(flow, fake):
    """Abgemeldet, selbst neu auf die Warteliste, die Turnierleitung bestätigt: Der Prüffall nennt den eigentlichen Grund - die
    Person hat sich nach dem Storno selbst neu angemeldet, die Leitung hat nichts reaktiviert."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake, max_participants=1)
    await unregister(flow, cup, paula, booked)
    otto = await person(flow, "otto")
    assert (await register(flow, otto, cup["id"], accept_costs=True)).json()["status"] == "approved"
    assert (await billing_orders.classify_due())["invoiced"] == 1, "Ottos eigener Beleg"
    waiting = await come_back(flow, cup, kassier, paula, booked, by_lead=False)
    assert waiting["id"] == booked["id"] and waiting["status"] == "waitlist"
    await set_status(flow, kassier, cup, waiting, "approved")
    await assert_review(flow, booked, order, reason=SELF_REASON, new_cents=1000, billing_status="invoiced")


# ---------------------------------------------------------------- Beleg gilt nicht mehr

@pytest.mark.asyncio
@pytest.mark.parametrize("by_lead", [False, True])
@pytest.mark.parametrize("settled", ["credited", "abandoned"])
async def test_voll_gutgeschriebener_oder_aufgegebener_beleg_zaehlt_nicht_mehr(flow, fake, settled, by_lead):
    """Der Beleg ist in Dolibarr voll gutgeschrieben oder aufgegeben: Er gilt nicht mehr. Wer zurückkommt, bekommt den aktuellen
    Preis mit eigenem Auftrag (und daraus einen neuen Beleg), keinen Prüffall und keinen Hinweis auf eine bestehende Rechnung."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake)
    await cancel(flow, cup, kassier, paula, booked, by_lead=by_lead)
    if settled == "credited":
        fake.credit(order["invoice_id"], 10)
    else:
        fake.abandon(order["invoice_id"])
    await billing_orders.sync_due()
    assert (await stored(flow, order))["payment_state"] == settled
    await raise_fee(flow, kassier, cup)

    back = await come_back(flow, cup, kassier, paula, booked, by_lead=by_lead)
    assert "invoice_kept" not in back
    orders = await orders_of(flow, paula)
    assert [(row["status"], row.get("booking_state"), row["total_cents"]) for row in orders] == [("invoiced", "cancelled", 1000), ("pending", None, 1500)]
    assert orders[1]["registration_id"] == back["id"]
    assert REBOOKED not in await open_cases(flow, orders[0])
    reg = await flow.db.tournament_registrations.find_one({"id": back["id"]}, {"_id": 0})
    assert reg["billing_status"] == "pending" and reg["price_snapshot"]["hash"] == orders[1]["snapshot"]["hash"]
    assert not reg.get("invoice_ref") and not reg.get("invoice_id"), "der alte Beleg steht nicht mehr an der Anmeldung"
    assert KEPT_INVOICE not in (await last_note(flow, paula))["body"]

    # Der Tagesabgleich liest den alten Beleg wieder - er gehört nicht mehr zur Anmeldung und wird nicht zurückgespiegelt.
    await flow.db.billing_orders.update_one({"id": order["id"]}, {"$set": {"synced_at": "2000-01-01T00:00:00+00:00"}})
    assert (await billing_orders.sync_due())["looked"] >= 1
    reg = await flow.db.tournament_registrations.find_one({"id": back["id"]}, {"_id": 0})
    assert reg["billing_status"] == "pending" and not reg.get("invoice_id") and not reg.get("payment_state")
    assert (await billing_orders.classify_due())["invoiced"] == 1, "der neue Auftrag wird ein neuer Beleg"


# ---------------------------------------------------------------- Gutschrift-Lauf mit Rückkehr

@pytest.mark.asyncio
@pytest.mark.parametrize("by_lead", [False, True])
async def test_rueckkehr_nach_dem_anlegen_der_gutschrift_wird_ein_prueffall(flow, fake, by_lead):
    """Der Gutschrift-Entwurf zur Abmeldung liegt schon in Dolibarr, dann kommt die Person zurück: Der Beleg gilt weiter, der
    Entwurf muss weg - der Fall „Gutschrift-Entwurf trotz Rückkehr“, der Storno-Fall erledigt sich."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake, credit_draft=True)
    await cancel(flow, cup, kassier, paula, booked, by_lead=by_lead)
    assert (await billing_orders.sync_due())["credit_drafts"] == 1
    await come_back(flow, cup, kassier, paula, booked, by_lead=by_lead)
    current = await stored(flow, order)
    assert "booking_state" not in current and current.get("credit_note_id")
    case = (await open_cases(flow, order)).get("credit_after_return")
    assert case and case["detail"]["credit_note_ref"] == current["credit_note_ref"]
    await assert_no_contradicting_credit_case(flow, order)


# ---------------------------------------------------------------- Mehrere Aufträge je Anmeldung

@pytest.mark.asyncio
async def test_abgleich_zwischen_auswahl_und_rueckbuchung_ergibt_neuen_auftrag(flow, fake, monkeypatch):
    """Die Neuanmeldung hat den Beleg als gültig gelesen und die Anmeldung zurückgeholt, da liest der Abgleich eine volle
    Gutschrift. Die Rückbuchung prüft im selben Zug - dieselbe Anmeldung hat dann zwei Aufträge, der alte bleibt beim alten Beleg."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake)
    await unregister(flow, cup, paula, booked)
    original = billing_orders.invoiced_order

    async def read_then_sync(db, **kwargs):
        found = await original(db, **kwargs)
        assert found, "beim Auswählen gilt der Beleg noch"
        fake.credit(order["invoice_id"], 10)
        await billing_orders.sync_due()
        return found

    monkeypatch.setattr(billing_orders, "invoiced_order", read_then_sync)
    back = await come_back(flow, cup, kassier, paula, booked, by_lead=False)
    monkeypatch.setattr(billing_orders, "invoiced_order", original)

    assert back["id"] == booked["id"] and "invoice_kept" not in back
    orders = await flow.db.billing_orders.find({"registration_id": booked["id"]}, {"_id": 0}).sort("created_at", 1).to_list(5)
    assert [(row["status"], row["total_cents"]) for row in orders] == [("invoiced", 1000), ("pending", 1000)]
    assert REBOOKED not in await open_cases(flow, order), "kein Prüffall zu einem Beleg, der nicht mehr gilt"
    reg = await flow.db.tournament_registrations.find_one({"id": booked["id"]}, {"_id": 0})
    assert reg["billing_status"] == "pending" and reg["price_snapshot"]["hash"] == orders[1]["snapshot"]["hash"]
    assert not reg.get("invoice_ref") and not reg.get("invoice_id")
    await flow.db.billing_orders.update_one({"id": order["id"]}, {"$set": {"synced_at": "2000-01-01T00:00:00+00:00"}})
    await billing_orders.sync_due()
    assert (await flow.db.tournament_registrations.find_one({"id": booked["id"]}, {"_id": 0}))["billing_status"] == "pending", \
        "der alte, gutgeschriebene Beleg spiegelt sich nicht zurück"


@pytest.mark.asyncio
@pytest.mark.parametrize("by_lead", [False, True])
async def test_zweiter_zyklus_rueckkehr_trifft_den_neuen_auftrag(flow, fake, by_lead):
    """Erster Beleg voll gutgeschrieben, zurück mit neuem Auftrag und neuem Beleg, wieder storniert, wieder zurück: Die Rückbuchung
    trifft den neuen Auftrag, der alte bleibt gutgeschrieben und storniert."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake)
    await cancel(flow, cup, kassier, paula, booked, by_lead=by_lead)
    fake.credit(order["invoice_id"], 10)
    await billing_orders.sync_due()
    second = await come_back(flow, cup, kassier, paula, booked, by_lead=by_lead)
    assert (await billing_orders.classify_due())["invoiced"] == 1
    newer = (await orders_of(flow, paula))[1]
    newer = await settle(flow, fake, newer, "validated")

    await cancel(flow, cup, kassier, paula, second, by_lead=by_lead)
    back = await come_back(flow, cup, kassier, paula, second, by_lead=by_lead)
    assert back["id"] == second["id"] and back.get("invoice_kept") is True
    orders = await orders_of(flow, paula)
    assert [row["id"] for row in orders] == [order["id"], newer["id"]], "kein dritter Auftrag"
    assert orders[0]["booking_state"] == "cancelled" and REBOOKED not in await open_cases(flow, orders[0])
    assert "booking_state" not in orders[1] and REBOOKED in await open_cases(flow, orders[1])
    reg = await flow.db.tournament_registrations.find_one({"id": back["id"]}, {"_id": 0})
    assert reg["price_snapshot"]["hash"] == orders[1]["snapshot"]["hash"] and reg["invoice_ref"] == orders[1]["invoice_ref"]


# ---------------------------------------------------------------- Teams

async def team_invoiced(flow, fake):
    """Die Teamleitung meldet das Team an (5 x 10 €), der Beleg ist freigegeben; die Co-Leitung darf das Team ebenfalls anmelden."""
    await connect(flow, **TERMS)
    kassier = await person(flow, "kassier", role="club_admin")
    cup = await tournament(flow, kassier, team_mode="team", team_size=5, billing=FEE)
    leader = await person(flow, "captain")
    co_leader = await person(flow, "vize")
    await flow.db.teams.insert_one({"id": "team-1", "name": "Lions", "tag": "TLS", "leader_id": leader["id"], "co_leader_ids": [co_leader["id"]],
                                    "member_ids": [leader["id"], co_leader["id"]]})
    booked = (await register(flow, leader, cup["id"], team_id="team-1", accept_costs=True)).json()
    assert booked["price_snapshot"]["total_cents"] == 5000
    assert (await billing_orders.classify_due())["invoiced"] == 1
    order = await settle(flow, fake, await order_of(flow, booked), "validated")
    return kassier, cup, leader, co_leader, booked, order


async def team_cup(flow, fake):
    kassier, cup, leader, co_leader, booked, order = await team_invoiced(flow, fake)
    await unregister(flow, cup, leader, booked)
    return cup, leader, co_leader, booked, order


@pytest.mark.asyncio
@pytest.mark.parametrize("reopened", [True, False])
async def test_grund_nach_weggenommener_ablehnung_selbst_neu_angemeldet(flow, fake, reopened):
    """Abgelehnt, die Teamleitung nimmt die Ablehnung weg und meldet selbst neu an, die Turnierleitung bestätigt: Der Prüffall
    nennt „Nach Storno selbst neu angemeldet“ (die Anmeldung behält ihr erstes ``created_at``, es zählt ``reopened_at``).
    Bestätigt die Leitung ohne Neuanmeldung wieder, bleibt es „Anmeldung wieder aktiviert“."""
    kassier, cup, leader, co_leader, booked, order = await team_invoiced(flow, fake)
    await set_status(flow, kassier, cup, booked, "rejected")
    if reopened:
        await unregister(flow, cup, leader, booked)
        again = (await register(flow, leader, cup["id"], team_id="team-1", accept_costs=True)).json()
        assert again["id"] == booked["id"] and again["status"] == "pending"
    await set_status(flow, kassier, cup, booked, "approved")
    assert (await stored(flow, order))["booking_change"] == (SELF_REASON if reopened else LEAD_REASON)


@pytest.mark.asyncio
async def test_team_leitung_co_leitung_leitung_bucht_auf_den_eigenen_beleg_zurueck(flow, fake):
    """Teamleitung (Beleg), abgelehnt und weggenommen, die Co-Leitung meldet neu an und bekommt ihren eigenen Beleg, wieder
    abgelehnt und weggenommen, die Teamleitung meldet erneut an und wird bestätigt: Sie wird auf ihren eigenen Beleg
    zurückgebucht, nicht auf den jüngeren der Co-Leitung. Dessen Buchung bleibt storniert und bekommt die Gutschrift."""
    kassier, cup, leader, co_leader, booked, order_l = await team_invoiced(flow, fake)
    await set_status(flow, kassier, cup, booked, "rejected")
    await unregister(flow, cup, leader, booked)
    again = (await register(flow, co_leader, cup["id"], team_id="team-1", accept_costs=True)).json()
    await set_status(flow, kassier, cup, again, "approved")
    assert (await billing_orders.classify_due())["invoiced"] == 1
    [order_c] = await orders_of(flow, co_leader)
    order_c = await settle(flow, fake, order_c, "validated")
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {"credit_note_draft_on_cancel": True}})
    await set_status(flow, kassier, cup, again, "rejected")
    await unregister(flow, cup, co_leader, again)

    third = (await register(flow, leader, cup["id"], team_id="team-1", accept_costs=True)).json()
    assert third["id"] == booked["id"] and third["status"] == "pending"
    back = await set_status(flow, kassier, cup, third, "approved")
    assert back.get("invoice_kept") is True
    assert [row["id"] for row in await orders_of(flow, leader)] == [order_l["id"]], "kein weiterer Auftrag für die Teamleitung"
    mine = await stored(flow, order_l)
    assert "booking_state" not in mine and REBOOKED in await open_cases(flow, mine)
    reg = await flow.db.tournament_registrations.find_one({"id": booked["id"]}, {"_id": 0})
    assert reg["price_snapshot"]["hash"] == mine["snapshot"]["hash"] and reg["invoice_ref"] == mine["invoice_ref"]
    assert reg["price_snapshot"]["recipient"]["user_id"] == leader["id"]

    theirs = await stored(flow, order_c)
    assert theirs["booking_state"] == "cancelled" and theirs.get("credit_note_due_at")
    assert REBOOKED not in await open_cases(flow, theirs)
    assert (await billing_orders.sync_due())["credit_drafts"] == 1
    assert (await stored(flow, order_c)).get("credit_note_id") and not (await stored(flow, order_l)).get("credit_note_id")
    reg = await flow.db.tournament_registrations.find_one({"id": booked["id"]}, {"_id": 0})
    assert reg["invoice_ref"] == mine["invoice_ref"], "der Abgleich spiegelt den Beleg der Co-Leitung nicht an die Anmeldung"


@pytest.mark.asyncio
@pytest.mark.parametrize("who", ["co_leader", "leader"])
async def test_team_nach_weggenommener_ablehnung_bucht_nur_dieselbe_zahlende_person_zurueck(flow, fake, who):
    """Abgelehnt, die Teamleitung nimmt die Ablehnung weg, das Team wird neu angemeldet (dieselbe Anmeldung kommt zur Prüfung) und
    die Turnierleitung bestätigt. Meldet die Co-Leitung neu an, zahlt sie selbst: eigener Auftrag, an ihrer Anmeldung kein fremder
    Preis, Empfänger oder Beleg - die Rechnung der Teamleitung bleibt storniert. Meldet die Teamleitung selbst neu an, gilt ihr Beleg."""
    kassier, cup, leader, co_leader, booked, order = await team_invoiced(flow, fake)
    await set_status(flow, kassier, cup, booked, "rejected")
    await unregister(flow, cup, leader, booked)   # nimmt die Ablehnung nur weg (#2113)
    payer = co_leader if who == "co_leader" else leader
    again = (await register(flow, payer, cup["id"], team_id="team-1", accept_costs=True)).json()
    assert again["id"] == booked["id"] and again["status"] == "pending"
    back = await set_status(flow, kassier, cup, again, "approved")

    if who == "leader":
        assert back.get("invoice_kept") is True and [row["id"] for row in await orders_of(flow, leader)] == [order["id"]]
        assert "booking_state" not in await stored(flow, order)
        return
    assert "invoice_kept" not in back
    assert back["price_snapshot"]["recipient"]["user_id"] == co_leader["id"]
    [own] = await orders_of(flow, co_leader)
    assert own["status"] == "pending" and own["registration_id"] == booked["id"] and own["total_cents"] == 5000
    old = await stored(flow, order)
    assert old["booking_state"] == "cancelled" and REBOOKED not in await open_cases(flow, old)
    reg = await flow.db.tournament_registrations.find_one({"id": booked["id"]}, {"_id": 0})
    assert reg["billing_status"] == "pending" and reg["price_snapshot"]["hash"] == own["snapshot"]["hash"]
    assert not reg.get("invoice_ref") and not reg.get("invoice_id"), "kein fremder Beleg an der Anmeldung"
    await flow.db.billing_orders.update_one({"id": order["id"]}, {"$set": {"synced_at": "2000-01-01T00:00:00+00:00"}})
    await billing_orders.sync_due()
    reg = await flow.db.tournament_registrations.find_one({"id": booked["id"]}, {"_id": 0})
    assert reg["billing_status"] == "pending" and not reg.get("invoice_ref"), "der Abgleich spiegelt die Rechnung der Teamleitung nicht"
    assert (await billing_orders.classify_due())["invoiced"] == 1, "die Co-Leitung bekommt ihre eigene Rechnung"


@pytest.mark.asyncio
async def test_team_dieselbe_teamleitung_meldet_neu_an_ein_prueffall(flow, fake):
    cup, leader, co_leader, booked, order = await team_cup(flow, fake)
    back = (await register(flow, leader, cup["id"], team_id="team-1", accept_costs=True)).json()
    assert back["id"] == booked["id"] and back.get("invoice_kept") is True
    assert [row["id"] for row in await orders_of(flow, leader)] == [order["id"]]
    current = await stored(flow, order)
    assert "booking_state" not in current and current["booking_change"] == SELF_REASON


@pytest.mark.asyncio
async def test_team_anderes_mitglied_meldet_neu_an_eigener_auftrag(flow, fake):
    """Die Co-Leitung meldet das Team neu an und übernimmt die Kosten selbst: Die Rechnung der Teamleitung geht nicht auf sie
    über - eigener Auftrag, der alte bleibt storniert (Gutschrift an die Teamleitung) und bekommt keinen Prüffall „geändert“."""
    cup, leader, co_leader, booked, order = await team_cup(flow, fake)
    back = (await register(flow, co_leader, cup["id"], team_id="team-1", accept_costs=True)).json()
    assert back["id"] != booked["id"] and "invoice_kept" not in back
    assert back["price_snapshot"]["recipient"]["user_id"] == co_leader["id"]
    [own] = await orders_of(flow, co_leader)
    assert own["status"] == "pending" and own["registration_id"] == back["id"]
    old = await stored(flow, order)
    assert old["booking_state"] == "cancelled"
    cases = await open_cases(flow, old)
    assert "cancelled_after_invoice" in cases and REBOOKED not in cases

    # Solo statt Team ist ebenfalls eine andere Anmeldung - die Teamleitung allein bekäme hier keinen Rückweg auf den Teambeleg.
    from services import tournament_fees
    assert await tournament_fees.returning_registration_id(flow.db, cup, payer_id=leader["id"], team_id=None) is None


# ---------------------------------------------------------------- Prüffall der Rückkehr (#2250)

async def reopened_after_rejection(flow, fake, how="validated"):
    """Der Weg aus dem Issue (#2250): Die Turnierleitung lehnt die Team-Anmeldung mit Beleg ab, die Teamleitung nimmt die Ablehnung
    weg und meldet neu an (``REOPEN_CLEARS`` nimmt Preis und Beleg von der Anmeldung), die Leitung bestätigt wieder."""
    kassier, cup, leader, co_leader, booked, order = await team_invoiced(flow, fake)
    if how == "paid":
        fake.pay(order["invoice_id"])
        await billing_orders.sync_due()
    await set_status(flow, kassier, cup, booked, "rejected")
    await unregister(flow, cup, leader, booked)
    again = (await register(flow, leader, cup["id"], team_id="team-1", accept_costs=True)).json()
    assert again["id"] == booked["id"] and again["status"] == "pending" and "price_snapshot" not in again
    back = await set_status(flow, kassier, cup, again, "approved")
    assert back.get("invoice_kept") is True
    return kassier, cup, leader, booked, await stored(flow, order)


@pytest.mark.asyncio
@pytest.mark.parametrize("how", ["validated", "paid"])
async def test_wieder_eroeffnete_anmeldung_mit_beleg_bekommt_den_prueffall_der_rueckkehr(flow, fake, how):
    """Wieder eröffnet, die Rechnung gibt es schon: Finanzen bekommt den Prüffall „Wieder angemeldet, Beleg gilt weiter“ mit dem,
    was in Dolibarr zu tun ist - nicht „Buchung nach dem Beleg geändert“, dessen Text eine Korrektur verlangt, obwohl der Beleg passt."""
    kassier, cup, leader, booked, order = await reopened_after_rejection(flow, fake, how)
    cases = await open_cases(flow, order)
    assert REBOOKED in cases and "changed_after_invoice" not in cases, sorted(cases)
    case = cases[REBOOKED]
    assert case["label"] == "Wieder angemeldet, Beleg gilt weiter"
    assert "nichts gutschreiben" in case["todo"] and "löschen, nicht freigeben" in case["todo"]
    assert case["detail"]["reason"] == SELF_REASON and case["detail"]["invoice_ref"] == order["invoice_ref"]
    assert case["detail"]["invoiced_cents"] == case["detail"]["new_total_cents"] == 5000 and case["detail"]["credited_cents"] == 0
    assert "cancelled_after_invoice" in cases, "bis Dolibarr bestätigt, steht der Storno-Fall noch da"

    flow.act_as(kassier)
    listed = [row for row in (await flow.get("/api/admin/finance/overview")).json()["cases"] if row["kind"] == REBOOKED]
    assert len(listed) == 1 and listed[0]["todo"] == case["todo"]


@pytest.mark.asyncio
@pytest.mark.parametrize("how", ["validated", "paid"])
async def test_beleg_gilt_in_dolibarr_weiter_der_abgleich_erledigt_beide_faelle(flow, fake, how):
    """Der Abgleich liest den Beleg unverändert (keine Gutschrift, kein Entwurf dazu, Betrag stimmt): Der Fall der Rückkehr und der
    Storno-Fall erledigen sich von selbst. In Dolibarr schreibt die Website dabei nichts."""
    kassier, cup, leader, booked, order = await reopened_after_rejection(flow, fake, how)
    before = {key: dict(row) for key, row in fake.core_invoices.items()}
    await billing_orders.sync_due()
    cases = {case["kind"]: case for case in await billing_cases.cases_for_order(flow.db, order["id"])}
    assert cases[REBOOKED]["status"] == "resolved" and cases[REBOOKED]["auto"] is True
    assert "gilt in Dolibarr unverändert weiter" in cases[REBOOKED]["resolution"]
    assert cases["cancelled_after_invoice"]["status"] == "resolved" and "wieder angemeldet" in cases["cancelled_after_invoice"]["resolution"]
    assert {key: dict(row) for key, row in fake.core_invoices.items()} == before, "kein Beleg und keine Gutschrift in Dolibarr angelegt oder geändert"

    # Der nächste Abgleich öffnet nichts neu - der Beleg ist derselbe.
    await billing_orders.sync_due(full=True)
    assert await open_cases(flow, order) == {}


@pytest.mark.asyncio
async def test_gutschrift_nach_der_rueckkehr_oeffnet_den_fall_wieder_erledigt_bleibt_er_zu(flow, fake):
    """Nach der Rückkehr legt jemand in Dolibarr trotzdem eine Gutschrift an (etwa nach dem alten Storno-Fall): Buchung und Beleg
    laufen auseinander, der Fall öffnet sich wieder und nennt den Betrag. Von Hand erledigt, kommt er beim nächsten Abgleich nicht
    wieder (#2664) - erst eine weitere Gutschrift öffnet einen neuen."""
    kassier, cup, leader, booked, order = await reopened_after_rejection(flow, fake)
    await billing_orders.sync_due()
    assert await open_cases(flow, order) == {}

    fake.credit(order["invoice_id"], 20, at=later(60))
    await billing_orders.sync_due()
    case = (await open_cases(flow, order)).get(REBOOKED)
    assert case and case["detail"]["credited_cents"] == 2000 and case["detail"]["reason"] == "Nach der Rückkehr in Dolibarr gutgeschrieben"

    flow.act_as(kassier)
    done = await flow.post(f"/api/admin/finance/cases/{case['id']}/resolve", json={"reason": "Teilgutschrift so vereinbart"})
    assert done.status_code == 200, done.text
    await billing_orders.sync_due(full=True)
    assert REBOOKED not in await open_cases(flow, order), "erledigt ist erledigt"

    fake.credit(order["invoice_id"], 10, at=later(120))
    await billing_orders.sync_due(full=True)
    again = (await open_cases(flow, order)).get(REBOOKED)
    assert again and again["id"] != case["id"] and again["detail"]["credited_cents"] == 3000


@pytest.mark.asyncio
async def test_anderer_preis_bleibt_offen_bis_die_finanzverwaltung_entscheidet(flow, fake):
    """Das Startgeld ist seit dem Beleg gestiegen: Ob nachberechnet wird, entscheidet die Finanzverwaltung - der Abgleich erledigt
    den Fall nicht, auch wenn der Beleg unverändert gilt."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake)
    await unregister(flow, cup, paula, booked)
    await raise_fee(flow, kassier, cup)
    await come_back(flow, cup, kassier, paula, booked, by_lead=False)
    await billing_orders.sync_due(full=True)
    cases = await open_cases(flow, order)
    case = cases.get(REBOOKED)
    assert case and case["detail"]["invoiced_cents"] == 1000 and case["detail"]["new_total_cents"] == 1500
    # Der Beleg gilt aber unverändert: „Storniert, Beleg existiert“ (gutschreiben, erstatten) widerspräche dem - er ist erledigt.
    assert "cancelled_after_invoice" not in cases, sorted(cases)


@pytest.mark.asyncio
async def test_geloeschter_gutschrift_entwurf_erledigt_den_fall_trotz_rueckkehr(flow, fake):
    """Der Gutschrift-Entwurf der Website lag schon in Dolibarr, die Person kam zurück: Löscht die Finanzverwaltung den Entwurf, erledigt
    der Abgleich „Gutschrift-Entwurf trotz Rückkehr“ und danach den Fall der Rückkehr von selbst. Solange der Entwurf da ist, nicht."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake, credit_draft=True)
    await unregister(flow, cup, paula, booked)
    assert (await billing_orders.sync_due())["credit_drafts"] == 1
    await come_back(flow, cup, kassier, paula, booked, by_lead=False)
    await billing_orders.sync_due(full=True)
    cases = await open_cases(flow, order)
    assert "credit_after_return" in cases and REBOOKED in cases, "der Entwurf liegt noch da"

    fake.remove((await stored(flow, order))["credit_note_id"])
    await billing_orders.sync_due(full=True)
    assert await open_cases(flow, order) == {}
    resolved = {case["kind"]: case for case in await billing_cases.cases_for_order(flow.db, order["id"])}
    assert "gelöscht" in resolved["credit_after_return"]["resolution"] and resolved["credit_after_return"]["auto"] is True


@pytest.mark.asyncio
async def test_erneuter_storno_erledigt_den_fall_der_rueckkehr(flow, fake):
    """Wieder dabei, dann wieder abgemeldet: „Wieder angemeldet“ stimmt nicht mehr - es gilt wieder „Storniert, Beleg existiert“."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake)
    await unregister(flow, cup, paula, booked)
    await raise_fee(flow, kassier, cup)
    back = await come_back(flow, cup, kassier, paula, booked, by_lead=False)
    assert REBOOKED in await open_cases(flow, order)
    await unregister(flow, cup, paula, back)
    cases = await open_cases(flow, order)
    assert REBOOKED not in cases and "cancelled_after_invoice" in cases


@pytest.mark.asyncio
async def test_ohne_beleg_kein_fall_der_rueckkehr(flow, fake):
    """Gegenprobe: Ohne Beleg (Auftrag noch nicht in Dolibarr) gibt es nichts zu prüfen - wie bisher."""
    await connect(flow, **TERMS)
    kassier = await person(flow, "kassier", role="club_admin")
    cup = await tournament(flow, kassier, team_mode="team", team_size=5, billing=FEE)
    leader = await person(flow, "captain")
    await flow.db.teams.insert_one({"id": "team-1", "name": "Lions", "tag": "TLS", "leader_id": leader["id"], "member_ids": [leader["id"]]})
    booked = (await register(flow, leader, cup["id"], team_id="team-1", accept_costs=True)).json()
    await set_status(flow, kassier, cup, booked, "rejected")
    await unregister(flow, cup, leader, booked)
    again = (await register(flow, leader, cup["id"], team_id="team-1", accept_costs=True)).json()
    back = await set_status(flow, kassier, cup, again, "approved")
    assert "invoice_kept" not in back
    assert await flow.db.billing_cases.count_documents({}) == 0
    assert sorted(row["status"] for row in await orders_of(flow, leader)) == ["cancelled", "pending"]


# ---------------------------------------------------------------- Review #2250: Zahlungen, Altdaten, gelöschter Entwurf, Rennen

@pytest.mark.asyncio
async def test_zahlung_waehrend_storno_dann_rueckkehr_die_zahlung_gilt_fuer_den_beleg(flow, fake):
    """Storniert, dann kommt Geld („Zahlung auf stornierte Buchung“: erstatten), dann ist die Person zum selben Preis zurück: Das Geld
    gehört zum gültigen Beleg, der Fall ist erledigt. Ein erneuter Storno setzt den Stand neu - für dasselbe Geld kommt kein neuer
    Fall (#2664)."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake)
    await unregister(flow, cup, paula, booked)
    fake.pay(order["invoice_id"])
    await billing_orders.sync_due(full=True)
    assert "paid_after_cancel" in await open_cases(flow, order)

    back = await come_back(flow, cup, kassier, paula, booked, by_lead=False)
    await billing_orders.sync_due()
    assert await open_cases(flow, order) == {}
    paid = next(case for case in await billing_cases.cases_for_order(flow.db, order["id"]) if case["kind"] == "paid_after_cancel")
    assert paid["auto"] is True and "wieder angemeldet" in paid["resolution"] and paid["detail"]["paid_cents"] == 1000

    await unregister(flow, cup, paula, back)
    assert (await stored(flow, order))["paid_cents_at_cancel"] == 1000
    await billing_orders.sync_due(full=True)
    cases = await open_cases(flow, order)
    assert "paid_after_cancel" not in cases and "cancelled_after_invoice" in cases


@pytest.mark.asyncio
@pytest.mark.parametrize("dated", [True, False])
async def test_altdaten_gutschrift_vor_der_rueckkehr_oeffnet_keinen_fall(flow, fake, dated):
    """Altdaten (Rückkehr vor dem Deploy, der Fall hieß „Buchung nach dem Beleg geändert“): Eine Teilgutschrift von vor der Rückkehr
    ist keine „nach der Rückkehr“. Ohne Datum aus Dolibarr öffnet sie ohne einen schon bestehenden Fall der Rückkehr keinen neuen."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake)
    await unregister(flow, cup, paula, booked)
    fake.credit(order["invoice_id"], 4, at=later(-3600) if dated else 0)
    await billing_orders.sync_due(full=True)
    await come_back(flow, cup, kassier, paula, booked, by_lead=False)
    await flow.db.billing_cases.update_many({"order_id": order["id"], "kind": REBOOKED}, {"$set": {"kind": "changed_after_invoice"}})
    await flow.db.billing_orders.update_one({"id": order["id"]}, {"$unset": {"resync_due_at": ""}})
    await billing_orders.sync_due(full=True)
    assert REBOOKED not in await open_cases(flow, order)


@pytest.mark.asyncio
async def test_gutschrift_ohne_datum_zaehlt_wenn_es_den_fall_der_rueckkehr_schon_gibt(flow, fake):
    """Gegenstück: Gibt es den Fall der Rückkehr schon (hier vom Abgleich erledigt), öffnet eine Gutschrift ohne Datum ihn wieder."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake)
    await unregister(flow, cup, paula, booked)
    await come_back(flow, cup, kassier, paula, booked, by_lead=False)
    await billing_orders.sync_due()
    assert await open_cases(flow, order) == {}
    fake.credit(order["invoice_id"], 4, at=0)
    await billing_orders.sync_due(full=True)
    assert (await open_cases(flow, order)).get(REBOOKED)["detail"]["credited_cents"] == 400


@pytest.mark.asyncio
@pytest.mark.parametrize("dearer", [False, True])
async def test_entwurf_nach_der_rueckkehr_geloescht(flow, fake, dearer):
    """Der Entwurf wird nach der Rückkehr in Dolibarr gelöscht: Beim selben Preis ist der Fall der Rückkehr damit erledigt, die Notiz am
    Auftrag sagt nichts vom Preis. Bei anderem Preis bleibt er offen - „Preis prüfen“."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake, how="draft")
    await unregister(flow, cup, paula, booked)
    if dearer:
        await raise_fee(flow, kassier, cup)
    await come_back(flow, cup, kassier, paula, booked, by_lead=False)
    fake.remove(order["invoice_id"])
    await billing_orders.sync_due()
    held = await stored(flow, order)
    assert held["status"] == "held"
    cases = await open_cases(flow, order)
    if dearer:
        assert REBOOKED in cases and "Preis prüfen" in held["note"]
    else:
        assert cases == {} and "Preis prüfen" not in held["note"]


@pytest.mark.asyncio
async def test_rueckkehr_waehrend_des_lesens_bleibt_zum_nachlesen_vorgemerkt(flow, fake, monkeypatch):
    """Rennen: Während der Abgleich den Beleg liest, kommt eine (weitere) Rückkehr dazu und merkt den Auftrag neu vor. Das Ende des
    Abgleichs nimmt diese neuere Vormerkung nicht weg - der nächste Abgleich liest noch einmal."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake, how="paid")
    await unregister(flow, cup, paula, booked)
    await come_back(flow, cup, kassier, paula, booked, by_lead=False)
    original_mark = dolibarr_billing._mark_invoiced
    newer = (datetime.now(timezone.utc) + timedelta(seconds=5)).isoformat()

    async def returned_while_reading(*args, **kwargs):
        await flow.db.billing_orders.update_one({"id": order["id"]}, {"$set": {"resync_due_at": newer}})
        return await original_mark(*args, **kwargs)

    monkeypatch.setattr(dolibarr_billing, "_mark_invoiced", returned_while_reading)
    await billing_orders.sync_due()
    monkeypatch.setattr(dolibarr_billing, "_mark_invoiced", original_mark)
    assert (await stored(flow, order)).get("resync_due_at") == newer, "die neuere Vormerkung bleibt"
    await flow.db.billing_orders.update_one({"id": order["id"]}, {"$set": {"resync_due_at": "2000-01-01T00:00:00+00:00"}})
    await billing_orders.sync_due()
    assert "resync_due_at" not in await stored(flow, order), "danach gelesen - erledigt"


@pytest.mark.asyncio
async def test_storno_waehrend_des_abgleichs_laesst_den_storno_fall_offen(flow, fake, monkeypatch):
    """Rennen: Der Abgleich hat die Buchung als zurück gelesen, da storniert die Person erneut. Direkt vor dem Schließen liest er die
    Buchung frisch - „Storniert, Beleg existiert“ bleibt offen."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake)
    await unregister(flow, cup, paula, booked)
    back = await come_back(flow, cup, kassier, paula, booked, by_lead=False)
    original = dolibarr_billing._review_rebooked

    async def cancelled_meanwhile(db, order_row, state, booking, paid_now):
        await billing_orders.cancel_orders_for(db, kind="tournament", registration_id=back["id"], reason="Abmeldung")
        return await original(db, order_row, state, booking, paid_now)

    monkeypatch.setattr(dolibarr_billing, "_review_rebooked", cancelled_meanwhile)
    await billing_orders.sync_due()
    assert "cancelled_after_invoice" in await open_cases(flow, order)


@pytest.mark.asyncio
async def test_gutschriften_nicht_lesbar_ist_ein_lesefehler_kein_verschwundener_beleg(flow, fake, monkeypatch):
    """Ein 404 ohne Dolibarr-Fehlertext (die Seite eines Proxys) bei den Gutschriften ist kein „keine Gutschriften“: Der Abgleich endet
    mit einem Lesefehler am Auftrag, öffnet kein „Beleg nicht mehr in Dolibarr“ und erledigt nichts auf diesen Stand hin."""
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake)
    await unregister(flow, cup, paula, booked)
    await come_back(flow, cup, kassier, paula, booked, by_lead=False)
    original = dolibarr_client.DolibarrClient._get

    async def proxy_404(self, path, params=None, *args, **kwargs):
        if path == "/invoices" and "fk_facture_source" in str((params or {}).get("sqlfilters")):
            raise dolibarr_client.DolibarrError("not_found", 404)
        return await original(self, path, params, *args, **kwargs)

    monkeypatch.setattr(dolibarr_client.DolibarrClient, "_get", proxy_404)
    counts = await billing_orders.sync_due()
    assert counts["errors"] == 1 and counts["cases"] == 0
    row = await stored(flow, order)
    assert row["sync_error"] == "not_found" and row.get("resync_due_at"), "Lesefehler sichtbar, weiter zum Nachlesen vorgemerkt"
    cases = await open_cases(flow, order)
    assert "invoice_gone" not in cases and REBOOKED in cases and "cancelled_after_invoice" in cases


@pytest.mark.asyncio
async def test_keine_gutschriften_sagt_dolibarr_mit_fehlertext(flow, fake):
    """Dolibarr selbst antwortet auf „keine Gutschrift gefunden“ mit 404 und Fehlertext - das bleibt eine leere Liste. Ohne Text nicht."""
    await connect(flow, **TERMS)
    client = dolibarr_client.DolibarrClient(await dolibarr_client.load_settings(flow.db))

    async def dolibarr_404(path, params=None, *args, **kwargs):
        raise dolibarr_client.DolibarrError("not_found", 404, {"error": {"code": 404, "message": "No invoice found"}})

    async def proxy_404(path, params=None, *args, **kwargs):
        raise dolibarr_client.DolibarrError("not_found", 404)

    client._get = dolibarr_404
    assert await client.credit_notes_of(7) == []
    client._get = proxy_404
    with pytest.raises(dolibarr_client.DolibarrError):
        await client.credit_notes_of(7)


# ---------------------------------------------------------------- Discord

@pytest.mark.asyncio
async def test_discord_nennt_nach_der_rueckbuchung_keinen_betrag(flow, fake):
    kassier, cup, paula, booked, order = await booked_with_invoice(flow, fake)
    await flow.db.platform_links.insert_one({"id": "l-paula", "user_id": paula["id"], "platform": "discord", "external_id": DISCORD_ID, "handle": "paula"})
    await unregister(flow, cup, paula, booked)

    reply = await discord_registration.handle_button(flow.db, DISCORD_ID, f"tls:reg:tournament:{cup['id']}")
    text = reply.get("content") or ""
    assert "angemeldet" in text and "Startgeld:" not in text and "10,00" not in text
    assert KEPT_INVOICE in text, "kein Betrag, aber der Hinweis auf die bestehende Rechnung"
    assert [row["id"] for row in await orders_of(flow, paula)] == [order["id"]]
    assert REBOOKED in await open_cases(flow, order)


# ---------------------------------------------------------------- Texte

def test_bestaetigung_nennt_die_bestehende_rechnung_nur_nach_einer_rueckbuchung():
    cup = {"title": "Herbst-Cup"}
    kept = {"status": "approved", "billing_status": "invoiced", "invoice_kept": True}
    message = registration_message(cup, "approved", registration=kept)
    assert KEPT_INVOICE in message["body"] and KEPT_INVOICE in message["detail"]
    moved = registration_message(cup, "approved", "waitlist", registration=kept)
    assert moved["title"].startswith("Nachgerückt") and KEPT_INVOICE in moved["body"]
    for registration in ({"status": "approved", "billing_status": "invoiced"}, {**kept, "billing_status": "pending"}, None):
        assert KEPT_INVOICE not in registration_message(cup, "approved", registration=registration)["body"]
