"""Statistik-Übersicht (#3090, Teil 1): eigene Zahlen, Sponsoren-Reichweite, Uptime Kuma und Search Console - nur
Summen, nur mit Vereins- oder System-Recht, eine fehlende Quelle steht als solche da. Die externen Dienste sind über
``httpx.MockTransport`` nachgestellt, die Uhr steht fest (15.12.2026). Erfundene Daten, keine echten Personen."""
import json
import pathlib
import sys
from datetime import datetime, timezone

import httpx
import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from services import club_stats, club_stats_sources, dolibarr_policy  # noqa: E402

NOW = datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc)
RANGE = "/api/admin/statistik?von=2026-12-01&bis=2026-12-15"


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(dolibarr_policy, "now_utc", lambda: NOW)
    monkeypatch.setattr(club_stats_sources, "now_utc", lambda: NOW)
    for name in ("STATS_UPTIME_KUMA_URL", "STATS_UPTIME_KUMA_SLUG", "STATS_SEARCH_CONSOLE_SITE", "STATS_SEARCH_CONSOLE_CREDENTIALS"):
        monkeypatch.delenv(name, raising=False)


async def admin(flow):
    user = await flow.add_user(role="club_admin", name="vorstand")
    flow.act_as(user)
    return user


@pytest.mark.asyncio
async def test_only_club_or_system_sees_the_statistics(flow):
    for role in ("player", "moderator", "tournament_admin"):
        flow.act_as(await flow.add_user(role=role))
        assert (await flow.get(RANGE)).status_code == 403, role
        assert (await flow.get("/api/admin/statistik/export.csv")).status_code == 403, role
    await admin(flow)
    assert (await flow.get(RANGE)).status_code == 200


@pytest.mark.asyncio
async def test_range_is_checked(flow):
    await admin(flow)
    assert (await flow.get("/api/admin/statistik?von=2026-12-10&bis=2026-12-01")).status_code == 422
    assert (await flow.get("/api/admin/statistik?von=2025-01-01&bis=2026-12-15")).status_code == 422
    assert (await flow.get("/api/admin/statistik?von=gestern")).status_code == 422
    data = (await flow.get("/api/admin/statistik")).json()
    assert data["range"] == {"start": "2026-11-16", "end": "2026-12-15"}


@pytest.mark.asyncio
async def test_own_numbers_count_members_accounts_tournaments_and_app(flow):
    await admin(flow)
    db = flow.db
    await db.memberships.insert_many([
        {"id": new_id(), "member_status": "active", "member_since": "2026-12-03", "member_since_precision": "day"},
        {"id": new_id(), "member_status": "honorary", "member_since": "2026-12", "member_since_precision": "month"},
        {"id": new_id(), "member_status": "active", "member_since": "2025-02-01", "member_since_precision": "day"},
        {"id": new_id(), "member_status": "former", "member_since": "2026-12-05", "member_since_precision": "day"},
    ])
    # Ein Konto um 23:30 Wiener Zeit am 30.11. gehört nicht in den Dezember, eines um 0:30 am 1.12. schon.
    await db.users.insert_many([
        {"id": new_id(), "username": "spaet", "is_active": True, "created_at": "2026-11-30T22:30:00+00:00"},
        {"id": new_id(), "username": "frueh", "is_active": True, "created_at": "2026-11-30T23:30:00+00:00"},
    ])
    cup = {"id": new_id(), "title": "Winter-Cup", "start_date": "2026-12-06T15:00:00+00:00"}
    old = {"id": new_id(), "title": "Herbst-Cup", "start_date": "2026-10-06T15:00:00+00:00"}
    staffel = {"id": new_id(), "title": "Staffel", "start_date": "2026-12-07T15:00:00+00:00", "league_context": {"league_id": "l1"}}
    await db.tournaments.insert_many([dict(cup), dict(old), dict(staffel)])
    await db.tournament_registrations.insert_many([
        {"id": new_id(), "tournament_id": cup["id"], "status": "approved", "created_at": "2026-12-02T10:00:00+00:00"},
        {"id": new_id(), "tournament_id": cup["id"], "status": "rejected", "created_at": "2026-12-02T11:00:00+00:00"},
        {"id": new_id(), "tournament_id": old["id"], "status": "approved", "created_at": "2026-10-01T10:00:00+00:00"},
        {"id": new_id(), "tournament_id": staffel["id"], "status": "approved", "created_at": "2026-12-03T10:00:00+00:00"},
    ])
    await db.mobile_push_tokens.insert_many([
        {"token": "a", "user_id": "u1", "platform": "android", "enabled": True, "updated_at": "2026-12-10T10:00:00+00:00"},
        {"token": "b", "user_id": "u1", "platform": "ios", "enabled": True, "updated_at": "2026-10-10T10:00:00+00:00"},
        {"token": "c", "user_id": "u2", "platform": "android", "enabled": False, "updated_at": "2026-12-11T10:00:00+00:00"},
    ])

    own = (await flow.get(RANGE)).json()["own"]

    assert own["members_active"] == 3
    assert own["members_new"] == 1
    assert own["accounts_new"] == 1
    assert own["accounts_total"] == 3   # beide neuen plus die Person aus ``admin``
    assert own["tournaments"] == 1
    assert own["tournament_registrations"] == 1
    assert own["registrations_new"] == 2   # beide im Dezember am Winter-Cup, die Staffel zählt nicht
    assert own["app_devices"] == 2
    assert own["app_devices_active"] == 1
    assert own["app_users"] == 1
    assert own["app_by_platform"] == {"android": 1, "ios": 1}


@pytest.mark.asyncio
async def test_sponsor_reach_is_summed_by_place_and_sponsor(flow):
    await admin(flow)
    db = flow.db
    await db.sponsors.insert_many([{"id": "s1", "name": "Bäckerei"}, {"id": "s2", "name": "=Formel GmbH"}])
    await db.sponsor_reach_daily.insert_many([
        {"sponsor_id": "s1", "day": "2026-12-02", "kind": "view", "source": "sponsors-page", "count": 40},
        {"sponsor_id": "s1", "day": "2026-12-03", "kind": "click", "source": "footer", "count": 3},
        {"sponsor_id": "s2", "day": "2026-12-04", "kind": "view", "source": "event", "count": 90},
        {"sponsor_id": "s2", "day": "2026-12-04", "kind": "click", "source": "erfunden", "count": 1},
        {"sponsor_id": "s1", "day": "2026-11-30", "kind": "click", "source": "footer", "count": 100},
    ])

    sponsors = (await flow.get(RANGE)).json()["sponsors"]

    assert (sponsors["views"], sponsors["clicks"]) == (130, 4)
    assert [row["name"] for row in sponsors["top"]] == ["=Formel GmbH", "Bäckerei"]
    places = {row["source"]: (row["views"], row["clicks"]) for row in sponsors["by_source"]}
    assert places == {"event": (90, 0), "footer": (0, 3), "other": (0, 1), "sponsors-page": (40, 0)}

    export = await flow.get("/api/admin/statistik/export.csv?von=2026-12-01&bis=2026-12-15")
    assert export.status_code == 200
    assert 'filename="statistik-2026-12-01-bis-2026-12-15.csv"' in export.headers["content-disposition"]
    assert "sponsoren;klicks_je_sponsor;'=Formel GmbH;1" in export.text
    assert "sponsoren;anzeigen;;130" in export.text


@pytest.mark.asyncio
async def test_missing_sources_say_so(flow):
    await admin(flow)
    before = (await flow.get(RANGE)).json()
    assert before["uptime_kuma"]["status"]["state"] == "missing"
    assert before["search_console"]["status"]["state"] == "missing"

    assert await club_stats_sources.collect(flow.db, httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(500)))) == {
        "uptime_kuma": "missing", "search_console": "missing",
    }
    after = (await flow.get(RANGE)).json()
    assert after["uptime_kuma"]["status"]["state"] == "missing"
    assert after["uptime_kuma"]["monitors"] == []


def kuma_transport(seen: list[str], uptime: float = 0.995):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.path == "/api/status-page/verein":
            return httpx.Response(200, json={"publicGroupList": [{"name": "Dienste", "monitorList": [{"id": 1, "name": "Website"}, {"id": 2, "name": "API"}]}]})
        if request.url.path == "/api/status-page/heartbeat/verein":
            return httpx.Response(200, json={
                "heartbeatList": {"1": [{"status": 0}, {"status": 1, "ping": 42}], "2": [{"status": 0, "ping": None}]},
                "uptimeList": {"1_24": uptime, "2_24": 0.5},
            })
        return httpx.Response(404)
    return httpx.MockTransport(handler)


@pytest.mark.asyncio
async def test_uptime_kuma_reads_the_public_status_page(flow, monkeypatch):
    await admin(flow)
    monkeypatch.setenv("STATS_UPTIME_KUMA_URL", "https://status.example.test/")
    monkeypatch.setenv("STATS_UPTIME_KUMA_SLUG", "verein")
    seen: list[str] = []

    assert await club_stats_sources.collect_uptime_kuma(flow.db, httpx.AsyncClient(transport=kuma_transport(seen))) == "ok"
    assert seen == ["/api/status-page/verein", "/api/status-page/heartbeat/verein"]
    # Ein Tag später ein zweiter Wert: der Schnitt im Zeitraum.
    monkeypatch.setattr(dolibarr_policy, "now_utc", lambda: datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc))
    await club_stats_sources.collect_uptime_kuma(flow.db, httpx.AsyncClient(transport=kuma_transport([], uptime=0.985)))

    data = (await flow.get("/api/admin/statistik?von=2026-12-01&bis=2026-12-16")).json()["uptime_kuma"]
    assert data["status"]["state"] == "ok"
    assert data["monitors"] == [{"monitor": "API", "uptime": 0.5, "days": 2}, {"monitor": "Website", "uptime": 0.99, "days": 2}]
    current = {row["monitor"]: row for row in data["status"]["detail"]["monitors"]}
    assert current["Website"]["up"] is True and current["Website"]["ping_ms"] == 42
    assert current["API"]["up"] is False


@pytest.mark.asyncio
async def test_uptime_kuma_failure_keeps_earlier_days_and_says_why(flow, monkeypatch):
    await admin(flow)
    monkeypatch.setenv("STATS_UPTIME_KUMA_URL", "https://status.example.test")
    monkeypatch.setenv("STATS_UPTIME_KUMA_SLUG", "verein")
    await club_stats_sources.collect_uptime_kuma(flow.db, httpx.AsyncClient(transport=kuma_transport([])))
    broken = httpx.MockTransport(lambda request: httpx.Response(503, text="interner Text des Dienstes"))

    assert await club_stats_sources.collect_uptime_kuma(flow.db, httpx.AsyncClient(transport=broken)) == "error"

    data = (await flow.get(RANGE)).json()["uptime_kuma"]
    assert data["status"]["state"] == "error"
    assert data["status"]["message"] == "Dienst antwortet mit HTTP 503."
    assert "interner Text" not in json.dumps(data)
    assert len(data["monitors"]) == 2


def service_account_env(monkeypatch, *, raw: str | None = None):
    import base64

    monkeypatch.setenv("STATS_SEARCH_CONSOLE_SITE", "sc-domain:example.test")
    info = json.dumps({"type": "service_account", "client_email": "stats@example.test"})
    monkeypatch.setenv("STATS_SEARCH_CONSOLE_CREDENTIALS", raw if raw is not None else base64.b64encode(info.encode()).decode())
    monkeypatch.setattr(club_stats_sources, "_access_token", lambda info: "token-aus-dem-test")


@pytest.mark.asyncio
async def test_search_console_stores_days_and_weights_the_position(flow, monkeypatch):
    await admin(flow)
    service_account_env(monkeypatch)
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer token-aus-dem-test"
        assert request.url.raw_path.startswith(b"/webmasters/v3/sites/sc-domain%3Aexample.test/searchAnalytics/query")
        body = json.loads(request.content)
        bodies.append(body)
        if body["dimensions"] == ["date"]:
            return httpx.Response(200, json={"rows": [
                {"keys": ["2026-12-10"], "clicks": 10, "impressions": 100, "position": 4.0},
                {"keys": ["2026-12-11"], "clicks": 0, "impressions": 300, "position": 12.0},
            ]})
        return httpx.Response(200, json={"rows": [{"keys": ["lion squad"], "clicks": 8, "impressions": 50}]})

    assert await club_stats_sources.collect_search_console(flow.db, httpx.AsyncClient(transport=httpx.MockTransport(handler))) == "ok"
    assert bodies[0]["startDate"] == "2026-12-05" and bodies[0]["endDate"] == "2026-12-15"

    data = (await flow.get(RANGE)).json()["search_console"]
    assert data["status"]["state"] == "ok"
    assert data["summary"] == {"clicks": 10, "impressions": 400, "ctr": 0.025, "position": 10.0}
    assert data["status"]["detail"]["top_queries"] == [{"query": "lion squad", "clicks": 8, "impressions": 50}]
    assert {(row["day"], row["metric"]) for row in data["days"]} == {
        ("2026-12-10", "clicks"), ("2026-12-10", "impressions"), ("2026-12-11", "clicks"), ("2026-12-11", "impressions"),
    }


@pytest.mark.asyncio
async def test_search_console_without_right_or_with_broken_key_says_why(flow, monkeypatch):
    await admin(flow)
    service_account_env(monkeypatch)
    denied = httpx.MockTransport(lambda request: httpx.Response(403, json={"error": {"message": "geheim"}}))
    assert await club_stats_sources.collect_search_console(flow.db, httpx.AsyncClient(transport=denied)) == "error"
    status = (await flow.get(RANGE)).json()["search_console"]["status"]
    assert status["message"] == "Kein Zugriff (HTTP 403) - Recht des Dienstkontos prüfen."

    service_account_env(monkeypatch, raw="kein-schluessel")
    assert await club_stats_sources.collect_search_console(flow.db, httpx.AsyncClient(transport=denied)) == "error"
    status = (await flow.get(RANGE)).json()["search_console"]["status"]
    assert status["message"] == "Schlüssel des Dienstkontos ist weder JSON noch base64."

    service_account_env(monkeypatch, raw=json.dumps({"type": "authorized_user"}))
    assert await club_stats_sources.collect_search_console(flow.db, httpx.AsyncClient(transport=denied)) == "error"
    status = (await flow.get(RANGE)).json()["search_console"]["status"]
    assert status["message"] == "Schlüssel gehört nicht zu einem Dienstkonto."


def test_summaries_without_data():
    assert club_stats.summarize_search_console([]) == {"clicks": 0, "impressions": 0, "ctr": None, "position": None}
    assert club_stats.summarize_uptime([]) == []
