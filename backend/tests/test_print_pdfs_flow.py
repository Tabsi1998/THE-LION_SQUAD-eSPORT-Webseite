"""Druck-PDFs aus Events und Turnieren (#2781) über die echten Routen.

Rechte, Daten aus dem Event, Sponsoren, Prüfung."""

from __future__ import annotations

import io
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
    # Datum und Uhrzeit stehen in Versalien wie beim Aufsteller (Druck-Stil).
    assert "SO 31.01.2027 · AB 13:30" in flyer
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
    # Name in Versalien wie auf dem Büro-Schild, dazu Gerät · Spiel und der Aufruf zur Anmeldung.
    assert [
        "STATION 1 " in names[0],
        "STATION 2 " in names[1],
        "STATION 10 " in names[2],
    ] == [True, True, True]
    assert "SWITCH · MARIO KART 8 DELUXE" in names[0]
    assert "SCANNENUNDANMELDEN" in names[0].replace(" ", "")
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


# ---------- Teil 2: Druck-Einstellungen, Vorschau, Bildschirm-PDF, Sponsor je Station ----------


@pytest.mark.asyncio
async def test_druck_einstellungen_je_event(flow, uploads):
    Image.new("RGB", (3600, 2400), (200, 60, 40)).save(uploads / "druck.jpg")
    event_sponsor = await add_sponsor(flow, "Event-Sponsor")
    print_sponsor = await add_sponsor(flow, "Nur-Druck-Sponsor")
    hidden = await add_sponsor(flow, "Nicht freigegeben", show_on_pdf=False)
    event = await add_event(flow, sponsor_ids=[event_sponsor["id"]])
    flow.act_as(await flow.add_staff())
    base = f"/api/exports/events/{event['id']}/print"

    view = (await flow.get(f"{base}/settings")).json()
    assert (
        view["settings"]["sponsor_mode"] == "event"
        and view["settings"]["title"] is None
    )
    assert view["defaults"]["title"] == "Weberei Lions Cup #1"
    assert view["defaults"]["sponsors"] == ["Event-Sponsor"]
    assert {row["name"] for row in view["sponsors"]} == {
        "Event-Sponsor",
        "Nur-Druck-Sponsor",
    }

    saved = await flow.put(
        f"{base}/settings",
        json={
            "photo_url": "/api/static/uploads/druck.jpg",
            "title": "Lions Cup im Winter",
            "message": "Nur auf dem Druck.",
            "cta": "Gleich anmelden",
            "sponsor_mode": "custom",
            "sponsor_ids": [
                print_sponsor["id"],
                hidden["id"],
                "gibt-es-nicht",
                print_sponsor["id"],
            ],
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["settings"]["sponsor_ids"] == [
        print_sponsor["id"],
        hidden["id"],
    ]
    stored = await flow.db.events.find_one({"id": event["id"]})
    assert stored["print_settings"]["title"] == "Lions Cup im Winter"

    flyer = text_of(await flow.get(f"{base}/flyer.pdf?format=a6"))
    assert (
        "Lions Cup im Winter" in flyer
        and "Nur auf dem Druck." in flyer
        and "GLEICHANMELDEN" in flyer.replace(" ", "")
    )
    assert "Nur-Druck-Sponsor" in flyer
    assert "Event-Sponsor" not in flyer and "Nicht freigegeben" not in flyer
    check = (await flow.get(f"{base}/check")).json()
    assert check["sponsors"] == ["Nur-Druck-Sponsor"] and check["qr_ok"] is True
    assert not any("Foto" in hint for hint in check["hints"])

    # Keine Sponsoren nur für den Druck.
    await flow.put(f"{base}/settings", json={"sponsor_mode": "none"})
    check = (await flow.get(f"{base}/check")).json()
    assert check["sponsors"] == []

    # Das Druckbild muss ein hochgeladenes Bild sein; unbekannte Felder gibt es nicht.
    bad = await flow.put(
        f"{base}/settings", json={"photo_url": "https://example.org/bild.jpg"}
    )
    assert bad.status_code == 422
    unknown = await flow.put(f"{base}/settings", json={"farbe": "rot"})
    assert unknown.status_code == 422


@pytest.mark.asyncio
async def test_vorschau_und_bildschirm_pdf(flow, uploads):
    event = await add_event(flow)
    tournament = await flow.create_tournament(title="Turnier", event_id=event["id"])
    for name in ("Station 1", "Station 2"):
        await flow.db.stations.insert_one(
            {
                "id": new_id(),
                "name": name,
                "tournament_id": tournament["id"],
                "device_type": "switch",
            }
        )
    flow.act_as(await flow.add_staff())
    base = f"/api/exports/events/{event['id']}/print"

    png = await flow.get(f"{base}/flyer.png?format=a5&page=2")
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"
    image = Image.open(io.BytesIO(png.content))
    assert image.height / image.width == pytest.approx(210 / 148, abs=0.01)
    missing = await flow.get(f"{base}/flyer.png?page=3")
    poster = await flow.get(f"{base}/poster.png?format=a2")
    assert missing.status_code == 404 and poster.status_code == 200

    screen = await flow.get(f"{base}/flyer.pdf?format=a6&screen=true")
    assert (
        "flyer_a6_weberei-cup_bildschirm.pdf" in screen.headers["content-disposition"]
    )
    doc = pymupdf.open(stream=screen.content, filetype="pdf")
    assert doc.page_count == 2 and round(doc[0].rect.width / 72 * 25.4) == 105

    tbase = f"/api/exports/tournaments/{tournament['id']}/print"
    codes = [
        (await flow.get(f"{tbase}/{path}")).status_code
        for path in ("stations.png?page=2", "stations.png?page=3", "poster.png")
    ]
    assert codes == [200, 404, 200]
    screen = await flow.get(f"{tbase}/stations.pdf?screen=true")
    doc = pymupdf.open(stream=screen.content, filetype="pdf")
    assert doc.page_count == 2


@pytest.mark.asyncio
async def test_sponsor_je_station(flow, uploads):
    event_sponsor = await add_sponsor(flow, "Event-Sponsor")
    station_sponsor = await add_sponsor(flow, "Stations-Sponsor", tier="bronze")
    paused = await add_sponsor(flow, "Pausiert", is_active=False)
    event = await add_event(flow, sponsor_ids=[event_sponsor["id"]])
    tournament = await flow.create_tournament(title="Turnier", event_id=event["id"])
    staff = await flow.add_staff()
    flow.act_as(staff)
    created = await flow.post(
        "/api/stations",
        json={
            "name": "Station 1",
            "device_type": "switch",
            "tournament_id": tournament["id"],
            "sponsor_id": station_sponsor["id"],
        },
    )
    assert created.status_code == 200, created.text
    second = await flow.post(
        "/api/stations",
        json={
            "name": "Station 2",
            "device_type": "switch",
            "tournament_id": tournament["id"],
        },
    )
    third = await flow.post(
        "/api/stations",
        json={
            "name": "Station 3",
            "device_type": "switch",
            "tournament_id": tournament["id"],
            "sponsor_id": paused["id"],
        },
    )
    assert second.json()["sponsor_id"] is None and third.status_code == 200
    unknown = await flow.patch(
        f"/api/stations/{second.json()['id']}", json={"sponsor_id": "gibt-es-nicht"}
    )
    assert unknown.status_code == 404

    response = await flow.get(
        f"/api/exports/tournaments/{tournament['id']}/print/stations.pdf"
    )
    doc = pymupdf.open(stream=response.content, filetype="pdf")
    pages = [" ".join(page.get_text().split()) for page in doc.pages()]
    assert "Stations-Sponsor" in pages[0] and "Event-Sponsor" not in pages[0]
    assert "Event-Sponsor" in pages[1]
    # Ein nicht freigegebener Sponsor kommt nicht aufs Blatt - dann gilt der des Events.
    assert "Pausiert" not in pages[2] and "Event-Sponsor" in pages[2]

    cleared = await flow.patch(
        f"/api/stations/{created.json()['id']}", json={"sponsor_id": None}
    )
    assert cleared.status_code == 200 and cleared.json()["sponsor_id"] is None
    check = (
        await flow.get(f"/api/exports/tournaments/{tournament['id']}/print/check")
    ).json()
    assert (
        check["stations"] == 3
        and check["station_sponsors"] == 0
        and check["qr_ok"] is True
    )

    flow.act_as(await flow.add_user())
    denied = [
        (await flow.get("/api/exports/print/sponsors")).status_code,
        (
            await flow.get(f"/api/exports/events/{event['id']}/print/settings")
        ).status_code,
        (
            await flow.put(f"/api/exports/events/{event['id']}/print/settings", json={})
        ).status_code,
        (
            await flow.get(
                f"/api/exports/tournaments/{tournament['id']}/print/stations.png"
            )
        ).status_code,
    ]
    assert denied == [403, 403, 403, 403]
    flow.act_as(staff)
    names = [
        row["name"] for row in (await flow.get("/api/exports/print/sponsors")).json()
    ]
    assert names == ["Event-Sponsor", "Stations-Sponsor"]
