"""Sponsor-Fußband auf Turnier-PDFs und Urkunden (#2931), durch die echten Routen.

Die Pakete versprechen Logos auf Turniergrafiken und Urkunden. Das Band „Präsentiert von unseren Partnern“ erscheint, sobald
ein Sponsor den Haken „PDF“ trägt (oder ohne gesetzten Haken die Vorgabe seiner Stufe es vorsieht): mit Logo als Bild,
ohne Logo mit Namen. Ohne Haken, außerhalb der Vertragslaufzeit (Wiener Tag) oder ausgeblendet kommt niemand hinein, und
ganz ohne Sponsor bleibt das Band weg. Alle Firmen sind erfunden.

Die Urkunde (Premium-Layout, #3089) trägt statt des Bands eine Zeile im Rahmen: „MIT UNTERSTÜTZUNG VON · …“ mit
höchstens drei Namen, ohne Logos - dieselbe Auswahl der Sponsoren wie im Band.
"""
import io
import pathlib
import re
import sys
from datetime import date, timedelta

import pymupdf
import pytest
import pytest_asyncio
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import pdf_service  # noqa: E402
from flow_harness import make_flow  # noqa: E402

# Listen (Stil 2, #3089): „UNTERSTÜTZT VON“ (``pdf_style.draw_sponsor_band``); Urkunde: ihr eigenes Band.
BANDS = ("UNTERSTÜTZT VON", "PRÄSENTIERT VON UNSEREN PARTNERN")
# Unteres Seitenband: bis 2,9 cm über dem Seitenrand (``pdf_style.BAND_BOTTOM + BAND_H``).
BAND_TOP_PT = 2.9 / 2.54 * 72


@pytest_asyncio.fixture
async def flow(monkeypatch, tmp_path):
    monkeypatch.setattr(pdf_service, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(pdf_service, "PUBLIC_UPLOAD_DIR", tmp_path / "public")
    buffer = io.BytesIO()
    Image.new("RGB", (240, 80), (200, 30, 30)).save(buffer, format="PNG")
    (tmp_path / "goldlogo.png").write_bytes(buffer.getvalue())
    instance, shutdown = make_flow()
    await instance.db.mutation_locks.create_index("resource", unique=True)
    try:
        yield instance
    finally:
        await shutdown()


def day(offset: int) -> str:
    # Weit genug weg vom Tageswechsel, dass Wiener Tag und UTC-Tag hier nie auseinanderlaufen.
    return (date.today() + timedelta(days=offset)).isoformat()


async def seed_sponsors(flow):
    await flow.db.sponsors.insert_many([
        {"id": "s-gold", "name": "Goldfirma Logo", "tier": "gold", "is_active": True, "show_on_pdf": True, "logo_url": "/uploads/goldlogo.png"},
        # Ohne gesetzten Haken: Vorgabe der Stufe - beim Hauptsponsor gehört das PDF dazu.
        {"id": "s-main", "name": "Hauptsponsor Name", "tier": "main", "is_active": True},
        {"id": "s-ohne", "name": "Silberfirma Ohne", "tier": "silver", "is_active": True, "show_on_pdf": False},
        {"id": "s-bronze", "name": "Bronzefirma Vorgabe", "tier": "bronze", "is_active": True},
        {"id": "s-alt", "name": "Altfirma Vorbei", "tier": "gold", "is_active": True, "show_on_pdf": True, "contract_end": day(-3)},
        {"id": "s-neu", "name": "Neufirma Bald", "tier": "gold", "is_active": True, "show_on_pdf": True, "contract_start": day(3)},
        {"id": "s-aus", "name": "Ausfirma Versteckt", "tier": "gold", "is_active": False, "show_on_pdf": True},
    ])


async def finished_tournament(flow) -> dict:
    """Ein abgeschlossenes Turnier mit einem gespielten Duell - die Rangliste vergibt Plätze erst mit dem ersten Ergebnis."""
    tournament, _users, _registrations = await flow.with_participants(4)
    staff = await flow.add_staff()
    flow.act_as(staff)
    drawn = await flow.post(f"/api/tournaments/{tournament['id']}/bracket/from-format?preview=false")
    assert drawn.status_code == 200, drawn.text
    await flow.start(tournament)
    match = next(m for m in await flow.matches(tournament) if len([s for s in m.get("slots") or [] if s.get("registration_id")]) == 2)
    sides = [slot["registration_id"] for slot in match["slots"] if slot.get("registration_id")]
    answer = await flow.post(f"/api/matches/{match['id']}/result", json={"results": [
        {"registration_id": sides[0], "rank": 1}, {"registration_id": sides[1], "rank": 2}]})
    assert answer.status_code == 200, answer.text
    await flow.db.tournaments.update_one({"id": tournament["id"]}, {"$set": {"status": "completed"}})
    return tournament


def pages(response) -> list[tuple[str, int]]:
    """Je Seite der Text und die Zahl der Bilder im unteren Sponsorenband."""
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    document = pymupdf.open(stream=response.content, filetype="pdf")
    try:
        out = []
        for page in document:
            height = page.rect.height
            band_images = [info for info in page.get_image_info() if info["bbox"][1] > height - BAND_TOP_PT]
            out.append((page.get_text(), len(band_images)))
        return out
    finally:
        document.close()


def assert_band(found: list[tuple[str, int]]):
    assert found
    for text, images in found:
        # Listen tragen „UNTERSTÜTZT VON“ gesperrt (Text kommt mit Leerzeichen heraus), die Urkunde ihr eigenes Band.
        assert any(band.replace(" ", "") in re.sub(r"\s", "", text) for band in BANDS)
        assert "Hauptsponsor Name" in text, "ohne Logo steht der Name im Band"
        assert images >= 1, "das Logo der Goldfirma ist als Bild im Band"
        for absent in ("Silberfirma Ohne", "Bronzefirma Vorgabe", "Altfirma Vorbei", "Neufirma Bald", "Ausfirma Versteckt"):
            assert absent not in text


@pytest.mark.asyncio
async def test_tournament_pdfs_and_certificates_carry_the_sponsor_band(flow):
    await seed_sponsors(flow)
    tournament = await finished_tournament(flow)
    base = f"/api/exports/tournaments/{tournament['id']}"
    for path in ("participants.pdf", "matches.pdf", "standings.pdf"):
        assert_band(pages(await flow.get(f"{base}/{path}")))
    # Die Check-in-Liste liegt am Einlass und braucht den Platz für Zeilen: kein Band (#3089).
    for text, images in pages(await flow.get(f"{base}/checkin.pdf")):
        assert not any(band.replace(" ", "") in re.sub(r"\s", "", text) for band in BANDS) and images == 0

    certificates = pages(await flow.get(f"{base}/certificates.pdf"))
    assert len(certificates) >= 1
    for text, _images in certificates:
        # Gesperrte Versalien kommen Buchstabe für Buchstabe heraus - verglichen wird ohne Leerraum.
        flat = re.sub(r"\s+", "", text).upper()
        assert "URKUNDE" in flat
        assert "MITUNTERSTÜTZUNGVON" in flat and "GOLDFIRMALOGO" in flat and "HAUPTSPONSORNAME" in flat
        for absent in ("Silberfirma Ohne", "Bronzefirma Vorgabe", "Altfirma Vorbei", "Neufirma Bald", "Ausfirma Versteckt"):
            assert re.sub(r"\s+", "", absent).upper() not in flat


@pytest.mark.asyncio
async def test_without_any_pdf_sponsor_the_band_stays_away(flow):
    await flow.db.sponsors.insert_many([
        {"id": "s-ohne", "name": "Silberfirma Ohne", "tier": "silver", "is_active": True, "show_on_pdf": False},
        {"id": "s-bronze", "name": "Bronzefirma Vorgabe", "tier": "bronze", "is_active": True},
    ])
    tournament = await finished_tournament(flow)
    base = f"/api/exports/tournaments/{tournament['id']}"
    for path in ("participants.pdf", "certificates.pdf"):
        for text, images in pages(await flow.get(f"{base}/{path}")):
            assert not any(band.replace(" ", "") in re.sub(r"\s", "", text) for band in BANDS) and images == 0
            assert "MITUNTERSTÜTZUNGVON" not in re.sub(r"\s+", "", text)


@pytest.mark.asyncio
async def test_contract_term_is_checked_on_the_vienna_day(flow, monkeypatch):
    from datetime import datetime, timezone

    from routes.export_routes import _pdf_sponsors
    from services import dolibarr_policy

    await flow.db.sponsors.insert_one({"id": "s-gold", "name": "Goldfirma Logo", "tier": "gold", "is_active": True, "show_on_pdf": True,
                                       "contract_end": "2026-12-31"})
    # 31.12., 23:30 UTC: in Wien schon der 01.01.2027 - der Vertrag ist aus, obwohl UTC noch Silvester hat.
    monkeypatch.setattr(dolibarr_policy, "now_utc", lambda: datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc))
    assert await _pdf_sponsors(flow.db) == []
    monkeypatch.setattr(dolibarr_policy, "now_utc", lambda: datetime(2026, 12, 31, 22, 30, tzinfo=timezone.utc))
    assert [row["id"] for row in await _pdf_sponsors(flow.db)] == ["s-gold"], "23:30 in Wien: noch der letzte Vertragstag"
