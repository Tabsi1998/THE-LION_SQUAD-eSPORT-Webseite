"""Store-Screenshots der LionsAPP im Vereinsstil (TAB-816).

    python scripts/store_screenshots.py           rahmt mobile/store/screenshots/roh/*.png für alle Stores und Sprachen
    python scripts/store_screenshots.py --check   prüft nur Textlängen und Bildgrößen, schreibt nichts

Rohbilder: Bildschirmfotos aus dem Emulator gegen den Abnahme-Stand (Testdaten, keine echten Personen),
Name `<nr>-<kurzname>.png` wie in SCREENS unten. Das Skript schneidet Status- und Navigationsleiste ab, setzt das
Bild abgerundet auf Vereinsschwarz und schreibt die Überschrift in Unbounded (Schriften aus frontend/public/fonts).
Ziel: mobile/store/screenshots/<store>/<gerät>/<sprache>/<nr>-<kurzname>.png. Braucht Pillow.
"""
from __future__ import annotations

import argparse
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[1]
STORE = ROOT / "mobile" / "store"
RAW = STORE / "screenshots" / "roh"  # Handy (Emulator 1080 × 2400); Tablet-Bilder für das iPad in roh/tablet/
FONTS = ROOT / "frontend" / "public" / "fonts"
BLACK = (10, 10, 10)
CARD = (24, 24, 27)
WHITE = (255, 255, 255)
MUTED = (161, 161, 170)
CYAN = (35, 170, 225)
GOLD = (255, 215, 0)

# Zielgrößen laut App Store Connect und Play Console (Hochformat).
TARGETS = {
    ("apple", "iphone-6.9"): (1320, 2868),
    ("apple", "iphone-6.5"): (1284, 2778),
    ("apple", "ipad-13"): (2064, 2752),
    ("google", "phone"): (1080, 1920),
}

# Reihenfolge im Store. Überschrift kurz (zwei Zeilen), Zeile darunter erklärt.
SCREENS = [
    ("1-start", {"de-DE": ("Dein Verein.", "Live, News und Termine auf einen Blick"),
                 "en-US": ("Your club.", "Live, news and dates at a glance")}),
    ("2-turniere", {"de-DE": ("Turniere", "Anmelden mit ein paar Fingertipps"),
                    "en-US": ("Tournaments", "Sign up in a few taps")}),
    ("3-turnier", {"de-DE": ("Live dabei", "Bracket, Spielplan und Ergebnisse"),
                   "en-US": ("Follow live", "Bracket, schedule and results")}),
    ("4-events", {"de-DE": ("Events", "Alle Termine, direkt in deinen Kalender"),
                  "en-US": ("Events", "Every date, straight to your calendar")}),
    ("5-chat", {"de-DE": ("Mit dem Team", "Team-Chat für Training und Turnier"),
                "en-US": ("With your team", "Team chat for practice and matches")}),
    ("6-mitglied", {"de-DE": ("Mitglied sein", "Mitgliedskarte, Beiträge und Dokumente"),
                    "en-US": ("Be a member", "Membership card, fees and documents")}),
]

# Zeichengrenzen der Stores (Text in mobile/store/<store>/<sprache>/<feld>.txt).
LIMITS = {
    "apple": {"name.txt": 30, "subtitle.txt": 30, "promotional_text.txt": 170, "description.txt": 4000,
              "keywords.txt": 100, "release_notes.txt": 4000},
    "google": {"title.txt": 30, "short_description.txt": 80, "full_description.txt": 4000},
}


def font(name: str, size: int, weight: int | None = None) -> ImageFont.FreeTypeFont:
    path = next(FONTS.glob(f"{name}*.woff2"))
    loaded = ImageFont.truetype(str(path), size)
    if weight is not None:
        loaded.set_variation_by_axes([weight])
    return loaded


def strip_system_bars(image: Image.Image, tablet: bool) -> Image.Image:
    """Android-Statusleiste (oben) und Gestenleiste (unten) weg - der Store soll nur die App zeigen.
    Anteile gemessen an den Emulatoren (Handy 1080 × 2400 bei 420 dpi, Tablet 1536 × 2048 bei 320 dpi)."""
    top = round(image.height * (0.027 if tablet else 0.05))
    bottom = round(image.height * (0.025 if tablet else 0.03))
    return image.crop((0, top, image.width, image.height - bottom))


def rounded(image: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, image.width - 1, image.height - 1), radius, fill=255)
    out = image.convert("RGBA")
    out.putalpha(mask)
    return out


def compose(raw: Image.Image, size: tuple[int, int], title: str, line: str) -> Image.Image:
    width, height = size
    unit = width / 1290
    canvas = Image.new("RGBA", size, BLACK + (255,))
    draw = ImageDraw.Draw(canvas)

    # Leichter Lichtschein in Vereinsblau oben, damit die Seite nicht flach wirkt.
    glow = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((-width * 0.3, -height * 0.25, width * 1.3, height * 0.25), fill=CYAN + (46,))
    canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(round(140 * unit))))

    tablet = width / height > 0.7
    size = round((92 if tablet else 104) * unit)
    head = font("unbounded-latin-800", size)
    while draw.textlength(title.upper(), font=head) > width * 0.86:  # lange Überschrift: kleiner statt an den Rand
        size -= 4
        head = font("unbounded-latin-800", size)
    sub = font("outfit-latin-wght", round((44 if tablet else 50) * unit), 500)
    top = round(150 * unit)
    draw.text((width / 2, top), title.upper(), font=head, fill=WHITE, anchor="mt")
    title_bottom = draw.textbbox((width / 2, top), title.upper(), font=head, anchor="mt")[3]
    bar_y = title_bottom + round(40 * unit)
    draw.rounded_rectangle((width / 2 - 70 * unit, bar_y, width / 2 + 70 * unit, bar_y + 10 * unit), 5 * unit, fill=GOLD)
    text_y = bar_y + round(46 * unit)
    draw.text((width / 2, text_y), line, font=sub, fill=MUTED, anchor="mt")

    # App-Bild: so groß wie möglich unter dem Text, mit dünnem Rand wie eine Karte.
    shot = strip_system_bars(raw.convert("RGB"), tablet)
    area_top = text_y + round(120 * unit)
    max_w = width * (0.80 if tablet else 0.84)
    max_h = height - area_top - round(90 * unit)
    scale = min(max_w / shot.width, max_h / shot.height)
    shot = shot.resize((round(shot.width * scale), round(shot.height * scale)), Image.Resampling.LANCZOS)
    radius = round(56 * unit)
    left = (width - shot.width) // 2
    border = round(6 * unit)
    draw.rounded_rectangle((left - border, area_top - border, left + shot.width + border, area_top + shot.height + border),
                           radius + border, fill=CARD, outline=CYAN + (90,), width=max(2, round(3 * unit)))
    canvas.alpha_composite(rounded(shot, radius), (left, area_top))
    return canvas.convert("RGB")


def check_texts() -> list[str]:
    problems = []
    for store, limits in LIMITS.items():
        for folder in sorted((STORE / store).iterdir()):
            for name, limit in limits.items():
                path = folder / name
                if not path.exists():
                    continue
                text = path.read_text(encoding="utf-8").removesuffix("\n")  # Zeilenende am Dateiende zählt nicht
                length = len(text.encode("utf-8")) if name == "keywords.txt" else len(text)
                if length > limit:
                    problems.append(f"{path.relative_to(ROOT)}: {length} > {limit}")
                if text != text.strip():
                    problems.append(f"{path.relative_to(ROOT)}: Leerzeichen oder Leerzeile am Rand")
    return problems


def check_images() -> list[str]:
    problems = []
    for (store, device), size in TARGETS.items():
        for path in sorted((STORE / "screenshots" / store / device).rglob("*.png")):
            with Image.open(path) as image:
                if image.size != size:
                    problems.append(f"{path.relative_to(ROOT)}: {image.size} statt {size}")
                if image.mode not in ("RGB", "L"):
                    problems.append(f"{path.relative_to(ROOT)}: Modus {image.mode} (Apple will keine Transparenz)")
    return problems


def raw_for(device: str, name: str) -> pathlib.Path:
    """Das iPad bekommt Tablet-Bilder - ein gestrecktes Handybild lehnt Apple ab."""
    return (RAW / "tablet" if device.startswith("ipad") else RAW) / f"{name}.png"


def render() -> None:
    for (store, device), size in TARGETS.items():
        for name, captions in SCREENS:
            source = raw_for(device, name)
            if not source.exists():
                print(f"Fehlt: {source.relative_to(ROOT)}", file=sys.stderr)
                continue
            with Image.open(source) as raw:
                raw.load()
                for locale, (title, line) in captions.items():
                    target = STORE / "screenshots" / store / device / locale / f"{name}.png"
                    target.parent.mkdir(parents=True, exist_ok=True)
                    compose(raw, size, title, line).save(target, format="PNG", optimize=True)
                    print(target.relative_to(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="nur prüfen")
    args = parser.parse_args()
    if not args.check:
        render()
    problems = check_texts() + check_images()
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
