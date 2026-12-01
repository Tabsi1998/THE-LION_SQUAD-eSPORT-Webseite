"""Wächter Vereinsfarbe (#2729): der alte Standard kommt nicht zurück.

Die Vereinsfarbe ist #23AAE1 wie im Logo (services/brand_colors.py, ``--tls-brand-rgb`` in frontend/src/styles/system.css,
mobile/src/theme.ts). Bis Dezember 2026 stand überall ein etwas hellerer Wert. Der Wächter liest alle Textdateien des
Repos - Backend, Website, App, Skripte, Fixtures - und schlägt bei jeder Schreibweise des alten Werts an: als Hex (mit
oder ohne #, auch 0x…), als rgb()-Kanäle oder Tupel und als Zahl (Discord-Farbe).

Erlaubt sind nur die Altwert-Erkennung (services/brand_colors.py samt ihrem Test), die Doku unter docs/ und die von
release-please geschriebenen CHANGELOG-Dateien.
"""
import os
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]

# Aus Teilen gebaut, damit diese Datei selbst nicht anschlägt.
OLD_HEX = "29" + "B6E8"
OLD_PATTERN = re.compile(
    r"(?<![0-9A-Fa-f])" + OLD_HEX + r"(?![0-9A-Fa-f])"          # #…, 0x…, color=… (Badges)
    + r"|(?<![\d.])4" + r"1\s*[,\s]\s*18" + r"2\s*[,\s]\s*23" + r"2(?![\d.])"  # rgb()/rgba(), Tupel, Leerzeichen
    + r"|(?<!\d)273" + r"3800(?!\d)"                            # als Zahl (Discord)
    + r"|0x29\s*,\s*0x" + r"B6\s*,\s*0xE8\b",                   # als Tupel aus Hex-Kanälen
    re.IGNORECASE,
)

ALLOWED_FILES = {
    "backend/services/brand_colors.py": "Altwert-Erkennung: gespeicherte Einstellungen mit altem Standard",
    "backend/tests/test_brand_colors_unit.py": "Test der Altwert-Erkennung",
    "backend/tests/test_brand_color_guard_unit.py": "dieser Wächter (Gegenprobe)",
    "CHANGELOG.md": "Versionsgeschichte von release-please",
    "mobile/CHANGELOG.md": "Versionsgeschichte von release-please",
}
ALLOWED_DIRS = ("docs/",)
TEXT_SUFFIXES = {".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".css", ".scss", ".html", ".json", ".svg", ".md",
                 ".yml", ".yaml", ".xml", ".txt", ".sh", ".ps1", ".webmanifest", ".toml", ".cfg", ".ini", ".j2"}
SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__", ".pytest_cache", "build", "dist", ".expo",
             "test-results", "playwright-report", "coverage", "android", "ios", ".gradle", "uploads", "site-packages"}
MAX_BYTES = 3_000_000


def _text_files():
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".venv")]
        for name in files:
            path = pathlib.Path(folder, name)
            if path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            try:
                if path.stat().st_size > MAX_BYTES:
                    continue
            except OSError:
                continue
            yield path.relative_to(ROOT).as_posix(), path


def old_brand_hits(text: str) -> list[str]:
    return [match.group(0) for match in OLD_PATTERN.finditer(text)]


def test_gegenprobe_jede_schreibweise_faellt_auf():
    old = "#" + OLD_HEX
    samples = [old, old.lower(), "0x" + OLD_HEX.lower(), "text-[" + old + "]/40", "label=Website&color=" + OLD_HEX,
               "rgba(41, 182, 232, 0.5)", "rgb(41 182 232 / 0.2)", "rgba(41,182,232,0.1)", "(41, 182, 232)",
               "--tls-brand-rgb: 41 182 232;", '"color": 2733800', "(0x29, 0xB6, 0xE8)", "(0x29,0xb6,0xe8)"]
    for sample in samples:
        assert old_brand_hits(sample), sample
    for fine in ["#23AAE1", "rgb(35 170 225)", "#129B6E8A", "141, 182, 232", "41, 182, 2320", "0x23AAE1", "27338001"]:
        assert not old_brand_hits(fine), fine


def test_alte_vereinsfarbe_kommt_nicht_zurueck():
    problems = []
    for rel, path in _text_files():
        if rel in ALLOWED_FILES or rel.startswith(ALLOWED_DIRS):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            hits = old_brand_hits(line)
            if hits:
                problems.append(f"{rel}:{number}: {', '.join(hits)} - Vereinsfarbe ist #23AAE1 (services/brand_colors.py, "
                                "--tls-brand-rgb, Tailwind-Rolle „brand“)")
    assert problems == []


def test_ausnahmen_gibt_es_und_haben_einen_grund():
    for rel, reason in ALLOWED_FILES.items():
        assert len(reason) > 10, rel
        if "CHANGELOG" not in rel:
            assert (ROOT / rel).exists(), f"{rel}: Ausnahme ohne Datei - aus ALLOWED_FILES nehmen"
