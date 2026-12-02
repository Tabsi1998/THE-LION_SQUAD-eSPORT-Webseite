"""Erfolge neu, Stufe 5 (#2743): kodiert die Screenshots von render-achievement-art.mjs als WebP - mit Pillow (wie das
Backend, das sie liest). Medaillen, Wappen und Szenen verlustbehaftet mit voller Alpha-Qualität (quality=92,
alpha_quality=100), die Motive verlustfrei. Aufgerufen vom Skript mit einer JSON-Liste [{src, dst, quality}]."""
import json
import sys

from PIL import Image


def main(list_path: str) -> None:
    with open(list_path, encoding="utf-8") as handle:
        jobs = json.load(handle)
    for job in jobs:
        with Image.open(job["src"]) as image:
            image = image.convert("RGBA")
            if float(job["quality"]) >= 1:
                image.save(job["dst"], "WEBP", lossless=True, quality=100, method=6, exact=False)
            else:
                image.save(job["dst"], "WEBP", quality=round(float(job["quality"]) * 100), alpha_quality=100, method=6)


if __name__ == "__main__":
    main(sys.argv[1])
