"""Reichweite im Sponsoring-Bericht (#1955, TAB-527): Klicks und Bildzeit im Zeitraum in leichten Sätzen, je Turnier und
Event, mit Vorjahr nur bei vollständig gemessenem Vorjahr, abwählbar - und ein klarer Satz, wo noch nichts gemessen ist.
Gleiche Testwelt wie ``test_sponsor_report_flow`` (heute = 25.09.2026, Gold-Sponsor mit Laufzeit 2026). Erfundene Firmen."""
import pathlib
import sys

from datetime import date, datetime, timedelta, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import sponsor_report, sponsor_report_reach  # noqa: E402
from services.dolibarr_policy import club_today  # noqa: E402
from test_sponsor_report_flow import editor, pdf_text, seed  # noqa: E402 - dieselbe Testwelt


@pytest_asyncio.fixture
async def flow(monkeypatch):
    # Wie in test_sponsor_report_flow: heute ist der 25.09.2026.
    monkeypatch.setattr(sponsor_report, "now_moment", lambda: datetime(2026, 9, 25, 10, 0, tzinfo=timezone.utc))
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def seed_reach(flow):
    await flow.db.sponsor_reach_daily.insert_many([
        {"sponsor_id": "s-other", "day": "2024-12-01", "kind": "click", "source": "home", "count": 1},   # Messung läuft seit 2024
        {"sponsor_id": "s-gold", "day": "2025-03-01", "kind": "click", "source": "home", "count": 20},   # Vorjahr
        {"sponsor_id": "s-gold", "day": "2026-04-01", "kind": "click", "source": "home", "count": 30},
        {"sponsor_id": "s-gold", "day": "2026-05-01", "kind": "click", "source": "footer", "count": 12},
        {"sponsor_id": "s-gold", "day": "2026-10-01", "kind": "click", "source": "home", "count": 99},   # nach heute
    ])
    await flow.db.tournaments.insert_one({"id": "t5", "title": "Sommer-Cup", "status": "completed", "start_date": "2026-07-01T15:00:00+02:00",
                                          "event_id": "e6"})
    await flow.db.sponsor_airtime_daily.insert_many([
        {"sponsor_id": "s-gold", "day": "2026-05-02", "tournament_id": "t1", "event_id": None, "kind": "moment", "seconds": 2700},
        {"sponsor_id": "s-gold", "day": "2026-07-01", "tournament_id": "t5", "event_id": "e6", "kind": "presented", "seconds": 1800},
        {"sponsor_id": "s-gold", "day": "2026-07-01", "tournament_id": None, "event_id": "e6", "kind": "moment", "seconds": 900},
    ])


@pytest.mark.asyncio
async def test_report_shows_clicks_and_airtime_in_plain_sentences(flow):
    await seed(flow)
    await seed_reach(flow)
    await editor(flow)
    view = await flow.get("/api/sponsoring/reports/s-gold")
    assert view.status_code == 200, view.text
    reach = view.json()["document"]["proof"]["reach"]
    assert reach["clicks"] == [
        "42 Klicks auf deine Website über dein Logo bei uns.",
        "Davon 30 auf der Startseite und 12 in der Fußzeile.",
        "Im gleichen Zeitraum des Vorjahres: 20 Klicks.",
    ]
    assert reach["airtime"] == [
        "Dein Logo war bei 2 Turnieren und 1 Event zusammengerechnet 1 Std. 30 Min. auf unseren Bildschirmen (TV und Beamer) zu sehen, "
        "gemessen seit 02.05.2026. Laufen mehrere Bildschirme gleichzeitig, zählt jeder mit.",
    ]
    assert reach["airtime_rows"] == [
        {"day": "02.05.2026", "name": "Mario Kart Cup", "event": "", "time": "45 Min."},
        {"day": "01.07.2026", "name": "Sommer-Cup", "event": "Sommerfest", "time": "30 Min."},
        {"day": "01.07.2026", "name": "Sommerfest", "event": "", "time": "15 Min."},
    ]
    # Sichtbarkeit misst in dieser Testwelt noch nicht: ein Satz statt einer Null.
    assert reach["notes"] == ["Wie oft dein Logo auf unseren Seiten zu sehen war, zählen wir erst seit Kurzem – für diesen Zeitraum gibt es noch keine Zahl."]
    # Die Verwaltung bekommt die Rohwerte für die Haken (Schritt 4).
    raw = view.json()["proof"]["reach"]
    assert raw["clicks"]["total"] == 42 and raw["airtime"]["seconds"] == 5400
    assert [row["key"] for row in raw["airtime"]["rows"]] == ["airtime:t:t1", "airtime:t:t5", "airtime:e:e6"]


@pytest.mark.asyncio
async def test_left_out_lines_stay_out_of_preview_and_pdf(flow):
    await seed(flow)
    await seed_reach(flow)
    await editor(flow)
    draft = (await flow.get("/api/sponsoring/reports/s-gold")).json()["draft"]
    draft["excluded"] = ["reach:previous", "airtime:t:t1"]
    preview = await flow.post("/api/sponsoring/reports/s-gold/preview", json=draft)
    assert preview.status_code == 200, preview.text
    reach = preview.json()["document"]["proof"]["reach"]
    assert reach["clicks"] == ["42 Klicks auf deine Website über dein Logo bei uns.", "Davon 30 auf der Startseite und 12 in der Fußzeile."]
    assert reach["airtime"][0].startswith("Dein Logo war bei 1 Turnier und 1 Event zusammengerechnet 45 Min.")
    assert [row["name"] for row in reach["airtime_rows"]] == ["Sommer-Cup", "Sommerfest"]

    res = await flow.post("/api/sponsoring/reports/s-gold/pdf", json={**draft, "excluded": ["reach:airtime"]})
    assert res.status_code == 200, res.text
    text = pdf_text(res.content)
    assert "Reichweite in Zahlen" in text and "42 Klicks auf deine Website" in text and "Vorjahres: 20 Klicks" in text
    assert "Bildschirmen" not in text


@pytest.mark.asyncio
async def test_left_out_clicks_stay_out_of_the_pdf(flow):
    # Ohne Haken bei „Klicks“ fehlen im PDF alle Klick-Sätze - auch das Vorjahr und der Klick-Hinweis „erst seit Kurzem“ -,
    # die Bildzeit bleibt stehen.
    await seed(flow)
    await seed_reach(flow)
    await editor(flow)
    draft = (await flow.get("/api/sponsoring/reports/s-gold")).json()["draft"]
    res = await flow.post("/api/sponsoring/reports/s-gold/pdf", json={**draft, "excluded": ["reach:clicks"]})
    assert res.status_code == 200, res.text
    text = pdf_text(res.content)
    assert "Klicks" not in text and "Klicks auf dein Logo zählen wir" not in text
    assert "Reichweite in Zahlen" in text and "Bildschirmen" in text


@pytest.mark.asyncio
async def test_without_measurement_the_report_says_so_instead_of_zero(flow):
    await seed(flow)
    await editor(flow)
    reach = (await flow.get("/api/sponsoring/reports/s-gold")).json()["document"]["proof"]["reach"]
    assert reach["clicks"] == [] and reach["airtime"] == [] and reach["airtime_rows"] == []
    assert reach["notes"] == [
        "Klicks auf dein Logo zählen wir erst seit Kurzem – für diesen Zeitraum gibt es noch keine Zahl.",
        "Wie oft dein Logo auf unseren Seiten zu sehen war, zählen wir erst seit Kurzem – für diesen Zeitraum gibt es noch keine Zahl.",
        "Wie lange dein Logo auf TV und Beamer zu sehen war, messen wir erst seit Kurzem – für diesen Zeitraum gibt es noch keine Zahl.",
    ]
    res = await flow.post("/api/sponsoring/reports/s-gold/pdf", json=(await flow.get("/api/sponsoring/reports/s-gold")).json()["draft"])
    assert res.status_code == 200, res.text
    text = pdf_text(res.content)
    assert "zählen wir erst seit Kurzem" in text and " 0 Klicks" not in text


@pytest.mark.asyncio
async def test_sponsor_without_website_or_tv_gets_only_the_fitting_sentence(flow):
    await seed(flow)
    await seed_reach(flow)
    await editor(flow)
    reach = (await flow.get("/api/sponsoring/reports/s-bronze")).json()["document"]["proof"]["reach"]
    # Bronze: keine Website, kein TV - kein Klick-Satz mit 0, keine Bildzeit, nur der Hinweis zur Website.
    assert reach["clicks"] == [] and reach["airtime"] == []
    assert reach["notes"] == ["Klicks: Für dich ist bei uns keine Website hinterlegt – darum gibt es keine Klicks zu zählen.",
                              "Wie oft dein Logo auf unseren Seiten zu sehen war, zählen wir erst seit Kurzem – für diesen Zeitraum gibt es noch keine Zahl."]


def base(**over):
    data = {"start": "2026-01-01", "until": "2026-09-25", "has_link": True, "on_tv": True,
            "clicks": {"total": 0, "by_source": {}, "measured_since": "2025-01-01"},
            "airtime": {"seconds": 0, "rows": [], "measured_since": "2025-01-01"}, "previous": None}
    data.update(over)
    return data


def test_zero_is_never_written_out():
    out = sponsor_report_reach.lines(base())
    assert out == {"clicks": [], "views": [], "airtime": [], "airtime_rows": [], "notes": []}


def test_one_click_and_a_single_source():
    out = sponsor_report_reach.lines(base(clicks={"total": 1, "by_source": {"home": 1}, "measured_since": "2026-03-01"}))
    assert out["clicks"] == ["1 Klick auf deine Website über dein Logo bei uns (gezählt seit 01.03.2026)."]


def test_airtime_under_a_minute_is_left_out():
    rows = [{"key": "airtime:t:x", "kind": "tournament", "name": "Kurz", "event": "", "day": "2026-05-01", "seconds": 40}]
    out = sponsor_report_reach.lines(base(airtime={"seconds": 40, "rows": rows, "measured_since": "2025-01-01"}))
    assert out["airtime"] == [] and out["airtime_rows"] == []


def test_former_and_sponsors_page_are_merged_in_the_sources():
    out = sponsor_report_reach.lines(base(clicks={"total": 9, "by_source": {"sponsors-page": 4, "former": 1, "event": 4}, "measured_since": "2025-01-01"}))
    assert out["clicks"][1] == "Davon 5 auf der Sponsorenseite und 4 auf Event-Seiten."


@pytest.mark.asyncio
async def test_admin_list_shows_the_last_thirty_days_per_sponsor(flow):
    await seed(flow)
    await editor(flow)
    today = date.fromisoformat(club_today())
    await flow.db.sponsor_reach_daily.insert_many([
        {"sponsor_id": "s-gold", "day": today.isoformat(), "kind": "click", "source": "home", "count": 5},
        {"sponsor_id": "s-gold", "day": (today - timedelta(days=29)).isoformat(), "kind": "click", "source": "footer", "count": 2},
        {"sponsor_id": "s-gold", "day": (today - timedelta(days=30)).isoformat(), "kind": "click", "source": "home", "count": 100},
        {"sponsor_id": "s-gold", "day": today.isoformat(), "kind": "view", "source": "sponsors-page", "count": 3},
    ])
    await flow.db.sponsor_airtime_daily.insert_one({"sponsor_id": "s-gold", "day": today.isoformat(), "tournament_id": "t1", "event_id": None,
                                                    "kind": "moment", "seconds": 600})
    res = await flow.get("/api/sponsors/admin")
    assert res.status_code == 200, res.text
    by_id = {row["id"]: row for row in res.json()}
    assert by_id["s-gold"]["reach_30d"] == {"clicks": 7, "views": 3, "seconds": 600}
    assert by_id["s-bronze"]["reach_30d"] == {"clicks": 0, "views": 0, "seconds": 0}


@pytest.mark.asyncio
async def test_views_are_their_own_plain_sentence(flow):
    await seed(flow)
    await seed_reach(flow)
    await flow.db.sponsor_reach_daily.insert_many([
        {"sponsor_id": "s-gold", "day": "2026-06-01", "kind": "view", "source": "sponsors-page", "count": 100},
        {"sponsor_id": "s-gold", "day": "2026-07-01", "kind": "view", "source": "event", "count": 20},
    ])
    await editor(flow)
    view = (await flow.get("/api/sponsoring/reports/s-gold")).json()
    reach = view["document"]["proof"]["reach"]
    assert reach["views"] == [
        "Dein Logo war 120-mal auf unseren Seiten im Bild (gezählt seit 01.06.2026) – gezählt nur, wenn es wirklich zu sehen war.",
        "Davon 100 auf der Sponsorenseite und 20 auf Event-Seiten.",
    ]
    # Klicks messen seit 2024 - ihr Satz bleibt, die Sichtbarkeit ändert ihn nicht.
    assert reach["clicks"][0] == "42 Klicks auf deine Website über dein Logo bei uns."
    draft = {**view["draft"], "excluded": ["reach:views"]}
    res = await flow.post("/api/sponsoring/reports/s-gold/pdf", json=draft)
    assert res.status_code == 200, res.text
    assert "auf unseren Seiten im Bild" not in pdf_text(res.content)
