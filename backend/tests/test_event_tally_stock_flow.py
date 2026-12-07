"""Getränke-Strichliste mit Bestand aus dem Dolibarr-Lager (#2655).

Entscheidungen von Fabian (30.11.2026):
- Quelle ist das Lager im Dolibarr des Vereins. Jeder Strich bucht eine Lagerbewegung (−1), Zurücknehmen bucht zurück (+1) -
  über eine Ausgangs-Warteschlange: der Strich zählt sofort, ein Job bucht genau einmal (Kennung des Strichs als
  ``inventorycode``), auch bei verlorener Antwort, doppeltem Joblauf oder Wiederholung.
- Bei 0: am Terminal und am Handy gesperrt („Ausverkauft“), nur einer bekommt das letzte Stück; die Verwaltung trägt trotzdem
  nach. Terminal/Handy zeigen ab 5 „Nur noch X“, die Verwaltung genau.
- Ohne Lager oder ohne Schreibzugriff: wie bisher, ohne Bestand - mit Grund in der Verwaltung. Fehlt nur ein Recht, wird
  trotzdem vorgemerkt (Review): ohne Anzeige und Sperre, „Erneut senden“ holt alles nach.

Dolibarr ist der Fake, nie echt. Die Uhr steht (jeder Aufruf eine Sekunde weiter).
"""
import asyncio
import pathlib
import sys
from datetime import timedelta

import httpx
import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_event_tally_flow import (  # noqa: E402,F401
    START, Clock, admin, connect, fake, handle_of, own_mark, setup_event, terminal, terminal_mark, terminal_revoke,
)
from flow_harness import make_flow  # noqa: E402
from services import event_registration, event_tally, event_tally_stock  # noqa: E402

BAR = 7


@pytest.fixture
def clock(monkeypatch):
    instance = Clock(START)
    monkeypatch.setattr(event_tally, "now_utc", instance)
    # Anmeldung und Strichliste lesen dieselbe Uhr - sonst schließt der echte Kalender die Anmeldung (#2672).
    monkeypatch.setattr(event_registration, "now_utc", instance)
    monkeypatch.setattr(event_tally_stock, "now_utc", instance)
    return instance


@pytest_asyncio.fixture
async def flow(clock):
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def ready(flow, fake, *, qty=10, warehouse=True):
    """Dolibarr verbunden mit Schreibzugriff, Lager „Bar“ mit ``qty`` Bier, Strichliste an, Bier aus Dolibarr, Terminal."""
    await connect(flow)
    fake.add_warehouse(BAR, "Bar")
    fake.add_warehouse(8, "Altes Lager", status="0")
    fake.stock[(31, BAR)] = qty
    leitung, event, people = await setup_event(flow)
    flow.act_as(leitung)
    assert (await flow.put(f"/api/admin/events/{event['id']}/tally", json={"enabled": True})).status_code == 200
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 31})
    assert response.status_code == 200, response.text
    bier = next(drink for drink in response.json()["drinks"] if drink["product_id"] == 31)
    if warehouse:
        response = await flow.put(f"/api/admin/events/{event['id']}/tally/warehouse", json={"warehouse_id": BAR})
        assert response.status_code == 200, response.text
    term = await terminal(flow, leitung, event)
    return leitung, event, people, bier, term


async def terminal_drinks(flow, event, term):
    flow.act_as(None)
    response = await flow.get(f"/api/events/{event['id']}/tally/terminal", params={"key": term["token"]})
    assert response.status_code == 200, response.text
    return {drink["id"]: drink for drink in response.json()["drinks"]}


async def moves(flow, **query):
    return await flow.db.event_tally_stock_moves.find(query, {"_id": 0}).sort([("created_at", 1)]).to_list(100)


async def push(flow):
    return await event_tally_stock.push(flow.db)


def booked(fake):
    return [(row["qty"], row["inventorycode"]) for row in fake.stock_movements]


# --------------------------------------------------------------------------- ohne Lager wie bisher
@pytest.mark.asyncio
async def test_without_a_warehouse_the_tally_works_as_before(flow, fake):
    leitung, event, people, bier, term = await ready(flow, fake, warehouse=False)
    drinks = await terminal_drinks(flow, event, term)
    assert drinks[bier["id"]] == {"id": bier["id"], "name": "Bier 0,5", "price_cents": 350, "image_url": None}, \
        "alte Antwortform: keine Bestandsfelder ohne Lager"
    assert (await terminal_mark(flow, event, term["token"], people["paula"], bier)).status_code == 200
    assert await moves(flow) == [] and not fake.stock_movements
    view = await admin(flow, leitung, event)
    assert view["stock"]["active"] is False and view["stock"]["reason"] == "no_warehouse"
    assert "Lager" in view["stock"]["reason_text"] and "stock" not in view["drinks"][0]


@pytest.mark.asyncio
async def test_the_warehouses_come_from_dolibarr_and_closed_ones_are_left_out(flow, fake):
    leitung, event, _people, bier, _term = await ready(flow, fake, warehouse=False)
    flow.act_as(leitung)
    data = (await flow.get(f"/api/admin/events/{event['id']}/tally/warehouses")).json()
    assert data["available"] is True and [(row["id"], row["label"]) for row in data["warehouses"]] == [(BAR, "Bar")]
    assert (await flow.put(f"/api/admin/events/{event['id']}/tally/warehouse", json={"warehouse_id": 8})).status_code == 400
    response = await flow.put(f"/api/admin/events/{event['id']}/tally/warehouse", json={"warehouse_id": BAR})
    assert response.status_code == 200, response.text
    view = response.json()
    assert view["stock"]["active"] is True and view["stock"]["warehouse_label"] == "Bar"
    drink = next(row for row in view["drinks"] if row["id"] == bier["id"])
    assert drink["stock"]["qty"] == 10 and drink["stock"]["available"] == 10 and drink["stock"]["pending"] == 0
    assert await flow.db.audit_logs.find_one({"action": "event.tally.warehouse"})
    # Wieder ohne Lager: wie bisher.
    response = await flow.put(f"/api/admin/events/{event['id']}/tally/warehouse", json={"warehouse_id": None})
    assert response.json()["stock"]["reason"] == "no_warehouse"


# --------------------------------------------------------------------------- genau einmal
@pytest.mark.asyncio
async def test_a_mark_books_minus_one_and_revoking_books_plus_one_exactly_once(flow, fake, clock):
    leitung, event, people, bier, term = await ready(flow, fake)
    response = await terminal_mark(flow, event, term["token"], people["paula"], bier)
    assert response.status_code == 200, response.text
    mark_id = response.json()["mark"]["id"]
    assert not fake.stock_movements, "das Terminal wartet nie auf Dolibarr - gebucht wird im Job"
    [out] = await moves(flow)
    assert out["state"] == "pending" and out["qty"] == -1 and out["mark_id"] == mark_id and out["warehouse_id"] == BAR
    # Zwei Jobläufe gleichzeitig und danach noch einer: genau eine Bewegung.
    await asyncio.gather(push(flow), push(flow))
    await push(flow)
    assert booked(fake) == [("-1", f"LSW-STRICH-{mark_id}")] and fake.stock_of(31, BAR) == 9
    [out] = await moves(flow)
    assert out["state"] == "done" and out["dolibarr_id"]
    assert "paula" not in str(fake.stock_movements).lower(), "keine Namen in Dolibarr"
    # Zurücknehmen am Terminal bucht zurück - genau einmal.
    assert (await terminal_revoke(flow, event, term["token"], mark_id)).status_code == 200
    await asyncio.gather(push(flow), push(flow))
    await push(flow)
    assert booked(fake) == [("-1", f"LSW-STRICH-{mark_id}"), ("1", f"LSW-STRICH-{mark_id}-ZURUECK")]
    assert fake.stock_of(31, BAR) == 10
    # Ein zweites Zurücknehmen ändert nichts.
    await terminal_revoke(flow, event, term["token"], mark_id)
    await push(flow)
    assert len(fake.stock_movements) == 2 and len(await moves(flow)) == 2


@pytest.mark.asyncio
async def test_a_lost_answer_is_checked_and_not_booked_twice(flow, fake, clock):
    _leitung, event, people, bier, term = await ready(flow, fake)
    mark_id = (await terminal_mark(flow, event, term["token"], people["paula"], bier)).json()["mark"]["id"]
    fake.lose_stock_responses = 1
    await push(flow)
    [out] = await moves(flow)
    assert out["state"] == "pending" and out["attempts"] == 1, "unklar, ob gebucht - kommt wieder dran"
    assert len(fake.stock_movements) == 1
    clock.moment += timedelta(minutes=15)
    await push(flow)
    [out] = await moves(flow)
    assert out["state"] == "done" and booked(fake) == [("-1", f"LSW-STRICH-{mark_id}")], "nachgesehen statt neu gebucht"


def lookup_answer(fake, variant):
    """Das Nachsehen (``GET /stockmovements``) antwortet unklar - die Bewegung ist in Dolibarr aber da."""
    original = fake._stock_core

    def patched(request, path, params, body):
        response = original(request, path, params, body)
        if not (path == "/stockmovements" and request.method == "GET"):
            return response
        if variant == "proxy_404":
            return httpx.Response(404, text="<html>Not Found</html>")
        rows = response.json() if response.status_code == 200 else []
        if variant == "no_inventorycode":
            return httpx.Response(200, json=[{key: value for key, value in row.items() if key != "inventorycode"} for row in rows])
        if variant == "other_code":
            # Der Filter wurde nicht angewandt: Dolibarr liefert irgendwelche Bewegungen.
            return httpx.Response(200, json=[{"id": "1", "inventorycode": "INV-ANDERS"}])
        return httpx.Response(200, json={"rows": rows})   # not_a_list

    fake._stock_core = patched


@pytest.mark.asyncio
@pytest.mark.parametrize("variant", ["no_inventorycode", "proxy_404", "other_code", "not_a_list"])
async def test_an_unclear_lookup_never_books_a_second_time(flow, fake, clock, variant):
    """Review: Ein 404 ohne Dolibarr-Fehlertext (Proxy), Zeilen ohne bzw. mit fremdem Code oder eine Antwort ohne Liste heißen
    nicht „nicht gebucht“ - die Buchung bleibt stehen und ist sichtbar fehlgeschlagen, nie doppelt."""
    _leitung, event, people, bier, term = await ready(flow, fake)
    mark_id = (await terminal_mark(flow, event, term["token"], people["paula"], bier)).json()["mark"]["id"]
    fake.lose_stock_responses = 1
    await push(flow)
    lookup_answer(fake, variant)
    for _ in range(event_tally_stock.AUTO_TRIES + 1):
        clock.moment += timedelta(minutes=15)
        await push(flow)
    assert booked(fake) == [("-1", f"LSW-STRICH-{mark_id}")], "nie ein zweites Mal gebucht"
    [out] = await moves(flow)
    assert out["state"] == "failed" and "doppelt" in out["error_text"] and f"LSW-STRICH-{mark_id}" in out["error_text"]


@pytest.mark.asyncio
@pytest.mark.parametrize("message", [
    "Error when create stock movement : Fehler, Sie versuchen eine Lagerbewegung ohne Chargen-/Seriennummer für Produkt 'BIER' vorzunehmen",
    "Error when create stock movement : Error, trying to make a stock movement without lot/serial information, on product 'BIER'",
    "Error when create stock movement : ErrorTryToMakeMoveOnProductRequiringBatchData",
])
async def test_a_product_requiring_a_lot_gets_its_own_text(flow, fake, clock, message):
    _leitung, event, people, bier, term = await ready(flow, fake)
    await terminal_mark(flow, event, term["token"], people["paula"], bier)
    original = fake._stock_core

    def lot_required(request, path, params, body):
        if path == "/stockmovements" and request.method == "POST":
            return httpx.Response(503, json={"error": {"code": 503, "message": message}})
        return original(request, path, params, body)

    fake._stock_core = lot_required
    await push(flow)
    [out] = await moves(flow)
    assert out["state"] == "failed" and "Charge" in out["error_text"] and "zu wenig Bestand" not in out["error_text"]


@pytest.mark.asyncio
async def test_a_failing_movement_list_while_checking_gets_its_own_text(flow, fake, clock):
    _leitung, event, people, bier, term = await ready(flow, fake)
    await terminal_mark(flow, event, term["token"], people["paula"], bier)
    fake.lose_stock_responses = 1
    await push(flow)
    original = fake._stock_core

    def list_broken(request, path, params, body):
        if path == "/stockmovements" and request.method == "GET":
            return httpx.Response(503, json={"error": {"code": 503, "message": "Error when retrieve stock movement list : Unknown column"}})
        return original(request, path, params, body)

    fake._stock_core = list_broken
    clock.moment += timedelta(minutes=15)
    await push(flow)
    [out] = await moves(flow)
    assert out["state"] == "pending" and "auflisten" in out["error_text"] and "zu wenig Bestand" not in out["error_text"]
    assert len(fake.stock_movements) == 1, "bis das Nachsehen klappt, wird nicht gesendet"


@pytest.mark.asyncio
async def test_an_empty_lookup_from_dolibarr_still_means_not_booked(flow, fake, clock):
    """Dolibarr (ab 20) antwortet auf eine leere Liste mit ``[]``, ältere mit 404 und Fehlertext - beides heißt: nicht da."""
    _leitung, event, people, bier, term = await ready(flow, fake)
    await terminal_mark(flow, event, term["token"], people["paula"], bier)
    fake.unreachable = True
    await push(flow)
    fake.unreachable = False
    original = fake._stock_core

    def empty_list(request, path, params, body):
        response = original(request, path, params, body)
        if path == "/stockmovements" and request.method == "GET" and response.status_code == 404:
            return httpx.Response(200, json=[])
        return response

    fake._stock_core = empty_list
    clock.moment += timedelta(minutes=15)
    await push(flow)
    assert len(fake.stock_movements) == 1 and (await moves(flow))[0]["state"] == "done"


@pytest.mark.asyncio
async def test_a_proxy_404_is_never_read_as_sold_out(flow, fake, clock):
    """Review: Ein 404 ohne Dolibarr-Fehlertext (Proxy, falsche Adresse) ist kein Bestand 0 - der alte Stand bleibt."""
    leitung, event, _people, bier, term = await ready(flow, fake)
    stock_path_failing(fake, 31, httpx.Response(404, text="<html>Not Found</html>"))
    await event_tally_stock.refresh(flow.db, event["id"])
    drink = (await terminal_drinks(flow, event, term))[bier["id"]]
    assert drink.get("sold_out") is False
    assert (await admin(flow, leitung, event))["drinks"][0]["stock"]["qty"] == 10


@pytest.mark.asyncio
@pytest.mark.parametrize("answer", ["no_stock_404", "empty_list"])
async def test_no_stock_row_in_dolibarr_reads_as_zero(flow, fake, clock, answer):
    """Dolibarr löscht die Lagerzeile, sobald der Stand 0 ist: ältere Versionen antworten dann 404 „No stock found“, ab 20
    ``{"stock_warehouses": []}``. Beides ist 0 - ausverkauft."""
    leitung, event, _people, bier, term = await ready(flow, fake)
    if answer == "no_stock_404":
        del fake.stock[(31, BAR)]
    else:
        stock_path_failing(fake, 31, httpx.Response(200, json={"stock_warehouses": []}))
    await event_tally_stock.refresh(flow.db, event["id"])
    assert (await terminal_drinks(flow, event, term))[bier["id"]]["sold_out"] is True


@pytest.mark.asyncio
async def test_a_crashed_run_is_taken_over_after_the_lease(flow, fake, clock):
    _leitung, event, people, bier, term = await ready(flow, fake)
    await terminal_mark(flow, event, term["token"], people["paula"], bier)
    [out] = await moves(flow)
    # Ein Lauf hat die Buchung übernommen und ist danach abgestürzt.
    await flow.db.event_tally_stock_moves.update_one({"id": out["id"]}, {"$set": {
        "state": "sending", "attempts": 1, "lease_until": (clock.moment + timedelta(seconds=30)).isoformat(), "claim": "weg"}})
    await push(flow)
    assert not fake.stock_movements, "die Übernahme gilt noch - nicht dazwischenfunken"
    clock.moment += timedelta(minutes=5)
    await push(flow)
    assert len(fake.stock_movements) == 1 and (await moves(flow))[0]["state"] == "done"


@pytest.mark.asyncio
async def test_while_dolibarr_is_down_the_mark_counts_and_is_booked_later(flow, fake, clock):
    leitung, event, people, bier, term = await ready(flow, fake)
    fake.unreachable = True
    response = await terminal_mark(flow, event, term["token"], people["paula"], bier)
    assert response.status_code == 200, "der Strich zählt trotzdem"
    await push(flow)
    [out] = await moves(flow)
    assert out["state"] == "pending" and out["error_kind"] in ("timeout", "unavailable")
    view = await admin(flow, leitung, event)
    assert view["stock"]["pending"] == 1 and view["drinks"][0]["stock"]["available"] == 9, "Anzeige: Dolibarr minus Offenes"
    assert (await terminal_drinks(flow, event, term))[bier["id"]]["stock_left"] is None
    fake.unreachable = False
    clock.moment += timedelta(minutes=15)
    await push(flow)
    assert len(fake.stock_movements) == 1 and fake.stock_of(31, BAR) == 9
    view = await admin(flow, leitung, event)
    assert view["stock"]["pending"] == 0 and view["drinks"][0]["stock"]["available"] == 9


def posts_fail_with(fake, error):
    """Nur das Buchen scheitert am Netz - Lesen geht."""
    original = fake._stock_core
    posts = []

    def patched(request, path, params, body):
        if path == "/stockmovements" and request.method == "POST":
            posts.append(body)
            raise error(request)
        return original(request, path, params, body)

    fake._stock_core = patched
    return posts


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [
    lambda request: httpx.ConnectTimeout("weg", request=request),
    lambda request: httpx.ConnectError("Connection refused", request=request),
    lambda request: httpx.ReadTimeout("langsam", request=request),
], ids=["timeout", "refused", "read_timeout"])
async def test_the_first_network_error_ends_the_run(flow, fake, clock, error):
    """Review: Nach dem ersten Netzfehler hört der Lauf auf (wie bei den Teilnahmen) - nicht 200 Zeilen lang in dieselbe
    Wand. Die übrigen Zeilen bleiben unberührt und kommen im nächsten Lauf dran."""
    _leitung, event, people, bier, term = await ready(flow, fake)
    for who in ("paula", "max", "lena"):
        await terminal_mark(flow, event, term["token"], people[who], bier)
    posts = posts_fail_with(fake, error)
    counts = await push(flow)
    assert len(posts) == 1 and counts["waiting"] == 1 and counts["stopped"]
    assert sorted(row["attempts"] for row in await moves(flow)) == [0, 0, 1]


@pytest.mark.asyncio
async def test_a_refusal_from_dolibarr_does_not_end_the_run(flow, fake, clock):
    """Eine Ablehnung (503 mit Dolibarr-Text, z. B. zu wenig Bestand) gilt nur für diese Zeile - die nächste kommt dran."""
    leitung, event, people, bier, term = await ready(flow, fake, qty=0)
    flow.act_as(leitung)
    for who in ("paula", "max"):
        await flow.post(f"/api/admin/events/{event['id']}/tally/guests/user:{people[who]['id']}/marks", json={"drink_id": bier["id"]})
    counts = await push(flow)
    assert counts["failed"] == 2 and not counts["stopped"]


@pytest.mark.asyncio
async def test_after_a_network_stop_the_job_still_reads_the_stock(flow, fake, clock):
    """Die Notbremse beendet nur das Buchen - das Nachlesen des Lagerstands im selben Job läuft trotzdem."""
    leitung, event, people, bier, term = await ready(flow, fake)
    await terminal_mark(flow, event, term["token"], people["paula"], bier)
    posts_fail_with(fake, lambda request: httpx.ConnectTimeout("weg", request=request))
    fake.stock[(31, BAR)] = 40
    clock.moment += timedelta(minutes=2)
    result = await event_tally.stock_job(flow.db)
    assert result["stopped"] and result["read"] == 1
    assert (await admin(flow, leitung, event))["drinks"][0]["stock"]["qty"] == 40


@pytest.mark.asyncio
async def test_open_moves_of_another_dolibarr_installation_are_never_sent(flow, fake, clock):
    """Jede Buchung trägt die Kennung der Dolibarr-Installation (``instance_key``, wie die anderen Dolibarr-Sammlungen).
    Wird die Anbindung auf eine andere Installation umgestellt, gehen offene Buchungen nie dorthin - sie stehen als
    fehlgeschlagen mit Klartext da, auch nach „Erneut senden“."""
    leitung, event, people, bier, term = await ready(flow, fake)
    await terminal_mark(flow, event, term["token"], people["paula"], bier)
    [out] = await moves(flow)
    assert out["instance"] == "verein:1"
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {"instance": "zweites-dolibarr"}})
    await push(flow)
    [out] = await moves(flow)
    assert out["state"] == "failed" and "anderen Dolibarr" in out["error_text"] and not fake.stock_movements
    flow.act_as(leitung)
    await flow.post(f"/api/admin/events/{event['id']}/tally/stock/resend")
    [out] = await moves(flow)
    assert out["state"] == "failed" and not fake.stock_movements


# --------------------------------------------------------------------------- Abgleich Strich ↔ Buchung
async def crash_before_queue(flow, mark_id):
    """So sieht es aus, wenn der Prozess zwischen Strich und ``queue_mark`` stirbt: der Strich ist gespeichert (mit Plan
    und offenem Vermerk), seine Abbuchung fehlt."""
    await flow.db.event_tally_stock_moves.delete_many({"mark_id": mark_id})
    await flow.db.event_tally_marks.update_one({"id": mark_id}, {"$set": {"stock_out_open": True}})


@pytest.fixture
def motor_to_list(monkeypatch):
    """``to_list(n)`` wie Motor: höchstens ``n`` Zeilen (mongomock_motor gibt sonst alle zurück)."""
    import mongomock_motor

    original = mongomock_motor.AsyncCursor.to_list

    async def to_list(self, length=None, *args, **kwargs):
        rows = await original(self)
        return rows if length is None else rows[:length]

    monkeypatch.setattr(mongomock_motor.AsyncCursor, "to_list", to_list)


@pytest.mark.asyncio
async def test_a_mark_whose_move_was_lost_is_queued_by_the_job(flow, fake, clock):
    """Review: Strich und Buchung werden nicht gemeinsam geschrieben. Stirbt der Prozess dazwischen, holt der Job die
    Abbuchung nach - der Strich trägt dafür seinen Plan (Lager, Produkt, Installation)."""
    _leitung, event, people, bier, term = await ready(flow, fake)
    mark_id = (await terminal_mark(flow, event, term["token"], people["paula"], bier)).json()["mark"]["id"]
    await crash_before_queue(flow, mark_id)
    result = await event_tally.stock_job(flow.db)
    assert result["reconciled"] == {"queued": 0, "revoked": 0}, "ganz frische Striche lässt der Abgleich in Ruhe"
    clock.moment += timedelta(minutes=2)
    result = await event_tally.stock_job(flow.db)
    assert result["reconciled"]["queued"] == 1
    assert booked(fake) == [("-1", f"LSW-STRICH-{mark_id}")] and fake.stock_of(31, BAR) == 9
    # Noch ein Lauf: nichts doppelt.
    clock.moment += timedelta(minutes=2)
    result = await event_tally.stock_job(flow.db)
    assert result["reconciled"] == {"queued": 0, "revoked": 0} and len(fake.stock_movements) == 1


@pytest.mark.asyncio
async def test_a_revoke_whose_counter_move_was_lost_is_queued_by_the_job(flow, fake, clock, monkeypatch):
    _leitung, event, people, bier, term = await ready(flow, fake)
    mark_id = (await terminal_mark(flow, event, term["token"], people["paula"], bier)).json()["mark"]["id"]
    await push(flow)
    assert fake.stock_of(31, BAR) == 9

    async def crashed(*_args, **_kwargs):
        return None   # „abgestürzt“ nach dem Zurücknehmen, vor queue_revoke

    with monkeypatch.context() as patch:
        patch.setattr(event_tally_stock, "queue_revoke", crashed)
        assert (await terminal_revoke(flow, event, term["token"], mark_id)).status_code == 200
    clock.moment += timedelta(minutes=2)
    result = await event_tally.stock_job(flow.db)
    assert result["reconciled"]["revoked"] == 1
    await push(flow)
    assert booked(fake) == [("-1", f"LSW-STRICH-{mark_id}"), ("1", f"LSW-STRICH-{mark_id}-ZURUECK")]
    assert fake.stock_of(31, BAR) == 10
    for _ in range(2):
        clock.moment += timedelta(minutes=2)
        result = await event_tally.stock_job(flow.db)
        assert result["reconciled"] == {"queued": 0, "revoked": 0}
    assert len(fake.stock_movements) == 2


@pytest.mark.asyncio
async def test_the_reconciliation_leaves_finished_and_old_marks_alone(flow, fake, clock):
    """Idempotent und begrenzt: vollständig vorgemerkte Striche (auch fehlgeschlagene Rücknahmen) bleiben, wie sie sind;
    Striche älter als das Zeitfenster werden gar nicht durchsucht."""
    leitung, event, people, bier, term = await ready(flow, fake, qty=0)
    flow.act_as(leitung)
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/guests/user:{people['lena']['id']}/marks", json={"drink_id": bier["id"]})
    assert response.status_code == 200, response.text
    await push(flow)
    [out] = await moves(flow)
    assert out["state"] == "failed", "zu wenig Bestand in Dolibarr"
    # Zurücknehmen (vollständig vorgemerkt): danach darf der Abgleich nichts mehr ändern - kein ewiges Zurücksetzen.
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/marks/{out['mark_id']}/revoke", json={"reason": "Irrtum"})
    assert response.status_code == 200, response.text
    before = {row["id"]: (row["state"], row["attempts"], row["mark_revoked"]) for row in await moves(flow)}
    clock.moment += timedelta(minutes=2)
    for _ in range(2):
        assert (await event_tally_stock.reconcile(flow.db)) == {"queued": 0, "revoked": 0}
    after = {row["id"]: (row["state"], row["attempts"], row["mark_revoked"]) for row in await moves(flow)}
    assert after == before, "nichts angefasst"
    # Ein Strich ohne Buchung, aber älter als das Zeitfenster: wird nicht mehr durchsucht.
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/guests/user:{people['max']['id']}/marks", json={"drink_id": bier["id"]})
    assert response.status_code == 200, response.text
    mark_id = (await flow.db.event_tally_marks.find_one({"guest_key": f"user:{people['max']['id']}"}))["id"]
    await crash_before_queue(flow, mark_id)
    clock.moment += event_tally_stock.RECONCILE_WINDOW + timedelta(minutes=1)
    assert (await event_tally_stock.reconcile(flow.db)) == {"queued": 0, "revoked": 0}
    assert not await moves(flow, mark_id=mark_id)


@pytest.mark.asyncio
async def test_the_reconciliation_finds_a_newer_lost_move_behind_many_finished_marks(flow, fake, clock, monkeypatch, motor_to_list):
    """Nachprüfung (M1): mehr Striche im Fenster als ``RECONCILE_BATCH`` - ein neuerer Strich ohne Abbuchung wird trotzdem
    gleich gefunden. Der Abgleich liest nur Striche, deren Buchung noch nicht vorgemerkt ist, nicht die ältesten erledigten."""
    _leitung, event, people, bier, term = await ready(flow, fake, qty=50)
    monkeypatch.setattr(event_tally_stock, "RECONCILE_BATCH", 3)
    ids = [(await terminal_mark(flow, event, term["token"], people[who], bier)).json()["mark"]["id"]
           for who in ("paula", "max", "lena", "paula")]
    await push(flow)
    await crash_before_queue(flow, ids[-1])
    clock.moment += timedelta(minutes=2)
    assert (await event_tally_stock.reconcile(flow.db))["queued"] == 1
    assert len(await moves(flow, mark_id=ids[-1])) == 1


@pytest.mark.asyncio
async def test_a_revoke_while_the_reconciliation_runs_queues_no_extra_moves(flow, fake, clock, monkeypatch):
    """Nachprüfung (N1): wird der Strich zwischen dem Lesen und dem Vormerken des Abgleichs zurückgenommen, merkt der
    Abgleich nichts vor - keine −1 und +1 für nichts."""
    leitung, event, people, bier, term = await ready(flow, fake)
    mark_id = (await terminal_mark(flow, event, term["token"], people["paula"], bier)).json()["mark"]["id"]
    await crash_before_queue(flow, mark_id)
    clock.moment += timedelta(minutes=2)
    original = event_tally_stock._open_marks

    async def revoke_after_reading(*args, **kwargs):
        rows = await original(*args, **kwargs)
        if rows and not await flow.db.event_tally_marks.find_one({"id": mark_id, "revoked_at": {"$ne": None}}):
            flow.act_as(leitung)
            response = await flow.post(f"/api/admin/events/{event['id']}/tally/marks/{mark_id}/revoke", json={"reason": "Irrtum"})
            assert response.status_code == 200, response.text
        return rows

    monkeypatch.setattr(event_tally_stock, "_open_marks", revoke_after_reading)
    for _ in range(3):
        await event_tally.stock_job(flow.db)
        clock.moment += timedelta(minutes=2)
    assert not fake.stock_movements and fake.stock_of(31, BAR) == 10
    assert all(row["state"] == "cancelled" for row in await moves(flow))
    mark = await flow.db.event_tally_marks.find_one({"id": mark_id})
    assert "stock_out_open" not in mark and "stock_back_open" not in mark, "nichts bleibt offen liegen"


@pytest.mark.asyncio
async def test_a_revoke_inside_the_reconciliation_still_nets_to_zero(flow, fake, clock, monkeypatch):
    """Nachprüfung (Probe p1): kommt die Rücknahme erst während des Vormerkens, gleicht der nächste Lauf aus - netto 0."""
    leitung, event, people, bier, term = await ready(flow, fake)
    await flow.db.event_tally_stock_moves.create_index([("mark_id", 1), ("direction", 1)], unique=True)
    mark_id = (await terminal_mark(flow, event, term["token"], people["paula"], bier)).json()["mark"]["id"]
    await crash_before_queue(flow, mark_id)
    clock.moment += timedelta(minutes=2)
    original = event_tally_stock.queue_mark

    async def racing(db, ev, mark, plan):
        flow.act_as(leitung)
        response = await flow.post(f"/api/admin/events/{event['id']}/tally/marks/{mark['id']}/revoke", json={"reason": "Irrtum"})
        assert response.status_code == 200, response.text
        await original(db, ev, mark, plan)

    with monkeypatch.context() as patch:
        patch.setattr(event_tally_stock, "queue_mark", racing)
        await event_tally.stock_job(flow.db)
    for _ in range(3):
        clock.moment += timedelta(minutes=2)
        await event_tally.stock_job(flow.db)
    assert fake.stock_of(31, BAR) == 10, "zurückgenommener Strich hinterlässt netto nichts"
    mark = await flow.db.event_tally_marks.find_one({"id": mark_id})
    assert "stock_out_open" not in mark and "stock_back_open" not in mark


@pytest.mark.asyncio
async def test_queueing_twice_keeps_one_move(flow, fake, clock):
    """Kommt der Abgleich dem Strich zuvor (langsamer Prozess), scheitert das spätere Vormerken nicht."""
    _leitung, event, people, bier, term = await ready(flow, fake)
    # Der eindeutige Index aus database.init_indexes (mongomock legt ihn sonst nicht an; gegen MongoDB gibt es ihn schon).
    await flow.db.event_tally_stock_moves.create_index([("mark_id", 1), ("direction", 1)], unique=True)
    await terminal_mark(flow, event, term["token"], people["paula"], bier)
    [mark] = await flow.db.event_tally_marks.find({"event_id": event["id"]}, {"_id": 0}).to_list(5)
    await event_tally_stock.queue_mark(flow.db, event, mark, mark["stock_plan"])
    assert len(await moves(flow)) == 1


@pytest.mark.asyncio
async def test_revoking_a_mark_that_was_never_booked_books_nothing(flow, fake):
    _leitung, event, people, bier, term = await ready(flow, fake)
    mark_id = (await terminal_mark(flow, event, term["token"], people["paula"], bier)).json()["mark"]["id"]
    await terminal_revoke(flow, event, term["token"], mark_id)
    await push(flow)
    assert not fake.stock_movements
    [out] = await moves(flow)
    assert out["state"] == "cancelled", "beide aus der Warteschlange - kein Zurückbuchen"


@pytest.mark.asyncio
async def test_revoking_after_an_unclear_attempt_checks_first(flow, fake, clock):
    _leitung, event, people, bier, term = await ready(flow, fake)
    mark_id = (await terminal_mark(flow, event, term["token"], people["paula"], bier)).json()["mark"]["id"]
    fake.unreachable = True
    await push(flow)
    fake.unreachable = False
    await terminal_revoke(flow, event, term["token"], mark_id)
    clock.moment += timedelta(minutes=15)
    await push(flow)
    await push(flow)
    assert not fake.stock_movements, "nie angekommen: nachgesehen, nichts gebucht, nichts zurückgebucht"
    assert {row["direction"]: row["state"] for row in await moves(flow)} == {"out": "cancelled", "back": "cancelled"}


# --------------------------------------------------------------------------- ausverkauft
@pytest.mark.asyncio
async def test_only_one_gets_the_last_piece_and_the_admin_can_still_add(flow, fake):
    leitung, event, people, bier, term = await ready(flow, fake, qty=1)
    paula, max_ = await handle_of(flow, event, people["paula"]), await handle_of(flow, event, people["max"])
    responses = await asyncio.gather(terminal_mark(flow, event, term["token"], people["paula"], bier, handle=paula),
                                     terminal_mark(flow, event, term["token"], people["max"], bier, handle=max_))
    assert sorted(response.status_code for response in responses) == [200, 409]
    refused = next(response for response in responses if response.status_code == 409)
    assert "ausverkauft" in refused.json()["detail"].lower()
    drink = (await terminal_drinks(flow, event, term))[bier["id"]]
    assert drink["sold_out"] is True and drink["stock_left"] == 0
    response = await own_mark(flow, people["lena"], event, bier)
    assert response.status_code == 409 and "ausverkauft" in response.json()["detail"].lower()
    flow.act_as(people["lena"])
    page = (await flow.get(f"/api/events/{event['id']}/tally")).json()
    assert page["drinks"][0]["sold_out"] is True
    # Die Verwaltung trägt trotzdem nach (doch noch eine Kiste da).
    flow.act_as(leitung)
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/guests/user:{people['lena']['id']}/marks", json={"drink_id": bier["id"]})
    assert response.status_code == 200, response.text
    view = await admin(flow, leitung, event)
    assert view["drinks"][0]["stock"]["available"] == -1 and view["drinks"][0]["stock"]["pending"] == 2
    assert len(await moves(flow)) == 2


@pytest.mark.asyncio
async def test_dolibarr_refusing_a_booking_is_shown_and_can_be_sent_again(flow, fake):
    leitung, event, people, bier, term = await ready(flow, fake, qty=0)
    flow.act_as(leitung)
    await flow.post(f"/api/admin/events/{event['id']}/tally/guests/user:{people['lena']['id']}/marks", json={"drink_id": bier["id"]})
    await push(flow)
    [out] = await moves(flow)
    assert out["state"] == "failed" and "Bestand" in out["error_text"]
    view = await admin(flow, leitung, event)
    assert view["stock"]["failed"] == 1 and view["stock"]["moves"][0]["state"] == "failed"
    assert view["stock"]["moves"][0]["drink_name"] == "Bier 0,5"
    overview = (await flow.get("/api/admin/tallies")).json()["events"][0]
    assert overview["stock_failed"] == 1
    # Die Kiste wird in Dolibarr eingebucht - erneut senden.
    fake.stock[(31, BAR)] = 24
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/stock/resend")
    assert response.status_code == 200, response.text
    assert response.json()["stock"]["failed"] == 0 and fake.stock_of(31, BAR) == 23
    assert len(fake.stock_movements) == 1


@pytest.mark.asyncio
async def test_only_from_five_on_the_terminal_shows_how_many_are_left(flow, fake):
    _leitung, event, people, bier, term = await ready(flow, fake, qty=6)
    drink = (await terminal_drinks(flow, event, term))[bier["id"]]
    assert drink["sold_out"] is False and drink["stock_left"] is None, "bei 6 keine Zahl"
    await terminal_mark(flow, event, term["token"], people["paula"], bier)
    drink = (await terminal_drinks(flow, event, term))[bier["id"]]
    assert drink["stock_left"] == 5 and drink["sold_out"] is False


# --------------------------------------------------------------------------- ohne Recht oder Schreibzugriff
@pytest.mark.asyncio
async def test_without_the_right_to_read_stock_it_works_as_before_with_a_reason(flow, fake):
    leitung, event, people, bier, term = await ready(flow, fake, warehouse=False)
    fake.stock_read_right = False
    flow.act_as(leitung)
    data = (await flow.get(f"/api/admin/events/{event['id']}/tally/warehouses")).json()
    assert data["available"] is False and "Lager" in data["reason_text"]
    assert (await flow.put(f"/api/admin/events/{event['id']}/tally/warehouse", json={"warehouse_id": BAR})).status_code == 409


@pytest.mark.asyncio
async def test_without_the_right_to_book_marks_are_still_queued_and_resend_books_all(flow, fake):
    """Entscheidung (Review): ohne Recht werden die Striche trotzdem vorgemerkt - nur Sperre bei 0 und Bestandsanzeige
    fallen weg. Die Buchungen scheitern sichtbar, „Erneut senden“ holt alle nach, sobald das Recht da ist."""
    leitung, event, people, bier, term = await ready(flow, fake)
    fake.stock_write_right = False
    await terminal_mark(flow, event, term["token"], people["paula"], bier)
    await push(flow)
    [out] = await moves(flow)
    assert out["state"] == "failed"
    view = await admin(flow, leitung, event)
    assert view["stock"]["active"] is False and "Warenlager erstellen/bearbeiten" in view["stock"]["reason_text"]
    assert "vorgemerkt" in view["stock"]["reason_text"] and "Erneut senden" in view["stock"]["reason_text"]
    assert "sold_out" not in (await terminal_drinks(flow, event, term))[bier["id"]]
    await terminal_mark(flow, event, term["token"], people["max"], bier)
    assert len(await moves(flow)) == 2, "auch ohne Recht vorgemerkt"
    await push(flow)
    assert {row["state"] for row in await moves(flow)} == {"failed"}, "scheitert sichtbar"
    # Recht nachgetragen: erneut senden bucht alle und schaltet den Bestand wieder ein.
    fake.stock_write_right = True
    flow.act_as(leitung)
    view = (await flow.post(f"/api/admin/events/{event['id']}/tally/stock/resend")).json()
    assert view["stock"]["active"] is True and view["stock"]["failed"] == 0
    assert len(fake.stock_movements) == 2 and fake.stock_of(31, BAR) == 8, "Lager stimmt mit den Strichen überein"


@pytest.mark.asyncio
async def test_without_the_right_to_read_marks_are_queued_without_the_sold_out_lock(flow, fake):
    leitung, event, people, bier, term = await ready(flow, fake, qty=0)
    await flow.db.event_tallies.update_one({"event_id": event["id"]}, {"$set": {"stock_issue": "read_forbidden"}})
    response = await terminal_mark(flow, event, term["token"], people["paula"], bier)
    assert response.status_code == 200, "ohne Lesen keine Sperre bei 0"
    assert [row["state"] for row in await moves(flow)] == ["pending"], "trotzdem vorgemerkt"
    view = await admin(flow, leitung, event)
    assert "vorgemerkt" in view["stock"]["reason_text"]


@pytest.mark.asyncio
async def test_with_writing_switched_off_it_works_as_before_with_a_reason(flow, fake):
    leitung, event, people, bier, term = await ready(flow, fake)
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {"write_enabled": False}})
    view = await admin(flow, leitung, event)
    assert view["stock"]["active"] is False and view["stock"]["reason"] == "no_write"
    assert "sold_out" not in (await terminal_drinks(flow, event, term))[bier["id"]]
    await terminal_mark(flow, event, term["token"], people["paula"], bier)
    assert await moves(flow) == []


@pytest.mark.asyncio
async def test_refresh_reads_the_stock_again(flow, fake):
    leitung, event, _people, bier, _term = await ready(flow, fake)
    fake.stock[(31, BAR)] = 30
    flow.act_as(leitung)
    view = (await flow.post(f"/api/admin/events/{event['id']}/tally/stock/refresh")).json()
    assert view["drinks"][0]["stock"]["qty"] == 30 and view["stock"]["read_at"]
    # Gelesen wird nur über die festen Wege - Produkte, Kategorien, Dateien, Lager.
    assert all(path.startswith(("/products", "/categories", "/documents", "/warehouses")) for path, _params in fake.calls)


async def add_spritzer(flow, leitung, event):
    flow.act_as(leitung)
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 32})
    assert response.status_code == 200, response.text
    return next(drink for drink in response.json()["drinks"] if drink["product_id"] == 32)


def stock_path_failing(fake, product_id, response):
    """Nur der Lagerstand dieses einen Produkts scheitert (``response``: Antwort oder Ausnahme)."""
    original = fake._stock_core

    def patched(request, path, params, body):
        if path == f"/products/{product_id}/stock":
            if isinstance(response, Exception):
                raise response
            return response
        return original(request, path, params, body)

    fake._stock_core = patched


@pytest.mark.asyncio
@pytest.mark.parametrize("broken", ["deleted", "server_error"])
async def test_one_broken_product_does_not_stop_reading_the_others(flow, fake, clock, broken):
    """Review: ein gelöschtes Produkt (404) oder ein 5xx bei einem Getränk bricht das Lesen nicht ab - die anderen
    Getränke bekommen ihren neuen Stand, das kaputte behält den alten."""
    leitung, event, _people, _bier, _term = await ready(flow, fake)
    fake.stock[(32, BAR)] = 5
    await add_spritzer(flow, leitung, event)
    await event_tally_stock.refresh(flow.db, event["id"])
    if broken == "deleted":
        del fake.products[31]
    else:
        stock_path_failing(fake, 31, httpx.Response(500, json={"error": {"code": 500, "message": "kaputt"}}))
    fake.stock[(32, BAR)] = 50
    await event_tally_stock.refresh(flow.db, event["id"])
    doc = await flow.db.event_tallies.find_one({"event_id": event["id"]})
    assert doc["stock_levels"][f"{BAR}:32"]["qty"] == 50, "Nachschub für das zweite Getränk gelesen"
    assert doc["stock_levels"][f"{BAR}:31"]["qty"] == 10, "das kaputte behält seinen alten Stand"
    assert doc.get("stock_issue") is None


@pytest.mark.asyncio
async def test_a_missing_right_while_reading_stops_the_whole_run(flow, fake, clock):
    leitung, event, _people, _bier, _term = await ready(flow, fake)
    fake.stock[(32, BAR)] = 5
    await add_spritzer(flow, leitung, event)
    calls = len(fake.calls)
    fake.stock_read_right = False
    await event_tally_stock.refresh(flow.db, event["id"])
    doc = await flow.db.event_tallies.find_one({"event_id": event["id"]})
    assert doc["stock_issue"] == "read_forbidden"
    assert len([path for path, _ in fake.calls[calls:] if path.endswith("/stock")]) == 1, "nach dem 403 nicht weitergefragt"


# --------------------------------------------------------------------------- Zeitjob
@pytest.mark.asyncio
async def test_the_job_books_and_reads_old_stock_again(flow, fake, clock):
    leitung, event, people, bier, term = await ready(flow, fake)
    await terminal_mark(flow, event, term["token"], people["paula"], bier)
    fake.stock[(31, BAR)] = 40  # jemand hat in Dolibarr eine Kiste eingebucht
    result = await event_tally.stock_job(flow.db)
    assert result["done"] == 1 and fake.stock_of(31, BAR) == 39
    clock.moment += timedelta(minutes=2)
    result = await event_tally.stock_job(flow.db)
    assert result["read"] == 1
    view = await admin(flow, leitung, event)
    assert view["drinks"][0]["stock"]["qty"] == 39 and view["drinks"][0]["stock"]["available"] == 39


@pytest.mark.asyncio
async def test_the_job_reads_from_24_hours_before_the_start_but_not_after_the_end(flow, fake, clock):
    """Nachtrag (Fabian, 30.11.): der Bestand stimmt schon beim Aufbau und Befüllen vor Ort - der Job liest ab 24 h vor
    Beginn nach, solange die Strichliste offen ist, danach nicht mehr."""
    _leitung, event, _people, _bier, _term = await ready(flow, fake)

    async def starts_in(hours):
        begin = clock.moment + timedelta(hours=hours)
        await flow.db.events.update_one({"id": event["id"]}, {"$set": {"start_date": begin.isoformat(), "end_date": None}})
        clock.moment += timedelta(minutes=2)
        return await event_tally.stock_job(flow.db)

    fake.stock[(31, BAR)] = 30
    assert (await starts_in(20))["read"] == 1, "20 h vor Beginn liest der Job schon"
    assert (await flow.db.event_tallies.find_one({"event_id": event["id"]}))["stock_levels"][f"{BAR}:31"]["qty"] == 30
    assert (await starts_in(30))["read"] == 0, "30 h vor Beginn noch nicht"
    assert (await starts_in(-13))["read"] == 0, "zwölf Stunden nach dem Ende ist die Strichliste zu - kein Nachlesen mehr"
    assert (await starts_in(-1))["read"] == 1, "während des Events weiter"


# --------------------------------------------------------------------------- beim Öffnen frisch (Nachtrag 30.11.)
def stock_reads(fake):
    return len([path for path, _params in fake.calls if path.endswith("/stock")])


def count_stock_reads(monkeypatch, *, pause=0.0, qty=None):
    """Zählt das Lesen des Lagerstands; ``pause``: so langsam antwortet Dolibarr (der Fake liefert dann ``qty``)."""
    from services import dolibarr_client

    original = dolibarr_client.DolibarrClient.product_stock
    seen = []

    async def product_stock(self, product_id, warehouse_id):
        seen.append(product_id)
        if pause:
            await asyncio.sleep(pause)
        if qty is not None:
            return qty
        return await original(self, product_id, warehouse_id)

    monkeypatch.setattr(dolibarr_client.DolibarrClient, "product_stock", product_stock)
    return seen


async def reads_done():
    """Wartet, bis die Lesevorgänge fertig sind, die eine Ansicht nicht abgewartet hat."""
    await asyncio.gather(*list(getattr(event_tally_stock, "_reading", ())))


async def drink_stock(flow, leitung, event):
    return (await admin(flow, leitung, event))["drinks"][0]["stock"]


@pytest.mark.asyncio
async def test_opening_a_view_reads_the_stock_again_after_a_minute_but_not_before(flow, fake, clock):
    leitung, event, people, bier, term = await ready(flow, fake)
    fake.stock[(31, BAR)] = 30
    clock.moment += timedelta(seconds=20)
    calls = stock_reads(fake)
    assert (await drink_stock(flow, leitung, event))["qty"] == 10, "jünger als eine Minute: kein neues Lesen"
    await terminal_drinks(flow, event, term)
    flow.act_as(people["paula"])
    assert (await flow.get(f"/api/events/{event['id']}/tally")).status_code == 200
    assert stock_reads(fake) == calls
    # Verwaltung (und Kasse - dieselbe Ansicht)
    clock.moment += timedelta(seconds=61)
    stock = await drink_stock(flow, leitung, event)
    assert stock["qty"] == 30 and stock_reads(fake) == calls + 1
    read_at = (await admin(flow, leitung, event))["stock"]["read_at"]
    assert read_at and read_at > (clock.moment - timedelta(minutes=1)).isoformat()
    # Terminal
    fake.stock[(31, BAR)] = 3
    clock.moment += timedelta(seconds=61)
    assert (await terminal_drinks(flow, event, term))[bier["id"]]["stock_left"] == 3
    # Handy und Event-Seite (die App liest dieselbe)
    fake.stock[(31, BAR)] = 0
    clock.moment += timedelta(seconds=61)
    flow.act_as(people["paula"])
    view = (await flow.get(f"/api/events/{event['id']}/tally")).json()
    assert next(row for row in view["drinks"] if row["id"] == bier["id"])["sold_out"] is True
    fake.stock[(31, BAR)] = 4
    clock.moment += timedelta(seconds=61)
    page = (await flow.get(f"/api/events/{event['id']}")).json()
    assert next(row for row in page["tally"]["drinks"] if row["id"] == bier["id"])["stock_left"] == 4


@pytest.mark.asyncio
async def test_two_views_opened_at_once_read_the_stock_only_once(flow, fake, clock, monkeypatch):
    from flow_harness import InterleavedReads
    from routes import event_tally_routes

    _leitung, event, _people, _bier, term = await ready(flow, fake)
    clock.moment += timedelta(minutes=2)
    seen = count_stock_reads(monkeypatch, pause=0.05)
    # Beide Aufrufe kommen gleichzeitig an der Marke an - wie zwei Worker auf echtem MongoDB.
    gate = InterleavedReads(flow.db, "event_tallies", before=("update_one",))
    monkeypatch.setattr(event_tally_routes, "get_db", lambda: gate)
    flow.act_as(None)
    url = f"/api/events/{event['id']}/tally/terminal"
    first, second = await asyncio.gather(flow.get(url, params={"key": term["token"]}), flow.get(url, params={"key": term["token"]}))
    assert first.status_code == 200 and second.status_code == 200
    await reads_done()
    assert seen == [31], "nur einer liest"


@pytest.mark.asyncio
async def test_a_slow_dolibarr_does_not_hold_up_the_view(flow, fake, clock, monkeypatch):
    import time

    leitung, event, _people, _bier, _term = await ready(flow, fake)
    clock.moment += timedelta(minutes=2)
    monkeypatch.setattr(event_tally_stock, "OPEN_WAIT_SECONDS", 0.2, raising=False)
    seen = count_stock_reads(monkeypatch, pause=1.0, qty=30)
    started = time.monotonic()
    stock = await drink_stock(flow, leitung, event)
    assert time.monotonic() - started < 0.9, "die Antwort wartet höchstens die Grenze"
    assert stock["qty"] == 10, "bis dahin der alte Stand"
    await reads_done()
    assert seen == [31]
    assert (await drink_stock(flow, leitung, event))["qty"] == 30, "das Lesen lief im Hintergrund zu Ende"
    assert seen == [31], "danach frisch - kein zweites Lesen"


@pytest.mark.asyncio
@pytest.mark.parametrize("trouble", ["down", "no_right"])
async def test_without_dolibarr_opening_keeps_the_old_stock_with_its_hint(flow, fake, clock, trouble):
    leitung, event, _people, _bier, _term = await ready(flow, fake)
    fake.stock[(31, BAR)] = 30
    if trouble == "down":
        stock_path_failing(fake, 31, httpx.ConnectTimeout("weg"))
    else:
        fake.stock_read_right = False
    clock.moment += timedelta(minutes=2)
    view = await admin(flow, leitung, event)
    assert view["drinks"][0]["stock"]["qty"] == 10, "der alte Stand bleibt"
    if trouble == "down":
        assert view["stock"]["active"] is True and view["stock"]["reason"] is None
    else:
        assert view["stock"]["reason"] == "read_forbidden" and "einsehen" in view["stock"]["reason_text"]
    # Gleich danach fragt keiner nach (die Marke gilt noch) - erst nach ihrer Frist wieder.
    calls = len(fake.calls)
    await admin(flow, leitung, event)
    assert len(fake.calls) == calls


def test_the_job_runs_on_one_replica_only():
    text = (pathlib.Path(__file__).resolve().parents[1] / "services" / "scheduler.py").read_text(encoding="utf-8")
    assert '_single_replica("event_tally_stock"' in text and "event_tally import stock_job" in text
    # Jeder Kommentar steht über seinem eigenen Job (Review: der zu den Abstimmungen war über den Lager-Job gerutscht).
    lines = text.splitlines()
    stock = next(index for index, line in enumerate(lines) if '_single_replica("event_tally_stock"' in line)
    poll = next(index for index, line in enumerate(lines) if '_single_replica("event_poll_freeze"' in line)
    assert "#2655" in lines[stock - 1] and "#2627" in lines[poll - 1]
