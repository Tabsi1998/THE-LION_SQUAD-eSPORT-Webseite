"""Bilder der Getränke an der Strichliste (#2634): die Prüfung einer Bilddatei, bevor die Website sie ablegt.

Der Inhalt kommt von einem fremden Server (Dolibarr) oder aus einem Upload - er ist unvertrauenswürdig: geprüft wird der
Inhalt, nie die Endung. Nur PNG und WebP, höchstens 1 MB, mindestens 256 und höchstens 2048 Pixel, kein SVG, kein bewegtes
Bild. Dazu der Lesedeckel im Dolibarr-Client: mehr als erlaubt wird gar nicht erst gelesen.
"""
import io
import pathlib
import sys

import httpx
import pytest
from PIL import Image, ImageDraw

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from services import dolibarr_client, event_tally_images  # noqa: E402
from services.secret_store import encrypt_secret  # noqa: E402


def picture(fmt="PNG", size=(512, 512), *, alpha=True, color=(220, 160, 40, 255)) -> bytes:
    """Ein Getränk als Bild: ein Kreis auf durchsichtigem Grund (synthetisch)."""
    image = Image.new("RGBA" if alpha else "RGB", size, (0, 0, 0, 0) if alpha else (30, 30, 30))
    ImageDraw.Draw(image).ellipse((size[0] // 4, size[1] // 4, size[0] * 3 // 4, size[1] * 3 // 4), fill=color)
    out = io.BytesIO()
    image.save(out, format=fmt)
    return out.getvalue()


def refused(data: bytes) -> str:
    with pytest.raises(event_tally_images.ImageRefused) as caught:
        event_tally_images.check(data)
    return caught.value.code


def test_unit_png_and_webp_with_transparency_pass():
    for fmt, ext in (("PNG", ".png"), ("WEBP", ".webp")):
        checked = event_tally_images.check(picture(fmt))
        assert checked["ext"] == ext and checked["width"] == 512 and checked["height"] == 512
        assert checked["note"] is None, "mit durchsichtigem Grund kein Hinweis"
        with Image.open(io.BytesIO(checked["data"])) as stored:
            assert stored.format == fmt and "A" in stored.getbands(), "neu gespeichert, Transparenz bleibt"


def test_unit_an_opaque_picture_passes_with_a_note():
    checked = event_tally_images.check(picture(alpha=False))
    assert checked["note"] == "opaque" and event_tally_images.NOTE_TEXTS["opaque"]


def test_unit_the_content_decides_never_the_name():
    svg = b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    assert refused(svg) == "svg", "ein als .png getarntes SVG"
    assert refused(b"\xef\xbb\xbf  <svg viewBox='0 0 1 1'/>") == "svg"
    assert refused(b"Das ist kein Bild, nur Text mit der Endung .png") == "broken"
    assert refused(b"\x89PNG\r\n\x1a\n" + b"kaputt" * 20) == "broken", "PNG-Anfang, aber keine lesbare Datei"
    assert refused(picture("JPEG", alpha=False)) == "format"
    assert refused(picture("GIF")) == "format"
    assert refused(b"") == "broken"


def test_unit_size_and_pixels_are_limited_before_decoding():
    assert refused(b"\x89PNG\r\n\x1a\n" + b"\0" * event_tally_images.MAX_BYTES) == "too_large"
    assert refused(picture(size=(200, 200))) == "pixels_small"
    assert refused(picture(size=(2049, 300))) == "pixels_large"
    assert event_tally_images.check(picture(size=(256, 128)))["width"] == 256, "nicht quadratisch geht, mit 256 an der langen Seite"


def test_unit_moving_pictures_are_refused():
    frames = [Image.new("RGBA", (300, 300), (index * 60, 0, 0, 255)) for index in range(3)]
    out = io.BytesIO()
    frames[0].save(out, format="PNG", save_all=True, append_images=frames[1:])
    assert refused(out.getvalue()) == "animated"


def test_unit_every_issue_has_a_sentence():
    for code in event_tally_images.ISSUE_CODES:
        assert event_tally_images.issue_text(code), code


# --------------------------------------------------------------------------- Lesedeckel im Dolibarr-Client
class Chunks(httpx.AsyncByteStream):
    """Eine Antwort, die wie übers Netz Stück für Stück kommt (nicht schon im Speicher)."""

    def __init__(self, *parts: bytes):
        self.parts = parts
        self.sent = 0

    async def __aiter__(self):
        for part in self.parts:
            self.sent += 1
            yield part


def _client(monkeypatch, handler):
    monkeypatch.setattr(dolibarr_client, "_transport", httpx.MockTransport(handler))
    monkeypatch.setattr(dolibarr_client, "RETRY_PAUSES", (0, 0))
    return dolibarr_client.DolibarrClient({"mode": "live", "base_url": "https://erp.verein.test", "api_key": encrypt_secret("geheim")})


@pytest.mark.asyncio
async def test_unit_the_client_never_reads_more_than_allowed(monkeypatch):
    calls = []
    stream = Chunks(*([b"A" * 400] * 50))

    def big(request):
        calls.append(request)
        return httpx.Response(200, stream=stream, headers={"Content-Type": "application/json"})

    client = _client(monkeypatch, big)
    with pytest.raises(dolibarr_client.DolibarrError) as caught:
        await client._request("GET", "/documents/download", params={"modulepart": "product"}, max_bytes=1000)
    assert caught.value.kind == "too_large" and len(calls) == 1, "zu groß wird nicht wiederholt"
    assert stream.sent == 3, "nach dem Stück über der Grenze ist Schluss - der Rest wird nie gelesen"
    assert calls[0].headers.get("Accept-Encoding") == "identity", "ohne Kompression: gelesen wird, was ankommt"
    assert "geheim" not in str(caught.value)
    # Innerhalb der Grenze kommt die Antwort wie sonst.
    small = _client(monkeypatch, lambda request: httpx.Response(200, json={"content": "QUJD"}))
    assert await small._request("GET", "/documents/download", params={}, max_bytes=1000) == {"content": "QUJD"}


@pytest.mark.asyncio
async def test_unit_a_declared_length_or_a_packed_answer_is_refused_early(monkeypatch):
    unread = Chunks(b"{}")
    declared = _client(monkeypatch, lambda request: httpx.Response(200, stream=unread, headers={"Content-Length": "999999"}))
    with pytest.raises(dolibarr_client.DolibarrError) as caught:
        await declared._request("GET", "/documents/download", params={}, max_bytes=1000)
    assert caught.value.kind == "too_large" and unread.sent == 0, "angekündigt zu groß: kein Byte gelesen"
    packed = _client(monkeypatch, lambda request: httpx.Response(200, stream=Chunks(b"{}"), headers={"Content-Encoding": "gzip"}))
    with pytest.raises(dolibarr_client.DolibarrError) as caught:
        await packed._request("GET", "/documents/download", params={}, max_bytes=1000)
    assert caught.value.kind == "invalid_response"
    # Fehler bleiben Fehler: 404 heißt weiter „nicht gefunden“.
    missing = _client(monkeypatch, lambda request: httpx.Response(404, json={"error": {"code": 404}}))
    with pytest.raises(dolibarr_client.DolibarrError) as caught:
        await missing._request("GET", "/documents/download", params={}, max_bytes=1000)
    assert caught.value.kind == "not_found"


@pytest.mark.asyncio
async def test_unit_a_packed_error_answer_stays_its_error(monkeypatch):
    """Review #2634: Gepackt heißt nur bei 200 „unbrauchbar“ - ein 404 bleibt „nicht gefunden“, ein 503 wird wiederholt."""
    calls = []

    def answer(status):
        def handler(request):
            calls.append(request)
            return httpx.Response(status, stream=Chunks(b"\x1f\x8b gepackt"), headers={"Content-Encoding": "gzip"})
        return handler

    missing = _client(monkeypatch, answer(404))
    with pytest.raises(dolibarr_client.DolibarrError) as caught:
        await missing._request("GET", "/documents/download", params={}, max_bytes=1000)
    assert caught.value.kind == "not_found" and len(calls) == 1
    calls.clear()
    busy = _client(monkeypatch, answer(503))
    with pytest.raises(dolibarr_client.DolibarrError) as caught:
        await busy._request("GET", "/documents/download", params={}, max_bytes=1000)
    assert caught.value.kind == "unavailable" and caught.value.status == 503 and len(calls) == 3, "wie jede 503: wiederholt"
