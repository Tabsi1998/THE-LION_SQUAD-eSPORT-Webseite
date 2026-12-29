"""Mediadaten-Blatt (#1956): Zahlen automatisch aus Statistik und Sponsoren-Zählern, abgerundet, leere Werte fehlen, eine
Seite A4, nur Auskunft (kein €, kein Paket, kein Preis). Die Uhr steht fest (16.12.2026). Erfundene Daten, keine Personen."""
import pathlib
import sys
from datetime import date, datetime, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import pdf_catalog  # noqa: E402
import pdf_service  # noqa: E402
from flow_harness import make_flow  # noqa: E402
from services import club_stats, mediadaten, print_render, sponsor_report  # noqa: E402

fitz = pytest.importorskip("pymupdf", reason="pymupdf liest die erzeugten PDFs")

NOW = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
URL = "/api/admin/mediadaten"


@pytest_asyncio.fixture
async def flow(monkeypatch):
    # Der Zähler je Link rechnet mit keyed_subject (HMAC über JWT_SECRET) - den Wert gibt make_flow nur beim Import.
    monkeypatch.setenv("JWT_SECRET", "mediadaten-tests-secret-with-at-least-32-characters")
    monkeypatch.setattr(sponsor_report, "now_moment", lambda: NOW)
    monkeypatch.setattr(mediadaten, "now_moment", lambda: NOW)
    monkeypatch.setattr(mediadaten, "today", lambda: date(2026, 12, 16))
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def pdf_text(data: bytes) -> str:
    return " ".join("\n".join(page.get_text() for page in fitz.open(stream=data, filetype="pdf")).split())


async def editor(flow, area: str = "club"):
    user = await flow.add_user(role="player", name="vorstand")
    user["areas"] = [area]
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"areas": [area]}})
    flow.act_as(user)
    return user


async def seed(flow):
    db = flow.db
    await db.memberships.insert_many([{"id": f"m{i}", "member_status": "active"} for i in range(137)]
                                     + [{"id": "m-honor", "member_status": "honorary"}, {"id": "m-old", "member_status": "former"}])
    await db.games.insert_many([{"id": "g-fc", "name": "EA SPORTS FC 26"}, {"id": "g-mk", "name": "Mario Kart"}])
    await db.events.insert_many([
        {"id": "e1", "status": "published", "visibility": "public", "start_date": "2026-03-07T14:00:00+01:00"},
        {"id": "e2", "status": "published", "start_date": "2025-05-10T14:00:00+02:00"},
        {"id": "e-draft", "status": "draft", "start_date": "2026-04-01T10:00:00+02:00"},        # Entwurf zählt nicht
        {"id": "e-intern", "status": "published", "visibility": "members", "start_date": "2026-04-01T10:00:00+02:00"},
        {"id": "e-future", "status": "published", "start_date": "2026-12-28T10:00:00+01:00"},   # noch nicht begonnen
    ])
    await db.event_registrations.insert_many([
        {"id": "r1", "event_id": "e1", "status": "checked_in", "companion_count": 2},
        {"id": "r2", "event_id": "e1", "status": "checked_in"},
        {"id": "r3", "event_id": "e1", "status": "registered"},                                 # nicht da gewesen
        {"id": "r4", "event_id": "e2", "status": "checked_in"},
    ])
    await db.tournaments.insert_many([
        {"id": "t1", "status": "completed", "game_id": "g-fc", "start_date": "2026-05-02T12:00:00+02:00", "league_context": None},
        {"id": "t2", "status": "completed", "game_id": "g-fc", "start_date": "2026-06-02T12:00:00+02:00", "league_context": None},
        {"id": "t3", "status": "completed", "game_id": "g-mk", "start_date": "2026-07-02T12:00:00+02:00", "league_context": None},
        {"id": "t-liga", "status": "completed", "game_id": "g-mk", "start_date": "2026-07-03T12:00:00+02:00",
         "league_context": {"league_id": "l1"}},                                                 # Liga-Staffel zählt nicht
    ])
    await db.sponsor_reach_daily.insert_many([
        {"sponsor_id": "s1", "day": "2026-02-01", "kind": "view", "source": "sponsors-page", "count": 900},
        {"sponsor_id": "s2", "day": "2026-03-01", "kind": "view", "source": "event", "count": 384},
        {"sponsor_id": "s2", "day": "2026-03-01", "kind": "click", "source": "event", "count": 50},     # Klicks sind keine Einblendung
        {"sponsor_id": "s1", "day": "2025-12-31", "kind": "view", "source": "event", "count": 7000},    # vor dem Zeitraum
    ])
    await db.sponsor_airtime_daily.insert_many([
        {"sponsor_id": "s1", "day": "2026-03-07", "kind": "tv", "seconds": 3 * 3600},
        {"sponsor_id": "s2", "day": "2026-03-07", "kind": "tv", "seconds": 59},
    ])
    await db.mobile_push_tokens.insert_many([{"id": "p1", "enabled": True}, {"id": "p2"}, {"id": "p3", "enabled": False}])
    await db.references.insert_many([
        {"id": "ref1", "start_date": "2026-04-01", "entries": [{"placement": 1}, {"placement": 3}, {"placement": 9}]},
        {"id": "ref2", "start_date": "2026-05-01", "visibility": "members", "entries": [{"placement": 1}]},   # nicht öffentlich
    ])


def test_rounding_always_down():
    assert mediadaten.rounded(37) == ("37", "37")
    assert mediadaten.rounded(138) == ("100+", "über 100")
    assert mediadaten.rounded(150) == ("150", "150")
    assert mediadaten.rounded(1284) == ("1.000+", "über 1.000")
    assert mediadaten.rounded(1000) == ("1.000", "1.000")
    assert mediadaten.rounded(48_730) == ("48.000+", "über 48.000")
    assert mediadaten.rounded(212_400) == ("210.000+", "über 210.000")


def test_periods():
    now = date(2026, 12, 16)
    assert mediadaten.period(None, now=now) == ("jahr", date(2026, 1, 1), now)
    assert mediadaten.period("vorjahr", now=now) == ("vorjahr", date(2025, 1, 1), date(2025, 12, 31))
    assert mediadaten.period("12monate", now=now)[1] == date(2025, 12, 17)
    assert mediadaten.period("frei", "2026-02-01", "2026-02-28", now=now) == ("frei", date(2026, 2, 1), date(2026, 2, 28))
    with pytest.raises(mediadaten.PeriodError):
        mediadaten.period("frei", "2026-03-01", "2026-02-01", now=now)


@pytest.mark.asyncio
async def test_only_club_or_content_with_two_factor(flow):
    for role in ("player", "tournament_admin"):
        flow.act_as(await flow.add_user(role=role))
        assert (await flow.get(URL)).status_code == 403, role
        assert (await flow.get(f"{URL}/pdf")).status_code == 403, role
        assert (await flow.put(f"{URL}/einstellungen", json={})).status_code == 403, role
    user = await editor(flow, "content")
    flow.act_as({**user, "auth_mfa_verified": False})
    assert (await flow.get(URL)).status_code == 403
    flow.act_as(user)
    assert (await flow.get(URL)).status_code == 200
    await editor(flow, "club")
    assert (await flow.get(URL)).status_code == 200
    flow.act_as(None)
    assert (await flow.get(URL)).status_code == 401


@pytest.mark.asyncio
async def test_numbers_come_from_the_website(flow):
    await seed(flow)
    await editor(flow)
    response = await flow.get(URL)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["period"]["start"] == "2026-01-01" and body["period"]["end"] == "2026-12-16"
    sheet = body["document"]
    kpis = {row["key"]: row["value"] for row in sheet["kpis"]}
    # 137 aktive + 1 Ehrenmitglied; e1 + t1..t3 (ohne Entwurf, intern, Zukunft, Liga); vor Ort 3 + 1 Plätze bei e1.
    assert kpis == {"kpi:members": "100+", "kpi:events": "4", "kpi:onsite": "4"}
    reach = {row["key"]: row["value"] for row in sheet["reach"]}
    # TV: 3 Std. und 59 s = 180 Min., abgerundet auf den Schritt 50.
    assert reach == {"reach:sponsors": "über 1.000", "reach:tv": "über 150", "reach:app": "2"}
    assert [row["label"] for row in sheet["years"]] == ["2025", "2026"]
    assert sheet["games"] == ["EA SPORTS FC 26", "Mario Kart"]
    assert sheet["honours"] == ["2 Podestplätze bei externen Turnieren", "1 Sieg", "3 Teilnahmen an externen Turnieren"]
    keys = {row["key"]: row["available"] for row in body["keys"]}
    assert keys["kpi:discord"] is False and keys["reach:search"] is False and keys["chart"] is True


@pytest.mark.asyncio
async def test_empty_values_do_not_appear(flow):
    await editor(flow)
    sheet = (await flow.get(URL)).json()["document"]
    assert sheet["kpis"] == [] and sheet["reach"] == [] and sheet["years"] == []
    assert sheet["games"] == [] and sheet["honours"] == []
    pdf = await flow.get(f"{URL}/pdf")
    assert pdf.status_code == 200, pdf.text
    text = pdf_text(pdf.content)
    # Gesperrte Labels liest pymupdf Buchstabe für Buchstabe - darum ohne Leerzeichen vergleichen.
    flat = text.replace(" ", "")
    assert "Reichweite" not in text and "über" not in text and "MITGLIEDER" not in flat and "GESPIELTWIRD" not in flat


@pytest.mark.asyncio
async def test_settings_hide_values_and_social_is_only_fresh(flow):
    await seed(flow)
    await editor(flow)
    saved = await flow.put(f"{URL}/einstellungen", json={
        "intro": "  Ein   Verein  ", "hidden": ["kpi:members", "games", "unbekannt"], "contact_role": "Sponsoring",
        "social": [{"channel": "Instagram", "followers": 1160, "day": "2026-12-01"},
                   {"channel": "Alt", "followers": 999, "day": "2026-08-01"},        # älter als 90 Tage
                   {"channel": "", "followers": 50, "day": "2026-12-01"}]})        # ohne Kanal
    assert saved.status_code == 200, saved.text
    assert saved.json()["settings"]["hidden"] == ["kpi:members", "games"]
    assert saved.json()["settings"]["intro"] == "Ein Verein"
    stored = await flow.db.settings.find_one({"id": "mediadaten"}, {"_id": 0})
    assert "members" not in stored and "kpis" not in stored  # gespeichert wird nur die Auswahl
    sheet = (await flow.get(URL)).json()["document"]
    assert "kpi:members" not in {row["key"] for row in sheet["kpis"]}
    assert sheet["games"] == []
    social = [row for row in sheet["reach"] if row["key"] == "reach:social"]
    assert [(row["channel"], row["value"], row["when"]) for row in social] == [("Instagram", "über 1.000", "Stand 01.12.")]
    assert sheet["contact"]["role"] == "Sponsoring"


@pytest.mark.asyncio
async def test_pdf_is_one_page_without_money(flow):
    await seed(flow)
    await editor(flow)
    response = await flow.get(f"{URL}/pdf?zeitraum=jahr")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    assert print_render.page_count(response.content) == 1
    text = pdf_text(response.content)
    flat = text.replace(" ", "")
    assert "in Zahlen" in text and "TEILNEHMERVORORT" in flat and "Reichweite" in text
    for word in ("€", "Paket", "Preis", "Angebot"):
        assert word not in text, word
    preview = await flow.get(f"{URL}/vorschau.png")
    assert preview.status_code == 200 and preview.content[:8] == b"\x89PNG\r\n\x1a\n"


@pytest.mark.asyncio
async def test_bad_period_is_rejected(flow):
    await editor(flow)
    assert (await flow.get(f"{URL}?zeitraum=frei&von=2026-03-01&bis=2026-02-01")).status_code == 422
    assert (await flow.get(f"{URL}?zeitraum=frei&von=gestern")).status_code == 422


@pytest.mark.parametrize("kind", ["voll", "wenig", "uebervoll"])
def test_sheet_never_spills_onto_a_second_page(kind):
    """Abnahme: eine Seite A4, nichts abgeschnitten - auch mit allen Werten und langen Namen. Reicht der Platz nicht, fallen
    erst Erfolge, dann das Diagramm weg."""
    sheet = pdf_catalog.mediadaten_sheet(kind)
    flowable = pdf_service._MediadatenSheet(sheet)
    pdf = pdf_service.pdf_mediadaten(sheet)
    assert print_render.page_count(pdf) == 1
    flowable.wrap(170 * 28.3465 / 10, 230 * 28.3465 / 10)
    if kind == "uebervoll":
        assert flowable.dropped[:2] == ["honours", "chart"]
    else:
        assert flowable.dropped == []


# ---------------------------------------------------------------- öffentlicher Link mit Ablaufdatum
@pytest.mark.asyncio
async def test_public_link_shows_only_the_pdf_until_it_expires(flow, monkeypatch):
    from datetime import timedelta

    from services import log_safe, mediadaten_link

    clock = {"now": NOW}
    monkeypatch.setattr(mediadaten_link, "now_utc", lambda: clock["now"])
    await seed(flow)
    user = await editor(flow)
    assert (await flow.get(f"{URL}/link")).json() == {"active": False}
    issued = await flow.post(f"{URL}/link", json={"days": 30, "preset": "vorjahr"})
    assert issued.status_code == 200, issued.text
    link = issued.json()
    path = link["path"]
    assert path.startswith("/api/mediadaten/blatt.pdf?key=")
    assert link["period"] == {"preset": "vorjahr", "start": "2025-01-01", "end": "2025-12-31"}
    assert link["expires_at"].startswith("2027-01-15")
    status = (await flow.get(f"{URL}/link")).json()
    assert status["active"] is True and "path" not in status and status["expires_at"] == link["expires_at"]
    assert status["last_used_at"] is None
    stored = await flow.db.settings.find_one({"id": mediadaten_link.LINK_ID}, {"_id": 0})
    assert path.split("key=")[1] not in str(stored), "nur der Hash liegt in der Datenbank"

    flow.act_as(None)
    opened = await flow.get(path)
    assert opened.status_code == 200, opened.text
    assert opened.headers["content-type"] == "application/pdf" and opened.headers["cache-control"] == "no-store"
    assert opened.headers["content-disposition"].startswith("inline") and opened.headers["referrer-policy"] == "no-referrer"
    assert "set-cookie" not in opened.headers
    assert print_render.page_count(opened.content) == 1 and "2025" in pdf_text(opened.content)
    assert (await flow.get("/api/mediadaten/blatt.pdf?key=" + "x" * 43)).status_code == 404
    assert (await flow.get("/api/mediadaten/blatt.pdf")).status_code == 404
    too_long = await flow.get("/api/mediadaten/blatt.pdf?key=" + "x" * 300)
    assert too_long.status_code == 404 and "x" * 300 not in too_long.text, "ein zu langer Schlüssel sieht gleich aus"
    assert "key=***" in log_safe.redact_secret_paths(path) and path.split("key=")[1] not in log_safe.redact_secret_paths(path)
    per_link = await flow.db.rate_limits.find({"bucket": "mediadaten:public-link"}, {"_id": 0, "subject": 1}).to_list(None)
    assert len(per_link) == 1, "nur der echte Schlüssel hat einen Zähler, Geratenes nicht"
    assert per_link[0]["subject"] != mediadaten_link.token_hash(path.split("key=")[1])[:24], "Zähler nur per HMAC"

    clock["now"] = NOW + timedelta(days=2)
    flow.act_as(user)
    seen = (await flow.get(f"{URL}/link")).json()
    assert seen["last_used_at"].startswith("2026-12-16"), "zuletzt geöffnet"
    flow.act_as(None)

    clock["now"] = NOW + timedelta(days=31)
    expired = await flow.get(path)
    assert expired.status_code == 404, "abgelaufen"
    flow.act_as(user)
    assert (await flow.get(f"{URL}/link")).json() == {"active": False}


@pytest.mark.asyncio
async def test_new_link_replaces_the_old_and_revoke_ends_it(flow):
    await editor(flow)
    first = (await flow.post(f"{URL}/link", json={})).json()["path"]
    second = (await flow.post(f"{URL}/link", json={"days": 7, "preset": "frei", "start": "2026-03-01", "end": "2026-06-30"})).json()
    assert second["period"] == {"preset": "frei", "start": "2026-03-01", "end": "2026-06-30"}
    assert (await flow.get(first)).status_code == 404, "der alte Link gilt nicht mehr"
    assert (await flow.get(second["path"])).status_code == 200
    too_long = await flow.post(f"{URL}/link", json={"days": 91})
    backwards = await flow.post(f"{URL}/link", json={"preset": "frei", "start": "2026-06-01", "end": "2026-03-01"})
    assert too_long.status_code == 422 and backwards.status_code == 422
    revoked = await flow.delete(f"{URL}/link")
    assert revoked.json() == {"active": False}
    assert (await flow.get(second["path"])).status_code == 404
    flow.act_as(await flow.add_user(role="player"))
    issue_denied = await flow.post(f"{URL}/link", json={})
    revoke_denied = await flow.delete(f"{URL}/link")
    assert issue_denied.status_code == 403 and revoke_denied.status_code == 403


@pytest.mark.asyncio
async def test_link_keeps_its_days_over_new_year(flow, monkeypatch):
    """Am 29.12. mit „Dieses Jahr“ erzeugt: am 2.1. zeigt der Link weiter das alte Jahr, nicht das fast leere neue."""
    await seed(flow)
    # Beide Uhren fest: club_stats.parse_range zieht das Ende von „frei“ an club_today() - sonst hinge der Test am echten Tag.
    monkeypatch.setattr(mediadaten, "today", lambda: date(2026, 12, 29))
    monkeypatch.setattr(club_stats, "club_today", lambda: "2026-12-29")
    await editor(flow)
    link = (await flow.post(f"{URL}/link", json={"days": 30, "preset": "jahr"})).json()
    assert link["period"] == {"preset": "jahr", "start": "2026-01-01", "end": "2026-12-29"}

    monkeypatch.setattr(mediadaten, "today", lambda: date(2027, 1, 2))
    monkeypatch.setattr(club_stats, "club_today", lambda: "2027-01-02")
    flow.act_as(None)
    opened = await flow.get(link["path"])
    assert opened.status_code == 200, opened.text
    text = pdf_text(opened.content)
    assert "01.01.–29.12.2026" in text
    assert "01.01.–02.01.2027" not in text, "nicht das neue Jahr"


@pytest.mark.asyncio
async def test_public_link_answers_429_over_the_limit(flow, monkeypatch, still_rate_limit_clock):
    from routes import mediadaten_routes

    monkeypatch.setattr(mediadaten_routes, "PUBLIC_PER_ADDRESS", (2, 3600))
    for _ in range(2):
        missing = await flow.get("/api/mediadaten/blatt.pdf?key=" + "y" * 43)
        assert missing.status_code == 404
    blocked = await flow.get("/api/mediadaten/blatt.pdf?key=" + "y" * 43)
    assert blocked.status_code == 429
