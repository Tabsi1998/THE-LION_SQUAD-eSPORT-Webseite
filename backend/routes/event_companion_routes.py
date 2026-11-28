"""Begleitpersonen mit Namen (#2615): Link, Konto und Entfernen.

- ``POST /api/events/{event}/registrations/me/companions/{companion}/link`` - die anmeldende Person erzeugt den
  persönlichen Link ihrer Begleitung (ein neuer ersetzt den alten); mit ``send_mail`` geht er auch per Mail hinaus -
  nur so, nie von selbst.
- ``POST /api/events/{event}/companion/account?access=…`` - die Begleitung verknüpft ihr Konto mit ihrem Link.
- ``DELETE /api/events/{event}/registrations/{registration}/companions/{companion}`` - die Verwaltung entfernt eine
  Begleitung; Plätze und Preis rechnen über denselben Weg wie jede Änderung durch die Turnierleitung.

Eintragen und Ändern der Namen läuft über die Anmeldung selbst (``POST``/``PATCH .../registrations/me``), die Logik
steht in ``services/event_companions.py``.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from auth import get_current_user, require_admin
from database import get_db
from models import EventCompanionLinkCreate, EventRegistrationUpdate
from services import event_companions, event_registration
from services.access_links import validate_access_link
from services.mutation_lock import MutationLockBusy, mutation_lock
from services.user_notifications import build_public_url

router = APIRouter(prefix="/api/events", tags=["events"])


def _raise(exc: event_companions.CompanionError) -> None:
    raise HTTPException(status_code=exc.status, detail=exc.detail) from exc


async def _event(event_id: str) -> dict:
    from routes.event_routes import _find_event

    event, _ = await _find_event(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event nicht gefunden")
    return event


async def _send_invite(db, event: dict, registration: dict, companion: dict, absolute_url: str) -> dict:
    """Die Mail an die Begleitung - nur auf ausdrücklichen Wunsch der anmeldenden Person, je Link einmal. Sie hat kein
    Konto und darum keine Einstellungen; es geht genau diese eine Mail."""
    from email_service import send_template
    from services.calendar_items import vienna

    if not companion.get("email"):
        raise event_companions.CompanionError(400, "Für diese Begleitperson ist keine E-Mail-Adresse eingetragen.")
    if event_companions.invite_wait(companion):
        raise event_companions.CompanionError(429, "Die Mail ist gerade erst hinausgegangen – bitte in ein paar Minuten noch einmal.")
    result = await send_template(
        "event_companion_invite", companion["email"], dedupe_key=f"event-companion:{companion.get('link_id') or companion['id']}",
        companion_name=companion.get("name") or event_companions.ANONYMOUS_NAME, registrant_name=registration.get("display_name") or "",
        event_name=event.get("name") or "Event", when=vienna(event.get("start_date")), url=absolute_url,
    )
    invited_at = await event_companions.mark_invited(db, event, registration, companion, bool(result.get("ok")))
    return {"ok": bool(result.get("ok")), "invited_at": invited_at}


@router.post("/{event_id}/registrations/me/companions/{companion_id}/link")
async def create_companion_link(event_id: str, companion_id: str, body: EventCompanionLinkCreate,
                                me: dict = Depends(get_current_user)):
    """Nur für die eigene Anmeldung: wer fremde Kennungen probiert, bekommt 404 wie bei einer unbekannten Begleitung."""
    db = get_db()
    event = await _event(event_id)
    registration = await event_registration.existing_registration(db, event, me)
    if not registration or not event_companions.is_named(registration):
        raise HTTPException(status_code=404, detail="Diese Begleitperson gibt es in deiner Anmeldung nicht.")
    try:
        token, link = await event_companions.issue_link(db, event, registration, companion_id, me)
        path = event_companions.link_path(event, token)
        absolute_url = await build_public_url(path)
        invite = None
        if body.send_mail:
            fresh = await event_registration.existing_registration(db, event, me) or registration
            companion = next(item for item in event_companions.companions_of(fresh) if item["id"] == companion_id)
            invite = await _send_invite(db, event, fresh, companion, absolute_url)
    except event_companions.CompanionError as exc:
        _raise(exc)
    return {"companion_id": companion_id, "url": path, "absolute_url": absolute_url, "access_link_id": link["id"],
            "mail": invite}


@router.post("/{event_id}/companion/account")
async def link_companion_account(event_id: str, access: str | None = None, me: dict = Depends(get_current_user)):
    db = get_db()
    event = await _event(event_id)
    link = await validate_access_link(db, access, "event", event["id"], me, "view")
    try:
        return await event_companions.claim(db, event, link, me)
    except event_companions.CompanionError as exc:
        _raise(exc)


@router.delete("/{event_id}/registrations/{registration_id}/companions/{companion_id}")
async def remove_companion(event_id: str, registration_id: str, companion_id: str, me: dict = Depends(require_admin())):
    """Die Verwaltung entfernt eine Begleitung: Link und Stimmen enden, der Platz wird frei (Preis wie bei jeder Änderung
    der Begleitpersonen durch die Turnierleitung)."""
    from routes.event_routes import _public_event_registration, _update_event_registration

    db = get_db()
    event = await _event(event_id)
    current = await db.event_registrations.find_one({"id": registration_id, "event_id": event["id"]}, {"_id": 0})
    items = event_companions.companions_of(current)
    if not current or not any(item["id"] == companion_id for item in items):
        raise HTTPException(status_code=404, detail="Diese Begleitperson gibt es in der Anmeldung nicht.")
    kept = [item for item in items if item["id"] != companion_id]
    try:
        async with mutation_lock(db, event_registration.seat_resource(event["id"]), wait_seconds=event_registration.SEAT_WAIT_SECONDS):
            _before, updated = await _update_event_registration(
                db, event, registration_id, EventRegistrationUpdate(companion_count=len(kept)), me, companions=kept)
    except MutationLockBusy:
        raise HTTPException(status_code=409, detail=event_registration.SEAT_BUSY)
    await event_companions.forget(db, registration_id, [companion_id])
    view = _public_event_registration(updated, is_staff=True)
    view.pop("internal_note", None)
    return view
