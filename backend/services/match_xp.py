"""Spiel-XP für den Löwen-Rang (#1669): ``match_played`` und ``match_won`` aus jeder Ergebnis-Meldung, und ihre Rücknahme,
wenn ein Ergebnis nicht mehr gilt. Ein Blatt-Modul - es importiert nur ``xp`` und die Regeln, wer gespielt hat; so
ruft ``match_notifications`` es ohne Import-Kreis über ``badges`` auf."""
from __future__ import annotations

import asyncio
import logging

from services import xp
from services.match_audience import playing_ids, teams_by_id
from services.match_winner import is_real_match, match_winner_id, no_show_ids

logger = logging.getLogger("tls.match_xp")

# Gleichzeitige Gutschriften je Ergebnis-Meldung: eine Battle-Royale-Lobby hat über 100 Plätze, und jede Gutschrift
# braucht einige Abrufe - der Reihe nach verzögerte das die Meldung spürbar.
MATCH_XP_PARALLEL = 8
MATCH_XP_SOURCES = ("match_played", "match_won")


async def match_xp_for_result(db, match: dict, registrations: list[dict]) -> None:
    """XP für ein bestätigtes Spiel (#1669) - aufgerufen mit jeder Ergebnis-Meldung (``match_notifications``), im Turnier
    wie in der Liga-Staffel. Was als Spiel zählt, regelt ``services.match_winner`` wie bei den Spiel-Erfolgen: kein
    Freilos, wer nicht angetreten ist, bekommt nichts, ein Unentschieden ist kein Sieg. Je Person und Spiel einmal (der
    Bezug ist das Spiel). Nach einer Korrektur stimmt der Stand wieder: wer den Sieg verlor oder doch nicht antrat,
    gibt diese XP zurück. Die Personen laufen nebeneinander (``MATCH_XP_PARALLEL``), jede für sich der Reihe nach."""
    match_id = str(match.get("id") or "")
    if not match_id or not is_real_match(match):
        return
    absent, winner = no_show_ids(match), match_winner_id(match)
    teams = await teams_by_id(db, registrations)
    # Je Person ein Stand: gespielt hat, wer auf einem angetretenen Platz steht, gewonnen, wer auf dem Siegerplatz steht.
    present: set[str] = set()
    winners: set[str] = set()
    everyone: set[str] = set()
    for reg in registrations:
        reg_id = str(reg.get("id") or "")
        if not reg_id:
            continue
        users = playing_ids(reg, teams.get(reg.get("team_id") or ""))
        everyone |= users
        if reg_id not in absent:
            present |= users
            if reg_id == winner:
                winners |= users
    gate = asyncio.Semaphore(MATCH_XP_PARALLEL)

    async def one(user_id: str) -> None:
        async with gate:
            try:
                if user_id not in present:
                    for source in MATCH_XP_SOURCES:
                        await xp.revoke(user_id, source, match_id)
                    return
                await xp.grant(user_id, "match_played", match_id)
                if user_id in winners:
                    await xp.grant(user_id, "match_won", match_id)
                else:
                    await xp.revoke(user_id, "match_won", match_id)
            except Exception:  # noqa: BLE001 - XP halten kein Ergebnis auf
                logger.debug("match xp failed", exc_info=True)

    await asyncio.gather(*(one(user_id) for user_id in sorted(everyone)))


async def revoke_match_xp(db, match_id: str | None) -> int:
    """Ein Ergebnis gilt nicht mehr (Rückgängig, ein Folgespiel nach einer Korrektur zurückgesetzt): alle Spiel- und
    Sieg-XP dieses Spiels gehen zurück - nach Bezug, also genau bei denen, die sie bekamen, auch wer nicht mehr im Kader
    steht. Fällt damit eine Wochen-Aufgabe unter ihr Ziel, gehen deren Extra-XP mit (``xp.revoke``). Kommt das Spiel
    später wieder zu einem Ergebnis, gibt es die XP erneut. Gibt die Zahl der zurückgenommenen Gutschriften zurück."""
    if not match_id:
        return 0
    rows = await db.xp_events.find({"ref": str(match_id), "source": {"$in": list(MATCH_XP_SOURCES)}},
                                   {"_id": 0, "user_id": 1, "source": 1}).to_list(5000)
    removed = 0
    for row in rows:
        try:
            if await xp.revoke(row["user_id"], row["source"], str(match_id)):
                removed += 1
        except Exception:  # noqa: BLE001 - XP halten keine Rücknahme auf
            logger.debug("match xp revoke failed", exc_info=True)
    return removed
