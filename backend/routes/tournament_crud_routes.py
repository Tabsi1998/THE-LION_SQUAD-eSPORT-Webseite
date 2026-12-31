"""Turniere anlegen, auflisten, ansehen, ändern und löschen.
"""
from datetime import datetime
import hashlib
import json
from typing import Literal
from fastapi import HTTPException, Depends, Query, Request
from fastapi.responses import RedirectResponse
from urllib.parse import quote, urlencode
from pymongo.errors import DuplicateKeyError
from database import get_db
from services import game_plaque, league_table
from services import league_permissions
from services.permissions import is_confirmed_tournament_lead
from auth import require_admin, get_optional_user
from services.visibility import user_can_see
from services.visibility import hide_unseen_event_links, lead_can_see
from services import game_modes, game_usage, partner_pages, staffel_guard, tournament_guard
from services.access_links import (
    public_access_link_payload,
    touch_access_link,
    validate_access_link,
)
from services.event_public import public_event, public_tournament
from services.gaming_platforms import apply_platform
from services.public_phase import derive_public_phase
from services.league_scope import is_league_staffel, league_filter, league_label
from services.tournament_rules import EVENT_MODES
from services.tournament_permissions import (
    assigned_tournament_ids,
    leads_tournament,
    tournament_rights,
)
from services.competition_versions import (
    apply_competition_version_read_defaults,
    new_competition_version_fields,
    persist_competition_versions,
)
from services.custom_bracket import BracketSchemaError, build_matches_v2_from_schema
from services.mutation_lock import MutationLockBusy, mutation_lock
from services.station_runtime import free_stations_of_deleted_matches
from services.slug_utils import (
    apply_slug_history,
    find_by_slug_or_history,
    slug_source_for_update,
    unique_slug,
)
from models import MIN_OVER_MAX, TournamentCreate, TournamentUpdate, now_utc, new_id
from services import pricing, tournament_fees, tournament_onsite_fees
from services.advancement_draw import MODE_KEY, SETTING_KEY as LEGACY_MODE_KEY, advancement_mode_of, sync_advancement_fields
from services.permissions import can_use_area, user_has_area
from routes.tournament_common import (
    require_lead_of,
    _apply_match_plan,
    _audit_tournament_action,
    _collect_match_plan,
    _create_initial_stage_bracket_preview,
    _enrich_game_identity,
    _ensure_tournament_unlocked,
    _normalize_team_settings,
    _resolve_tid,
    _serialized_tournament_write,
    _stage_defaults_for_tournament_format,
    _user_tournament_participation_ids,
    _v2_plan_key,
    tournament_hidden_reason,
)
from services import onsite_access
from services.change_events import reset_scope_cache
from services.bracket_tree import attach_has_bracket_tree
from routes.tournament_router import router
from services.date_text import to_utc_iso


EVENT_LINK_ONLY_IN_EVENT = "Zu welchem Event das gehört, änderst du im Event unter „Programm“."
# Turnierliste (#2124, TP12): „Beendet“ heißt auch „Ergebnisse veröffentlicht“ und „Archiviert“ (der Normalfall),
# „Live“ auch pausiert. Die Webseite fragt die Gruppe, die App weiter einzelne Status.
LIST_STATUS_GROUPS = {
    "finished": ("completed", "results_published", "archived"),
    "running": ("live", "paused"),
}


def _page_items(items: list[dict], limit: int, offset: int, paged: bool):
    safe_limit = max(1, min(int(limit or 48), 200))
    safe_offset = max(0, int(offset or 0))
    page = items[safe_offset:safe_offset + safe_limit]
    if not paged:
        return page
    return {"items": page, "total": len(items), "limit": safe_limit, "offset": safe_offset}


def _compact_tournament(t: dict) -> dict:
    game = t.get("game") or {}
    return {
        "id": t.get("id"),
        "title": t.get("title"),
        "slug": t.get("slug"),
        "banner_url": t.get("banner_url"),
        "status": t.get("status"),
        "visibility": t.get("visibility"),
        "is_public": t.get("is_public"),
        "public_phase": t.get("public_phase"),
        "platform": t.get("platform"),
        # Crossplay (#2679): die Plattformen als Liste - die Karte zeigt sie kurz und das Schild „Crossplay“.
        "platforms": t.get("platforms") or [],
        "start_date": t.get("start_date"),
        # Das Event als Klammer (#1182): Liste und Startseite stellen das Turnier unter sein Event.
        "end_date": t.get("end_date"),
        "event_id": t.get("event_id"),
        "team_mode": t.get("team_mode"),
        "max_participants": t.get("max_participants"),
        "participant_count": t.get("participant_count", 0),
        "prize_pool": t.get("prize_pool"),
        "registration_enabled": t.get("registration_enabled"),
        "online_registration_enabled": t.get("online_registration_enabled"),
        "registration_open_from": t.get("registration_open_from"),
        "registration_open_until": t.get("registration_open_until"),
        "is_invite_only": t.get("is_invite_only"),
        "has_bracket_tree": t.get("has_bracket_tree", True),
        "engine_version": t.get("engine_version"),
        "ruleset_version": t.get("ruleset_version"),
        "version_inferred": bool(t.get("version_inferred")),
        # Liga (docs/LIGA.md): die Karte kennzeichnet eine Staffel („Liga · Staffel A“).
        **({"league_context": t["league_context"], "league_label": league_label(t)} if is_league_staffel(t) else {}),
        "game": {
            "id": game.get("id"),
            "name": game.get("name"),
            "short_name": game.get("short_name"),
            # Spiel-Plakette (#1317): Kürzel auf der Farbe des Spiels.
            "plaque_color": game_plaque.color_of(game),
            "cover_url": game.get("cover_url"),
            "logo_url": game.get("logo_url"),
        } if game else None,
    }


def _iso(dt):
    if dt is None:
        return None
    if isinstance(dt, datetime):
        return to_utc_iso(dt)  # ohne Zone die Wiener Uhr (#1568)
    if hasattr(dt, "isoformat"):
        return dt.isoformat()
    return dt


async def _create_initial_bracket_preview(db, tournament: dict, actor_id: str | None) -> dict | None:
    """Create a non-destructive empty bracket preview right after tournament creation."""
    return await _create_initial_stage_bracket_preview(db, tournament, actor_id)


def _prepare_tournament(t: dict) -> None:
    """Was ohne Datenbank geht - für ein einzelnes Turnier und die Liste gleich."""
    t.pop("creation_key", None)
    apply_competition_version_read_defaults(t)
    # Weiterkommen (#1590): ältere Turniere kennen nur den Schalter - gelesen wird immer der Modus.
    t[MODE_KEY] = advancement_mode_of(t, None)
    t["public_phase"] = derive_public_phase(t, "tournament")
    # Plattform (#1282): alte Schreibweisen („Swich 2“, „Nintendo Switch“) lesen sich als Name aus der Liste; alte Texte
    # mit mehreren („PC / PS5 / Xbox“) als Liste ``platforms`` (Crossplay, #2679).
    apply_platform(t)
    if is_league_staffel(t):
        t["league_label"] = league_label(t)  # Kennzeichnung „Liga · Staffel A“ (docs/LIGA.md)
        # Absage und Zurücknehmen (#2745, #2766): Kennungen von Leitung und Anmeldungen stehen in keiner Antwort.
        from services.league_staffel_restore import strip

        strip(t)


async def _enrich_tournament(t: dict, user: dict | None = None) -> dict:
    db = get_db()
    _prepare_tournament(t)
    if t.get("game_id"):
        g = await db.games.find_one({"id": t["game_id"]}, {"_id": 0})
        t["game"] = await _enrich_game_identity(db, g)
    # Partner II (#469): Partnervereine am Turnier, Kurzform mit Link auf die Partnerseite.
    await partner_pages.attach_partners(db, t)
    if t.get("event_id"):
        e = await db.events.find_one({"id": t["event_id"]}, {"_id": 0, "tournaments": 0, "f1_challenges": 0})
        if e and e.get("status") != "draft" and await lead_can_see(user, e.get("visibility") or "public"):
            t["event"] = public_event(e)
    t["participant_count"] = await db.tournament_registrations.count_documents(
        {"tournament_id": t["id"], "status": {"$in": ["approved", "checked_in"]}})
    return t


async def _enrich_tournaments(tournaments: list[dict], user: dict | None = None) -> None:
    """Wie ``_enrich_tournament``, aber eine Abfrage je Art für die ganze Liste - die Verwaltung lädt bis zu 500 Turniere."""
    db = get_db()
    tids = [t["id"] for t in tournaments]
    game_ids = sorted({t["game_id"] for t in tournaments if t.get("game_id")})
    event_ids = sorted({t["event_id"] for t in tournaments if t.get("event_id")})
    games = {row["id"]: await _enrich_game_identity(db, row)
             for row in await db.games.find({"id": {"$in": game_ids}}, {"_id": 0}).to_list(len(game_ids) + 1)}
    events: dict[str, dict] = {}
    seen_visibility: dict[str, bool] = {}
    async for event in db.events.find({"id": {"$in": event_ids}}, {"_id": 0, "tournaments": 0, "f1_challenges": 0}):
        visibility = event.get("visibility") or "public"
        if visibility not in seen_visibility:
            seen_visibility[visibility] = await lead_can_see(user, visibility)
        if event.get("status") != "draft" and seen_visibility[visibility]:
            events[event["id"]] = public_event(event)
    participants = {row["_id"]: row["count"] async for row in db.tournament_registrations.aggregate([
        {"$match": {"tournament_id": {"$in": tids}, "status": {"$in": ["approved", "checked_in"]}}},
        {"$group": {"_id": "$tournament_id", "count": {"$sum": 1}}},
    ])}
    await partner_pages.attach_partners_many(db, tournaments)
    for t in tournaments:
        _prepare_tournament(t)
        if t.get("game_id"):
            game = games.get(t["game_id"])
            t["game"] = dict(game) if game else None
        if t.get("event_id") in events:
            t["event"] = dict(events[t["event_id"]])
        t["participant_count"] = participants.get(t["id"], 0)


def _mode_query(mode: str) -> dict:
    """Online oder vor Ort (#1276) als Mongo-Filter - dieselbe Regel wie ``tournament_rules.tournament_event_mode``:
    hybrid zählt zu beiden; ohne gültigen Modus entscheiden die alten Schalter, sonst gilt online."""
    unset = {"event_mode": {"$nin": sorted(EVENT_MODES)}}
    if mode == "local":
        return {"$or": [{"event_mode": {"$in": ["local", "hybrid"]}}, {**unset, "is_hybrid": True}]}
    return {"event_mode": {"$ne": "local"}}


async def _games_with_tournaments(db, user, league: str, *, is_admin: bool, own_ids) -> list[dict]:
    """Die Spiele für die Chips der Turnierliste (#1276): nur Spiele mit Turnieren, die diese Person in der Liste sehen
    kann - dieselbe Sichtbarkeit wie die Liste (Review): ohne Entwürfe, ohne versteckte, ohne fremde Mitglieder-Turniere.
    Eigene (angemeldet oder als Helfer eingesetzt) zählen immer."""
    rows = await db.tournaments.find(
        {"status": {"$ne": "draft"}, "game_id": {"$nin": [None, ""]}, **league_filter(league)},
        {"_id": 0, "id": 1, "game_id": 1, "visibility": 1, "is_public": 1, "league_context": 1},
    ).to_list(5000)
    check = user_can_see if is_admin else lead_can_see
    allowed: dict[str, bool] = {}
    game_ids: set[str] = set()
    for row in rows:
        if row["game_id"] in game_ids:
            continue
        if row.get("id") in own_ids or (is_admin and not is_league_staffel(row)):
            game_ids.add(row["game_id"])
            continue
        if row.get("is_public") is False:
            continue
        visibility = row.get("visibility") or "public"
        if visibility not in allowed:
            allowed[visibility] = bool(await check(user, visibility))
        if allowed[visibility]:
            game_ids.add(row["game_id"])
    games = await db.games.find({"id": {"$in": sorted(game_ids)}},
                                {"_id": 0, "id": 1, "slug": 1, "name": 1, "short_name": 1, "plaque_color": 1}).to_list(200)
    # Die Chips tragen die Spiel-Plakette (#1317).
    return sorted(({"id": game["id"], "slug": game.get("slug"), "name": game.get("name"), "short_name": game.get("short_name"),
                    "plaque_color": game_plaque.color_of(game)} for game in games),
                  key=lambda game: str(game.get("name") or "").lower())


@router.get("")
async def list_tournaments(status: str | None = None, game_id: str | None = None,
                           event_id: str | None = None, limit: int = 100,
                           offset: int = 0, paged: bool = False, compact: bool = False,
                           include_drafts: bool = False, managed: bool = False,
                           league: Literal["include", "exclude", "only"] = "include",
                           game: str | None = Query(default=None, max_length=120),
                           mode: Literal["online", "local"] | None = None,
                           mine: bool = False,
                           user=Depends(get_optional_user)):
    """``league`` (docs/LIGA.md): ``include`` (Vorgabe - die App ohne neuen Build sieht Staffeln als Turniere),
    ``exclude`` (Web-Listen) oder ``only``.

    Filter der Turnierliste (#1276): ``game`` (Kurzname des Spiels, wie ``?game=`` in der Adresse), ``mode`` (online
    oder vor Ort) und ``mine`` (eigene Anmeldungen und die des Teams; ein Gast bekommt nichts)."""
    db = get_db()
    is_admin = is_confirmed_tournament_lead(user)
    assigned_ids = await assigned_tournament_ids(user)
    # Staffeln (#2203): Sie gehören der Liga. Wer sie leitet, sieht sie wie eine Turnierleitung ihre Turniere; die Turnierleitung
    # sieht sie wie alle anderen.
    staffeln = await league_permissions.staffel_access(db, user)
    led_staffeln = staffeln.query()
    if led_staffeln is not None:
        assigned_ids = sorted({*assigned_ids, *[row["id"] for row in await db.tournaments.find(led_staffeln, {"_id": 0, "id": 1}).to_list(2000)]})
    can_include_drafts = bool(include_drafts and (is_admin or assigned_ids))
    q = {}
    if status:
        if status == "draft" and not can_include_drafts:
            return []
        # Status-Gruppen (#2124): „Beendet“ und „Live“ der Turnierliste - ein einzelner Status bleibt wie bisher.
        q["status"] = {"$in": list(LIST_STATUS_GROUPS[status])} if status in LIST_STATUS_GROUPS else status
    elif include_drafts and is_admin:
        pass
    elif include_drafts and assigned_ids:
        q["$or"] = [{"status": {"$ne": "draft"}}, {"id": {"$in": assigned_ids}}]
    else:
        q["status"] = {"$ne": "draft"}
    if managed and not is_admin:
        # Verwaltungsliste (#1028): ohne die Turnierleitung über alle Turniere - dazu gehört die bestätigte
        # Zwei-Faktor-Anmeldung - nur die Turniere des eigenen Helfer-Einsatzes.
        q["id"] = {"$in": assigned_ids}
    assigned_visible_ids = assigned_ids if include_drafts or managed else []
    participant_visible_ids = await _user_tournament_participation_ids(db, user)
    if game_id:
        q["game_id"] = game_id
    if event_id:
        q["event_id"] = event_id
    q.update(league_filter(league))
    narrowing = []
    if game:
        # Auch ein alter Kurzname aus einem geteilten Link findet das Spiel (Review #1276).
        found, _renamed = await find_by_slug_or_history(db.games, game, {"_id": 0, "id": 1})
        narrowing.append({"game_id": found["id"]} if found else {"id": {"$in": []}})
    if mode:
        narrowing.append(_mode_query(mode))
    if mine:
        narrowing.append({"id": {"$in": sorted(participant_visible_ids)}})
    if narrowing:
        q["$and"] = [*q.get("$and", []), *narrowing]
    safe_limit = max(1, min(int(limit or 100), 500))
    projection = {"_id": 0}
    if compact:
        projection = {
            "_id": 0, "id": 1, "title": 1, "slug": 1, "banner_url": 1, "league_context": 1,
            "status": 1, "visibility": 1, "is_public": 1, "game_id": 1,
            "platform": 1, "platforms": 1, "start_date": 1, "end_date": 1, "event_id": 1, "team_mode": 1, "max_participants": 1,
            "prize_pool": 1, "registration_enabled": 1, "online_registration_enabled": 1,
            "registration_open_from": 1, "registration_open_until": 1, "is_invite_only": 1,
            # Turnierbaum je Format (#2124): ``has_bracket_tree`` braucht das Format.
            "format": 1,
        }
    fetch_limit = max(safe_limit, min(safe_limit + max(int(offset or 0), 0) + 80, 500))
    tournaments = await db.tournaments.find(q, projection).sort("created_at", -1).to_list(fetch_limit)
    if is_admin:
        visible = []
        for t in tournaments:
            if not is_league_staffel(t) or t.get("id") in participant_visible_ids or t.get("id") in assigned_ids:
                visible.append(t)
            elif t.get("status") != "draft" and t.get("is_public") is not False and await user_can_see(user, t.get("visibility") or "public"):
                visible.append(t)
        tournaments = visible
    else:
        visible = []
        for t in tournaments:
            if t.get("id") in assigned_visible_ids:
                visible.append(t)
            elif t.get("id") in participant_visible_ids:
                visible.append(t)
            elif t.get("status") == "draft":
                continue
            elif t.get("is_public") is not False and await lead_can_see(user, t.get("visibility") or "public"):
                visible.append(t)
        tournaments = visible
    # Kurze Liste (#2124): erst die Seite schneiden, dann nur sie anreichern - gleiche Reihenfolge, gleiche Zahl.
    total = len(tournaments)
    page_limit = max(1, min(int(limit or 48), 200))
    page_offset = max(0, int(offset or 0))
    if compact:
        tournaments = tournaments[page_offset:page_offset + page_limit]
    finance = await can_use_area(user, "finance")
    await _enrich_tournaments(tournaments, user)
    for t in tournaments:
        _expose_offer(t, finance)
        if not is_admin or (is_league_staffel(t) and not staffeln.covers(t)):
            # Der Umbau-Vorschlag für die Läufe (#1550) gehört der Turnierleitung; Helfer sehen ihn am Turnier selbst.
            t.pop("heat_rebuild_plan", None)
            t.pop("heat_rebuild_dismissed", None)
            t.pop("participant_removal_plan", None)
            # Punktabzüge und Entscheide (E.1, E.3) liest am Turnier nur die Leitung - öffentlich ist die Tabelle.
            league_table.strip_lead_fields(t)
    # Das Event als Klammer (#1182): die Kennung des Events nur, wenn es für die Person sichtbar ist (#1473).
    await hide_unseen_event_links(db, user, tournaments)
    await attach_has_bracket_tree(db, tournaments)
    if managed:
        # Liga-Stand (#2453): Die Verwaltungsliste zeigt bei Staffeln den Stand der Season statt „Entwurf“ - nur mit dem Liga-Recht
        # dieser Staffel. Helfer und die Turnierleitung ohne Bereich Ligen sehen Sichtbarkeit und Fenster einer Season nicht.
        await staffel_guard.attach_season_stand(db, [t for t in tournaments if staffeln.covers(t)])
    if compact:
        items = [_compact_tournament(t) for t in tournaments]
        if not paged:
            return items
        page = {"items": items, "total": total, "limit": page_limit, "offset": page_offset}
        if page_offset == 0:
            # Die Chips braucht nur die erste Seite (Review #1276) - „Mehr laden“ fragt ab 0 mit größerem limit.
            page["games"] = await _games_with_tournaments(
                db, user, league, is_admin=is_admin,
                own_ids={*participant_visible_ids, *assigned_visible_ids, *(assigned_ids if is_admin else [])})
        return page
    # Gäste und Mitglieder ohne Rechte am Turnier (#2185): nur die erlaubten Felder. Leitung und eingesetzte Helfer sehen alles.
    return [t if _sees_all_of(t, is_admin, staffeln, assigned_ids) else public_tournament(t) for t in tournaments]


def _sees_all_of(t: dict, is_admin: bool, staffeln, assigned_ids) -> bool:
    if t.get("id") in assigned_ids:
        return True
    return is_admin and (not is_league_staffel(t) or staffeln.covers(t))


@router.get("/{slug_or_id}")
async def get_tournament(slug_or_id: str, include_draft: bool = False, access: str | None = None,
                         user=Depends(get_optional_user), request: Request = None):
    db = get_db()
    t, was_old_slug = await find_by_slug_or_history(db.tournaments, slug_or_id, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    # Für die eigene Verwaltung (Pfad zur Season, Fast Laps des Events) - in einer Staffel das Liga-Recht (#2203).
    is_admin = await leads_tournament(user, t["id"])
    access_link = await validate_access_link(db, access, "tournament", t["id"], user, "view")
    hidden = None if access_link else await tournament_hidden_reason(db, t, user)
    # Vor-Ort-Zugang (#1592): wer sonst nichts sieht, aber den QR-Code eingelöst hat, bekommt die schlanke Ansicht.
    onsite_only = bool(hidden) and await onsite_access.has_pass(db, request, t)
    if hidden == 404 and not onsite_only:
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    if hidden and not onsite_only:
        raise HTTPException(status_code=403, detail="Turnier ist nicht sichtbar")
    if was_old_slug and t.get("slug"):
        suffix = f"?{urlencode({'access': access})}" if access else ""
        return RedirectResponse(url=f"/api/tournaments/{quote(str(t['slug']), safe='')}{suffix}", status_code=301)
    # Absage zurücknehmen (#2766): ob einzeln oder mit der Season abgesagt, ob ein Zurücknehmen offen ist - gelesen, bevor
    # ``_prepare_tournament`` die Felder abnimmt; nur „Liga verwalten“ bekommt es unten zu sehen.
    restore_view = None
    if is_league_staffel(t):
        from services.league_staffel_restore import admin_view

        restore_view = await admin_view(db, t)
    await _enrich_tournament(t, user)
    await attach_has_bracket_tree(db, [t])
    # Wie lang die Warteliste ist (#1941): das Bestätigungs-Blatt nennt bei vollem Cup den Platz - nur die Zahl.
    t["waitlist_count"] = await db.tournament_registrations.count_documents({"tournament_id": t["id"], "status": "waitlist"})
    # Anmeldung im Check-in nur mit Vor-Ort-Zugang (#2871) - schlanke und volle Seite zeigen „Mitspielen“ wie der Server.
    if t.get("status") in onsite_access.LATE_REGISTRATION_STATUSES:
        t["onsite_registration"] = onsite_only or await onsite_access.registration_open_on_site(db, request, t)
    if onsite_only:
        _expose_offer(t, False)
        league_table.strip_lead_fields(t)
        return onsite_access.slim_view(t)
    # Was die Person hier darf (#1353): die Verwaltung zeigt Knöpfe nur nach diesen Feldern.
    rights = await tournament_rights(user, t["id"])
    t.update(rights)
    if is_league_staffel(t):
        # Kopf der Staffel-Verwaltung (#2109): „Liga 1 · Staffel A – Season öffnen · Ligaseite“.
        # Der Admin-Pfad der Season nur für die Verwaltung (Turnierleitung oder Strukturrechte).
        t["league_links"] = await staffel_guard.staffel_links(
            db, t, with_admin_path=is_admin or bool(t.get("can_manage_structure")))
        if is_admin:
            # Liga-Stand (#2453): der Kopf der Staffel-Verwaltung zeigt den Stand der Season statt „Entwurf“ - nur mit dem Liga-Recht
            # (``is_admin`` ist bei einer Staffel ``leads_tournament``), nicht für Helfer mit Strukturrolle.
            await staffel_guard.attach_season_stand(db, [t])
        if t.get("can_edit_staffel") and restore_view is not None:
            t["staffel_restore"] = restore_view
    if not t.get("can_manage_structure") and "applications" not in (t.get("league_capabilities") or []):
        # Der Umbau-Vorschlag für die Läufe (#1550) und der für Austritt/Disqualifikation (#1553) sieht nur, wer ihn
        # auch bestätigen darf (Strukturrollen).
        t.pop("heat_rebuild_plan", None)
        t.pop("heat_rebuild_dismissed", None)
        t.pop("participant_removal_plan", None)
    if not is_admin and not t.get("can_manage_structure") and not t.get("league_capabilities"):
        # Punktabzüge und Entscheide (E.1, E.3) liest am Turnier nur die Leitung - öffentlich ist die Tabelle.
        league_table.strip_lead_fields(t)
    if access_link:
        await touch_access_link(db, access_link, user)
        t["access_link"] = public_access_link_payload(access_link)
    if t.get("event_id"):
        related_f1_query = {"event_id": t["event_id"]}
        if not is_admin:
            related_f1_query["status"] = {"$ne": "draft"}
        t["related_f1_challenges"] = await db.f1_challenges.find(
            related_f1_query,
            {"_id": 0, "id": 1, "title": 1, "slug": 1, "start_date": 1, "status": 1, "visibility": 1, "registration_enabled": 1, "online_registration_enabled": 1, "registration_open_from": 1, "registration_open_until": 1},
        ).to_list(50)
        if not is_admin:
            visible_f1 = []
            for c in t["related_f1_challenges"]:
                if await user_can_see(user, c.get("visibility") or "public"):
                    c["public_phase"] = derive_public_phase(c, "f1")
                    visible_f1.append(c)
            t["related_f1_challenges"] = visible_f1
        else:
            for c in t["related_f1_challenges"]:
                c["public_phase"] = derive_public_phase(c, "f1")
    _expose_offer(t, await can_use_area(user, "finance"))
    # Turnier nur mit Event-Anmeldung (#875): die Seite zeigt den Weg über das Event, bevor jemand scheitert.
    from services import tournament_event_gate
    t["event_gate"] = await tournament_event_gate.viewer_state(db, t, user)
    if not is_admin:
        # Das Event als Klammer nur, wenn die Person es sehen darf (#1473) - auch für Teilnehmende ohne Mitgliedschaft.
        await hide_unseen_event_links(db, user, [t])
    if not is_admin and not any(rights.values()):
        # Gäste und Mitglieder ohne Rechte am Turnier (#2185): nur die erlaubten Felder - Helfer mit irgendeinem Recht und die
        # Leitung brauchen für ihre Ansichten weiter alles.
        return public_tournament(t)
    return t


def _expose_offer(t: dict, finance: bool) -> None:
    """Startgeld (#319): Preisangabe für alle, die Konfiguration mit Dolibarr-Nummern nur für Finanzen."""
    offer = t.pop("billing", None)
    t["offer"] = pricing.public_offer(offer) if tournament_fees.charges(t, offer) else None
    if t["offer"]:
        # Zahlweise (#2869): Rechnung vorab, vor Ort oder wählbar - das Anmeldeformular sagt es vorher.
        t["offer"]["payment_mode"] = tournament_onsite_fees.payment_mode(offer)
    if finance:
        t["billing"] = offer or pricing.normalize_offer(None)


@router.post("")
async def create_tournament(body: TournamentCreate, me: dict = Depends(require_admin())):
    return await create_tournament_doc(body, me)


async def create_tournament_doc(body: TournamentCreate, me: dict) -> dict:
    """Anlegen ohne Route - auch für „+ Turnier in diesem Event“ (#1371, ``event_program_routes``)."""
    db = get_db()
    canonical_body = body.model_dump(mode="json")
    creation_digest = hashlib.sha256(
        json.dumps(canonical_body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    creation_key = f"{me['id']}:{creation_digest}"
    try:
        async with mutation_lock(db, "tournament:create"):
            existing = await db.tournaments.find_one({"creation_key": creation_key}, {"_id": 0})
            if existing:
                existing.pop("creation_key", None)
                apply_competition_version_read_defaults(existing)
                return {**existing, "auto_generated_bracket": None, "idempotent_replay": True}
            # Validate game
            chosen_game = await db.games.find_one({"id": body.game_id}, {"_id": 0, "id": 1, "match_modes": 1})
            if not chosen_game:
                raise HTTPException(status_code=400, detail="Spiel nicht gefunden")
            if await game_usage.chosen_is_archived(db, body.game_id):
                raise HTTPException(status_code=422, detail=game_usage.ARCHIVED_DETAIL)
            # Spielmodus (#2206): ein inaktiver oder archivierter steht für ein neues Turnier nicht zur Wahl.
            mode_problem = game_modes.choice_problem(chosen_game, [body.game_mode])
            if mode_problem:
                raise HTTPException(status_code=422, detail=mode_problem)
            doc = body.model_dump()
            # Teilnahme und Teamgröße wie beim Speichern prüfen (#2111, TA3): ein Team-Turnier ohne Größe hat 2.
            if doc.get("team_mode") == "team" and "team_size" not in body.model_fields_set:
                doc["team_size"] = 2
            doc.update(_normalize_team_settings({"team_mode": doc.get("team_mode"), "team_size": doc.get("team_size")}))
            sync_advancement_fields(doc)
            doc["partner_ids"] = await partner_pages.clean_partner_ids(db, doc.get("partner_ids"))
            doc["creation_key"] = creation_key
            billing = await tournament_fees.billing_updates(body.model_dump(exclude_unset=True), None, me)
            doc["billing"] = billing if billing is not None else pricing.normalize_offer(None)
            doc["slug"] = await unique_slug(db.tournaments, doc.get("slug") or doc.get("title"), fallback="turnier")
            doc["format_label"] = (doc.get("format_label") or "").strip() or None
            if doc.get("format") != "single_elim":
                doc["bronze_match"] = False
            # ISO-serialize datetimes
            for k in ["registration_open_from", "registration_open_until", "check_in_from",
                      "check_in_until", "start_date", "end_date"]:
                doc[k] = _iso(doc.get(k))
            doc["id"] = new_id()
            doc.update(new_competition_version_fields(doc.get("format")))
            # Allow scheduling directly (announced) — fall back to draft.
            if not doc.get("status"):
                doc["status"] = "draft"
            doc["created_at"] = now_utc().isoformat()
            doc["updated_at"] = now_utc().isoformat()
            doc["created_by"] = me["id"]
            try:
                await db.tournaments.insert_one(doc)
                reset_scope_cache()  # Live-Meldungen (#1801): Turnier und Event neu nachschlagen
            except DuplicateKeyError:
                existing = await db.tournaments.find_one({"creation_key": creation_key}, {"_id": 0})
                if not existing:
                    raise HTTPException(status_code=409, detail="Turnier konnte wegen einer parallelen Erstellung nicht angelegt werden")
                existing.pop("creation_key", None)
                apply_competition_version_read_defaults(existing)
                return {**existing, "auto_generated_bracket": None, "idempotent_replay": True}
            # Protokoll (#2111, TA19): wer welches Turnier angelegt hat.
            await _audit_tournament_action(db, "tournament.create", me.get("id"), doc["id"], {
                "title": doc.get("title"), "format": doc.get("format"), "status": doc.get("status"),
                "event_id": doc.get("event_id"),
            })
            auto_preview = await _create_initial_bracket_preview(db, doc, me.get("id"))
            if doc.get("status") != "draft":
                # Gleich mit „Anmeldung offen“ angelegt: angekündigt wie ein Statuswechsel (#572).
                from services.discord_threads import status_written
                await status_written(db, doc["id"], None)
                # Neue Turniere (#3298): „Anmeldung offen“ an alle, die das Spiel gewählt haben - wie beim Statuswechsel.
                from services import tournament_progress
                await tournament_progress.status_changed(db, doc["id"], None, doc.get("status"))
            doc.pop("_id", None)
            doc.pop("creation_key", None)
            apply_competition_version_read_defaults(doc)
            apply_platform(doc)
            _expose_offer(doc, await user_has_area(me, "finance"))
            doc["auto_generated_bracket"] = auto_preview
            doc["idempotent_replay"] = False
            return doc
    except MutationLockBusy:
        raise HTTPException(status_code=409, detail="Eine Turniererstellung wird bereits verarbeitet. Bitte erneut versuchen.")


@router.put("/{tid}")
@router.patch("/{tid}")
async def update_tournament(tid: str, body: TournamentUpdate, me: dict = Depends(require_lead_of("manage")),
                            _mutation_tid: str = Depends(_serialized_tournament_write)):
    db = get_db()
    tid = await _resolve_tid(tid)
    if body.game_id and not await db.games.find_one({"id": body.game_id}, {"id": 1}):
        raise HTTPException(status_code=400, detail="Spiel nicht gefunden")
    existing = await _ensure_tournament_unlocked(db, tid)
    if await game_usage.chosen_is_archived(db, body.game_id, existing.get("game_id")):
        raise HTTPException(status_code=422, detail=game_usage.ARCHIVED_DETAIL)
    raw_updates = body.model_dump(exclude_unset=True)
    # Spielmodus (#2206): neu wählen nur aktive; der schon gesetzte bleibt gültig, auch wenn er inzwischen inaktiv ist. Wechselt
    # das Spiel, ist nichts „schon gesetzt“ - ein mitgenommener Modus wird gegen das neue Spiel geprüft, auch ohne ``game_mode``.
    mode_game_id = raw_updates.get("game_id") or existing.get("game_id")
    same_game = mode_game_id == existing.get("game_id")
    wanted_mode = raw_updates["game_mode"] if "game_mode" in raw_updates else existing.get("game_mode")
    if wanted_mode and mode_game_id and ("game_mode" in raw_updates or not same_game):
        mode_game = await db.games.find_one({"id": mode_game_id}, {"_id": 0, "match_modes": 1})
        mode_problem = game_modes.choice_problem(mode_game, [wanted_mode], [existing.get("game_mode")] if same_game else [])
        if mode_problem:
            raise HTTPException(status_code=422, detail=mode_problem)
    # Status nur über den Ablauf (#2109): ``POST /status`` prüft Spielplan, Check-in und schreibt ins Protokoll - das
    # Formular nicht. Derselbe Status stört nicht, ein anderer wird abgelehnt (alle Turniere).
    problem = staffel_guard.status_problem(raw_updates, existing) or staffel_guard.staffel_update_problem(
        raw_updates, existing)
    if problem:
        raise HTTPException(status_code=400, detail=problem)
    # Ab dem Ende des Check-ins steht der Baum (#2120, TA9): Format, Teilnahme, Teamgröße und Spiel bleiben, wie sie
    # sind - sonst liefe das Turnier mit Anmeldungen und Spielen im alten Zustand weiter.
    fixed_problem = await tournament_guard.structure_update_problem(db, raw_updates, existing)
    if fixed_problem:
        raise HTTPException(status_code=409, detail=fixed_problem)
    preview_changed = tournament_guard.changed_fields(raw_updates, existing, tournament_guard.PREVIEW_FIELDS)
    raw_updates.pop("status", None)
    if _min_over_max(raw_updates, existing):
        raise HTTPException(status_code=422, detail=MIN_OVER_MAX)
    # Event als Klammer (#1371): verbunden wird nur im Event. Derselbe Wert stört nicht, ein anderer wird abgelehnt.
    if "event_id" in raw_updates:
        if (raw_updates.pop("event_id") or None) != (existing.get("event_id") or None):
            raise HTTPException(status_code=400, detail=EVENT_LINK_ONLY_IN_EVENT)
    if "partner_ids" in raw_updates:
        raw_updates["partner_ids"] = await partner_pages.clean_partner_ids(db, raw_updates["partner_ids"], keep=existing.get("partner_ids"))
    if "format_label" in raw_updates:
        raw_updates["format_label"] = (raw_updates.get("format_label") or "").strip() or None
    if "award_images" in raw_updates:
        from services.awards import clean_award_images
        raw_updates["award_images"] = clean_award_images(raw_updates.get("award_images"))
    if MODE_KEY in raw_updates or LEGACY_MODE_KEY in raw_updates:
        # Modus und alter Schalter bleiben im Gleichschritt (#1590); fehlt der Modus, folgt er dem Schalter.
        sync_advancement_fields(raw_updates)
    effective_format = raw_updates.get("format", existing.get("format"))
    if effective_format != "single_elim":
        raw_updates["bronze_match"] = False
    nullable_fields = {
        "description", "platform", "event_id", "registration_open_from",
        "registration_open_until", "check_in_from", "check_in_until",
        "start_date", "end_date", "rules", "prize_pool", "prize_places",
        "stream_link", "twitch_channel", "discord_link", "location",
        "banner_url", "stream_platform", "stream_url", "stream_title", "format_label",
        "result_entry_mode", "schedule_mode",
        # Leer: die Dauer bzw. der Modus kommt vom Spiel (#1554).
        "match_duration_minutes", "game_mode",
        # Fristen (#1551): leer heißt wieder Standard.
        "no_show_minutes_on_site", "no_show_minutes_online", "result_confirm_minutes_online", "result_confirm_hours_league",
        # Show-Auslosung (#1590): leer heißt wieder Vorgabe (10 Minuten).
        "draw_show_minutes",
    }
    updates = {k: v for k, v in raw_updates.items() if v is not None or k in nullable_fields}
    billing = await tournament_fees.billing_updates(raw_updates, existing, me)
    if billing is not None:
        updates["billing"] = billing
    else:
        updates.pop("billing", None)
    slug_source = slug_source_for_update(raw_updates, existing, "title", fallback="turnier")
    if slug_source is not None:
        updates["slug"] = await unique_slug(db.tournaments, slug_source, current_id=tid, fallback="turnier")
        apply_slug_history(existing, updates)
    if "team_mode" in updates or "team_size" in updates:
        normalized_team_settings = _normalize_team_settings({
            "team_mode": updates.get("team_mode", existing.get("team_mode") or "solo"),
            "team_size": updates.get("team_size", existing.get("team_size") or 1),
        })
        updates["team_mode"] = normalized_team_settings["team_mode"]
        updates["team_size"] = normalized_team_settings["team_size"]
    for k in ["registration_open_from", "registration_open_until", "check_in_from",
              "check_in_until", "start_date", "end_date"]:
        if k in updates:
            updates[k] = _iso(updates[k])
    updates["updated_at"] = now_utc().isoformat()
    await db.tournaments.update_one({"id": tid}, {"$set": updates})
    reset_scope_cache()  # Live-Meldungen (#1801): Turnier und Event neu nachschlagen
    # Protokoll (#2111, TA19): welche Felder sich geändert haben - nur die Namen, keine Inhalte (Regeln, Abrechnung).
    changed = sorted(key for key, value in updates.items() if key != "updated_at" and existing.get(key) != value)
    if changed:
        await _audit_tournament_action(db, "tournament.update", me.get("id"), tid, {"fields": changed})
    t = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    auto_preview = None
    if preview_changed:
        # Vor dem Ende des Check-ins (#2120, TA9): die Vorschau folgt dem neuen Format bzw. der Teilnahme - vorher
        # baute das Auffrischen weiter aus der alten Phase, ein auf Doppel-K.-o. umgestelltes Turnier lief als K.-o.
        auto_preview = await _rebuild_preview_after_structure_change(db, t, existing, me.get("id"), preview_changed)
    t.pop("creation_key", None)
    apply_competition_version_read_defaults(t)
    apply_platform(t)
    # Absage und Zurücknehmen (#2766, Review N3): auch die Antwort auf das Speichern trägt keine Kennungen von Leitung und Anmeldungen.
    from services.league_staffel_restore import strip

    strip(t)
    _expose_offer(t, await user_has_area(me, "finance"))
    if auto_preview is not None:
        t["auto_generated_bracket"] = auto_preview
    return t


def _min_over_max(updates: dict, existing: dict) -> bool:
    """Min. über Max. (#2111, TA3) - nur, wenn die Anfrage eines der beiden ändert; gespeicherte Altwerte stören nicht."""
    if updates.get("min_participants") is None and updates.get("max_participants") is None:
        return False
    try:
        low = int(updates.get("min_participants") or existing.get("min_participants") or 0)
        high = int(updates.get("max_participants") or existing.get("max_participants") or 0)
    except (TypeError, ValueError):
        return False
    return bool(low and high and low > high)


EMPTY_STAGE_SETTING = (None, "", False, [], {})


def _is_default_stage(stage: dict, tournament: dict) -> bool:
    """Ist die Phase noch genau die, die das Format von selbst anlegt (Name, Typ, Einstellungen)? Eine eigene Phase
    (anderer Name, Best of, Schema, Renn-Einstellungen …) baut ein Formatwechsel nicht still mit Standardwerten neu."""
    defaults = _stage_defaults_for_tournament_format(tournament, None)
    if not defaults:
        return False
    if (stage.get("name") or "") != defaults["name"] or stage.get("stage_type") != defaults["stage_type"] \
            or stage.get("match_type") != defaults["match_type"]:
        return False
    wanted = defaults["settings"]
    for key, value in (stage.get("settings") or {}).items():
        if key in wanted:
            if value != wanted[key]:
                return False
        elif value not in EMPTY_STAGE_SETTING:
            return False
    return True


async def _rebuild_preview_after_structure_change(db, tournament: dict, previous: dict, actor_id: str | None,
                                                  fields: list[str]) -> dict | None:
    """Die Vorschau neu bauen, wenn Format, Teilnahme oder Teamgröße sich vor dem Ende des Check-ins ändern.

    Nur über einer reinen Vorschau (keine echten Spiele, höchstens eine Phase):
    - Teilnahme oder Teamgröße: die Phase bleibt, wie sie ist (Name, Best of, Schema …); nur ihre Vorschau-Spiele
      werden neu gebaut, geplante Zeiten und Stationen gehen mit (Review #2120).
    - Format: neu angelegt wird nur die Standard-Phase des alten Formats. Eine eigene Phase bleibt stehen - dort baut
      die Turnierleitung selbst mit „Speichern & Struktur anwenden“ neu (``custom_stages``)."""
    tid = tournament["id"]
    stages = await db.tournament_stages.find({"tournament_id": tid}, {"_id": 0}).sort("number", 1).to_list(200)
    if len(stages) > 1:
        return {"ok": False, "reason": "custom_stages", "preview": True}
    matches = await db.matches_v2.find({"tournament_id": tid}, {"_id": 0}).to_list(5000)
    if any(not match.get("is_preview") for match in matches):
        return None
    stage = stages[0] if stages else None
    if stage and "format" in fields and not _is_default_stage(stage, previous):
        return {"ok": False, "reason": "custom_stages", "preview": True}
    match_plan = _collect_match_plan(matches)
    match_ids = [match["id"] for match in matches if match.get("id")]
    built = None
    if stage and "format" not in fields:
        registrations = await db.tournament_registrations.find(
            {"tournament_id": tid, "status": {"$in": ["approved", "checked_in"]}}, {"_id": 0}).to_list(5000)
        try:
            rebuilt = build_matches_v2_from_schema(tournament, stage, registrations, preview=True)
        except BracketSchemaError:
            return {"ok": False, "reason": "schema_error", "preview": True}
        _apply_match_plan(rebuilt, match_plan, _v2_plan_key)
        await _drop_matches(db, match_ids)
        if rebuilt:
            await db.matches_v2.insert_many(rebuilt)
        await persist_competition_versions(db, tournament, "graph")
        built = {"ok": True, "engine": "stages", "stage_id": stage["id"], "match_count": len(rebuilt),
                 "preview": True, "participant_count": len(registrations)}
    else:
        await _drop_matches(db, match_ids)
        if stage:
            await db.tournament_stages.delete_many({"tournament_id": tid})
        built = await _create_initial_stage_bracket_preview(db, tournament, actor_id)
        if built:
            # Geplante Zeiten und Stationen, wo das neue Format dieselben Spiele hat.
            fresh = await db.matches_v2.find({"tournament_id": tid}, {"_id": 0}).to_list(5000)
            for match in fresh:
                if match_plan.get(_v2_plan_key(match)):
                    planned = _apply_match_plan([dict(match)], match_plan, _v2_plan_key)[0]
                    await db.matches_v2.update_one({"id": match["id"]}, {"$set": {
                        key: value for key, value in planned.items() if match.get(key) != value}})
    await _audit_tournament_action(db, "tournament.structure.preview_rebuilt", actor_id, tid, {
        "fields": fields, "removed_match_count": len(match_ids), "match_count": (built or {}).get("match_count", 0),
        "stage_kept": bool(stage) and "format" not in fields,
    })
    return built or {"ok": True, "preview": True, "match_count": 0}


async def _drop_matches(db, match_ids: list[str]) -> None:
    if match_ids:
        await db.match_reports_v2.delete_many({"match_id": {"$in": match_ids}})
        await db.matches_v2.delete_many({"id": {"$in": match_ids}})
        await free_stations_of_deleted_matches(db, match_ids)


@router.delete("/{tid}")
async def delete_tournament(tid: str, me: dict = Depends(require_lead_of("season")),
                            _mutation_tid: str = Depends(_serialized_tournament_write)):
    db = get_db()
    tid = await _resolve_tid(tid)
    stored = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    if not stored:
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    # Liga-Staffel (#2109): löschen nur vor dem Start - danach „Abgesagt“ oder „Archiviert“. Alle anderen Turniere nur
    # als Entwurf ohne Ergebnisse (#2111, TA18).
    if is_league_staffel(stored):
        problem = await staffel_guard.staffel_delete_problem(db, stored)
    else:
        problem = await tournament_guard.delete_problem(db, stored)
    if problem:
        raise HTTPException(status_code=409, detail=problem)
    from services.tournament_purge import purge_tournament
    await purge_tournament(db, tid)
    reset_scope_cache()  # Live-Meldungen (#1801): Turnier und Event neu nachschlagen
    await _audit_tournament_action(db, "tournament.delete", me.get("id"), tid, {
        "title": stored.get("title"), "status": stored.get("status"), "format": stored.get("format"),
        "staffel": is_league_staffel(stored),
    })
    return {"ok": True}


@router.get("/{slug_or_id}/streams")
async def tournament_live_streams(slug_or_id: str, user=Depends(get_optional_user), request: Request = None):
    """„Turnier live“ (#579): die laufenden Streams der Teilnehmer, nur Personen mit öffentlichem Profil.

    Wer das Turnier sieht (dieselbe Regel wie die Turnierseite, auch „Nur Mitglieder“), bekommt die Streams (#1831).
    Wer die Turnierseite öffnen kann, das Turnier aber nicht sieht (403, Vor-Ort-Zugang), bekommt eine leere Liste statt
    eines Fehlers - die Seite sagt selbst, was sie zeigt. Was die Turnierseite mit 404 beantwortet, bleibt 404."""
    from services import tournament_streams
    db = get_db()
    t, _ = await find_by_slug_or_history(db.tournaments, slug_or_id, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    hidden = await tournament_hidden_reason(db, t, user)
    if hidden == 404 and not await onsite_access.has_pass(db, request, t):
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    if hidden:
        return []
    return await tournament_streams.participant_streams(db, t)
