"""Druck-PDFs aus Events und Turnieren (#2781) über die echten Routen.

Rechte, Daten aus dem Event, Sponsoren, Prüfung."""

from __future__ import annotations

import pathlib
import sys

import pymupdf
import pytest
import pytest_asyncio
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


@pytest.fixture
def uploads(tmp_path, monkeypatch):
    import pdf_service

    monkeypatch.setattr(pdf_service, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(pdf_service, "PUBLIC_UPLOAD_DIR", tmp_path / "public")
    return tmp_path


def text_of(response) -> str:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/pdf")
    doc = pymupdf.open(stream=response.content, filetype="pdf")
    # Zeilenumbrüche des Layouts spielen hier keine Rolle.
    return " ".join(" ".join(page.get_text() for page in doc.pages()).split())


async def add_event(flow, **fields) -> dict:
    event = {
        "id": new_id(),
        "slug": "weberei-cup",
        "name": "Weberei Lions Cup #1",
        "status": "scheduled",
        "visibility": "public",
        "start_date": "2027-01-31T12:30:00+00:00",
        "location": "Kulturweberei",
        "city": "Telfs",
        "description": "Ein Nachmittag voller Rennen.\n\nZweiter Absatz.",
        "has_registration": True,
        "program": "13:00 Check-in\n13:30 Start",
        **fields,
    }
    await flow.db.events.insert_one(dict(event))
    return event


async def add_sponsor(flow, name: str, **fields) -> dict:
    sponsor = {
        "id": new_id(),
        "name": name,
        "is_active": True,
        "tier": "gold",
        "show_on_pdf": True,
        **fields,
    }
    await flow.db.sponsors.insert_one(dict(sponsor))
    return sponsor


@pytest.mark.asyncio
async def test_event_flyer_und_plakat_aus_den_eventdaten(flow, uploads):
    # 3600 Bildpunkte reichen auch für A2 (gut 200 dpi über 426 mm Breite).
    Image.new("RGB", (3600, 2400), (40, 120, 160)).save(uploads / "kopf.jpg")
    chosen = await add_sponsor(flow, "Gewählter Sponsor")
    await add_sponsor(flow, "Anderer Sponsor")
    await add_sponsor(flow, "Ausgeblendet", show_on_pdf=False)
    event = await add_event(
        flow, banner_url="/api/static/uploads/kopf.jpg", sponsor_ids=[chosen["id"]]
    )
    flow.act_as(await flow.add_staff())

    flyer = text_of(
        await flow.get(f"/api/exports/events/{event['id']}/print/flyer.pdf?format=a5")
    )
    assert "Weberei Lions Cup #1" in flyer
    assert "So 31.01.2027" in flyer and "ab 13:30" in flyer
    assert "Kulturweberei, Telfs" in flyer and "Ein Nachmittag voller Rennen." in flyer
    assert "Check-in" in flyer and "lionsquad.at/events/weberei-cup" in flyer
    assert "Gewählter Sponsor" in flyer
    assert "Anderer Sponsor" not in flyer and "Ausgeblendet" not in flyer

    response = await flow.get(
        "/api/exports/events/weberei-cup/print/poster.pdf?format=a2"
    )
    assert "Weberei Lions Cup #1" in text_of(response)
    assert "plakat_a2_weberei-cup.pdf" in response.headers["content-disposition"]

    check = await flow.get(f"/api/exports/events/{event['id']}/print/check")
    assert check.status_code == 200, check.text
    body = check.json()
    assert [(item["kind"], item["format"]) for item in body["items"]] == [
        ("flyer", "a6"),
        ("flyer", "a5"),
        ("poster", "a3"),
        ("poster", "a2"),
    ]
    assert body["sponsors"] == ["Gewählter Sponsor"]
    assert body["warnings"] == [] and body["hints"] == []


@pytest.mark.asyncio
async def test_kleines_bild_und_fehlende_sponsoren_meldet_die_pruefung(flow, uploads):
    Image.new("RGB", (500, 300), (40, 120, 160)).save(uploads / "klein.jpg")
    event = await add_event(
        flow, banner_url="/api/static/uploads/klein.jpg", show_sponsors=False
    )
    await add_sponsor(flow, "Sponsor")
    flow.act_as(await flow.add_staff())
    body = (await flow.get(f"/api/exports/events/{event['id']}/print/check")).json()
    assert any("dpi" in warning and "A2" in warning for warning in body["warnings"])
    assert body["sponsors"] == []
    assert any("Sponsoren" in hint for hint in body["hints"])


@pytest.mark.asyncio
async def test_turnier_plakat_und_aufsteller_je_station(flow, uploads):
    await flow.db.games.insert_one({"id": "mk", "name": "Mario Kart 8 Deluxe"})
    event = await add_event(flow)
    tournament = await flow.create_tournament(
        title="Weberei Cup Turnier",
        game_id="mk",
        event_id=event["id"],
        start_date="2027-01-31T12:30:00+00:00",
        max_participants=32,
    )
    for name in ("Station 10", "Station 2", "Station 1"):
        await flow.db.stations.insert_one(
            {
                "id": new_id(),
                "name": name,
                "tournament_id": tournament["id"],
                "device_type": "switch",
                "notes": "Bitte Controller zurücklegen" if name == "Station 2" else "",
            }
        )
    await flow.db.stations.insert_one(
        {
            "id": new_id(),
            "name": "Fremde Station",
            "tournament_id": "anderes",
            "device_type": "pc",
        }
    )
    flow.act_as(await flow.add_staff())

    poster = text_of(
        await flow.get(f"/api/exports/tournaments/{tournament['id']}/print/poster.pdf")
    )
    assert "Weberei Cup Turnier" in poster and "32" in poster
    assert "MARIOKART8DELUXE" in poster.replace(" ", "").replace("\n", "")

    response = await flow.get(
        f"/api/exports/tournaments/{tournament['id']}/print/stations.pdf"
    )
    doc = pymupdf.open(stream=response.content, filetype="pdf")
    names = [" ".join(page.get_text().split()) for page in doc.pages()]
    assert len(names) == 3
    assert [
        "Station 1" in names[0],
        "Station 2" in names[1],
        "Station 10" in names[2],
    ] == [True, True, True]
    assert "Bitte Controller zurücklegen" in names[1]
    assert "Fremde Station" not in "".join(names)

    body = (
        await flow.get(f"/api/exports/tournaments/{tournament['id']}/print/check")
    ).json()
    assert body["stations"] == 3
    assert [item["kind"] for item in body["items"]] == ["poster", "poster", "stations"]


@pytest.mark.asyncio
async def test_nur_mit_recht(flow, uploads):
    event = await add_event(flow)
    tournament = await flow.create_tournament(title="Turnier")
    flow.act_as(await flow.add_user())
    for url in (
        f"/api/exports/events/{event['id']}/print/flyer.pdf",
        f"/api/exports/events/{event['id']}/print/check",
        f"/api/exports/tournaments/{tournament['id']}/print/poster.pdf",
        f"/api/exports/tournaments/{tournament['id']}/print/stations.pdf",
    ):
        assert (await flow.get(url)).status_code == 403, url
    flow.act_as(await flow.add_staff())
    assert (
        await flow.get("/api/exports/events/gibt-es-nicht/print/flyer.pdf")
    ).status_code == 404
    assert (
        await flow.get(f"/api/exports/events/{event['id']}/print/flyer.pdf?format=a4")
    ).status_code == 422
