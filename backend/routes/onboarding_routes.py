"""Rundgang für neue Konten (#2690) - Zustand und Schritte der eigenen Führung, Regeln in ``services/onboarding.py``.

- ``GET /api/users/me/onboarding``: von selbst zeigen (``auto``)? Hinweis in Mein Bereich (``hint``)? Dazu die Zeitpunkte.
- ``POST /api/users/me/onboarding/seen``: der Rundgang ist erschienen - von selbst kommt er nicht mehr.
- ``POST /api/users/me/onboarding/hint/close``: der Hinweis „Kurzer Rundgang?“ ist weggeklickt.
- ``POST /api/users/me/onboarding/complete``: bis zum Ende durchgegangen. Beim ersten Mal setzt der Server das Signal für
  den Erfolg „Rundgang“ und wertet gleich aus (``newly_awarded``, damit die Seite feiern kann). Überspringen ruft das nie.
  Nur nach ``seen`` und frühestens ``MIN_TOUR_SECONDS`` danach (sonst 409).

Alles nur für die angemeldete Person selbst - fremde Konten gibt es hier nicht.
"""
from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from auth import get_current_user
from database import get_db
from services import onboarding
from services.log_safe import log_safe
from services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/api/users/me/onboarding", tags=["onboarding"])
logger = logging.getLogger("tls.onboarding")


class FinishBody(BaseModel):
    # Die Schritte, die die Seite gezeigt hat - fertig ist der Rundgang erst mit allen. Höchstens zwölf kurze Einträge,
    # nur bekannte Schlüssel zählen (Review N1).
    steps: list[Annotated[str, Field(max_length=onboarding.MAX_STEP_LENGTH)]] = Field(min_length=1, max_length=onboarding.MAX_STEP_ENTRIES)


@router.get("")
async def onboarding_state(me: dict = Depends(get_current_user)):
    return onboarding.view(await onboarding.load(get_db(), me["id"]))


@router.post("/seen")
async def onboarding_seen(request: Request, me: dict = Depends(get_current_user)):
    await enforce_rate_limit(request, "onboarding_seen", 20, 60, subject=me["id"])
    return await onboarding.mark_seen(get_db(), me["id"])


@router.post("/hint/close")
async def onboarding_hint_close(request: Request, me: dict = Depends(get_current_user)):
    await enforce_rate_limit(request, "onboarding_hint", 20, 60, subject=me["id"])
    return await onboarding.close_hint(get_db(), me["id"])


@router.post("/complete")
async def onboarding_complete(body: FinishBody, request: Request, me: dict = Depends(get_current_user)):
    await enforce_rate_limit(request, "onboarding_complete", 10, 60, subject=me["id"])
    if not onboarding.all_steps_seen(body.steps):
        raise HTTPException(400, "Der Rundgang ist noch nicht zu Ende.")
    db = get_db()
    # Erst nach dem Erscheinen und nicht gleich danach (Review N1) - ein Aufruf ohne Rundgang zählt nicht.
    if not onboarding.ready_to_finish(await onboarding.load(db, me["id"])):
        raise HTTPException(409, "Der Rundgang ist noch nicht zu Ende.")
    first = await onboarding.finish_tour(db, me["id"])
    newly = 0
    if first:
        # Gleich auswerten, damit die Seite den Erfolg „Rundgang“ feiern kann - nur laut Vergebenes zählt (#2340). Geht das
        # schief, holt es die Warteschlange nach.
        try:
            from badges import evaluate_user_progress
            from services.achievement_core import loud_awards

            with loud_awards() as loud:
                await evaluate_user_progress(me["id"], {"signal"}, legacy=False)
            newly = len(loud)
        except Exception:  # noqa: BLE001 - der Abschluss steht; ausgewertet wird dann über die Warteschlange
            logger.warning("[onboarding] evaluation failed for %s", log_safe(me["id"]), exc_info=True)
            from services.achievement_queue import request_evaluation

            await request_evaluation([me["id"]], "onboarding", sources={"signal"})
    state = onboarding.view(await onboarding.load(db, me["id"]))
    return {**state, "completed": True, "first": first, "newly_awarded": newly}
