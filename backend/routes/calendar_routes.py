"""Kalender der Website (#402): eine Liste für die Monatsansicht und ein Abo-Feed.

`GET /api/calendar` liefert, was die angemeldete Person sehen darf (mit „angemeldet“-Kennzeichen);
`GET /api/calendar/feed.ics` ist der öffentliche Feed für Kalender-Apps - anonym, ohne
Personendaten, damit die Adresse weitergegeben werden kann. Für Mitglieder stehen in der Liste auch Versammlungen und die
eigenen Helferschichten (#1190, Art „club“). `GET /api/calendar/events/{id}.ics`,
`.../tournaments/{id}.ics` (#580) und `.../fastlaps/{id}.ics` (#1272) sind ein einzelner Termin zum
Hinzufügen - nur, was öffentlich ist, mit Erinnerung eine Stunde vorher und bei Turnieren dem Check-in
im Text; ein mehrtägiges Event liefert mit `?day=2` nur diesen Tag.

Versammlungen und eigene Helferschichten (#1272) gibt es nur für die Person selbst: `.../meetings/{id}.ics`
für eine Sitzung, zu der sie eingeladen ist, `.../shifts/{veranstaltung}/{schicht}.ics` für eine Schicht,
für die sie eingetragen ist - ohne Namen anderer, ohne Zugangslink. Ebenso `.../duty/{block}.ics` für einen eigenen
veröffentlichten Dienst aus dem Dienstplan (#2635).

„Nur meine“ und der persönliche Link (#1189): `GET /api/calendar/mine` sagt der angemeldeten Person, wofür sie dabei ist
(Event, Turnier auch mit dem Team, Fast Lap gefahren). `GET|POST|DELETE /api/calendar/personal` verwaltet ihren privaten
Abo-Link; `GET /api/calendar/personal/{token}.ics` liefert nur ihre eigenen Termine (`services/personal_calendar.py`).

„Mein Kalender“ (#1788): `GET /api/calendar/me` zeigt dieselben Termine wie der persönliche Feed - auch ohne Abo - mit dem
eigenen Stand je Termin. `GET|POST /api/calendar/hint` sagt, ob der Abo-Hinweis nach einer Anmeldung fällig ist, und merkt ihn.
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response

from auth import get_current_user, get_optional_user
from database import get_db
from routes.seo_render_routes import public_origin
from services import calendar_items, club_calendar, personal_calendar
from services.rate_limit import enforce_rate_limit
from services.slug_utils import find_by_slug_or_history
from services.visibility import user_can_see

router = APIRouter(prefix="/api/calendar", tags=["calendar"])

FEED_PATH = "/api/calendar/feed.ics"


# Die Liste ohne Login ist für alle gleich und darf kurz zwischengespeichert werden; mit Login trägt sie „angemeldet“ und
# Vereinstermine (#1190) - dann bleibt sie in keinem Zwischenspeicher (wie die privaten Kalender-Dateien).
PUBLIC_LIST_CACHE = "public, max-age=60"
PRIVATE_CACHE = "private, no-store"


@router.get("")
async def calendar(response: Response, user: dict | None = Depends(get_optional_user)):
    response.headers["Cache-Control"] = PRIVATE_CACHE if user else PUBLIC_LIST_CACHE
    response.headers["Vary"] = "Authorization, Cookie"
    db = get_db()
    items = await calendar_items.collect(db, user)
    # Versammlungen und eigene Helferschichten (#1190): nur, wer einen Weg zur Vereinsakte hat, bekommt welche - der
    # Vorstand seine Sitzungen; der öffentliche Feed bleibt ohne sie.
    club = await club_calendar.club_items(db, user)
    if club:
        items = sorted(items + club, key=lambda item: (item["start"], item["kind"], item["title"]))
    return {"items": items, "signed_in": bool(user), "feed_path": FEED_PATH}


@router.get("/feed.ics")
async def calendar_feed(request: Request):
    db = get_db()
    items = await calendar_items.collect(db, None)
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0, "domain": 1}) or {}
    text = calendar_items.ics_feed(items, origin=public_origin(request, branding))
    return Response(
        content=text,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'inline; filename="lionsquad-termine.ics"', "Cache-Control": "public, max-age=600"},
    )


def _ics_response(text: str, filename: str, *, private: bool = False) -> Response:
    # Persönliches (Versammlung, eigene Schicht) bleibt in keinem geteilten Zwischenspeicher liegen.
    cache = PRIVATE_CACHE if private else "public, max-age=600"
    return Response(
        content=text,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": cache},
    )


async def _single_ics(request: Request, db, kind: str, doc: dict | None, day: int | None = None) -> Response:
    """Ein Termin als Datei - anonym gesehen: was nicht öffentlich ist, gibt es hier nicht."""
    hidden = not doc or doc.get("status") == "draft" or (kind == "tournament" and doc.get("is_public") is False)
    if hidden or not await user_can_see(None, doc.get("visibility")):
        raise HTTPException(404, "Diesen Termin gibt es nicht – oder er ist nicht öffentlich.")
    if kind == "event":
        items = calendar_items.event_items(doc)
    elif kind == "fastlap":
        items = [calendar_items.fastlap_item(doc)]
    else:
        items = [calendar_items.tournament_item(doc)]
    items = [item for item in items if item]
    if day is not None:
        # Ein einzelner Tag eines mehrtägigen Events (#1272): „Nur ein Tag“ im Menü „In den Kalender“.
        if len(items) < 2 or not 1 <= day <= len(items):
            raise HTTPException(404, "Diesen Tag gibt es bei diesem Termin nicht.")
        items = [items[day - 1]]
    if not items:
        raise HTTPException(404, "Dieser Termin hat noch kein Datum.")
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0, "domain": 1}) or {}
    extra = calendar_items.check_in_note(doc) if kind == "tournament" else None
    origin = public_origin(request, branding)
    if len(items) > 1:
        # Mehrtägig (#884): eine Datei mit einem Eintrag je Tag, benannt nach dem Event.
        text = calendar_items.ics_bundle(items, origin=origin)
        filename = calendar_items.ics_filename({"title": doc.get("name") or items[0]["title"]})
    else:
        text = calendar_items.ics_single(items[0], origin=origin, extra_detail=extra)
        filename = calendar_items.ics_filename(items[0])
    return _ics_response(text, filename)


@router.get("/events/{slug_or_id}.ics")
async def event_ics(slug_or_id: str, request: Request, day: int | None = None):
    db = get_db()
    doc, _ = await find_by_slug_or_history(db.events, slug_or_id, {"_id": 0})
    return await _single_ics(request, db, "event", doc, day)


@router.get("/tournaments/{slug_or_id}.ics")
async def tournament_ics(slug_or_id: str, request: Request):
    db = get_db()
    doc, _ = await find_by_slug_or_history(db.tournaments, slug_or_id, {"_id": 0})
    return await _single_ics(request, db, "tournament", doc)


@router.get("/fastlaps/{slug_or_id}.ics")
async def fastlap_ics(slug_or_id: str, request: Request):
    db = get_db()
    doc, _ = await find_by_slug_or_history(db.f1_challenges, slug_or_id, {"_id": 0})
    return await _single_ics(request, db, "fastlap", doc)


async def _private_ics(request: Request, db, item: dict | None) -> Response:
    if not item:
        raise HTTPException(404, "Diesen Termin gibt es für dich nicht.")
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0, "domain": 1}) or {}
    text = calendar_items.ics_single(item, origin=public_origin(request, branding))
    return _ics_response(text, calendar_items.ics_filename(item), private=True)


@router.get("/meetings/{meeting_id}.ics")
async def meeting_ics(meeting_id: int, request: Request, me: dict = Depends(get_current_user)):
    """Eine Sitzung, zu der die Person eingeladen ist - wer nicht eingeladen ist, bekommt 404 (wie „gibt es nicht“)."""
    db = get_db()
    meeting = next((row for row in await club_calendar.meetings_for(db, me) if int(row.get("id") or 0) == meeting_id), None)
    return await _private_ics(request, db, club_calendar.meeting_item(meeting) if meeting else None)


@router.get("/shifts/{event_id}/{shift_id}.ics")
async def shift_ics(event_id: int, shift_id: int, request: Request, me: dict = Depends(get_current_user)):
    """Eine Schicht, für die die Person eingetragen ist - fremde oder freie Schichten gibt es hier nicht."""
    db = get_db()
    pair = next(((event, shift) for event, shift in await club_calendar.own_shifts_for(db, me)
                 if int(event.get("id") or 0) == event_id and int(shift.get("id") or 0) == shift_id), None)
    return await _private_ics(request, db, club_calendar.shift_item(*pair) if pair else None)


@router.get("/duty/{shift_id}.ics")
async def duty_ics(shift_id: str, request: Request, me: dict = Depends(get_current_user)):
    """Ein eigener Dienst aus dem Dienstplan (#2635) - veröffentlichter Stand, mit Erinnerung eine Stunde vorher und den eigenen
    Pausen im Text. Fremde, entfernte oder unveröffentlichte Blöcke gibt es hier nicht (404 wie „gibt es nicht“)."""
    items = await club_calendar.duty_items(get_db(), me, shift_id=shift_id)
    return await _private_ics(request, get_db(), items[0] if items else None)


# ---------------------------------------------------------------- „Nur meine“ und persönlicher Link (#1189)

# Ein Kalender ruft ein Abo alle paar Stunden ab; Google holt viele Abos von denselben Adressen. Darum zählt die Bremse
# je Link eng und je Adresse weit - wer Adressen errät, stößt an die zweite.
PERSONAL_PER_LINK = (20, 600)
PERSONAL_PER_ADDRESS = (120, 600)
NOT_FOUND = "Diesen Kalender gibt es nicht (mehr)."


@router.get("/mine")
async def calendar_mine(response: Response, me: dict = Depends(get_current_user)):
    """Wofür die Person dabei ist - Kennung → Stand je Art; Grundlage für „Nur meine“ in Web und App."""
    response.headers["Cache-Control"] = PRIVATE_CACHE
    return await calendar_items.own_entries(get_db(), me)


@router.get("/me")
async def calendar_me(response: Response, me: dict = Depends(get_current_user)):
    """„Mein Kalender“ (#1788): die Termine des persönlichen Feeds - auch ohne Abo - mit dem eigenen Stand je Termin, dazu
    der Stand des Abos (ohne Adresse) und ob der Hinweis nach einer Anmeldung fällig ist."""
    response.headers["Cache-Control"] = PRIVATE_CACHE
    return await personal_calendar.my_calendar(get_db(), me["id"])


@router.get("/hint")
async def personal_hint(response: Response, me: dict = Depends(get_current_user)):
    """Nach einer Anmeldung fragen Website und App, ob der Abo-Hinweis jetzt fällig ist (nur ohne Link, nur einmal)."""
    response.headers["Cache-Control"] = PRIVATE_CACHE
    db = get_db()
    active = (await personal_calendar.status(db, me["id"]))["active"]
    return {"due": await personal_calendar.hint_due(db, me["id"], active)}


@router.post("/hint")
async def personal_hint_seen(response: Response, me: dict = Depends(get_current_user)):
    """Der Hinweis ist erschienen - am Konto gemerkt, damit er auf keinem Gerät wiederkommt."""
    response.headers["Cache-Control"] = PRIVATE_CACHE
    await personal_calendar.mark_hint_seen(get_db(), me["id"])
    return {"due": False}


@router.get("/personal")
async def personal_status(response: Response, me: dict = Depends(get_current_user)):
    response.headers["Cache-Control"] = PRIVATE_CACHE
    return await personal_calendar.status(get_db(), me["id"])


@router.post("/personal")
async def personal_issue(request: Request, response: Response, me: dict = Depends(get_current_user)):
    """Neuer Link (ersetzt den alten). Die Adresse steht nur in dieser Antwort - gespeichert ist nur ihr Hash."""
    await enforce_rate_limit(request, "calendar-personal:issue", 10, 3600, subject=me["id"])
    response.headers["Cache-Control"] = PRIVATE_CACHE
    return await personal_calendar.issue(get_db(), me["id"])


@router.delete("/personal")
async def personal_revoke(response: Response, me: dict = Depends(get_current_user)):
    response.headers["Cache-Control"] = PRIVATE_CACHE
    await personal_calendar.revoke(get_db(), me["id"])
    return {"active": False, "created_at": None, "last_used_at": None}


@router.get("/personal/{token}.ics")
async def personal_feed(token: str, request: Request):
    """Der persönliche Feed: nur eigene Termine, in keinem Zwischenspeicher. Unbekannt, falsch oder abgeschaltet sieht
    gleich aus (404)."""
    await enforce_rate_limit(request, "calendar-personal:address", *PERSONAL_PER_ADDRESS)
    await enforce_rate_limit(request, "calendar-personal:link", *PERSONAL_PER_LINK, subject=personal_calendar.token_hash(token)[:24])
    db = get_db()
    owner = await personal_calendar.owner_for(db, token)
    if not owner:
        raise HTTPException(404, NOT_FOUND, headers={"Cache-Control": PRIVATE_CACHE})
    items = await personal_calendar.personal_items(db, owner)
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0, "domain": 1}) or {}
    text = calendar_items.ics_feed(items, origin=public_origin(request, branding), name="THE LION SQUAD - eSPORTS: meine Termine")
    return Response(
        content=text,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'inline; filename="lionsquad-meine-termine.ics"', "Cache-Control": PRIVATE_CACHE,
                 "Referrer-Policy": "no-referrer"},
    )
