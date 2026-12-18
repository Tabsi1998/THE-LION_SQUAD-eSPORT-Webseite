"""Mitgliedskarte in Google Wallet (#2692): ohne Einrichtung kein Knopf; mit Einrichtung ein Pass ohne Foto und ohne
Prüfcode, ein signierter Speichern-Link ohne Daten, und nach dem Austritt setzt der Abgleich den Pass auf inaktiv.

Google selbst ist nachgestellt (httpx.MockTransport) - kein Aufruf verlässt den Test."""
import json
import pathlib
import sys

import httpx
import jwt
import pytest
import pytest_asyncio
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import google_wallet  # noqa: E402

ISSUER = "3388000000012345678"


@pytest.fixture(scope="module")
def key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def configured(monkeypatch, key):
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    info = {"type": "service_account", "client_email": "wallet@test-projekt.iam.gserviceaccount.com",
            "private_key": pem, "private_key_id": "k1"}
    monkeypatch.setenv("GOOGLE_WALLET_ISSUER_ID", ISSUER)
    monkeypatch.setenv("GOOGLE_WALLET_CREDENTIALS", json.dumps(info))
    monkeypatch.delenv("OUTBOUND_DISABLED", raising=False)
    monkeypatch.delenv("STAGING_MODE", raising=False)
    return info


class FakeGoogle:
    """Merkt sich Klassen und Objekte wie die Wallet API: POST legt an (409, wenn es das schon gibt), PUT ersetzt,
    PATCH ändert."""

    def __init__(self, fail: int | None = None):
        self.classes: dict[str, dict] = {}
        self.objects: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []
        self.fail = fail

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-token"
        path = request.url.path.removeprefix("/walletobjects/v1/")
        self.calls.append((request.method, path))
        if self.fail:
            return httpx.Response(self.fail)
        body = json.loads(request.content or b"{}")
        kind, _, oid = path.partition("/")
        store = self.classes if kind == "genericClass" else self.objects
        if request.method == "POST":
            if body["id"] in store:
                return httpx.Response(409)
            store[body["id"]] = body
        elif request.method == "PUT":
            store[oid] = body
        elif request.method == "PATCH":
            if oid not in store:
                return httpx.Response(404)
            store[oid].update(body)
        return httpx.Response(200, json=body)


async def token_source(_info):
    return "test-token"


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def member(flow, name="paula"):
    user = await flow.add_user(role="player", name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"display_name": "Paula B.", "is_active": True}})
    user["display_name"] = "Paula B."
    await flow.db.memberships.insert_one({"id": f"m-{name}", "user_id": user["id"], "member_status": "active",
                                          "membership_type": "ordinary", "member_number": f"TLS-{name}",
                                          "member_since": "2024-03-01", "dolibarr": {"paid_until": "2027-03-31"}})
    return user


@pytest.mark.asyncio
async def test_without_setup_there_is_no_button_and_no_link(flow, monkeypatch):
    monkeypatch.delenv("GOOGLE_WALLET_ISSUER_ID", raising=False)
    monkeypatch.delenv("GOOGLE_WALLET_CREDENTIALS", raising=False)
    paula = await member(flow)
    flow.act_as(paula)
    card = (await flow.get("/api/account/member-card")).json()
    assert card["status"] == "valid" and card["google_wallet"] is False
    assert (await flow.post("/api/account/member-card/google-wallet")).status_code == 404
    assert await flow.db.google_wallet_passes.count_documents({}) == 0
    assert await google_wallet.sync(flow.db) == {"skipped": "off"}


def test_setup_needs_digits_and_a_service_account(monkeypatch, configured):
    assert google_wallet.enabled()
    monkeypatch.setenv("OUTBOUND_DISABLED", "true")
    assert not google_wallet.enabled(), "im Abnahme-Stand bleibt Google Wallet aus"
    monkeypatch.delenv("OUTBOUND_DISABLED")
    monkeypatch.setenv("GOOGLE_WALLET_ISSUER_ID", "abc")
    assert not google_wallet.enabled()
    monkeypatch.setenv("GOOGLE_WALLET_ISSUER_ID", ISSUER)
    monkeypatch.setenv("GOOGLE_WALLET_CREDENTIALS", '{"type": "authorized_user"}')
    assert not google_wallet.enabled()
    import base64
    monkeypatch.setenv("GOOGLE_WALLET_CREDENTIALS", base64.b64encode(json.dumps(configured).encode()).decode())
    assert google_wallet.enabled(), "base64 geht wie in der .env für die Search Console"


def test_the_pass_shows_the_card_without_photo_or_code():
    card = {"status": "valid", "club_name": "THE LION SQUAD - eSPORTS", "base_url": "https://lionsquad.example", "name": "Paula B.",
            "member_number": "TLS-7", "type_label": "Ordentliches Mitglied", "valid_until": "2027-03-31"}
    body = google_wallet.pass_object(ISSUER, "u-1", card)
    assert body["id"] == f"{ISSUER}.m-u-1" and body["classId"] == f"{ISSUER}.mitgliedskarte" and body["state"] == "ACTIVE"
    assert body["header"]["defaultValue"]["value"] == "Paula B."
    texts = {m["header"]: m["body"] for m in body["textModulesData"]}
    assert texts == {"Nummer": "TLS-7", "Art": "Ordentliches Mitglied", "Gültig bis": "31.03.2027"}
    assert body["linksModuleData"]["uris"][0]["uri"] == "https://lionsquad.example/einstellungen/mitgliedschaft#mitgliedskarte"
    for absent in ("barcode", "rotatingBarcode", "imageModulesData"):
        assert absent not in body, absent
    assert body["hexBackgroundColor"] == "#0A0A0A"
    images = "https://lionsquad.example/assets/brand/wallet"
    assert body["logo"]["sourceUri"]["uri"] == f"{images}/google-wallet-logo.png"
    assert body["heroImage"]["sourceUri"]["uri"] == f"{images}/google-wallet-hero.png"
    assert google_wallet.pass_object(ISSUER, "u-1", {**card, "valid_until": None})["textModulesData"][2]["body"] == "unbefristet"
    assert google_wallet.object_id(ISSUER, "a b/../c") == f"{ISSUER}.m-abc"


def test_the_save_link_is_signed_and_carries_only_the_ids(key, configured):
    token = google_wallet.save_jwt(configured, ISSUER, "u-1", "https://lionsquad.example", now=1_700_000_000)
    claims = jwt.decode(token, key.public_key(), algorithms=["RS256"], audience="google")
    assert jwt.get_unverified_header(token)["kid"] == "k1"
    assert claims["iss"] == configured["client_email"] and claims["typ"] == "savetowallet"
    assert claims["origins"] == ["https://lionsquad.example"]
    assert claims["payload"] == {"genericObjects": [{"id": f"{ISSUER}.m-u-1", "classId": f"{ISSUER}.mitgliedskarte"}]}


@pytest.mark.asyncio
async def test_save_creates_the_pass_once_and_the_sync_ends_it_after_leaving(flow, configured):
    paula = await member(flow)
    google = FakeGoogle()
    client = httpx.AsyncClient(transport=httpx.MockTransport(google))
    oid = google_wallet.object_id(ISSUER, paula["id"])

    first = await google_wallet.save_link(paula, flow.db, client=client, token_source=token_source)
    assert first["status"] == "ok" and first["save_url"].startswith(google_wallet.SAVE_URL)
    assert "TLS-paula" not in first["save_url"] and "Paula" not in first["save_url"]
    again = await google_wallet.save_link(paula, flow.db, client=client, token_source=token_source)
    assert again["status"] == "ok"
    assert ("PUT", f"genericObject/{oid}") in google.calls, "zweites Mal: ersetzen statt Fehler"
    assert list(google.classes) == [f"{ISSUER}.mitgliedskarte"] and list(google.objects) == [oid]
    assert await flow.db.google_wallet_passes.count_documents({"user_id": paula["id"]}) == 1

    google.calls.clear()
    assert await google_wallet.sync(flow.db, client=client, token_source=token_source) == {
        "updated": 0, "deactivated": 0, "unchanged": 1, "failed": 0}
    assert google.calls == [], "unverändert: kein Aufruf bei Google"

    await flow.db.memberships.update_one({"user_id": paula["id"]}, {"$set": {"dolibarr.paid_until": "2028-03-31"}})
    assert (await google_wallet.sync(flow.db, client=client, token_source=token_source))["updated"] == 1
    assert google.objects[oid]["textModulesData"][2]["body"] == "31.03.2028"

    await flow.db.memberships.update_one({"user_id": paula["id"]}, {"$set": {"member_status": "former"}})
    assert (await google_wallet.sync(flow.db, client=client, token_source=token_source))["deactivated"] == 1
    assert google.objects[oid]["state"] == "INACTIVE"
    assert await flow.db.google_wallet_passes.count_documents({}) == 0
    assert await google_wallet.save_link(paula, flow.db, client=client, token_source=token_source) == {"status": "none"}
    await client.aclose()


@pytest.mark.asyncio
async def test_a_deleted_account_ends_the_pass_and_google_errors_stay_quiet(flow, configured):
    paula = await member(flow)
    google = FakeGoogle()
    client = httpx.AsyncClient(transport=httpx.MockTransport(google))
    assert (await google_wallet.save_link(paula, flow.db, client=client, token_source=token_source))["status"] == "ok"
    await flow.db.users.update_one({"id": paula["id"]}, {"$set": {"is_active": False}})

    google.fail = 503
    assert (await google_wallet.sync(flow.db, client=client, token_source=token_source))["failed"] == 1
    assert await flow.db.google_wallet_passes.count_documents({}) == 1, "Fehler bei Google: morgen noch einmal"
    google.fail = None
    assert (await google_wallet.sync(flow.db, client=client, token_source=token_source))["deactivated"] == 1
    assert await flow.db.google_wallet_passes.count_documents({}) == 0

    google.fail = 403
    other = await member(flow, "otto")
    assert await google_wallet.save_link(other, flow.db, client=client, token_source=token_source) == {"status": "error"}
    await client.aclose()


@pytest.mark.asyncio
async def test_the_route_answers_for_valid_members_only(flow, configured, monkeypatch):
    async def fake_save_link(user, db=None, **_):
        return {"status": "ok", "save_url": google_wallet.SAVE_URL + "x"}

    monkeypatch.setattr(google_wallet, "save_link", fake_save_link)
    paula = await member(flow)
    flow.act_as(paula)
    assert (await flow.get("/api/account/member-card")).json()["google_wallet"] is True
    response = await flow.post("/api/account/member-card/google-wallet")
    assert response.status_code == 200 and response.json() == {"save_url": google_wallet.SAVE_URL + "x"}

    monkeypatch.undo()
    gast = await flow.add_user(role="player", name="gast")
    flow.act_as(gast)
    monkeypatch.setenv("GOOGLE_WALLET_ISSUER_ID", ISSUER)
    monkeypatch.setenv("GOOGLE_WALLET_CREDENTIALS", json.dumps(configured))
    assert (await flow.post("/api/account/member-card/google-wallet")).status_code == 409
    flow.act_as(None)
    assert (await flow.post("/api/account/member-card/google-wallet")).status_code == 401


@pytest.mark.parametrize("oid", ["", "abc.m-x", f"{ISSUER}", f"{ISSUER}.m-x/../../genericClass", f"{ISSUER}.m-x?a=b",
                                 f"{ISSUER}.m-x#a", f"{ISSUER}.m x", "../genericClass/1.x", f"{ISSUER}.m-ä",
                                 "0" * 50_000, f"{ISSUER}." + "a" * 200])
def test_only_well_formed_ids_reach_the_url(oid):
    with pytest.raises(ValueError):
        google_wallet.object_path(oid)


def test_a_well_formed_id_is_the_last_path_segment():
    oid = google_wallet.object_id(ISSUER, "0b6f-4e2a_x")
    assert google_wallet.object_path(oid) == f"{google_wallet.API}/genericObject/{oid}"


@pytest.mark.asyncio
async def test_a_broken_stored_id_never_leaves_the_server(flow, configured):
    paula = await member(flow)
    await flow.db.google_wallet_passes.insert_one({"user_id": paula["id"], "object_id": f"{ISSUER}.x/../genericClass",
                                                   "digest": "alt"})
    await flow.db.users.update_one({"id": paula["id"]}, {"$set": {"is_active": False}})
    google = FakeGoogle()
    client = httpx.AsyncClient(transport=httpx.MockTransport(google))
    result = await google_wallet.sync(flow.db, client=client, token_source=token_source)
    await client.aclose()
    assert result["failed"] == 1 and google.calls == []
    assert await flow.db.google_wallet_passes.count_documents({}) == 1
