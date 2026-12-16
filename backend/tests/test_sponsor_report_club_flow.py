"""Reichweite des Vereins im Sponsoring-Bericht (#3122): Suche, Turniere und App aus der Statistik (#3090) als Auskunft - ohne
Quelle keine Zeile statt einer 0, abwählbar, und auf Wunsch ein Bericht ganz ohne Betrag und Angebot.
Gleiche Testwelt wie ``test_sponsor_report_flow`` (heute = 25.09.2026, Gold-Sponsor mit Laufzeit 2026). Erfundene Firmen."""
import pathlib
import sys
from datetime import datetime, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import sponsor_report, sponsor_report_club  # noqa: E402
from test_sponsor_report_flow import editor, pdf_text, seed  # noqa: E402 - dieselbe Testwelt


@pytest_asyncio.fixture
async def flow(monkeypatch):
    monkeypatch.setattr(sponsor_report, "now_moment", lambda: datetime(2026, 9, 25, 10, 0, tzinfo=timezone.utc))
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def _search_day(day: str, clicks: int, impressions: int) -> list[dict]:
    return [{"source": "search_console", "day": day, "metric": metric, "key": "", "value": value}
            for metric, value in (("clicks", clicks), ("impressions", impressions), ("position_weighted", impressions * 8.0))]


async def seed_club(flow):
    await flow.db.stats_daily.insert_many([
        *_search_day("2025-12-01", 7, 300),       # vor dem Zeitraum: Messung läuft schon länger
        *_search_day("2026-03-01", 40, 1000),
        *_search_day("2026-08-01", 60, 1400),
        *_search_day("2027-01-02", 999, 99999),   # nach dem Zeitraum
    ])
    await flow.db.tournament_registrations.insert_many([
        {"id": "r1", "tournament_id": "t1", "status": "approved"},
        {"id": "r2", "tournament_id": "t1", "status": "checked_in"},
        {"id": "r3", "tournament_id": "t1", "status": "rejected"},     # zählt nicht
        {"id": "r4", "tournament_id": "t2", "status": "approved"},     # Liga-Staffel zählt nicht
        {"id": "r5", "tournament_id": "t3", "status": "approved"},     # noch nicht begonnen
    ])
    await flow.db.mobile_push_tokens.insert_many([
        {"id": "p1", "user_id": "u1", "platform": "android", "enabled": True},
        {"id": "p2", "user_id": "u2", "platform": "android"},
        {"id": "p3", "user_id": "u3", "platform": "android", "enabled": False},   # abgemeldet
    ])


@pytest.mark.asyncio
async def test_report_shows_club_reach_in_the_period(flow):
    await seed(flow)
    await seed_club(flow)
    await editor(flow)
    view = await flow.get("/api/sponsoring/reports/s-gold")
    assert view.status_code == 200, view.text
    body = view.json()
    # Turniere: Mario Kart Cup (t1) und Smash Night (t4); die Liga-Staffel und der Herbst-Cup (nach heute) nicht.
    assert body["club_reach"] == [
        {"key": "club:search", "text": "Unsere Website erschien 2.400-mal in den Google-Suchergebnissen, 100 Besuche kamen von dort."},
        {"key": "club:tournaments", "text": "2 Turniere des Vereins mit zusammen 2 Anmeldungen."},
        {"key": "club:app", "text": "Die LionsAPP ist auf 2 Geräten mit Benachrichtigungen angemeldet (Stand des Berichts)."},
    ]
    assert body["document"]["club_reach"] == [row["text"] for row in body["club_reach"]]

    pdf = await flow.post("/api/sponsoring/reports/s-gold/pdf", json=body["draft"])
    assert pdf.status_code == 200, pdf.text
    text = pdf_text(pdf.content)
    assert "Reichweite des Vereins" in text
    assert "2.400-mal in den Google-Suchergebnissen" in text


@pytest.mark.asyncio
async def test_missing_sources_are_left_out_not_shown_as_zero(flow):
    await seed(flow)
    await editor(flow)
    await flow.db.tournaments.delete_many({})
    body = (await flow.get("/api/sponsoring/reports/s-gold")).json()
    assert body["club_reach"] == []
    assert body["document"]["club_reach"] == []
    pdf = await flow.post("/api/sponsoring/reports/s-gold/pdf", json=body["draft"])
    assert "Reichweite des Vereins" not in pdf_text(pdf.content)


@pytest.mark.asyncio
async def test_search_says_since_when_it_is_measured(flow):
    await seed(flow)
    await editor(flow)
    await flow.db.stats_daily.insert_many(_search_day("2026-06-10", 1, 50))
    body = (await flow.get("/api/sponsoring/reports/s-gold")).json()
    assert body["club_reach"][0] == {
        "key": "club:search",
        "text": "Unsere Website erschien 50-mal in den Google-Suchergebnissen (erfasst seit 10.06.2026), 1 Besuch kam von dort.",
    }


@pytest.mark.asyncio
async def test_club_reach_lines_can_be_left_out(flow):
    await seed(flow)
    await seed_club(flow)
    await editor(flow)
    draft = (await flow.get("/api/sponsoring/reports/s-gold")).json()["draft"]
    preview = await flow.post("/api/sponsoring/reports/s-gold/preview", json={**draft, "excluded": ["club:search", "club:app"]})
    assert preview.status_code == 200, preview.text
    data = preview.json()
    assert data["document"]["club_reach"] == ["2 Turniere des Vereins mit zusammen 2 Anmeldungen."]
    # Zum Wiederanhaken bleiben alle Zeilen in der Verwaltung sichtbar.
    assert [row["key"] for row in data["club_reach"]] == list(sponsor_report_club.KEYS)


@pytest.mark.asyncio
async def test_info_only_report_has_no_money_and_no_offer(flow):
    await seed(flow)
    await seed_club(flow)
    await editor(flow)
    draft = {**(await flow.get("/api/sponsoring/reports/s-gold")).json()["draft"], "current_amount": 1000, "offer_amount": 1200,
             "personal_text": "Danke für ein starkes Jahr!"}

    full = (await flow.post("/api/sponsoring/reports/s-gold/preview", json=draft)).json()["document"]
    assert full["info_only"] is False and full["offer"]
    assert {"label": "Betrag", "value": "1.000 €"} in full["facts"]

    saved = await flow.put("/api/sponsoring/reports/s-gold", json={**draft, "info_only": True})
    assert saved.status_code == 200, saved.text
    assert saved.json()["draft"]["info_only"] is True
    document = saved.json()["document"]
    assert document["info_only"] is True and document["offer"] is None
    assert not any(row["label"] == "Betrag" for row in document["facts"])

    pdf = await flow.post("/api/sponsoring/reports/s-gold/pdf", json={**draft, "info_only": True})
    assert pdf.status_code == 200, pdf.text
    text = pdf_text(pdf.content)
    assert "€" not in text
    assert "Verlängerungsangebot" not in text and "Oder eine Stufe höher" not in text
    assert "Danke für ein starkes Jahr" not in text
    assert "Leistungsnachweis" in text and "Reichweite des Vereins" in text


def test_rows_without_data_say_nothing():
    assert sponsor_report_club.rows(None) == []
    empty = {"start": "2026-01-01", "until": "2026-09-25", "search": {"clicks": 0, "impressions": 0, "measured_since": "2025-01-01"},
             "tournaments": {"count": 0, "registrations": 0}, "app_devices": 0}
    assert sponsor_report_club.rows(empty) == []
    one = {**empty, "search": {"clicks": 0, "impressions": 1, "measured_since": "2025-01-01"}, "tournaments": {"count": 1, "registrations": 0},
           "app_devices": 1}
    assert [row["text"] for row in sponsor_report_club.rows(one)] == [
        "Unsere Website erschien 1-mal in den Google-Suchergebnissen.",
        "1 Turnier des Vereins.",
        "Die LionsAPP ist auf einem Gerät mit Benachrichtigungen angemeldet (Stand des Berichts).",
    ]
