"""Begleitpersonen mit Namen (#2615): Link, Konto, Hinzufügen und Entfernen.

- ``POST /api/events/{event}/registrations/me/companions/{companion}/link`` - die anmeldende Person erzeugt den
  persönlichen Link ihrer Begleitung (ein neuer ersetzt den alten); mit ``send_mail`` geht er auch per Mail hinaus -
  nur so, nie von selbst. ``unlink_account`` löst vorher die Verknüpfung mit einem Konto.
- ``DELETE /api/events/{event}/registrations/me/companions/{companion}/account`` - die anmeldende Person löst die
  Verknüpfung mit einem Konto.
- ``POST /api/events/{event}/companion/account?access=…`` - die Begleitung verknüpft ihr Konto mit ihrem Link.
- ``POST /api/events/{event}/registrations/{registration}/companions`` - die Verwaltung trägt eine Begleitung nach
  (etwa an der Tür); Plätze und Preis wie bei jeder Änderung durch die Turnierleitung.
- ``DELETE /api/events/{event}/registrations/{registration}/companions/{companion}`` - die Verwaltung entfernt eine
  Begleitung.
- ``DELETE /api/events/{event}/registrations/{registration}/companions/{companion}/account`` - die Verwaltung löst die
  Verknüpfung mit einem Konto.

Alles, was die Liste der Begleitungen schreibt, läuft unter der Platzsperre des Events - derselben wie Anmelden und
``PATCH …/registrations/me`` -, und liest die Liste darunter frisch (Review 7).

**Schutz vor Missbrauch der Einladung** (Review 1): Mails nur mit bestätigter Konto-Mail; je Konto höchstens
``INVITES_PER_DAY`` Mails und ``LINKS_PER_DAY`` Links am Tag (``enforce_rate_limit``); je Begleitung höchstens
``event_companions.INVITE_MAX`` Mails und dazwischen zehn Minuten Pause - auch mit einer neuen Adresse.

Eintragen und Ändern der Namen durch die anmeldende Person läuft über die Anmeldung selbst (``POST``/``PATCH
.../registrations/me``), die Logik steht in ``services/event_companions.py``.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from auth import get_current_user, require_admin
from database import get_db
from models import EventCompanionIn, EventCompanionLinkCreate, EventRegistrationUpdate
from services import event_companions, event_registration
from services.access_links import validate_access_link
from services.event_poll_freeze import freeze_ended
from services.mutation_lock import MutationLockBusy, mutation_lock
from services.rate_limit import enforce_rate_limit, release_rate_limit
from services.user_notifications import build_public_url

router = APIRouter(prefix="/api/events", tags=["events"])

DAY = 24 * 60 * 60
INVITES_PER_DAY = 10
LINKS_PER_DAY = 30
UNVERIFIED = "Bestätige zuerst deine E-Mail-Adresse – dann kannst du deiner Begleitung den Link per Mail schicken."
NOT_YOURS = "Diese Begleitperson gibt es in deiner Anmeldung nicht."


def _raise(exc: event_companions.CompanionError) -> None:
    raise HTTPException(status_code=exc.status, detail=exc.detail) from exc


async def _event(event_id: str) -> dict:
    from routes.event_routes import _find_event

    event, _ = await _find_event(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event nicht gefunden")
    return event


def _seats(db, event: dict):
    return mutation_lock(db, event_registration.seat_resource(event["id"]), wait_seconds=event_registration.SEAT_WAIT_SECONDS)


def _companion(registration: dict | None, companion_id: str) -> dict | None:
    return next((item for item in event_companions.companions_of(registration) if item["id"] == companion_id), None)


async def _send_invite(db, event: dict, registration: dict, companion: dict, absolute_url: str) -> dict:
    """Die Mail an die Begleitung - nur auf ausdrücklichen Wunsch der anmeldenden Person. Sie hat kein Konto und darum
    keine Einstellungen; es geht genau diese eine Mail. Der Text enthält den Link - nach dem Versand wird er in der
    Warteschlange geschwärzt (``redact_after_send``)."""
    from email_service import send_template
    from services.date_text import format_moment

    result = await send_template(
        "event_companion_invite", companion["email"],
        dedupe_key=f"event-companion:{companion['id']}:{int(companion.get('invite_count') or 0) + 1}",
        mail_meta={"companion_id": companion["id"], "companion_event_id": event["id"], "registration_id": registration["id"],
                   "redact_after_send": True},
        companion_name=companion.get("name") or event_companions.ANONYMOUS_NAME, registrant_name=registration.get("display_name") or "",
        event_name=event.get("name") or "Event", when=format_moment(event.get("start_date")), url=absolute_url,
    )
    invited_at = await event_companions.mark_invited(db, event, registration, companion, bool(result.get("ok")))
    return {"ok": bool(result.get("ok")), "invited_at": invited_at}


def _check_invite(me: dict, companion: dict) -> None:
    if not companion.get("email"):
        raise HTTPException(status_code=400, detail="Für diese Begleitperson ist keine E-Mail-Adresse eingetragen.")
    # Das Konto-Modell kennt „unbestätigt“ als ausdrückliches False (ältere Konten ohne Feld gelten als bestätigt, wie beim Login).
    if me.get("email_verified") is False:
        raise HTTPException(status_code=403, detail=UNVERIFIED)
    if event_companions.invite_used_up(companion):
        raise HTTPException(status_code=429, detail=f"An diese Begleitung gingen schon {event_companions.INVITE_MAX} Mails – "
                                                    "schick ihr den Link bitte selbst.")
    if event_companions.invite_wait(companion):
        raise HTTPException(status_code=429, detail="Die Mail ist gerade erst hinausgegangen – bitte in ein paar Minuten noch einmal.")


@router.post("/{event_id}/registrations/me/companions/{companion_id}/link")
async def create_companion_link(event_id: str, companion_id: str, body: EventCompanionLinkCreate, request: Request,
                                me: dict = Depends(get_current_user)):
    """Nur für die eigene Anmeldung: wer fremde Kennungen probiert, bekommt 404 wie bei einer unbekannten Begleitung."""
    db = get_db()
    event = await _event(event_id)
    known = await event_registration.existing_registration(db, event, me)
    if not _companion(known, companion_id):
        raise HTTPException(status_code=404, detail=NOT_YOURS)
    # Gezählt wird nur, was wirklich entsteht (Nachprüfung N4): eine Mail als Mail, ein Link ohne Mail als Link - und
    # scheitert der Aufruf danach, gibt ``release_rate_limit`` die Zählung zurück.
    if body.send_mail:
        _check_invite(me, _companion(known, companion_id))
        counted = await enforce_rate_limit(request, "event-companion-invite", INVITES_PER_DAY, DAY, subject=me["id"],
                                           message="Du hast heute schon viele Einladungen verschickt – bitte warte noch {wait}.")
    else:
        counted = await enforce_rate_limit(request, "event-companion-link", LINKS_PER_DAY, DAY, subject=me["id"],
                                           message="Du hast heute schon viele Links erstellt – bitte warte noch {wait}.")
    try:
        return await _create_link(db, event, me, companion_id, body)
    except Exception:
        await release_rate_limit(counted)
        raise


async def _create_link(db, event: dict, me: dict, companion_id: str, body: EventCompanionLinkCreate) -> dict:
    try:
        async with _seats(db, event):
            registration = await event_registration.existing_registration(db, event, me)
            companion = _companion(registration, companion_id)
            if not companion:
                raise HTTPException(status_code=404, detail=NOT_YOURS)
            if body.send_mail:
                _check_invite(me, companion)
            if body.unlink_account and companion.get("user_id"):
                # Abstimmungen (#2627): Mit der Verknüpfung geht die Stimme der Begleitung - eine abgelaufene friert vorher ein.
                await freeze_ended(db, event["id"])
            token, link = await event_companions.issue_link(db, event, registration, companion_id, me, unlink_account=body.unlink_account)
            path = event_companions.link_path(event, token)
            absolute_url = await build_public_url(path)
            invite = None
            if body.send_mail:
                fresh = await event_registration.existing_registration(db, event, me) or registration
                invite = await _send_invite(db, event, fresh, _companion(fresh, companion_id) or companion, absolute_url)
    except MutationLockBusy:
        raise HTTPException(status_code=409, detail=event_registration.SEAT_BUSY)
    except event_companions.CompanionError as exc:
        _raise(exc)
    return {"companion_id": companion_id, "url": path, "absolute_url": absolute_url, "access_link_id": link["id"],
            "expires_at": link.get("expires_at"), "mail": invite}


async def _unlink(event: dict, registration_query: dict, companion_id: str, me: dict) -> dict:
    db = get_db()
    try:
        async with _seats(db, event):
            registration = await db.event_registrations.find_one(registration_query, {"_id": 0})
            if not _companion(registration, companion_id):
                raise HTTPException(status_code=404, detail="Diese Begleitperson gibt es in der Anmeldung nicht.")
            # Abstimmungen (#2627): Mit der Verknüpfung geht die Stimme der Begleitung - eine abgelaufene friert vorher ein.
            await freeze_ended(db, event["id"])
            companion = await event_companions.unlink(db, event, registration, companion_id, me)
    except MutationLockBusy:
        raise HTTPException(status_code=409, detail=event_registration.SEAT_BUSY)
    except event_companions.CompanionError as exc:
        _raise(exc)
    return event_companions.owner_view(companion)


@router.delete("/{event_id}/registrations/me/companions/{companion_id}/account")
async def unlink_own_companion(event_id: str, companion_id: str, me: dict = Depends(get_current_user)):
    """Die anmeldende Person löst die Verknüpfung ihrer Begleitung mit einem Konto - etwa, wenn ein fremdes Konto den
    weitergegebenen Link zuerst verknüpft hat (Review 3)."""
    event = await _event(event_id)
    return await _unlink(event, {"event_id": event["id"], "user_id": me["id"]}, companion_id, me)


@router.post("/{event_id}/companion/account")
async def link_companion_account(event_id: str, access: str | None = None, me: dict = Depends(get_current_user)):
    db = get_db()
    event = await _event(event_id)
    try:
        async with _seats(db, event):
            link = await validate_access_link(db, access, "event", event["id"], me, "view")
            return await event_companions.claim(db, event, link, me)
    except MutationLockBusy:
        raise HTTPException(status_code=409, detail=event_registration.SEAT_BUSY)
    except event_companions.CompanionError as exc:
        _raise(exc)


async def _lead_change(event: dict, registration_id: str, me: dict, change) -> dict:
    """Unter der Platzsperre frisch lesen, die neue Liste bilden (``change``), Plätze und Preis über den Weg der Leitung."""
    from routes.event_routes import _public_event_registration, _update_event_registration

    db = get_db()
    try:
        async with _seats(db, event):
            current = await db.event_registrations.find_one({"id": registration_id, "event_id": event["id"]}, {"_id": 0})
            if not current:
                raise HTTPException(status_code=404, detail="Anmeldung nicht gefunden")
            kept, removed = change(current)
            _before, updated = await _update_event_registration(
                db, event, registration_id, EventRegistrationUpdate(companion_count=len(kept)), me, companions=kept)
            if removed:
                await event_companions.forget(db, registration_id, removed, mails=True)
    except MutationLockBusy:
        raise HTTPException(status_code=409, detail=event_registration.SEAT_BUSY)
    view = _public_event_registration(updated, is_staff=True)
    view.pop("internal_note", None)
    return view


@router.post("/{event_id}/registrations/{registration_id}/companions")
async def add_companion(event_id: str, registration_id: str, body: EventCompanionIn, me: dict = Depends(require_admin())):
    """Die Leitung trägt eine Begleitung nach (Name Pflicht) - bei einer Anmeldung mit Namen oder ohne Begleitung."""
    event = await _event(event_id)

    def change(current: dict):
        if not event_companions.is_named(current) and int(current.get("companion_count") or 0):
            raise HTTPException(status_code=409, detail="Diese Anmeldung zählt Begleitpersonen ohne Namen – ändere dort die Zahl.")
        try:
            new = event_companions.normalize([{"name": body.name, "email": body.email}])
        except event_companions.CompanionError as exc:
            raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
        return [*event_companions.companions_of(current), *new], []

    return await _lead_change(event, registration_id, me, change)


@router.delete("/{event_id}/registrations/{registration_id}/companions/{companion_id}")
async def remove_companion(event_id: str, registration_id: str, companion_id: str, me: dict = Depends(require_admin())):
    """Die Verwaltung entfernt eine Begleitung: Link, Stimmen und Mail-Kopien gehen, der Platz wird frei (Preis wie bei
    jeder Änderung der Begleitpersonen durch die Turnierleitung)."""
    event = await _event(event_id)

    def change(current: dict):
        items = event_companions.companions_of(current)
        if not any(item["id"] == companion_id for item in items):
            raise HTTPException(status_code=404, detail="Diese Begleitperson gibt es in der Anmeldung nicht.")
        return [item for item in items if item["id"] != companion_id], [companion_id]

    return await _lead_change(event, registration_id, me, change)


@router.delete("/{event_id}/registrations/{registration_id}/companions/{companion_id}/account")
async def unlink_companion_by_lead(event_id: str, registration_id: str, companion_id: str, me: dict = Depends(require_admin())):
    event = await _event(event_id)
    return await _unlink(event, {"id": registration_id, "event_id": event["id"]}, companion_id, me)
