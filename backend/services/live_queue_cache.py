"""Kurzer Zwischenspeicher für die Live-Warteschlange (#1804).

TVs, Handys der Spieler und die Turnierseite fragen ``GET /tournaments/{id}/live-queue`` im Takt ab; jede Anfrage
rechnete den ganzen Plan neu (Lasttest: ~14 ms CPU je Abruf). Jetzt gilt eine Rechnung je Turnier kurz für alle:

- höchstens ``QUEUE_CACHE_SECONDS`` alt - Prognose und Verzug hängen an der Uhr;
- jede erfolgreiche Schreibanfrage an die API (``publish_api_change``) macht alles sofort ungültig - nach einem Aufruf,
  Start oder Ergebnis rechnet die nächste Abfrage frisch;
- gleichzeitige Abfragen desselben Turniers warten auf dieselbe Rechnung statt sie je einzeln zu starten;
- eine Rechnung, während der geschrieben wurde, wird nicht gemerkt.

Ein Prozess (``--workers 1``), daher reicht der Speicher im Prozess. Schreibt etwas an der API vorbei (direkt in die
Datenbank), sieht man es spätestens nach der Frist.
"""

from __future__ import annotations

import asyncio
import time
from typing import Awaitable, Callable

QUEUE_CACHE_SECONDS = 2.0
QUEUE_CACHE_SIZE = 256

Result = tuple[dict, dict[str, set[str]]]

_generation = 0
_entries: dict[str, tuple[int, float, Result]] = {}
_inflight: dict[str, tuple[int, asyncio.Future]] = {}


def invalidate() -> None:
    """Etwas wurde geschrieben - jede gemerkte Warteschlange ist ab jetzt veraltet."""
    global _generation
    _generation += 1
    _entries.clear()


async def cached(tournament_id: str, load: Callable[[], Awaitable[Result]]) -> Result:
    """Die Warteschlange dieses Turniers - gemerkt, geteilt oder frisch über ``load``.

    Das Ergebnis wird geteilt: Wer es verändern will, kopiert vorher."""
    now = time.monotonic()
    entry = _entries.get(tournament_id)
    if entry and entry[0] == _generation and entry[1] > now:
        return entry[2]
    running = _inflight.get(tournament_id)
    if running and running[0] == _generation:
        return await asyncio.shield(running[1])
    started_for = _generation
    future: asyncio.Future = asyncio.get_running_loop().create_future()
    _inflight[tournament_id] = (started_for, future)
    try:
        result = await load()
    except BaseException as exc:
        future.set_exception(exc)
        future.exception()  # gilt als abgeholt - wartet niemand, meldet asyncio nichts
        raise
    else:
        future.set_result(result)
        if started_for == _generation:
            if len(_entries) >= QUEUE_CACHE_SIZE:
                _entries.pop(next(iter(_entries)))
            _entries[tournament_id] = (started_for, time.monotonic() + QUEUE_CACHE_SECONDS, result)
        return result
    finally:
        if _inflight.get(tournament_id, (None, None))[1] is future:
            _inflight.pop(tournament_id, None)


def reset() -> None:
    """Für Tests: alles vergessen."""
    invalidate()
    _inflight.clear()
