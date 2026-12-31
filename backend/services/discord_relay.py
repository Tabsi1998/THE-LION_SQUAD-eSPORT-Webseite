"""Discord-Aufrufe über Prozesse hinweg (#1803, Teil 4): Nur der Leader hat die Bot-Verbindung, die anderen fragen ihn.

Mit mehreren Backend-Prozessen ist der Discord-Bot nur im Leader verbunden (``services/leader.py``). Eine Anfrage, die
in einem anderen Prozess ankommt (Direktnachricht, Kanalliste im Admin, Testnachricht, Bot neu starten, ...), bekäme
dort ``bot_offline``. Darum legt ``BotRunner`` in so einem Prozess den Aufruf als Auftrag in die Sammlung
``discord_bot_calls``; der Leader holt ihn ab (``RelayServer``), führt ihn mit seiner Verbindung aus und schreibt die
Antwort zurück. Der fragende Prozess wartet darauf.

- Nur Methoden aus ``RELAYED`` gehen über diesen Weg; alles andere bleibt im Prozess.
- Holt kein Leader den Auftrag binnen ``PICKUP_SECONDS`` ab (Leader-Wechsel, Abholer nicht gestartet), nimmt der
  fragende Prozess ihn zurück und antwortet selbst - ohne Verbindung also wie bisher ``bot_offline``. Der Abholer
  übernimmt jeden Auftrag sofort in eine eigene Aufgabe, darum reichen wenige Sekunden.
- Ist er abgeholt, wartet der Fragende bis zur Frist (``timeout_for``). Hat der Leader angefangen und braucht länger,
  gilt seine Antwort nicht mehr (die Discord-Aktion kann trotzdem passiert sein - wie bei einer abgerissenen Anfrage;
  ein erneuter Versuch kann dann doppelt posten).
- Ohne Wahl (ein Prozess, Tests, Werkzeuge) und im Leader selbst ändert sich nichts. ``DISCORD_RELAY=0`` schaltet die
  Weiterleitung ab (Notbremse).
- Offene Aufträge älter als ``STALE_SECONDS`` führt der Leader nicht mehr aus; erledigte und liegengebliebene räumt
  ein TTL-Index nach ``KEEP_SECONDS`` weg.
"""
from __future__ import annotations

import asyncio
import inspect
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone

logger = logging.getLogger("tls.discord.relay")

COLLECTION = "discord_bot_calls"
KEEP_SECONDS = 600
POLL_SECONDS = 0.2
SERVE_IDLE_SECONDS = 0.25
DEFAULT_TIMEOUT = 25.0
# So lange darf ein Auftrag unabgeholt liegen, bevor der Fragende annimmt, dass gerade kein Leader abholt.
PICKUP_SECONDS = 3.0
# Ältere offene Aufträge holt der Leader nicht mehr ab: Ihr Fragender hat längst aufgegeben oder ist nicht mehr da
# (Neustart ohne Leader) - sonst käme etwa eine Direktnachricht Minuten zu spät.
STALE_SECONDS = 30.0
# Lange Läufe (alle Rollen abgleichen, Befehle auf allen Servern registrieren) bekommen mehr Zeit.
LONG_TIMEOUTS = {"sync_roles": 120.0, "sync_commands": 90.0, "apply_settings": 30.0}

# Was ein Prozess ohne Verbindung beim Leader erfragt. Die synchronen (``status``, ``connected_guild_ids``,
# ``system_channel_id``, ``role_id``) nur über ``ask``.
RELAYED = frozenset({
    "apply_settings", "sync_commands", "create_invite", "follow_channel", "followed_sources", "member_status",
    "list_roles", "server_emojis", "list_channels", "send_embed", "edit_embed", "pin_message", "unpin_message", "create_thread",
    "delete_message", "create_scheduled_event", "edit_scheduled_event", "cancel_scheduled_event", "send_dm",
    "sync_roles", "status", "connected_guild_ids", "system_channel_id", "role_id",
})

# Ticket-Räume (#2252): Funktionen um die Verbindung, keine Methoden des Bots.
FUNCTIONS = {
    "ticket_rooms.create_room": ("services.discord_ticket_rooms", "create_room"),
    "ticket_rooms.set_closed": ("services.discord_ticket_rooms", "set_closed"),
    "ticket_rooms.delete_room": ("services.discord_ticket_rooms", "delete_room"),
    "ticket_rooms.guild_options": ("services.discord_ticket_rooms", "guild_options"),
}

NO_ANSWER = object()
_SET = "__set__"


def enabled() -> bool:
    """``DISCORD_RELAY=0`` schaltet die Weiterleitung ab (Notbremse); sonst an."""
    return os.environ.get("DISCORD_RELAY", "1").strip().lower() not in {"0", "false", "no", "off"}


def forwarding(runner) -> bool:
    """Soll dieser Prozess den Leader fragen? Nur mit laufender Wahl, wenn er nicht führt und selbst nicht verbunden ist."""
    if not enabled() or getattr(runner, "_client", None) is not None:
        return False
    from services import leader

    election = leader.current()
    return election is not None and election.running() and not election.is_leader


def timeout_for(method: str) -> float:
    return LONG_TIMEOUTS.get(method, DEFAULT_TIMEOUT)


def _encode(value):
    """Antworten müssen in ein Mongo-Dokument passen: Mengen werden zu Listen mit Marke."""
    if isinstance(value, (set, frozenset)):
        return {_SET: sorted(str(item) for item in value)}
    return value


def _decode(value):
    if isinstance(value, dict) and set(value) == {_SET}:
        return set(value[_SET])
    return value


def _db():
    from database import get_db

    return get_db()


async def call(method: str, args: tuple = (), kwargs: dict | None = None, *, db=None, timeout: float | None = None):
    """Den Auftrag ablegen und auf die Antwort des Leaders warten - ``NO_ANSWER``, wenn keine kommt."""
    if method not in RELAYED and method not in FUNCTIONS:
        raise ValueError(f"not relayed: {method}")
    db = db if db is not None else _db()
    call_id = uuid.uuid4().hex
    now = datetime.now(timezone.utc)
    try:
        await db[COLLECTION].insert_one({
            "_id": call_id, "method": method, "args": list(args), "kwargs": dict(kwargs or {}), "status": "pending",
            "created_at": now, "expires_at": now + timedelta(seconds=KEEP_SECONDS),
        })
    except Exception as exc:  # noqa: BLE001 - ohne Auftrag antwortet der Prozess selbst
        logger.warning("[discord-relay] Auftrag nicht abgelegt method=%s type=%s", method, type(exc).__name__)
        return NO_ANSWER
    clock = asyncio.get_running_loop().time
    started = clock()
    deadline = started + (timeout if timeout is not None else timeout_for(method))
    pickup_deadline = min(deadline, started + PICKUP_SECONDS)
    picked_up = False
    try:
        while True:
            await asyncio.sleep(POLL_SECONDS)
            row = await db[COLLECTION].find_one({"_id": call_id}, {"status": 1, "result": 1})
            if row and row.get("status") == "done":
                return _decode(row.get("result"))
            if row and row.get("status") == "running":
                picked_up = True
            moment = clock()
            if moment >= deadline:
                break
            if not picked_up and moment >= pickup_deadline:
                if await _withdraw(db, call_id):
                    logger.warning("[discord-relay] Kein Leader holt ab method=%s", method)
                    return NO_ANSWER
                picked_up = True  # gerade noch abgeholt: auf die Antwort warten
    except asyncio.CancelledError:
        await _withdraw(db, call_id)
        raise
    await _withdraw(db, call_id)
    logger.warning("[discord-relay] Keine Antwort vom Leader method=%s", method)
    return NO_ANSWER


async def _withdraw(db, call_id: str) -> bool:
    """Noch nicht abgeholt: zurücknehmen, damit der Leader ihn nicht später ausführt. ``True``, wenn zurückgenommen."""
    try:
        result = await db[COLLECTION].delete_one({"_id": call_id, "status": "pending"})
    except Exception:  # noqa: BLE001
        logger.debug("[discord-relay] Auftrag ließ sich nicht zurücknehmen", exc_info=True)
        return False
    return bool(getattr(result, "deleted_count", 0))


async def ask(runner, method: str, *args, **kwargs):
    """Für die synchronen Abfragen (Status, Server, Systemkanal, Rolle): im Leader oder ohne Wahl direkt, sonst beim
    Leader erfragt. Ein Test-Ersatz für den Bot wird einfach direkt gefragt."""
    if getattr(runner, "RELAY_CAPABLE", False) is True and forwarding(runner):
        answer = await call(method, args, kwargs)
        if answer is not NO_ANSWER:
            return answer
    result = getattr(runner, method)(*args, **kwargs)
    return await result if inspect.isawaitable(result) else result


async def execute(runner, method: str, args: list, kwargs: dict):
    """Im Leader: die echte Methode, nicht die weiterleitende Hülle (sonst ginge der Auftrag im Kreis)."""
    if method in FUNCTIONS:
        import importlib

        module_name, name = FUNCTIONS[method]
        result = getattr(importlib.import_module(module_name), name)(*args, **kwargs)
    elif method in RELAYED:
        attribute = getattr(type(runner), method)
        target = getattr(attribute, "__wrapped__", attribute)
        result = target(runner, *args, **kwargs)
    else:
        return {"ok": False, "reason": "error", "error": "unknown method"}
    if inspect.isawaitable(result):
        result = await result
    return _encode(result)


class RelayServer:
    """Läuft nur im Leader: holt Aufträge ab (ältester zuerst), je Auftrag eine eigene Aufgabe."""

    def __init__(self, db_factory, runner_factory):
        self._db_factory = db_factory
        self._runner_factory = runner_factory
        self._task: asyncio.Task | None = None
        self._jobs: set[asyncio.Task] = set()

    def running(self) -> bool:
        return bool(self._task and not self._task.done())

    def start(self) -> None:
        if not self.running():
            self._task = asyncio.create_task(self._loop(), name="discord-relay")

    async def stop(self) -> None:
        task, self._task = self._task, None
        for job in list(self._jobs):
            job.cancel()
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass  # so gewollt
            except Exception:  # noqa: BLE001 - nie das Herunterfahren aufhalten
                logger.debug("[discord-relay] Abholer endete beim Stoppen mit einem Fehler", exc_info=True)

    async def claim(self):
        fresh = datetime.now(timezone.utc) - timedelta(seconds=STALE_SECONDS)
        return await self._db_factory()[COLLECTION].find_one_and_update(
            {"status": "pending", "created_at": {"$gte": fresh}}, {"$set": {"status": "running"}}, sort=[("created_at", 1)])

    async def serve_one(self, row: dict) -> None:
        db = self._db_factory()
        try:
            result = await execute(self._runner_factory(), row.get("method") or "", row.get("args") or [], row.get("kwargs") or {})
        except Exception as exc:  # noqa: BLE001 - der Fragende bekommt eine Antwort statt einer Wartezeit
            logger.warning("[discord-relay] Auftrag fehlgeschlagen method=%s type=%s", row.get("method"), type(exc).__name__)
            result = {"ok": False, "reason": "error", "error": type(exc).__name__}
        try:
            await db[COLLECTION].update_one({"_id": row["_id"]}, {"$set": {"status": "done", "result": result}})
        except Exception as exc:  # noqa: BLE001
            logger.warning("[discord-relay] Antwort nicht gespeichert method=%s type=%s", row.get("method"), type(exc).__name__)

    async def _loop(self) -> None:
        while True:
            try:
                row = await self.claim()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - der Abholer darf nie enden
                logger.warning("[discord-relay] Abholen fehlgeschlagen type=%s", type(exc).__name__)
                row = None
            if row is None:
                await asyncio.sleep(SERVE_IDLE_SECONDS)
                continue
            job = asyncio.create_task(self.serve_one(row), name="discord-relay-call")
            self._jobs.add(job)
            job.add_done_callback(self._jobs.discard)


_server: RelayServer | None = None


async def start_server(db_factory, runner_factory) -> None:
    """Beim Gewinn der Führung (server.py ``_start_singletons``)."""
    global _server
    if not enabled():
        return
    if _server is None:
        _server = RelayServer(db_factory, runner_factory)
    _server.start()


async def stop_server() -> None:
    global _server
    server, _server = _server, None
    if server is not None:
        await server.stop()
