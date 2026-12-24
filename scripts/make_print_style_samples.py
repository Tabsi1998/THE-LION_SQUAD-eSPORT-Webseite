"""Muster „Druck-Stil“ (#2781): Event-Flyer, Plakat und Aufsteller in der Ordnung der Schilder (#3089).

Zeichnet mit den echten Layouts der Website (``services/print_layouts``): CMYK, 3 mm Beschnitt, TrimBox/BleedBox,
eingebettete Schriften, QR als Vektor - mit erfundenen Daten. Alle Maße stehen in ``docs/entwicklung/druck-stil.md``.

    python scripts/make_print_style_samples.py              # PDFs + PNGs nach docs/assets/druck-stil/
    python scripts/make_print_style_samples.py --out /tmp/x

Braucht die Backend-Abhängigkeiten (reportlab, Pillow, pypdfium2, opencv für die QR-Prüfung).
"""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from services import print_kit as kit  # noqa: E402
from services import print_layouts, print_render  # noqa: E402

# ---------- Testdaten (keine echten Personen, keine fremden Marken) ----------


def sample_photo(width: int = 3000, height: int = 2000) -> Image.Image:
    """Ein erfundenes „Foto“: Bergsilhouetten mit Licht, damit Ausschnitt und Verlauf sichtbar werden."""
    image = Image.new("RGB", (width, height), (16, 26, 38))
    draw = ImageDraw.Draw(image)
    for row in range(height):
        t = row / height
        draw.line(
            [(0, row), (width, row)],
            fill=(int(20 + 30 * t), int(40 + 50 * t), int(70 + 60 * t)),
        )
    draw.ellipse(
        (width * 0.66, height * 0.06, width * 0.90, height * 0.42), fill=(120, 205, 240)
    )
    for layer, (shade, base) in enumerate(((40, 0.55), (28, 0.68), (18, 0.80))):
        points = [(0, height)]
        for i in range(13):
            x = width * i / 12
            peak = (
                base
                - (0.18 if (i + layer) % 3 == 0 else 0.07)
                + 0.03 * ((i * 7 + layer) % 4)
            )
            points.append((x, height * peak))
        points.append((width, height))
        draw.polygon(points, fill=(shade, shade + 18, shade + 34))
    return image.filter(ImageFilter.GaussianBlur(3))


def sample_logo(text: str, color: tuple[int, int, int]) -> Path:
    """Ein erfundenes Sponsorenlogo (Kreis + Name) als PNG mit Transparenz."""
    from PIL import ImageFont

    image = Image.new("RGBA", (900, 300), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((20, 40, 240, 260), fill=color + (255,))
    font = ImageFont.truetype(str(kit.ASSETS / "Asap-Bold.ttf"), 120)
    draw.text((280, 70), text, font=font, fill=(40, 44, 52, 255))
    path = Path(_TMP) / f"logo-{text.lower().replace(' ', '-')}.png"
    image.save(path)
    return path


_TMP = Path("/tmp")


def sample_data(**overrides) -> dict:
    url = "https://lionsquad.at/events/winter-cup-2027"
    base = {
        "title": "Winter Cup 2027",
        "label": "Turnier",
        "kicker": "Rennspiel",
        "date_line": "Sa 30.01.2027",
        "time_line": "ab 13:30",
        "place_line": "Vereinsheim, Musterstadt",
        "message": "Ein Nachmittag voller Rennen – anmelden, mitfahren, gewinnen.",
        "program": [
            ("13:00", "Check-in"),
            ("13:30", "Gruppenphase"),
            ("16:00", "Finale"),
            ("17:00", "Siegerehrung"),
        ],
        "url": url,
        "url_label": url.replace("https://", ""),
        "socials": ["Instagram", "Discord", "Twitch"],
        "sponsors": [
            {"name": "Beispiel Bau", "path": sample_logo("Beispiel", (35, 170, 225))},
            {"name": "Muster Café", "path": sample_logo("Muster", (230, 120, 40))},
            {"name": "Partner Drei", "path": None},
        ],
        "photo": sample_photo(),
        "facts": [
            ("Sa 30.01.", "Datum"),
            ("13:30", "Start"),
            ("Musterstadt", "Ort"),
            ("32", "Plätze"),
        ],
    }
    base.update(overrides)
    return base


# ---------- Ausgabe ----------


def png(pdf: bytes, page: int, width: int, *, bleed: bool = False) -> Image.Image:
    """Endformat (wie die Admin-Vorschau) oder mit Beschnitt und eingezeichneter Schnitt- und Sicherheitslinie."""
    if not bleed:
        return Image.open(io.BytesIO(print_render.preview_png(pdf, page, width)))
    doc = pdfium.PdfDocument(pdf)
    pg = doc[page - 1]
    pw, ph = pg.get_size()
    scale = width / pw
    image = pg.render(scale=scale).to_pil().convert("RGB")
    draw = ImageDraw.Draw(image)
    b = kit.BLEED_MM * 72 / 25.4 * scale
    trim_w_mm = (pw * 25.4 / 72) - 2 * kit.BLEED_MM
    safe = (
        (5.0 if min(trim_w_mm, ph * 25.4 / 72 - 6) < 150 else 10.0) * 72 / 25.4 * scale
    )
    for inset, color in ((b, (230, 60, 60)), (b + safe, (35, 170, 225))):
        box = [inset, inset, image.width - inset, image.height - inset]
        for i in range(int(box[0]), int(box[2]), 14):
            draw.line([(i, box[1]), (min(i + 7, box[2]), box[1])], fill=color, width=2)
            draw.line([(i, box[3]), (min(i + 7, box[2]), box[3])], fill=color, width=2)
        for j in range(int(box[1]), int(box[3]), 14):
            draw.line([(box[0], j), (box[0], min(j + 7, box[3]))], fill=color, width=2)
            draw.line([(box[2], j), (box[2], min(j + 7, box[3]))], fill=color, width=2)
    return image


def side_by_side(
    images: list[Image.Image], height: int = 1100, gap: int = 24
) -> Image.Image:
    scaled = [
        im.resize(
            (int(im.width * height / im.height), height), Image.Resampling.LANCZOS
        )
        for im in images
    ]
    out = Image.new(
        "RGB",
        (sum(im.width for im in scaled) + gap * (len(scaled) - 1), height),
        (255, 255, 255),
    )
    x = 0
    for im in scaled:
        out.paste(im, (x, 0))
        x += im.width + gap
    return out


def save(image: Image.Image, path: Path) -> None:
    """Als PNG mit 256 Farben (Vorschau fürs Repo, klein genug für die Doku)."""
    image.convert("RGB").quantize(
        256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE
    ).save(path, optimize=True)


def main() -> None:
    global _TMP
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(ROOT / "docs" / "assets" / "druck-stil"))
    parser.add_argument("--pdf", action="store_true", help="auch die PDFs ablegen")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    _TMP = out
    data = sample_data()
    logos = [s["path"] for s in data["sponsors"] if s["path"]]

    results = {}
    results["flyer-a6"] = print_layouts.event_flyer(data, "a6")
    results["flyer-a5"] = print_layouts.event_flyer(data, "a5")
    results["plakat-a3"] = print_layouts.poster(data, "a3")
    results["plakat-a2"] = print_layouts.poster(data, "a2")
    long_title = "Großes Vereinsturnier der Bezirksmeisterschaft im Winter 2027"
    results["grenzfall-flyer"] = print_layouts.event_flyer(
        sample_data(title=long_title, photo=None, sponsors=[], program=[]), "a6"
    )
    results["grenzfall-plakat"] = print_layouts.poster(
        sample_data(title=long_title, photo=None, sponsors=[]), "a3"
    )
    stations = [
        {
            "name": "Station 1",
            "device_type": "Switch",
            "game": "Rennspiel",
            "notes": "Controller nach dem Rennen bitte zurücklegen.",
        }
    ]
    results["aufsteller-a4-quer"] = print_layouts.station_stands(
        dict(data, sponsor=data["sponsors"][0]),
        [dict(stations[0], sponsor=data["sponsors"][0])],
    )

    for name, (pdf, warnings) in results.items():
        if args.pdf:
            (out / f"{name}.pdf").write_bytes(pdf)
        codes = print_render.decode_qr(pdf)
        print(
            f"{name}: {print_render.page_count(pdf)} Seite(n), QR gelesen: {codes or '–'}, Warnungen: {warnings or '–'}"
        )

    # „vorher-flyer-plakat.png“ zeigt den alten Aufbau und bleibt als Vergleich liegen.
    save(
        side_by_side(
            [png(results["flyer-a6"][0], 1, 900), png(results["flyer-a6"][0], 2, 900)]
        ),
        out / "entwurf-flyer-a6.png",
    )
    save(png(results["plakat-a3"][0], 1, 1100), out / "entwurf-plakat-a3.png")
    save(
        side_by_side(
            [
                png(results["flyer-a6"][0], 1, 900),
                png(results["flyer-a6"][0], 2, 900),
                png(results["plakat-a3"][0], 1, 1100),
                png(results["aufsteller-a4-quer"][0], 1, 1400),
            ],
            height=900,
        ),
        out / "entwurf-familie.png",
    )
    save(
        side_by_side(
            [
                png(results["flyer-a6"][0], 1, 900, bleed=True),
                png(results["plakat-a3"][0], 1, 1100, bleed=True),
            ]
        ),
        out / "entwurf-beschnitt.png",
    )
    save(
        side_by_side(
            [
                png(results["grenzfall-flyer"][0], 1, 900),
                png(results["grenzfall-flyer"][0], 2, 900),
                png(results["grenzfall-plakat"][0], 1, 1100),
            ]
        ),
        out / "entwurf-grenzfaelle.png",
    )
    for logo in logos:
        Path(logo).unlink(missing_ok=True)


if __name__ == "__main__":
    main()
