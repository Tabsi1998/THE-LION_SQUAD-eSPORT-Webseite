"""Druck-PDFs aus Events und Turnieren (#2781): Flyer, Plakat, Stations-Aufsteller - druckfertig für Flyeralarm.

Events: Turnierleitung (``require_admin`` - wie das Bearbeiten des Events). Turniere: wer das Turnier leitet
(``require_lead_of``, wie die übrigen Turnier-PDFs). Die Prüfung (``…/print/check``) baut alle Fassungen und meldet,
was im Druck schwach wird (Bildauflösung, QR-Größe), bevor jemand bei der Druckerei bestellt.
"""

from __future__ import annotations

from typing import Literal

from auth import require_admin
from database import get_db
from fastapi import APIRouter, Depends, HTTPException
from pdf_service import _local_upload_path
from routes import export_routes as exports
from routes.settings_routes import _public_social_links
from routes.tournament_common import require_lead_of
from services import print_layouts, print_sources, sponsor_images
from services import sponsor_utils as sponsors_util
from services.league_permissions import ANY
from services.print_kit import open_photo

print_router = APIRouter(prefix="/api/exports", tags=["exports"])

FlyerFormat = Literal["a6", "a5"]
PosterFormat = Literal["a3", "a2"]
HIDDEN_TOURNAMENT_STATUSES = ("draft", "cancelled")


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
    if event is not None:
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
    rows = [
        {
            "name": s.get("name") or "Sponsor",
            "path": _local_upload_path(s.get("logo_url")),
        }
        for s in sponsors
    ]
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
    return {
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
        "photo": _photo(event),
        "focus": _focus(event),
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
    photo = _photo(tournament) or (_photo(event) if event else None)
    focus = _focus(tournament if tournament.get("banner_url") else (event or {}))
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


async def station_rows(db, tournament: dict, data: dict) -> list[dict]:
    stations = await db.stations.find(
        {"tournament_id": tournament["id"]}, {"_id": 0}
    ).to_list(500)
    stations.sort(key=lambda s: print_sources.natural_key(s.get("name")))
    games = await _games(db, [s.get("game_id") for s in stations])
    return [
        {
            "name": s.get("name"),
            "notes": s.get("notes"),
            "game": games.get(s.get("game_id") or "") or data.get("kicker"),
        }
        for s in stations
    ]


def _file(prefix: str, doc: dict, reference: str, fmt: str) -> str:
    name = exports._pdf_filename_part(
        doc.get("slug"), doc.get("id"), reference, fallback="druck"
    )
    return f"{prefix}_{fmt}_{name}.pdf"


@print_router.get("/events/{event_id}/print/flyer.pdf")
async def event_flyer_pdf(
    event_id: str, format: FlyerFormat = "a6", me: dict = Depends(require_admin())
):
    db = get_db()
    event = await _event_or_404(db, event_id)
    pdf, _ = print_layouts.event_flyer(await event_data(db, event), format)
    return exports._pdf_response(pdf, _file("flyer", event, event_id, format))


@print_router.get("/events/{event_id}/print/poster.pdf")
async def event_poster_pdf(
    event_id: str, format: PosterFormat = "a3", me: dict = Depends(require_admin())
):
    db = get_db()
    event = await _event_or_404(db, event_id)
    pdf, _ = print_layouts.poster(await event_data(db, event), format)
    return exports._pdf_response(pdf, _file("plakat", event, event_id, format))


@print_router.get("/events/{event_id}/print/check")
async def event_print_check(event_id: str, me: dict = Depends(require_admin())):
    db = get_db()
    data = await event_data(db, await _event_or_404(db, event_id))
    items = []
    for kind, fmt, build in (
        ("flyer", "a6", print_layouts.event_flyer),
        ("flyer", "a5", print_layouts.event_flyer),
        ("poster", "a3", print_layouts.poster),
        ("poster", "a2", print_layouts.poster),
    ):
        _, warnings = build(data, fmt)
        items.append({"kind": kind, "format": fmt, "warnings": warnings})
    return _check_summary(data, items)


@print_router.get("/tournaments/{slug_or_id}/print/poster.pdf")
async def tournament_poster_pdf(
    slug_or_id: str,
    format: PosterFormat = "a3",
    me: dict = Depends(require_lead_of(ANY, "slug_or_id")),
):
    db = get_db()
    tournament = await _tournament_or_404(db, slug_or_id)
    pdf, _ = print_layouts.poster(await tournament_data(db, tournament), format)
    return exports._pdf_response(pdf, _file("plakat", tournament, slug_or_id, format))


@print_router.get("/tournaments/{slug_or_id}/print/stations.pdf")
async def tournament_stands_pdf(
    slug_or_id: str, me: dict = Depends(require_lead_of(ANY, "slug_or_id"))
):
    db = get_db()
    tournament = await _tournament_or_404(db, slug_or_id)
    data = await tournament_data(db, tournament)
    data["cta"] = "Turnierseite & Check-in"
    pdf, _ = print_layouts.station_stands(
        data, await station_rows(db, tournament, data)
    )
    return exports._pdf_response(
        pdf, _file("aufsteller", tournament, slug_or_id, "a4-quer")
    )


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
        _, warnings = print_layouts.poster(data, fmt)
        items.append({"kind": "poster", "format": fmt, "warnings": warnings})
    _, warnings = print_layouts.station_stands(data, stations)
    items.append({"kind": "stations", "format": "a4-quer", "warnings": warnings})
    summary = _check_summary(data, items)
    summary["stations"] = len(stations)
    if not stations:
        summary["hints"].append(
            "Keine Stationen am Turnier – der Aufsteller kommt als leeres Schild zum Beschriften."
        )
    return summary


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
    }
