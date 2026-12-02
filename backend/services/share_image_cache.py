"""Teilen-Bilder schonen den Server (#1412): einmal zeichnen, kurz behalten, öffentlich zwischenspeichern lassen.

Die öffentlichen Teilen-Bilder - das Ergebnis-Bild hoch und breit (#1194) und die Erfolgs-Karte (#619) - sind für
alle gleich. Darum:

- Im Server merkt sich ein kleiner Speicher je Bild das fertige PNG, zusammen mit einem Fingerabdruck der Daten, aus
  denen es gezeichnet wurde. Kommt dasselbe Bild mit denselben Daten noch einmal, wird nicht neu gezeichnet. Ändern
  sich die Daten (ein neues Ergebnis, ein anderer Name), passt der Fingerabdruck nicht mehr - dann wird sofort neu
  gezeichnet. Nach fünf Minuten wird ohnehin neu gezeichnet. Höchstens 200 Bilder und 32 MB; was am längsten nicht
  abgerufen wurde, fällt zuerst heraus. Der Speicher gilt je Server-Prozess und ist nach einem Neustart leer.
- Browser, Proxys und Cloudflare dürfen genau diese Bilder fünf Minuten behalten (`CACHE_CONTROL`, gesetzt in der
  Sicherheits-Middleware in server.py). Alles andere unter /api bleibt „no-store“ - auch das private Bild des
  Jahresrückblicks.

Ob ein Bild gezeigt werden darf, prüft die Route bei jedem Abruf neu, bevor sie hier nachfragt: ein Profil, das
privat geworden ist, bekommt sofort kein Bild mehr aus diesem Speicher.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import threading
import time
import weakref
from collections import OrderedDict
from typing import Any, Callable

MAX_AGE_SECONDS = 300
MAX_ENTRIES = 200
MAX_BYTES = 32 * 1024 * 1024

# Genau die öffentlichen Teilen-Bilder - ganzer Pfad, von Anfang bis Ende.
# Belohnungen der Liga (F.4, #2214): /api/rewards/<id>/share.png. Rankingbanner (Nr. 60, #2425):
# /api/leagues/<liga>/<season>/teams/<team>/banner.png.
PUBLIC_IMAGE_PATH = re.compile(r"^/api/(?:share/result/[^/]+/[^/]+/(?:story|wide)|achievements/share/[^/]+|rewards/[^/]+/share"
                               r"|leagues/[^/]+/[^/]+/teams/[^/]+/banner)\.png$")
CACHE_CONTROL = f"public, max-age={MAX_AGE_SECONDS}"


def is_public_share_image(path: str) -> bool:
    """Ist das der Pfad eines öffentlichen Teilen-Bildes? Nur dann darf die Antwort zwischengespeichert werden."""
    return bool(PUBLIC_IMAGE_PATH.match(path or ""))


def fingerprint(data: Any) -> str:
    """Kurzer Fingerabdruck der Daten eines Bildes: gleiche Daten, gleicher Abdruck."""
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class ImageCache:
    """Fertige Bilder je Schlüssel, solange Fingerabdruck und Alter passen - begrenzt nach Anzahl und Größe."""

    def __init__(self, max_entries: int = MAX_ENTRIES, max_bytes: int = MAX_BYTES, max_age: float = MAX_AGE_SECONDS,
                 clock: Callable[[], float] = time.monotonic):
        self.max_entries = max_entries
        self.max_bytes = max_bytes
        self.max_age = max_age
        self._clock = clock
        self._entries: OrderedDict[tuple, tuple[str, float, bytes]] = OrderedDict()
        self._bytes = 0
        # Gezeichnet wird auch in Threads (#2743, ``draw_in_thread``) - Lesen und Merken nur unter dem Schloss.
        self._lock = threading.Lock()

    def _hit(self, key: tuple, stamp: str, now: float) -> bytes | None:
        with self._lock:
            entry = self._entries.get(key)
            if entry and entry[0] == stamp and now - entry[1] < self.max_age:
                self._entries.move_to_end(key)
                return entry[2]
        return None

    def peek(self, key: tuple, data: Any) -> bytes | None:
        """Das gemerkte Bild, wenn es noch passt - sonst None, ohne zu zeichnen."""
        return self._hit(key, fingerprint(data), self._clock())

    def get_or_draw(self, key: tuple, data: Any, draw: Callable[[], bytes]) -> bytes:
        """Das gemerkte Bild, wenn es zu den Daten passt und jünger als fünf Minuten ist - sonst neu zeichnen."""
        stamp = fingerprint(data)
        now = self._clock()
        hit = self._hit(key, stamp, now)
        if hit is not None:
            return hit
        png = draw()
        with self._lock:
            self._store(key, stamp, now, png)
        return png

    def _store(self, key: tuple, stamp: str, now: float, png: bytes) -> None:
        old = self._entries.pop(key, None)
        if old:
            self._bytes -= len(old[2])
        if len(png) > self.max_bytes:
            return  # zu groß zum Merken - wird einfach jedes Mal gezeichnet
        self._entries[key] = (stamp, now, png)
        self._bytes += len(png)
        while len(self._entries) > self.max_entries or self._bytes > self.max_bytes:
            dropped = self._entries.popitem(last=False)[1]
            self._bytes -= len(dropped[2])

    def __len__(self) -> int:
        return len(self._entries)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._bytes = 0


# Ein Speicher für alle Teilen-Bilder dieses Prozesses.
share_images = ImageCache()

# Zeichnen kostet 0,2-0,5 s Rechenzeit (#2743) - nie im Event-Loop, und höchstens zwei Bilder zugleich, damit eine
# Sammelvergabe (jede Gratulation hat ein Bild) den Server nicht auslastet. Je Event-Loop ein eigenes Semaphor.
DRAW_SLOTS = 2
_slots: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = weakref.WeakKeyDictionary()


def draw_slots() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    slots = _slots.get(loop)
    if slots is None:
        slots = _slots[loop] = asyncio.Semaphore(DRAW_SLOTS)
    return slots


async def draw_in_thread(cache: ImageCache, key: tuple, data: Any, draw: Callable[[], bytes]) -> bytes:
    """``get_or_draw`` ohne den Event-Loop aufzuhalten: erst der Zwischenspeicher, sonst in einem Thread zeichnen."""
    hit = cache.peek(key, data)
    if hit is not None:
        return hit
    async with draw_slots():
        return await asyncio.to_thread(cache.get_or_draw, key, data, draw)
