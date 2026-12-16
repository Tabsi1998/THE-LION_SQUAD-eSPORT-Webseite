"""Löwen-Sprung (#3018): Rundenstart und Rundenende des Mini-Spiels auf der 404-Seite - nur für Angemeldete.

- ``POST /api/spiel/loewen-sprung/start``: ein Startzeichen für die nächste Runde (services/loewen_sprung.py).
- ``POST /api/spiel/loewen-sprung/ende``: Punkte, Münzen und Spieldauer der Runde samt Startzeichen. Ist die Runde
  plausibel und hat sie mindestens ``THRESHOLD`` Punkte, zählt sie für „Verirrt, aber flink“ und der Server wertet gleich
  aus (``newly_awarded``, damit die Seite feiern kann). Eine unplausible Runde bekommt 422.

Beide mit Rate-Limit je Konto. Gespeichert wird nur das Signal - keine Punkte, keine Runden.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from auth import get_current_user
from services import loewen_sprung as game
from services.log_safe import log_safe
from services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/api/spiel/loewen-sprung", tags=["spiel"])
logger = logging.getLogger("tls.spiel")


class RoundEnd(BaseModel):
    token: str = Field(min_length=3, max_length=80)
    score: int = Field(ge=0, le=10_000_000)
    coins: int = Field(ge=0, le=1_000_000)
    # Spieldauer in Sekunden, ohne Pausen - so wie das Spiel sie zählt.
    seconds: float = Field(ge=0, le=game.MAX_RUN_SECONDS)


@router.post("/start")
async def round_start(request: Request, me: dict = Depends(get_current_user)):
    # Eine Runde kann nach zwei Sekunden vorbei sein - großzügig, aber gedeckelt.
    await enforce_rate_limit(request, "loewen_sprung_start", 40, 60, subject=me["id"])
    return {"token": game.start_token(me["id"]), "threshold": game.THRESHOLD}


@router.post("/ende")
async def round_end(body: RoundEnd, request: Request, me: dict = Depends(get_current_user)):
    await enforce_rate_limit(request, "loewen_sprung_ende", 40, 60, subject=me["id"])
    elapsed = game.elapsed_seconds(me["id"], body.token)
    problem = "zeichen" if elapsed is None else game.plausible(body.score, body.coins, body.seconds, elapsed)
    if problem:
        logger.info("[spiel] round not counted for %s: %s", log_safe(me["id"]), problem)
        raise HTTPException(422, "Diese Runde lässt sich nicht werten.")
    if body.score < game.THRESHOLD:
        return {"counted": False, "threshold": game.THRESHOLD, "newly_awarded": 0}
    counted = await game.record_run(me["id"])
    newly = 0
    if counted:
        # Gleich auswerten, damit die Seite den Erfolg feiern kann - nur laut Vergebenes zählt (#2340). Geht das schief,
        # holt es die Warteschlange nach.
        try:
            from badges import evaluate_user_progress
            from services.achievement_core import loud_awards

            with loud_awards() as loud:
                await evaluate_user_progress(me["id"], {"signal"}, legacy=False)
            newly = len(loud)
        except Exception:  # noqa: BLE001 - die Runde ist gezählt; ausgewertet wird dann über die Warteschlange
            logger.warning("[spiel] evaluation failed for %s", log_safe(me["id"]), exc_info=True)
            from services.achievement_queue import request_evaluation

            await request_evaluation([me["id"]], "loewen_sprung", sources={"signal"})
    return {"counted": counted, "threshold": game.THRESHOLD, "newly_awarded": newly}
