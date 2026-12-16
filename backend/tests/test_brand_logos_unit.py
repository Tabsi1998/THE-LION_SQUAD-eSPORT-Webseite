"""Ein Logo-Paar plus Maskottchen (#2073): Hell-Variante, Favicons, QR-Logo und Teilen-Banner entstehen von selbst,
eigene Dateien haben Vorrang, leeren heißt „zurück auf automatisch“, und das Logo-SVG ist streng bereinigt.

Die „Vereinsdateien“ hier sind synthetisch im Stil der echten (nur Pfade, Weiß ``#fff`` und Blau ``#27aae1``) - die echten
Dateien kommen nicht ins Repo."""
import io
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from PIL import Image  # noqa: E402

from services import brand_favicon, brand_logos, svg_logo, svg_safe  # noqa: E402

NS = 'xmlns="http://www.w3.org/2000/svg"'
STYLE = '<defs><style>.cls-1{fill:#fff;}.cls-2{fill:#27aae1;}</style></defs>'
CLUB_LOGO = (f'<svg {NS} viewBox="0 0 400 200">{STYLE}<path class="cls-1" d="M20 20 L180 20 L180 180 L20 180 Z"/>'
             '<path class="cls-2" d="M220 60 L380 60 L380 140 L220 140 Z"/></svg>').encode()
CLUB_MASCOT = (f'<svg {NS} viewBox="0 0 200 200"><path fill="#fff" d="M30 30 L170 30 L170 170 L30 170 Z"/>'
               '<path fill="#27aae1" d="M80 80 L120 80 L120 120 L80 120 Z"/></svg>').encode()
CLUB_WORDMARK = (f'<svg {NS} viewBox="0 0 600 120"><path fill="#FFFFFF" d="M10 10 L590 10 L590 60 L10 60 Z"/>'
                 '<path style="fill:#27aae1" d="M10 70 L590 70 L590 110 L10 110 Z"/></svg>').encode()

MALICIOUS = {
    "script": f'<svg {NS} viewBox="0 0 10 10"><script>alert(1)</script><rect width="5" height="5"/></svg>',
    "events": f'<svg {NS} viewBox="0 0 10 10" onload="alert(1)"><rect width="5" height="5"/></svg>',
    "external": (f'<svg {NS} xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 10 10">'
                 '<use xlink:href="https://example.org/a.svg#x"/><rect width="5" height="5"/></svg>'),
    "foreign": (f'<svg {NS} viewBox="0 0 10 10"><foreignObject width="5" height="5"><div>x</div></foreignObject>'
                '<rect width="5" height="5"/></svg>'),
    "raster": (f'<svg {NS} viewBox="0 0 10 10"><image href="data:image/png;base64,iVBORw0KGgo=" width="5" height="5"/>'
               '<rect width="5" height="5"/></svg>'),
}


@pytest.fixture
def uploads(tmp_path, monkeypatch):
    for module in (svg_logo, brand_favicon):
        monkeypatch.setattr(module, "PUBLIC_UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(brand_favicon, "UPLOAD_DIR", tmp_path)
    return tmp_path


def upload(data: bytes) -> str:
    stored = svg_logo.store(data, trim=False, directory=svg_logo.PUBLIC_UPLOAD_DIR)
    return f"/api/static/uploads/{stored['filename']}"


def file_of(uploads, url: str) -> pathlib.Path:
    return uploads / url.rsplit("/", 1)[-1]


@pytest.mark.parametrize("finding", sorted(MALICIOUS))
def test_malicious_logo_svgs_are_refused(finding):
    with pytest.raises(svg_safe.SvgRejected) as refused:
        svg_logo.sanitize(MALICIOUS[finding].encode())
    assert refused.value.code == "unsafe" and finding in refused.value.findings
    if finding == "raster":
        assert svg_safe.NOT_VECTOR in refused.value.message


@pytest.mark.parametrize("data", [CLUB_LOGO, CLUB_MASCOT, CLUB_WORDMARK], ids=["logo", "maskottchen", "quer"])
def test_the_club_svgs_are_accepted(data):
    clean = svg_logo.sanitize(data)
    assert {item["hex"] for item in svg_safe.colors(clean.data)} == {"#ffffff", "#27aae1"}


def test_the_light_variant_replaces_only_white():
    light = brand_logos.light_svg(CLUB_LOGO, "#111111")
    assert {item["hex"] for item in svg_safe.colors(light)} == {"#111111", "#27aae1"}
    wordmark = brand_logos.light_svg(CLUB_WORDMARK, "#111111")
    assert {item["hex"] for item in svg_safe.colors(wordmark)} == {"#111111", "#27aae1"}


def test_ink_falls_back_to_near_black():
    assert brand_logos.ink({}) == brand_logos.DEFAULT_INK
    assert brand_logos.ink({"logo_light_ink": "nicht"}) == brand_logos.DEFAULT_INK
    assert brand_logos.ink({"logo_light_ink": "#123"}) == "#112233"


def test_everything_follows_from_logo_and_mascot(uploads):
    dark, mascot = upload(CLUB_LOGO), upload(CLUB_MASCOT)
    result = brand_logos.derive({"logo_dark_url": dark, "mascot_url": mascot, "primary_color": "#FF0000"})
    updates = result["updates"]
    assert result["notes"] == []
    assert updates["logo_url"] == dark and updates["favicon_dark_url"] == mascot
    light = file_of(uploads, updates["logo_light_url"])
    assert light.suffix == ".svg" and light.with_suffix(".png").is_file()
    assert "#ffffff" not in {item["hex"] for item in svg_safe.colors(light.read_bytes())}
    assert updates["favicon_light_url"].endswith(".svg")
    assert updates["qr_logo_url"] == updates["favicon_url"]
    with Image.open(file_of(uploads, updates["favicon_url"])) as circle:
        assert circle.size == (512, 512) and circle.getpixel((256, 24))[:3] == (255, 0, 0)
    with Image.open(file_of(uploads, updates["share_banner_url"])) as banner:
        assert banner.size == (1200, 630) and banner.getpixel((600, 625))[:3] == (255, 0, 0)
    assert set(updates["brand_icons"]) == {"16", "32", "180", "192", "512"}
    for size, url in updates["brand_icons"].items():
        with Image.open(file_of(uploads, url)) as icon:
            assert icon.size == (int(size), int(size))
    assert updates["brand_auto"]["favicon_url"] == updates["favicon_url"] and updates["brand_auto_key"]
    assert {item["url"] for item in result["files"]} >= {updates["favicon_url"], updates["logo_light_url"]}


def test_the_wide_logo_makes_the_banner(uploads):
    dark, wide = upload(CLUB_LOGO), upload(CLUB_WORDMARK)
    updates = brand_logos.derive({"logo_dark_url": dark, "logo_wide_url": wide})["updates"]
    with Image.open(file_of(uploads, updates["share_banner_url"])) as banner:
        # Der Schriftzug ist breit - er füllt fast die ganze Breite.
        bbox = Image.eval(banner.convert("L"), lambda p: 255 if p > 60 else 0).getbbox()
        assert bbox[2] - bbox[0] > 900


def _applied(branding: dict, result: dict) -> dict:
    return {**branding, **result["updates"]}


def test_own_files_win_and_emptying_goes_back_to_automatic(uploads):
    dark, mascot = upload(CLUB_LOGO), upload(CLUB_MASCOT)
    branding = _applied({"logo_dark_url": dark, "mascot_url": mascot},
                        brand_logos.derive({"logo_dark_url": dark, "mascot_url": mascot}))
    assert brand_logos.is_auto(branding, "favicon_url")
    # Eigene Datei: bleibt, auch wenn sich die Quellen ändern.
    branding["favicon_url"] = "/api/static/uploads/eigenes.png"
    branding["primary_color"] = "#00FF00"
    assert not brand_logos.is_auto(branding, "favicon_url")
    result = brand_logos.derive(branding)
    assert "favicon_url" not in result["updates"]
    assert result["updates"]["qr_logo_url"] != branding["qr_logo_url"], "das QR-Logo ist automatisch und folgt der Farbe"
    branding = _applied(branding, result)
    # Zurück auf automatisch: leeren - der zuletzt erzeugte Wert kommt wieder, ohne neu zu zeichnen.
    branding["favicon_url"] = ""
    again = brand_logos.derive(branding)
    assert again["updates"]["favicon_url"] == branding["brand_auto"]["favicon_url"]
    assert all(item["original_filename"].startswith("favicon-") for item in again["files"]), "nur die Größen neu"
    assert brand_logos.is_auto(_applied(branding, again), "favicon_url")


def test_nothing_is_drawn_again_without_a_change(uploads):
    dark, mascot = upload(CLUB_LOGO), upload(CLUB_MASCOT)
    branding = {"logo_dark_url": dark, "mascot_url": mascot}
    branding = _applied(branding, brand_logos.derive(branding))
    result = brand_logos.derive(branding)
    assert result == {"updates": {}, "files": [], "notes": []}
    forced = brand_logos.derive(branding, force=True)
    assert forced["files"] and "brand_auto" in forced["updates"]


def test_raster_sources_say_what_needs_an_own_file(uploads):
    image = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    image.paste((255, 255, 255, 255), (50, 50, 150, 150))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    (uploads / "m.png").write_bytes(buffer.getvalue())
    url = "/api/static/uploads/m.png"
    result = brand_logos.derive({"logo_dark_url": url, "mascot_url": url})
    updates = result["updates"]
    assert updates["logo_url"] == url and updates["favicon_url"].endswith(".png") and updates["share_banner_url"]
    assert "logo_light_url" not in updates and "favicon_light_url" not in updates
    assert any(note.startswith("Logo für hellen Hintergrund") for note in result["notes"])
    assert any(note.startswith("Favicon hell") for note in result["notes"])


def test_without_sources_nothing_is_set():
    assert brand_logos.derive({})["updates"].keys() <= {"brand_auto", "brand_auto_key"}
