"""Browser-Benachrichtigungen (Web-Push, #1163) mit der echten Anwendung.

Ein Browser meldet sich an und ab; Meldungen gehen nach denselben Regeln wie der App-Push an ihn (Themen und der Kanal
„Browser“); eine abgelaufene Anmeldung (404/410) verschwindet beim Versand; Abmelden vom Konto nimmt die Anmeldung dieses
Browsers mit; Auskunft und Löschung kennen die Sammlung. Der Push-Dienst ist nachgestellt und entschlüsselt, was ankommt -
wie der Browser.
"""
import json
import os
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from cryptography.hazmat.primitives.asymmetric import ec

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import web_push  # noqa: E402
from test_web_push_unit import decrypt  # noqa: E402

pytestmark = pytest.mark.anyio

FCM = "https://fcm.googleapis.com/fcm/send/"
JWT_SECRET = "flow-tests-secret-with-at-least-32-characters"
UA = "Mozilla/5.0 (Windows NT 10.0) Chrome/130.0 Safari/537.36"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


@pytest.fixture
def keys(monkeypatch):
    for name, value in web_push.generate_keys().items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("SENDER_EMAIL", "noreply@example.test")
    monkeypatch.setenv("JWT_SECRET", JWT_SECRET)
    monkeypatch.delenv("OUTBOUND_DISABLED", raising=False)


class Browser:
    def __init__(self, name: str):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.auth = web_push._b64url(os.urandom(16))
        self.endpoint = FCM + name

    def subscription(self) -> dict:
        p256dh = web_push._b64url(web_push._public_bytes(self.key.public_key()))
        return {"endpoint": self.endpoint, "keys": {"p256dh": p256dh, "auth": self.auth}}


@pytest.fixture
def push_service(monkeypatch):
    """Der Push-Dienst: nimmt an, entschlüsselt mit dem Schlüssel des Browsers und merkt sich die Meldung."""
    service = {"browsers": {}, "status": {}, "received": []}

    class _Response:
        def __init__(self, status_code):
            self.status_code = status_code

    class _Client:
        def __init__(self, *args, **kwargs):
            assert kwargs.get("follow_redirects") is False

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, content, headers):
            status = service["status"].get(url, 201)
            if isinstance(status, Exception):
                raise status
            if status < 300:
                browser = service["browsers"][url]
                assert headers["Content-Encoding"] == "aes128gcm"
                assert headers["Authorization"].startswith("vapid t=")
                service["received"].append((url, json.loads(decrypt(content, browser.key, browser.auth)), headers))
            return _Response(status)

    monkeypatch.setattr(web_push.httpx, "AsyncClient", _Client)
    return service


async def login(flow, user: dict, family: str | None = None, *, expires_in: timedelta = timedelta(days=1)) -> dict:
    """Eine Sitzung wie nach dem Anmelden: Eintrag in auth_sessions und ein Zugangs-Token mit ihrer Familie."""
    import auth

    family = family or f"familie-{os.urandom(4).hex()}"
    await flow.db.auth_sessions.insert_one({
        "id": f"s-{family}", "family_id": family, "user_id": user["id"], "revoked": False,
        "expires_at": datetime.now(timezone.utc) + expires_in, "created_at": datetime.now(timezone.utc),
    })
    token = auth.create_access_token(user["id"], user["email"], user.get("role") or "user", f"jti-{family}", family)
    return {"Authorization": f"Bearer {token}", "User-Agent": UA}


async def subscribe(flow, browser: Browser, service=None, *, headers: dict | None = None, family: str | None = None):
    if service is not None:
        service["browsers"][browser.endpoint] = browser
    if headers is None:
        headers = await login(flow, flow.user, family)
    return await flow.post("/api/web-push/subscriptions", json=browser.subscription(), headers=headers)


async def test_ohne_schluessel_ist_alles_aus(flow, monkeypatch):
    monkeypatch.delenv("WEB_PUSH_VAPID_PRIVATE_KEY", raising=False)
    monkeypatch.setenv("JWT_SECRET", JWT_SECRET)
    user = await flow.add_user()
    flow.act_as(user)
    config = await flow.get("/api/web-push/config")
    assert config.json() == {"enabled": False, "public_key": None, "subscriptions": 0}
    refused = await subscribe(flow, Browser("a"))
    assert refused.status_code == 409


async def test_anmelden_und_abmelden_eines_browsers(flow, keys):
    user = await flow.add_user()
    flow.act_as(user)
    config = (await flow.get("/api/web-push/config")).json()
    assert config["enabled"] is True and config["public_key"] == os.environ["WEB_PUSH_VAPID_PUBLIC_KEY"]

    browser = Browser("eins")
    res = await subscribe(flow, browser)
    assert res.status_code == 200
    again = await subscribe(flow, browser)
    assert again.status_code == 200
    rows = await flow.db.web_push_subscriptions.find({}, {"_id": 0}).to_list(10)
    assert len(rows) == 1
    assert rows[0]["user_id"] == user["id"] and rows[0]["browser"] == "Chrome unter Windows"
    assert rows[0]["created_at"] and rows[0]["endpoint_hash"] == web_push.endpoint_hash(browser.endpoint)
    assert (await flow.get("/api/web-push/config")).json()["subscriptions"] == 1

    # Fremde Dienste und kaputte Schlüssel nimmt der Server nicht an.
    bad = browser.subscription()
    bad["endpoint"] = "https://example.test/push"
    res = await flow.post("/api/web-push/subscriptions", json=bad)
    assert res.status_code == 400
    broken = browser.subscription()
    broken["keys"]["p256dh"] = "A" * 87
    res = await flow.post("/api/web-push/subscriptions", json=broken)
    assert res.status_code == 400

    # Ein anderes Konto im selben Browser übernimmt die Anmeldung - nie zwei Konten an einem Browser.
    other = await flow.add_user()
    flow.act_as(other)
    await subscribe(flow, browser)
    rows = await flow.db.web_push_subscriptions.find({}, {"_id": 0}).to_list(10)
    assert [row["user_id"] for row in rows] == [other["id"]]

    res = await flow.client.request("DELETE", "/api/web-push/subscriptions", json={"endpoint": browser.endpoint})
    assert res.json()["removed"] == 1
    assert await flow.db.web_push_subscriptions.count_documents({}) == 0


async def test_versand_nach_themen_und_kanal_browser(flow, keys, push_service):
    from services.user_notifications import create_user_notification

    user = await flow.add_user()
    flow.act_as(user)
    browser = Browser("turnier")
    await subscribe(flow, browser, push_service)

    created = await create_user_notification(user["id"], "Check-in offen", "Bis 18:00 einchecken",
                                             url="/tournaments/cup", kind="tournament_checkin",
                                             meta={"tournament_id": "t1", "checkin_action": True})
    assert created["browser_sent_count"] == 1
    url, payload, headers = push_service["received"][0]
    assert url == browser.endpoint
    assert payload["title"] == "Check-in offen" and payload["url"] == "/tournaments/cup"
    assert payload["actions"][0]["title"] == "Jetzt einchecken"
    assert headers["Urgency"] == "high"
    stored = await flow.db.notifications.find_one({"id": created["id"]}, {"_id": 0})
    assert stored["browser_sent_count"] == 1

    # Thema „Turnier-Updates“ im Browser aus: nichts kommt - Postfach bleibt.
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"notification_preferences": {"browser:tournament_updates": False}}})
    quiet = await create_user_notification(user["id"], "Turnier beendet", url="/tournaments/cup", kind="tournament_finished")
    assert quiet["browser_sent_count"] == 0
    # Ein anderes Thema geht weiter.
    message = await create_user_notification(user["id"], "Nachricht von Max", url="/messages/max", kind="direct_message")
    assert message["browser_sent_count"] == 1

    # Kanal „Browser“ ganz aus: nichts mehr.
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"notification_preferences": {"browser": False}}})
    off = await create_user_notification(user["id"], "Nachricht von Mia", url="/messages/mia", kind="direct_message")
    assert off["browser_sent_count"] == 0
    assert len(push_service["received"]) == 2

    # Abnahme-Stand: nichts geht hinaus.
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"notification_preferences": {}}})
    os.environ["OUTBOUND_DISABLED"] = "true"
    try:
        held = await create_user_notification(user["id"], "Nachricht von Ali", url="/messages/ali", kind="direct_message")
    finally:
        os.environ.pop("OUTBOUND_DISABLED", None)
    assert held["browser_sent_count"] == 0


async def test_abgelaufene_anmeldungen_verschwinden(flow, keys, push_service):
    user = await flow.add_user()
    flow.act_as(user)
    alive, gone, expired, broken = Browser("lebt"), Browser("weg"), Browser("abgelaufen"), Browser("kaputt")
    for browser in (alive, gone, expired, broken):
        await subscribe(flow, browser, push_service)
    push_service["status"][gone.endpoint] = 410
    push_service["status"][expired.endpoint] = 404
    push_service["status"][broken.endpoint] = 500

    sent = await web_push.send_web_push_for_notification({"id": "n1", "user_id": user["id"], "kind": "match_call", "title": "Du bist dran", "url": "/matches/m1"})
    assert sent == 1
    left = {row["endpoint"]: row for row in await flow.db.web_push_subscriptions.find({}, {"_id": 0}).to_list(10)}
    assert set(left) == {alive.endpoint, broken.endpoint}
    assert left[alive.endpoint].get("last_sent_at")
    assert left[broken.endpoint]["last_error"] == "HTTP 500"


async def test_abmelden_vom_konto_nimmt_die_browser_anmeldung_mit(flow, keys):
    """Logout über die Route: die Anmeldung dieses Browsers ist weg, die eines anderen Browsers bleibt."""
    import auth

    user = await flow.add_user()
    flow.act_as(user)
    await subscribe(flow, Browser("hier"), family="familie-1")
    await subscribe(flow, Browser("dort"), family="familie-2")
    rows = await flow.db.web_push_subscriptions.find({}, {"_id": 0, "session_family": 1}).to_list(10)
    assert sorted(row["session_family"] for row in rows) == ["familie-1", "familie-2"]

    refresh = auth.create_refresh_token(user["id"], "jti-1", "familie-1")
    await flow.db.refresh_tokens.insert_one({"jti": "jti-1", "user_id": user["id"], "family_id": "familie-1",
                                             "token_hash": auth.hash_token(refresh)})
    flow.client.cookies.set("refresh_token", refresh)
    flow.client.cookies.set("csrf_token", "csrf-1")
    try:
        res = await flow.post("/api/auth/logout", headers={"X-CSRF-Token": "csrf-1"})
    finally:
        flow.client.cookies.clear()
    assert res.status_code == 200

    left = await flow.db.web_push_subscriptions.find({}, {"_id": 0, "session_family": 1}).to_list(10)
    assert [row["session_family"] for row in left] == ["familie-2"]


async def _two_browsers(flow):
    import auth

    user = await flow.add_user()
    await flow.db.users.update_one({"id": user["id"]}, {"$set": auth.password_fields("altes-testpasswort-42")})
    flow.act_as(user)
    here = await login(flow, user, "familie-hier")
    await subscribe(flow, Browser("hier"), headers=here)
    await subscribe(flow, Browser("dort"), family="familie-dort")
    return user, here


async def test_passwort_aendern_beendet_alle_browser_anmeldungen(flow, keys):
    user, here = await _two_browsers(flow)
    res = await flow.post("/api/auth/change-password", headers=here,
                          json={"current_password": "altes-testpasswort-42", "new_password": "neues-testpasswort-42"})
    assert res.status_code == 200
    assert await flow.db.web_push_subscriptions.count_documents({"user_id": user["id"]}) == 0


async def test_passwort_zuruecksetzen_beendet_alle_browser_anmeldungen(flow, keys):
    import auth

    user, _here = await _two_browsers(flow)
    flow.act_as(None)
    await flow.db.password_reset_tokens.insert_one({
        "id": "reset-1", "user_id": user["id"], "token_hash": auth.hash_token("reset-link-1"), "used": False,
        "expires_at": datetime.now(timezone.utc) + timedelta(hours=1),
    })
    res = await flow.post("/api/auth/reset-password", json={"token": "reset-link-1", "new_password": "neues-testpasswort-42"})
    assert res.status_code == 200
    assert await flow.db.web_push_subscriptions.count_documents({"user_id": user["id"]}) == 0


async def test_ueberall_abmelden_laesst_nur_diesen_browser(flow, keys):
    user, here = await _two_browsers(flow)
    # Eine Anmeldung ohne Sitzungs-Eintrag geht auch.
    await flow.db.web_push_subscriptions.insert_one({"id": "alt", "user_id": user["id"], "endpoint_hash": "x", "endpoint": FCM + "alt"})
    res = await flow.post("/api/auth/sessions/logout-all", headers=here)
    assert res.status_code == 200
    left = await flow.db.web_push_subscriptions.find({"user_id": user["id"]}, {"_id": 0, "session_family": 1}).to_list(10)
    assert [row.get("session_family") for row in left] == ["familie-hier"]


async def test_versand_nur_an_browser_mit_gueltiger_sitzung(flow, keys, push_service):
    user = await flow.add_user()
    flow.act_as(user)
    alive, revoked, expired = Browser("gilt"), Browser("widerrufen"), Browser("abgelaufen")
    await subscribe(flow, alive, push_service, family="f-gilt")
    await subscribe(flow, revoked, push_service, family="f-widerrufen")
    await subscribe(flow, expired, push_service, headers=await login(flow, user, "f-abgelaufen", expires_in=timedelta(days=-1)))
    await flow.db.auth_sessions.update_one({"family_id": "f-widerrufen"}, {"$set": {"revoked": True}})

    sent = await web_push.send_web_push_for_notification(
        {"id": "n1", "user_id": user["id"], "kind": "match_call", "title": "Du bist dran", "url": "/matches/m1"})
    assert sent == 1
    assert [url for url, _payload, _headers in push_service["received"]] == [alive.endpoint]


async def test_auskunft_und_loeschung(flow, keys):
    from routes import dsgvo_routes
    from services.personal_data import PERSONAL

    user = await flow.add_user()
    flow.act_as(user)
    browser = Browser("auskunft")
    await subscribe(flow, browser)
    assert PERSONAL["web_push_subscriptions"].export == ("web_push_browsers",)

    export = await dsgvo_routes._user_data_export(flow.db, user["id"])
    rows = export["web_push_browsers"]
    assert rows and rows[0]["browser"] == "Chrome unter Windows"
    dumped = json.dumps(rows)
    assert browser.endpoint not in dumped and browser.auth not in dumped

    await dsgvo_routes._anonymize_user_data(flow.db, user["id"], user["id"], "self_delete")
    assert await flow.db.web_push_subscriptions.count_documents({"user_id": user["id"]}) == 0


async def test_ohne_browser_anmeldung_entsteht_keine_unsichtbare_meldung(flow, keys, push_service):
    """Postfach und Push aus, kein Browser angemeldet: wie bisher keine Meldung - der Kanal „Browser“ allein legt nichts an."""
    from services.user_notifications import create_user_notification

    user = await flow.add_user()
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"notification_preferences": {"in_app": False, "push": False}}})
    created = await create_user_notification(user["id"], "Check-in offen", url="/tournaments/cup", kind="tournament_checkin")
    assert created is None
    assert await flow.db.notifications.count_documents({"user_id": user["id"]}) == 0

    # Mit angemeldetem Browser kommt sie dort an - im Postfach bleibt sie unsichtbar.
    flow.act_as(user)
    await subscribe(flow, Browser("spaeter"), push_service)
    created = await create_user_notification(user["id"], "Check-in offen", url="/tournaments/cup", kind="tournament_checkin",
                                             meta={"tournament_id": "t2"})
    assert created["browser_sent_count"] == 1 and created["in_app_visible"] is False


async def test_inhalt_verbergen_je_browser(flow, keys, push_service):
    user = await flow.add_user()
    flow.act_as(user)
    open_browser, hidden_browser = Browser("offen"), Browser("verborgen")
    await subscribe(flow, open_browser, push_service)
    headers = await login(flow, user)
    push_service["browsers"][hidden_browser.endpoint] = hidden_browser
    res = await flow.post("/api/web-push/subscriptions", json={**hidden_browser.subscription(), "private": True}, headers=headers)
    assert res.json() == {"ok": True, "private": True}
    # Ein Auffrischen ohne Angabe lässt die Einstellung stehen.
    res = await flow.post("/api/web-push/subscriptions", json=hidden_browser.subscription(), headers=headers)
    assert res.json()["private"] is True

    await web_push.send_web_push_for_notification({"id": "n1", "user_id": user["id"], "kind": "tournament_checkin",
                                                   "title": "Check-in offen", "body": "Bis 18:00", "url": "/tournaments/cup"})
    got = {url: payload for url, payload, _headers in push_service["received"]}
    assert got[open_browser.endpoint]["title"] == "Check-in offen"
    assert got[hidden_browser.endpoint] == {"title": "THE LION SQUAD - eSPORTS", "body": "Neue Benachrichtigung", "url": "/tournaments/cup",
                                            "tag": "n1", "kind": ""}


async def test_kaputte_anmeldungen_fallen_weg_voruebergehende_fehler_nicht(flow, keys, push_service):
    """Unlesbare Adresse oder Schlüssel: sofort weg. Dauerhafte Absage: nach drei Versuchen weg. Netzfehler: bleibt."""
    import httpx

    user = await flow.add_user()
    flow.act_as(user)
    bad_url, bad_value, refused, offline, bad_keys = (Browser(name) for name in ("url", "wert", "abgelehnt", "offline", "schluessel"))
    for browser in (bad_url, bad_value, refused, offline, bad_keys):
        await subscribe(flow, browser, push_service)
    push_service["status"][bad_url.endpoint] = httpx.InvalidURL("kaputt")
    push_service["status"][bad_value.endpoint] = ValueError("kaputt")
    push_service["status"][refused.endpoint] = 403
    push_service["status"][offline.endpoint] = httpx.ConnectError("offline")
    await flow.db.web_push_subscriptions.update_one({"endpoint": bad_keys.endpoint}, {"$set": {"p256dh": "kaputt"}})

    note = {"id": "n1", "user_id": user["id"], "kind": "match_call", "title": "Du bist dran", "url": "/matches/m1"}
    assert await web_push.send_web_push_for_notification(note) == 0
    left = {row["endpoint"]: row for row in await flow.db.web_push_subscriptions.find({}, {"_id": 0}).to_list(10)}
    assert set(left) == {refused.endpoint, offline.endpoint}
    assert left[refused.endpoint]["failures"] == 1 and not left[offline.endpoint].get("failures")

    for _ in range(2):
        await web_push.send_web_push_for_notification(note)
    left = {row["endpoint"] for row in await flow.db.web_push_subscriptions.find({}, {"_id": 0}).to_list(10)}
    assert left == {offline.endpoint}


async def test_mehrere_browser_gleichzeitig_aber_begrenzt(flow, keys, monkeypatch):
    import asyncio

    user = await flow.add_user()
    flow.act_as(user)
    browsers = [Browser(f"b{index}") for index in range(8)]
    for browser in browsers:
        await subscribe(flow, browser)
    state = {"now": 0, "max": 0, "clients": 0}

    class _Client:
        def __init__(self, *args, **kwargs):
            state["clients"] += 1

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, content, headers):
            state["now"] += 1
            state["max"] = max(state["max"], state["now"])
            await asyncio.sleep(0.02)
            state["now"] -= 1
            return type("R", (), {"status_code": 201})()

    monkeypatch.setattr(web_push.httpx, "AsyncClient", _Client)
    sent = await web_push.send_web_push_for_notification({"id": "n1", "user_id": user["id"], "kind": "match_call", "title": "x", "url": "/"})
    assert sent == 8
    assert state["max"] == web_push.SEND_CONCURRENCY and state["clients"] == 1


def test_schluessel_wird_nur_einmal_geladen(keys, monkeypatch):
    calls = []
    original = web_push._load_private_key
    monkeypatch.setattr(web_push, "_load_private_key", lambda raw: calls.append(1) or original(raw))
    web_push._config_cache.clear()
    first = web_push.vapid_config()
    second = web_push.vapid_config()
    assert first is second and len(calls) == 1
    monkeypatch.setenv("WEB_PUSH_CONTACT", "mailto:neu@example.test")
    assert web_push.vapid_config().contact == "mailto:neu@example.test" and len(calls) == 2


async def test_anmelden_ist_je_konto_begrenzt(flow, keys, still_rate_limit_clock):
    from routes import web_push_routes

    # Fällt der Lauf über die Minutengrenze, beginnt mitten im Test ein neues Fenster - dann fehlt die 429. Die Uhr der
    # Drosselung steht deshalb still (#2512), das Fenster bleibt das echte.
    user = await flow.add_user()
    flow.act_as(user)
    headers = await login(flow, user)
    browser = Browser("oft")
    codes = []
    for _ in range(web_push_routes.SUBSCRIBE_LIMIT + 1):
        res = await flow.post("/api/web-push/subscriptions", json=browser.subscription(), headers=headers)
        codes.append(res.status_code)
    assert codes[:-1] == [200] * web_push_routes.SUBSCRIBE_LIMIT and codes[-1] == 429
    # Ein anderes Konto ist davon nicht betroffen.
    other = await flow.add_user()
    flow.act_as(other)
    res = await subscribe(flow, Browser("anders"))
    assert res.status_code == 200


async def test_hoechstens_zwanzig_browser_die_aeltesten_fallen_weg(flow, keys, monkeypatch):
    from routes import web_push_routes

    monkeypatch.setattr(web_push_routes, "SUBSCRIBE_LIMIT", 100)
    user = await flow.add_user()
    flow.act_as(user)
    headers = await login(flow, user)
    browsers = [Browser(f"nr{index:02d}") for index in range(web_push.MAX_SUBSCRIPTIONS_PER_USER + 1)]
    for index, browser in enumerate(browsers):
        await flow.post("/api/web-push/subscriptions", json=browser.subscription(), headers=headers)
        await flow.db.web_push_subscriptions.update_one({"endpoint": browser.endpoint}, {"$set": {"updated_at": f"2026-01-01T10:{index:02d}:00+00:00"}})
    left = {row["endpoint"] for row in await flow.db.web_push_subscriptions.find({"user_id": user["id"]}, {"_id": 0}).to_list(50)}
    assert len(left) == web_push.MAX_SUBSCRIPTIONS_PER_USER
    # Die ältesten (nr00 beim 21., nr01 beim 22. Browser) fallen heraus, der neueste bleibt.
    extra = Browser("neu")
    await flow.post("/api/web-push/subscriptions", json=extra.subscription(), headers=headers)
    left = {row["endpoint"] for row in await flow.db.web_push_subscriptions.find({"user_id": user["id"]}, {"_id": 0}).to_list(50)}
    assert len(left) == web_push.MAX_SUBSCRIPTIONS_PER_USER
    assert extra.endpoint in left and browsers[-1].endpoint in left
    assert browsers[0].endpoint not in left and browsers[1].endpoint not in left


async def test_fremdes_konto_kann_nicht_abmelden(flow, keys):
    owner = await flow.add_user()
    flow.act_as(owner)
    browser = Browser("meins")
    await subscribe(flow, browser)
    stranger = await flow.add_user()
    flow.act_as(stranger)
    res = await flow.client.request("DELETE", "/api/web-push/subscriptions", json={"endpoint": browser.endpoint})
    assert res.status_code == 200 and res.json()["removed"] == 0
    assert await flow.db.web_push_subscriptions.count_documents({"user_id": owner["id"]}) == 1
