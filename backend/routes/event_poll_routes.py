"""Abstimmungen am Event (#2612) und Ort-Pläne A/B/C (#2613).

- ``GET  /api/events/{event}/polls`` - die Abstimmungen, wie die Seite sie der Person zeigt (auch ohne Konto; die
  Event-Seite bekommt dieselbe Liste in ``polls``).
- ``PUT  /api/events/{event}/polls/{poll}/vote`` - abstimmen oder die Stimme ändern: als Angemeldete, oder als
  Begleitperson (#2615) über das verknüpfte Konto bzw. den persönlichen Link (``access``).
- ``/api/admin/events/{event}/polls`` - anlegen, ändern, beenden, löschen; die Verwaltung sieht nur Zahlen.
  Live-Abstimmung am Event-Abend (#1670): ``audience`` beim Anlegen, ``.../polls/{poll}/open`` gibt sie frei.
- ``POST /api/admin/events/{event}/place-plan`` - auf einen anderen Ort-Plan umschalten, auf Wunsch mit Nachricht.

Logik in ``services/event_polls.py`` und ``services/event_place_plans.py``.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import get_optional_user, require_admin
from database import get_db
from services import event_place_plans, event_polls, event_site_actions, event_sites
from services.access_links import is_companion_link, validate_access_link
from services.permissions import is_confirmed_tournament_lead
from services.slug_utils import find_by_slug_or_history
from services.visibility import lead_can_see

router = APIRouter(prefix="/api/events", tags=["events"])
admin_router = APIRouter(prefix="/api/admin/events", tags=["events"])


class PollOptionIn(BaseModel):
    code: Optional[str] = Field(default=None, max_length=40)
    label: str = Field(default="", max_length=200)
    # Live-Abstimmung (#1670): die Person hinter der Antwort - sie bekommt beim Sieg das Abzeichen.
    user_id: Optional[str] = Field(default=None, max_length=80)


class PollCreate(BaseModel):
    question: str = Field(default="", max_length=400)
    options: List[PollOptionIn] = Field(default_factory=list, max_length=event_polls.OPTION_MAX + 8)
    max_choices: int = 1
    closes_at: Optional[str] = Field(default=None, max_length=40)
    results_visibility: str = Field(default="live", max_length=20)
    # Wer abstimmt (#2615): nur Angemeldete oder auch ihre Begleitpersonen.
    voters: str = Field(default="registered", max_length=30)
    # Erinnerung vor der Frist (#2618): so viele Stunden vorher, 0 = keine.
    reminder_hours: int = event_polls.REMINDER_DEFAULT_HOURS
    # Wer abstimmen darf, erfährt von der neuen Abstimmung (nicht gespeichert).
    notify: bool = False
    # Über die Pläne eines Standorts (#2636): Antworten sind seine Pläne, abstimmen darf, wer dort dabei ist.
    location_key: Optional[str] = Field(default=None, max_length=40)
    # Live-Abstimmung am Event-Abend (#1670): game_of_night, crowd_favourite oder best_action - wartet, bis die Leitung öffnet.
    audience: Optional[str] = Field(default=None, max_length=30)


class PollUpdate(BaseModel):
    question: Optional[str] = Field(default=None, max_length=400)
    options: Optional[List[PollOptionIn]] = Field(default=None, max_length=event_polls.OPTION_MAX + 8)
    max_choices: Optional[int] = None
    closes_at: Optional[str] = Field(default=None, max_length=40)
    results_visibility: Optional[str] = Field(default=None, max_length=20)
    voters: Optional[str] = Field(default=None, max_length=30)
    reminder_hours: Optional[int] = None


class SiteActionIn(BaseModel):
    """Absagen und Festlegen an einem Standort (#2636) - ``dry_run`` liefert nur die Vorschau samt vorgeschlagenem Text."""
    action: str = Field(max_length=20)
    location_key: str = Field(max_length=40)
    plan_key: Optional[str] = Field(default=None, max_length=40)
    reason: Optional[str] = Field(default=None, max_length=event_sites.REASON_MAX)
    # Der Text an die Angemeldeten - leer heißt: der vorgeschlagene.
    message: Optional[str] = Field(default=None, max_length=event_sites.MESSAGE_MAX)
    # „Angemeldete informieren?“ - bei Wegfall eines Standorts oder neuer Zeit gilt immer „ja“.
    notify: bool = False
    dry_run: bool = False
    # Der Stand, den die Vorschau zeigte: hat sich seither etwas geändert, gibt es 409.
    expected_round: Optional[int] = Field(default=None, ge=0)


class VoteIn(BaseModel):
    choices: List[str] = Field(default_factory=list, max_length=event_polls.OPTION_MAX)


class PlaceSwitchIn(BaseModel):
    key: str = Field(max_length=40)
    # Die Frage „Angemeldete informieren?“ (wie beim Verschieben) - wird nicht gespeichert.
    notify: bool = False
    # Der Plan, den die Verwaltung beim Klick aktiv sah: hat inzwischen jemand anderer umgeschaltet, gibt es 409.
    expected: Optional[str] = Field(default=None, max_length=40)


def _raise(exc: Exception) -> None:
    status = getattr(exc, "status", 400)
    raise HTTPException(status_code=status, detail=getattr(exc, "detail", str(exc))) from exc


async def _event(event_id: str) -> dict:
    event, _ = await find_by_slug_or_history(get_db().events, event_id, {"_id": 0})
    if not event:
        raise HTTPException(status_code=404, detail="Event nicht gefunden")
    return event


async def _visible_event(event_id: str, user: dict | None, access: str | None) -> tuple[dict, dict | None]:
    """Das Event, wie die Event-Seite es der Person zeigt - Entwurf und Sichtbarkeit wie dort; dazu der gültige
    Zugangslink (ein Begleit-Link gibt das Stimmrecht der Begleitung, #2615)."""
    event = await _event(event_id)
    link = await validate_access_link(get_db(), access, "event", event["id"], user, "view")
    has_access = bool(link)
    if event.get("status") == "draft" and not (is_confirmed_tournament_lead(user) or has_access):
        raise HTTPException(status_code=404, detail="Event nicht gefunden")
    if not has_access and not await lead_can_see(user, event.get("visibility") or "public"):
        raise HTTPException(status_code=403, detail="Event ist nicht sichtbar.")
    return event, link


# ---------------------------------------------------------------- Abstimmen

@router.get("/{event_id}/polls")
async def list_polls(event_id: str, access: str | None = None, user: dict | None = Depends(get_optional_user)):
    event, link = await _visible_event(event_id, user, access)
    return {"polls": await event_polls.polls_for_event(get_db(), event, user, link)}


@router.put("/{event_id}/polls/{poll_id}/vote")
async def vote(event_id: str, poll_id: str, body: VoteIn, access: str | None = None, me: dict | None = Depends(get_optional_user)):
    """Ohne Konto nur mit dem persönlichen Link einer Begleitung - sonst 401 wie bisher."""
    if not me and not access:
        raise HTTPException(status_code=401, detail="Bitte melde dich an.")
    event, link = await _visible_event(event_id, me, access)
    if not me and not is_companion_link(link):
        raise HTTPException(status_code=401, detail="Bitte melde dich an.")
    try:
        return await event_polls.cast(get_db(), event, poll_id, me, body.choices, link=link)
    except event_polls.PollError as exc:
        _raise(exc)


# ---------------------------------------------------------------- Verwaltung

@admin_router.get("/{event_id}/polls")
async def admin_list_polls(event_id: str, me: dict = Depends(require_admin())):
    return await event_polls.admin_polls(get_db(), await _event(event_id))


@admin_router.post("/{event_id}/polls")
async def admin_create_poll(event_id: str, body: PollCreate, me: dict = Depends(require_admin())):
    raw = body.model_dump()
    notify = bool(raw.pop("notify", False))
    try:
        return await event_polls.create_poll(get_db(), await _event(event_id), raw, me, notify=notify)
    except event_polls.PollError as exc:
        _raise(exc)


@admin_router.patch("/{event_id}/polls/{poll_id}")
async def admin_update_poll(event_id: str, poll_id: str, body: PollUpdate, me: dict = Depends(require_admin())):
    try:
        return await event_polls.update_poll(get_db(), await _event(event_id), poll_id, body.model_dump(exclude_unset=True), me)
    except event_polls.PollError as exc:
        _raise(exc)


@admin_router.post("/{event_id}/polls/{poll_id}/open")
async def admin_open_poll(event_id: str, poll_id: str, me: dict = Depends(require_admin())):
    try:
        return await event_polls.open_poll(get_db(), await _event(event_id), poll_id, me)
    except event_polls.PollError as exc:
        _raise(exc)


@admin_router.post("/{event_id}/polls/{poll_id}/close")
async def admin_close_poll(event_id: str, poll_id: str, me: dict = Depends(require_admin())):
    try:
        return await event_polls.close_poll(get_db(), await _event(event_id), poll_id, me)
    except event_polls.PollError as exc:
        _raise(exc)


@admin_router.delete("/{event_id}/polls/{poll_id}")
async def admin_delete_poll(event_id: str, poll_id: str, me: dict = Depends(require_admin())):
    try:
        return await event_polls.delete_poll(get_db(), await _event(event_id), poll_id, me)
    except event_polls.PollError as exc:
        _raise(exc)


# ---------------------------------------------------------------- Ort-Pläne

@admin_router.post("/{event_id}/place-plan")
async def admin_switch_place_plan(event_id: str, body: PlaceSwitchIn, me: dict = Depends(require_admin())):
    try:
        return await event_place_plans.switch(get_db(), await _event(event_id), body.key, me, notify=body.notify,
                                              expected=body.expected)
    except event_place_plans.PlanError as exc:
        _raise(exc)


# ---------------------------------------------------------------- Standorte mit Plänen (#2636)

@admin_router.post("/{event_id}/sites/action")
async def admin_site_action(event_id: str, body: SiteActionIn, me: dict = Depends(require_admin())):
    """Plan absagen, Absage zurücknehmen, Plan festlegen, Standort absagen, Standort findet doch statt - mit Vorschau
    (``dry_run``) und Nachricht. Antwort: der neue Ablauf (``sites``) und wer informiert wurde."""
    db = get_db()
    try:
        result = await event_site_actions.run(db, await _event(event_id), body.model_dump(), me)
    except event_sites.SiteError as exc:
        _raise(exc)
    if result.get("preview"):
        return result
    event = result.pop("event")
    result["sites"] = event_sites.site_views(event)
    result["site_round"] = int(event.get("site_round") or 0)
    result["start_date"], result["end_date"], result["door_time"] = event.get("start_date"), event.get("end_date"), event.get("door_time")
    return result
