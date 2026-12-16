"""Ein Stil für alle PDFs (#3089): Jedes PDF der Website läuft über ``services/pdf_style`` - kein Modul bringt eigene
Farben, Schriften oder einen eigenen Seitenrahmen mit.

Geprüft wird von zwei Seiten:

- **am fertigen PDF** (Katalog in ``pdf_catalog.py``): die Kennung des Stils im Feld „Creator“ und nur die Schriften
  des Stils;
- **im Quelltext**: außerhalb von ``pdf_style`` keine Farbwerte, keine Schriftnamen, kein eigenes ``Canvas`` oder
  ``SimpleDocTemplate`` - und kein PDF-Baustein, der im Katalog fehlt.

Rechnungen, Belege und Statuten baut Dolibarr; die Website reicht sie unverändert durch
(``test_billing_invoice_pdf_flow``, ``test_invoices_flow``). Darum stehen sie hier nicht.
"""

from __future__ import annotations

import ast
import inspect
import pathlib
import re
import sys

import pytest

BACKEND = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "tests"))

import pdf_catalog  # noqa: E402
from services import pdf_style  # noqa: E402

pymupdf = pytest.importorskip("pymupdf", reason="pymupdf liest die erzeugten PDFs")

# Stil 2: jedes PDF nimmt nur die Vereinsschriften Asap und Rajdhani, eingebettet - kein Helvetica, kein Courier.
CLUB_FONTS = {pdf_style.embedded_name(font) for font in pdf_style.PRINT_FONT_FILES}
BUILDERS = pdf_catalog.builders()


@pytest.fixture(scope="module")
def built() -> dict[str, bytes]:
    return {name: build() for name, build in BUILDERS.items()}


@pytest.mark.parametrize("name", sorted(BUILDERS))
def test_every_pdf_carries_the_style_mark(built, name):
    doc = pymupdf.open(stream=built[name], filetype="pdf")
    assert doc.metadata.get("creator") == pdf_style.STYLE_MARK, name


@pytest.mark.parametrize("name", sorted(BUILDERS))
def test_every_pdf_uses_only_the_fonts_of_the_style(built, name):
    doc = pymupdf.open(stream=built[name], filetype="pdf")
    used = {font[3].split("+", 1)[-1] for page in doc for font in page.get_fonts()}
    assert used and used <= CLUB_FONTS, (name, used - CLUB_FONTS)


def test_the_screen_fonts_are_the_club_fonts():
    """Kein Rückfall auf die eingebauten PDF-Schriften: Text, Fett, Kursiv und Festbreite sind Asap, Zahlen Rajdhani."""
    for font in (pdf_style.FONT, pdf_style.FONT_BOLD, pdf_style.FONT_ITALIC, pdf_style.FONT_MONO, pdf_style.FONT_NUM):
        assert font in pdf_style.PRINT_FONT_FILES, font


SIGNS = sorted(name for name in BUILDERS if name.startswith("schild-"))


def test_the_catalog_has_the_signs():
    assert {"schild-station-hoch", "schild-station-quer", "schild-qr"} <= set(SIGNS)


@pytest.mark.parametrize("name", SIGNS)
def test_a_sign_has_its_own_frame_without_list_header_and_footer(built, name):
    """Schilder (#3089, „Schilder und Aushänge“): kein Kopf/Fuß der Listen - keine Seitenzahl, keine Erstellt-Zeit,
    keine Domain im Kopf -, dafür Sponsorenband und Wortmarke in der Papier-Fassung."""
    doc = pymupdf.open(stream=built[name], filetype="pdf")
    page = doc[0]
    text = page.get_text()
    flat = re.sub(r"\s", "", text)  # gesperrter Text kommt mit Leerzeichen zwischen den Buchstaben heraus
    assert "Erstellt am" not in text and "Seite " not in text, name
    assert "lionsquad.at" not in text.split("\n")[0].lower(), name
    assert "UNTERSTÜTZTVON" in flat, name
    assert page.get_images(), f"{name}: die Wortmarke fehlt"
    # Die Kante oben ist 4 mm hoch (bei den Listen 3 pt).
    bars = [
        d["rect"] for d in page.get_drawings()
        if d["rect"].y0 < 1 and d["rect"].width >= page.rect.width - 1 and d["rect"].height < 50
    ]
    assert bars and max(bar.height for bar in bars) == pytest.approx(4 * 72 / 25.4, abs=0.2), name


def test_a_station_sign_counts_the_stack():
    import pdf_service

    data = pdf_service.pdf_station_signs(
        pdf_catalog.TOURNAMENT, [{"name": "Station 1"}, {"name": "Station 2"}]
    )
    doc = pymupdf.open(stream=data, filetype="pdf")
    texts = [page.get_text() for page in doc]
    assert "Station 1 von 2" in texts[0] and "Station 2 von 2" in texts[1]
    # Ohne Sponsoren steht unten die Vereinszeile, ohne QR-Adresse kein QR-Aufruf.
    club = re.sub(r"\s", "", f"{pdf_style.CLUB_LINE} · LIONSQUAD.AT")
    assert all(club in re.sub(r"\s", "", text) for text in texts)
    assert not any("ERGEBNISMELDEN" in re.sub(r"\s", "", text) for text in texts)


def test_the_paper_wordmark_turns_white_into_ink():
    """Die Vorlage ist weiß auf transparent - auf Papier wäre sie unsichtbar."""
    from PIL import Image

    reader = pdf_style.paper_wordmark()
    assert reader is not None
    image = reader._image.convert("RGBA")
    opaque = [px for px in image.get_flattened_data() if px[3] > 200]
    white = [px for px in opaque if min(px[:3]) > 200]
    assert opaque and not white
    ink = tuple(int(pdf_style.INK_HEX[i : i + 2], 16) for i in (1, 3, 5))
    assert sum(1 for px in opaque if px[:3] == ink) > len(opaque) / 4
    assert isinstance(image, Image.Image)
    assert image.height <= 360, "nur so groß, wie 14 mm im Druck brauchen"


def test_the_checkin_list_has_a_note_column_and_no_sponsor_band(built):
    doc = pymupdf.open(stream=built["turnier-checkin"], filetype="pdf")
    text = doc[0].get_text()
    # Spaltenköpfe gesperrt in Versalien (wie die übrigen Listen) - ohne Leerraum verglichen.
    flat = re.sub(r"\s", "", text)
    assert "NOTIZ" in flat and "UNTERSCHRIFT" in flat
    assert "PRÄSENTIERT VON UNSEREN PARTNERN" not in text
    for sponsor in pdf_catalog.SPONSORS:
        assert sponsor["name"] not in text


def _pdf_builders() -> set[str]:
    """Alle öffentlichen Funktionen, die ein PDF bauen: ``pdf_service.pdf_*`` und die Layouts des Druck-Baukastens."""
    import pdf_service
    from services import print_layouts

    names = {
        f"pdf_service.{name}"
        for name, item in inspect.getmembers(pdf_service, inspect.isfunction)
        if name.startswith("pdf_")
        and item.__module__ == "pdf_service"
        and name not in pdf_catalog.COVERED_ELSEWHERE
    }
    names |= {
        f"print_layouts.{name}"
        for name, item in inspect.getmembers(print_layouts, inspect.isfunction)
        if not name.startswith("_")
        and item.__module__ == print_layouts.__name__
        and "bytes" in str(inspect.signature(item).return_annotation)
    }
    return names


def test_the_catalog_knows_every_pdf_builder():
    """Ein neues PDF ohne Eintrag im Katalog fiele aus der Prüfung - darum fällt der Test."""
    source = pathlib.Path(pdf_catalog.__file__).read_text(encoding="utf-8")
    called = set(re.findall(r"\bp\.(pdf_\w+)\(", source)) | {
        f"print_layouts.{name}" for name in re.findall(r"\bpl\.(\w+)\(", source)
    }
    called = {name if "." in name else f"pdf_service.{name}" for name in called}
    missing = _pdf_builders() - called
    assert not missing, f"Im Katalog (tests/pdf_catalog.py) fehlt: {sorted(missing)}"


# ---------------------------------------------------------------- Quelltext

FORBIDDEN = {
    "eigene Farbe": re.compile(
        r"HexColor\(|[\"']#[0-9A-Fa-f]{6}[\"']|CMYKColor\(\s*0?\.\d"
    ),
    "eigene Schrift": re.compile(
        r"[\"'](Helvetica|Courier|Times|TLSPrint-)[\w-]*[\"']"
    ),
    "eigenes Dokument": re.compile(r"\b(SimpleDocTemplate|BaseDocTemplate|Canvas)\("),
    # Ohne Schrift im Tabellenstil setzt reportlab in jeder Zelle Helvetica.
    "eigener Tabellenstil": re.compile(r"\bTableStyle\("),
}


def _pdf_modules() -> list[pathlib.Path]:
    """Jedes Modul außerhalb der Tests, das reportlab nutzt - außer dem Stil selbst."""
    out = []
    for path in sorted(BACKEND.rglob("*.py")):
        if (
            "tests" in path.parts
            or path.name == "pdf_style.py"
            or ".venv" in path.parts
        ):
            continue
        text = path.read_text(encoding="utf-8")
        if "reportlab" in text:
            out.append(path)
    return out


def _code_lines(path: pathlib.Path) -> list[tuple[int, str]]:
    """Zeilen ohne Kommentare und Docstrings - ein Wert in einer Erklärung ist kein Stil."""
    text = path.read_text(encoding="utf-8")
    docstrings = set()
    for node in ast.walk(ast.parse(text)):
        if (
            isinstance(
                node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            )
            and node.body
        ):
            first = node.body[0]
            if (
                isinstance(first, ast.Expr)
                and isinstance(getattr(first, "value", None), ast.Constant)
                and isinstance(first.value.value, str)
            ):
                docstrings.update(range(first.lineno, first.end_lineno + 1))
    return [
        (number, line)
        for number, line in enumerate(text.splitlines(), 1)
        if number not in docstrings and not line.lstrip().startswith("#")
    ]


def test_the_pdf_modules_are_found():
    names = {path.name for path in _pdf_modules()}
    assert {"pdf_service.py", "print_kit.py"} <= names


@pytest.mark.parametrize("path", _pdf_modules(), ids=lambda path: path.name)
def test_no_module_brings_its_own_style(path):
    found = [
        f"{path.name}:{number} {kind}: {line.strip()}"
        for number, line in _code_lines(path)
        for kind, pattern in FORBIDDEN.items()
        if pattern.search(line)
    ]
    assert not found, (
        "Farben, Schriften und Dokumente kommen aus services/pdf_style.py:\n"
        + "\n".join(found)
    )


def test_the_guard_would_catch_an_own_style():
    """Gegenprobe: die Muster schlagen bei typischen Altstilen an."""
    samples = [
        'c.setFillColor(colors.HexColor("#CBD5E1"))',
        'canvas.setFont("Helvetica-Bold", 9)',
        "doc = SimpleDocTemplate(buf, pagesize=A4)",
        "c = pdf_canvas.Canvas(buf)",
        "BLUE = CMYKColor(0.73, 0.13, 0, 0)",
        "table.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP')]))",
    ]
    for sample in samples:
        assert any(pattern.search(sample) for pattern in FORBIDDEN.values()), sample
    assert not any(
        pattern.search('data = [["#", "Spieler"]]') for pattern in FORBIDDEN.values()
    )


# ---------------------------------------------------------------- Kopf, Fuß, Tabellen, Band (Stil 2, #3089 Teil 2b)

# PDFs mit Kopf und Fuß -> Dokumentart rechts im Kopf. Der Text ist gesperrt gesetzt, darum ohne Leerzeichen verglichen.
FRAMED = {
    "turnier-teilnehmer": "TEILNEHMERLISTE",
    "turnier-checkin": "CHECK-IN-LISTE",
    "turnier-matchplan": "SPIELPLAN",
    "turnier-tabelle": "TABELLE",
    "liga-gesamtwertung": "GESAMTWERTUNG",
    "fastlap-rangliste": "RANGLISTE",
    "liga-regelwerk": "REGELWERK",
    "sponsor-bericht": "BERICHT",
    "sponsor-bericht-auskunft": "BERICHT",
    "mediadaten": "MEDIADATEN",
    "mediadaten-wenig": "MEDIADATEN",
}
# Regelwerk, Bericht und Mediadaten: kein fremder Sponsor im Dokument; Check-in-Liste: der Platz gehört den Zeilen
# (#3151).
WITHOUT_BAND = {"liga-regelwerk", "sponsor-bericht", "sponsor-bericht-auskunft", "mediadaten", "mediadaten-wenig",
                "turnier-checkin"}


def _pages(data: bytes) -> list[str]:
    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        return [re.sub(r"\s", "", page.get_text()) for page in doc]
    finally:
        doc.close()


@pytest.mark.parametrize("name", sorted(FRAMED))
def test_every_framed_page_names_its_kind_and_counts_its_pages(built, name):
    pages = _pages(built[name])
    for number, text in enumerate(pages, 1):
        assert FRAMED[name] in text, (name, number)
        assert f"Seite{number}von{len(pages)}" in text, (name, number)
        # Sponsorbericht und Mediadaten tragen links die Vereinszeile aus den Vereinsdaten (Anschrift, ZVR) statt der kurzen.
        if not name.startswith(("sponsor-bericht", "mediadaten")):
            assert "THELIONSQUAD-eSPORTS" in text, (name, number)


@pytest.mark.parametrize("name", sorted(FRAMED))
def test_the_band_is_where_it_belongs(built, name):
    text = "".join(_pages(built[name]))
    assert ("UNTERSTÜTZTVON" in text) is (name not in WITHOUT_BAND), name
    assert "PRÄSENTIERTVON" not in text, "das alte Textband"


def test_the_paper_logo_shows_the_lion():
    """Die Papier-Fassung hat kein Weiß mehr - im Original ist der Löwe weiß und verschwindet auf Papier."""
    from PIL import Image

    for path in (pdf_style.PAPER_WORDMARK, pdf_style.PAPER_MASCOT):
        with Image.open(path) as source:
            image = source.convert("RGBA")
        white = sum(1 for r, g, b, a in image.getdata() if a > 128 and min(r, g, b) > 200)
        ink = sum(1 for r, g, b, a in image.getdata() if a > 128 and max(r, g, b) < 60)
        assert white == 0 and ink > 1000, path.name


def test_the_head_takes_the_paper_logo_first():
    import pdf_service

    branding = {"logo_url": "/assets/brand/tls-wordmark.png", "logo_light_url": "/assets/brand/tls-favicon-light.png"}
    assert pdf_service._light_brand_path(branding) == pdf_style.PAPER_WORDMARK


def test_tables_have_no_vertical_lines_and_rows_of_seven_and_a_half_mm():
    table = pdf_style.list_table(
        ["Platz", "Name", "Pkt"],
        [["1", "A", "9"], ["2", "B", "8"], ["3", "C", "7"], ["4", "D", "6"]],
        [40, 200, 40],
        numbers=[2], rank=0, name=1, zones=["promotion", None, None, "relegation"],
    )
    commands = [command[0] for command in table._linecmds]
    assert not {"GRID", "INNERGRID", "BOX", "OUTLINE", "LINEBEFORE", "LINEAFTER"} & set(commands), commands
    assert set(table._rowHeights) == {pdf_style.ROW_H}
    # Platz 1-3 mit Punkt und fettem Namen, Platz 4 ohne.
    assert all(isinstance(row[0], pdf_style.RankCell) for row in table._cellvalues[1:])
    fonts = [table._cellStyles[row][1].fontname for row in range(1, 5)]
    assert fonts == [pdf_style.FONT_BOLD] * 3 + [pdf_style.FONT]
    # Zone: farbige Linie unter der letzten Zeile der Zone, keine eingefärbte Zeile.
    zone_lines = [cmd for cmd in table._linecmds if cmd[0] == "LINEBELOW" and cmd[4] in pdf_style.ZONE_COLORS.values()]
    assert [(cmd[1][1], cmd[3]) for cmd in zone_lines] == [(1, 1.2), (4, 1.2)]


def test_a_long_name_shrinks_before_it_is_cut():
    text, size = pdf_style.fit_cell("Ein ziemlich langer Name", 100)
    assert text == "Ein ziemlich langer Name" and pdf_style.CELL_MIN_SIZE <= size < pdf_style.CELL_SIZE
    text, size = pdf_style.fit_cell("Ein wirklich sehr, sehr langer Name, der nie passt", 100)
    assert text.endswith("…") and size == pdf_style.CELL_MIN_SIZE
