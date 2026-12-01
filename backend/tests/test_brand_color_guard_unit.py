"""Wächter Vereinsfarbe (#2729): der alte Standard kommt nicht zurück.

Die Vereinsfarbe ist #23AAE1 wie im Logo (services/brand_colors.py, ``--tls-brand-rgb`` in frontend/src/styles/system.css,
mobile/src/theme.ts). Bis Dezember 2026 stand überall ein etwas hellerer Wert. Der Wächter liest jede eingecheckte
Textdatei des Repos (``git ls-files``; ohne git das Dateisystem) - Backend, Website, App, Skripte, Fixtures, auch
Dateien ohne Endung wie Dockerfile, ``.conf`` und ``.env*`` - und schlägt bei jeder Schreibweise des alten Werts an:
als Hex (mit oder ohne #, mit Alpha, auch 0x… und als Tupel aus Hex-Kanälen), als rgb()-Kanäle oder Tupel, als hsl()
und als Zahl (Discord-Farbe). Binärdateien (Bilder, Schriften, PDFs) bleiben aus.

Erlaubt sind nur die Altwert-Erkennung (services/brand_colors.py samt ihrem Test), Markdown unter docs/ und die von
release-please geschriebenen CHANGELOG-Dateien.
"""
import os
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]

# Aus Teilen gebaut, damit diese Datei selbst nicht anschlägt.
OLD_HEX = "29" + "B6E8"
OLD_PATTERN = re.compile(
    r"(?<![0-9A-Fa-f])" + OLD_HEX + r"(?:[0-9A-Fa-f]{2})?(?![0-9A-Fa-f])"   # #…, #…FF (Alpha), 0x…, color=…
    + r"|(?<![\d.])4" + r"1\s*[,\s]\s*18" + r"2\s*[,\s]\s*23" + r"2(?![\d.])"  # rgb()/rgba(), Tupel, Leerzeichen
    + r"|(?<!\d)273" + r"3800(?!\d)"                                          # als Zahl (Discord)
    + r"|0x29\s*,\s*0x" + r"B6\s*,\s*0xE8\b"                                 # als Tupel aus Hex-Kanälen
    + r"|hsla?\(\s*(?:195(?:\.\d+)?|196(?:\.\d+)?)(?:deg)?\s*[,\s]\s*(?:80(?:\.\d+)?|81(?:\.\d+)?)%\s*[,\s]\s*"
    + r"(?:53(?:\.\d+)?|54(?:\.\d+)?)%",                                      # hsl(196 81% 54%) und mit Kommas
    re.IGNORECASE,
)

ALLOWED_FILES = {
    "backend/services/brand_colors.py": "Altwert-Erkennung: gespeicherte Einstellungen mit altem Standard",
    "backend/tests/test_brand_colors_unit.py": "Test der Altwert-Erkennung",
    "backend/tests/test_brand_color_guard_unit.py": "dieser Wächter (Gegenprobe)",
    "CHANGELOG.md": "Versionsgeschichte von release-please",
    "mobile/CHANGELOG.md": "Versionsgeschichte von release-please",
}
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".icns", ".avif", ".heic", ".bmp", ".tif", ".tiff",
                   ".woff", ".woff2", ".ttf", ".otf", ".eot", ".pdf", ".zip", ".gz", ".tgz", ".7z", ".jar", ".aab", ".apk",
                   ".keystore", ".jks", ".mp3", ".mp4", ".wav", ".ogg", ".webm", ".mov", ".onnx", ".bin", ".pyc", ".db"}
SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__", ".pytest_cache", "build", "dist", ".expo",
             "test-results", "playwright-report", "coverage", ".gradle", "uploads", "site-packages"}
MAX_BYTES = 3_000_000


def allowed(rel: str) -> bool:
    return rel in ALLOWED_FILES or (rel.startswith("docs/") and rel.endswith(".md"))


def _tracked_files() -> list[str] | None:
    """Eingecheckte Dateien relativ zum Repo - ``None``, wenn git fehlt oder hier kein Repo ist."""
    try:
        done = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0 or not done.stdout:
        return None
    return [name for name in done.stdout.decode("utf-8", "replace").split("\0") if name]


def _walked_files() -> list[str]:
    found = []
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".venv")]
        found.extend(pathlib.Path(folder, name).relative_to(ROOT).as_posix() for name in files)
    return found


def _text_files():
    names = _tracked_files()
    for rel in names if names is not None else _walked_files():
        path = ROOT / rel
        if path.suffix.lower() in BINARY_SUFFIXES:
            continue
        try:
            if not path.is_file() or path.stat().st_size > MAX_BYTES:
                continue
            data = path.read_bytes()
        except OSError:
            continue
        if b"\0" in data[:8192]:
            continue
        yield rel, data.decode("utf-8", "replace")


def old_brand_hits(text: str) -> list[str]:
    return [match.group(0) for match in OLD_PATTERN.finditer(text)]


def test_gegenprobe_jede_schreibweise_faellt_auf():
    old = "#" + OLD_HEX
    samples = [old, old.lower(), old + "FF", old.lower() + "80", "0x" + OLD_HEX.lower(), "text-[" + old + "]/40",
               "label=Website&color=" + OLD_HEX, "rgba(41, 182, 232, 0.5)", "rgb(41 182 232 / 0.2)",
               "rgba(41,182,232,0.1)", "(41, 182, 232)", "--tls-brand-rgb: 41 182 232;", '"color": 2733800',
               "(0x29, 0xB6, 0xE8)", "(0x29,0xb6,0xe8)", "hsl(196 81% 54%)", "hsl(196, 81%, 54%)",
               "hsla(196,81%,54%,0.5)", "hsl(195.7 80.6% 53.5%)", "hsl(196deg 81% 54% / 0.3)"]
    for sample in samples:
        assert old_brand_hits(sample), sample
    for fine in ["#23AAE1", "#23AAE1FF", "rgb(35 170 225)", "#129B6E8A", "#" + OLD_HEX + "A", "141, 182, 232",
                 "41, 182, 2320", "0x23AAE1", "27338001", "hsl(197 76% 51%)", "hsl(196 100% 54%)"]:
        assert not old_brand_hits(fine), fine


def test_ausnahmen_nur_altwert_erkennung_markdown_unter_docs_und_changelog():
    assert allowed("docs/entwicklung/design-system.md") and allowed("backend/services/brand_colors.py")
    for rel in ("docs/category-colors.json", "docs/assets/x.svg", "frontend/src/index.css", "backend/Dockerfile",
                "deploy/nginx.conf", ".env.example", "README.md"):
        assert not allowed(rel), rel


def test_alte_vereinsfarbe_kommt_nicht_zurueck():
    problems = []
    checked = 0
    for rel, text in _text_files():
        checked += 1
        if allowed(rel):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            hits = old_brand_hits(line)
            if hits:
                problems.append(f"{rel}:{number}: {', '.join(hits)} - Vereinsfarbe ist #23AAE1 (services/brand_colors.py, "
                                "--tls-brand-rgb, Tailwind-Rolle „brand“)")
    assert checked > 1000, "der Wächter hat kaum Dateien gelesen"
    assert problems == []


def test_ausnahmen_gibt_es_und_haben_einen_grund():
    for rel, reason in ALLOWED_FILES.items():
        assert len(reason) > 10, rel
        if "CHANGELOG" not in rel:
            assert (ROOT / rel).exists(), f"{rel}: Ausnahme ohne Datei - aus ALLOWED_FILES nehmen"
