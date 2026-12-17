"""Änderungsstrom über Prozesse hinweg (#1803, Teil 2): ein Protokoll in MongoDB, das jeder Prozess mitliest.

Jeder Backend-Prozess hält seine Zuschauer (SSE) im Speicher. Eine Änderung, die in Prozess A ankommt, müssen deshalb
auch B und C erfahren. Dafür schreibt ``change_events`` jede Meldung in die **gedeckelte Sammlung** ``change_event_log``
(``capped``: feste Größe, älteste Einträge fallen heraus, Reihenfolge = Einfügereihenfolge). Jeder Prozess liest sie mit
einem Tailable-Cursor mit und liefert die Meldungen in genau dieser Reihenfolge an seine Zuschauer - auch die eigenen.
So sehen alle Prozesse dieselbe Reihenfolge, und ``Last-Event-ID`` lässt sich an jedem Prozess nachspielen.

Warum kein Change Stream: Er braucht ein Replica Set, die Datenbank läuft als einzelner Server. Der Tailable-Cursor geht
überall und weckt den Leser binnen Millisekunden.

Ohne laufenden Bus (Tests, Werkzeuge, ``CHANGE_EVENT_BUS=0``, Start noch nicht fertig, Datenbank nicht erreichbar) gibt
``change_events`` die Meldung wie bisher direkt im eigenen Prozess aus - nichts geht verloren, nur die anderen Prozesse
erfahren es dann nicht.

Reißt der Leser ab und ist sein letzter Eintrag inzwischen aus der Sammlung gefallen, ist eine Lücke möglich: Dann
verwirft ``change_events`` seinen Puffer und schickt allen Zuschauern ein ``reset`` (sie laden alles neu).
"""
from __future__ import annotations

import asyncio
import logging
import os
import uuid
from collections.abc import Callable
from datetime import datetime, timezone

logger = logging.getLogger("tls.change_bus")

COLLECTION = "change_event_log"
# Gedeckelt nach Größe und Anzahl: Meldungen sind klein (rund 400 Byte); 2000 Stück decken auch einen Turnierabend mit
# vielen Schreibvorgängen und einen mehrminütigen Ausfall eines Prozesses ab. Danach gibt es ein ``reset``.
CAPPED_BYTES = 4 * 1024 * 1024
CAPPED_MAX_DOCUMENTS = 2000
AWAIT_MS = 1000
RETRY_SECONDS = 2.0
PROCESS_ID = uuid.uuid4().hex

KIND_EVENT = "event"
KIND_SCOPE_RESET = "scope_reset"
KIND_START = "start"

EventHandler = Callable[[dict], None]


def enabled() -> bool:
    """``CHANGE_EVENT_BUS=0`` schaltet den gemeinsamen Strom ab (Notbremse); sonst an."""
    return os.environ.get("CHANGE_EVENT_BUS", "1").strip().lower() not in {"0", "false", "no", "off"}


class ChangeBus:
    def __init__(self, db_factory, on_event: EventHandler, on_scope_reset: Callable[[], None],
                 on_gap: Callable[[], None], *, process_id: str = PROCESS_ID):
        self._db_factory = db_factory
        self._on_event = on_event
        self._on_scope_reset = on_scope_reset
        self._on_gap = on_gap
        self._process_id = process_id
        self._task: asyncio.Task | None = None
        self._ready = False
        self._pending: set[asyncio.Task] = set()

    @property
    def active(self) -> bool:
        """Liefert der Bus gerade Meldungen aus? Nur dann gehen sie über das Protokoll statt direkt."""
        return self._ready and bool(self._task and not self._task.done())

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        collection = await self._ensure_collection()
        marker = await self._tail_marker(collection)
        self._ready = True  # ab hier sieht der Leser alles, was nach der Marke eingefügt wird
        self._task = asyncio.create_task(self._run(marker), name="change-bus")

    async def stop(self) -> None:
        self._ready = False
        task, self._task = self._task, None
        pending, self._pending = list(self._pending), set()
        for item in pending:
            item.cancel()
        if task is None:
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass  # so gewollt
        except Exception:  # noqa: BLE001 - nie das Herunterfahren aufhalten
            logger.warning("[change-bus] Leser endete beim Stoppen mit einem Fehler", exc_info=True)

    async def publish(self, event: dict) -> bool:
        """Meldung ins Protokoll. False, wenn das nicht ging - dann liefert der Aufrufer sie selbst aus."""
        return await self._insert({"kind": KIND_EVENT, "event": event})

    def publish_scope_reset(self) -> None:
        """Aus synchronem Code (``reset_scope_cache``): Die anderen Prozesse leeren ihren Zwischenspeicher auch."""
        if not self.active:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        task = loop.create_task(self._insert({"kind": KIND_SCOPE_RESET}))
        self._pending.add(task)
        task.add_done_callback(self._pending.discard)

    async def _insert(self, document: dict) -> bool:
        if not self.active:
            return False
        document = {**document, "origin": self._process_id, "at": datetime.now(timezone.utc)}
        try:
            await self._db_factory()[COLLECTION].insert_one(document)
        except Exception as exc:  # noqa: BLE001 - die Meldung geht dann direkt hinaus
            logger.warning("[change-bus] Eintrag fehlgeschlagen type=%s", type(exc).__name__)
            return False
        return True

    async def _ensure_collection(self):
        db = self._db_factory()
        try:
            await db.create_collection(COLLECTION, capped=True, size=CAPPED_BYTES, max=CAPPED_MAX_DOCUMENTS)
        except Exception as exc:  # noqa: BLE001 - gibt es schon (anderer Prozess war schneller), sonst scheitert der Leser
            if "exist" not in str(exc).lower():
                raise
        collection = db[COLLECTION]
        # Ein Tailable-Cursor auf einer leeren Sammlung stirbt sofort: eine Startmarke sorgt dafür, dass sie nie leer ist.
        await collection.insert_one({"kind": KIND_START, "origin": self._process_id, "at": datetime.now(timezone.utc)})
        return collection

    @staticmethod
    async def _tail_marker(collection):
        """Der neueste Eintrag - ab dem darauffolgenden gehört alles diesem Prozess."""
        async for document in collection.find({}, {"_id": 1}).sort("$natural", -1).limit(1):
            return document["_id"]
        return None

    async def _run(self, marker) -> None:
        from pymongo import CursorType

        position = marker
        while True:
            try:
                collection = self._db_factory()[COLLECTION]
                cursor = collection.find({}, cursor_type=CursorType.TAILABLE_AWAIT).max_await_time_ms(AWAIT_MS)
                seeking = position is not None
                while cursor.alive:
                    got_any = False
                    async for document in cursor:
                        got_any = True
                        if seeking:
                            if document["_id"] == position:
                                seeking = False
                            continue
                        position = document["_id"]
                        self._handle(document)
                    if seeking:
                        # Die Stelle, an der wir aufgehört haben, ist aus der Sammlung gefallen: Es fehlt etwas.
                        logger.warning("[change-bus] Lücke im Protokoll - Zuschauer laden neu")
                        seeking = False
                        position = await self._tail_marker(collection)
                        self._on_gap()
                        break
                    if not got_any:
                        await asyncio.sleep(0.05)
                await asyncio.sleep(0.05)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - der Leser darf nie enden
                logger.warning("[change-bus] Leser unterbrochen type=%s", type(exc).__name__)
                await asyncio.sleep(RETRY_SECONDS)

    def _handle(self, document: dict) -> None:
        kind = document.get("kind")
        try:
            if kind == KIND_EVENT and isinstance(document.get("event"), dict):
                self._on_event(document["event"])
            elif kind == KIND_SCOPE_RESET and document.get("origin") != self._process_id:
                self._on_scope_reset()  # den eigenen Zwischenspeicher hat der Auslöser schon geleert
        except Exception:  # noqa: BLE001 - eine kaputte Meldung hält den Leser nicht auf
            logger.warning("[change-bus] Meldung nicht ausgeliefert", exc_info=True)


_bus: ChangeBus | None = None


def set_bus(bus: ChangeBus | None) -> None:
    global _bus
    _bus = bus


def current() -> ChangeBus | None:
    return _bus


def status() -> dict:
    """Für den Systemstatus."""
    bus = _bus
    return {"enabled": bus is not None, "active": bool(bus and bus.active)}
