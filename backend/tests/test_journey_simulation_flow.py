"""Simulation der Vereinsplattform (#172): ein Mitglied durchläuft die Hauptwege hintereinander, mit echten Routen und
einer Datenbank im Speicher - Konto anlegen, E-Mail bestätigen, anmelden (echte Sitzung, nicht die Abkürzung der
Tests), Mitgliedsantrag über das nachgestellte Vereinsmodul, Shop-Bestellung bis zum Beleg in Dolibarr (Fake),
Liga-Spiel melden, Urkunde und Verwaltung. Die Einzelstücke prüfen andere Tests für sich; hier zählt, dass die
Übergaben dazwischen halten: das Konto, das sich registriert, ist dasselbe, das den Antrag stellt, bestellt und im
Turnier die Urkunde bekommt. Das Liga-Spiel läuft mit eigenen Teams (``league_match_world``), nicht mit diesem Konto.

Nur erfundene Konten und Beträge. Keine echten Mails (``send_template`` ist ersetzt), keine Zahlung, kein echtes
Dolibarr, kein Printful. Beschreibung und Grenzen: docs/entwicklung/teststrategie.md, „Simulation der Vereinsplattform“."""
from datetime import datetime, timedelta, timezone
import pathlib
import re
import sys
from unittest.mock import AsyncMock

import pymupdf
import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import pdf_service  # noqa: E402
from dolibarr_fake import API_KEY, BASE_URL, FakeDolibarr  # noqa: E402
from flow_harness import load_application, make_flow  # noqa: E402
from league_match_world import ids, two_nil, world  # noqa: E402
from services import billing_orders, billing_repair, dolibarr_client, dolibarr_sync, shop_buyer_mockups, shop_checkout, shop_config  # noqa: E402
from services.secret_store import encrypt_secret  # noqa: E402
from spam_forms import form_fields  # noqa: E402
from test_shop_model_unit import catalog  # noqa: E402

PASSWORD = "Loewen-Simulation-1!"
EMAIL = "simulantin@example.com"
BILLING = {"name": "Simulantin Probe", "street": "Probegasse 1", "zip": "1010", "city": "Wien", "country": "AT"}
SHIPPING = {"recipient": "Simulantin Probe", "street": "Probegasse 1", "zip": "1010", "city": "Wien", "country": "AT"}
APPLICATION = {
    "accept_statutes": True, "accept_privacy": True, "type_id": 2, "firstname": "Simulantin", "lastname": "Probe",
    "address": "Probegasse 1", "zip": "1010", "town": "Wien", "birth": "2001-04-30",
    "motivation": "Ich möchte bei den Löwen mitspielen.", "consents": [{"code": "fotos", "version": 2}],
}
SHOP_TERMS = {"invoice_payment_term_id": 2, "invoice_payment_mode_id": 2, "invoice_bank_account_id": 1,
              "invoice_shop_payment_term_id": 7, "invoice_auto_validate": True, "tax_confirmed_at": (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()}


@pytest_asyncio.fixture
async def flow(monkeypatch, tmp_path):
    monkeypatch.setenv("JWT_SECRET", "journey-simulation-secret-with-at-least-32-chars")
    monkeypatch.setattr(pdf_service, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(pdf_service, "PUBLIC_UPLOAD_DIR", tmp_path / "public")
    instance, shutdown = make_flow()
    from routes import auth_routes

    # Keine echte Mail: die Bestätigungsmail bleibt im Ersatz und liefert den Link für den Test.
    instance.mails = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(auth_routes, "send_template", instance.mails)
    monkeypatch.setattr(auth_routes, "_site_base_url", AsyncMock(return_value="https://verein.example"))

    async def mockups_ready(*_args, **_kwargs):
        return None  # Die Kasse sperrt ohne Gamertag-Mockup; das prüfen test_shop_buyer_mockups_*.

    monkeypatch.setattr(shop_buyer_mockups, "missing_for_order", mockups_ready)
    try:
        yield instance
    finally:
        await shutdown()


@pytest.fixture
def fake(monkeypatch):
    instance = FakeDolibarr()
    monkeypatch.setattr(dolibarr_client, "_transport", instance.transport())
    monkeypatch.setattr(dolibarr_client, "RETRY_PAUSES", (0, 0))
    monkeypatch.setattr(dolibarr_sync, "PENDING_DELAY_SECONDS", 0)
    return instance


def real_sign_in(flow):
    """Die Abkürzung der Tests (``act_as``) weg: ab hier zählt nur, was die Sitzung wirklich beweist."""
    flow.act_as(None)
    _database, server, get_current_user, get_optional_user = load_application()
    flow.shortcuts = {dependency: server.app.dependency_overrides.pop(dependency)
                      for dependency in (get_current_user, get_optional_user)}
    flow.client.cookies.clear()


def back_to_shortcuts(flow):
    """Für die Teile, die andere Rollen brauchen (Captain, Leitung): wieder die Abkürzung der Tests."""
    _database, server, _current, _optional = load_application()
    server.app.dependency_overrides.update(flow.shortcuts)
    flow.client.cookies.clear()
    flow.client.headers.pop("x-csrf-token", None)


@pytest.mark.asyncio
async def test_member_journey_from_sign_up_to_certificate(flow, fake):
    # ---- 1. Konto anlegen: ohne bestätigte Adresse kommt niemand hinein
    real_sign_in(flow)
    sign_up = await flow.post("/api/auth/register", json={
        "username": "Simulantin", "email": EMAIL, "password": PASSWORD, "accept_privacy": True, "accept_terms": True,
        **form_fields("register")})
    assert sign_up.status_code == 200 and sign_up.json()["verification_required"] is True
    login = {"email": EMAIL, "password": PASSWORD}
    answer1 = await flow.post("/api/auth/login", json=login)
    assert answer1.status_code == 403
    link = flow.mails.await_args_list[0].kwargs["verification_url"]
    assert flow.mails.await_args_list[0].args[0] == "email_verification"
    verified = await flow.post("/api/auth/verify-email", json={"token": re.search(r"token=([^&]+)", link).group(1)})
    assert verified.status_code == 200, verified.text
    answer2 = await flow.post("/api/auth/verify-email", json={"token": re.search(r"token=([^&]+)", link).group(1)})
    assert answer2.status_code == 400, "Link gilt nur einmal"

    # ---- 2. Anmelden: echte Sitzung
    assert (await flow.get("/api/membership/apply/me")).status_code == 401, "ohne Sitzung kein Konto"
    assert (await flow.get("/api/auth/me")).json() is None
    signed_in = await flow.post("/api/auth/login", json=login)
    assert signed_in.status_code == 200, signed_in.text
    # Wie die Website: das Schreib-Token aus dem Cookie geht bei jeder Änderung als Kopfzeile mit.
    flow.client.headers["x-csrf-token"] = flow.client.cookies["csrf_token"]
    me = (await flow.get("/api/auth/me")).json()
    assert me["email"] == EMAIL and me["role"] == "player"
    user = {**me}
    assert (await flow.get("/api/membership/me")).json()["is_active_member"] is False

    # ---- 3. Mitgliedsantrag und Beitrag über das nachgestellte Vereinsmodul
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {
        "id": "dolibarr", "mode": "live", "environment": "production", "base_url": BASE_URL, "api_key": encrypt_secret(API_KEY),
        "instance": "verein", "entity": 1, "write_enabled": True, "applications_enabled": True,
        "type_map": {"2": "ordinary", "3": "youth"}, **SHOP_TERMS}}, upsert=True)
    fees = (await flow.get("/api/membership/fees")).json()
    assert fees["available"] and [fee["amount"] for fee in fees["fees"]] == [50.0, 20.0]
    sent = await flow.post("/api/membership/apply", json=APPLICATION)
    assert sent.status_code == 200, sent.text
    external_id = sent.json()["dolibarr"]["external_id"]
    fake.decide(external_id, "accepted")
    await flow.db.membership_applications.update_one({"external_id": external_id}, {"$set": {"dolibarr.checked_at": (datetime.now(timezone.utc) - timedelta(days=365)).isoformat()}})
    assert (await flow.get("/api/membership/apply/me")).json()["status"] == "approved"
    assert (await dolibarr_sync.process_pending(flow.db))["processed"] == 1
    assert (await flow.get("/api/membership/me")).json()["is_active_member"] is True
    # In Dolibarr gehört zum Mitglied ein Geschäftspartner - auf ihn muss später der Shop-Beleg lauten.
    party = fake.add_thirdparty("Simulantin Probe", EMAIL)
    fake.add_core_member(101, party["id"])

    # ---- 4. Shop: Warenkorb, Kasse, Bestellung - dann der Beleg in Dolibarr
    _product, variant = await catalog(flow.db)
    await flow.db.settings.update_one({"id": shop_config.SETTINGS_ID}, {"$set": {"stage": "members", "fallback_shipping_cents": 590}}, upsert=True)
    answer3 = await flow.put("/api/shop/cart", json={"items": [{"variant_id": variant["id"], "quantity": 2, "gamertag": "Simulöwe"}]})
    assert answer3.status_code == 200
    quote = (await flow.post("/api/shop/checkout/quote", json={"shipping_address": SHIPPING})).json()
    ordered = await flow.post("/api/shop/checkout/orders", json={
        "idempotency_key": "simulation-0001", "billing_address": BILLING, "shipping_address": SHIPPING,
        "terms_version": shop_checkout.TERMS["version"], "preview_confirmed": True, "expected_total_cents": quote["total_cents"]})
    assert ordered.status_code == 200, ordered.text
    order = ordered.json()["order"]
    assert order["amounts"]["total_cents"] == 2 * 2490 + 590 and ordered.json()["created"] is True
    assert (await flow.get("/api/shop/cart")).json()["items"] == []
    again = await flow.post("/api/shop/checkout/orders", json={
        "idempotency_key": "simulation-0001", "billing_address": BILLING, "shipping_address": SHIPPING,
        "terms_version": shop_checkout.TERMS["version"], "preview_confirmed": True, "expected_total_cents": quote["total_cents"]})
    assert again.status_code == 200 and again.json()["created"] is False, "Doppelklick: keine zweite Bestellung"
    assert await flow.db.shop_orders.count_documents({}) == 1

    assert (await billing_repair.repair_missing_orders(flow.db))["repaired"] == 1
    classified = await billing_orders.classify_due()
    assert classified["invoiced"] == 1
    [invoice] = [body for path, body in fake.posts if path == "/invoices"]
    assert invoice["socid"] == party["id"], "der Beleg lautet auf den Geschäftspartner des Mitglieds, kein zweiter"
    assert sum(1 for path, _ in fake.posts if path == "/thirdparties") == 0
    assert "Simulöwe" not in repr(invoice), "der Gamertag steht nie auf dem Beleg"
    assert (await flow.db.shop_orders.find_one({"id": order["id"]}))["billing_order_id"]
    assert len([1 for path, _ in fake.posts if path == "/invoices"]) == 1, "genau ein Beleg"

    back_to_shortcuts(flow)

    # ---- 5. Liga-Spiel: beide Seiten melden dasselbe, das Spiel gilt
    w = await world(flow)
    game_id = w["match"]["id"]
    flow.act_as(w["users"]["Kapitaen"])
    first = await flow.post(f"/api/matches/{game_id}/report", json=two_nil(w, lineup=ids(w, "Kapitaen", "Mila")))
    assert first.status_code == 200, first.text
    flow.act_as(w["users"]["Falke1"])
    second = await flow.post(f"/api/matches/{game_id}/report", json=two_nil(w, lineup=ids(w, "Falke1", "Falke2"), side="reg_h"))
    assert second.status_code == 200, second.text
    done = await flow.db.matches_v2.find_one({"id": game_id}, {"_id": 0})
    assert done["status"] == "completed"
    assert {row["registration_id"]: row["rank"] for row in done["results"]} == {w["reg_a"]["id"]: 1, w["reg_h"]["id"]: 2}

    # ---- 6. Urkunde für ein abgeschlossenes Turnier
    # Die Person von Schritt 1 spielt mit und gewinnt das erste Duell.
    tournament = await flow.create_tournament(max_participants=4)
    mine = await flow.register(tournament, user, seed=1)
    for number in (2, 3, 4):
        await flow.register(tournament, await flow.add_user(name=f"Gegner {number}"), seed=number)
    staff = await flow.add_staff()
    flow.act_as(staff)
    answer4 = await flow.post(f"/api/tournaments/{tournament['id']}/bracket/from-format?preview=false")
    assert answer4.status_code == 200
    await flow.start(tournament)
    match = next(m for m in await flow.matches(tournament) if len([s for s in m.get("slots") or [] if s.get("registration_id")]) == 2)
    sides = [slot["registration_id"] for slot in match["slots"] if slot.get("registration_id")]
    assert mine["id"] in sides, "Setzplatz 1 spielt im ersten Duell"
    loser = next(side for side in sides if side != mine["id"])
    reported = await flow.post(f"/api/matches/{match['id']}/result", json={"results": [
        {"registration_id": mine["id"], "rank": 1}, {"registration_id": loser, "rank": 2}]})
    assert reported.status_code == 200, reported.text
    await flow.db.tournaments.update_one({"id": tournament["id"]}, {"$set": {"status": "completed"}})
    flow.act_as(None)
    pdf = await flow.get(f"/api/exports/tournaments/{tournament['id']}/certificates/{mine['id']}.pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf", pdf.text[:200]
    text = "".join(page.get_text() for page in pymupdf.open(stream=pdf.content, filetype="pdf"))
    assert user["display_name"] in text and "URKUNDE" in re.sub(r"\s+", "", text).upper()

    # ---- 7. Verwaltung sieht die Bestellung und den Beleg; ein Mitglied sieht die Verwaltung nicht
    admin = await flow.add_user(role="superadmin", name="Leitung")
    flow.act_as(admin)
    listed = await flow.get("/api/admin/shop/orders")
    assert listed.status_code == 200 and order["id"] in listed.text
    flow.act_as({**user, "role": "player"})
    assert (await flow.get("/api/admin/shop/orders")).status_code == 403
