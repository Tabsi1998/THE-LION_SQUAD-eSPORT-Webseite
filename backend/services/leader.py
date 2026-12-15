"""Leader-Sperre (#1803): genau ein Backend-Prozess führt die Einzelläufer aus.

Mehrere uvicorn-Worker oder Container teilen sich eine Datenbank. Was nur einmal laufen darf, startet deshalb nur der
Prozess, der die Leader-Sperre hält:

- der Planer (``services/scheduler.py``) mit allen Hintergrundjobs - viele davon sprechen über den Discord-Bot, der
  nur im Leader verbunden ist; jeder Takt ist zusätzlich mit seiner eigenen Sperre geschützt (``_single_replica``),
- der Discord-Bot (``services/discord_runtime.BotRunner``): eine Gateway-Verbindung, sonst zählen Nachrichten und
  Beitritte doppelt und Befehle laufen zweimal.

Die Sperre ist eine Lease in der Sammlung ``leader_leases`` (``services/mutation_lock.py`` mit eigener Sammlung): Der
Leader erneuert sie im Drittel-Takt; kann er sie nicht bestätigen, hört er vor dem Ablauf auf (Planer und Bot halten
an) und bewirbt sich danach wieder. Die übrigen Prozesse versuchen es alle ``RETRY_SECONDS``. Stirbt der Leader ohne
Freigabe, übernimmt ein anderer spätestens nach Ablauf der Lease plus einem Versuchstakt. Beim Herunterfahren gibt der
Leader die Sperre frei - der nächste Start muss nicht warten.

Eigene Sammlung, weil die Schreibpause fürs Backup (``services/maintenance.wait_for_drain``) wartet, bis
``mutation_locks`` leer ist - eine dauerhaft gehaltene Sperre dort hielte jedes Backup bis zum Zeitlimit auf.

Ohne gestartete Wahl (Tests, Werkzeuge, ``DISABLE_SCHEDULER``) gilt der Prozess als einziger: ``may_run_singletons``
ist dann wahr, damit sich nichts ändert, wo niemand wählt.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

logger = logging.getLogger("tls.leader")

COLLECTION = "leader_leases"
RESOURCE = "background"
LEASE_SECONDS = 30.0
RETRY_SECONDS = 10.0

Hook = Callable[[], Awaitable[None]]


class LeaderElection:
    def __init__(self, db_factory, on_gain: Hook, on_lose: Hook, *, lease_seconds: float = LEASE_SECONDS,
                 retry_seconds: float = RETRY_SECONDS):
        self._db_factory = db_factory
        self._on_gain = on_gain
        self._on_lose = on_lose
        self._lease_seconds = lease_seconds
        self._retry_seconds = retry_seconds
        self._task: asyncio.Task | None = None
        self._leader = False
        self._first_attempt = asyncio.Event()

    @property
    def is_leader(self) -> bool:
        return self._leader

    def running(self) -> bool:
        return bool(self._task and not self._task.done())

    async def start(self) -> None:
        """Wahl starten und den ersten Versuch abwarten: Ist die Sperre frei, laufen Planer und Bot wie bisher sofort
        nach dem Start."""
        if self.running():
            return
        self._first_attempt = asyncio.Event()
        self._task = asyncio.create_task(self._loop(), name="leader-election")
        waiter = asyncio.ensure_future(self._first_attempt.wait())
        try:
            await asyncio.wait({waiter, self._task}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            waiter.cancel()

    async def stop(self) -> None:
        """Beim Herunterfahren: Einzelläufer anhalten, Sperre freigeben."""
        task, self._task = self._task, None
        if task is None or task.done():
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass  # so gewollt
        except Exception:  # noqa: BLE001 - nie das Herunterfahren aufhalten
            logger.warning("[leader] Wahl endete beim Stoppen mit einem Fehler", exc_info=True)

    async def _loop(self) -> None:
        from services.mutation_lock import MutationLockBusy, MutationLockLost, mutation_lock

        while True:
            try:
                async with mutation_lock(self._db_factory(), RESOURCE, wait_seconds=0.0, lease_seconds=self._lease_seconds,
                                         collection=COLLECTION):
                    await self._lead()
            except MutationLockLost:
                logger.error("[leader] Leader-Sperre verloren - Planer und Bot angehalten, neue Bewerbung folgt")
            except MutationLockBusy:
                pass  # ein anderer Prozess führt
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - die Wahl darf nie enden
                logger.warning("[leader] Bewerbung fehlgeschlagen type=%s", type(exc).__name__)
            self._first_attempt.set()
            await asyncio.sleep(self._retry_seconds)

    async def _lead(self) -> None:
        self._leader = True
        logger.info("[leader] Dieser Prozess führt die Einzelläufer aus (Planer, Discord-Bot)")
        try:
            try:
                await self._on_gain()
            except Exception as exc:  # noqa: BLE001 - ein Fehler beim Start hält die Führung nicht auf
                logger.warning("[leader] Start der Einzelläufer fehlgeschlagen type=%s", type(exc).__name__)
            self._first_attempt.set()
            await asyncio.Event().wait()  # bis Abbruch: Herunterfahren oder Sperre verloren
        finally:
            self._leader = False
            try:
                await self._on_lose()
            except Exception as exc:  # noqa: BLE001
                logger.warning("[leader] Anhalten der Einzelläufer fehlgeschlagen type=%s", type(exc).__name__)


_election: LeaderElection | None = None


def set_election(election: LeaderElection | None) -> None:
    global _election
    _election = election


def current() -> LeaderElection | None:
    return _election


def may_run_singletons() -> bool:
    """Darf dieser Prozess Planer und Discord-Bot betreiben? Ohne Wahl ja (einziger Prozess), sonst nur als Leader."""
    return _election is None or _election.is_leader


def status() -> dict:
    """Für Bereitschaft und Systemstatus: Wählt der Prozess, und führt er?"""
    if _election is None:
        return {"election": False, "running": False, "leader": True}
    return {"election": True, "running": _election.running(), "leader": _election.is_leader}
