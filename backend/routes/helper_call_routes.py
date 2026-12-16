"""Helfer-Aufruf (#1197) für den Vorstand - Bereich „Verein“ (Vorstandsposten, Freigabe oder Club-Admin).

- ``GET  /api/membership/helper-calls``             kommende Veranstaltungen mit offenen Schichten (Vereinsmodul) bzw. Lücken im
  Dienstplan (Events der Website, ``source: plan``), ob heute schon gerufen
- ``POST /api/membership/helper-calls/{event_id}``  „Aufruf senden“ - eine Zahl an alle Mitglieder (Vereinsmodul), die Kennung eines
  Events mit Dienstplan an alle Konten, die es sehen; höchstens einmal je Event und Tag
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Path

from auth import require_area
from database import get_db
from services import helper_calls

router = APIRouter(prefix="/api/membership/helper-calls", tags=["membership"])


@router.get("")
async def helper_call_overview(me: dict = Depends(require_area("club"))):
    return await helper_calls.board_view(get_db(), me)


@router.post("/{event_id}")
async def send_helper_call(event_id: str = Path(min_length=1, max_length=64), me: dict = Depends(require_area("club"))):
    return await helper_calls.send_call(get_db(), me, event_id)
