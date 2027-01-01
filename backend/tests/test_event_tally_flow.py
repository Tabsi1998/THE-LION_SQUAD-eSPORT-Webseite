"""Getränke-Strichliste am Event (#2616, Stufe 1): Getränke aus Dolibarr, Striche am Handy und am Terminal vor Ort.

- Je Event an/aus; ohne Strichliste bekommt die Event-Seite kein ``tally`` - alles wie vorher.
- Getränke kommen aus Dolibarr (Fake, nie echt): nur die Kategorie „Getränke“, sonst alle Waren - nie der Katalog an
  Leistungen. Momentaufnahme von Name und Preis; ohne Dolibarr ein klarer Hinweis und der gekennzeichnete eigene Eintrag.
- Ein Strich ist eine Zeile, je Tipp eine Kennung: gleichzeitige Striche gehen nie verloren, ein Doppeltipp zählt einmal.
- Zurücknehmen: am Handy nur selbst am Handy gesetzte Striche, am Terminal nur eigene Striche zwei Minuten lang; die
  Verwaltung jeden - nach dem Abschluss nur mit Grund. Alles mit Protokoll.
- Handy und Terminal nur im Zeitfenster (zwei Stunden vor Beginn bis zwölf Stunden nach dem Ende); die Verwaltung immer.
- „bezahlt“ hält den kassierten Betrag fest; ein Strich danach macht wieder offen. Ansehen, „bezahlt“ und CSV auch für
  Finanzen allein.
- Der Terminal-Zugang liest Namen (mit Kennung je Anmeldung, nie Konto) und Getränke und setzt Striche - sonst 403.
- An der Tür Eingetragene haben eine eigene Liste; gelöschte Konten bekommen keine Striche mehr.
- Kontolöschung und Auskunft: Striche gehören zur Person, Beträge bleiben für die Kasse.

Namen sind erfunden; es wird nichts verschickt, Dolibarr ist der Fake. Die Uhr steht (jeder Aufruf eine Sekunde weiter).
"""
import asyncio
import contextlib
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dolibarr_fake import API_KEY, BASE_URL, FakeDolibarr  # noqa: E402
from flow_harness import make_flow  # noqa: E402
from services import dolibarr_client, event_registration, event_tally  # noqa: E402
from services.secret_store import encrypt_secret  # noqa: E402

START = datetime(2026, 12, 31, 20, 0, tzinfo=timezone.utc)
# Das Event beginnt eine Stunde nach der Testuhr - Handy und Terminal sind also schon offen (zwei Stunden davor).
BEGIN = START + timedelta(hours=1)


class Clock:
    """Feste Uhr, die bei jedem Ablesen eine Sekunde weitergeht - die Reihenfolge der Striche ist eindeutig."""

    def __init__(self, start: datetime):
        self.moment = start

    def __call__(self) -> datetime:
        self.moment += timedelta(seconds=1)
        return self.moment


@pytest.fixture
def clock(monkeypatch):
    instance = Clock(START)
    monkeypatch.setattr(event_tally, "now_utc", instance)
    # Anmeldung und Strichliste lesen dieselbe Uhr - sonst schließt der echte Kalender die Anmeldung (#2672).
    monkeypatch.setattr(event_registration, "now_utc", instance)
    return instance


@pytest_asyncio.fixture
async def flow(clock):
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
    instance.products[31] = {"id": 31, "ref": "BIER", "label": "Bier 0,5", "price": "3.50", "price_ttc": "3.50", "tva_tx": "0",
                             "fk_product_type": 0, "status": 1}
    instance.products[32] = {"id": 32, "ref": "SPRITZER", "label": "Spritzer", "price": "2.50", "price_ttc": "2.50", "tva_tx": "0",
                             "fk_product_type": 0, "status": 1}
    instance.products[33] = {"id": 33, "ref": "ALT", "label": "Nicht mehr im Verkauf", "price": "1", "tva_tx": "0",
                             "fk_product_type": 0, "status": 0}
    instance.products[34] = {"id": 34, "ref": "PFAND", "label": "Becherpfand", "price": "1.00", "price_ttc": "1.00", "tva_tx": "0",
                             "fk_product_type": 1, "status": 1}
    instance.products[35] = {"id": 35, "ref": "BEITRAG", "label": "Mitgliedsbeitrag", "price": "30.00", "price_ttc": "30.00", "tva_tx": "0",
                             "fk_product_type": 1, "status": 1}
    return instance


async def connect(flow):
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {
        "id": "dolibarr", "mode": "live", "environment": "production", "base_url": BASE_URL,
        "api_key": encrypt_secret(API_KEY), "instance": "verein", "entity": 1, "write_enabled": True,
    }}, upsert=True)


async def person(flow, name, *, role="player", **fields):
    user = await flow.add_user(role=role, name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"email": f"{name}@lionsquad-test.at", **fields}})
    user.update(fields)
    return user


async def setup_event(flow, *, status="registration_open", max_participants=3, begin=BEGIN, **extra):
    """Drei Plätze: paula, max und lena sind dabei, otto steht auf der Warteliste, fremd ist nicht angemeldet."""
    leitung = await person(flow, "leitung", role="tournament_admin")
    flow.act_as(leitung)
    payload = {"name": "Silvesterparty", "status": status, "visibility": "public", "has_registration": True,
               "max_participants": max_participants, "location": "Vereinsheim", "start_date": begin.isoformat(), **extra}
    response = await flow.post("/api/events", json=payload)
    assert response.status_code == 200, response.text
    event = response.json()
    people = {name: await person(flow, name) for name in ("paula", "max", "lena", "otto", "fremd")}
    for name in ("paula", "max", "lena", "otto"):
        flow.act_as(people[name])
        response = await flow.post(f"/api/events/{event['id']}/registrations", json={"companion_count": 0})
        assert response.status_code == 200, response.text
    return leitung, event, people


async def enable(flow, leitung, event, drinks=(("Bier", "3,50"), ("Cola", "2"))):
    flow.act_as(leitung)
    response = await flow.put(f"/api/admin/events/{event['id']}/tally", json={"enabled": True})
    assert response.status_code == 200, response.text
    for name, price in drinks:
        response = await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"name": name, "price": price})
        assert response.status_code == 200, response.text
    return {drink["name"]: drink for drink in response.json()["drinks"]}


async def terminal(flow, leitung, event, label="Tablet Bar"):
    flow.act_as(leitung)
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/terminals", json={"label": label})
    assert response.status_code == 200, response.text
    return response.json()


def key_of(user):
    return f"user:{user['id']}"


async def handle_of(flow, event, user):
    """Die Kennung, die das Terminal für eine Person bekommt: die Anmeldung, nie das Konto."""
    registration = await flow.db.event_registrations.find_one({"event_id": event["id"], "user_id": user["id"]}, {"_id": 0, "id": 1})
    return f"r:{(registration or {}).get('id', 'gibtsnicht')}"


async def own_mark(flow, user, event, drink, tap=None):
    flow.act_as(user)
    return await flow.post(f"/api/events/{event['id']}/tally/marks", json={"drink_id": drink["id"], **({"tap_id": tap} if tap else {})})


async def terminal_mark(flow, event, token, user, drink, tap=None, handle=None):
    handle = handle or await handle_of(flow, event, user)
    flow.act_as(None)
    return await flow.post(f"/api/events/{event['id']}/tally/terminal/marks", params={"key": token},
                           json={"guest_key": handle, "drink_id": drink["id"], **({"tap_id": tap} if tap else {})})


async def terminal_revoke(flow, event, token, mark_id):
    flow.act_as(None)
    return await flow.post(f"/api/events/{event['id']}/tally/terminal/marks/{mark_id}/revoke", params={"key": token})


async def admin(flow, leitung, event):
    flow.act_as(leitung)
    response = await flow.get(f"/api/admin/events/{event['id']}/tally")
    assert response.status_code == 200, response.text
    return response.json()


def row_of(view, user):
    return next(row for row in view["guests"] if row["key"] == key_of(user))


# --------------------------------------------------------------------------- An/aus und Getränke
@pytest.mark.asyncio
async def test_without_a_tally_the_event_page_is_unchanged(flow):
    leitung, event, people = await setup_event(flow)
    flow.act_as(people["paula"])
    page = (await flow.get(f"/api/events/{event['slug']}")).json()
    assert "tally" not in page, "ohne Strichliste kein neues Feld auf der Event-Seite"
    assert (await flow.get(f"/api/events/{event['id']}/tally")).json() == {"enabled": False}
    assert (await own_mark(flow, people["paula"], event, {"id": "x"})).status_code == 409
    # Eingeschaltet und wieder aus: die Seite sieht wieder aus wie vorher.
    await enable(flow, leitung, event)
    flow.act_as(leitung)
    await flow.put(f"/api/admin/events/{event['id']}/tally", json={"enabled": False})
    flow.act_as(people["paula"])
    assert "tally" not in (await flow.get(f"/api/events/{event['slug']}")).json()


@pytest.mark.asyncio
async def test_without_a_drinks_category_only_goods_are_offered_never_services(flow, fake):
    await connect(flow)
    leitung, event, _people = await setup_event(flow)
    flow.act_as(leitung)
    products = (await flow.get(f"/api/admin/events/{event['id']}/tally/products")).json()
    assert products["available"] is True and products["source"] == "goods" and products["complete"] is True
    assert [(item["id"], item["label"], item["amount_cents"], item["kind"]) for item in products["products"]] == [
        (31, "Bier 0,5", 350, "product"), (32, "Spritzer", 250, "product"),
    ], "nur verkaufbare Waren, nach Namen, Bruttopreis in Cent - kein Mitgliedsbeitrag, kein Pfand"
    await flow.put(f"/api/admin/events/{event['id']}/tally", json={"enabled": True})
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 31})
    assert response.status_code == 200, response.text
    drink = response.json()["drinks"][0]
    assert drink["name"] == "Bier 0,5" and drink["price_cents"] == 350 and drink["source"] == "dolibarr" and drink["product_id"] == 31
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 31})).status_code == 409
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 33})).status_code == 409
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 99})).status_code == 404
    # Eine Leistung (Mitgliedsbeitrag) kommt nie auf die Liste - auch nicht mit der Nummer von Hand.
    refused = await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 35})
    assert refused.status_code == 400 and "Leistung" in refused.json()["detail"]
    assert await flow.db.audit_logs.count_documents({"action": "event.tally.drink_add", "target_id": event["id"]}) == 1


@pytest.mark.asyncio
async def test_drinks_category_in_html_spelling_as_subcategory_is_found(flow, fake):
    """Fabian, 30.11. (live): Dolibarr liefert den Namen als „Getr&auml;nke“, die Kategorie liegt unter „Verkaufsstelle (POS)“
    - die Auswahl zeigte trotzdem alle Waren."""
    await connect(flow)
    pos = fake.add_category("Produkte Verkaufsstelle (POS)", kind="product")
    category = fake.add_category("Getr&auml;nke", kind="product", parent=int(pos["id"]))
    fake.categorize_product(31, int(category["id"]))
    leitung, event, _people = await setup_event(flow)
    flow.act_as(leitung)
    products = (await flow.get(f"/api/admin/events/{event['id']}/tally/products")).json()
    assert products["source"] == "category" and products["category_label"] == "Getränke", products
    assert [item["id"] for item in products["products"]] == [31]
    await flow.put(f"/api/admin/events/{event['id']}/tally", json={"enabled": True})
    outside = await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 32})
    assert outside.status_code == 400 and "Kategorie" in outside.json()["detail"]


@pytest.mark.asyncio
async def test_goods_fallback_says_why(flow, fake):
    """Zeigt die Auswahl alle Waren, sagt die Verwaltung warum: keine Kategorie oder kein Recht auf die Kategorien."""
    await connect(flow)
    fake.add_category("Textilien", kind="product")
    leitung, event, _people = await setup_event(flow)
    flow.act_as(leitung)
    products = (await flow.get(f"/api/admin/events/{event['id']}/tally/products")).json()
    assert products["source"] == "goods" and "keine Produkt-Kategorie „Getränke“" in products["source_note"]
    assert "1 Produkt-Kategorien gelesen" in products["source_note"]
    fake.categories_forbidden = True
    products = (await flow.get(f"/api/admin/events/{event['id']}/tally/products")).json()
    assert products["source"] == "goods" and "Kategorien lesen" in products["source_note"]


@pytest.mark.asyncio
async def test_with_a_drinks_category_only_its_articles_are_offered(flow, fake):
    await connect(flow)
    category = fake.add_category("Getränke", kind="product")
    fake.categorize_product(31, int(category["id"]))
    fake.categorize_product(34, int(category["id"]))
    leitung, event, _people = await setup_event(flow)
    flow.act_as(leitung)
    products = (await flow.get(f"/api/admin/events/{event['id']}/tally/products")).json()
    assert products["source"] == "category" and products["category_label"] == "Getränke" and products["source_note"] == ""
    assert [item["id"] for item in products["products"]] == [34, 31], "Becherpfand und Bier aus der Kategorie, der Spritzer nicht"
    await flow.put(f"/api/admin/events/{event['id']}/tally", json={"enabled": True})
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 34})).status_code == 200
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 35})).status_code == 400
    # Nachprüfung D: auch eine Ware außerhalb der Kategorie nimmt die API nicht an.
    outside = await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 32})
    assert outside.status_code == 400 and "Kategorie" in outside.json()["detail"]


@pytest.mark.asyncio
async def test_many_goods_come_page_by_page(flow, fake):
    await connect(flow)
    for number in range(150):
        fake.products[1000 + number] = {"id": 1000 + number, "ref": f"W{number}", "label": f"Ware {number:03d}", "price": "1",
                                        "price_ttc": "1.00", "tva_tx": "0", "fk_product_type": 0, "status": 1}
    leitung, event, _people = await setup_event(flow)
    flow.act_as(leitung)
    products = (await flow.get(f"/api/admin/events/{event['id']}/tally/products")).json()
    assert len(products["products"]) == 152 and products["complete"] is True
    pages = sorted(int(request["page"]) for request in fake.product_requests if request.get("mode") == "1")
    assert pages == [0, 1], "zwei Seiten zu je 100"


@pytest.mark.asyncio
async def test_without_dolibarr_a_clear_notice_and_a_marked_manual_drink(flow, fake, monkeypatch):
    leitung, event, _people = await setup_event(flow)
    flow.act_as(leitung)
    products = (await flow.get(f"/api/admin/events/{event['id']}/tally/products")).json()
    assert products["available"] is False and "nicht eingerichtet" in products["reason_text"] and products["products"] == []
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 31})
    assert response.status_code == 409 and "eigenen Eintrag" in response.json()["detail"]
    drinks = await enable(flow, leitung, event, drinks=(("Glühwein", "4,5"),))
    assert drinks["Glühwein"]["price_cents"] == 450 and drinks["Glühwein"]["source"] == "manual"
    assert drinks["Glühwein"]["source_label"] == "eigener Eintrag"
    # Dolibarr gestört: auch das sagt die Liste klar - und von Hand geht es weiter.
    await connect(flow)
    monkeypatch.setattr(dolibarr_client, "_transport", httpx.MockTransport(lambda request: httpx.Response(503, json={"error": {"code": 503}})))
    flow.act_as(leitung)
    products = (await flow.get(f"/api/admin/events/{event['id']}/tally/products")).json()
    assert products["available"] is False and "nicht erreichbar" in products["reason_text"]
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 31})).status_code == 502
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"name": "Wasser", "price": "0"})).status_code == 200
    for body, word in (({"name": "B"}, "Name"), ({"name": "Saft"}, "Preis"), ({"name": "Sekt", "price": "500"}, "100"),
                       ({"name": "glühwein", "price": "1"}, "schon")):
        response = await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json=body)
        assert response.status_code in (400, 409) and word in response.json()["detail"], (body, response.text)
    # Ein Wahrheitswert ist kein Preis (true wäre sonst 1 €).
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"name": "Limo", "price": True})).status_code == 422


@pytest.mark.asyncio
async def test_a_slow_dolibarr_gets_a_clear_notice(flow, fake, monkeypatch):
    await connect(flow)
    leitung, event, _people = await setup_event(flow)
    monkeypatch.setattr(event_tally, "PRODUCT_WAIT_SECONDS", 0.05)

    async def slow(*_args, **_kwargs):
        await asyncio.sleep(1)
        return [], True

    monkeypatch.setattr(dolibarr_client.DolibarrClient, "products", slow)
    flow.act_as(leitung)
    products = (await flow.get(f"/api/admin/events/{event['id']}/tally/products")).json()
    assert products["available"] is False and products["reason"] == "timeout" and "zu langsam" in products["reason_text"]


@pytest.mark.asyncio
async def test_a_price_change_in_dolibarr_never_changes_marks_and_is_taken_over_only_on_purpose(flow, fake):
    await connect(flow)
    leitung, event, people = await setup_event(flow)
    flow.act_as(leitung)
    await flow.put(f"/api/admin/events/{event['id']}/tally", json={"enabled": True})
    drink = (await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 31})).json()["drinks"][0]
    assert (await own_mark(flow, people["paula"], event, drink)).status_code == 200
    fake.products[31]["price_ttc"] = "4.00"
    fake.products[31]["price"] = "4.00"
    # Bis zum bewussten Übernehmen gilt der alte Preis - auch für neue Striche.
    assert (await own_mark(flow, people["paula"], event, drink)).status_code == 200
    assert row_of(await admin(flow, leitung, event), people["paula"])["total_cents"] == 700
    flow.act_as(leitung)
    response = await flow.patch(f"/api/admin/events/{event['id']}/tally/drinks/{drink['id']}", json={"refresh": True})
    assert response.status_code == 200 and response.json()["drinks"][0]["price_cents"] == 400
    assert (await own_mark(flow, people["paula"], event, drink)).status_code == 200
    view = await admin(flow, leitung, event)
    assert row_of(view, people["paula"])["total_cents"] == 350 + 350 + 400, "jeder Strich behält seinen Preis"
    # Name und Preis eines Dolibarr-Getränks ändert man nicht von Hand.
    assert (await flow.patch(f"/api/admin/events/{event['id']}/tally/drinks/{drink['id']}", json={"price": "1"})).status_code == 409
    audit = await flow.db.audit_logs.find_one({"action": "event.tally.drink_update"}, {"_id": 0})
    assert audit["data"]["before"]["cents"] == 350 and audit["data"]["after"]["cents"] == 400


# --------------------------------------------------------------------------- Am Handy
@pytest.mark.asyncio
async def test_registered_people_mark_themselves_see_their_own_sum_and_revoke_their_own(flow):
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    first = await own_mark(flow, people["paula"], event, drinks["Bier"])
    assert first.status_code == 200, first.text
    assert (await own_mark(flow, people["paula"], event, drinks["Cola"])).status_code == 200
    assert (await own_mark(flow, people["max"], event, drinks["Bier"])).status_code == 200
    flow.act_as(people["paula"])
    tally = (await flow.get(f"/api/events/{event['slug']}")).json()["tally"]
    assert [drink["name"] for drink in tally["drinks"]] == ["Bier", "Cola"] and tally["can_mark"] is True
    [own] = tally["guests"]
    assert own["self"] is True and own["count"] == 2 and own["total_cents"] == 550 and own["pay_status"] == "open"
    assert [mark["drink_name"] for mark in own["marks"]] == ["Cola", "Bier"], "neueste zuerst"
    assert str(people["max"]["id"]) not in str(tally) and "max" not in str(tally).lower(), "nie die Summe anderer"
    # Zurücknehmen: die eigene ja, die fremde nie.
    max_mark = await flow.db.event_tally_marks.find_one({"user_id": people["max"]["id"]}, {"_id": 0})
    flow.act_as(people["paula"])
    assert (await flow.post(f"/api/events/{event['id']}/tally/marks/{max_mark['id']}/revoke")).status_code == 403
    response = await flow.post(f"/api/events/{event['id']}/tally/marks/{first.json()['mark']['id']}/revoke")
    assert response.status_code == 200 and response.json()["tally"]["guests"][0]["total_cents"] == 200
    stored = await flow.db.event_tally_marks.find_one({"id": first.json()["mark"]["id"]}, {"_id": 0})
    assert stored["revoked_via"] == "web" and stored["revoked_by"] == people["paula"]["id"] and stored["revoked_at"], "bleibt mit Protokoll"
    # Nur für sich selbst.
    flow.act_as(people["paula"])
    response = await flow.post(f"/api/events/{event['id']}/tally/marks", json={"drink_id": drinks["Bier"]["id"], "guest_key": key_of(people["max"])})
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_on_the_phone_only_own_phone_marks_can_be_revoked(flow):
    """Review #2616-1: eine Korrektur der Verwaltung und ein Strich vom Terminal bleiben - am Handy kein Zurücknehmen."""
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    from_terminal = (await terminal_mark(flow, event, term["token"], people["paula"], drinks["Bier"])).json()["mark"]
    flow.act_as(leitung)
    added = await flow.post(f"/api/admin/events/{event['id']}/tally/guests/{key_of(people['paula'])}/marks",
                            json={"drink_id": drinks["Cola"]["id"], "reason": "an der Bar vergessen"})
    from_admin = added.json()["marks"][0]
    from_phone = (await own_mark(flow, people["paula"], event, drinks["Cola"])).json()["mark"]
    flow.act_as(people["paula"])
    own = (await flow.get(f"/api/events/{event['id']}/tally")).json()["guests"][0]
    revocable = {mark["id"]: mark["can_revoke"] for mark in own["marks"]}
    assert revocable == {from_phone["id"]: True, from_admin["id"]: False, from_terminal["id"]: False}
    for mark in (from_admin, from_terminal):
        response = await flow.post(f"/api/events/{event['id']}/tally/marks/{mark['id']}/revoke")
        assert response.status_code == 403 and "Verwaltung" in response.json()["detail"]
    assert row_of(await admin(flow, leitung, event), people["paula"])["total_cents"] == 350 + 200 + 200


@pytest.mark.asyncio
async def test_only_registered_people_mark(flow):
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    for name, word in (("otto", "Warteliste"), ("fremd", "Angemeldete")):
        response = await own_mark(flow, people[name], event, drinks["Bier"])
        assert response.status_code == 403 and word in response.json()["detail"], response.text
        flow.act_as(people[name])
        tally = (await flow.get(f"/api/events/{event['id']}/tally")).json()
        assert tally["can_mark"] is False and tally["guests"] == [] and tally["reason_text"]
    flow.act_as(None)
    assert (await flow.post(f"/api/events/{event['id']}/tally/marks", json={"drink_id": drinks["Bier"]["id"]})).status_code == 401
    assert (await flow.get(f"/api/events/{event['id']}/tally")).json()["reason"] == "login"
    # Ein inaktives Getränk nimmt niemand mehr.
    flow.act_as(leitung)
    await flow.patch(f"/api/admin/events/{event['id']}/tally/drinks/{drinks['Cola']['id']}", json={"active": False})
    assert (await own_mark(flow, people["paula"], event, drinks["Cola"])).status_code == 409
    flow.act_as(people["paula"])
    assert [drink["name"] for drink in (await flow.get(f"/api/events/{event['id']}/tally")).json()["drinks"]] == ["Bier"]


@pytest.mark.asyncio
async def test_a_double_tap_counts_once(flow):
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    tap = "tap-doppelt-0001"
    responses = await asyncio.gather(*(own_mark(flow, people["paula"], event, drinks["Bier"], tap=tap) for _ in range(4)))
    assert all(response.status_code == 200 for response in responses), [response.text for response in responses]
    assert sorted(response.json()["duplicate"] for response in responses) == [False, True, True, True]
    assert await flow.db.event_tally_marks.count_documents({"event_id": event["id"]}) == 1
    # Dieselbe Kennung für etwas anderes ist ein Fehler, kein zweiter Strich.
    assert (await own_mark(flow, people["paula"], event, drinks["Cola"], tap=tap)).status_code == 409
    assert (await own_mark(flow, people["paula"], event, drinks["Bier"], tap="kurz")).status_code == 400


@pytest.mark.asyncio
async def test_phone_and_terminal_only_in_the_time_window_the_admin_always(flow, clock):
    """Fabian, 29.11.: ab zwei Stunden vor Beginn bis zwölf Stunden nach dem Ende - davor und danach ein freundlicher Satz."""
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    clock.moment = BEGIN - timedelta(hours=3)
    response = await own_mark(flow, people["paula"], event, drinks["Bier"])
    assert response.status_code == 409 and "öffnet" in response.json()["detail"]
    flow.act_as(people["paula"])
    tally = (await flow.get(f"/api/events/{event['id']}/tally")).json()
    assert tally["can_mark"] is False and tally["window"] == "before" and "zwei Stunden vor Beginn" in tally["window_text"]
    flow.act_as(None)
    view = (await flow.get(f"/api/events/{event['id']}/tally/terminal", params={"key": term["token"]})).json()
    assert view["window"] == "before" and view["guests"] == [] and view["drinks"] == [], "vor dem Fenster keine Namen"
    assert (await terminal_mark(flow, event, term["token"], people["paula"], drinks["Bier"])).status_code == 409
    # Im Fenster.
    clock.moment = BEGIN - timedelta(minutes=110)
    assert (await own_mark(flow, people["paula"], event, drinks["Bier"])).status_code == 200
    # Danach (kein Ende angegeben: zwölf Stunden nach Beginn).
    clock.moment = BEGIN + timedelta(hours=12, minutes=1)
    assert (await terminal_mark(flow, event, term["token"], people["paula"], drinks["Bier"])).status_code == 409
    response = await own_mark(flow, people["paula"], event, drinks["Bier"])
    assert response.status_code == 409 and "Verwaltung" in response.json()["detail"]
    flow.act_as(leitung)
    added = await flow.post(f"/api/admin/events/{event['id']}/tally/guests/{key_of(people['paula'])}/marks", json={"drink_id": drinks["Cola"]["id"]})
    assert added.status_code == 200 and added.json()["total_cents"] == 550


# --------------------------------------------------------------------------- Terminal
@pytest.mark.asyncio
async def test_the_terminal_shows_names_and_drinks_marks_and_tells_the_own_sum_briefly(flow, clock):
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    assert term["path"].startswith(f"/display/event/{event['id']}/strichliste?key=") and term["token"]
    flow.act_as(None)
    view = (await flow.get(f"/api/events/{event['id']}/tally/terminal", params={"key": term["token"]})).json()
    assert [guest["name"] for guest in view["guests"]] == ["lena", "max", "paula"], "nur Angemeldete, nach Namen, ohne Warteliste"
    assert set(view["guests"][0]) == {"key", "kind", "name", "tag"}, "keine Summen"
    assert all(guest["key"].startswith("r:") for guest in view["guests"])
    assert not any(people[name]["id"] in str(view) for name in people), "keine Konto-Kennung am Terminal"
    assert [drink["name"] for drink in view["drinks"]] == ["Bier", "Cola"]
    handle = await handle_of(flow, event, people["paula"])
    response = await terminal_mark(flow, event, term["token"], people["paula"], drinks["Bier"])
    assert response.status_code == 200 and response.json()["total_cents"] == 350 and response.json()["guest"] == {"key": handle, "name": "paula"}
    stored = await flow.db.event_tally_marks.find_one({"id": response.json()["mark"]["id"]}, {"_id": 0})
    assert stored["created_via"] == "terminal" and stored["device_label"] == "Tablet Bar" and stored["created_by"] is None
    assert stored["guest_key"] == key_of(people["paula"])
    # Zwei Minuten lang lässt sich jeder Strich dieses Terminals zurücknehmen - ohne Summe in der Antwort.
    second = await terminal_mark(flow, event, term["token"], people["paula"], drinks["Cola"])
    guest = (await flow.get(f"/api/events/{event['id']}/tally/terminal/guests/{handle}", params={"key": term["token"]})).json()
    assert guest["last_mark"]["id"] == second.json()["mark"]["id"] and "total_cents" not in guest
    undo = await terminal_revoke(flow, event, term["token"], second.json()["mark"]["id"])
    assert undo.status_code == 200 and undo.json() == {"ok": True}, "keine Summe nach dem Zurücknehmen"
    stored = await flow.db.event_tally_marks.find_one({"id": second.json()["mark"]["id"]}, {"_id": 0})
    assert stored["revoked_via"] == "terminal" and stored["revoked_device_label"] == "Tablet Bar"
    # Nach zwei Minuten nicht mehr.
    clock.moment += timedelta(minutes=3)
    late = await terminal_revoke(flow, event, term["token"], response.json()["mark"]["id"])
    assert late.status_code == 409 and "gleich nach dem Tippen" in late.json()["detail"]
    guest = (await flow.get(f"/api/events/{event['id']}/tally/terminal/guests/{handle}", params={"key": term["token"]})).json()
    assert guest["last_mark"] is None
    # Am Handy gesetzt: am Terminal nicht zurückzunehmen.
    web = await own_mark(flow, people["paula"], event, drinks["Bier"])
    refused = await terminal_revoke(flow, event, term["token"], web.json()["mark"]["id"])
    assert refused.status_code == 403
    # Ein anderes Terminal räumt fremde Terminal-Striche nicht ab.
    other = await terminal(flow, leitung, event, "Garage")
    fresh = await terminal_mark(flow, event, term["token"], people["paula"], drinks["Bier"])
    assert (await terminal_revoke(flow, event, other["token"], fresh.json()["mark"]["id"])).status_code == 403


@pytest.mark.asyncio
async def test_simultaneous_marks_at_two_terminals_and_the_phone_all_count(flow):
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    bar, garage = await terminal(flow, leitung, event, "Bar"), await terminal(flow, leitung, event, "Garage")
    paula, max_ = await handle_of(flow, event, people["paula"]), await handle_of(flow, event, people["max"])
    calls = []
    for _index in range(10):
        calls.append(terminal_mark(flow, event, bar["token"], people["paula"], drinks["Bier"], handle=paula))
        calls.append(terminal_mark(flow, event, garage["token"], people["paula"], drinks["Cola"], handle=paula))
        calls.append(terminal_mark(flow, event, garage["token"], people["max"], drinks["Bier"], handle=max_))
    responses = await asyncio.gather(*calls)
    assert all(response.status_code == 200 for response in responses), [response.text for response in responses if response.status_code != 200]
    view = await admin(flow, leitung, event)
    assert row_of(view, people["paula"])["count"] == 20 and row_of(view, people["paula"])["total_cents"] == 10 * 350 + 10 * 200
    assert row_of(view, people["max"])["count"] == 10 and view["totals"]["marks"] == 30
    assert await flow.db.event_tally_marks.count_documents({"event_id": event["id"], "device_label": "Garage"}) == 20


@pytest.mark.asyncio
async def test_the_terminal_access_opens_nothing_else(flow):
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    token = term["token"]
    # Ein zweites Event (Entwurf) mit eigenem Terminal.
    flow.act_as(leitung)
    other = (await flow.post("/api/events", json={"name": "Vorstandssitzung", "status": "draft", "visibility": "public",
                                                    "start_date": (START + timedelta(days=3)).isoformat()})).json()
    await enable(flow, leitung, other, drinks=(("Kaffee", "1"),))
    other_term = await terminal(flow, leitung, other)
    flow.act_as(None)
    # Keine Event-Seite, keine TV-Tafel, kein anderes Event.
    assert (await flow.get(f"/api/events/{other['id']}", params={"access": other_term["token"]})).status_code == 404
    assert (await flow.get(f"/api/events/{event['id']}/display", params={"key": token})).status_code == 403
    assert (await flow.get(f"/api/events/{other['id']}/tally/terminal", params={"key": token})).status_code == 403
    assert (await flow.get(f"/api/events/{event['id']}/tally/terminal", params={"key": "falsch"})).status_code == 403
    assert (await flow.get(f"/api/events/{event['id']}/tally/terminal")).status_code == 403
    # Keine Verwaltung, keine eigenen Striche ohne Konto.
    for method, url in (("get", f"/api/admin/events/{event['id']}/tally"), ("put", f"/api/admin/events/{event['id']}/tally"),
                        ("get", f"/api/admin/events/{event['id']}/tally/export"), ("post", f"/api/admin/events/{event['id']}/tally/close"),
                        ("get", f"/api/admin/events/{event['id']}/tally/guests/{key_of(people['paula'])}/marks"), ("get", "/api/admin/tallies")):
        response = await getattr(flow, method)(url, params={"key": token}, **({"json": {"enabled": False}} if method == "put" else {}))
        assert response.status_code == 401, (url, response.status_code)
    # Striche nur für Angemeldete dieses Events - nicht für die Warteliste, nicht für Fremde, nie über einen Konto-Schlüssel.
    assert (await terminal_mark(flow, event, token, people["otto"], drinks["Bier"])).status_code == 403
    assert (await terminal_mark(flow, event, token, people["fremd"], drinks["Bier"])).status_code == 403
    for guest in ("admin:alles", key_of(people["paula"])):
        response = await flow.post(f"/api/events/{event['id']}/tally/terminal/marks", params={"key": token},
                                   json={"guest_key": guest, "drink_id": drinks["Bier"]["id"]})
        assert response.status_code == 400, guest
    stranger = await handle_of(flow, event, people["fremd"])
    assert (await flow.get(f"/api/events/{event['id']}/tally/terminal/guests/{stranger}", params={"key": token})).status_code == 403
    # Der Terminal-Zugang steht nicht bei den allgemeinen Speziallinks.
    flow.act_as(leitung)
    links = (await flow.get("/api/access-links", params={"target_type": "event", "target_id": event["id"]})).json()
    assert links == []
    assert [row["label"] for row in (await admin(flow, leitung, event))["terminals"]] == ["Tablet Bar"]
    # Widerrufen: ab sofort nichts mehr.
    revoked = await flow.delete(f"/api/admin/events/{event['id']}/tally/terminals/{term['id']}")
    assert revoked.status_code == 200
    flow.act_as(None)
    assert (await flow.get(f"/api/events/{event['id']}/tally/terminal", params={"key": token})).status_code == 403
    assert (await terminal_mark(flow, event, token, people["paula"], drinks["Bier"])).status_code == 403


@pytest.mark.asyncio
async def test_same_names_get_a_tag_at_the_terminal(flow):
    """Fabian, 29.11.: zweimal „Anna“ ist am Tablet nicht zu unterscheiden - Nachname-Anfang, sonst Benutzername, nie Mail."""
    leitung, event, _people = await setup_event(flow, max_participants=10)
    annas = [await person(flow, "Anna", last_name="Berger"), await person(flow, "Anna")]
    for anna in annas:
        flow.act_as(anna)
        assert (await flow.post(f"/api/events/{event['id']}/registrations", json={"companion_count": 0})).status_code == 200
    await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    flow.act_as(None)
    view = (await flow.get(f"/api/events/{event['id']}/tally/terminal", params={"key": term["token"]})).json()
    tags = sorted(guest["tag"] for guest in view["guests"] if guest["name"] == "Anna")
    assert tags == ["@Anna", "B."], tags
    assert all(guest["tag"] == "" for guest in view["guests"] if guest["name"] != "Anna")
    assert "@lionsquad-test.at" not in str(view)


@pytest.mark.asyncio
async def test_door_guests_have_their_own_list_and_lose_their_name_after_the_retention(flow):
    """Fabian, 29.11.: an der Tür Eingetragene ohne Konto bekommen eine Kachel und eine eigene Liste."""
    leitung, event, _people = await setup_event(flow, max_participants=10)
    drinks = await enable(flow, leitung, event)
    flow.act_as(leitung)
    walk_in = await flow.post(f"/api/events/{event['id']}/lead/walk-in", json={"display_name": "Gast Tür", "companion_count": 0})
    assert walk_in.status_code == 200, walk_in.text
    term = await terminal(flow, leitung, event)
    flow.act_as(None)
    view = (await flow.get(f"/api/events/{event['id']}/tally/terminal", params={"key": term["token"]})).json()
    door = next(guest for guest in view["guests"] if guest["name"] == "Gast Tür")
    assert door["kind"] == "door" and door["key"] == f"r:{walk_in.json()['id']}"
    response = await terminal_mark(flow, event, term["token"], None, drinks["Bier"], handle=door["key"])
    assert response.status_code == 200 and response.json()["total_cents"] == 350
    key = f"door:{walk_in.json()['id']}"
    row = next(row for row in (await admin(flow, leitung, event))["guests"] if row["key"] == key)
    assert row["kind_label"] == "An der Tür" and row["total_cents"] == 350
    flow.act_as(leitung)
    assert (await flow.put(f"/api/admin/events/{event['id']}/tally/guests/{key}/paid", json={"paid": True})).status_code == 200
    added = await flow.post(f"/api/admin/events/{event['id']}/tally/guests/{key}/marks", json={"drink_id": drinks["Cola"]["id"]})
    assert added.status_code == 200 and added.json()["total_cents"] == 550
    # Nach der Frist des Adminprotokolls bleibt nur die Zählung - wie an der Anmeldung.
    from services import ops_alerts

    removed = await ops_alerts.purge_old_logs(flow.db, now=datetime(2999, 1, 1, tzinfo=timezone.utc))
    assert removed["tally_door_names"] == 3
    names = {row["guest_name"] async for row in flow.db.event_tally_marks.find({"guest_key": key}, {"_id": 0})}
    assert names == {"Teilnehmer"}


@pytest.mark.asyncio
async def test_deleted_accounts_get_no_more_marks(flow):
    """Review #2616-7: die Anmeldung bleibt als „Gelöschter User“ - Striche gibt es dafür keine mehr."""
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    handle = await handle_of(flow, event, people["max"])
    flow.act_as(people["max"])
    assert (await flow.post("/api/dsgvo/anonymize-me")).status_code == 200
    assert (await terminal_mark(flow, event, term["token"], None, drinks["Bier"], handle=handle)).status_code == 403
    flow.act_as(leitung)
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/guests/{key_of(people['max'])}/marks", json={"drink_id": drinks["Bier"]["id"]})
    assert response.status_code == 404
    flow.act_as(None)
    view = (await flow.get(f"/api/events/{event['id']}/tally/terminal", params={"key": term["token"]})).json()
    assert "Gelöschter User" not in [guest["name"] for guest in view["guests"]]


# --------------------------------------------------------------------------- Bezahlt, Rechte, Abschluss, Korrektur
@pytest.mark.asyncio
async def test_paid_keeps_the_collected_amount_and_a_later_mark_reopens(flow):
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    for _ in range(2):
        await own_mark(flow, people["paula"], event, drinks["Bier"])
    flow.act_as(leitung)
    url = f"/api/admin/events/{event['id']}/tally/guests/{key_of(people['paula'])}/paid"
    response = await flow.put(url, json={"paid": True, "amount_cents": 700})
    assert response.status_code == 200 and response.json()["pay_status"] == "paid"
    row = row_of(await admin(flow, leitung, event), people["paula"])
    assert row["pay_label"] == "Bezahlt" and row["paid_by_name"] == "leitung" and row["paid_at"]
    await own_mark(flow, people["paula"], event, drinks["Cola"])
    row = row_of(await admin(flow, leitung, event), people["paula"])
    assert row["pay_status"] == "open" and row["balance_cents"] == 200 and row["paid_cents"] == 700
    flow.act_as(people["paula"])
    own = (await flow.get(f"/api/events/{event['id']}/tally")).json()["guests"][0]
    assert own["paid_cents"] == 700 and own["balance_cents"] == 200
    flow.act_as(leitung)
    assert (await flow.put(url, json={"paid": False})).json()["paid_cents"] == 0
    nothing = f"/api/admin/events/{event['id']}/tally/guests/{key_of(people['lena'])}/paid"
    assert (await flow.put(nothing, json={"paid": True})).status_code == 400, "ohne Striche nichts zu bezahlen"
    actions = [row["action"] async for row in flow.db.audit_logs.find({"target_id": event["id"], "action": {"$regex": "^event.tally.(un)?paid"}})]
    assert actions == ["event.tally.paid", "event.tally.unpaid"]
    view = await admin(flow, leitung, event)
    assert view["totals"] == {"total_cents": 900, "paid_cents": 0, "open_cents": 900, "invoiced_cents": 0,
                              "moved_debt_cents": 0, "moved_credit_cents": 0, "credit_cents": 0, "credit_guests": 0, "cash_cents": 0,
                              "marks": 3, "guests": 1, "open_guests": 1}


@pytest.mark.asyncio
async def test_paid_only_for_guests_of_this_event(flow):
    """Review #2616-8: keine Geisterzeile „Teilnehmer, 50 € bezahlt“ für erfundene Schlüssel."""
    leitung, event, people = await setup_event(flow)
    await enable(flow, leitung, event)
    flow.act_as(leitung)
    base = f"/api/admin/events/{event['id']}/tally/guests"
    assert (await flow.put(f"{base}/user:gibtsnicht/paid", json={"paid": True, "amount_cents": 5000})).status_code == 404
    assert (await flow.put(f"{base}/{key_of(people['fremd'])}/paid", json={"paid": True, "amount_cents": 5000})).status_code == 404
    assert (await flow.put(f"{base}/companion:x/paid", json={"paid": True, "amount_cents": 5000})).status_code == 404
    assert await flow.db.event_tally_payments.count_documents({}) == 0


@pytest.mark.asyncio
async def test_finance_alone_sees_collects_and_exports_but_does_not_manage(flow):
    """Review #2616-3 und Fabian, 29.11.: der Kassier (nur Finanzen) kommt hinein - Getränke und Terminals bleiben bei der
    Turnierleitung."""
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    await own_mark(flow, people["paula"], event, drinks["Bier"])
    kassier = await person(flow, "kassier", areas=["finance"])
    flow.act_as(kassier)
    overview = (await flow.get("/api/admin/tallies")).json()
    assert [row["name"] for row in overview["events"]] == ["Silvesterparty"] and overview["events"][0]["open_cents"] == 350
    assert overview["can_manage"] is False
    view = (await flow.get(f"/api/admin/events/{event['id']}/tally")).json()
    assert view["can_manage"] is False and view["terminals"] == [] and view["totals"]["total_cents"] == 350
    paid = await flow.put(f"/api/admin/events/{event['id']}/tally/guests/{key_of(people['paula'])}/paid", json={"paid": True, "amount_cents": 350})
    assert paid.status_code == 200
    assert (await flow.get(f"/api/admin/events/{event['id']}/tally/export")).status_code == 200
    assert (await flow.get(f"/api/admin/events/{event['id']}/tally/guests/{key_of(people['paula'])}/marks")).status_code == 200
    for method, url, body in (("put", "", {"enabled": False}), ("get", "/products", None), ("post", "/drinks", {"name": "Saft", "price": "1"}),
                              ("post", "/close", None), ("post", "/terminals", {"label": "x"}),
                              ("post", f"/guests/{key_of(people['paula'])}/marks", {"drink_id": drinks["Bier"]["id"]})):
        response = await getattr(flow, method)(f"/api/admin/events/{event['id']}/tally{url}", **({"json": body} if body is not None else {}))
        assert response.status_code == 403, (url, response.status_code)
    # Wer weder Turniere noch Finanzen hat, sieht nichts.
    flow.act_as(people["fremd"])
    assert (await flow.get(f"/api/admin/events/{event['id']}/tally")).status_code == 403
    assert (await flow.get("/api/admin/tallies")).status_code == 403
    flow.act_as(leitung)
    assert (await flow.get("/api/admin/tallies")).json()["can_manage"] is True


@pytest.mark.asyncio
async def test_closing_stops_marks_and_revokes_except_admin_corrections_with_reason(flow):
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    mark = (await own_mark(flow, people["paula"], event, drinks["Bier"])).json()["mark"]
    flow.act_as(leitung)
    closed = await flow.post(f"/api/admin/events/{event['id']}/tally/close")
    assert closed.status_code == 200 and closed.json()["status"] == "closed" and closed.json()["closed_by_name"] == "leitung"
    assert (await own_mark(flow, people["paula"], event, drinks["Bier"])).status_code == 409
    # Der Abschluss widerruft auch die Terminal-Links (Fabian, 30.11.).
    assert (await terminal_mark(flow, event, term["token"], people["max"], drinks["Bier"])).status_code == 403
    flow.act_as(people["paula"])
    assert (await flow.post(f"/api/events/{event['id']}/tally/marks/{mark['id']}/revoke")).status_code == 409
    assert (await flow.get(f"/api/events/{event['id']}/tally")).json()["guests"][0]["marks"][0]["can_revoke"] is False
    # Die Verwaltung korrigiert - nur mit Grund, und es steht im Protokoll.
    flow.act_as(leitung)
    base = f"/api/admin/events/{event['id']}/tally"
    assert (await flow.post(f"{base}/marks/{mark['id']}/revoke", json={})).status_code == 400
    response = await flow.post(f"{base}/marks/{mark['id']}/revoke", json={"reason": "doppelt eingetragen"})
    assert response.status_code == 200 and response.json()["total_cents"] == 0 and response.json()["revoked_count"] == 1
    assert response.json()["marks"][0]["revoke_reason"] == "doppelt eingetragen" and response.json()["marks"][0]["revoked_by_name"] == "leitung"
    assert (await flow.post(f"{base}/guests/{key_of(people['max'])}/marks", json={"drink_id": drinks["Cola"]["id"]})).status_code == 400
    added = await flow.post(f"{base}/guests/{key_of(people['max'])}/marks", json={"drink_id": drinks["Cola"]["id"], "reason": "an der Bar vergessen"})
    assert added.status_code == 200 and added.json()["total_cents"] == 200 and added.json()["marks"][0]["after_close"] is True
    audit = [row["action"] async for row in flow.db.audit_logs.find({"target_id": event["id"], "action": {"$regex": "^event.tally.mark"}})]
    assert audit == ["event.tally.mark_revoke", "event.tally.mark_add"]
    assert row_of(await admin(flow, leitung, event), people["paula"])["revoked_count"] == 1
    # Versehentlich abgeschlossen: wieder öffnen.
    assert (await flow.post(f"{base}/reopen")).json()["status"] == "open"
    assert (await own_mark(flow, people["paula"], event, drinks["Bier"])).status_code == 200


@pytest.mark.asyncio
async def test_the_reason_is_checked_against_the_state_under_the_lock(flow, monkeypatch):
    """Review #2616-10: schließt jemand die Liste, während die Korrektur unterwegs ist, braucht sie trotzdem einen Grund."""
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    original_doc, original_lock = event_tally.tally_doc, event_tally._lock
    inside = {"lock": False}

    @contextlib.asynccontextmanager
    async def watched(db, event_id):
        async with original_lock(db, event_id):
            inside["lock"] = True
            try:
                yield
            finally:
                inside["lock"] = False

    async def closing_meanwhile(db, event_id):
        doc = await original_doc(db, event_id)
        # Vor der Sperre sieht es offen aus, unter der Sperre ist die Liste inzwischen zu.
        return {**doc, "closed_at": "2026-12-31T23:00:00+00:00"} if inside["lock"] and doc else doc

    monkeypatch.setattr(event_tally, "_lock", watched)
    monkeypatch.setattr(event_tally, "tally_doc", closing_meanwhile)
    flow.act_as(leitung)
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/guests/{key_of(people['paula'])}/marks", json={"drink_id": drinks["Bier"]["id"]})
    assert response.status_code == 400 and "Grund" in response.json()["detail"]
    assert await flow.db.event_tally_marks.count_documents({}) == 0


@pytest.mark.asyncio
async def test_admin_sees_marks_with_protocol_and_exports_csv_with_official_dates(flow):
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    await terminal_mark(flow, event, term["token"], people["paula"], drinks["Bier"])
    await own_mark(flow, people["paula"], event, drinks["Cola"])
    flow.act_as(leitung)
    detail = (await flow.get(f"/api/admin/events/{event['id']}/tally/guests/{key_of(people['paula'])}/marks")).json()
    assert [(row["drink_name"], row["via_label"], row["device_label"]) for row in detail["marks"]] == [
        ("Cola", "Handy/Website", ""), ("Bier", "Terminal", "Tablet Bar")]
    assert detail["marks"][0]["created_by_name"] == "paula" and detail["name"] == "paula"
    response = await flow.get(f"/api/admin/events/{event['id']}/tally/export")
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/csv")
    lines = response.text.lstrip("﻿").splitlines()
    assert lines[0] == "Name;Art;Angemeldet;Striche;Summe €;Bezahlt €;Offen €;Guthaben €;Stand;Abgehakt am;Abgehakt von;Vom letzten Mal €;Auf Rechnung €;Auf nächste Liste €"
    assert "paula;Angemeldet;ja;2;5,50;0,00;5,50;0,00;Offen;;;0,00;0,00;0,00" in lines
    assert not any("@" in line for line in lines), "keine Mail-Adressen"
    marks = (await flow.get(f"/api/admin/events/{event['id']}/tally/export", params={"view": "marks"})).text.lstrip("﻿").splitlines()
    assert marks[0] == "Name;Getränk;Preis €;Gesetzt am;Weg;Gerät;Zurückgenommen am;Grund"
    assert marks[1].startswith("paula;Bier;3,50;31.12.2026 21:") and marks[1].endswith(";Terminal;Tablet Bar;;")
    assert await flow.db.audit_logs.count_documents({"action": "event.tally.export", "target_id": event["id"]}) == 2


@pytest.mark.asyncio
async def test_an_event_with_marks_or_payments_cannot_be_deleted(flow, monkeypatch):
    from services import event_changes

    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    mark = (await own_mark(flow, people["paula"], event, drinks["Bier"])).json()["mark"]
    flow.act_as(leitung)
    # Ein Getränk mit Strichen lässt sich nur deaktivieren.
    kept = await flow.delete(f"/api/admin/events/{event['id']}/tally/drinks/{drinks['Bier']['id']}")
    removed = await flow.delete(f"/api/admin/events/{event['id']}/tally/drinks/{drinks['Cola']['id']}")
    assert kept.status_code == 409 and removed.status_code == 200

    # Die Anmeldungen allein sperren das Löschen schon (#2118) - hier zählt nur, was die Strichliste dazu sagt.
    async def nothing_else(_db, _event):
        return None

    monkeypatch.setattr(event_changes, "delete_block_reason", nothing_else)
    response = await flow.delete(f"/api/events/{event['id']}")
    assert response.status_code == 409 and "Strichliste" in response.json()["detail"]
    # Review #2616-8: auch ein zurückgenommener Strich und ein „bezahlt“ sind Nachweise.
    flow.act_as(people["paula"])
    await flow.post(f"/api/events/{event['id']}/tally/marks/{mark['id']}/revoke")
    flow.act_as(leitung)
    still = await flow.delete(f"/api/events/{event['id']}")
    assert still.status_code == 409
    await flow.db.event_tally_marks.delete_many({"event_id": event["id"]})
    await flow.db.event_tally_payments.insert_one({"event_id": event["id"], "guest_key": key_of(people["paula"]), "paid_cents": 0})
    paid_only = await flow.delete(f"/api/events/{event['id']}")
    assert paid_only.status_code == 409
    await flow.db.event_tally_payments.delete_many({"event_id": event["id"]})
    deleted = await flow.delete(f"/api/events/{event['id']}")
    assert deleted.status_code == 200
    assert await flow.db.event_tallies.count_documents({"event_id": event["id"]}) == 0


# --------------------------------------------------------------------------- Datenschutz
@pytest.mark.asyncio
async def test_export_names_the_own_marks_and_erasure_keeps_amounts_without_the_name(flow):
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    await terminal_mark(flow, event, term["token"], people["paula"], drinks["Bier"])
    await own_mark(flow, people["paula"], event, drinks["Cola"])
    flow.act_as(leitung)
    await flow.put(f"/api/admin/events/{event['id']}/tally/guests/{key_of(people['paula'])}/paid", json={"paid": True, "amount_cents": 550})
    flow.act_as(people["paula"])
    export = (await flow.get("/api/dsgvo/export-my-data")).json()
    assert [(row["drink_name"], row["created_via"]) for row in export["event_tally_marks"]] == [("Bier", "terminal"), ("Cola", "web")]
    assert export["event_tally_payments"][0]["paid_cents"] == 550
    assert leitung["id"] not in str(export["event_tally_marks"]) + str(export["event_tally_payments"]), "keine Kennungen anderer"
    assert term["id"] not in str(export["event_tally_marks"]), "auch nicht die des Terminals"

    assert (await flow.post("/api/dsgvo/anonymize-me")).status_code == 200
    rows = await flow.db.event_tally_marks.find({"user_id": people["paula"]["id"]}, {"_id": 0}).to_list(10)
    assert len(rows) == 2 and {row["guest_name"] for row in rows} == {"Gelöschter User"} and all(row["anonymized_at"] for row in rows)
    payment = await flow.db.event_tally_payments.find_one({"user_id": people["paula"]["id"]}, {"_id": 0})
    assert payment["guest_name"] == "Gelöschter User" and payment["paid_cents"] == 550
    view = await admin(flow, leitung, event)
    assert view["totals"]["total_cents"] == 550 and view["totals"]["paid_cents"] == 550, "die Kasse stimmt weiter"
    assert "paula" not in str(view["guests"])


# --------------------------------------------------------------------------- Nachprüfung (30.11.)
@pytest.mark.asyncio
async def test_paid_needs_key_and_registration_to_match(flow):
    """Nachprüfung B: „user:walkin:<Anmeldung>“ findet zwar die Tür-Anmeldung, ist aber kein Gast - 404."""
    leitung, event, _people = await setup_event(flow, max_participants=10)
    await enable(flow, leitung, event)
    flow.act_as(leitung)
    walk_in = (await flow.post(f"/api/events/{event['id']}/lead/walk-in", json={"display_name": "Gast Tür", "companion_count": 0})).json()
    base = f"/api/admin/events/{event['id']}/tally/guests"
    for key in (f"user:walkin:{walk_in['id']}", f"door:{walk_in['id']}x"):
        response = await flow.put(f"{base}/{key}/paid", json={"paid": True, "amount_cents": 350})
        assert response.status_code == 404, key
    assert await flow.db.event_tally_payments.count_documents({}) == 0


@pytest.mark.asyncio
async def test_without_categories_the_goods_are_offered_and_nothing_keeps_running(flow, fake, monkeypatch):
    """Nachprüfung C: scheitert die Kategorien-Abfrage (Modul aus, 501), gelten die Waren. Scheitert die Waren-Abfrage, wird
    die Kategorien-Abfrage beendet."""
    await connect(flow)
    leitung, event, _people = await setup_event(flow)
    original = dolibarr_client.DolibarrClient.categories

    async def module_off(self, kind="customer"):
        if kind == "product":
            raise dolibarr_client.DolibarrError("module_off", 501)
        return await original(self, kind)

    monkeypatch.setattr(dolibarr_client.DolibarrClient, "categories", module_off)
    flow.act_as(leitung)
    products = (await flow.get(f"/api/admin/events/{event['id']}/tally/products")).json()
    assert products["available"] is True and products["source"] == "goods" and [item["id"] for item in products["products"]] == [31, 32]

    cancelled = {"categories": False}

    async def slow_categories(self, kind="customer"):
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            cancelled["categories"] = True
            raise
        return []

    async def broken_goods(self, **_kwargs):
        raise dolibarr_client.DolibarrError("unavailable", 503)

    monkeypatch.setattr(dolibarr_client.DolibarrClient, "categories", slow_categories)
    monkeypatch.setattr(dolibarr_client.DolibarrClient, "products", broken_goods)
    products = (await flow.get(f"/api/admin/events/{event['id']}/tally/products")).json()
    assert products["available"] is False and "nicht erreichbar" in products["reason_text"]
    await asyncio.sleep(0)
    assert cancelled["categories"] is True, "die andere Abfrage läuft nicht im Hintergrund weiter"


@pytest.mark.asyncio
async def test_a_single_product_waits_at_most_the_same_limit(flow, fake, monkeypatch):
    """Nachprüfung D: auch das einzelne Produkt hängt nie länger als die Zeitgrenze der Auswahl."""
    await connect(flow)
    leitung, event, _people = await setup_event(flow)
    monkeypatch.setattr(event_tally, "PRODUCT_WAIT_SECONDS", 0.05)

    async def slow(self, product_id):
        await asyncio.sleep(1)
        return {}

    monkeypatch.setattr(dolibarr_client.DolibarrClient, "product", slow)
    flow.act_as(leitung)
    await flow.put(f"/api/admin/events/{event['id']}/tally", json={"enabled": True})
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 31})
    assert response.status_code == 504 and "zu langsam" in response.json()["detail"]


@pytest.mark.asyncio
async def test_door_names_go_with_the_retention_of_the_registration(flow):
    """Nachprüfung E: die Frist zählt ab der Anmeldung (bzw. dem Event, wenn sie gelöscht ist) - nicht ab dem Strich."""
    from services import ops_alerts

    leitung, event, _people = await setup_event(flow, max_participants=10)
    drinks = await enable(flow, leitung, event)
    flow.act_as(leitung)
    old = (await flow.post(f"/api/events/{event['id']}/lead/walk-in", json={"display_name": "Gast Alt", "companion_count": 0})).json()
    new = (await flow.post(f"/api/events/{event['id']}/lead/walk-in", json={"display_name": "Gast Neu", "companion_count": 0})).json()
    gone = (await flow.post(f"/api/events/{event['id']}/lead/walk-in", json={"display_name": "Gast Weg", "companion_count": 0})).json()
    for walk_in in (old, new, gone):
        await flow.post(f"/api/admin/events/{event['id']}/tally/guests/door:{walk_in['id']}/marks", json={"drink_id": drinks["Bier"]["id"]})
    # Die alte Anmeldung ist alt, der Strich aber frisch; die gelöschte Anmeldung hängt an einem alten Event.
    await flow.db.event_registrations.update_one({"id": old["id"]}, {"$set": {"created_at": "2020-01-01T00:00:00+00:00"}})
    await flow.db.event_registrations.delete_one({"id": gone["id"]})
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"created_at": "2020-01-01T00:00:00+00:00"}})
    removed = await ops_alerts.purge_old_logs(flow.db, now=datetime(2026, 12, 31, tzinfo=timezone.utc))
    names = {row["guest_key"]: row["guest_name"] async for row in flow.db.event_tally_marks.find({"guest_kind": "door"}, {"_id": 0})}
    assert names == {f"door:{old['id']}": "Teilnehmer", f"door:{new['id']}": "Gast Neu", f"door:{gone['id']}": "Teilnehmer"}
    assert removed["tally_door_names"] == 2


@pytest.mark.asyncio
async def test_an_event_without_a_readable_start_has_no_open_window(flow):
    """Nachprüfung F: ohne lesbaren Beginn bleiben Handy und Terminal zu, mit Hinweis - die Verwaltung trägt weiter ein."""
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"start_date": "kein Datum", "end_date": None}})
    response = await own_mark(flow, people["paula"], event, drinks["Bier"])
    assert response.status_code == 409 and "Beginn" in response.json()["detail"]
    flow.act_as(None)
    view = (await flow.get(f"/api/events/{event['id']}/tally/terminal", params={"key": term["token"]})).json()
    assert view["window"] == "none" and view["guests"] == [] and "Beginn" in view["window_text"]
    flow.act_as(leitung)
    added = await flow.post(f"/api/admin/events/{event['id']}/tally/guests/{key_of(people['paula'])}/marks", json={"drink_id": drinks["Bier"]["id"]})
    assert added.status_code == 200


@pytest.mark.asyncio
async def test_closing_revokes_every_terminal_and_reopening_brings_none_back(flow):
    """Fabian, 30.11.: beim Abschluss alle Terminal-Links widerrufen, mit Protokoll - beim Wieder-Öffnen kommen sie nicht zurück."""
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    bar, garage = await terminal(flow, leitung, event, "Bar"), await terminal(flow, leitung, event, "Garage")
    flow.act_as(leitung)
    closed = (await flow.post(f"/api/admin/events/{event['id']}/tally/close")).json()
    assert closed["terminals"] == []
    audit = [row async for row in flow.db.audit_logs.find({"target_id": event["id"], "action": "event.tally.terminal_revoke"}, {"_id": 0})]
    assert sorted(row["data"]["access_link_id"] for row in audit) == sorted([bar["id"], garage["id"]])
    assert all(row["data"]["reason"] == "abgeschlossen" for row in audit)
    close_audit = await flow.db.audit_logs.find_one({"target_id": event["id"], "action": "event.tally.close"}, {"_id": 0})
    assert close_audit["data"]["terminals_revoked"] == 2
    reopened = (await flow.post(f"/api/admin/events/{event['id']}/tally/reopen")).json()
    assert reopened["status"] == "open" and reopened["terminals"] == []
    flow.act_as(None)
    assert (await flow.get(f"/api/events/{event['id']}/tally/terminal", params={"key": bar["token"]})).status_code == 403
    assert (await terminal_mark(flow, event, garage["token"], people["paula"], drinks["Bier"])).status_code == 403
    fresh = await terminal(flow, leitung, event, "Neu")
    assert (await terminal_mark(flow, event, fresh["token"], people["paula"], drinks["Bier"])).status_code == 200


# --------------------------------------------------------------------------- Begleitpersonen (#2615)
COMPANION_EVENT = {"allow_companions": True, "max_companions_per_registration": 2}


async def with_companions(flow, event, user, names=("Gast Anna", "Gast Ben")):
    """Die Person bringt Begleitungen mit Namen mit - Anna mit Mail-Adresse, die nie am Terminal stehen darf."""
    flow.act_as(user)
    companions = [{"name": name, **({"email": "anna@gast-test.at"} if index == 0 else {})} for index, name in enumerate(names)]
    response = await flow.patch(f"/api/events/{event['id']}/registrations/me", json={"companions": companions})
    assert response.status_code == 200, response.text
    registration = await flow.db.event_registrations.find_one({"event_id": event["id"], "user_id": user["id"]}, {"_id": 0})
    return {item["name"]: item for item in registration["companions"]}


async def terminal_guests(flow, event, token):
    flow.act_as(None)
    response = await flow.get(f"/api/events/{event['id']}/tally/terminal", params={"key": token})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.asyncio
async def test_companions_get_their_own_tile_list_and_paid(flow):
    """Begleitpersonen zahlen selbst: eigene Kachel mit „Begleitung von …“, eigene Liste, eigenes „bezahlt“."""
    leitung, event, people = await setup_event(flow, max_participants=10, **COMPANION_EVENT)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    companions = await with_companions(flow, event, people["paula"])
    view = await terminal_guests(flow, event, term["token"])
    anna = next(guest for guest in view["guests"] if guest["name"] == "Gast Anna")
    assert anna == {"key": f"c:{companions['Gast Anna']['id']}", "kind": "companion", "name": "Gast Anna", "tag": "Begleitung von paula"}
    response = await terminal_mark(flow, event, term["token"], None, drinks["Bier"], handle=anna["key"])
    assert response.status_code == 200 and response.json()["total_cents"] == 350 and response.json()["guest"]["name"] == "Gast Anna"
    key = f"companion:{companions['Gast Anna']['id']}"
    view = await admin(flow, leitung, event)
    row = next(row for row in view["guests"] if row["key"] == key)
    assert row["kind_label"] == "Begleitung" and row["total_cents"] == 350 and row["tag"] == "Begleitung von paula"
    assert row_of(view, people["paula"])["total_cents"] == 0, "die Begleitung zahlt selbst"
    flow.act_as(leitung)
    paid = await flow.put(f"/api/admin/events/{event['id']}/tally/guests/{key}/paid", json={"paid": True, "amount_cents": 350})
    assert paid.status_code == 200 and paid.json()["pay_status"] == "paid" and paid.json()["name"] == "Gast Anna"
    added = await flow.post(f"/api/admin/events/{event['id']}/tally/guests/{key}/marks", json={"drink_id": drinks["Cola"]["id"]})
    assert added.status_code == 200 and added.json()["total_cents"] == 550


@pytest.mark.asyncio
async def test_the_terminal_shows_only_the_companion_name(flow):
    """Kein Datenleck: Mail-Adresse, Link und Konto einer Begleitung stehen nie am Terminal oder in seinen Antworten."""
    leitung, event, people = await setup_event(flow, max_participants=10, **COMPANION_EVENT)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    companions = await with_companions(flow, event, people["paula"])
    view = await terminal_guests(flow, event, term["token"])
    assert "Gast Anna" in [guest["name"] for guest in view["guests"]]
    handle = f"c:{companions['Gast Anna']['id']}"
    flow.act_as(None)
    guest = (await flow.get(f"/api/events/{event['id']}/tally/terminal/guests/{handle}", params={"key": term["token"]})).json()
    marked = (await terminal_mark(flow, event, term["token"], None, drinks["Bier"], handle=handle)).json()
    text = str(view) + str(guest) + str(marked)
    assert "anna@gast-test.at" not in text and "@gast-test" not in text
    assert people["paula"]["id"] not in text and "link_id" not in text and "user_id" not in text


@pytest.mark.asyncio
async def test_a_companion_of_another_event_gets_nothing(flow):
    leitung, event, people = await setup_event(flow, max_participants=10, **COMPANION_EVENT)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    flow.act_as(leitung)
    other = (await flow.post("/api/events", json={"name": "Neujahrsbrunch", "status": "registration_open", "visibility": "public",
                                                    "has_registration": True, "start_date": BEGIN.isoformat(), **COMPANION_EVENT})).json()
    flow.act_as(people["max"])
    assert (await flow.post(f"/api/events/{other['id']}/registrations", json={"companion_count": 0})).status_code == 200
    foreign = await with_companions(flow, other, people["max"], names=("Gast Fremd",))
    own = await with_companions(flow, event, people["paula"], names=("Gast Eigen",))
    # Die eigene Begleitung geht - die fremde nicht, weder am Terminal noch in der Verwaltung.
    assert (await terminal_mark(flow, event, term["token"], None, drinks["Bier"], handle=f"c:{own['Gast Eigen']['id']}")).status_code == 200
    assert (await terminal_mark(flow, event, term["token"], None, drinks["Bier"], handle=f"c:{foreign['Gast Fremd']['id']}")).status_code == 403
    flow.act_as(leitung)
    key = f"companion:{foreign['Gast Fremd']['id']}"
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/guests/{key}/marks", json={"drink_id": drinks["Bier"]["id"]})).status_code == 404
    assert (await flow.put(f"/api/admin/events/{event['id']}/tally/guests/{key}/paid", json={"paid": True, "amount_cents": 350})).status_code == 404
    assert "Gast Fremd" not in [guest["name"] for guest in (await terminal_guests(flow, event, term["token"]))["guests"]]


@pytest.mark.asyncio
async def test_a_removed_companion_loses_tile_and_marks_stay_with_the_admin(flow):
    """Abgesagt (aus der Anmeldung genommen): keine Kachel, kein neuer Strich - die gesetzten Striche bleiben in der Kasse."""
    leitung, event, people = await setup_event(flow, max_participants=10, **COMPANION_EVENT)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    companions = await with_companions(flow, event, people["paula"])
    handle = f"c:{companions['Gast Ben']['id']}"
    assert (await terminal_mark(flow, event, term["token"], None, drinks["Bier"], handle=handle)).status_code == 200
    flow.act_as(people["paula"])
    anna = companions["Gast Anna"]
    assert (await flow.patch(f"/api/events/{event['id']}/registrations/me",
                             json={"companions": [{"id": anna["id"], "name": anna["name"]}]})).status_code == 200
    assert "Gast Ben" not in [guest["name"] for guest in (await terminal_guests(flow, event, term["token"]))["guests"]]
    assert (await terminal_mark(flow, event, term["token"], None, drinks["Bier"], handle=handle)).status_code == 403
    row = next(row for row in (await admin(flow, leitung, event))["guests"] if row["key"] == f"companion:{companions['Gast Ben']['id']}")
    assert row["total_cents"] == 350 and row["registered"] is False and row["name"] == "Gast Ben"
    # Meldet sich die anmeldende Person ab, gehen auch die Kacheln ihrer Begleitungen.
    flow.act_as(people["paula"])
    cancelled = await flow.delete(f"/api/events/{event['id']}/registrations/me")
    assert cancelled.status_code in (200, 204)
    assert "Gast Anna" not in [guest["name"] for guest in (await terminal_guests(flow, event, term["token"]))["guests"]]


@pytest.mark.asyncio
async def test_an_erased_companion_gets_no_more_marks_and_loses_the_name(flow):
    """Gelöscht bzw. geschwärzt: die Kontolöschung der anmeldenden Person schwärzt ihre Begleitungen - keine Kachel, kein
    Strich, und an den Strichen steht der Name nicht mehr."""
    leitung, event, people = await setup_event(flow, max_participants=10, **COMPANION_EVENT)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    companions = await with_companions(flow, event, people["max"])
    handle = f"c:{companions['Gast Anna']['id']}"
    assert (await terminal_mark(flow, event, term["token"], None, drinks["Bier"], handle=handle)).status_code == 200
    flow.act_as(people["max"])
    assert (await flow.post("/api/dsgvo/anonymize-me")).status_code == 200
    names = [guest["name"] for guest in (await terminal_guests(flow, event, term["token"]))["guests"]]
    assert "Gast Anna" not in names and "Begleitung" not in names
    assert (await terminal_mark(flow, event, term["token"], None, drinks["Bier"], handle=handle)).status_code == 403
    flow.act_as(leitung)
    key = f"companion:{companions['Gast Anna']['id']}"
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/guests/{key}/marks", json={"drink_id": drinks["Bier"]["id"]})).status_code == 404
    names = {row["guest_name"] async for row in flow.db.event_tally_marks.find({"guest_key": key}, {"_id": 0})}
    assert names == {"Begleitung"}, "an den Strichen steht der Name nicht mehr"

@pytest.mark.asyncio
async def test_companion_names_at_the_marks_go_with_the_retention_of_the_registration(flow):
    """Frist (#2615): sind die Begleitungen in der Anmeldung geschwärzt, verlieren auch ihre Striche den Namen."""
    from services import ops_alerts

    leitung, event, people = await setup_event(flow, max_participants=10, **COMPANION_EVENT)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    companions = await with_companions(flow, event, people["lena"])
    key = f"companion:{companions['Gast Ben']['id']}"
    assert (await terminal_mark(flow, event, term["token"], None, drinks["Bier"], handle=f"c:{companions['Gast Ben']['id']}")).status_code == 200
    flow.act_as(leitung)
    await flow.put(f"/api/admin/events/{event['id']}/tally/guests/{key}/paid", json={"paid": True, "amount_cents": 350})
    await flow.db.event_registrations.update_many({"event_id": event["id"]}, {"$set": {"created_at": "2020-01-01T00:00:00+00:00"}})
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"start_date": "2020-01-02T18:00:00+00:00", "end_date": "2020-01-02T23:00:00+00:00"}})
    removed = await ops_alerts.purge_old_logs(flow.db, now=datetime(2026, 12, 31, tzinfo=timezone.utc))
    assert removed["companion_names"] >= 1 and removed["tally_companion_names"] == 2
    assert {row["guest_name"] async for row in flow.db.event_tally_marks.find({"guest_key": key}, {"_id": 0})} == {"Begleitung"}
    assert (await flow.db.event_tally_payments.find_one({"guest_key": key}, {"_id": 0}))["paid_cents"] == 350, "der Betrag bleibt"
