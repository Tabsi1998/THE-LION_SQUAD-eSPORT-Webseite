"""Ein Logo-Paar plus Maskottchen (#2073) über die echten Routen: hochladen, speichern - der Rest entsteht; eine eigene
Datei bleibt, leeren holt die automatische zurück; nur der Club-Admin darf, und SVG laden nur Admins hoch."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from routes import upload_routes  # noqa: E402
from services import brand_favicon, image_upload, image_variants, media_scan, svg_logo  # noqa: E402
from test_brand_logos_unit import CLUB_LOGO, CLUB_MASCOT  # noqa: E402

BROWSER = {"Sec-Fetch-Mode": "cors", "Sec-Fetch-Site": "same-origin"}


@pytest_asyncio.fixture
async def flow(tmp_path, monkeypatch):
    for module in (upload_routes, svg_logo, brand_favicon):
        monkeypatch.setattr(module, "PUBLIC_UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(brand_favicon, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(upload_routes, "schedule_variants", lambda path: None)
    monkeypatch.setattr(image_variants, "schedule_variants", lambda path: None)
    monkeypatch.setattr(media_scan, "auto_process", False)
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def upload(flow, data: bytes, name: str) -> str:
    response = await flow.post("/api/uploads/logo", headers=BROWSER, files={"file": (name, data, "image/svg+xml")})
    assert response.status_code == 200, response.text
    return response.json()["url"]


async def save(flow, **fields) -> dict:
    response = await flow.put("/api/settings/branding", headers=BROWSER, json=fields)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.asyncio
async def test_logo_pair_and_mascot_make_the_rest(flow):
    admin = await flow.add_user(role="club_admin", name="admin")
    flow.act_as(admin)
    dark, mascot = await upload(flow, CLUB_LOGO, "logo.svg"), await upload(flow, CLUB_MASCOT, "loewe.svg")
    saved = await save(flow, logo_dark_url=dark, mascot_url=mascot)
    assert saved["logo_url"] == dark and saved["favicon_dark_url"] == mascot
    assert saved["logo_light_url"].endswith(".svg") and saved["logo_light_url"] != dark
    assert saved["favicon_light_url"].endswith(".svg")
    assert saved["favicon_url"].endswith(".png") and saved["qr_logo_url"] == saved["favicon_url"]
    assert saved["share_banner_url"].endswith(".png")
    assert saved["brand_auto"]["logo_light_url"] == saved["logo_light_url"]
    public = (await flow.get("/api/settings/public")).json()
    assert set(public["brand_icons"]) == {"16", "32", "180", "192", "512"}
    assert public["logo_light_url"] == saved["logo_light_url"]
    rows = await flow.db.media_uploads.count_documents({"media_scope": "branding", "original_filename": "favicon-180.png"})
    assert rows == 1, "die erzeugten Dateien stehen in der Medienliste"
    manifest = (await flow.get("/api/manifest.webmanifest")).json()
    assert {"src": public["brand_icons"]["192"], "sizes": "192x192", "type": "image/png", "purpose": "any"} in manifest["icons"]

    # Eigene Datei hat Vorrang - auch wenn sich die Farbe ändert.
    own = await upload(flow, CLUB_MASCOT, "eigenes-favicon.svg")
    saved = await save(flow, favicon_url=own)
    assert saved["favicon_url"] == own
    saved = await save(flow, primary_color="#00FF00")
    assert saved["favicon_url"] == own and saved["qr_logo_url"] != own, "das QR-Logo bleibt automatisch"
    # Zurück auf automatisch: Feld leeren.
    saved = await save(flow, favicon_url="")
    assert saved["favicon_url"] == saved["brand_auto"]["favicon_url"] == saved["qr_logo_url"]

    # Neu erzeugen auf Knopfdruck.
    response = await flow.post("/api/settings/branding/logos/derive", headers=BROWSER)
    assert response.status_code == 200, response.text
    assert response.json()["favicon_url"] != saved["favicon_url"] and response.json()["brand_auto_notes"] == []


@pytest.mark.asyncio
async def test_only_the_club_admin_derives(flow):
    member = await flow.add_user(name="mitglied")
    flow.act_as(member)
    assert (await flow.post("/api/settings/branding/logos/derive", headers=BROWSER)).status_code == 403
    response = await flow.post("/api/uploads/image", headers=BROWSER,
                               files={"file": ("logo.svg", CLUB_LOGO, "image/svg+xml")})
    assert response.status_code == 400 and response.json()["detail"] == image_upload.SVG_REFUSED_MESSAGE
    assert (await flow.post("/api/uploads/logo", headers=BROWSER,
                            files={"file": ("logo.svg", CLUB_LOGO, "image/svg+xml")})).status_code == 403
