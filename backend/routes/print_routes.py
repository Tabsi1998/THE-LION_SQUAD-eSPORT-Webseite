"""Druck-PDFs aus Events und Turnieren (#2781): Flyer, Plakat, Stations-Aufsteller - druckfertig für Flyeralarm.

Events: Turnierleitung (``require_admin`` - wie das Bearbeiten des Events). Turniere: wer das Turnier leitet
(``require_lead_of``, wie die übrigen Turnier-PDFs). Die Prüfung (``…/print/check``) baut alle Fassungen und meldet,
was im Druck schwach wird (Bildauflösung, QR-Größe, ein QR-Code, der sich nicht lesen lässt), bevor jemand bei der
Druckerei bestellt.

Teil 2: Jede Fassung gibt es als PNG-Vorschau (``….png?page=N``) und als Bildschirm-PDF (``….pdf?screen=true``, RGB im
Endformat für Mail und Social). Am Event lassen sich Bild, Texte und Sponsoren nur für den Druck einstellen
(``…/print/settings``, gespeichert als ``print_settings``), leer heißt: wie in den Event-Angaben. Eine Station kann
einen eigenen Sponsor tragen (``sponsor_id``), sonst steht auf dem Aufsteller der erste Sponsor des Events.
"""

from __future__ import annotations

from typing import Literal, Optional

from auth import require_admin
from database import get_db
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from models import now_utc
from pdf_service import _local_upload_path
from pydantic import BaseModel, ConfigDict, Field
from routes import export_routes as exports
from routes.settings_routes import _public_social_links
from routes.tournament_common import require_lead_of
from services import print_layouts, print_render, print_sources, sponsor_images
from services import sponsor_utils as sponsors_util
from services.league_permissions import ANY
from services.print_kit import open_photo

print_router = APIRouter(prefix="/api/exports", tags=["exports"])

FlyerFormat = Literal["a6", "a5"]
PosterFormat = Literal["a3", "a2"]
HIDDEN_TOURNAMENT_STATUSES = ("draft", "cancelled")
SponsorMode = Literal["event", "custom", "none"]
PageNumber = Query(1, ge=1, le=500)


class PrintSettings(BaseModel):
    """Druck-Einstellungen eines Events: leere Felder heißen „wie in den Event-Angaben“."""

    model_config = ConfigDict(extra="forbid")

    photo_url: Optional[str] = Field(default=None, max_length=500)
    focus_x: Optional[int] = Field(default=None, ge=0, le=100)
    focus_y: Optional[int] = Field(default=None, ge=0, le=100)
    title: Optional[str] = Field(default=None, max_length=120)
    kicker: Optional[str] = Field(default=None, max_length=60)
    message: Optional[str] = Field(default=None, max_length=220)
    cta: Optional[str] = Field(default=None, max_length=40)
    sponsor_mode: SponsorMode = "event"
    sponsor_ids: list[str] = Field(default_factory=list, max_length=30)


async def _event_or_404(db, reference: str) -> dict:
    event = await db.events.find_one(
        {"$or": [{"id": reference}, {"slug": reference}]}, {"_id": 0}
    )
    if not event:
        raise HTTPException(404, "Event nicht gefunden.")
    return event


async def _tournament_or_404(db, reference: str) -> dict:
    tournament = await db.tournaments.find_one(
        {"$or": [{"id": reference}, {"slug": reference}]}, {"_id": 0}
    )
    if not tournament:
        raise HTTPException(404, "Turnier nicht gefunden.")
    return tournament


async def _event_sponsors(db, event: dict | None) -> list[dict]:
    """Freigegebene Sponsoren (aktiv, Vertrag läuft, „auf PDFs“), am Event gewählt oder dem Event zugeordnet, nach
    Stufe; dahinter die Partner des Events. Ohne Event: alle freigegebenen Sponsoren wie auf den übrigen PDFs.
    """
    sponsors = await exports._pdf_sponsors(db)
    settings = _settings_of(event)
    if settings["sponsor_mode"] == "none":
        return []
    if settings["sponsor_mode"] == "custom":
        # Eigene Auswahl nur für den Druck - weiter nur freigegebene Sponsoren, in der Reihenfolge der Stufen.
        sponsors = [s for s in sponsors if s.get("id") in settings["sponsor_ids"]]
    elif event is not None:
        if event.get("owned_by_club") is False or event.get("show_sponsors") is False:
            return []
        chosen = [sid for sid in event.get("sponsor_ids") or [] if sid]
        if chosen:
            sponsors = [s for s in sponsors if s.get("id") in chosen]
        else:
            sponsors = [
                s
                for s in sponsors
                if event.get("id") in (s.get("event_ids") or [])
                or (not s.get("event_ids") and sponsors_util.shows(s, "show_on_events"))
            ]
    rows = [_sponsor_row(s) for s in sponsors]
    partner_ids = [pid for pid in (event or {}).get("partner_ids") or [] if pid]
    if partner_ids:
        partners = await db.partners.find(
            {"id": {"$in": partner_ids}, "is_active": {"$ne": False}},
            {"_id": 0, "id": 1, "name": 1, "logo_url": 1, "dolibarr_images": 1},
        ).to_list(len(partner_ids))
        by_id = {p["id"]: p for p in partners}
        for pid in partner_ids:
            if pid in by_id:
                partner = by_id[pid]
                rows.append(
                    {
                        "name": partner.get("name") or "Partner",
                        "path": _local_upload_path(
                            sponsor_images.pick(partner, "logo", "light")[0]
                        ),
                    }
                )
    return rows


def _sponsor_row(sponsor: dict) -> dict:
    return {
        "id": sponsor.get("id"),
        "name": sponsor.get("name") or "Sponsor",
        "path": _local_upload_path(sponsor.get("logo_url")),
    }


def _settings_of(event: dict | None) -> dict:
    """Die gespeicherten Druck-Einstellungen, ergänzt um die Vorgaben (``PrintSettings``)."""
    stored = (event or {}).get("print_settings") or {}
    known = PrintSettings.model_fields
    return PrintSettings().model_dump() | {
        k: v for k, v in stored.items() if k in known
    }


async def _socials(db) -> list[str]:
    settings = await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}
    return print_sources.social_labels(await _public_social_links(db, settings))


async def _games(db, ids) -> dict[str, str]:
    ids = sorted({gid for gid in ids if gid})
    if not ids:
        return {}
    rows = await db.games.find(
        {"id": {"$in": ids}}, {"_id": 0, "id": 1, "name": 1}
    ).to_list(len(ids))
    return {row["id"]: row.get("name") or "" for row in rows}


def _photo(doc: dict):
    """Das Kopfbild als Foto - ein Banner im Stil „Logo“ füllt keine Fläche und bleibt weg."""
    if doc.get("banner_style") == "logo":
        return None
    return open_photo(_local_upload_path(doc.get("banner_url")))


def _focus(doc: dict) -> tuple[int, int]:
    return int(doc.get("banner_focus_x") or 50), int(doc.get("banner_focus_y") or 50)


def _print_photo(event: dict | None):
    """Das eigene Druckbild des Events samt Fokus, sonst ``None``."""
    settings = _settings_of(event)
    photo = (
        open_photo(_local_upload_path(settings.get("photo_url")))
        if settings.get("photo_url")
        else None
    )
    if photo is None:
        return None, None
    focus_x = settings.get("focus_x")
    focus_y = settings.get("focus_y")
    return photo, (
        50 if focus_x is None else focus_x,
        50 if focus_y is None else focus_y,
    )


async def event_data(db, event: dict) -> dict:
    branding = await exports._pdf_branding(db)
    tournaments = (
        await db.tournaments.find(
            {
                "event_id": event["id"],
                "status": {"$nin": list(HIDDEN_TOURNAMENT_STATUSES)},
            },
            {"_id": 0, "id": 1, "title": 1, "game_id": 1, "start_date": 1},
        )
        .sort("start_date", 1)
        .to_list(50)
    )
    games = await _games(db, [t.get("game_id") for t in tournaments])
    program = (
        print_sources.program_from_tournaments(tournaments, games)
        if tournaments
        else print_sources.program_from_text(event.get("program"))
    )
    kicker = " · ".join(
        dict.fromkeys(
            name
            for name in (games.get(t.get("game_id") or "") for t in tournaments)
            if name
        )
    )
    url = exports._pdf_absolute_url(
        f"/events/{event.get('slug') or event['id']}", branding
    )
    settings = _settings_of(event)
    photo, focus = _print_photo(event)
    data = {
        "title": print_sources.clean_text(event.get("name"), 120) or "Event",
        "kicker": print_sources.clean_text(kicker, 60),
        "label": "Event",
        "date_line": print_sources.date_line(
            event.get("start_date"), event.get("end_date")
        ),
        "time_line": print_sources.time_line(
            event.get("start_date"), event.get("door_time")
        ),
        "place_line": print_sources.place_line(event),
        "message": print_sources.first_paragraph(event.get("description")),
        "program": program,
        "url": url,
        "url_label": print_sources.url_label(url),
        "cta": "Jetzt anmelden" if event.get("has_registration") else "Alle Infos",
        "socials": await _socials(db),
        "sponsors": await _event_sponsors(db, event),
        "photo": photo or _photo(event),
        "focus": focus or _focus(event),
        "facts": [
            (print_sources.short_date(event.get("start_date")), "Datum"),
            (print_sources.clock(event.get("start_date")), "Beginn"),
            (print_sources.short_place(event), "Ort"),
            (
                str(event["max_participants"]) if event.get("max_participants") else "",
                "Plätze",
            ),
        ],
    }
    return data | print_sources.text_overrides(settings)


async def tournament_data(db, tournament: dict) -> dict:
    branding = await exports._pdf_branding(db)
    event = (
        await db.events.find_one({"id": tournament["event_id"]}, {"_id": 0})
        if tournament.get("event_id")
        else None
    )
    games = await _games(db, [tournament.get("game_id")])
    game = games.get(tournament.get("game_id") or "", "")
    place_source = {
        **(event or {}),
        **{k: v for k, v in tournament.items() if k == "location" and v},
    }
    url = exports._pdf_absolute_url(
        f"/tournaments/{tournament.get('slug') or tournament['id']}", branding
    )
    photo = _photo(tournament)
    focus = _focus(tournament)
    if photo is None and event:
        # Ohne eigenes Turnierbild: das Druckbild des Events, sonst sein Kopfbild.
        photo, focus = _print_photo(event)
        if photo is None:
            photo, focus = _photo(event), _focus(event)
    return {
        "title": print_sources.clean_text(tournament.get("title"), 120) or "Turnier",
        "kicker": print_sources.clean_text(game, 60),
        "label": "Turnier",
        "date_line": print_sources.date_line(tournament.get("start_date")),
        "time_line": print_sources.time_line(tournament.get("start_date")),
        "place_line": print_sources.place_line(place_source),
        "message": print_sources.first_paragraph(tournament.get("description"), 160),
        "url": url,
        "url_label": print_sources.url_label(url),
        "cta": "Jetzt anmelden",
        "sponsors": await _event_sponsors(db, event),
        "photo": photo,
        "focus": focus,
        "facts": [
            (print_sources.short_date(tournament.get("start_date")), "Datum"),
            (print_sources.clock(tournament.get("start_date")), "Start"),
            (print_sources.short_place(place_source), "Ort"),
            (
                (
                    str(tournament["max_participants"])
                    if tournament.get("max_participants")
                    else ""
                ),
                "Plätze",
            ),
        ],
    }


# Aufsteller: QR-Code zur Anmeldung (Entscheidung Obmann, 07.12.2026, #2781).
STAND_CTA = "Scannen und anmelden"


async def station_rows(db, tournament: dict, data: dict) -> list[dict]:
    stations = await db.stations.find(
        {"tournament_id": tournament["id"]}, {"_id": 0}
    ).to_list(500)
    stations.sort(key=lambda s: print_sources.natural_key(s.get("name")))
    games = await _games(db, [s.get("game_id") for s in stations])
    # Sponsor je Station: nur freigegebene (aktiv, Vertrag läuft, „auf PDFs“); sonst der erste Sponsor des Events.
    released = (
        {s["id"]: _sponsor_row(s) for s in await exports._pdf_sponsors(db)}
        if any(s.get("sponsor_id") for s in stations)
        else {}
    )
    return [
        {
            "name": s.get("name"),
            "device_type": s.get("device_type"),
            "notes": s.get("notes"),
            "game": games.get(s.get("game_id") or "") or data.get("kicker"),
            "sponsor": released.get(s.get("sponsor_id") or ""),
        }
        for s in stations
    ]


def _file(prefix: str, doc: dict, reference: str, fmt: str, ext: str = "pdf") -> str:
    name = exports._pdf_filename_part(
        doc.get("slug"), doc.get("id"), reference, fallback="druck"
    )
    return f"{prefix}_{fmt}_{name}.{ext}"


def _pdf_out(pdf: bytes, filename: str, title: str, screen: bool):
    """Druck-PDF oder - mit ``screen`` - die Bildschirm-Fassung (RGB, Endformat) für Mail und Social."""
    if screen:
        return exports._pdf_response(
            print_render.screen_pdf(pdf, title),
            filename.replace(".pdf", "_bildschirm.pdf"),
        )
    return exports._pdf_response(pdf, filename)


def _png_out(pdf: bytes, page: int) -> Response:
    """Vorschau einer Seite als PNG; die Seite gibt es nicht → 404."""
    try:
        png = print_render.preview_png(pdf, page)
    except IndexError:
        raise HTTPException(404, "Diese Seite gibt es im PDF nicht.")
    return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})


async def _event_build(
    db, event_id: str, kind: str, fmt: str
) -> tuple[dict, dict, bytes]:
    event = await _event_or_404(db, event_id)
    data = await event_data(db, event)
    build = print_layouts.event_flyer if kind == "flyer" else print_layouts.poster
    pdf, _ = build(data, fmt)
    return event, data, pdf


async def _tournament_build(
    db, reference: str, kind: str, fmt: str
) -> tuple[dict, dict, bytes]:
    tournament = await _tournament_or_404(db, reference)
    data = await tournament_data(db, tournament)
    if kind == "stations":
        data["cta"] = STAND_CTA
        pdf, _ = print_layouts.station_stands(
            data, await station_rows(db, tournament, data)
        )
    else:
        pdf, _ = print_layouts.poster(data, fmt)
    return tournament, data, pdf


@print_router.get("/events/{event_id}/print/flyer.pdf")
async def event_flyer_pdf(
    event_id: str,
    format: FlyerFormat = "a6",
    screen: bool = False,
    me: dict = Depends(require_admin()),
):
    event, data, pdf = await _event_build(get_db(), event_id, "flyer", format)
    return _pdf_out(pdf, _file("flyer", event, event_id, format), data["title"], screen)


@print_router.get("/events/{event_id}/print/flyer.png")
async def event_flyer_png(
    event_id: str,
    format: FlyerFormat = "a6",
    page: int = PageNumber,
    me: dict = Depends(require_admin()),
):
    _, _, pdf = await _event_build(get_db(), event_id, "flyer", format)
    return _png_out(pdf, page)


@print_router.get("/events/{event_id}/print/poster.pdf")
async def event_poster_pdf(
    event_id: str,
    format: PosterFormat = "a3",
    screen: bool = False,
    me: dict = Depends(require_admin()),
):
    event, data, pdf = await _event_build(get_db(), event_id, "poster", format)
    return _pdf_out(
        pdf, _file("plakat", event, event_id, format), data["title"], screen
    )


@print_router.get("/events/{event_id}/print/poster.png")
async def event_poster_png(
    event_id: str,
    format: PosterFormat = "a3",
    page: int = PageNumber,
    me: dict = Depends(require_admin()),
):
    _, _, pdf = await _event_build(get_db(), event_id, "poster", format)
    return _png_out(pdf, page)


@print_router.get("/events/{event_id}/print/check")
async def event_print_check(event_id: str, me: dict = Depends(require_admin())):
    db = get_db()
    data = await event_data(db, await _event_or_404(db, event_id))
    items = []
    for kind, fmt, build, label in (
        ("flyer", "a6", print_layouts.event_flyer, "Flyer A6"),
        ("flyer", "a5", print_layouts.event_flyer, "Flyer A5"),
        ("poster", "a3", print_layouts.poster, "Plakat A3"),
        ("poster", "a2", print_layouts.poster, "Plakat A2"),
    ):
        pdf, warnings = build(data, fmt)
        items.append(_checked(kind, fmt, pdf, warnings, data["url"], label))
    return _check_summary(data, items)


async def _released_sponsors(db) -> list[dict]:
    return [
        {"id": s["id"], "name": s.get("name") or "Sponsor"}
        for s in await exports._pdf_sponsors(db)
        if s.get("id")
    ]


async def _settings_view(db, event: dict) -> dict:
    data = await event_data(db, {**event, "print_settings": {}})
    return {
        "settings": _settings_of(event),
        # Was ohne eigene Einstellung auf dem Blatt steht - für die Platzhalter im Formular.
        "defaults": {
            "title": data["title"],
            "kicker": data["kicker"],
            "message": data["message"],
            "cta": data["cta"],
            "photo_url": (
                None
                if event.get("banner_style") == "logo"
                else event.get("banner_url") or None
            ),
            "sponsors": [row["name"] for row in data["sponsors"]],
        },
        "sponsors": await _released_sponsors(db),
    }


@print_router.get("/events/{event_id}/print/settings")
async def event_print_settings(event_id: str, me: dict = Depends(require_admin())):
    db = get_db()
    return await _settings_view(db, await _event_or_404(db, event_id))


@print_router.put("/events/{event_id}/print/settings")
async def save_event_print_settings(
    event_id: str, body: PrintSettings, me: dict = Depends(require_admin())
):
    db = get_db()
    event = await _event_or_404(db, event_id)
    settings = body.model_dump()
    for key in ("photo_url", *print_sources.TEXT_LIMITS):
        settings[key] = (settings.get(key) or "").strip() or None
    if settings["photo_url"] and _local_upload_path(settings["photo_url"]) is None:
        raise HTTPException(422, "Das Druckbild muss ein hochgeladenes Bild sein.")
    ids = list(dict.fromkeys(sid for sid in settings["sponsor_ids"] if sid))
    known = (
        {
            row["id"]
            for row in await db.sponsors.find(
                {"id": {"$in": ids}}, {"_id": 0, "id": 1}
            ).to_list(len(ids) + 1)
        }
        if ids
        else set()
    )
    settings["sponsor_ids"] = [sid for sid in ids if sid in known]
    await db.events.update_one(
        {"id": event["id"]},
        {"$set": {"print_settings": settings, "updated_at": now_utc().isoformat()}},
    )
    return await _settings_view(db, {**event, "print_settings": settings})


@print_router.get("/print/sponsors")
async def print_sponsors(me: dict = Depends(require_admin())):
    """Freigegebene Sponsoren für die Auswahl am Druck und an der Station."""
    return await _released_sponsors(get_db())


@print_router.get("/tournaments/{slug_or_id}/print/poster.pdf")
async def tournament_poster_pdf(
    slug_or_id: str,
    format: PosterFormat = "a3",
    screen: bool = False,
    me: dict = Depends(require_lead_of(ANY, "slug_or_id")),
):
    tournament, data, pdf = await _tournament_build(
        get_db(), slug_or_id, "poster", format
    )
    return _pdf_out(
        pdf, _file("plakat", tournament, slug_or_id, format), data["title"], screen
    )


@print_router.get("/tournaments/{slug_or_id}/print/poster.png")
async def tournament_poster_png(
    slug_or_id: str,
    format: PosterFormat = "a3",
    page: int = PageNumber,
    me: dict = Depends(require_lead_of(ANY, "slug_or_id")),
):
    _, _, pdf = await _tournament_build(get_db(), slug_or_id, "poster", format)
    return _png_out(pdf, page)


@print_router.get("/tournaments/{slug_or_id}/print/stations.pdf")
async def tournament_stands_pdf(
    slug_or_id: str,
    screen: bool = False,
    me: dict = Depends(require_lead_of(ANY, "slug_or_id")),
):
    tournament, data, pdf = await _tournament_build(
        get_db(), slug_or_id, "stations", "a4-quer"
    )
    return _pdf_out(
        pdf,
        _file("aufsteller", tournament, slug_or_id, "a4-quer"),
        f"Stationen – {data['title']}",
        screen,
    )


@print_router.get("/tournaments/{slug_or_id}/print/stations.png")
async def tournament_stands_png(
    slug_or_id: str,
    page: int = PageNumber,
    me: dict = Depends(require_lead_of(ANY, "slug_or_id")),
):
    _, _, pdf = await _tournament_build(get_db(), slug_or_id, "stations", "a4-quer")
    return _png_out(pdf, page)


@print_router.get("/tournaments/{slug_or_id}/print/check")
async def tournament_print_check(
    slug_or_id: str, me: dict = Depends(require_lead_of(ANY, "slug_or_id"))
):
    db = get_db()
    tournament = await _tournament_or_404(db, slug_or_id)
    data = await tournament_data(db, tournament)
    stations = await station_rows(db, tournament, data)
    items = []
    for fmt in ("a3", "a2"):
        pdf, warnings = print_layouts.poster(data, fmt)
        items.append(
            _checked("poster", fmt, pdf, warnings, data["url"], f"Plakat {fmt.upper()}")
        )
    pdf, warnings = print_layouts.station_stands({**data, "cta": STAND_CTA}, stations)
    # Alle Aufsteller tragen denselben Code - die erste Seite reicht für die Lesbarkeit.
    items.append(
        _checked(
            "stations", "a4-quer", pdf, warnings, data["url"], "Aufsteller", pages=[1]
        )
    )
    summary = _check_summary(data, items)
    summary["stations"] = len(stations)
    summary["station_sponsors"] = sum(1 for row in stations if row.get("sponsor"))
    if not stations:
        summary["hints"].append(
            "Keine Stationen am Turnier – der Aufsteller kommt als leeres Schild zum Beschriften."
        )
    return summary


def _checked(
    kind: str,
    fmt: str,
    pdf: bytes,
    warnings: list[str],
    url: str,
    label: str,
    pages: list[int] | None = None,
) -> dict:
    """Ein Prüfeintrag: Warnungen aus dem Bau plus die QR-Prüfung durch Dekodieren des gerasterten Blatts."""
    qr_warning = print_render.check_qr(pdf, url, label, pages)
    return {
        "kind": kind,
        "format": fmt,
        "warnings": [*warnings, *([qr_warning] if qr_warning else [])],
        "qr_ok": qr_warning is None,
        "pages": print_render.page_count(pdf),
    }


def _check_summary(data: dict, items: list[dict]) -> dict:
    hints = []
    if data.get("photo") is None:
        hints.append(
            "Kein Foto hinterlegt – die Vorlagen nutzen den dunklen Vereinsgrund."
        )
    if not data.get("sponsors"):
        hints.append("Keine freigegebenen Sponsoren – das Sponsorenband entfällt.")
    if not data.get("date_line"):
        hints.append("Kein Datum gesetzt.")
    return {
        "items": items,
        "warnings": sorted({warning for item in items for warning in item["warnings"]}),
        "hints": hints,
        "sponsors": [row["name"] for row in data.get("sponsors") or []],
        "url": data["url"],
        "qr_ok": all(item["qr_ok"] for item in items),
    }
