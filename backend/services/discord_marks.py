"""Discord-Vormerkungen über Prozesse hinweg (#1803, Teil 4).

Wer etwas ändert, merkt Einbettungen (``discord_embed_queue``) und Brackets (``discord_bracket_state``) im Speicher vor;
abgearbeitet wird das vom Minuten-Job - und der läuft nur im Leader. Eine Vormerkung aus einem anderen Prozess
landet deshalb zusätzlich in der Sammlung ``discord_refresh_marks``; der Job holt sie vor jedem Lauf ab (``pull``) und
trägt sie in den eigenen Speicher ein. Ohne Wahl (ein Prozess, Tests) und im Leader bleibt alles im Speicher wie bisher.

Ein Blatt: importiert nur ``services.leader`` - die beiden Vormerk-Module bleiben Blätter.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

logger = logging.getLogger("tls.discord.marks")

COLLECTION = "discord_refresh_marks"
KEEP_HOURS = 24
_pending_writes: set[asyncio.Task] = set()


def remote() -> bool:
    """Muss die Vormerkung zum Leader? Nur mit laufender Wahl in einem Prozess, der nicht führt."""
    from services import leader

    election = leader.current()
    return election is not None and election.running() and not election.is_leader


def _db():
    from database import get_db

    return get_db()


async def _write(update: dict, mark_id: str) -> None:
    expires = datetime.now(timezone.utc) + timedelta(hours=KEEP_HOURS)
    try:
        await _db()[COLLECTION].update_one({"_id": mark_id}, {**update, "$set": {**update.get("$set", {}), "expires_at": expires}},
                                           upsert=True)
    except Exception as exc:  # noqa: BLE001 - spätestens der volle Abgleich alle zehn Minuten holt es nach
        logger.warning("[discord-marks] Vormerkung nicht gespeichert type=%s", type(exc).__name__)


def _spawn(update: dict, mark_id: str) -> None:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return  # außerhalb einer Anfrage (Werkzeug): nur im Speicher
    task = loop.create_task(_write(update, mark_id), name="discord-mark")
    _pending_writes.add(task)
    task.add_done_callback(_pending_writes.discard)


def share_embed(kinds: set[str]) -> None:
    """Einbettungen für den Leader vormerken."""
    if kinds and remote():
        for kind in kinds:
            _spawn({"$set": {"type": "embed", "kind": kind}}, f"embed:{kind}")


def share_bracket(tournament_id: str, *, final: bool, revise: bool) -> None:
    """Ein Bracket für den Leader vormerken - ``final`` und ``revise`` bleiben gesetzt, wenn sie einmal kamen."""
    if not tournament_id or not remote():
        return
    flags = {"type": "bracket", "tournament_id": tournament_id}
    if final:
        flags["final"] = True
    if revise:
        flags["revise"] = True
    _spawn({"$set": flags}, f"bracket:{tournament_id}")


async def flush() -> None:
    """Für Tests: warten, bis alle Vormerkungen geschrieben sind."""
    while _pending_writes:
        await asyncio.gather(*list(_pending_writes), return_exceptions=True)


async def pull(db, on_embed, on_bracket, *, limit: int = 500) -> int:
    """Im Leader vor dem Lauf: Vormerkungen abholen (einzeln entnommen - keine geht zwischen Lesen und Löschen verloren)."""
    taken = 0
    while taken < limit:
        row = await db[COLLECTION].find_one_and_delete({})
        if row is None:
            break
        taken += 1
        if row.get("type") == "embed" and row.get("kind"):
            on_embed(row["kind"])
        elif row.get("type") == "bracket" and row.get("tournament_id"):
            on_bracket(row["tournament_id"], final=bool(row.get("final")), revise=bool(row.get("revise")))
    return taken
