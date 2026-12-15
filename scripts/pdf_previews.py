"""PNG-Vorschau aller PDFs der Website (#3089) - für Vorher/Nachher im PR und als Vorlage für das Design.

    python scripts/pdf_previews.py <zielordner> [--pages 2] [--width 900]

Die PDFs kommen aus ``backend/tests/pdf_catalog.py`` (erfundene Probedaten, keine Datenbank). Je PDF entstehen
``<name>-<seite>.png``; die Druck-PDFs zeigen das Blatt samt 3 mm Beschnitt.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "backend" / "tests")]
os.environ.setdefault("APP_ENV", "test")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("target", type=Path)
    parser.add_argument(
        "--pages", type=int, default=2, help="höchstens so viele Seiten je PDF"
    )
    parser.add_argument(
        "--width", type=int, default=900, help="Breite der PNGs in Bildpunkten"
    )
    parser.add_argument(
        "--only", nargs="*", default=None, help="nur diese Namen aus dem Katalog"
    )
    args = parser.parse_args()

    import pypdfium2 as pdfium
    from pdf_catalog import builders

    args.target.mkdir(parents=True, exist_ok=True)
    for name, build in builders().items():
        if args.only and name not in args.only:
            continue
        data = build()
        (args.target / f"{name}.pdf").write_bytes(data)
        doc = pdfium.PdfDocument(data)
        try:
            for index in range(min(len(doc), args.pages)):
                page = doc[index]
                image = (
                    page.render(scale=args.width / page.get_width())
                    .to_pil()
                    .convert("RGB")
                )
                image.save(args.target / f"{name}-{index + 1}.png", optimize=True)
                page.close()
            print(f"{name}: {len(doc)} Seite(n)")
        finally:
            doc.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
