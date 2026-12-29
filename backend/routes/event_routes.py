"""Event routes — Vereins-CMS Phase 3."""
from fastapi import APIRouter, HTTPException, Depends, Request, Response
from fastapi.responses import RedirectResponse
from typing import Optional
from contextlib import AsyncExitStack
from datetime import datetime, timezone
from urllib.parse import quote, urlencode
from database import get_db
from auth import require_admin, get_optional_user, get_current_user
from services.visibility import user_can_see
from services.visibility import lead_can_see
from services.access_links import is_companion_link, public_access_link_payload, touch_access_link, validate_access_link
from services.content_embed_service import resolve_content_embeds
from services.public_phase import derive_public_phase
from services.competition_read import load_competition_read_model, observe_structure_read
from services.competition_standings import games_won_text, place_paths, standings_for_structure
from services.sponsor_utils import dedupe_public_sponsors
from services.profile_avatars import visible_avatars
from services import event_day_before, event_entry, news_channels, partner_pages
from services.notification_preferences import enqueue_newsletter_for_item
from services.slug_utils import apply_slug_history, find_by_slug_or_history, slug_source_for_update, unique_slug
from services import billing_orders, event_changes, event_days, event_facts, event_locations, event_minimum, event_notifications, event_play_along, event_program, event_registration, event_rewards, pricing
from services.event_recap import ENDED_EVENT_STATUSES
from services import duty_roster, event_companions, event_parent, event_place_plans, event_polls, event_sites, event_tally
from services.billing_amounts import public_payment_state
from services.event_public import public_competition, public_event
from services.event_registration import RegistrationError
from services.mutation_lock import MutationLockBusy, mutation_lock
from services.change_events import reset_scope_cache
from services.permissions import areas_for, can_use_area, needs_mfa, user_has_area
from services.permissions import is_confirmed_tournament_lead
from models import (REGISTRATION_LIMIT, GROUP_LIMIT, EventCreate, EventUpdate, EventPlayAlongCreate, EventRegistrationCreate, EventRegistrationSelfUpdate,
                    EventRegistrationUpdate, now_utc, new_id)
from services.date_text import to_utc_iso, as_utc

router = APIRouter(prefix="/api/events", tags=["events"])
admin_router = APIRouter(prefix="/api/admin/events", tags=["events"])
# Events gehören zur Turnierleitung (Bereich „tournaments“); Moderatoren moderieren.
STAFF_ROLES = {"tournament_admin", "club_admin", "superadmin"}
LEGACY_SPONSOR_TIERS = {"supporter": "bronze", "partner": "bronze"}
ACTIVE_EVENT_REGISTRATION_STATUSES = {"registered", "checked_in"}
PUBLIC_EVENT_REGISTRATION_STATUSES = {"registered", "checked_in", "waitlist"}
ADMIN_EVENT_REGISTRATION_STATUSES = {"registered", "checked_in", "waitlist", "cancelled", "no_show"}
REOPENING_STATUSES = {"registered", "checked_in", "waitlist"}
EVENT_CANCELLED_DETAIL = "Das Event ist abgesagt – die Anmeldung lässt sich nicht wieder aktivieren. Zuerst die Absage zurücknehmen."
# Absage, während eine abgelaufene Abstimmung gesperrt ist (#2627): nichts gespeichert, gleich noch einmal.
POLL_BUSY_DETAIL = "Gerade wird das Ergebnis einer Abstimmung festgeschrieben – bitte gleich noch einmal absagen. Gespeichert ist noch nichts."
LIVE_POLL_BUSY_DETAIL = "Gerade wird live abgestimmt – bitte gleich noch einmal speichern. Gespeichert ist noch nichts."


async def _user_can_see(user: dict | None, visibility: str) -> bool:
    return await user_can_see(user, visibility)


async def _lead_can_see(user: dict | None, visibility: str) -> bool:
    """Events, Turniere und Fast Laps sieht die Turnierleitung auch mit „Nur Mitglieder“ (#1350) - sie legt sie an und
    checkt ein. Alben und News am Event folgen weiter der Regel für Mitglieder-Inhalte."""
    return await lead_can_see(user, visibility)


async def _filter_related(items: list[dict], user: dict | None, kind: str, access: str | None = None) -> list[dict]:
    out: list[dict] = []
    is_staff = is_confirmed_tournament_lead(user)
    db = get_db()
    target_type = "fastlap" if kind == "fastlap" else kind
    for item in items:
        access_link = await validate_access_link(db, access, target_type, item.get("id"), user, "view")
        has_access = bool(access_link)
        if item.get("status") == "draft" and not (is_staff or has_access):
            continue
        if kind == "tournament" and item.get("is_public") is False and not (is_staff or has_access):
            continue
        if has_access or await _lead_can_see(user, item.get("visibility") or "public"):
            phase_kind = "f1" if kind == "fastlap" else kind
            item["public_phase"] = derive_public_phase(item, phase_kind)
            if access_link:
                item["access_link"] = public_access_link_payload(access_link)
            out.append(item)
    return out


def _parse_dt(value):
    """Ein gespeicherter Zeitpunkt in UTC - ohne Zone gilt die Wiener Uhr (#1568, ``date_text.as_utc``)."""
    return as_utc(value)


def _normalize_sponsor_tier(tier: str | None) -> str:
    if not tier:
        return "bronze"
    if tier in {"main", "platinum", "gold", "silver", "bronze"}:
        return tier
    return LEGACY_SPONSOR_TIERS.get(tier, "bronze")


def _sponsor_show_on_events(sponsor: dict) -> bool:
    # Ohne gesetzten Haken gilt die Vorgabe der Stufe - dieselbe Quelle wie Website, PDFs und Sponsoring-Bericht (#2723).
    from services.sponsor_utils import shows

    return shows(sponsor, "show_on_events")


def _event_phase(event: dict) -> dict:
    return derive_public_phase(event, "event")


def _published_now(post: dict) -> bool:
    published_at = _parse_dt(post.get("published_at"))
    return not published_at or published_at <= now_utc()


def _page_items(items: list[dict], limit: int, offset: int, paged: bool):
    safe_limit = max(1, min(int(limit or 48), 200))
    safe_offset = max(0, int(offset or 0))
    page = items[safe_offset:safe_offset + safe_limit]
    if not paged:
        return page
    return {"items": page, "total": len(items), "limit": safe_limit, "offset": safe_offset}


def _compact_event(event: dict) -> dict:
    return {
        "id": event.get("id"),
        "name": event.get("name"),
        "slug": event.get("slug"),
        "description": event.get("description"),
        "banner_url": event.get("banner_url"),
        "event_type": event.get("event_type"),
        "status": event.get("status"),
        "visibility": event.get("visibility"),
        "start_date": event.get("start_date"),
        "end_date": event.get("end_date"),
        "location": event.get("location"),
        "has_registration": bool(event.get("has_registration")),
        "registration_url": event.get("registration_url"),
        "max_participants": event.get("max_participants"),
        "registration_summary": event.get("registration_summary"),
        "public_phase": event.get("public_phase"),
        "event_phase": event.get("event_phase"),
        "schedule": event.get("schedule"),
        # Event-Karte (#1689): „ab 12 €“ bzw. „frei“ beim fremden Veranstalter; ``None`` bei eigenen Events.
        "external_entry": event_entry.entry_view(event),
    }


def _safe_news_slug(text: str | None) -> str:
    value = (text or "event-rueckblick").lower()
    replacements = {
        "ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss",
        "Ä": "ae", "Ö": "oe", "Ü": "ue",
    }
    for source, target in replacements.items():
        value = value.replace(source, target)
    chars = []
    dash = False
    for char in value:
        if char.isalnum():
            chars.append(char)
            dash = False
        elif not dash:
            chars.append("-")
            dash = True
    return "".join(chars).strip("-")[:80] or "event-rueckblick"


def _registration_name(registration: dict | None) -> str:
    if not registration:
        return "Offen"
    user = registration.get("user") or {}
    return (
        registration.get("display_name")
        or registration.get("ingame_name")
        or user.get("display_name")
        or user.get("username")
        or "Teilnehmer"
    )


def _format_podium(rows: list[dict], empty: str = "Noch kein Podium eingetragen.") -> list[str]:
    if not rows:
        return [f"- {empty}"]
    lines = []
    for row in rows[:3]:
        detail = row.get("detail")
        suffix = f" - {detail}" if detail else ""
        lines.append(f"- Platz {row['rank']}: {row['name']}{suffix}")
    return lines


async def _find_event(slug_or_id: str) -> tuple[dict | None, bool]:
    db = get_db()
    return await find_by_slug_or_history(db.events, slug_or_id, {"_id": 0})


def _registration_seats(registration: dict) -> int:
    return event_registration.seats(registration)


INTERNAL_NOTE_LEAD_ONLY = "Die interne Notiz gehört der Turnierleitung."


def _sees_internal_note(user: dict | None, areas: set[str]) -> bool:
    """Die eine Regel für die interne Notiz einer Anmeldung (#2127, #2591) - fürs Lesen und fürs Schreiben: nur die
    Turnierleitung (Rolle, Freigabe oder Bereich, mit bestätigter Zwei-Faktor-Anmeldung). Der Vorstand (Bereich
    Vereinsverwaltung) sieht die Teilnehmer, aber nicht die Notiz - und schreibt sie darum auch nicht."""
    return is_confirmed_tournament_lead(user) or "tournaments" in areas


async def _note_areas(user: dict | None) -> set[str]:
    # Adminbereiche zählen nur mit bestätigter Zwei-Faktor-Anmeldung (#291) - wie in ``_attach_event_registrations``.
    return await areas_for(user) if user and not needs_mfa(user) else set()


async def _visible_avatars(db, registrations: list[dict], viewer: dict | None) -> dict[str, str]:
    """Profilbilder für die Teilnehmerliste (#2676) nach der gemeinsamen Regel (``profile_avatars.visible_avatars``): das
    eigene immer, sonst nur bei einem gelisteten Profil - für jede Liste gleich, öffentlich, für Mitglieder und für die
    Verwaltung. An der Tür Eingetragene (#2127) und Begleitpersonen haben kein Konto in der Liste und bekommen nie ein
    Bild; eine anonymisierte Anmeldung auch nicht, selbst wenn das Konto noch da wäre."""
    ids = [
        row["user_id"] for row in registrations
        if row.get("user_id") and not row.get("walk_in") and not row.get("anonymized_at")
    ]
    return await visible_avatars(db, ids, viewer)


def _public_event_registration(registration: dict, is_staff: bool = False, with_price: bool | None = None,
                               avatars: dict[str, str] | None = None) -> dict:
    """Eine Anmeldung, wie andere sie sehen dürfen.

    `is_staff` gibt Status, Begleitpersonen, E-Mail und Notiz frei; `with_price` den eingefrorenen
    Preis (ohne Angabe: wie `is_staff`). Der Vorstand sieht die Teilnehmer, aber kein Geld (#397).
    `avatars` (nur die Teilnehmerliste, #2676): die Bilder aus ``_visible_avatars`` - dann steht `avatar_url` an jeder
    Zeile, ohne sichtbares Profil leer.
    """
    payload = {
        "id": registration.get("id"),
        "user_id": registration.get("user_id"),
        "display_name": registration.get("display_name"),
        "status": registration.get("status"),
        "companion_count": int(registration.get("companion_count") or 0),
        "seat_count": _registration_seats(registration),
        "created_at": registration.get("created_at"),
        "updated_at": registration.get("updated_at"),
    }
    if avatars is not None:
        payload["avatar_url"] = avatars.get(registration.get("user_id") or "")
    if registration.get("anonymized_at") and not registration.get("walk_in"):
        # Gelöschtes Konto (#2676): Web und App zeigen ein neutrales Symbol statt der Anfangsbuchstaben. Der Name sagt es ohnehin
        # („Gelöschter User“); an der Tür Eingetragene, deren Name nach der Frist geschwärzt ist, sind kein gelöschtes Konto.
        payload["deleted"] = True
    if registration.get("cancelled_with_event"):
        # Mit dem Event abgesagt (#2118): die Seite sagt „abgesagt“ statt „Du bist dabei“.
        payload["cancelled_with_event"] = True
    snapshot = registration.get("price_snapshot")
    if snapshot and (is_staff if with_price is None else with_price):
        # Nur die eigene Anmeldung (is_staff=True in own_registration) und die Verwaltung sehen den
        # eingefrorenen Preis - in der öffentlichen Teilnehmerliste steht kein Geld. Dolibarr-Nummern nie.
        payload["price"] = {
            "total_cents": snapshot.get("total_cents"), "currency": snapshot.get("currency"),
            "positions": [{k: line.get(k) for k in ("key", "label", "quantity", "unit_cents", "total_cents", "optional")} for line in snapshot.get("positions") or []],
            "accepted_at": snapshot.get("accepted_at"), "billing_status": registration.get("billing_status") or "pending",
            "invoice_ref": registration.get("invoice_ref"), "invoice_status": registration.get("invoice_status"),
            "payment_state": public_payment_state(registration.get("payment_state")),
        }
    if is_staff:
        payload["email"] = registration.get("email")
        payload["note"] = registration.get("note")
        payload["internal_note"] = registration.get("internal_note")
        # Begleitpersonen mit Namen (#2615): nur für die Verwaltung und die eigene Anmeldung - die öffentliche Liste zeigt
        # nie, wer mitkommt, nur die Zahl der Plätze.
        if event_companions.is_named(registration):
            payload["companions"] = [event_companions.staff_view(item) for item in event_companions.companions_of(registration)]
        # „Komme nur zu …“ (#2636): die Leitung sieht, wer welchen Standort abgewählt hat.
        if registration.get("skipped_locations"):
            payload["skipped_locations"] = list(registration["skipped_locations"])
    return payload


async def _event_registration_summary(event: dict, exclude_registration_id: str | None = None) -> dict:
    return await event_registration.summary(get_db(), event, exclude_registration_id)


async def _tournament_recap_podium(db, tournament: dict) -> list[dict]:
    regs = await db.tournament_registrations.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(REGISTRATION_LIMIT)
    reg_map = {reg["id"]: reg for reg in regs}
    read_model = await load_competition_read_model(db, tournament["id"])
    structure = read_model.structure_snapshot()
    observe_structure_read(structure, surface="event_recap")
    groups = []
    if tournament.get("format") == "groups":
        groups = await db.tournament_groups.find(
            {"tournament_id": tournament["id"]},
            {"_id": 0},
        ).to_list(GROUP_LIMIT)
    rows = standings_for_structure(tournament, structure, regs, groups=groups)
    if tournament.get("format") == "groups":
        rows = [row for group in rows for row in group.get("standings") or []]
    rows = [
        row for row in rows
        if row.get("played")
        or row.get("furthest_round")
        or row.get("wins")
        or row.get("won")
        or row.get("losses")
    ]
    # Im Baum (#2336) steht zuerst, wie der Platz zustande kam - dieselbe Rechnung wie Rangliste und Rückblick-Seite.
    paths = place_paths(structure.get("matches") or [], read_model.stages, tournament, regs)
    podium = []
    for index, row in enumerate(rows[:3], start=1):
        reg = reg_map.get(row.get("registration_id"))
        if not reg:
            continue
        detail_bits = []
        wins = row.get("wins") if row.get("wins") is not None else row.get("won")
        path = paths.get(row.get("registration_id"))
        if path:
            podium.append({"rank": index, "name": _registration_name(reg), "detail": f"{path} ({games_won_text(wins)})"})
            continue
        if wins:
            detail_bits.append(f"{wins} {'Sieg' if wins == 1 else 'Siege'}")
        points = row.get("points")
        if points:
            detail_bits.append(f"{points} {'Punkt' if points == 1 else 'Punkte'}")
        podium.append({"rank": index, "name": _registration_name(reg), "detail": ", ".join(detail_bits)})
    return podium


async def _fastlap_recap_podium(db, challenge: dict) -> list[dict]:
    """Podest im Rückblick-Bericht - dieselbe Rechnung wie die Rückblick-Seite (#1584, services/event_recap.py): mit
    einer Strecke die schnellsten gültigen Zeiten, mit mehreren die Wertung über alle Strecken."""
    from services.event_recap import fastlap_podium, fastlap_summaries, load_users
    from services.profile_avatars import hidden_names, listed_accounts

    summary = (await fastlap_summaries(db, [challenge])).get(challenge["id"])
    if not summary or not summary["tracks"]:
        return []
    users = await load_users(db, summary["drivers"])
    # Der Entwurf wird eine öffentliche News (#2700): Namen nur bei gelistetem Profil, wie die Bestenliste für Fremde.
    listed = await listed_accounts(db, summary["drivers"])
    result = fastlap_podium(summary, users, listed, await hidden_names(db, set(summary["drivers"]) - listed))
    suffix = f" auf {result['track']}" if result.get("track") else ""
    return [{"rank": row["rank"], "name": row["name"], "detail": f"{row['detail']}{suffix}" if row.get("detail") else ""}
            for row in result["podium"]]


async def _build_event_recap_payload(db, event: dict) -> dict:
    tournaments = await db.tournaments.find({"event_id": event["id"]}, {"_id": 0}).sort("start_date", 1).to_list(200)
    challenges = await db.f1_challenges.find({"event_id": event["id"]}, {"_id": 0}).sort("start_date", 1).to_list(200)
    albums = await db.gallery_albums.find({"event_id": event["id"]}, {"_id": 0}).sort("order_index", 1).to_list(50)
    event_date = ""
    parsed_start = _parse_dt(event.get("start_date"))
    if parsed_start:
        from services.date_text import format_moment

        event_date = format_moment(parsed_start, time=False)
    lines = [
        f"## Rückblick {event.get('name') or 'Event'}",
        "",
        "Kurzes Fazit hier ergaenzen: Stimmung, Highlights, Besonderheiten und Danke an alle Beteiligten.",
        "",
    ]
    if event_date or event.get("location"):
        lines.extend([
            "## Eckdaten",
            "",
            f"- Datum: {event_date or 'Noch ergaenzen'}",
            f"- Ort: {event.get('location') or event.get('city') or 'Noch ergaenzen'}",
            "",
        ])
    if tournaments:
        lines.extend(["## Turnier-Ergebnisse", ""])
        for tournament in tournaments:
            lines.append(f"### {tournament.get('title') or 'Turnier'}")
            lines.extend(_format_podium(await _tournament_recap_podium(db, tournament)))
            if tournament.get("slug"):
                lines.append(f"[[tournament:{tournament['slug']}]]")
            lines.append("")
    if challenges:
        lines.extend(["## Fast-Lap-Ergebnisse", ""])
        for challenge in challenges:
            lines.append(f"### {challenge.get('title') or 'Fast Lap'}")
            lines.extend(_format_podium(await _fastlap_recap_podium(db, challenge), empty="Noch keine gültigen Zeiten eingetragen."))
            if challenge.get("slug"):
                lines.append(f"[[fastlap:{challenge['slug']}]]")
            lines.append("")
    if albums:
        lines.extend(["## Galerie", ""])
        for album in albums[:5]:
            if album.get("slug"):
                lines.append(f"- [{album.get('title') or 'Album'}](/galerie/{album['slug']})")
            else:
                lines.append(f"- {album.get('title') or 'Album'}")
        lines.append("")
    lines.extend([
        "## Danke",
        "",
        "Danke an alle Spieler, Besucher, Helfer, Partner und Sponsoren. Wir sehen uns beim nächsten Event.",
    ])
    return {
        "content": "\n".join(lines).strip(),
        "linked_tournament_ids": [t["id"] for t in tournaments],
        "linked_f1_challenge_ids": [c["id"] for c in challenges],
        "albums": albums,
    }


def _event_registration_open(event: dict) -> bool:
    return event_registration.registration_open(event)


def _validated_companion_count(event: dict, value: int | None) -> int:
    try:
        return event_registration.validated_companion_count(event, value)
    except RegistrationError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail)


async def _attach_event_registration_view(event: dict, user: dict | None) -> None:
    """Eigene Anmeldung und Teilnehmerliste - mit den Rechten, die der Server kennt (#397).

    Wer Turniere leitet (Bereich `tournaments`, damit auch die Staff-Rollen) oder im Vorstand ist
    (Bereich `club`), sieht alle Anmeldungen mit Status, Begleitpersonen und Notiz; Geld nur, wer
    Finanzen hat oder eine Staff-Rolle (wie bisher). Einchecken darf nur die Turnierleitung - die
    App liest `participant_view` und `can_check_in`, statt Rollen selbst zu deuten.
    """
    db = get_db()
    is_staff = is_confirmed_tournament_lead(user)
    # Adminbereiche zählen hier wie überall nur mit bestätigter Zwei-Faktor-Anmeldung (#291).
    areas = await areas_for(user) if user and not needs_mfa(user) else set()
    manages = is_staff or bool(areas & {"tournaments", "club"})
    sees_price = is_staff or "finance" in areas
    event["own_registration"] = None
    if user:
        own = await db.event_registrations.find_one(
            {"event_id": event["id"], "user_id": user["id"]},
            {"_id": 0},
        )
        if own:
            # Ob die Person ihre Anmeldung noch zurückziehen (#1223) oder ändern (#2113) kann: bis zum Beginn, nicht
            # nach dem Check-in - dieselbe Regel, die der Dienst dabei prüft (Website, App und Discord).
            event["own_registration"] = _own_registration_view(event, own)
    if event.get("show_participants") or manages:
        statuses = ADMIN_EVENT_REGISTRATION_STATUSES if manages else PUBLIC_EVENT_REGISTRATION_STATUSES
        query = {"event_id": event["id"], "status": {"$in": list(statuses)}}
        if not manages:
            # An der Tür Eingetragene (#2127, EV17) haben nichts zugestimmt: ihr Name steht nur bei der Leitung.
            query["walk_in"] = {"$ne": True}
        regs = await db.event_registrations.find(query, {"_id": 0}).sort("created_at", 1).to_list(2000)
        # Gesichter (#2676): das eigene Bild immer, sonst nur bei sichtbarem Profil - für alle, die die Liste sehen, gleich.
        avatars = await _visible_avatars(db, regs, user)
        rows = [_public_event_registration(r, is_staff=manages, with_price=manages and sees_price, avatars=avatars) for r in regs]
        # Die interne Notiz gehört der Turnierleitung (#2127): der Vorstand sieht die Teilnehmer, aber nicht sie - auch die
        # Leitungsseite bleibt ihm verschlossen. Dieselbe Regel gilt beim Schreiben (``_sees_internal_note``, #2591).
        if not _sees_internal_note(user, areas):
            for row in rows:
                row.pop("internal_note", None)
        # Öffentlich steht die Warteliste für sich (#2127, EV10): „Angemeldet“ nennt nur, wer einen Platz hat - auch in
        # der App, die nur `registrations` liest. Die Verwaltung bekommt alle Stände in einer Liste.
        event["registrations"] = rows if manages else [row for row in rows if row["status"] != "waitlist"]
        if not manages:
            event["waitlist_registrations"] = [row for row in rows if row["status"] == "waitlist"]
    else:
        event["registrations"] = []
    event["participant_view"] = "staff" if manages else ("public" if event.get("show_participants") else "none")
    event["can_check_in"] = "tournaments" in areas


async def _attach_event_sponsors(event: dict) -> None:
    if event.get("owned_by_club") is False or event.get("show_sponsors") is False:
        event["sponsors"] = []
        return
    db = get_db()
    sponsor_ids = [sid for sid in event.get("sponsor_ids") or [] if sid]
    query: dict = {"is_active": {"$ne": False}}
    if sponsor_ids:
        query["id"] = {"$in": sponsor_ids}
    sponsors = await db.sponsors.find(query, {"_id": 0}).to_list(100)
    sponsors = [sponsor for sponsor in sponsors if _sponsor_show_on_events(sponsor)]
    if not sponsor_ids:
        filtered = []
        for sponsor in sponsors:
            sponsor["tier"] = _normalize_sponsor_tier(sponsor.get("tier"))
            event_ids = sponsor.get("event_ids") or []
            if (event_ids and event.get("id") in event_ids) or (not event_ids and _sponsor_show_on_events(sponsor)):
                filtered.append(sponsor)
        sponsors = filtered
    for sponsor in sponsors:
        sponsor["tier"] = _normalize_sponsor_tier(sponsor.get("tier"))
    sponsors.sort(key=lambda s: (s.get("order_index") or 0, s.get("name") or ""))
    event["sponsors"] = dedupe_public_sponsors(sponsors)


async def _decorate_event(event: dict, include_sponsors: bool = False) -> dict:
    event["public_phase"] = _event_phase(event)
    event["event_phase"] = event["public_phase"]
    # Mehrere Tage (#884): Überschrift, Tage mit Zeiten und der Satz zum Jetzt - für jede Liste und die Detailseite.
    event["schedule"] = event_days.schedule_view(event)
    if event.get("has_registration"):
        event["registration_summary"] = await _event_registration_summary(event)
    else:
        event["registration_summary"] = {
            "registered_count": 0,
            "waitlist_count": 0,
            "checked_in_count": 0,
            "checked_in_seats": 0,
            "admission_active": False,
            "no_show_count": 0,
            "cancelled_count": 0,
            "reserved_seats": 0,
            "waitlist_seats": 0,
            "companion_count": 0,
            "spots_left": event.get("max_participants"),
            "max_participants": event.get("max_participants"),
        }
    # Mindestanzahl bis zu einer Frist (#2614): der Stand aus derselben Rechnung wie die Plätze - nur, wenn eingestellt.
    minimum = event_minimum.view(event, event["registration_summary"])
    if minimum is not None:
        event["minimum"] = minimum
    if include_sponsors:
        await _attach_event_sponsors(event)
        # Partner II (#469): Partnervereine beim Event, Kurzform mit Link auf die Partnerseite.
        await partner_pages.attach_partners(get_db(), event)
    return event


@router.get("")
async def list_events(
    status: Optional[str] = None,
    event_type: Optional[str] = None,
    upcoming: bool = False,
    include_drafts: bool = False,
    compact: bool = False,
    limit: int = 48,
    offset: int = 0,
    paged: bool = False,
    user: dict | None = Depends(get_optional_user),
):
    db = get_db()
    is_admin = is_confirmed_tournament_lead(user)
    q: dict = {}
    if status:
        if status == "draft" and not (include_drafts and is_admin):
            return []
        q["status"] = status
    elif not (include_drafts and is_admin):
        # Public views hide drafts even when an admin is logged in.
        q["status"] = {"$ne": "draft"}
    if event_type:
        q["event_type"] = event_type
    if upcoming:
        # Abgesagte bleiben bis zum Termin stehen (#2127, EV3): die Karte trägt das Kennzeichen „Abgesagt“.
        q["status"] = {"$nin": ["completed", "archived"]}
        if not is_admin:
            q["status"]["$nin"].append("draft")
    projection = {"_id": 0}
    if compact:
        projection = {
            "_id": 0, "id": 1, "name": 1, "slug": 1, "description": 1,
            "banner_url": 1, "event_type": 1, "status": 1, "visibility": 1,
            "start_date": 1, "end_date": 1, "location": 1, "has_registration": 1, "registration_url": 1,
            "max_participants": 1, "days": 1,
            # Schild an der Event-Karte (#1689): Eintritt beim fremden Veranstalter.
            "owned_by_club": 1, "external_entry": 1,
        }
    # Die Verwaltungsliste blättert in der Datenbank (#2127, EV19): sie sieht alle Events, auch das 201. und ältere.
    managed_page = paged and include_drafts and is_admin and not compact and not upcoming
    if managed_page:
        safe_limit = max(1, min(int(limit or 48), 200))
        safe_offset = max(0, int(offset or 0))
        total = await db.events.count_documents(q)
        # Mit Zweitschlüssel: Gleiche Termine ließen sonst beim Blättern Events doppelt erscheinen oder ausfallen.
        events = await db.events.find(q, projection).sort([("start_date", -1), ("id", 1)]).skip(safe_offset).limit(safe_limit).to_list(safe_limit)
    else:
        fetch_limit = max(200, min(max(int(limit or 48), 1) + max(int(offset or 0), 0) + 80, 500))
        events = await db.events.find(q, projection).sort("start_date", 1 if upcoming else -1).to_list(fetch_limit)
    if upcoming:
        now = datetime.now(timezone.utc)
        fresh = []
        for ev in events:
            start = _parse_dt(ev.get("start_date"))
            end = _parse_dt(ev.get("end_date")) or start
            if start and (not end or end >= now):
                fresh.append(ev)
        events = fresh
    out = []
    finance = await can_use_area(user, "finance")
    for ev in events:
        if await _lead_can_see(user, ev.get("visibility") or "public"):
            # Preisangabe für alle, die Konfiguration mit Dolibarr-Nummern nur für Finanzen (#322).
            offer = ev.pop("billing", None)
            ev["offer"] = pricing.public_offer(offer)
            if finance:
                ev["billing"] = offer or pricing.normalize_offer(None)
            await _decorate_event(ev)
            out.append(ev)
    if compact:
        out = [_compact_event(ev) for ev in out]
        return _page_items(out, limit, offset, paged)
    if include_drafts and is_admin:
        # Verwaltung (#2118): alle bestehenden Anmeldungen samt Warteliste - auch bei ausgeschalteter Anmeldung - für
        # die Rückfragen beim Absagen, Verschieben und Löschen.
        counts = await event_changes.active_registration_counts(db, [ev["id"] for ev in out])
        for ev in out:
            ev["active_registration_count"] = counts.get(ev["id"], 0)
        # Unter-Events (#2663): die Kennung des Haupt-Events nur, wenn die Person es sehen darf.
        await event_parent.hide_unseen_parents(db, user, out)
        if managed_page:
            return {"items": out, "total": total, "limit": safe_limit, "offset": safe_offset}
        return out
    return [public_event(ev, finance=finance) for ev in out]


@admin_router.get("/{event_id}")
async def admin_get_event(event_id: str, me: dict = Depends(require_admin())):
    """Ein Event für die Bearbeiten-Seite (#2127, EV19) - einzeln, damit auch ältere als die ersten der Liste zu öffnen
    sind. Dieselben Felder wie die Verwaltungsliste; die Abrechnung nur für Finanzen."""
    db = get_db()
    event = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not event:
        raise HTTPException(status_code=404, detail="Event nicht gefunden")
    offer = event.pop("billing", None)
    event["offer"] = pricing.public_offer(offer)
    if await can_use_area(me, "finance"):
        event["billing"] = offer or pricing.normalize_offer(None)
    await _decorate_event(event)
    counts = await event_changes.active_registration_counts(db, [event["id"]])
    event["active_registration_count"] = counts.get(event["id"], 0)
    # Plan A/B/C (#2613): die Pläne mit Buchstaben und wer wann umgeschaltet hat.
    event["place_plan"] = event_place_plans.plan_view(event)
    event["place_plans"] = event_place_plans.plans_view(event)
    event["place_plan_history"] = await event_place_plans.history(db, event["id"])
    # Standorte mit Plänen (#2636): der Ablauf, wie die Seite ihn zeigt, dazu je Standort die Zahl der Teilnehmer.
    if event_sites.stored_places(event):
        site_polls = {row["location_key"]: row["id"] async for row in
                      db.event_polls.find({"event_id": event["id"], "location_key": {"$ne": None}}, {"_id": 0, "id": 1, "location_key": 1})
                      if row.get("location_key")}
        counts = await event_sites.attendance(db, event)
        event["sites"] = [{**view, "attendance": counts.get(view["key"]) or {"registrations": 0, "people": 0, "waitlist": 0}}
                          for view in event_sites.site_views(event, polls=site_polls)]
    event["site_round"] = int(event.get("site_round") or 0)
    # Unter-Events (#2663): woran das Event hängt und was daran hängt - auch Entwürfe und Abgesagte.
    event.update(await event_parent.admin_view(db, event, me))
    if not event.get("parent_event") and event.pop("parent_event_id", None):
        # Ein Haupt-Event, das ``me`` nicht sehen darf, bleibt auch als Kennung verborgen - die Maske sperrt dann die Wahl,
        # statt den Bezug unbemerkt zu ersetzen.
        event["parent_hidden"] = True
    if event.get("minimum"):
        # Mindestanzahl (#2614): der vorgeschlagene Grund für „Absagen“ - die Verwaltung kann ihn ändern.
        event["minimum"]["proposal"] = event_minimum.proposal(event["minimum"])
    return event


@router.get("/meta")
async def event_meta():
    return {
        "types": [
            {"k": "general", "l": "Allgemein"},
            {"k": "public_event", "l": "Öffentliches Event"},
            {"k": "club_evening", "l": "Vereinsabend"},
            {"k": "lan_party", "l": "LAN-Party"},
            {"k": "online_event", "l": "Online Event"},
            {"k": "expo", "l": "Messe / Expo"},
            {"k": "community_evening", "l": "Community-Abend"},
            {"k": "grill_evening", "l": "Grillabend"},
            {"k": "mario_kart_event", "l": "Mario Kart Event"},
            {"k": "f1_event", "l": "F1 Event"},
            {"k": "internal", "l": "Interner Termin"},
            {"k": "sponsor_action", "l": "Sponsorenaktion"},
            {"k": "tournament_finals", "l": "Turnier-Finals"},
        ],
        "primary_types": ["general", "public_event", "club_evening", "lan_party", "online_event", "expo"],
        "statuses": [
            {"k": "draft", "l": "Entwurf"},
            {"k": "scheduled", "l": "Angekündigt"},
            {"k": "registration_open", "l": "Anmeldung offen"},
            {"k": "registration_closed", "l": "Anmeldung geschlossen"},
            {"k": "checkin_open", "l": "Check-in offen"},
            {"k": "live", "l": "Läuft"},
            {"k": "paused", "l": "Pausiert"},
            {"k": "completed", "l": "Beendet"},
            {"k": "results_published", "l": "Ergebnisse veröffentlicht"},
            {"k": "archived", "l": "Archiviert"},
            {"k": "cancelled", "l": "Abgesagt"},
        ],
        "visibilities": [
            # „short“: das Wort für Listen (#1373) - die Eventliste zeigt nie den Rohwert.
            {"k": "public", "l": "Öffentlich", "short": "Alle"},
            {"k": "community", "l": "Nur registrierte Community", "short": "Community"},
            {"k": "members", "l": "Nur Vereinsmitglieder", "short": "Mitglieder"},
            {"k": "internal", "l": "Nur intern", "short": "Intern"},
        ],
    }


@router.get("/{slug_or_id}")
async def get_event(slug_or_id: str, request: Request, include_draft: bool = False, access: str | None = None, user: dict | None = Depends(get_optional_user)):
    db = get_db()
    event, was_old_slug = await _find_event(slug_or_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event nicht gefunden")
    is_admin = is_confirmed_tournament_lead(user)
    access_link = await validate_access_link(db, access, "event", event["id"], user, "view")
    has_access = bool(access_link)
    if event.get("status") == "draft" and not (is_admin or has_access):
        raise HTTPException(404, "Event nicht gefunden.")
    if not has_access and not await _lead_can_see(user, event.get("visibility") or "public"):
        raise HTTPException(403, "Event ist nicht sichtbar.")
    if was_old_slug and event.get("slug"):
        suffix = f"?{urlencode({'access': access})}" if access else ""
        return RedirectResponse(url=f"/api/events/{quote(str(event['slug']), safe='')}{suffix}", status_code=301)
    # Attach tournaments and f1 challenges
    event["tournaments"] = await _filter_related(
        await db.tournaments.find({"event_id": event["id"]}, {"_id": 0}).to_list(200),
        user,
        "tournament",
        access,
    )
    event["f1_challenges"] = await _filter_related(
        await db.f1_challenges.find({"event_id": event["id"]}, {"_id": 0}).to_list(200),
        user,
        "fastlap",
        access,
    )
    # Mehrere Tage (#884): jedes Turnier und jede Challenge nennt den Tag, an dem sie laufen.
    for related in (*event["tournaments"], *event["f1_challenges"]):
        related["event_day"] = event_days.day_of(event, related.get("start_date"))
    # Albums linked to this event
    albums = await db.gallery_albums.find(
        {"event_id": event["id"], "published": True}, {"_id": 0},
    ).sort("order_index", 1).to_list(50)
    visible_albums = [
        album for album in albums
        if await _user_can_see(user, album.get("visibility") or "public")
    ]
    # Leere Alben (#1224): ohne Fotos und Videos sieht ein Album nur, wer Inhalte pflegt (mit Hinweis). Für alle anderen
    # sagt `photos_coming`, dass Fotos angelegt sind und folgen - die Seite schreibt dann einen Satz statt der Karte.
    for album in visible_albums:
        album["media_count"] = await db.gallery_photos.count_documents({"album_id": album["id"]})
        album["is_empty"] = not album["media_count"]
    shows_empty = await can_use_area(user, "content")
    event["photos_coming"] = any(album["is_empty"] for album in visible_albums)
    event["albums"] = [album for album in visible_albums if shows_empty or not album["is_empty"]]
    # Linked news
    news = await db.news_posts.find(
        {"linked_event_ids": event["id"], "published": True},
        {"_id": 0, "id": 1, "title": 1, "slug": 1, "excerpt": 1, "banner_url": 1, "created_at": 1, "published_at": 1, "visibility": 1,
         "channels": 1},
    ).sort([("published_at", -1), ("created_at", -1)]).to_list(20)
    # Website und App teilen sich die Event-Seite (#1532): jede listet nur ihre News.
    event["news"] = [
        post for post in news_channels.filter_channel(news, news_channels.request_channel(request))
        if _published_now(post) and await _user_can_see(user, post.get("visibility") or "public")
    ]
    event["content_embeds"] = await resolve_content_embeds(db, event.get("program"), user)
    await _decorate_event(event, include_sponsors=True)
    await _attach_event_registration_view(event, user)
    # Event-Seite als Startpunkt (#1183): je Turnier und Fast Lap der eigene Stand - nur für die Person selbst.
    await event_facts.attach_own_states(db, event, user)
    # Kopfbild (#1273): ältere Events ohne Einschätzung bekommen sie einmal beim ersten Abruf.
    if event.get("banner_url") and not event.get("banner_kind") and event.get("banner_style") in (None, "auto"):
        kind = await event_facts.banner_kind(event["banner_url"])
        if kind:
            event["banner_kind"] = kind
            await db.events.update_one({"id": event["id"]}, {"$set": {"banner_kind": kind}})
    event["banner"] = event_facts.banner_view(event)
    # Standorte (#203): immer als Liste, auch für Events, die nur die alten Felder haben.
    # Plan A/B/C (#2613): der aktive Plan mit „Plan B aktiv“ und alle Pläne; der Ort selbst steht schon in den Ortsfeldern.
    event["place_plan"] = event_place_plans.plan_view(event)
    event["place_plans"] = event_place_plans.plans_view(event)
    # Abstimmungen (#2612): wie die Person sie sehen darf - eigene Stimme, Ergebnis nach Einstellung, nie fremde Stimmen.
    event["polls"] = await event_polls.polls_for_event(db, event, user, access_link)
    # Standorte (#203) als Ablauf (#2636): mit Zustand, Plänen, der Zeit, die gerade gilt, und der Abstimmung je Standort.
    # Jedes bisherige Feld bleibt - auch für die Event-Seite ohne Standortliste und für ältere App-Versionen.
    site_polls = {poll["location_key"]: poll["id"] for poll in event["polls"] if poll.get("location_key")}
    event["locations"] = event_sites.site_views(event, polls=site_polls)
    event["map_query"] = event_locations.map_query(event_locations.primary_from_event(event) or (event["locations"][0] if event["locations"] else None))
    # Begleitperson (#2615): wer über den persönlichen Link oder das verknüpfte Konto kommt, liest nur den eigenen Eintrag.
    companion = await event_companions.context(db, access_link)
    if companion:
        event["companion_access"] = event_companions.access_view(companion, user)
    # Getränke-Strichliste (#2616): nur, wenn das Event eine hat - Getränke für alle, die eigene Summe nur für die Person.
    tally = await event_tally.public_view(db, event, user)
    if tally:
        event["tally"] = tally
    # Unter-Events (#2663): der Kasten „Dazu gehört“ nur mit dem, was die Person sehen darf, und der Rückverweis „Teil von“.
    # Ohne Treffer fehlen beide Felder - ein Event ohne Unter-Events antwortet wie vorher.
    sub_events = await event_parent.public_sub_events(db, event, user, access)
    if sub_events:
        event["sub_events"] = sub_events
    parent = await event_parent.public_parent(db, event, user)
    if parent:
        event["parent_event"] = parent
    else:
        # Auch für die Leitung (``keep_internal``): keine Kennung eines Haupt-Events, das sie nicht sehen darf (Review #2663).
        event.pop("parent_event_id", None)
    # Preisangabe für die Anmeldung (#318); die Konfiguration mit Dolibarr-Nummern sieht nur Finanzen.
    offer = event.pop("billing", None)
    event["offer"] = pricing.public_offer(offer)
    finance = await can_use_area(user, "finance")
    if finance:
        event["billing"] = offer or pricing.normalize_offer(None)
    if access_link:
        await touch_access_link(db, access_link, user)
        event["access_link"] = public_access_link_payload(access_link)
    if not is_admin:
        event["tournaments"] = [public_competition(row) for row in event["tournaments"]]
        event["f1_challenges"] = [public_competition(row) for row in event["f1_challenges"]]
    return public_event(event, keep_internal=is_admin, finance=finance)


@router.post("/{event_id}/recap-draft")
async def create_event_recap_draft(event_id: str, me: dict = Depends(require_admin())):
    db = get_db()
    event, _ = await _find_event(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event nicht gefunden")
    # Rückblick erst nach dem Event (#1373) - dieselbe Regel wie die Eventliste und die Event-Seite.
    from services.event_recap import is_over
    if not is_over(event):
        raise HTTPException(status_code=400, detail="Einen Rückblick gibt es erst, wenn das Event vorbei ist.")
    existing = await db.news_posts.find_one(
        {"linked_event_ids": event["id"], "category": "recap", "recap_source_event_id": event["id"]},
        {"_id": 0},
    )
    if existing:
        return {"created": False, "post": existing}
    recap = await _build_event_recap_payload(db, event)
    title = f"Rückblick: {event.get('name') or 'Event'}"
    excerpt = f"Rückblick auf {event.get('name') or 'das Event'} mit Ergebnissen, Highlights und Galerie."
    now_iso = now_utc().isoformat()
    doc = {
        "id": new_id(),
        "title": title,
        "slug": await unique_slug(db.news_posts, _safe_news_slug(title), fallback="rueckblick"),
        "excerpt": excerpt,
        "content": recap["content"],
        "banner_url": event.get("banner_url"),
        "category": "recap",
        "visibility": event.get("visibility") if event.get("visibility") in {"public", "community", "members", "internal"} else "public",
        "published": False,
        "pinned": False,
        "linked_event_ids": [event["id"]],
        "linked_tournament_ids": recap["linked_tournament_ids"],
        "linked_f1_challenge_ids": recap["linked_f1_challenge_ids"],
        "linked_team_ids": [],
        "mentioned_user_ids": [],
        "recap_source_event_id": event["id"],
        "created_at": now_iso,
        "updated_at": now_iso,
        "author_id": me["id"],
        "author_name": me.get("display_name") or me.get("username"),
    }
    await db.news_posts.insert_one(doc)
    doc.pop("_id", None)
    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": "event.recap_draft.create",
        "target_id": event["id"],
        "actor_id": me["id"],
        "data": {"news_id": doc["id"], "tournaments": len(recap["linked_tournament_ids"]), "fastlaps": len(recap["linked_f1_challenge_ids"]), "albums": len(recap["albums"])},
        "created_at": now_iso,
    })
    return {"created": True, "post": doc}


@router.get("/{event_id}/registrations")
async def list_event_registrations(event_id: str, me: dict = Depends(require_admin())):
    db = get_db()
    event, _ = await _find_event(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event nicht gefunden")
    regs = await db.event_registrations.find(
        {"event_id": event["id"]},
        {"_id": 0},
    ).sort("created_at", 1).to_list(2000)
    rows = [_public_event_registration(r, is_staff=True) for r in regs]
    if not _sees_internal_note(me, await _note_areas(me)):
        for row in rows:
            row.pop("internal_note", None)  # dieselbe Regel wie auf der Event-Seite (#2591)
    return {
        "event": {"id": event["id"], "name": event.get("name"), "max_participants": event.get("max_participants")},
        "summary": await _event_registration_summary(event),
        "registrations": rows,
    }


@router.post("/{event_id}/registrations")
async def register_for_event(event_id: str, body: EventRegistrationCreate,
                             access: str | None = None,
                             me: dict = Depends(get_current_user)):
    db = get_db()
    event, _ = await _find_event(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event nicht gefunden")
    view_access = await validate_access_link(db, access, "event", event["id"], me, "view")
    register_access = await validate_access_link(db, access, "event", event["id"], me, "register")
    # Der Link einer Begleitperson (#2615) zeigt das Event, öffnet aber keine eigene Anmeldung.
    has_access = bool((view_access and not is_companion_link(view_access)) or register_access)
    companions = [item.model_dump() for item in body.companions] if body.companions is not None else None
    if companions is not None and "companion_count" in body.model_fields_set and body.companion_count != len(companions):
        raise HTTPException(status_code=400, detail=event_companions.COUNT_MISMATCH)
    # Die Anmeldung selbst rechnet services/event_registration.py - derselbe Weg wie der Discord-Knopf (#885).
    try:
        await event_registration.ensure_can_register(db, event, me, has_access=has_access, register_access=register_access)
        doc = await event_registration.register(db, event, me, companion_count=body.companion_count, note=body.note,
                                                selected_positions=body.selected_positions, register_access=register_access, via="web",
                                                companions=companions, skipped_locations=body.skipped_locations)
    except RegistrationError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail)
    # Wie die Event-Seite: eine Neuanmeldung nach Storno behält das Dokument - die Antwort zeigt nur, was die Person sehen darf.
    return _own_registration_view(event, doc)


async def _event_for_player(event_id: str, user: dict, access: str | None) -> dict:
    """Das Event, wie die Event-Seite es der Person zeigt - Entwurf und Sichtbarkeit wie dort."""
    db = get_db()
    event, _ = await _find_event(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event nicht gefunden")
    has_access = bool(await validate_access_link(db, access, "event", event["id"], user, "view"))
    if event.get("status") == "draft" and not (is_confirmed_tournament_lead(user) or has_access):
        raise HTTPException(status_code=404, detail="Event nicht gefunden")
    if not has_access and not await _lead_can_see(user, event.get("visibility") or "public"):
        raise HTTPException(status_code=403, detail="Event ist nicht sichtbar.")
    return event


@router.get("/{event_id}/notices")
async def event_notices(event_id: str, response: Response, access: str | None = None,
                        user: dict | None = Depends(get_optional_user)):
    """Hinweise der Turnierleitung (#1166) für Banner und Hallen-Tafel ohne Schlüssel: die an das ganze Event und die der
    Turniere, die die Person sehen darf (mit Turniername) - nur Text und Zeit, nie die Person, die geschrieben hat."""
    from services.tournament_notices import for_event

    event = await _event_for_player(event_id, user, access)
    db = get_db()
    tournaments = await _filter_related(await db.tournaments.find({"event_id": event["id"]}, {"_id": 0}).to_list(200),
                                        user, "tournament", access)
    response.headers["Cache-Control"] = "no-store"
    return {"items": await for_event(db, event["id"], tournaments)}


@router.get("/{event_id}/play-along")
async def play_along_options(event_id: str, access: str | None = None, me: dict = Depends(get_current_user)):
    """„Spielst du auch mit?“ (#1184): die Turniere und Fast Laps des Events für den zweiten Schritt - nur mit Konto."""
    event = await _event_for_player(event_id, me, access)
    return await event_play_along.options(get_db(), event, me)


@router.post("/{event_id}/play-along")
async def play_along_register(event_id: str, body: EventPlayAlongCreate, access: str | None = None,
                              me: dict = Depends(get_current_user)):
    """Je Haken eine normale Turnier-Anmeldung (dieselben Regeln, Warteliste, Startgeld) - Ergebnis je Eintrag."""
    event = await _event_for_player(event_id, me, access)
    return await event_play_along.register_many(get_db(), event, me, body.tournament_ids, accept_rules=body.accept_rules,
                                                accept_privacy=body.accept_privacy, accept_costs=body.accept_costs)


@router.delete("/{event_id}/registrations/me")
async def cancel_my_event_registration(event_id: str, me: dict = Depends(get_current_user)):
    db = get_db()
    event, _ = await _find_event(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event nicht gefunden")
    try:
        await event_registration.cancel(db, event, me, via="web")
    except RegistrationError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail)
    return {"ok": True}


@router.patch("/{event_id}/registrations/me")
async def update_my_event_registration(event_id: str, body: EventRegistrationSelfUpdate,
                                       me: dict = Depends(get_current_user)):
    """Die eigene Anmeldung ändern (#2113, L-A3): Begleitpersonen und Hinweis - bis zum Beginn, nicht nach dem
    Check-in. Vor der Verwaltungs-Route, damit „me“ nicht als Kennung einer Anmeldung gilt."""
    db = get_db()
    event, _ = await _find_event(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event nicht gefunden")
    try:
        doc = await event_registration.update_own(db, event, me, body.model_dump(exclude_unset=True), via="web")
    except RegistrationError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail)
    own = _own_registration_view(event, doc)
    if doc.get("unchanged"):
        own["unchanged"] = True
    return own


def _own_registration_view(event: dict, own: dict) -> dict:
    """Die eigene Anmeldung, wie die Event-Seite sie zeigt: mit Preis und Hinweis, ohne die interne Notiz der
    Turnierleitung; dazu, ob sie noch storniert oder geändert werden kann."""
    view = _public_event_registration(own, is_staff=True)
    view.pop("internal_note", None)
    if event_companions.is_named(own):
        # Die anmeldende Person sieht ihre Begleitungen - ohne die Kennung eines verknüpften Kontos.
        view["companions"] = [event_companions.owner_view(item) for item in event_companions.companions_of(own)]
    view["can_cancel"] = event_registration.can_cancel(event, own)
    view["can_edit"] = event_registration.can_edit(event, own)
    # „Komme nur zu …“ (#2636): die abgewählten Standorte - leer heißt überall dabei.
    view["skipped_locations"] = sorted(event_sites.skipped_of(own))
    return view


@router.patch("/{event_id}/registrations/{registration_id}")
@router.put("/{event_id}/registrations/{registration_id}")
async def update_event_registration(event_id: str, registration_id: str, body: EventRegistrationUpdate,
                                    me: dict = Depends(require_admin())):
    db = get_db()
    event, _ = await _find_event(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event nicht gefunden")
    # Dieselbe Regel wie beim Lesen (#2591): Wer die interne Notiz nicht sieht, schreibt sie nicht - 403 mit Klartext wie bei
    # anderen Feldern, die nur eine Rolle ändern darf (nicht still übergangen: die Verwaltung soll wissen, dass nichts gespeichert
    # ist). Heute verlangt die Route schon die Turnierleitung; die Regel steht trotzdem hier, damit sie nie auseinanderläuft.
    sees_note = _sees_internal_note(me, await _note_areas(me))
    if "internal_note" in body.model_fields_set and not sees_note:
        raise HTTPException(status_code=403, detail=INTERNAL_NOTE_LEAD_ONLY)
    # Dieselbe Platzsperre wie die Anmeldung (#1037): Nachrücken, Einchecken und mehr Begleitpersonen prüfen die Plätze
    # und schreiben in einem Zug - auch wenn sich im selben Moment jemand anmeldet.
    try:
        async with mutation_lock(db, event_registration.seat_resource(event["id"]), wait_seconds=event_registration.SEAT_WAIT_SECONDS):
            current, updated = await _update_event_registration(db, event, registration_id, body, me)
    except MutationLockBusy:
        raise HTTPException(status_code=409, detail=event_registration.SEAT_BUSY)
    # Bescheid an die Person (#2127, EV6, EV13) - nach der Sperre, damit sie nicht auf Mail und Push wartet.
    await event_notifications.notify_registration_status(db, event, updated, updated.get("status"), previous=current.get("status"), actor_id=me["id"])
    view = _public_event_registration(updated, is_staff=True)
    if not sees_note:
        view.pop("internal_note", None)  # die Antwort verrät die Notiz nicht
    return view


AUDIT_SKIPPED_FIELDS = {"updated_at", "price_snapshot", "billing_status", "invoice_id", "invoice_ref", "invoice_status", "payment_state"}


async def _update_event_registration(db, event: dict, registration_id: str, body: EventRegistrationUpdate, me: dict,
                                     companions: list[dict] | None = None) -> tuple[dict, dict]:
    """``companions``: die neue Liste der Begleitpersonen (#2615, nur „Begleitung entfernen“) - die Zahl kommt mit."""
    current = await db.event_registrations.find_one(
        {"id": registration_id, "event_id": event["id"]},
        {"_id": 0},
    )
    if not current:
        raise HTTPException(status_code=404, detail="Anmeldung nicht gefunden")
    nullable = {"note", "internal_note"}
    updates = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None or k in nullable}
    # Mit Namen (#2615): die Zahl allein ändert die Verwaltung nicht - sonst wüsste niemand, wer wegfällt oder dazukommt.
    if companions is not None:
        updates["companions"] = companions
        updates["companion_count"] = len(companions)
    elif "companion_count" in updates and event_companions.is_named(current) \
            and int(updates["companion_count"]) != len(event_companions.companions_of(current)):
        raise HTTPException(status_code=409, detail=event_companions.NAMED_ONLY_LEAD)
    # Abgesagt (#2127, EV12): niemand kommt wieder hinein - sonst brächte „Da“ Punkte und XP. Frisch gelesen, unter der Sperre,
    # die auch die Absage hält.
    if updates.get("status") in REOPENING_STATUSES:
        fresh = await db.events.find_one({"id": event["id"]}, {"_id": 0, "status": 1})
        if (fresh or event).get("status") == "cancelled":
            raise HTTPException(status_code=409, detail=EVENT_CANCELLED_DETAIL)
    if "companion_count" in updates:
        companion_count = _validated_companion_count(event, updates.get("companion_count"))
        updates["companion_count"] = companion_count
        updates["seat_count"] = 1 + companion_count
    # Abstimmungen (#2627): Ein neuer Status oder eine andere Liste der Begleitpersonen ändert, wessen Stimme zählt - eine
    # abgelaufene Abstimmung friert vorher mit dem bisherigen Stand ein.
    if updates.get("status", current.get("status")) != current.get("status") or companions is not None:
        await event_polls.freeze_ended(db, event["id"])
    proposed = {**current, **updates}
    proposed_status = proposed.get("status")
    if proposed_status in ACTIVE_EVENT_REGISTRATION_STATUSES and event.get("max_participants"):
        summary = await _event_registration_summary(event, exclude_registration_id=registration_id)
        if summary["reserved_seats"] + _registration_seats(proposed) > int(event["max_participants"]):
            raise HTTPException(status_code=400, detail="Kapazität wäre überschritten")
    # Nachrücken von der Warteliste oder Änderung der Begleitpersonen: Preis einfrieren, solange
    # noch kein Beleg entstanden ist. Ein angelegter Beleg wird nicht still ersetzt (#321).
    # An der Tür Eingetragene (#2127, EV17) sind ohne Preis - auch wenn sie später wieder aktiviert werden.
    offer = {} if current.get("walk_in") else (event.get("billing") or {})
    becomes_active = proposed_status in ACTIVE_EVENT_REGISTRATION_STATUSES
    seats_changed = "seat_count" in updates and updates["seat_count"] != _registration_seats(current)
    # Von der Leitung wieder aktiviert (#2127): Der alte Auftrag ist storniert, es gilt ein neu eingefrorener Preis. Gibt es
    # schon einen Beleg, wird er nicht still ersetzt - Finanzen bekommt einen Prüffall.
    # Es zählt der Stand der Abrechnung, nicht der alte Status: auch wer nach einem Storno über die Warteliste zurückkommt.
    # Und der beendete Status selbst (#2184): Der Abgleich setzt eine stornierte Anmeldung wieder auf den Stand ihres Belegs.
    # Entscheidend ist der Auftrag (#2184): Über die Warteliste zurück, nachdem der Abgleich den Stand des Belegs gesetzt hat, sieht die
    # Anmeldung nicht mehr storniert aus - die Buchung am Auftrag schon.
    moving_in = becomes_active and current.get("status") not in ACTIVE_EVENT_REGISTRATION_STATUSES
    reactivated = pricing.is_paid(offer) and moving_in and (
        current.get("billing_status") == "cancelled" or current.get("status") in event_registration.ENDED_STATUSES
        or await billing_orders.booking_cancelled_with_invoice(db, kind="event", registration=current))
    new_price_due = reactivated or (pricing.is_paid(offer) and moving_in and not current.get("price_snapshot"))
    # Dieselbe Regel wie bei der Neuanmeldung durch die Person selbst (``event_registration._register``).
    invoiced_before = await billing_orders.invoiced_order(db, kind="event", registration_id=registration_id) if new_price_due else None
    if invoiced_before:
        try:
            price = pricing.quote(offer, seats=_registration_seats(proposed), selected=current.get("selected_positions") or [])
        except pricing.PricingError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        # Gilt der Beleg inzwischen nicht mehr (Abgleich dazwischen, #2184), gilt unten der aktuelle Preis mit eigenem Auftrag.
        if await billing_orders.rebook_after_invoice(db, invoiced_before, reason=event_registration.REBOOKED_BY_LEAD,
                                                     new_total_cents=int(price.get("total_cents") or 0)):
            updates.update(billing_orders.rebooked_fields(invoiced_before))
        else:
            invoiced_before = None
    if invoiced_before:
        pass   # zurückgebucht: Preis und Stand des Belegs stehen schon in ``updates``
    elif pricing.is_paid(offer) and becomes_active and (reactivated or not current.get("price_snapshot") or (seats_changed and current.get("billing_status") in (None, "pending"))):
        try:
            price = pricing.quote(offer, seats=_registration_seats(proposed), selected=current.get("selected_positions") or [])
        except pricing.PricingError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        recipient = await db.users.find_one({"id": current["user_id"]}, {"_id": 0, "id": 1, "display_name": 1, "username": 1, "email": 1}) or {"id": current["user_id"]}
        updates["price_snapshot"] = pricing.snapshot(price, recipient=recipient, source={"kind": "event", "id": event["id"], "slug": event.get("slug"), "by_admin": me["id"]},
                                                     invoice_timing=offer.get("invoice_timing") or "on_confirm")
        updates["billing_status"] = "pending"
        if current.get("invoice_id") or current.get("invoice_ref"):
            updates.update(billing_orders.INVOICE_LINK_CLEARED)   # der alte Beleg gilt nicht mehr - die Anmeldung zeigt ihn nicht weiter
        if seats_changed:
            await billing_orders.cancel_orders_for(db, kind="event", registration_id=registration_id, reason="Begleitpersonen geändert")
    elif pricing.is_paid(offer) and becomes_active and seats_changed and current.get("billing_status") in ("invoiced", "paid"):
        # Der Beleg existiert schon: der eingefrorene Preis bleibt, Finanzen bekommt einen Prüffall mit alt und neu (#321).
        try:
            price = pricing.quote(offer, seats=_registration_seats(proposed), selected=current.get("selected_positions") or [])
        except pricing.PricingError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        # Am Auftrag, zu dem die Anmeldung gerade gehört - nicht an einem alten, gutgeschriebenen (#2184).
        current_order = await billing_orders.current_invoiced_order(db, kind="event", registration=current)
        await billing_orders.note_change_after_invoice(db, current_order, reason="Begleitpersonen geändert", new_total_cents=int(price.get("total_cents") or 0))
    if proposed_status in {"cancelled", "no_show"} and current.get("status") not in {"cancelled", "no_show"}:
        await billing_orders.cancel_orders_for(db, kind="event", registration_id=registration_id, reason="Anmeldung durch Verwaltung beendet")
        # Begleitpersonen (#2615): wie beim Abmelden enden ihre Links endgültig.
        await event_companions.end_registration(db, registration_id)
        if current.get("price_snapshot"):
            updates["billing_status"] = "cancelled"
    updates["updated_at"] = now_utc().isoformat()
    await db.event_registrations.update_one({"id": registration_id}, {"$set": updates})
    if updates.get("price_snapshot") and becomes_active and not invoiced_before:
        await billing_orders.create_order(db, kind="event", source_id=event["id"], registration_id=registration_id, user_id=current["user_id"],
                                          snapshot=updates["price_snapshot"], timing=pricing.order_timing(updates["price_snapshot"], offer))
    updated = await db.event_registrations.find_one({"id": registration_id}, {"_id": 0})
    # Punkte und XP folgen dem Check-in (#2127, EV12): zurückgenommen wird beim Wechsel weg von „Da“, einmal und nie doppelt.
    revoked = None
    if current.get("status") != "checked_in" and updated.get("status") == "checked_in":
        await event_rewards.apply_checkin(db, event, updated)
    elif current.get("status") == "checked_in" and updated.get("status") != "checked_in":
        revoked = await event_rewards.revoke_checkin(db, event, updated)
    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": "event.registration.update",
        "target_id": event["id"],
        "actor_id": me["id"],
        # Notizen nur als „geändert“: ihr Text steht an der Anmeldung, nicht noch einmal im Protokoll (#2127, EV15).
        "data": {"registration_id": registration_id,
                 # Preis (mit E-Mail und Name) und Belegfelder stehen am Auftrag, nicht im Protokoll (#2184) - wie bei ``self_update``.
                 # Begleitpersonen (#2615) nur als Zahl: Namen und Mail-Adressen stehen an der Anmeldung, nie im Protokoll.
                 "updates": {k: ("geändert" if k in nullable else len(v) if k == "companions" else v)
                             for k, v in updates.items() if k not in AUDIT_SKIPPED_FIELDS},
                 **({"rewards_revoked": revoked} if revoked else {})},
        "created_at": now_utc().isoformat(),
    })
    if invoiced_before:
        updated["invoice_kept"] = True   # für die Nachricht (#2184), nicht gespeichert
    return current, updated


def _apply_locations(target: dict, raw: dict, existing: dict | None = None) -> None:
    """Standorte (#203): prüfen, ordnen, den ersten in die bisherigen Felder spiegeln. Pläne A/B/C je Standort (#2636):
    prüfen und den Zustand (abgesagt, festgelegt) aus der Datenbank behalten - die Maske setzt ihn nie."""
    if "locations" not in raw:
        target.pop("locations", None)
        return
    try:
        places = event_locations.normalize_locations(raw.get("locations") or [])
        places = event_sites.merge_on_save(places, raw.get("locations") or [], existing)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except event_sites.SiteError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail)
    target["locations"] = places
    event_locations.mirror_primary(places, target)


def _apply_site_times(target: dict, raw: dict, existing: dict | None) -> None:
    """Standorte mit Plänen (#2636): Ort und - wenn ein Standort entfällt oder ein Plan eigene Zeiten hat - die Zeit des
    Events aus den Standorten ableiten (``event_sites.derived_updates``, die eine Stelle dafür)."""
    merged = {**(existing or {}), **target}
    if existing:
        merged = event_sites.with_new_base(existing, merged, raw)
        if merged.get("planned_times") != existing.get("planned_times"):
            target["planned_times"] = merged["planned_times"]
    if event_sites.uses_sites(merged) or isinstance(merged.get("planned_times"), dict):
        target.update(event_sites.derived_updates(merged))


async def _refuse_removing_voted_plans(db, existing: dict, target: dict) -> None:
    """Über die Pläne eines Standorts läuft eine Abstimmung (#2636): Solche Pläne werden abgesagt, nicht entfernt -
    sonst zeigte eine Stimme ins Leere."""
    if "locations" not in target:
        return
    gone = event_sites.removed_plan_keys(existing, target["locations"])
    if not gone:
        return
    async for poll in db.event_polls.find({"event_id": existing["id"], "location_key": {"$in": list(gone)}}, {"_id": 0}):
        codes = {option.get("code") for option in poll.get("options") or []}
        if "*" in gone[poll["location_key"]] or codes & gone[poll["location_key"]]:
            raise HTTPException(409, "Über diese Pläne läuft eine Abstimmung – bitte den Plan absagen statt entfernen "
                                     "(oder zuerst die Abstimmung löschen).")


def _apply_place_plans(target: dict, raw: dict, existing: dict | None) -> bool:
    """Plan A/B/C beim Ort (#2613): prüfen, den aktiven Plan aus der Datenbank behalten und in die Ortsfelder spiegeln.
    Standorte (#203) und Pläne schließen sich aus - auch, wenn nur die Standorte neu kommen. Gibt zurück, ob das Speichern
    Pläne schreibt - dann gilt es nur, solange inzwischen niemand umgeschaltet hat."""
    try:
        writes_plans = event_place_plans.apply_on_save(target, raw, existing)
    except event_place_plans.PlanError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail)
    keeps_plans = bool(target.get("place_plans")) if "place_plans" in target else bool(event_place_plans.stored_plans(existing or {}))
    if keeps_plans and target.get("locations"):
        raise HTTPException(status_code=400, detail="Mehrere Standorte gibt es nur ohne Ort-Pläne – bitte zuerst die Pläne entfernen.")
    return writes_plans


def _apply_days(target: dict, raw: dict, existing: dict | None = None) -> None:
    """Mehrere Tage (#884): prüfen, ordnen und Beginn, Ende und Einlass des Events daraus ableiten.

    Ohne ``days`` in der Anfrage bleibt alles, wie es ist - hat das Event Tage, bestimmen weiter sie den Zeitraum
    (ein Formular, das die Tage nicht kennt, kann ihn nicht verschieben). Eine leere Liste macht das Event wieder
    eintägig; dann gelten Beginn und Ende aus der Anfrage."""
    if "days" not in raw:
        target.pop("days", None)
        if event_days.is_multi_day(existing):
            for field in ("start_date", "end_date", "door_time"):
                target.pop(field, None)
        return
    if not raw.get("days"):
        target["days"] = []
        return
    places = target.get("locations") if "locations" in target else event_locations.event_locations(existing or {})
    keys = {str(place.get("key")) for place in places or [] if place.get("key")}
    try:
        days = event_days.normalize_days(raw.get("days"), location_keys=keys)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    target["days"] = days
    target.update(event_days.derived_range(days))


async def _apply_facts(target: dict, raw: dict, existing: dict | None = None) -> None:
    """Fakten-Kasten und Kopfbild (#1346, #1273): „Mitbringen“ und Highlights prüfen, den Fokuspunkt begrenzen und ein
    neues Kopfbild einmal als Foto oder Logo einschätzen. Was nicht in der Anfrage steht, bleibt, wie es ist."""
    try:
        if "bring_along" in raw:
            target["bring_along"] = event_facts.normalize_bring_along(raw.get("bring_along"))
        if "highlights" in raw:
            target["highlights"] = event_facts.normalize_highlights(raw.get("highlights"))
        # Eintritt beim fremden Veranstalter (#1689): Ticket-Link nur https.
        if "external_entry" in raw:
            target["external_entry"] = event_entry.normalize(raw.get("external_entry"))
        # Erinnerung am Tag vorher (#1676): Gruß, Anfahrt und Parken, Packliste je Spiel.
        if "day_before" in raw:
            target["day_before"] = event_day_before.normalize(raw.get("day_before"))
    except (event_facts.FactsError, event_entry.EntryError, event_day_before.DayBeforeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    for key in ("banner_focus_x", "banner_focus_y"):
        if raw.get(key) is not None:
            target[key] = event_facts.normalize_focus(raw[key])
        else:
            target.pop(key, None)
    if "banner_style" in raw:
        target["banner_style"] = raw.get("banner_style") or "auto"
    if "banner_url" in raw and raw.get("banner_url") != (existing or {}).get("banner_url"):
        target["banner_kind"] = await event_facts.banner_kind(raw.get("banner_url"))


async def _billing_updates(raw: dict, existing: dict | None, me: dict) -> dict | None:
    """Kosten pflegt nur, wer den Bereich Finanzen hat (#322). Ohne Angabe bleibt alles wie es ist."""
    if "billing" not in raw:
        return None
    if not await user_has_area(me, "finance"):
        raise HTTPException(status_code=403, detail="Kosten und Abrechnung pflegt der Bereich „Finanzen“.")
    try:
        offer = pricing.normalize_offer(raw.get("billing") or {})
    except pricing.PricingError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return pricing.bump_version((existing or {}).get("billing"), offer)


MINIMUM_CONTEXT_FIELDS = ("min_registrations", "has_registration", "registration_url", "start_date", "days", "max_participants")


def _check_minimum(merged: dict) -> None:
    """Mindestanzahl (#2614): passt sie zum Event, so wie es nach dem Speichern aussieht? Sonst 400 mit dem Satz dazu."""
    try:
        event_minimum.validate(merged)
    except event_minimum.MinimumError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail)


async def _checked_parent(db, event_id: str | None, parent_id, me: dict) -> str | None:
    """Gehört zu Event (#2663): kein Bezug auf sich selbst, keine Kette, das Haupt-Event muss es geben und ``me`` muss es
    sehen dürfen - sonst 400."""
    try:
        return await event_parent.validate(db, event_id, parent_id, me)
    except event_parent.ParentError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail)


def _refuse_event_sponsor_choice(values: dict) -> None:
    """Event-Sponsoren (#1371): welche Sponsoren bei welchem Event erscheinen, legt die Redaktion beim Sponsor fest.
    Das Event nimmt keine eigene Auswahl mehr an - nur noch das Aufheben einer alten (leere Liste)."""
    if values.get("sponsor_ids"):
        raise HTTPException(400, "Welche Sponsoren beim Event erscheinen, legt die Redaktion beim Sponsor fest.")


@router.post("")
async def create_event(body: EventCreate, me: dict = Depends(require_admin())):
    return await create_event_doc(body, me)


async def create_event_doc(body: EventCreate, me: dict) -> dict:
    """Anlegen ohne Route - auch für „Als Vorlage kopieren“ (#1658, ``routes/item_copy_routes.py``)."""
    db = get_db()
    doc = body.model_dump()
    _refuse_event_sponsor_choice(doc)
    parent_id = await _checked_parent(db, None, doc.pop("parent_event_id", None), me)
    if parent_id:
        doc["parent_event_id"] = parent_id
    doc["partner_ids"] = await partner_pages.clean_partner_ids(db, doc.get("partner_ids"))
    billing = await _billing_updates(body.model_dump(exclude_unset=True), None, me)
    doc["billing"] = billing if billing is not None else pricing.normalize_offer(None)
    _apply_locations(doc, body.model_dump(exclude_unset=True), None)
    _apply_place_plans(doc, body.model_dump(exclude_unset=True), None)
    _apply_days(doc, body.model_dump(exclude_unset=True))
    doc["bring_along"], doc["highlights"] = [], []
    await _apply_facts(doc, body.model_dump(exclude_unset=True))
    doc["banner_style"] = doc.get("banner_style") or "auto"
    doc["slug"] = await unique_slug(db.events, doc.get("slug") or doc.get("name"), fallback="event")
    doc["id"] = new_id()
    if not doc.get("status"):
        doc["status"] = "draft"
    for k in ("start_date", "end_date", "door_time", "registration_opens_at", "registration_closes_at"):
        if doc.get(k):
            doc[k] = to_utc_iso(doc[k])
    _apply_site_times(doc, body.model_dump(exclude_unset=True), None)
    minimum = event_minimum.normalize(doc.pop("min_registrations", None))
    if minimum:
        doc["min_registrations"] = minimum
        _check_minimum(doc)
    doc["created_at"] = now_utc().isoformat()
    doc["updated_at"] = now_utc().isoformat()
    doc["created_by"] = me["id"]
    await db.events.insert_one(doc)
    if doc.get("status") not in {"draft", "archived", "cancelled"}:
        result = await enqueue_newsletter_for_item("event", doc)
        if result.get("reason") not in {"internal_visibility", "not_announced"}:
            doc["newsletter_sent_at"] = now_utc().isoformat()
            doc["newsletter_sent_count"] = int(result.get("queued") or 0)
            await db.events.update_one(
                {"id": doc["id"]},
                {"$set": {
                    "newsletter_sent_at": doc["newsletter_sent_at"],
                    "newsletter_sent_count": doc["newsletter_sent_count"],
                }},
            )
    doc.pop("_id", None)
    # Mehrere Tage (#884): das Formular liest den Plan direkt aus der Antwort.
    doc["schedule"] = event_days.schedule_view(doc)
    return doc


@router.put("/{event_id}")
@router.patch("/{event_id}")
async def update_event(event_id: str, body: EventUpdate, me: dict = Depends(require_admin())):
    db = get_db()
    existing = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not existing:
        raise HTTPException(404, "Event nicht gefunden.")
    nullable_fields = {
        "description", "location", "address", "postal_code", "city", "country",
        "banner_url", "registration_url", "organizer_name", "organizer_url",
        "twitch_channel", "stream_url", "stream_title", "event_url",
        "door_time", "registration_opens_at", "registration_closes_at", "end_date",
        "contact", "program", "stream_platform",
        # Leer heißt unbegrenzt (#2118) - vorher kam „Gespeichert.“, aber der alte Wert blieb.
        "max_participants",
        # Leer heißt: keine Mindestzahl (#2614) - das Event findet in jedem Fall statt.
        "min_registrations",
        # Leer heißt: gehört zu keinem Event (#2663).
        "parent_event_id",
        # Leer heißt: Eintritt beim fremden Veranstalter noch nicht bekannt (#1689).
        "external_entry",
        # Leer heißt: keine Erinnerung am Tag vorher (#1676).
        "day_before",
    }
    raw = body.model_dump(exclude_unset=True)
    # Neuer Termin oder Ort (#2118): nur eine Frage an diesen Aufruf, kein Feld des Events.
    notify_registrants = bool(raw.pop("notify_registrants", None))
    # Grund der Absage (#2614): gilt nur zusammen mit dem Wechsel auf „Abgesagt“.
    cancel_reason = raw.pop("cancel_reason", None)
    _refuse_event_sponsor_choice(raw)
    updates = {k: v for k, v in raw.items() if v is not None or k in nullable_fields}
    if "parent_event_id" in updates:
        try:
            await event_parent.refuse_hidden_change(db, existing, updates["parent_event_id"], me)
        except event_parent.ParentError as exc:
            raise HTTPException(status_code=exc.status, detail=exc.detail)
        updates["parent_event_id"] = await _checked_parent(db, event_id, updates["parent_event_id"], me)
    if "partner_ids" in updates:
        updates["partner_ids"] = await partner_pages.clean_partner_ids(db, updates["partner_ids"], keep=existing.get("partner_ids"))
    billing = await _billing_updates(raw, existing, me)
    if billing is not None:
        updates["billing"] = billing
    else:
        updates.pop("billing", None)
    _apply_locations(updates, raw, existing)
    await _refuse_removing_voted_plans(db, existing, updates)
    writes_plans = _apply_place_plans(updates, raw, existing)
    _apply_days(updates, raw, existing)
    await _apply_facts(updates, raw, existing)
    slug_source = slug_source_for_update(raw, existing, "name", fallback="event")
    if slug_source is not None:
        updates["slug"] = await unique_slug(db.events, slug_source, current_id=event_id, fallback="event")
        apply_slug_history(existing, updates)
    for k in ("start_date", "end_date", "door_time", "registration_opens_at", "registration_closes_at"):
        if updates.get(k):
            updates[k] = to_utc_iso(updates[k])
    _apply_site_times(updates, raw, existing)
    updates["updated_at"] = now_utc().isoformat()
    # Absagen (#2118): der Wechsel auf „abgesagt“ ist ein eigener, bedingter Schritt - von zwei gleichzeitigen Absagen
    # löst nur eine die Folgen aus. Nur sie zählt den Absage-Durchgang (``cancel_round``) weiter - daraus entsteht der
    # Schlüssel, unter dem jede Person je Absage genau eine Nachricht bekommt.
    cancelling = updates.get("status") == "cancelled"
    if "min_registrations" in updates:
        updates["min_registrations"] = event_minimum.normalize(updates["min_registrations"])
    merged = {**existing, **updates}
    # Dienstplan (#2635): Ein künftiges Event mit veröffentlichtem Plan wandert nicht still ins Archiv - erst absagen.
    if updates.get("status") == "archived" and existing.get("status") != "archived":
        archive_blocked = await duty_roster.archive_block_reason(db, {**merged, "status": existing.get("status")})
        if archive_blocked:
            raise HTTPException(409, archive_blocked)
    reason = None
    if cancelling and existing.get("status") != "cancelled":
        # Mindestanzahl (#2614): mit ihr ist der Grund Pflicht - geprüft, bevor irgendetwas gespeichert ist.
        try:
            reason = event_minimum.clean_reason(cancel_reason, required=event_minimum.settings(merged) is not None)
        except event_minimum.MinimumError as exc:
            raise HTTPException(status_code=exc.status, detail=exc.detail)
    # Die Einstellung muss passen - auch beim Absagen, sobald sie selbst oder ein Feld, an dem sie hängt (Beginn, Anmeldung, Link, Plätze),
    # mitkommt. Sonst stünde nach dem Zurücknehmen ein Event da, das sich nicht mehr speichern lässt.
    if any(field in raw for field in MINIMUM_CONTEXT_FIELDS):
        _check_minimum(merged)
    if cancelling and existing.get("status") != "cancelled":
        # Abstimmungen (#2627): Abgelaufene frieren ein, bevor die Absage etwas ändert. Ist eine gerade gesperrt, kommt 409 -
        # gespeichert ist dann nichts, und keine Stimme geht verloren.
        try:
            await event_polls.freeze_ended(db, event_id)
        except MutationLockBusy:
            raise HTTPException(status_code=409, detail=POLL_BUSY_DETAIL)
    if existing.get("status") == "cancelled" and updates.get("status") not in (None, "cancelled"):
        updates["cancel_reason"] = None  # Absage zurückgenommen: ihr Grund gilt nicht mehr.
    if cancelling:
        updates.pop("status")
    # Ort-Pläne (#2613): Wer Pläne oder den Ort schreibt, schreibt den aktiven Plan mit, den er gelesen hat. Hat inzwischen
    # jemand umgeschaltet (``place_plan_round``), gewinnt das Umschalten - sonst stünde wieder der alte Ort da, obwohl alle
    # schon „Plan B gilt“ gelesen haben.
    where = {"id": event_id}
    if writes_plans:
        where.update({"place_plan_round": existing.get("place_plan_round"), "active_place_plan": existing.get("active_place_plan")})
    # Standorte mit Plänen (#2636): Wer die Standortliste schreibt, schreibt den Zustand mit, den er gelesen hat. Hat
    # inzwischen jemand abgesagt oder festgelegt (``site_round``), gewinnt das - sonst stünde der alte Zustand wieder da.
    # Auch die Ortsfelder und Zeiten, die aus den Standorten folgen, gelten nur mit dem gelesenen Stand (Review #2636). Die Runde
    # zählt nur weiter, wenn sich an Standorten, Zeit oder Ort wirklich etwas ändert - nicht bei jedem Speichern der Maske.
    writes_sites = "locations" in updates or "planned_times" in updates or event_sites.uses_sites({**existing, **updates})
    if writes_sites:
        where["site_round"] = existing.get("site_round")
    site_fields = ("locations", "planned_times", *event_sites.WATCHED)
    sites_changed = writes_sites and any(field in updates and updates[field] != existing.get(field) for field in site_fields)
    change = {"$set": updates, **({"$inc": {"site_round": 1}} if sites_changed else {})}
    async with AsyncExitStack() as held:
        end_live = None
        if updates.get("status") in ENDED_EVENT_STATUSES and existing.get("status") != updates.get("status"):
            # Live-Abstimmung (#1670): Endet das Event (beendet, Ergebnisse veröffentlicht oder archiviert), endet sie mit -
            # sonst bliebe sie ohne Ergebnis und ohne Abzeichen, und „Jetzt beenden“ gäbe es nicht mehr. Erst alle Sperren holen (ist eine belegt, kommt 409, und nichts ist
            # gespeichert), beendet wird erst, wenn das Event gespeichert ist.
            try:
                end_live = await held.enter_async_context(event_polls.live_polls_held(db, event_id))
            except MutationLockBusy:
                raise HTTPException(status_code=409, detail=LIVE_POLL_BUSY_DETAIL)
        saved = (await db.events.update_one(where, change)).matched_count > 0
        if not saved and (writes_plans or writes_sites):
            if writes_sites and not writes_plans:
                raise HTTPException(409, "Inzwischen wurde an den Standorten etwas abgesagt oder festgelegt – bitte neu laden. "
                                         "Deine Änderungen sind nicht gespeichert.")
            raise HTTPException(409, "Inzwischen wurde umgeschaltet – bitte neu laden. Deine Änderungen am Ort sind nicht gespeichert.")
        if saved and end_live:
            await end_live()
    newly_cancelled = cancelling and (await db.events.update_one(
        {"id": event_id, "status": {"$ne": "cancelled"}},
        {"$set": {"status": "cancelled", "cancelled_at": updates["updated_at"], "updated_at": updates["updated_at"],
                  **({"cancel_reason": reason} if reason else {})},
         "$inc": {"cancel_round": 1}},
    )).modified_count == 1
    reset_scope_cache()  # Live-Meldungen (#1801): Turnier und Event neu nachschlagen
    event = await db.events.find_one({"id": event_id}, {"_id": 0})
    # Archiviert (#2663): Die Unter-Events bleiben, sie verlieren nur den Bezug auf dieses Event.
    if event and event.get("status") == "archived" and existing.get("status") != "archived":
        await event_parent.detach_children(db, event_id)
    # Absagen und Verschieben (#2118): was daraus für Angemeldete, Warteliste und Rechnungen folgt.
    cancellation = change_notice = None
    if event and newly_cancelled:
        cancellation = await event_changes.cancel_event(db, event, me)
    elif event and notify_registrants and event.get("status") not in {"draft", "archived", "cancelled"}:
        change_notice = await event_changes.announce_change(db, existing, event, me)
    # Dienstplan (#2635): Absage zurückgenommen - die Eingeteilten erfahren, dass ihr Dienst wieder gilt.
    reinstated = await event_changes.reinstate_event(db, existing, event) if event else None
    if event and event.get("status") not in {"draft", "archived", "cancelled"} and not event.get("newsletter_sent_at"):
        result = await enqueue_newsletter_for_item("event", event)
        if result.get("reason") not in {"internal_visibility", "not_announced"}:
            await db.events.update_one(
                {"id": event_id},
                {"$set": {
                    "newsletter_sent_at": now_utc().isoformat(),
                    "newsletter_sent_count": int(result.get("queued") or 0),
                }},
            )
            event = await db.events.find_one({"id": event_id}, {"_id": 0})
    if event:
        event["schedule"] = event_days.schedule_view(event)
        # Unter-Events (#2663): keine Kennung eines Haupt-Events, das ``me`` nicht sehen darf - auch nicht in der Antwort.
        await event_parent.hide_unseen_parents(db, me, [event])
        if cancellation is not None:
            event["cancellation"] = cancellation
        if change_notice is not None:
            event["change_notice"] = change_notice
        if reinstated:
            event["duty_reinstated"] = reinstated
        # Dienstplan (#2635): verschoben heißt „Dienstplan prüfen“ an der Verwaltungsseite - kein Block verschiebt sich von selbst.
        await duty_roster.note_schedule_change(db, existing, event)
        # Verschoben (#2127, EV4): Turniere und Fast Laps bleiben auf ihrem Tag - das Speichern sagt, was jetzt danebenliegt.
        if any(existing.get(field) != event.get(field) for field in event_changes.SCHEDULE_FIELDS) and event.get("status") != "cancelled":
            notice = event_program.outside_notice(await event_program.outside_items(db, event))
            if notice:
                event["program_outside"] = notice
    return event


@router.delete("/{event_id}")
async def delete_event(event_id: str, me: dict = Depends(require_admin())):
    """Löschen nur, wenn nichts mehr daran hängt (#2118) - sonst 409 mit dem Weg „Absagen“ (services/event_changes)."""
    db = get_db()
    event = await db.events.find_one({"id": event_id}, {"_id": 0, "id": 1, "name": 1, "slug": 1})
    if not event:
        raise HTTPException(404, "Event nicht gefunden.")
    # Getränke-Strichliste (#2616): mit Strichen nicht - das wäre Geld ohne Nachweis. Dienstplan (#2635): veröffentlicht nicht - die
    # Eingeteilten verlassen sich darauf; ein Entwurf geht mit.
    blocked = (await event_changes.delete_block_reason(db, event) or await event_tally.delete_block_reason(db, event)
               or await duty_roster.delete_block_reason(db, event))
    if blocked:
        raise HTTPException(409, blocked)
    result = await event_changes.delete_event(db, event, me)
    # Abstimmungen (#2612) hängen nur am Event - sie gehen mit, samt Stimmen. Ebenso eine Strichliste ohne Striche.
    await event_polls.forget_event(db, event["id"])
    await event_tally.forget_event(db, event["id"])
    # Dienstplan (#2635): Plan und Blöcke gehen mit dem Event.
    await duty_roster.forget_event(db, event["id"])
    # Unter-Events (#2663) verschwinden nicht mit - sie stehen danach für sich.
    await event_parent.detach_children(db, event["id"])
    reset_scope_cache()  # Live-Meldungen (#1801): Turnier und Event neu nachschlagen
    return result
