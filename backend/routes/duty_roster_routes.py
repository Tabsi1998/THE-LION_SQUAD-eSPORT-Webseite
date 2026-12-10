"""Dienstplan für Helfer (#2635, Stufe 1).

- ``/api/admin/events/{event}/duty...`` - die Seite der Leitung am Event: Plan lesen, Vorgaben, Bereiche, Dienst- und Pausenblöcke,
  „Dienstplan geprüft“ und Veröffentlichen. Turnierleitung oder Vereinsverwaltung, beide mit Zwei-Faktor. Jede Änderung nennt den
  gelesenen Stand (``version``) - ist er veraltet, kommt 409. Die Antwort ist immer der ganze neue Stand.
- ``GET /api/admin/duty-rosters`` - Überblick der Events mit dem Stand ihres Dienstplans (dieselben Bereiche).
- ``GET /api/events/{event}/dienst`` - „Mein Dienst“: nur für Eingeteilte eines veröffentlichten Plans, auch bei vereinsinternen
  Events und Unter-Events (der Dienst-Weg prüft selbst, die Event-Seite bleibt, wie sie ist). Alle anderen: 404.

Stufe 2:

- ``POST /api/events/{event}/dienst/wuensche`` (Wunsch zu einem eigenen Block), ``…/wuensche/{id}/zurueckziehen`` und
  ``…/wuensche/{id}/antwort`` (Zusage beim Tausch) - angemeldet; die Antwort ist „Mein Dienst“ neu.
- ``POST /api/admin/events/{event}/duty/requests/{id}/approve|reject`` - die Leitung entscheidet; ``…/duty/break-suggestions``
  übernimmt Pausen-Vorschläge; ``GET …/duty/print`` liefert den Druck (Telefon nur mit ``phone=true``).
- ``/api/admin/duty-templates`` - Vorlagen für Bereiche (lesen, speichern, löschen).

Schichten (#2718):

- ``PUT /api/admin/events/{event}/duty/shift-defs`` - die Schichten des Events (ganze Liste); geänderte Zeiten ziehen die Blöcke mit.
- ``POST /api/admin/events/{event}/duty/shifts/bulk`` - mehrere Blöcke auf einmal (Schicht-Raster, Mehrfachauswahl), alles oder nichts.
- ``POST …/duty/shift-wishes`` (abfragen), ``…/shift-wishes/close`` (beenden), ``GET …/duty/wish-sources`` (frühere Pläne zum Einladen).
- ``/api/admin/duty-shift-sets`` - Schicht-Sätze als Vorlage (lesen, speichern, löschen).
- ``GET``/``PUT /api/events/{event}/dienst/schicht-wuensche`` - die eingeladene Person sieht und gibt ihre Wünsche ab (sonst 404).

Stufe 4, Teil 1:

- ``POST /api/admin/events/{event}/duty/done`` - nach Beginn eines Dienstes „geleistet“ (mit Minuten) bzw. „nicht erschienen“
  erfassen oder zurücksetzen; mehrere auf einmal, alles oder nichts. Keine neue Fassung, keine Nachricht.

Stufe 4, Teil 3:

- ``GET``/``POST /api/events/{event}/dienst/geleistet`` - die Ansprechperson eines Bereichs sieht und erfasst die begonnenen Dienste
  dort (nie die eigenen); alle anderen bekommen 404.

Stufe 4, Teil 5:

- ``PUT /api/admin/events/{event}/duty/tv`` - den TV „Wer ist gerade wo“ ein- oder ausschalten (erst nach dem Veröffentlichen). Die
  Tafel selbst liest ``GET /api/events/{event}/display/dienst?key=…`` (``routes/event_display_routes.py``, ``services/duty_tv.py``).

Logik in ``services/duty_roster.py`` (Zeiten ``duty_time.py``, Prüfungen ``duty_checks.py``), Wünsche ``duty_requests.py``,
Pausen-Vorschlag ``duty_breaks.py``, Vorlagen ``duty_templates.py``, Schichten ``duty_shift_defs.py`` und ``duty_shift_sets.py``,
Schicht-Wünsche ``duty_shift_wishes.py``.
"""
from __future__ import annotations

from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from auth import get_current_user, get_optional_user, require_area
from database import get_db
from services import duty_done, duty_requests, duty_roster, duty_shift_defs, duty_shift_sets, duty_shift_wishes, duty_templates
from services.rate_limit import enforce_rate_limit
from services.slug_utils import find_by_slug_or_history

router = APIRouter(prefix="/api/events", tags=["events"])
admin_router = APIRouter(prefix="/api/admin/events", tags=["events"])
overview_router = APIRouter(prefix="/api/admin/duty-rosters", tags=["events"])
template_router = APIRouter(prefix="/api/admin/duty-templates", tags=["events"])
shift_set_router = APIRouter(prefix="/api/admin/duty-shift-sets", tags=["events"])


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


class OverrideIn(BaseModel):
    """Eigene Zeiten einer Schicht in einem Bereich - oder ``off``: gilt hier nicht (#2718)."""
    shift_id: str = Field(min_length=1, max_length=64)
    off: bool = False
    start: Optional[str] = Field(default=None, max_length=5)
    end: Optional[str] = Field(default=None, max_length=5)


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
    # Eigene Schicht-Zeiten bzw. „gilt hier nicht“ (#2718).
    shift_overrides: Optional[List[OverrideIn]] = Field(default=None, max_length=duty_shift_defs.OVERRIDES_MAX + 4)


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
    shift_overrides: Optional[List[OverrideIn]] = Field(default=None, max_length=duty_shift_defs.OVERRIDES_MAX + 4)


class MoveIn(BaseModel):
    version: int = Field(ge=0)
    direction: Literal["up", "down"]


class ShiftIn(BaseModel):
    """Ein Block - mit ``shift_id`` (#2718) kommen Beginn und Ende aus der Schicht; ``start``/``end`` sind dann überflüssig."""
    version: int = Field(ge=0)
    user_id: str = Field(min_length=1, max_length=64)
    area_id: str = Field(min_length=1, max_length=64)
    kind: Literal["duty", "break"] = "duty"
    event_day: str = Field(max_length=10)
    start: Optional[str] = Field(default=None, max_length=5)
    end: Optional[str] = Field(default=None, max_length=5)
    shift_id: Optional[str] = Field(default=None, max_length=64)


class ShiftUpdate(BaseModel):
    version: int = Field(ge=0)
    user_id: Optional[str] = Field(default=None, max_length=64)
    area_id: Optional[str] = Field(default=None, max_length=64)
    kind: Optional[Literal["duty", "break"]] = None
    event_day: Optional[str] = Field(default=None, max_length=10)
    start: Optional[str] = Field(default=None, max_length=5)
    end: Optional[str] = Field(default=None, max_length=5)
    # Schicht (#2718): genannt mit Kennung - Zeiten aus der Schicht; genannt als ``null`` - freie Uhrzeit.
    shift_id: Optional[str] = Field(default=None, max_length=64)


class BulkRow(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)
    area_id: str = Field(min_length=1, max_length=64)
    event_day: str = Field(max_length=10)
    shift_id: Optional[str] = Field(default=None, max_length=64)
    start: Optional[str] = Field(default=None, max_length=5)
    end: Optional[str] = Field(default=None, max_length=5)


class DoneRow(BaseModel):
    """Ein Dienst nach dem Beginn (Stufe 4): ``state`` ``done``/``no_show`` - ``null`` setzt zurück. ``minutes`` nur bei „geleistet“,
    ohne Angabe gilt die Dauer ohne Pausen."""
    shift_id: str = Field(min_length=1, max_length=64)
    state: Optional[Literal["done", "no_show"]] = None
    minutes: Optional[int] = Field(default=None, ge=1, le=duty_done.MINUTES_MAX)


class DoneIn(BaseModel):
    rows: List[DoneRow] = Field(min_length=1, max_length=duty_done.MARK_MAX)


class BulkIn(BaseModel):
    """Mehrere Blöcke auf einmal (#2718) - geprüft wie einzeln, angelegt alles oder nichts."""
    version: int = Field(ge=0)
    blocks: List[BulkRow] = Field(min_length=1, max_length=duty_roster.BULK_MAX)


class ShiftDefIn(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64)
    name: str = Field(max_length=duty_shift_defs.NAME_MAX + 20)
    start: str = Field(max_length=5)
    end: str = Field(max_length=5)
    # ``None``: an allen Tagen des Plans (auch Aufbau und Abbau).
    days: Optional[List[str]] = Field(default=None, max_length=40)


class ShiftDefsIn(BaseModel):
    version: int = Field(ge=0)
    shifts: List[ShiftDefIn] = Field(default_factory=list, max_length=duty_shift_defs.DEFS_MAX + 4)


class ShiftSetIn(BaseModel):
    name: str = Field(max_length=duty_shift_defs.NAME_MAX * 2 + 10)
    shifts: List[ShiftDefIn] = Field(min_length=1, max_length=duty_shift_defs.DEFS_MAX + 4)


class WishAskIn(BaseModel):
    """„Schicht-Wünsche abfragen“: Tage, Frist (Datum) und wer eingeladen ist."""
    days: List[str] = Field(min_length=1, max_length=40)
    deadline: str = Field(max_length=10)
    include_assigned: bool = False
    user_ids: List[str] = Field(default_factory=list, max_length=duty_shift_wishes.INVITE_MAX)
    from_event_id: Optional[str] = Field(default=None, max_length=64)
    mail: bool = False


class WishAnswerRow(BaseModel):
    event_day: str = Field(max_length=10)
    choice: Optional[str] = Field(default=None, max_length=64)
    note: Optional[str] = Field(default=None, max_length=duty_shift_wishes.NOTE_MAX + 50)


class WishAnswerIn(BaseModel):
    answers: List[WishAnswerRow] = Field(min_length=1, max_length=40)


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


class TvIn(BaseModel):
    version: int = Field(ge=0)
    enabled: bool


# ---------------------------------------------------------------- Stufe 2: Wünsche, Pausen, Vorlagen

class RequestIn(BaseModel):
    """Ein Änderungswunsch zu einem eigenen Block - geprüft in services/duty_requests.create."""
    shift_id: str = Field(min_length=1, max_length=64)
    kind: Literal["time", "area", "swap", "cannot", "other"]
    reason: Optional[str] = Field(default=None, max_length=duty_requests.REASON_MAX)
    event_day: Optional[str] = Field(default=None, max_length=10)
    start: Optional[str] = Field(default=None, max_length=5)
    end: Optional[str] = Field(default=None, max_length=5)
    area_id: Optional[str] = Field(default=None, max_length=64)
    swap_shift_id: Optional[str] = Field(default=None, max_length=64)


class PartnerAnswerIn(BaseModel):
    accept: bool


class DecideIn(BaseModel):
    """Bestätigen: ``apply`` trägt den Wunsch gleich ein (dann mit ``version``). Ablehnen verlangt eine Antwort."""
    version: Optional[int] = Field(default=None, ge=0)
    answer: Optional[str] = Field(default=None, max_length=duty_requests.ANSWER_MAX)
    apply: bool = False


class RejectIn(BaseModel):
    answer: str = Field(max_length=duty_requests.ANSWER_MAX)


class BreaksIn(BaseModel):
    version: int = Field(ge=0)
    ids: List[str] = Field(min_length=1, max_length=500)


class TemplateIn(BaseModel):
    name: str = Field(max_length=duty_roster.NAME_MAX)
    description: Optional[str] = Field(default=None, max_length=duty_roster.DESCRIPTION_MAX)
    tasks: List[str] = Field(default_factory=list, max_length=duty_roster.TASKS_MAX + 10)
    color: Optional[str] = Field(default=None, max_length=7)
    min: int = Field(default=0, ge=0, le=99)
    want: int = Field(default=0, ge=0, le=99)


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
    return await duty_requests.admin_view(db, event)


# ---------------------------------------------------------------- Leitung

@overview_router.get("")
async def roster_overview(limit: int = Query(duty_roster.OVERVIEW_PAGE, ge=1, le=duty_roster.OVERVIEW_MAX),
                          me: dict = Depends(require_roster_lead())):
    """Kommende Events zuerst, vergangene (letzte 30 Tage) zuletzt; ``more``: „Mehr laden“ bringt noch etwas."""
    return await duty_requests.overview(get_db(), limit=limit)


@admin_router.get("/{event_id}/duty")
async def roster_view(event_id: str, me: dict = Depends(require_roster_lead())):
    return await duty_requests.admin_view(get_db(), await _event(event_id))


@admin_router.put("/{event_id}/duty/tv")
async def roster_tv(event_id: str, body: TvIn, me: dict = Depends(require_roster_lead())):
    """Stufe 4: den TV „Wer ist gerade wo“ ein- oder ausschalten. Den Link mit Anzeige-Schlüssel gibt es unter TV & Beamer."""
    event = await _event(event_id)
    return await _after(event, lambda db: duty_roster.set_tv(db, event, body.enabled, body.version, me))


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
    """Ändert der Bereich eigene Schicht-Zeiten (#2718), ziehen die Blöcke dort mit - ``retimed`` sagt, wie viele."""
    db = get_db()
    event = await _event(event_id)
    raw = body.model_dump(exclude={"version"}, exclude_unset=True)
    try:
        retimed = await duty_roster.update_area(db, event, area_id, raw, body.version, me)
    except duty_roster.DutyError as exc:
        _raise(exc)
    return {**await duty_requests.admin_view(db, event), "retimed": retimed}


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
        sent = await duty_requests.publish(db, event, body.version, me)
    except duty_roster.DutyError as exc:
        _raise(exc)
    return {**await duty_requests.admin_view(db, event), "sent": sent}


@admin_router.post("/{event_id}/duty/requests/{request_id}/approve")
async def roster_request_approve(event_id: str, request_id: str, body: DecideIn, me: dict = Depends(require_roster_lead())):
    """Wunsch bestätigen - mit ``apply`` gleich eintragen (gesammelt bis „Änderungen veröffentlichen“). Antwort: der ganze Stand und
    ``decided`` (``applied``)."""
    db = get_db()
    event = await _event(event_id)
    try:
        decided = await duty_requests.decide(db, event, me, request_id, approve=True, answer=body.answer or "", apply=body.apply,
                                             expected=body.version)
    except duty_roster.DutyError as exc:
        _raise(exc)
    return {**await duty_requests.admin_view(db, event), "decided": decided}


@admin_router.post("/{event_id}/duty/requests/{request_id}/reject")
async def roster_request_reject(event_id: str, request_id: str, body: RejectIn, me: dict = Depends(require_roster_lead())):
    event = await _event(event_id)
    return await _after(event, lambda db: duty_requests.decide(db, event, me, request_id, approve=False, answer=body.answer))


@admin_router.post("/{event_id}/duty/break-suggestions")
async def roster_breaks_apply(event_id: str, body: BreaksIn, me: dict = Depends(require_roster_lead())):
    """Pausen-Vorschläge übernehmen - einzeln oder alle; der Server rechnet neu und nimmt nur, was noch genau so vorgeschlagen ist."""
    db = get_db()
    event = await _event(event_id)
    try:
        count = await duty_roster.apply_break_suggestions(db, event, body.ids, body.version, me)
    except duty_roster.DutyError as exc:
        _raise(exc)
    return {**await duty_requests.admin_view(db, event), "applied": count}


@admin_router.get("/{event_id}/duty/print")
async def roster_print(event_id: str, phone: bool = False, me: dict = Depends(require_roster_lead())):
    """Druck je Bereich bzw. Tag - Namen ja, Telefon nur mit ``phone``. Der Druck prüft das Recht hier selbst, nicht die Seite."""
    return await duty_roster.print_view(get_db(), await _event(event_id), phone=phone)


@admin_router.post("/{event_id}/duty/done")
async def roster_done(event_id: str, body: DoneIn, me: dict = Depends(require_roster_lead())):
    """Geleistet bzw. nicht erschienen (Stufe 4) - Antwort: der ganze Stand und ``marked`` (wie viele Dienste)."""
    db = get_db()
    event = await _event(event_id)
    try:
        marked = await duty_roster.mark_done(db, event, [row.model_dump() for row in body.rows], me)
    except duty_roster.DutyError as exc:
        _raise(exc)
    return {**await duty_requests.admin_view(db, event), "marked": marked}


# ---------------------------------------------------------------- Schichten (#2718)

@admin_router.put("/{event_id}/duty/shift-defs")
async def roster_shift_defs(event_id: str, body: ShiftDefsIn, me: dict = Depends(require_roster_lead())):
    """Die Schichten des Events speichern - geänderte Zeiten ziehen die Blöcke mit (``retimed``: wie viele, welche Pausen wegfielen)."""
    db = get_db()
    event = await _event(event_id)
    try:
        retimed = await duty_roster.save_shift_defs(db, event, [row.model_dump() for row in body.shifts], body.version, me)
    except duty_roster.DutyError as exc:
        _raise(exc)
    return {**await duty_requests.admin_view(db, event), "retimed": retimed}


@admin_router.post("/{event_id}/duty/shifts/bulk")
async def roster_shifts_bulk(event_id: str, body: BulkIn, me: dict = Depends(require_roster_lead())):
    """Mehrere Blöcke auf einmal - Überschneidung bei einer Person heißt 409, dann ist niemand eingeteilt."""
    db = get_db()
    event = await _event(event_id)
    try:
        created = await duty_roster.save_shifts(db, event, [row.model_dump() for row in body.blocks], body.version, me)
    except duty_roster.DutyError as exc:
        _raise(exc)
    return {**await duty_requests.admin_view(db, event), "created": created}


@admin_router.post("/{event_id}/duty/shift-wishes")
async def roster_wishes_ask(event_id: str, body: WishAskIn, request: Request, me: dict = Depends(require_roster_lead())):
    """„Schicht-Wünsche abfragen“ - Einladungen anlegen und benachrichtigen (``asked``: wie viele, wie viele neu)."""
    await enforce_rate_limit(request, "duty-wishes:ask", 20, 3600, subject=me["id"])
    db = get_db()
    event = await _event(event_id)
    try:
        asked = await duty_shift_wishes.ask(db, event, me, body.model_dump())
    except duty_roster.DutyError as exc:
        _raise(exc)
    return {**await duty_requests.admin_view(db, event), "asked": asked}


@admin_router.post("/{event_id}/duty/shift-wishes/close")
async def roster_wishes_close(event_id: str, me: dict = Depends(require_roster_lead())):
    event = await _event(event_id)
    return await _after(event, lambda db: duty_shift_wishes.close(db, event, me))


@admin_router.get("/{event_id}/duty/wish-sources")
async def roster_wish_sources(event_id: str, me: dict = Depends(require_roster_lead())):
    """Frühere, veröffentlichte Dienstpläne - deren Eingeteilte lassen sich zu den Schicht-Wünschen einladen."""
    return {"sources": await duty_shift_wishes.sources(get_db(), await _event(event_id))}


@shift_set_router.get("")
async def shift_set_list(me: dict = Depends(require_roster_lead())):
    return {"sets": await duty_shift_sets.list_sets(get_db())}


@shift_set_router.post("")
async def shift_set_save(body: ShiftSetIn, me: dict = Depends(require_roster_lead())):
    """Schicht-Satz speichern - unter einem vorhandenen Namen aktualisiert das diesen Satz (``updated``)."""
    db = get_db()
    try:
        saved = await duty_shift_sets.save(db, {"name": body.name, "shifts": [row.model_dump() for row in body.shifts]}, me)
    except duty_roster.DutyError as exc:
        _raise(exc)
    return {**saved, "sets": await duty_shift_sets.list_sets(db)}


@shift_set_router.delete("/{set_id}")
async def shift_set_delete(set_id: str, me: dict = Depends(require_roster_lead())):
    db = get_db()
    try:
        await duty_shift_sets.delete(db, set_id, me)
    except duty_roster.DutyError as exc:
        _raise(exc)
    return {"sets": await duty_shift_sets.list_sets(db)}


@template_router.get("")
async def template_list(me: dict = Depends(require_roster_lead())):
    return {"templates": await duty_templates.list_templates(get_db())}


@template_router.post("")
async def template_save(body: TemplateIn, me: dict = Depends(require_roster_lead())):
    """Bereich als Vorlage speichern - unter einem vorhandenen Namen aktualisiert das diese Vorlage (``updated``)."""
    db = get_db()
    try:
        saved = await duty_templates.save(db, body.model_dump(), me)
    except duty_roster.DutyError as exc:
        _raise(exc)
    return {**saved, "templates": await duty_templates.list_templates(db)}


@template_router.delete("/{template_id}")
async def template_delete(template_id: str, me: dict = Depends(require_roster_lead())):
    db = get_db()
    try:
        await duty_templates.delete(db, template_id, me)
    except duty_roster.DutyError as exc:
        _raise(exc)
    return {"templates": await duty_templates.list_templates(db)}


# ---------------------------------------------------------------- Eingeteilte

async def _helper_event(event_id: str) -> dict:
    event, _ = await find_by_slug_or_history(get_db().events, event_id, {"_id": 0})
    if not event:
        raise HTTPException(status_code=404, detail="Nicht gefunden")
    return event


@router.get("/{event_id}/dienst")
async def my_duty(event_id: str, user: dict | None = Depends(get_optional_user)):
    """„Mein Dienst“ - Gäste und nicht Eingeteilte bekommen 404, als gäbe es keinen Plan."""
    db = get_db()
    event = await _helper_event(event_id)
    try:
        return await duty_requests.my_view(db, event, user)
    except duty_roster.DutyError as exc:
        _raise(exc)


async def _helper_after(event: dict, user: dict, action) -> dict:
    """Eine Aktion der Eingeteilten ausführen und „Mein Dienst“ neu zurückgeben."""
    db = get_db()
    try:
        await action(db)
        return await duty_requests.my_view(db, event, user)
    except duty_roster.DutyError as exc:
        _raise(exc)


@router.post("/{event_id}/dienst/wuensche")
async def my_duty_request(event_id: str, body: RequestIn, request: Request, me: dict = Depends(get_current_user)):
    """Änderungswunsch zu einem eigenen veröffentlichten Block (Stufe 2). Höchstens ein offener je Block."""
    await enforce_rate_limit(request, "duty-request:create", 30, 3600, subject=me["id"])
    event = await _helper_event(event_id)
    raw = body.model_dump()
    return await _helper_after(event, me, lambda db: duty_requests.create(db, event, me, raw))


@router.post("/{event_id}/dienst/wuensche/{request_id}/zurueckziehen")
async def my_duty_request_withdraw(event_id: str, request_id: str, me: dict = Depends(get_current_user)):
    event = await _helper_event(event_id)
    return await _helper_after(event, me, lambda db: duty_requests.withdraw(db, event, me, request_id))


@router.post("/{event_id}/dienst/wuensche/{request_id}/antwort")
async def my_duty_request_answer(event_id: str, request_id: str, body: PartnerAnswerIn, me: dict = Depends(get_current_user)):
    """Tausch: die andere Person sagt zu (dann entscheidet die Leitung) oder ab."""
    event = await _helper_event(event_id)
    return await _helper_after(event, me, lambda db: duty_requests.partner_answer(db, event, me, request_id, body.accept))


# ---------------------------------------------------------------- Geleistet als Ansprechperson (Stufe 4, Teil 3)

@router.get("/{event_id}/dienst/geleistet")
async def contact_done_view(event_id: str, user: dict | None = Depends(get_optional_user)):
    """Die begonnenen Dienste in den eigenen Bereichen - nur für die Ansprechperson, alle anderen bekommen 404."""
    event = await _helper_event(event_id)
    try:
        return await duty_roster.contact_view(get_db(), event, user)
    except duty_roster.DutyError as exc:
        _raise(exc)


@router.post("/{event_id}/dienst/geleistet")
async def contact_done_mark(event_id: str, body: DoneIn, request: Request, me: dict = Depends(get_current_user)):
    """Geleistet bzw. nicht erschienen in den eigenen Bereichen erfassen - nie die eigenen Dienste. Antwort: die Ansicht neu."""
    await enforce_rate_limit(request, "duty-done:contact", 120, 3600, subject=me["id"])
    db = get_db()
    event = await _helper_event(event_id)
    try:
        marked = await duty_roster.mark_done(db, event, [row.model_dump() for row in body.rows], me, as_contact=True)
        return {**await duty_roster.contact_view(db, event, me), "marked": marked}
    except duty_roster.DutyError as exc:
        _raise(exc)


# ---------------------------------------------------------------- Schicht-Wünsche (#2718)

@router.get("/{event_id}/dienst/schicht-wuensche")
async def my_shift_wishes(event_id: str, user: dict | None = Depends(get_optional_user)):
    """Die Abfrage für die eingeladene Person - alle anderen bekommen 404, als gäbe es keine."""
    event = await _helper_event(event_id)
    try:
        return await duty_shift_wishes.helper_view(get_db(), event, user)
    except duty_roster.DutyError as exc:
        _raise(exc)


@router.put("/{event_id}/dienst/schicht-wuensche")
async def my_shift_wishes_save(event_id: str, body: WishAnswerIn, request: Request, me: dict = Depends(get_current_user)):
    """Wünsche je Tag speichern (Schicht, ganzer Tag, kann nicht, Notiz) - bis zur Frist. Antwort: die Abfrage neu."""
    await enforce_rate_limit(request, "duty-wishes:answer", 60, 3600, subject=me["id"])
    db = get_db()
    event = await _helper_event(event_id)
    try:
        await duty_shift_wishes.answer(db, event, me, [row.model_dump() for row in body.answers])
        return await duty_shift_wishes.helper_view(db, event, me)
    except duty_roster.DutyError as exc:
        _raise(exc)
