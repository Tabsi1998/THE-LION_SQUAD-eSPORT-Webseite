"""Schilder für das Büro (#3089, „Schilder und Aushänge“) durch die echten Routen.

Das Stationsschild trägt dieselben Angaben wie der Aufsteller für die Druckerei: Name, Gerät · Spiel, Hinweis und einen
QR zur Turnierseite. Das Anmelde-Schild ruft zum Anmelden auf. Alle Namen sind erfunden.
"""
import pathlib
import re
import sys

import pymupdf
import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import new_id  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def flat_pages(response) -> list[str]:
    assert response.status_code == 200, response.text
    document = pymupdf.open(stream=response.content, filetype="pdf")
    try:
        # Gesperrter Text kommt mit Leerzeichen zwischen den Buchstaben heraus - verglichen wird ohne Leerraum.
        return [re.sub(r"\s", "", page.get_text()) for page in document]
    finally:
        document.close()


@pytest.mark.asyncio
async def test_a_station_sign_names_device_and_game_and_links_the_tournament(flow):
    await flow.db.games.insert_many([
        {"id": "g-turnier", "name": "Probe Fussball"},
        {"id": "g-station", "name": "Probe Rennen"},
    ])
    tournament = await flow.create_tournament(game_id="g-turnier")
    await flow.db.stations.insert_many([
        {"id": new_id(), "tournament_id": tournament["id"], "name": "Station 1", "device_type": "Konsole"},
        {"id": new_id(), "tournament_id": tournament["id"], "name": "Station 2", "device_type": "PC",
         "game_id": "g-station", "notes": "Lenkrad bitte nicht verstellen"},
    ])
    flow.act_as(await flow.add_staff())
    base = f"/api/exports/tournaments/{tournament['id']}"

    for orientation in ("portrait", "landscape"):
        pages = flat_pages(await flow.get(f"{base}/stations.pdf?orientation={orientation}"))
        assert len(pages) == 2
        assert "KONSOLE·PROBEFUSSBALL" in pages[0], "ohne eigenes Spiel: das Spiel des Turniers"
        assert "PC·PROBERENNEN" in pages[1]
        assert "Lenkradbittenichtverstellen" in pages[1]
        assert all("ERGEBNISMELDEN" in page for page in pages)
        assert all(f"/tournaments/{tournament['slug']}" in page for page in pages)
        assert "Station1von2" in pages[0] and "Station2von2" in pages[1]
        assert not any("Erstelltam" in page for page in pages)


@pytest.mark.asyncio
async def test_the_registration_sign_calls_for_registering(flow):
    tournament = await flow.create_tournament(title="Probe Wintercup")
    flow.act_as(await flow.add_staff())

    pages = flat_pages(await flow.get(f"/api/exports/tournaments/{tournament['id']}/registration-qr.pdf"))

    assert len(pages) == 1
    assert "TURNIER-ANMELDUNG" in pages[0]
    assert "ProbeWintercup" in pages[0]
    assert "SCANNENUNDANMELDEN" in pages[0]
    assert f"/tournaments/{tournament['slug']}" in pages[0]
