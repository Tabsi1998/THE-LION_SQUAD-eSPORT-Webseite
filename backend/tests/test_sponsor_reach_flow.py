"""Klicks auf Sponsor-Logos zählen (#1955): die Weiterleitung zählt je Tag, Sponsor und Quelle und leitet auf die
hinterlegte Adresse - ohne IP, ohne Cookie, ohne Kennung. Bots sowie DNT/GPC zählen nicht, sind aber weitergeleitet.
Erfundene Firmen, keine echten Sponsoren."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402

BROWSER = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36"}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def add_sponsor(flow, **fields):
    flow.act_as(await flow.add_staff())
    res = await flow.post("/api/sponsors", json={"name": "Probefirma Klick", "tier": "gold", "link": "https://probefirma.example/", **fields})
    assert res.status_code == 200, res.text
    flow.act_as(None)
    return res.json()


async def rows(flow, sponsor_id):
    return await flow.db.sponsor_reach_daily.find({"sponsor_id": sponsor_id}, {"_id": 0}).to_list(100)


@pytest.mark.asyncio
async def test_click_counts_per_day_and_source_and_redirects_to_the_sponsor(flow):
    sponsor = await add_sponsor(flow)
    for source in ("home", "home", "footer"):
        res = await flow.get(f"/api/sponsors/{sponsor['id']}/besuch", params={"quelle": source}, headers=BROWSER, follow_redirects=False)
        assert res.status_code == 302
        assert res.headers["location"] == "https://probefirma.example/"
        assert "no-store" in res.headers["cache-control"]
        assert "set-cookie" not in res.headers

    stored = await rows(flow, sponsor["id"])
    assert {(row["source"], row["count"]) for row in stored} == {("home", 2), ("footer", 1)}
    # Nur Summen: Sponsor, Tag, Art, Quelle, Anzahl - keine IP, kein Browser, keine Kennung.
    assert all(set(row) == {"sponsor_id", "day", "kind", "source", "count"} for row in stored)
    assert {row["kind"] for row in stored} == {"click"}


@pytest.mark.asyncio
async def test_clicks_from_ticker_app_and_qr_each_count_once_with_their_source(flow):
    """Abnahme #1955: je ein Klick aus dem Laufband, der LionsAPP und einem QR-Code steht je einmal unter seiner Quelle."""
    sponsor = await add_sponsor(flow)
    for source in ("home", "app", "qr"):
        res = await flow.get(f"/api/sponsors/{sponsor['id']}/besuch", params={"quelle": source}, headers=BROWSER, follow_redirects=False)
        assert res.status_code == 302
    stored = await rows(flow, sponsor["id"])
    assert sorted((row["source"], row["count"]) for row in stored) == [("app", 1), ("home", 1), ("qr", 1)]


@pytest.mark.asyncio
async def test_unknown_source_is_stored_as_other(flow):
    sponsor = await add_sponsor(flow)
    res = await flow.get(f"/api/sponsors/{sponsor['id']}/besuch", params={"quelle": "$where"}, headers=BROWSER, follow_redirects=False)
    assert res.status_code == 302
    assert [(row["source"], row["count"]) for row in await rows(flow, sponsor["id"])] == [("other", 1)]


@pytest.mark.asyncio
@pytest.mark.parametrize("headers", [
    {"User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"},
    {"User-Agent": "facebookexternalhit/1.1"},
    {"User-Agent": "curl/8.5.0"},
    {"User-Agent": ""},
    {**BROWSER, "DNT": "1"},
    {**BROWSER, "Sec-GPC": "1"},
], ids=["googlebot", "vorschau", "curl", "ohne-agent", "dnt", "gpc"])
async def test_bots_and_opt_out_are_redirected_but_not_counted(flow, headers):
    sponsor = await add_sponsor(flow)
    res = await flow.get(f"/api/sponsors/{sponsor['id']}/besuch", params={"quelle": "home"}, headers=headers, follow_redirects=False)
    assert res.status_code == 302
    assert res.headers["location"] == "https://probefirma.example/"
    assert await rows(flow, sponsor["id"]) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("link", [None, "", "javascript:alert(1)", "//fremd.example", "ftp://probefirma.example"])
async def test_without_a_valid_website_there_is_no_redirect_and_no_count(flow, link):
    sponsor = await add_sponsor(flow, link=link)
    res = await flow.get(f"/api/sponsors/{sponsor['id']}/besuch", headers=BROWSER, follow_redirects=False)
    assert res.status_code == 404
    assert await rows(flow, sponsor["id"]) == []


@pytest.mark.asyncio
async def test_unknown_sponsor_is_404_and_the_target_never_comes_from_the_request(flow):
    res = await flow.get("/api/sponsors/gibt-es-nicht/besuch", params={"quelle": "https://fremd.example"}, headers=BROWSER, follow_redirects=False)
    assert res.status_code == 404
    assert await flow.db.sponsor_reach_daily.count_documents({}) == 0


@pytest.mark.asyncio
async def test_deleting_a_sponsor_removes_its_counters(flow):
    sponsor = await add_sponsor(flow)
    await flow.get(f"/api/sponsors/{sponsor['id']}/besuch", headers=BROWSER, follow_redirects=False)
    assert len(await rows(flow, sponsor["id"])) == 1
    flow.act_as(await flow.add_staff(name="Redaktion"))
    res = await flow.delete(f"/api/sponsors/{sponsor['id']}")
    assert res.status_code == 200, res.text
    assert await rows(flow, sponsor["id"]) == []


# ---------------------------------------------------------------- Sichtbarkeit (TAB-527)
@pytest.mark.asyncio
async def test_views_count_once_per_report_for_known_sponsors_and_fixed_places(flow):
    sponsor = await add_sponsor(flow)
    other = await add_sponsor(flow, name="Zweite Probefirma")
    body = {"quelle": "sponsors-page", "sponsor_ids": [sponsor["id"], other["id"], sponsor["id"], "gibt-es-nicht"]}
    res = await flow.post("/api/sponsors/sichtbar", json=body, headers=BROWSER)
    assert res.status_code == 204
    assert "set-cookie" not in res.headers
    await flow.post("/api/sponsors/sichtbar", json={"quelle": "event", "sponsor_ids": [sponsor["id"]]}, headers=BROWSER)
    stored = await flow.db.sponsor_reach_daily.find({"kind": "view"}, {"_id": 0}).to_list(10)
    assert sorted((row["sponsor_id"] == sponsor["id"], row["source"], row["count"]) for row in stored) == [
        (False, "sponsors-page", 1), (True, "event", 1), (True, "sponsors-page", 1)]
    assert all(set(row) == {"sponsor_id", "day", "kind", "source", "count"} for row in stored)


@pytest.mark.asyncio
@pytest.mark.parametrize("quelle, headers", [
    ("home", BROWSER),                               # Laufband: keine ehrliche Zahl je Sponsor
    ("sponsors-page", {"User-Agent": "Googlebot/2.1"}),
    ("sponsors-page", {**BROWSER, "Sec-GPC": "1"}),
], ids=["laufband", "bot", "gpc"])
async def test_views_from_the_ticker_bots_or_opt_out_do_not_count(flow, quelle, headers):
    sponsor = await add_sponsor(flow)
    res = await flow.post("/api/sponsors/sichtbar", json={"quelle": quelle, "sponsor_ids": [sponsor["id"]]}, headers=headers)
    assert res.status_code == 204
    assert await flow.db.sponsor_reach_daily.count_documents({"kind": "view"}) == 0
