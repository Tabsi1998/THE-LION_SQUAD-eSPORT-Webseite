"""Getränke-Strichliste am Event (#2616, Stufe 1): Getränke aus Dolibarr, Striche am Handy und am Terminal vor Ort.

- Je Event an/aus; ohne Strichliste bekommt die Event-Seite kein ``tally`` - alles wie vorher.
- Getränke kommen aus den Dolibarr-Produkten (Fake, nie echt) mit Momentaufnahme von Name und Preis; ohne Dolibarr ein
  klarer Hinweis und der gekennzeichnete eigene Eintrag.
- Ein Strich ist eine Zeile, je Tipp eine Kennung: gleichzeitige Striche gehen nie verloren, ein Doppeltipp zählt einmal.
- Zurücknehmen: am Handy die eigenen, am Terminal nur den letzten und nur von diesem Terminal; die Verwaltung jeden -
  nach dem Abschluss nur mit Grund. Alles mit Protokoll.
- „bezahlt“ hält den kassierten Betrag fest; ein Strich danach macht wieder offen.
- Der Terminal-Zugang liest Namen und Getränke und setzt Striche - sonst bekommt er 403.
- Kontolöschung und Auskunft: Striche gehören zur Person, Beträge bleiben für die Kasse.

Namen sind erfunden; es wird nichts verschickt, Dolibarr ist der Fake. Die Uhr steht (jeder Aufruf eine Sekunde weiter).
"""
import asyncio
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dolibarr_fake import API_KEY, BASE_URL, FakeDolibarr  # noqa: E402
from flow_harness import make_flow  # noqa: E402
from services import dolibarr_client, event_tally  # noqa: E402
from services.secret_store import encrypt_secret  # noqa: E402

START = datetime(2026, 12, 31, 20, 0, tzinfo=timezone.utc)


class Clock:
    """Feste Uhr, die bei jedem Ablesen eine Sekunde weitergeht - die Reihenfolge der Striche ist eindeutig."""

    def __init__(self, start: datetime):
        self.moment = start

    def __call__(self) -> datetime:
        self.moment += timedelta(seconds=1)
        return self.moment


@pytest_asyncio.fixture
async def flow(monkeypatch):
    monkeypatch.setattr(event_tally, "now_utc", Clock(START))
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
    return instance


async def connect(flow):
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {
        "id": "dolibarr", "mode": "live", "environment": "production", "base_url": BASE_URL,
        "api_key": encrypt_secret(API_KEY), "instance": "verein", "entity": 1, "write_enabled": True,
    }}, upsert=True)


async def person(flow, name, *, role="player"):
    user = await flow.add_user(role=role, name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"email": f"{name}@lionsquad-test.at"}})
    return user


async def setup_event(flow, *, status="registration_open", max_participants=3):
    """Drei Plätze: paula, max und lena sind dabei, otto steht auf der Warteliste, fremd ist nicht angemeldet."""
    leitung = await person(flow, "leitung", role="tournament_admin")
    flow.act_as(leitung)
    payload = {"name": "Silvesterparty", "status": status, "visibility": "public", "has_registration": True,
               "max_participants": max_participants, "location": "Vereinsheim", "start_date": (START + timedelta(days=1)).isoformat()}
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


async def own_mark(flow, user, event, drink, tap=None):
    flow.act_as(user)
    return await flow.post(f"/api/events/{event['id']}/tally/marks", json={"drink_id": drink["id"], **({"tap_id": tap} if tap else {})})


async def terminal_mark(flow, event, token, user, drink, tap=None):
    flow.act_as(None)
    return await flow.post(f"/api/events/{event['id']}/tally/terminal/marks", params={"key": token},
                           json={"guest_key": key_of(user), "drink_id": drink["id"], **({"tap_id": tap} if tap else {})})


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
async def test_drinks_come_from_dolibarr_with_a_snapshot_of_name_and_price(flow, fake):
    await connect(flow)
    leitung, event, _people = await setup_event(flow)
    flow.act_as(leitung)
    products = (await flow.get(f"/api/admin/events/{event['id']}/tally/products")).json()
    assert products["available"] is True
    assert [(item["id"], item["label"], item["amount_cents"], item["kind"]) for item in products["products"]] == [
        (34, "Becherpfand", 100, "service"), (31, "Bier 0,5", 350, "product"), (32, "Spritzer", 250, "product"),
    ], "Waren und Leistungen, nur verkaufbare, nach Namen, Bruttopreis in Cent"
    await flow.put(f"/api/admin/events/{event['id']}/tally", json={"enabled": True})
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 31})
    assert response.status_code == 200, response.text
    drink = response.json()["drinks"][0]
    assert drink["name"] == "Bier 0,5" and drink["price_cents"] == 350 and drink["source"] == "dolibarr" and drink["product_id"] == 31
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 31})).status_code == 409
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 33})).status_code == 409
    assert (await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": 99})).status_code == 404
    assert await flow.db.audit_logs.count_documents({"action": "event.tally.drink_add", "target_id": event["id"]}) == 1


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


# --------------------------------------------------------------------------- Terminal
@pytest.mark.asyncio
async def test_the_terminal_shows_names_and_drinks_marks_and_tells_the_own_sum_briefly(flow):
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    term = await terminal(flow, leitung, event)
    assert term["path"].startswith(f"/display/event/{event['id']}/strichliste?key=") and term["token"]
    flow.act_as(None)
    view = (await flow.get(f"/api/events/{event['id']}/tally/terminal", params={"key": term["token"]})).json()
    assert [guest["name"] for guest in view["guests"]] == ["lena", "max", "paula"], "nur Angemeldete, nach Namen, ohne Warteliste"
    assert set(view["guests"][0]) == {"key", "kind", "name"}, "keine Summen, keine Konten"
    assert [drink["name"] for drink in view["drinks"]] == ["Bier", "Cola"]
    response = await terminal_mark(flow, event, term["token"], people["paula"], drinks["Bier"])
    assert response.status_code == 200 and response.json()["total_cents"] == 350 and response.json()["guest"]["name"] == "paula"
    stored = await flow.db.event_tally_marks.find_one({"id": response.json()["mark"]["id"]}, {"_id": 0})
    assert stored["created_via"] == "terminal" and stored["device_label"] == "Tablet Bar" and stored["created_by"] is None
    # Der letzte Strich dieses Terminals lässt sich zurücknehmen - ein älterer nicht.
    second = await terminal_mark(flow, event, term["token"], people["paula"], drinks["Cola"])
    guest = (await flow.get(f"/api/events/{event['id']}/tally/terminal/guests/{key_of(people['paula'])}", params={"key": term["token"]})).json()
    assert guest["last_mark"]["id"] == second.json()["mark"]["id"] and "total_cents" not in guest
    old = await flow.post(f"/api/events/{event['id']}/tally/terminal/marks/{response.json()['mark']['id']}/revoke", params={"key": term["token"]})
    assert old.status_code == 409
    undo = await flow.post(f"/api/events/{event['id']}/tally/terminal/marks/{second.json()['mark']['id']}/revoke", params={"key": term["token"]})
    assert undo.status_code == 200 and undo.json()["total_cents"] == 350
    stored = await flow.db.event_tally_marks.find_one({"id": second.json()["mark"]["id"]}, {"_id": 0})
    assert stored["revoked_via"] == "terminal" and stored["revoked_device_label"] == "Tablet Bar"
    # Am Handy gesetzt: am Terminal nicht zurückzunehmen.
    web = await own_mark(flow, people["paula"], event, drinks["Bier"])
    flow.act_as(None)
    refused = await flow.post(f"/api/events/{event['id']}/tally/terminal/marks/{web.json()['mark']['id']}/revoke", params={"key": term["token"]})
    assert refused.status_code == 403
    guest = (await flow.get(f"/api/events/{event['id']}/tally/terminal/guests/{key_of(people['paula'])}", params={"key": term["token"]})).json()
    assert guest["last_mark"] is None


@pytest.mark.asyncio
async def test_simultaneous_marks_at_two_terminals_and_the_phone_all_count(flow):
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    bar, garage = await terminal(flow, leitung, event, "Bar"), await terminal(flow, leitung, event, "Garage")
    calls = []
    for index in range(10):
        calls.append(terminal_mark(flow, event, bar["token"], people["paula"], drinks["Bier"]))
        calls.append(terminal_mark(flow, event, garage["token"], people["paula"], drinks["Cola"]))
        calls.append(terminal_mark(flow, event, garage["token"], people["max"], drinks["Bier"]))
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
                        ("get", f"/api/admin/events/{event['id']}/tally/guests/{key_of(people['paula'])}/marks")):
        response = await getattr(flow, method)(url, params={"key": token}, **({"json": {"enabled": False}} if method == "put" else {}))
        assert response.status_code == 401, (url, response.status_code)
    # Striche nur für Angemeldete dieses Events - nicht für die Warteliste, nicht für Fremde, nicht für unbekannte Arten.
    assert (await terminal_mark(flow, event, token, people["otto"], drinks["Bier"])).status_code == 403
    assert (await terminal_mark(flow, event, token, people["fremd"], drinks["Bier"])).status_code == 403
    response = await flow.post(f"/api/events/{event['id']}/tally/terminal/marks", params={"key": token},
                               json={"guest_key": "admin:alles", "drink_id": drinks["Bier"]["id"]})
    assert response.status_code == 400
    assert (await flow.get(f"/api/events/{event['id']}/tally/terminal/guests/{key_of(people['fremd'])}", params={"key": token})).status_code == 403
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


# --------------------------------------------------------------------------- Bezahlt, Abschluss, Korrektur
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
    assert view["totals"] == {"total_cents": 900, "paid_cents": 0, "open_cents": 900, "marks": 3, "guests": 1, "open_guests": 1}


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
    assert (await terminal_mark(flow, event, term["token"], people["max"], drinks["Bier"])).status_code == 409
    flow.act_as(people["paula"])
    assert (await flow.post(f"/api/events/{event['id']}/tally/marks/{mark['id']}/revoke")).status_code == 409
    assert (await flow.get(f"/api/events/{event['id']}/tally")).json()["guests"][0]["marks"][0]["can_revoke"] is False
    # Die Verwaltung korrigiert - nur mit Grund, und es steht im Protokoll.
    flow.act_as(leitung)
    base = f"/api/admin/events/{event['id']}/tally"
    assert (await flow.post(f"{base}/marks/{mark['id']}/revoke", json={})).status_code == 400
    response = await flow.post(f"{base}/marks/{mark['id']}/revoke", json={"reason": "doppelt eingetragen"})
    assert response.status_code == 200 and response.json()["total_cents"] == 0
    assert response.json()["marks"][0]["revoke_reason"] == "doppelt eingetragen" and response.json()["marks"][0]["revoked_by_name"] == "leitung"
    assert (await flow.post(f"{base}/guests/{key_of(people['max'])}/marks", json={"drink_id": drinks["Cola"]["id"]})).status_code == 400
    added = await flow.post(f"{base}/guests/{key_of(people['max'])}/marks", json={"drink_id": drinks["Cola"]["id"], "reason": "an der Bar vergessen"})
    assert added.status_code == 200 and added.json()["total_cents"] == 200 and added.json()["marks"][0]["after_close"] is True
    audit = [row["action"] async for row in flow.db.audit_logs.find({"target_id": event["id"], "action": {"$regex": "^event.tally.mark"}})]
    assert audit == ["event.tally.mark_revoke", "event.tally.mark_add"]
    # Versehentlich abgeschlossen: wieder öffnen.
    assert (await flow.post(f"{base}/reopen")).json()["status"] == "open"
    assert (await own_mark(flow, people["paula"], event, drinks["Bier"])).status_code == 200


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
    assert lines[0] == "Name;Art;Angemeldet;Striche;Summe €;Bezahlt €;Offen €;Stand;Abgehakt am;Abgehakt von"
    assert "paula;Angemeldet;ja;2;5,50;0,00;5,50;Offen;;" in lines
    assert not any("@" in line for line in lines), "keine Mail-Adressen"
    marks = (await flow.get(f"/api/admin/events/{event['id']}/tally/export", params={"view": "marks"})).text.lstrip("﻿").splitlines()
    assert marks[0] == "Name;Getränk;Preis €;Gesetzt am;Weg;Gerät;Zurückgenommen am;Grund"
    assert marks[1].startswith("paula;Bier;3,50;31.12.2026 21:") and marks[1].endswith(";Terminal;Tablet Bar;;")
    assert await flow.db.audit_logs.count_documents({"action": "event.tally.export", "target_id": event["id"]}) == 2


@pytest.mark.asyncio
async def test_an_event_with_marks_cannot_be_deleted(flow, monkeypatch):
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
    flow.act_as(people["paula"])
    await flow.post(f"/api/events/{event['id']}/tally/marks/{mark['id']}/revoke")
    flow.act_as(leitung)
    deleted = await flow.delete(f"/api/events/{event['id']}")
    assert deleted.status_code == 200
    assert await flow.db.event_tally_marks.count_documents({"event_id": event["id"]}) == 0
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
