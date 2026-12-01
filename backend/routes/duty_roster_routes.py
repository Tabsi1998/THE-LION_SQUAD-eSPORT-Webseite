"""Dienstplan für Helfer (#2635, Stufe 1).

- ``/api/admin/events/{event}/duty...`` - die Seite der Leitung am Event: Plan lesen, Vorgaben, Bereiche, Dienst- und Pausenblöcke,
  „Dienstplan geprüft“ und Veröffentlichen. Turnierleitung oder Vereinsverwaltung, beide mit Zwei-Faktor. Jede Änderung nennt den
  gelesenen Stand (``version``) - ist er veraltet, kommt 409. Die Antwort ist immer der ganze neue Stand.
- ``GET /api/admin/duty-rosters`` - Überblick der Events mit dem Stand ihres Dienstplans (dieselben Bereiche).
- ``GET /api/events/{event}/dienst`` - „Mein Dienst“: nur für Eingeteilte eines veröffentlichten Plans, auch bei vereinsinternen
  Events und Unter-Events (der Dienst-Weg prüft selbst, die Event-Seite bleibt, wie sie ist). Alle anderen: 404.

Logik in ``services/duty_roster.py`` (Zeiten ``duty_time.py``, Prüfungen ``duty_checks.py``).
"""
from __future__ import annotations

from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from auth import get_optional_user, require_area
from database import get_db
from services import duty_roster
from services.slug_utils import find_by_slug_or_history

router = APIRouter(prefix="/api/events", tags=["events"])
admin_router = APIRouter(prefix="/api/admin/events", tags=["events"])
overview_router = APIRouter(prefix="/api/admin/duty-rosters", tags=["events"])


def require_roster_lead():
    """Einteilen dürfen Turnierleitung und Vereinsverwaltung (Bauplan #2635) - mit bestätigter Zwei-Faktor-Anmeldung."""
    return require_area("tournaments", "club")


class StaffingIn(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64)
    event_day: str = Field(max_length=10)
    start: str = Field(max_length=5)
    end: str = Field(max_length=5)
    min: int = Field(default=0, ge=0, le=99)
    want: int = Field(default=0, ge=0, le=99)


class AreaIn(BaseModel):
    version: int = Field(ge=0)
    name: str = Field(max_length=duty_roster.NAME_MAX)
    description: Optional[str] = Field(default=None, max_length=duty_roster.DESCRIPTION_MAX)
    tasks: List[str] = Field(default_factory=list, max_length=duty_roster.TASKS_MAX + 10)
    location_key: Optional[str] = Field(default=None, max_length=40)
    place: Optional[str] = Field(default=None, max_length=duty_roster.PLACE_MAX)
    contact_user_id: Optional[str] = Field(default=None, max_length=64)
    contact_phone: Optional[str] = Field(default=None, max_length=duty_roster.PHONE_MAX)
    color: Optional[str] = Field(default=None, max_length=7)
    staffing: List[StaffingIn] = Field(default_factory=list, max_length=duty_roster.STAFFING_MAX + 4)


class AreaUpdate(BaseModel):
    version: int = Field(ge=0)
    name: Optional[str] = Field(default=None, max_length=duty_roster.NAME_MAX)
    description: Optional[str] = Field(default=None, max_length=duty_roster.DESCRIPTION_MAX)
    tasks: Optional[List[str]] = Field(default=None, max_length=duty_roster.TASKS_MAX + 10)
    location_key: Optional[str] = Field(default=None, max_length=40)
    place: Optional[str] = Field(default=None, max_length=duty_roster.PLACE_MAX)
    contact_user_id: Optional[str] = Field(default=None, max_length=64)
    contact_phone: Optional[str] = Field(default=None, max_length=duty_roster.PHONE_MAX)
    color: Optional[str] = Field(default=None, max_length=7)
    staffing: Optional[List[StaffingIn]] = Field(default=None, max_length=duty_roster.STAFFING_MAX + 4)


class MoveIn(BaseModel):
    version: int = Field(ge=0)
    direction: Literal["up", "down"]


class ShiftIn(BaseModel):
    version: int = Field(ge=0)
    user_id: str = Field(min_length=1, max_length=64)
    area_id: str = Field(min_length=1, max_length=64)
    kind: Literal["duty", "break"] = "duty"
    event_day: str = Field(max_length=10)
    start: str = Field(max_length=5)
    end: str = Field(max_length=5)


class ShiftUpdate(BaseModel):
    version: int = Field(ge=0)
    user_id: Optional[str] = Field(default=None, max_length=64)
    area_id: Optional[str] = Field(default=None, max_length=64)
    kind: Optional[Literal["duty", "break"]] = None
    event_day: Optional[str] = Field(default=None, max_length=10)
    start: Optional[str] = Field(default=None, max_length=5)
    end: Optional[str] = Field(default=None, max_length=5)


class RulesIn(BaseModel):
    """Die Grenzen prüft services/duty_roster.update_rules - mit dem Namen des Feldes in der Meldung (Review #2635)."""
    version: int = Field(ge=0)
    break_minutes: Optional[int] = Field(default=None, ge=-100000, le=100000)
    break_after_minutes: Optional[int] = Field(default=None, ge=-100000, le=100000)
    max_block_minutes: Optional[int] = Field(default=None, ge=-100000, le=100000)
    rest_minutes: Optional[int] = Field(default=None, ge=-100000, le=100000)
    grid_minutes: Optional[int] = Field(default=None, ge=-100000, le=100000)
    # Aufbau- und Abbau-Tage vor bzw. nach dem Event (0–3).
    setup_days: Optional[int] = Field(default=None, ge=-100000, le=100000)
    teardown_days: Optional[int] = Field(default=None, ge=-100000, le=100000)


class VersionIn(BaseModel):
    version: int = Field(ge=0)


def _raise(exc: duty_roster.DutyError) -> None:
    raise HTTPException(status_code=exc.status, detail=exc.detail) from exc


async def _event(event_id: str) -> dict:
    event, _ = await find_by_slug_or_history(get_db().events, event_id, {"_id": 0})
    if not event:
        raise HTTPException(status_code=404, detail="Event nicht gefunden")
    return event


async def _after(event: dict, action) -> dict:
    """Eine Änderung ausführen und den ganzen neuen Stand zurückgeben."""
    db = get_db()
    try:
        await action(db)
    except duty_roster.DutyError as exc:
        _raise(exc)
    return await duty_roster.admin_view(db, event)


# ---------------------------------------------------------------- Leitung

@overview_router.get("")
async def roster_overview(limit: int = Query(duty_roster.OVERVIEW_PAGE, ge=1, le=duty_roster.OVERVIEW_MAX),
                          me: dict = Depends(require_roster_lead())):
    """Kommende Events zuerst, vergangene (letzte 30 Tage) zuletzt; ``more``: „Mehr laden“ bringt noch etwas."""
    return await duty_roster.overview(get_db(), limit=limit)


@admin_router.get("/{event_id}/duty")
async def roster_view(event_id: str, me: dict = Depends(require_roster_lead())):
    return await duty_roster.admin_view(get_db(), await _event(event_id))


@admin_router.put("/{event_id}/duty/rules")
async def roster_rules(event_id: str, body: RulesIn, me: dict = Depends(require_roster_lead())):
    event = await _event(event_id)
    raw = body.model_dump(exclude={"version"}, exclude_none=True)
    return await _after(event, lambda db: duty_roster.update_rules(db, event, raw, body.version, me))


@admin_router.post("/{event_id}/duty/areas")
async def roster_area_create(event_id: str, body: AreaIn, me: dict = Depends(require_roster_lead())):
    event = await _event(event_id)
    raw = body.model_dump(exclude={"version"})
    return await _after(event, lambda db: duty_roster.create_area(db, event, raw, body.version, me))


@admin_router.patch("/{event_id}/duty/areas/{area_id}")
async def roster_area_update(event_id: str, area_id: str, body: AreaUpdate, me: dict = Depends(require_roster_lead())):
    event = await _event(event_id)
    raw = body.model_dump(exclude={"version"}, exclude_unset=True)
    return await _after(event, lambda db: duty_roster.update_area(db, event, area_id, raw, body.version, me))


@admin_router.post("/{event_id}/duty/areas/{area_id}/move")
async def roster_area_move(event_id: str, area_id: str, body: MoveIn, me: dict = Depends(require_roster_lead())):
    event = await _event(event_id)
    step = 1 if body.direction == "down" else -1
    return await _after(event, lambda db: duty_roster.move_area(db, event, area_id, step, body.version, me))


@admin_router.delete("/{event_id}/duty/areas/{area_id}")
async def roster_area_delete(event_id: str, area_id: str, version: int = Query(..., ge=0), me: dict = Depends(require_roster_lead())):
    event = await _event(event_id)
    return await _after(event, lambda db: duty_roster.delete_area(db, event, area_id, version, me))


@admin_router.post("/{event_id}/duty/shifts")
async def roster_shift_create(event_id: str, body: ShiftIn, me: dict = Depends(require_roster_lead())):
    event = await _event(event_id)
    raw = body.model_dump(exclude={"version"})
    return await _after(event, lambda db: duty_roster.save_shift(db, event, raw, body.version, me))


@admin_router.patch("/{event_id}/duty/shifts/{shift_id}")
async def roster_shift_update(event_id: str, shift_id: str, body: ShiftUpdate, me: dict = Depends(require_roster_lead())):
    event = await _event(event_id)
    raw = body.model_dump(exclude={"version"}, exclude_unset=True)
    return await _after(event, lambda db: duty_roster.save_shift(db, event, raw, body.version, me, shift_id))


@admin_router.delete("/{event_id}/duty/shifts/{shift_id}")
async def roster_shift_delete(event_id: str, shift_id: str, version: int = Query(..., ge=0), me: dict = Depends(require_roster_lead())):
    event = await _event(event_id)
    return await _after(event, lambda db: duty_roster.delete_shift(db, event, shift_id, version, me))


@admin_router.post("/{event_id}/duty/schedule-checked")
async def roster_schedule_checked(event_id: str, body: VersionIn, me: dict = Depends(require_roster_lead())):
    event = await _event(event_id)
    return await _after(event, lambda db: duty_roster.mark_schedule_checked(db, event, body.version, me))


@admin_router.post("/{event_id}/duty/publish")
async def roster_publish(event_id: str, body: VersionIn, me: dict = Depends(require_roster_lead())):
    """Veröffentlichen bzw. „Änderungen veröffentlichen“. Antwort: der neue Stand und wer benachrichtigt wurde (``sent``)."""
    db = get_db()
    event = await _event(event_id)
    try:
        sent = await duty_roster.publish(db, event, body.version, me)
    except duty_roster.DutyError as exc:
        _raise(exc)
    return {**await duty_roster.admin_view(db, event), "sent": sent}


# ---------------------------------------------------------------- Eingeteilte

@router.get("/{event_id}/dienst")
async def my_duty(event_id: str, user: dict | None = Depends(get_optional_user)):
    """„Mein Dienst“ - Gäste und nicht Eingeteilte bekommen 404, als gäbe es keinen Plan."""
    db = get_db()
    event, _ = await find_by_slug_or_history(db.events, event_id, {"_id": 0})
    if not event:
        raise HTTPException(status_code=404, detail="Nicht gefunden")
    try:
        return await duty_roster.my_view(db, event, user)
    except duty_roster.DutyError as exc:
        _raise(exc)
