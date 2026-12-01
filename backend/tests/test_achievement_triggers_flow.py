"""Auslöser am Server (services/achievement_triggers.py): App-Nutzer, Mitgliedskarte und Kalender im Griff zählten nur über
Client-Signale, die weder Website noch App schickten - alle drei standen für alle auf 0. Jetzt zählt der Server selbst,
und rückwirkend, was die Daten schon hergeben: App-Sitzungen, der Kartenscan beim Einlass, der abgerufene Abo-Link."""
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import now_utc  # noqa: E402
import badges  # noqa: E402
from services import achievement_counters as counters  # noqa: E402
from services import achievement_triggers as triggers  # noqa: E402

SECRET = "trigger-tests-secret-with-at-least-32-characters"


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    triggers.reset_memo()
    try:
        await badges.seed_badges()
        yield instance
    finally:
        triggers.reset_memo()
        await shutdown()


def today() -> str:
    return now_utc().astimezone(counters.VIENNA).date().isoformat()


async def app_refreshes(db, user_id: str, days: int, *, start: datetime | None = None, client: str = "mobile") -> None:
    """So viele Tage, an denen die App ihre Sitzung erneuert hat - je Tag eine Zeile, wie ``_store_session`` sie schreibt."""
    first = start or datetime(2026, 8, 1, 10, 0, tzinfo=timezone.utc)
    # Ablauf in der Zukunft: Auf echtem MongoDB löscht der TTL-Index (``expires_at``) sonst die Zeilen mitten im Test.
    expires = now_utc() + timedelta(days=90)
    await db.refresh_tokens.insert_many([
        {"id": f"rt-{user_id}-{client}-{index}", "jti": f"jti-{user_id}-{client}-{index}", "user_id": user_id, "client": client,
         "created_at": first + timedelta(days=index), "expires_at": expires, "revoked": True}
        for index in range(days)
    ])


async def stage(user_id: str) -> dict:
    return await counters.compute(user_id, {"app_days", "push_enabled", "app_user_stage"}, legacy=False)


# ------------------------------------------------------------------ App-Nutzer

@pytest.mark.asyncio
async def test_app_tage_zaehlen_rueckwirkend_aus_den_app_sitzungen(flow):
    me = await flow.add_user(name="Appnutzerin")
    other = await flow.add_user(name="Webnutzer")
    await app_refreshes(flow.db, me["id"], 3)
    # Eine Website-Sitzung zählt nicht, eine fremde App-Sitzung auch nicht.
    await app_refreshes(flow.db, other["id"], 5, client="web")
    # auth_sessions: Beginn und letzte Aktivität je Gerät - der 20.08. kommt dazu, der 01.08. steht schon da.
    await flow.db.auth_sessions.insert_one({"id": "s1", "family_id": "f1", "user_id": me["id"], "client": "mobile",
                                            "created_at": datetime(2026, 8, 1, 9, 0, tzinfo=timezone.utc),
                                            "last_active": datetime(2026, 8, 20, 18, 0, tzinfo=timezone.utc)})
    values = await stage(me["id"])
    assert values["app_days"] == 4, "01.–03.08. aus den Erneuerungen, 20.08. aus der letzten Aktivität"
    assert values["app_user_stage"] == 1
    theirs = await stage(other["id"])
    assert theirs["app_days"] == 0 and theirs["app_user_stage"] == 0


@pytest.mark.asyncio
async def test_tag_in_wien_zaehlt_nicht_in_utc(flow):
    me = await flow.add_user(name="Nachtschwärmerin")
    # 31.07. 22:30 UTC ist in Wien schon der 01.08. - und dieselbe Nacht um 23:30 UTC derselbe Tag.
    await flow.db.refresh_tokens.insert_many([
        {"id": "a", "jti": "a", "user_id": me["id"], "client": "mobile", "created_at": datetime(2026, 7, 31, 22, 30, tzinfo=timezone.utc)},
        {"id": "b", "jti": "b", "user_id": me["id"], "client": "mobile", "created_at": "2026-07-31T23:30:00+00:00"},
    ])
    assert await triggers.app_session_days(flow.db, me["id"]) == {"2026-08-01"}


@pytest.mark.asyncio
async def test_dreissig_app_tage_und_push_ergeben_stufe_drei(flow):
    me = await flow.add_user(name="Dauernutzerin")
    await app_refreshes(flow.db, me["id"], 30)
    assert (await stage(me["id"]))["app_user_stage"] == 2, "30 Tage ohne Push"
    # Ein abgemeldetes Gerät ist kein eingeschalteter Push.
    await flow.db.mobile_push_tokens.insert_one({"token": "ExponentPushToken[alt]", "user_id": me["id"], "enabled": False})
    assert (await stage(me["id"]))["push_enabled"] == 0
    await flow.db.mobile_push_tokens.insert_one({"token": "ExponentPushToken[neu]", "user_id": me["id"], "enabled": True})
    values = await stage(me["id"])
    assert values["push_enabled"] == 1 and values["app_user_stage"] == 3


async def session_token(db, user: dict, client: str) -> str:
    """Ein echtes Zugangs-Token samt Sitzung, wie die Anmeldung sie anlegt - ``client`` „mobile“ (App) oder „web“."""
    from auth import create_access_token

    family = f"fam-{client}-{user['id']}"
    await db.auth_sessions.insert_one({"id": family, "family_id": family, "user_id": user["id"], "client": client, "revoked": False,
                                       "created_at": now_utc(), "last_active": now_utc(), "expires_at": now_utc() + timedelta(days=90)})
    return create_access_token(user["id"], user["email"], "user", f"sid-{family}", family)


@pytest.mark.asyncio
async def test_auth_me_aus_der_app_zaehlt_den_tag_und_uebernimmt_die_alten_tage(flow, monkeypatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)
    me = await flow.add_user(name="Appstart")
    await app_refreshes(flow.db, me["id"], 2)
    app = await session_token(flow.db, me, "mobile")
    flow.act_as(me)
    assert (await flow.get("/api/auth/me", headers={"Authorization": f"Bearer {app}"})).status_code == 200
    doc = await flow.db[counters.SIGNALS].find_one({"user_id": me["id"], "name": "app_open"}, {"_id": 0})
    assert set(doc["days"]) == {"2026-08-01", "2026-08-02", today()}, "heute plus die Tage aus den Sitzungen"
    assert doc["count"] == 3, "Zahl und Tage stimmen überein (Datenauskunft)"
    queued = await flow.db.achievement_eval_queue.find_one({"user_id": me["id"]}, {"_id": 0})
    assert queued and "signal" in queued["sources"]
    # Gelöschte Sitzungsdaten nehmen die übernommenen Tage nicht mehr mit.
    await flow.db.refresh_tokens.delete_many({"user_id": me["id"]})
    assert (await stage(me["id"]))["app_days"] == 3
    # Zweimal am selben Tag zählt einmal.
    triggers.reset_memo()
    assert (await flow.get("/api/auth/me", headers={"Authorization": f"Bearer {app}"})).status_code == 200
    doc = await flow.db[counters.SIGNALS].find_one({"user_id": me["id"], "name": "app_open"}, {"_id": 0})
    assert len(doc["days"]) == 3 and doc["count"] == 3


@pytest.mark.asyncio
async def test_app_tag_nur_ueber_eine_sitzung_der_app_nicht_ueber_kopfzeilen(flow, monkeypatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)
    me = await flow.add_user(name="Webnutzerin")
    web = await session_token(flow.db, me, "web")
    flow.act_as(me)
    # Ein beliebiges Bearer ohne Kanal, die Web-Sitzung im Kopf, Kanal „app“ - nichts davon ist die App.
    for headers in ({"Authorization": "Bearer gar-kein-token"}, {"Authorization": f"Bearer {web}"},
                    {"Authorization": f"Bearer {web}", "X-LSW-Channel": "app"}):
        triggers.reset_memo()
        assert (await flow.get("/api/auth/me", headers=headers)).status_code == 200
    assert await flow.db[counters.SIGNALS].find_one({"user_id": me["id"], "name": "app_open"}) is None
    # Angemeldet ist, was im Cookie steht: das App-Token im Kopf ändert daran nichts.
    app = await session_token(flow.db, me, "mobile")
    triggers.reset_memo()
    flow.client.cookies.set("access_token", web)
    try:
        res = await flow.get("/api/auth/me", headers={"Authorization": f"Bearer {app}"})
    finally:
        flow.client.cookies.clear()
    assert res.status_code == 200
    assert await flow.db[counters.SIGNALS].find_one({"user_id": me["id"], "name": "app_open"}) is None
    # Ein App-Token einer anderen Person zählt für niemanden.
    other = await flow.add_user(name="Andere")
    foreign = await session_token(flow.db, other, "mobile")
    triggers.reset_memo()
    assert (await flow.get("/api/auth/me", headers={"Authorization": f"Bearer {foreign}"})).status_code == 200
    assert await flow.db[counters.SIGNALS].count_documents({"name": "app_open"}) == 0


@pytest.mark.asyncio
async def test_die_pruefung_haelt_die_anmeldung_nie_auf(flow, monkeypatch):
    """Eine ungewöhnliche Anfrage (ohne Kopfzeilen) oder eine Datenbank, die streikt: kein App-Tag, aber auch kein Fehler."""
    from types import SimpleNamespace

    assert await triggers.is_app_session(SimpleNamespace(cookies={"refresh_token": "opaque"}), "user-1") is False
    monkeypatch.setenv("JWT_SECRET", SECRET)
    me = await flow.add_user(name="Streik")
    app = await session_token(flow.db, me, "mobile")

    def broken():
        raise RuntimeError("Datenbank weg")

    monkeypatch.setattr(triggers, "get_db", broken)
    request = SimpleNamespace(cookies={}, headers={"Authorization": f"Bearer {app}"})
    assert await triggers.is_app_session(request, me["id"]) is False


@pytest.mark.asyncio
async def test_web_und_gezaehlter_tag_kosten_keine_weitere_abfrage(flow, monkeypatch):
    """/auth/me fragt bei jedem Seitenaufruf: Eine Web-Sitzung wird je Prozess einmal nachgeschlagen, ein heute schon
    gezählter App-Tag gar nicht mehr."""
    from types import SimpleNamespace

    monkeypatch.setenv("JWT_SECRET", SECRET)
    me = await flow.add_user(name="Sparsam")
    web = await session_token(flow.db, me, "web")
    app = await session_token(flow.db, me, "mobile")
    calls = []
    real = triggers.get_db

    def counting():
        calls.append(1)
        return real()

    monkeypatch.setattr(triggers, "get_db", counting)
    from_web = SimpleNamespace(cookies={"access_token": web}, headers={})
    for _ in range(3):
        assert await triggers.is_app_session(from_web, me["id"]) is False
    assert len(calls) == 1, "die Web-Sitzung nur einmal nachschlagen"
    from_app = SimpleNamespace(cookies={}, headers={"Authorization": f"Bearer {app}"})
    assert await triggers.is_app_session(from_app, me["id"]) is True
    assert await triggers.note_app_day(me["id"]) is True
    calls.clear()
    triggers.reset_memo()
    triggers._app_seen[me["id"]] = triggers._today()
    assert await triggers.is_app_session(from_app, me["id"]) is False, "heute schon gezählt - nichts mehr zu tun"
    assert await triggers.is_app_session(from_web, me["id"]) is False
    assert calls == [], "ein gezählter Tag kostet keine Abfrage"


@pytest.mark.asyncio
async def test_app_tag_und_karte_kann_kein_client_selbst_melden(flow):
    me = await flow.add_user(name="Schummlerin")
    flow.act_as(me)
    for name in ("app_open", "member_card_added", "calendar_used"):
        res = await flow.post("/api/achievements/signal", json={"name": name})
        assert res.status_code == 200 and res.json() == {"accepted": False, "reason": "unknown"}, name
    assert await flow.db[counters.SIGNALS].count_documents({"user_id": me["id"]}) == 0


@pytest.mark.asyncio
async def test_push_token_der_app_stellt_die_auswertung_an(flow):
    me = await flow.add_user(name="Pushnutzerin")
    flow.act_as(me)
    res = await flow.post("/api/mobile/push-token", json={"token": "ExponentPushToken[abc]", "platform": "android"})
    assert res.status_code == 200
    queued = await flow.db.achievement_eval_queue.find_one({"user_id": me["id"]}, {"_id": 0})
    assert queued and "profile" in queued["sources"]


# ------------------------------------------------------------------ Mitgliedskarte

async def make_member(db, user: dict) -> None:
    await db.memberships.insert_one({"user_id": user["id"], "member_status": "active", "member_number": "0042"})


@pytest.mark.asyncio
async def test_mitgliedskarte_zaehlt_beim_oeffnen_der_eigenen_karte(flow):
    me = await flow.add_user(name="Mitglied")
    guest = await flow.add_user(name="Gast")
    await make_member(flow.db, me)
    assert (await counters.compute(me["id"], {"member_card_added"}, legacy=False))["member_card_added"] == 0
    flow.act_as(guest)
    assert (await flow.get("/api/account/member-card")).json()["status"] == "none"
    assert await flow.db[counters.SIGNALS].find_one({"user_id": guest["id"], "name": "member_card_added"}) is None, "ohne gültige Karte nichts"
    flow.act_as(me)
    assert (await flow.get("/api/account/member-card")).json()["status"] == "valid"
    assert (await flow.get("/api/account/member-card")).json()["status"] == "valid"
    doc = await flow.db[counters.SIGNALS].find_one({"user_id": me["id"], "name": "member_card_added"}, {"_id": 0})
    assert doc["count"] == 1, "einmal reicht - der zweite Abruf zählt nicht noch einmal"
    assert (await counters.compute(me["id"], {"member_card_added"}, legacy=False))["member_card_added"] == 1
    queued = await flow.db.achievement_eval_queue.find_one({"user_id": me["id"]}, {"_id": 0})
    assert queued and "club" in queued["sources"]
    # Die Auswertung vergibt die Stufe (nur Mitglieder).
    await badges.evaluate_user_progress(me["id"], {"club"})
    assert await flow.db.user_achievements.find_one({"user_id": me["id"], "tier_code": "member_card_1"})


@pytest.mark.asyncio
async def test_mitgliedskarte_rueckwirkend_ueber_den_scan_beim_einlass(flow):
    me = await flow.add_user(name="Versammlungsgast")
    typed = await flow.add_user(name="Nummer getippt")
    from services.dolibarr_admission import COLLECTION
    await flow.db[COLLECTION].insert_many([
        {"meeting_id": 1, "member_id": 7, "user_id": me["id"], "state": "present"},
        # Eingetippte Mitgliedsnummer: kein Konto, keine Karte.
        {"meeting_id": 1, "member_id": 8, "user_id": None, "state": "present"},
    ])
    assert (await counters.compute(me["id"], {"member_card_added"}, legacy=False))["member_card_added"] == 1
    assert (await counters.compute(typed["id"], {"member_card_added"}, legacy=False))["member_card_added"] == 0


# ------------------------------------------------------------------ Kalender im Griff

@pytest.mark.asyncio
async def test_kalender_im_griff_zaehlt_den_ersten_abruf_des_abo_links(flow):
    me = await flow.add_user(name="Planerin")
    flow.act_as(me)
    path = (await flow.post("/api/calendar/personal")).json()["path"]
    assert (await counters.compute(me["id"], {"calendar_subscribed"}, legacy=False))["calendar_subscribed"] == 0, "nur erzeugt, nie abgerufen"
    flow.act_as(None)
    assert (await flow.get(path)).status_code == 200
    assert (await flow.get(path)).status_code == 200
    doc = await flow.db[counters.SIGNALS].find_one({"user_id": me["id"], "name": "calendar_used"}, {"_id": 0})
    assert doc["count"] == 1
    assert (await counters.compute(me["id"], {"calendar_subscribed"}, legacy=False))["calendar_subscribed"] == 1


@pytest.mark.asyncio
async def test_kalender_im_griff_rueckwirkend_am_zuletzt_abgerufenen_link(flow):
    me = await flow.add_user(name="Aboniererin")
    unused = await flow.add_user(name="Nie abgerufen")
    await flow.db.calendar_feed_tokens.insert_many([
        {"user_id": me["id"], "token_hash": "h1", "created_at": now_utc(), "last_used_at": now_utc()},
        {"user_id": unused["id"], "token_hash": "h2", "created_at": now_utc(), "last_used_at": None},
    ])
    assert (await counters.compute(me["id"], {"calendar_subscribed"}, legacy=False))["calendar_subscribed"] == 1
    assert (await counters.compute(unused["id"], {"calendar_subscribed"}, legacy=False))["calendar_subscribed"] == 0
