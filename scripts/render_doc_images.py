#!/usr/bin/env python3
"""Doku-Screenshots (docs/assets, docs/handbuch/bilder) mit den vorhandenen Playwright-Aufnahmen neu erzeugen (#2733).

    python scripts/render_doc_images.py aufnehmen --ziel <ordner>              Specs mit nachgestellter API
    python scripts/render_doc_images.py aufnehmen --ziel <ordner> --abnahme    Specs gegen den Abnahme-Stand
    python scripts/render_doc_images.py uebernehmen --ziel <ordner> [--nur-liste <datei>]
    python scripts/render_doc_images.py server                                 Bilder, die der Server selbst zeichnet

Jede Spec bekommt je Projekt einen eigenen Ordner unter --ziel und alle Aufnahme-Variablen darauf. Ein zweiter
Aufruf überspringt, was schon gelaufen ist (--budget begrenzt die Laufzeit je Aufruf). „uebernehmen“ ersetzt nur
Bilder, die es in docs/ schon gibt: gleicher Dateiname, bei mehreren Treffern die ähnlichste Bildgröße.
Der Abnahme-Stand muss laufen und befüllt sein (docs/entwicklung/abnahme-lokal.md). „server“ braucht nur Python mit den
Paketen aus backend/requirements.txt: Ranking-Banner und Regelwerk-PDF aus dem Backend-Code mit erfundenen Probedaten.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import pathlib
import re
import shutil
import socket
import struct
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
# Doku-Bilder, deren Dateiname in docs/ nicht dem der Aufnahme entspricht: Bild -> „<Spec-Ordner>/<Datei>“.
MAPPING = ROOT / "scripts" / "render_doc_images_zuordnung.json"
FRONTEND = ROOT / "frontend"
E2E = FRONTEND / "e2e"
DOCS = (ROOT / "docs" / "assets", ROOT / "docs" / "handbuch" / "bilder")
VARIABLE = re.compile(r"process\.env\.([A-Z0-9_]*(?:SHOT|SCREEN)[A-Z0-9_]*)")
# Keine Zielordner, sondern Zusätze zum Dateinamen bzw. Schalter.
NO_FOLDER = {"SHOT_TAG", "SHOTS_SUFFIX", "NOTIFY_SHOT_PREFIX", "SHOTS_2498_STAGE", "README_SHOTS"}


def specs(abnahme: bool) -> tuple[list[pathlib.Path], list[str]]:
    helpers = {p.stem for p in E2E.rglob("*.js") if not p.name.endswith(".spec.js") and VARIABLE.search(p.read_text("utf-8"))}
    found, names = [], set()
    for path in sorted(E2E.rglob("*.js")):
        text = path.read_text("utf-8")
        names.update(VARIABLE.findall(text))
        if not path.name.endswith(".spec.js") or path.parent.name == "liga-abnahme":
            continue
        shoots = VARIABLE.search(text) or any(re.search(rf"require\([\"'][./]*(?:abnahme/)?{h}[\"']\)", text) for h in helpers)
        if shoots and (path.parent.name == "abnahme") == abnahme and path.name != "readme-screenshots.spec.js":
            found.append(path)
    return found, sorted(names - NO_FOLDER)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for(port: int) -> None:
    for _ in range(240):
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.5)
    raise SystemExit("Vite-Server startet nicht")


def capture(args: argparse.Namespace) -> int:
    target = pathlib.Path(args.ziel).resolve()
    found, variables = specs(args.abnahme)
    deadline = time.monotonic() + args.budget
    server = None
    base = os.environ.get("E2E_BASE_URL", "http://127.0.0.1:23000")
    if not args.abnahme:
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        server = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
                                  cwd=FRONTEND, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait_for(port)

    jobs = [(spec, project) for spec in found for project in args.projekte.split(",")]
    jobs = [(s, p) for s, p in jobs if not (target / f"{s.stem}__{p}" / ".fertig").exists()]

    def run(job: tuple[pathlib.Path, str]) -> str | None:
        spec, project = job
        left = deadline - time.monotonic()
        if left < 20:
            return None
        folder = target / f"{spec.stem}__{project}"
        folder.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "E2E_BASE_URL": base, **{name: str(folder) for name in variables}}
        if args.abnahme:
            env["ABNAHME"] = "1"
        command = ["npx", "playwright", "test", str(spec.relative_to(FRONTEND)), f"--project={project}", "--workers=1",
                   "--retries=0", "--reporter=line", f"--output={folder / '.results'}"]
        try:
            done = subprocess.run(command, cwd=FRONTEND, env=env, capture_output=True, text=True, timeout=left)
        except subprocess.TimeoutExpired:
            return f"ZEIT   {folder.name}"
        shutil.rmtree(folder / ".results", ignore_errors=True)
        (folder / ".log").write_text(done.stdout + done.stderr, "utf-8")
        (folder / ".fertig").write_text(str(done.returncode), "utf-8")
        return f"{'ok    ' if done.returncode == 0 else 'FEHLER'} {folder.name}: {len(list(folder.glob('*.[pj]*g')))} Bilder"

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1 if args.abnahme else args.parallel) as pool:
            for line in pool.map(run, jobs):
                if line:
                    print(line, flush=True)
    finally:
        if server:
            server.terminate()
    open_jobs = sum(not (target / f"{s.stem}__{p}" / ".fertig").exists() for s, p in jobs)
    print(f"offen: {open_jobs} von {len(jobs)}")
    return 0


def size(path: pathlib.Path) -> tuple[int, int]:
    with path.open("rb") as handle:
        head = handle.read(24)
    return struct.unpack(">II", head[16:24]) if head[:8] == b"\x89PNG\r\n\x1a\n" else (0, 0)


def short_name(name: str) -> str:
    """Beim Ablegen wurde oft umbenannt: „nachher-x-1440.png“ liegt in docs/ als „x-pc.png“."""
    name = name.removeprefix("nachher-")
    name = re.sub(r"-(1440|1920|1280)\.png$", "-pc.png", name)
    return re.sub(r"-390\.png$", "-handy.png", name)


def adopt(args: argparse.Namespace) -> int:
    target = pathlib.Path(args.ziel).resolve()
    wanted = [p for folder in DOCS for p in sorted(folder.rglob("*.png"))]
    if args.nur_liste:
        listed = set(pathlib.Path(args.nur_liste).read_text("utf-8").split())
        wanted = [p for p in wanted if p.relative_to(ROOT).as_posix() in listed]
    shots: dict[str, list[pathlib.Path]] = {}
    for shot in sorted(target.rglob("*.png")):
        shots.setdefault(shot.name, []).append(shot)
    short: dict[str, list[pathlib.Path]] = {}
    for name, found in shots.items():
        short.setdefault(short_name(name), []).extend(found)
    sources = {p.stem.split(".")[0]: p.read_text("utf-8") for p in E2E.rglob("*.spec.js")}
    mapping = json.loads(MAPPING.read_text("utf-8"))
    missing = []
    for image in wanted:
        fixed = target / mapping[image.relative_to(ROOT).as_posix()] if image.relative_to(ROOT).as_posix() in mapping else None
        if fixed is not None and not fixed.exists():
            # Die Aufnahmen liegen je nach Lauf unter „mock/“ oder „abn/“.
            fixed = next(iter(target.glob(f"*/{mapping[image.relative_to(ROOT).as_posix()]}")), None)
        if fixed is not None:
            shutil.copyfile(fixed, image)
            print(f"{image.relative_to(ROOT).as_posix()} <- {fixed.parent.name} (Zuordnung)")
            continue
        width, height = size(image)
        # Umbenannte Treffer nur bei gleicher Breite - sonst ist es eine andere Aufnahme.
        options = shots.get(image.name) or [s for s in short.get(short_name(image.name), []) if size(s)[0] == width]
        if not options:
            missing.append(image.relative_to(ROOT).as_posix())
            continue
        folder = image.parent.relative_to(ROOT).as_posix().removeprefix("docs/")

        def distance(shot: pathlib.Path) -> tuple[int, bool]:
            w, h = size(shot)
            spec = shot.parent.name.split("__")[0]
            return (abs(w - width) * 10 + abs(h - height), folder not in sources.get(spec, ""))

        best = min(options, key=distance)
        shutil.copyfile(best, image)
        print(f"{image.relative_to(ROOT).as_posix()} <- {best.parent.name} {size(best)} (vorher {width}x{height})")
    print(f"\nohne Aufnahme: {len(missing)} von {len(wanted)}")
    print("\n".join(missing))
    return 0


def server_images(_args: argparse.Namespace) -> int:
    """Bilder aus dem Backend-Code statt aus dem Browser: Ranking-Banner (league_rank_banner) und Regelwerk-PDF (pdf_catalog)."""
    os.environ.setdefault("APP_ENV", "test")
    sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "backend" / "tests")]
    import pypdfium2 as pdfium
    from pdf_catalog import builders
    from services import league_rank_banner

    banner = ROOT / "docs" / "assets" / "liga" / "rankingbanner.png"
    banner.write_bytes(league_rank_banner.render({
        "rank": 2, "teams": 8, "team": "Nordlicht · Nordlicht A", "league": "Probe-Liga", "season": "Season 1",
        "division": "Liga 1 · Elite", "staffel": "A", "record": {"played": 7, "won": 5, "lost": 2, "points": 15},
    }))
    pdf = ROOT / "docs" / "assets" / "liga" / "regelwerk-erlaubte-ausruestung-pdf.png"
    doc = pdfium.PdfDocument(builders()["liga-regelwerk-ausruestung"]())
    try:
        page = doc[0]
        page.render(scale=1241 / page.get_width()).to_pil().convert("RGB").save(pdf, optimize=True)
        page.close()
    finally:
        doc.close()
    for path in (banner, pdf):
        print(path.relative_to(ROOT).as_posix())
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("schritt", choices=("aufnehmen", "uebernehmen", "server"))
    parser.add_argument("--ziel", help="Ordner für die rohen Aufnahmen, außerhalb des Repos")
    parser.add_argument("--abnahme", action="store_true")
    parser.add_argument("--projekte", default="chromium,mobile")
    parser.add_argument("--parallel", type=int, default=4)
    parser.add_argument("--budget", type=int, default=100_000, help="Sekunden je Aufruf")
    parser.add_argument("--nur-liste", help="Datei mit den Pfaden, die ersetzt werden dürfen")
    args = parser.parse_args()
    if args.schritt == "server":
        return server_images(args)
    if not args.ziel:
        parser.error("--ziel fehlt")
    return capture(args) if args.schritt == "aufnehmen" else adopt(args)


if __name__ == "__main__":
    sys.exit(main())
