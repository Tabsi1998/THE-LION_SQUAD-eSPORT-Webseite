"""Gemeinsame Helfer der Turnierrouten.

Hier liegt, was mehrere Fachmodule brauchen: Sichtbarkeit und Berechtigung,
Sperren, Audit, Vorschauen und der Planungsbericht. Dieses Modul hat keinen
Router und importiert kein Fachmodul - so kann kein Ringimport entstehen.
"""
from fastapi import Depends, HTTPException, Request
from typing import Optional
from datetime import datetime, timedelta, timezone
import math
import os
from pydantic import BaseModel, Field
from database import get_db
from services.visibility import user_can_see
from services.station_labels import attach_station_info
from services.station_runtime import free_stations_of_deleted_matches, held_calls, tell_withdrawn_calls
from services.match_duration import effective_match_duration, load_duration_game
from auth import get_current_user
from services.league_permissions import READ
from services.tournament_permissions import READ_STAFF_ROLES, has_tournament_staff_permission, require_tournament_lead
from services.tournament_rules import match_policy, tournament_modes
from services.permissions import is_confirmed_tournament_lead
from services.custom_bracket import BracketSchemaError, build_matches_v2_from_schema
from services.draw_records import record_build_draws
from services.heat_rebuild import evaluate_after_write
from services.competition_engine import GRAPH, preferred_engine
from services.competition_formats import find_format_capability
from services.competition_versions import persist_competition_versions
from services.mutation_lock import MutationLockBusy, mutation_lock, tournament_write_resource
from services.slug_utils import find_by_slug_or_history
from services.league_scope import is_league_staffel
from services.tournament_guard import match_can_be_rebuilt
from models import now_utc, new_id
from services.competition_usage import record_write
from services.date_text import as_utc


# Turnierleitung über alle Turniere; Moderatoren und andere Helfer nur über ihren Einsatz im Turnier.
STAFF_ROLES = {"tournament_admin", "club_admin", "superadmin"}


MAX_INITIAL_PREVIEW_MATCHES = 512


TOURNAMENT_MUTATION_LOCKED_DETAIL = "Turnier ist gesperrt und kann nur noch angesehen oder geloescht werden."


# Mit Herkunft (schedule_source): ein vorgeplanter Planer-Termin bleibt Planer-Termin, ein fester bleibt fest.
MATCH_PLAN_FIELDS = ("scheduled_at", "duration_minutes", "station_id", "admin_note", "map", "best_of", "schedule_source")


MATCH_PLAN_ACTIVE_STATUSES = {"preview", "pending", "ready", "scheduled", "in_progress", "waiting_result"}


MATCH_PLAN_DONE_STATUSES = {"completed", "forfeit", "cancelled", "archived", "bye"}


class TournamentBracketStructurePayload(BaseModel):
    stage_type: Optional[str] = None
    match_type: Optional[str] = None
    name: Optional[str] = None
    settings: dict = Field(default_factory=dict)


def _next_power_of_two(n: int) -> int:
    return 1 if n <= 1 else 2 ** math.ceil(math.log2(n))


def _estimated_match_count(tournament: dict) -> int:
    fmt = tournament.get("format") or "single_elim"
    legs = tournament.get("round_robin_legs")
    if fmt == "league" and legs:
        # Liga mit festgelegten Runden (Staffel, #2201): genau die Paarungen, nichts wird auf einen Baum gerundet.
        teams = max(2, int(tournament.get("max_participants") or 2))
        return teams * (teams - 1) // 2 * max(1, int(legs))
    count = _next_power_of_two(max(2, int(tournament.get("max_participants") or 2)))
    if fmt == "single_elim":
        return max(1, count - 1) + (1 if tournament.get("bronze_match") and count >= 4 else 0)
    if fmt == "double_elim":
        rounds = int(math.log2(count))
        loser_rounds = max(1, 2 * (rounds - 1))
        loser_matches = 0
        current = max(1, count // 4)
        for round_index in range(loser_rounds):
            loser_matches += max(1, current)
            if round_index % 2 == 1:
                current = max(1, current // 2)
        grand_finals = {"none": 0, "single": 1}.get(str(tournament.get("grand_final_mode") or "reset"), 2)
        return max(1, count - 1) + loser_matches + grand_finals
    if fmt == "round_robin":
        return (count * (count - 1)) // 2
    if fmt == "league":
        return count * (count - 1)
    return 0


def _can_create_initial_legacy_preview(tournament: dict) -> bool:
    capability = find_format_capability(tournament.get("format"))
    if not capability or capability.initial_preview_engine != "legacy":
        return False
    return 0 < _estimated_match_count(tournament) <= MAX_INITIAL_PREVIEW_MATCHES


GROUP_TARGET_SIZE = 4


def _default_group_count(tournament: dict) -> int:
    """How many groups a group stage starts with, from the field size.

    A fixed default of four turned eight participants into four pairs - four
    "groups" of two, where every group is decided by a single match. Aiming for
    groups of about four keeps a group stage what it is: a few matches inside
    each group before anyone advances.
    """
    size = max(2, int(tournament.get("max_participants") or 0) or 2)
    return max(1, min(size // GROUP_TARGET_SIZE, size // 2))


def _can_create_initial_stage_preview(tournament: dict) -> bool:
    capability = find_format_capability(tournament.get("format"))
    if not capability or capability.initial_preview_engine != "stage":
        return False
    if capability.auto_match_limit != "legacy_estimate":
        return True
    # Jeder gegen jeden wächst quadratisch: eine Liga mit 64 Teilnehmern wären
    # über viertausend Spiele. Die Obergrenze gilt unabhängig vom Speicher.
    return 0 < _estimated_match_count(tournament) <= MAX_INITIAL_PREVIEW_MATCHES



def _v2_plan_key(match: dict) -> tuple:
    return (
        "v2",
        int(match.get("stage_number") or 0),
        match.get("section") or "",
        match.get("match_key") or "",
        int(match.get("round") or 0),
        int(match.get("order") or match.get("position") or 0),
    )


def _collect_match_plan(v2_matches: list[dict] | None = None) -> dict[tuple, dict]:
    plan: dict[tuple, dict] = {}
    for match in v2_matches or []:
        fields = {field: match.get(field) for field in MATCH_PLAN_FIELDS if match.get(field) is not None}
        if fields:
            plan[_v2_plan_key(match)] = fields
    return plan


def _apply_match_plan(matches: list[dict], plan: dict[tuple, dict], key_fn) -> list[dict]:
    for match in matches:
        fields = plan.get(key_fn(match))
        if not fields:
            continue
        match.update(fields)
        if fields.get("scheduled_at") and match.get("status") in {"preview", "pending", "ready", "scheduled"}:
            match["status"] = "scheduled"
    return matches


def _parse_plan_dt(value) -> datetime | None:
    """Ein gespeicherter Zeitpunkt in UTC - ohne Zone gilt die Wiener Uhr (#1568, ``date_text.as_utc``)."""
    return as_utc(value)


def _plan_duration(match: dict, tournament: dict | None = None, stage: dict | None = None, game: dict | None = None) -> int:
    """Die Dauer für Planungsprüfung und Export - ``_collect_plan_matches`` rechnet sie mit Phase und Game vor."""
    if match.get("_planned_minutes"):
        return match["_planned_minutes"]
    return effective_match_duration(match, stage=stage, tournament=tournament, game=game)


def _plan_match_label(match: dict) -> str:
    return (
        match.get("match_key")
        or match.get("round_name")
        or (f"Spiel #{int(match.get('match_index') or 0) + 1}" if match.get("match_index") is not None else None)
        or match.get("id")
        or "Match"
    )


def _plan_match_sort(match: dict) -> tuple:
    scheduled = _parse_plan_dt(match.get("scheduled_at")) or datetime.max.replace(tzinfo=timezone.utc)
    return (
        scheduled,
        int(match.get("stage_number") or 0),
        str(match.get("section") or match.get("bracket") or ""),
        int(match.get("round") or 0),
        int(match.get("order") or match.get("position") or match.get("match_index") or 0),
        str(match.get("match_key") or match.get("id") or ""),
    )


def _plan_station_label(match: dict) -> str:
    return match.get("station_label") or match.get("station_name") or (match.get("station") or {}).get("name") or match.get("station_id") or ""


def _match_participant_count(match: dict) -> int:
    if match.get("slots"):
        return len([slot for slot in match.get("slots") or [] if slot.get("registration_id")])
    return int(bool(match.get("participant_a_id"))) + int(bool(match.get("participant_b_id")))


def _match_minimum_players(match: dict) -> int:
    if match.get("slots"):
        try:
            return max(1, int((match.get("settings") or {}).get("min_players") or 2))
        except (TypeError, ValueError):
            return 2
    return 2


def _match_has_minimum_players(match: dict, allow_preview: bool = True) -> bool:
    if not allow_preview and (match.get("is_preview") or match.get("status") == "preview"):
        return False
    return _match_participant_count(match) >= _match_minimum_players(match)


async def _collect_plan_matches(db, tid: str) -> tuple[list[dict], dict]:
    tournament = await db.tournaments.find_one({"id": tid}, {"_id": 0}) or {}
    matches = await db.matches_v2.find({"tournament_id": tid}, {"_id": 0}).to_list(3000)
    # Die Dauer aus der ganzen Kette (Phase, Turnier, Game; #1554) - vorher fehlten hier Phase und Game.
    stages = {stage["id"]: stage for stage in await db.tournament_stages.find(
        {"tournament_id": tid}, {"_id": 0, "id": 1, "settings": 1}).to_list(200)}
    game = await load_duration_game(db, tournament)
    for match in matches:
        match["_collection"] = "matches_v2"
        match["_planned_minutes"] = effective_match_duration(
            match, stage=stages.get(match.get("stage_id") or ""), tournament=tournament, game=game)
    await attach_station_info(db, matches)
    return sorted(matches, key=_plan_match_sort), tournament


def _planning_report(
    matches: list[dict],
    tournament: dict | None = None,
    participant_count: int | None = None,
    require_fixed_bracket: bool = False,
) -> dict:
    tournament = tournament or {}
    warnings: list[dict] = []
    errors: list[dict] = []
    # Dieselbe Regel wie am Server und im Admin (#1132): ohne Angabe melden online die Spieler selbst.
    modes = tournament_modes(tournament)
    event_mode, result_entry_mode, schedule_mode = modes["event_mode"], modes["result_entry_mode"], modes["schedule_mode"]
    if event_mode == "local" and result_entry_mode != "staff_only":
        warnings.append({
            "type": "rule_mode_conflict",
            "severity": "warning",
            "message": "Vor-Ort-Turnier erlaubt Spieler-Ergebnismeldungen. Für lokale Events ist meist 'Nur Turnierleitung' sinnvoll.",
        })
    if event_mode == "local" and schedule_mode != "fixed_by_staff":
        warnings.append({
            "type": "rule_mode_conflict",
            "severity": "warning",
            "message": "Vor-Ort-Turnier erlaubt Terminabstimmung. Für lokale Events ist meist 'Fix durch Turnierleitung' sinnvoll.",
        })
    if event_mode == "online" and result_entry_mode == "staff_only":
        warnings.append({
            "type": "rule_mode_conflict",
            "severity": "warning",
            "message": "Online-Turnier mit „Ergebniserfassung: Nur Turnierleitung“ – Teilnehmer können keine Ergebnisse melden.",
        })
    if is_league_staffel(tournament):
        # Review #2766 (p9): Vor „Liga starten“ einer Staffel, deren erste Spielwoche schon vorbei ist (etwa nach dem Zurücknehmen einer
        # alten Absage), sagt die Planung es - starten geht trotzdem.
        from services.staffel_restore_core import START_PAST, start_past

        past = start_past(tournament)
        if past:
            warnings.append({"type": "start_in_past", "severity": "warning", "message": START_PAST.format(date=past)})
    planned_by_station: dict[str, list[dict]] = {}
    active_matches = [
        match for match in matches
        if match.get("status") not in MATCH_PLAN_DONE_STATUSES
    ]
    plannable_matches = [match for match in active_matches if _match_participant_count(match)]
    ready_matches = [
        match for match in active_matches
        if _match_has_minimum_players(match, allow_preview=not require_fixed_bracket)
    ]
    for match in plannable_matches:
        label = _plan_match_label(match)
        if not _match_has_minimum_players(match, allow_preview=not require_fixed_bracket):
            warnings.append({
                "type": "incomplete_match",
                "severity": "warning",
                "match_id": match.get("id"),
                "label": label,
                "message": f"{label}: zu wenige Teilnehmer für einen sicheren Start.",
            })
            continue
        # Liga-Staffel (#2096): Termine kommen aus den Spielwochen (Einigung oder Standardtermin) - ohne Startzeit ist
        # dort der Normalfall, kein Hinweis.
        if not match.get("scheduled_at") and not is_league_staffel(tournament):
            warnings.append({"type": "missing_time", "severity": "warning", "match_id": match.get("id"), "label": label, "message": f"{label}: keine Startzeit geplant."})
        # Stationen gibt es nur vor Ort (#1552): online und Liga bekommen keine und auch keine Warnung dazu.
        if not match.get("station_id") and match_policy(match, tournament)["event_mode"] == "local":
            warnings.append({"type": "missing_station", "severity": "warning", "match_id": match.get("id"), "label": label, "message": f"{label}: keine Station geplant."})
        scheduled = _parse_plan_dt(match.get("scheduled_at"))
        if scheduled and match.get("station_id"):
            planned_by_station.setdefault(match["station_id"], []).append({
                "match": match,
                "start": scheduled,
            })
    for station_id, rows in planned_by_station.items():
        enriched = []
        for row in rows:
            duration = _plan_duration(row["match"], tournament)
            enriched.append({**row, "end": row["start"] + timedelta(minutes=duration), "duration": duration})
        enriched.sort(key=lambda row: row["start"])
        for index, current in enumerate(enriched):
            for other in enriched[index + 1:]:
                if other["start"] >= current["end"]:
                    break
                station = _plan_station_label(current["match"]) or station_id
                msg = f"{station}: {_plan_match_label(current['match'])} überschneidet sich mit {_plan_match_label(other['match'])}."
                errors.append({
                    "type": "station_overlap",
                    "severity": "error",
                    "station_id": station_id,
                    "station": station,
                    "match_id": current["match"].get("id"),
                    "other_match_id": other["match"].get("id"),
                    "message": msg,
                })
    try:
        minimum_participants = max(2, int(tournament.get("min_participants") or 2))
    except (TypeError, ValueError):
        minimum_participants = 2
    if participant_count is not None and participant_count < minimum_participants:
        errors.insert(0, {
            "type": "insufficient_participants",
            "severity": "error",
            "participant_count": participant_count,
            "minimum_participants": minimum_participants,
            "message": f"Nur {participant_count} von mindestens {minimum_participants} Teilnehmern sind startbereit.",
        })
    if require_fixed_bracket and not ready_matches:
        errors.insert(0, {
            "type": "no_playable_matches",
            "severity": "error",
            "message": "Es gibt keinen fixierten, vollständig belegten Match-Start. Bracket und Teilnehmer prüfen.",
        })
    return {
        "ok": not errors,
        "rule_policy": {
            "event_mode": event_mode,
            "result_entry_mode": result_entry_mode,
            "schedule_mode": schedule_mode,
        },
        "error_count": len(errors),
        "warning_count": len(warnings),
        "participant_count": participant_count,
        "minimum_participants": minimum_participants,
        "checked_matches": len(plannable_matches),
        "ready_match_count": len(ready_matches),
        "errors": errors,
        "warnings": warnings,
    }


def _stage_defaults_for_tournament_format(tournament: dict, body: TournamentBracketStructurePayload | None = None) -> dict | None:
    fmt = (tournament.get("format") or "single_elim")
    capability = find_format_capability(fmt)
    settings = dict((body.settings if body else {}) or {})
    default_stage_type = (
        capability.canonical_stage_type
        if capability and capability.stage_generator_available
        else None
    )
    stage_type = (body.stage_type if body else None) or default_stage_type
    if not stage_type:
        return None
    if capability and stage_type == default_stage_type:
        default_match_type = capability.canonical_match_type
    else:
        default_match_type = "ffa" if stage_type.startswith("ffa_") or stage_type == "simple" else "duel"
    match_type = (body.match_type if body else None) or default_match_type
    settings.setdefault("match_size", 4 if match_type == "ffa" else 2)
    settings.setdefault("min_players", 2)
    if stage_type == "round_robin_groups":
        # Eine Gruppe ist ein Round Robin, mehrere sind eine Gruppenphase.
        settings.setdefault("group_count", _default_group_count(tournament) if fmt == "groups" else 1)
    settings.setdefault("qualifiers_per_match", 2 if match_type == "ffa" else 1)
    settings.setdefault("score_type", "points")
    settings.setdefault("calculation", "points")
    return {
        "name": (body.name if body and body.name else "Turnierbaum"),
        "number": 1,
        "stage_type": stage_type,
        "match_type": match_type,
        "settings": settings,
        "status": "pending",
    }


def _is_staff(user: dict | None) -> bool:
    # Bereich Turnierleitung aus Rolle oder Freigabe (#1350) - nicht mehr die Rollenliste STAFF_ROLES - und, wie jeder
    # Adminbereich, nur mit bestätigter Zwei-Faktor-Anmeldung (#291).
    return is_confirmed_tournament_lead(user)


async def _is_tournament_staff(tid: str, user: dict | None, roles: set[str] | None = None) -> bool:
    """Leitung oder Helfer dieses Turniers (lesen). Steht auch für die Turnierleitung: Sie zählt hier mit - außer in einer
    Liga-Staffel, dort gelten die Liga-Rechte (#2203)."""
    return await has_tournament_staff_permission(user, tid, roles or READ_STAFF_ROLES, capability=READ)


def require_lead_of(capability, param: str = "tid"):
    """Wächter für Routen, die ein Turnier in der Adresse tragen und bei normalen Turnieren den Bereich Turnierleitung
    verlangen. In einer Staffel gilt stattdessen das Liga-Recht ``capability`` (#2203, docs/LIGA.md Abschnitt 12)."""

    async def dep(request: Request, user: dict = Depends(get_current_user)) -> dict:
        reference = request.path_params.get(param)
        row = await get_db().tournaments.find_one({"$or": [{"id": reference}, {"slug": reference}]}, {"_id": 0, "id": 1})
        await require_tournament_lead(user, (row or {}).get("id"), capability)
        return user

    return dep


def _is_tournament_locked(tournament: dict | None) -> bool:
    return bool(tournament and tournament.get("locked_at"))


async def _ensure_tournament_unlocked(db, tid: str) -> dict:
    tournament = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    if not tournament:
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    if _is_tournament_locked(tournament):
        raise HTTPException(status_code=423, detail=TOURNAMENT_MUTATION_LOCKED_DETAIL)
    return tournament


# Wer als Teilnehmer sein Turnier sieht (#1592): nur aktive Anmeldungen - positiv aufgezählt, damit ein neuer oder
# unbekannter Status (ausgetreten, disqualifiziert, abgelehnt, storniert …) nie still Sicht gibt.
PARTICIPANT_STATUSES = frozenset({"pending", "approved", "waitlist", "checked_in"})


async def _user_tournament_participation_ids(db, user: dict | None) -> set[str]:
    if not user:
        return set()
    team_ids = [
        row["team_id"] for row in await db.team_members.find(
            {"user_id": user["id"]},
            {"_id": 0, "team_id": 1},
        ).to_list(200)
        if row.get("team_id")
    ]
    query = {
        "status": {"$in": list(PARTICIPANT_STATUSES)},
        "$or": [{"user_id": user["id"]}],
    }
    if team_ids:
        query["$or"].append({"team_id": {"$in": team_ids}})
    return set(await db.tournament_registrations.distinct("tournament_id", query))


async def _user_participates_in_tournament(db, tid: str, user: dict | None) -> bool:
    if not user:
        return False
    participant_ids = await _user_tournament_participation_ids(db, user)
    return tid in participant_ids


async def tournament_hidden_reason(db, t: dict, user: dict | None) -> int | None:
    """Die eine Sichtbarkeitsregel für Turnier-, Baum-, Spielplan- und Match-Routen (#1592) - ``None``: sichtbar,
    sonst der Status (404 unbekannt, 403 nicht sichtbar).

    Leitung und zugeordnete Helfer sehen alles. Teilnehmende sehen ihr Turnier immer - auch „Nur Mitglieder“ und „nicht
    öffentlich“ (etwa über den Vor-Ort-Zugang angemeldete Begleitpersonen); mit der Abmeldung endet das. Alle anderen
    nach der Sichtbarkeit. Was am Turnier hängt (das Event), bleibt hinter ``hide_unseen_event_links``."""
    if await _is_tournament_staff(t["id"], user):
        return None
    if t.get("status") == "draft":
        return 404
    if await _user_participates_in_tournament(db, t["id"], user):
        return None
    if t.get("is_public") is False:
        return 404
    if not await user_can_see(user, t.get("visibility") or "public"):
        return 403
    return None


async def _get_visible_tournament(tid: str, user: dict | None) -> dict:
    db = get_db()
    t = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    hidden = await tournament_hidden_reason(db, t, user)
    if hidden == 404:
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    if hidden:
        raise HTTPException(status_code=403, detail="Turnier ist nicht sichtbar")
    return t


def _deleted_account(reg: dict) -> bool:
    """Einzelanmeldung eines gelöschten Kontos (#2676) - ein Team bleibt ein Team, auch wenn die anmeldende Person geht."""
    return bool(reg.get("anonymized_at")) and not _team_entry(reg)


def _public_registration(reg: dict, user: dict | None, is_staff: bool) -> dict:
    if is_staff:
        out = {key: value for key, value in reg.items() if key not in {"_id", "identity_key"}}
        if _deleted_account(reg):
            out["deleted"] = True
        return out
    is_self = bool(user and reg.get("user_id") == user.get("id"))
    out = {
        "id": reg.get("id"),
        "tournament_id": reg.get("tournament_id"),
        "status": reg.get("status"),
        "display_name": reg.get("display_name") or reg.get("ingame_name"),
        "ingame_name": reg.get("ingame_name"),
        "team_id": reg.get("team_id"),
        "seed": reg.get("seed"),
        "created_at": reg.get("created_at"),
    }
    if _deleted_account(reg):
        # Gelöschtes Konto (#2676): das Raster zeigt ein neutrales Symbol statt „GU“ - der Name sagt es ohnehin.
        out["deleted"] = True
    if is_self:
        out["user_id"] = reg.get("user_id")
        # Die eigene Wahl bei „wählbar“ (#2902) - auch ohne Preis (Warteliste, ausstehend) sagt die Turnierseite danach.
        if reg.get("fee_payment"):
            out["fee_payment"] = reg.get("fee_payment")
        from services.tournament_fees import public_price
        price = public_price(reg)
        if price:
            out["price"] = price
    return out


def _team_entry(reg: dict) -> bool:
    return bool(reg.get("team_id")) or reg.get("registration_type") == "team"


async def attach_registration_avatars(db, raw_regs: list[dict], public_regs: list[dict], viewer: dict | None) -> None:
    """Profilbilder an Turnier-Anmeldungen (#2676) nach der gemeinsamen Regel (``profile_avatars.visible_avatars``): das
    eigene immer, sonst nur bei gelistetem Profil - auch für die Leitung. Gerechnet aus den Rohdaten, bevor
    ``_public_registration`` die Kennung herausnimmt. Wo die Zeile ein Konto trägt (Leitung, eigene Zeile), steht das Bild
    dort (`user.avatar_url`); fremde Einzelanmeldungen bekommen nur `avatar_url` - ohne Benutzername und Kennung. Team-
    Anmeldungen zeigen ihr Logo, nie das Bild der Person, die angemeldet hat; anonymisierte Anmeldungen nie ein Bild."""
    from services.profile_avatars import visible_avatars

    owner = {reg.get("id"): reg.get("user_id") for reg in raw_regs if reg.get("user_id") and not reg.get("anonymized_at")}
    avatars = await visible_avatars(db, owner.values(), viewer)
    solo = {reg.get("id") for reg in raw_regs if not _team_entry(reg)}
    for row in public_regs:
        avatar = avatars.get(owner.get(row.get("id")) or "")
        if isinstance(row.get("user"), dict):
            row["user"]["avatar_url"] = avatar
        elif row.get("id") in solo:
            row["avatar_url"] = avatar


def _normalize_team_settings(doc: dict) -> dict:
    mode = doc.get("team_mode") or "solo"
    if mode not in {"solo", "team"}:
        raise HTTPException(status_code=422, detail="Teilnahme muss 'solo' oder 'team' sein")
    if mode == "solo":
        doc["team_mode"] = "solo"
        doc["team_size"] = 1
        return doc
    team_size = int(doc.get("team_size") or 2)
    if team_size < 2 or team_size > 6:
        raise HTTPException(status_code=422, detail="Spieler pro Team muss zwischen 2 und 6 liegen")
    doc["team_mode"] = "team"
    doc["team_size"] = team_size
    return doc


async def _enrich_game_identity(db, game: dict | None) -> dict | None:
    if not game:
        return None
    from services import game_plaque

    game_plaque.attach(game)  # Spiel-Plakette (#1317): die Farbe aufgelöst
    parent = None
    if game.get("parent_game_id"):
        parent = await db.games.find_one({"id": game.get("parent_game_id")}, {"_id": 0})
    name = (game.get("name") or "").strip()
    parent_name = ((parent or {}).get("name") or "").strip()
    if game.get("kind") == "edition" and parent_name and name and not name.lower().startswith(f"{parent_name.lower()}:") and name.lower() != parent_name.lower():
        game["display_name"] = f"{parent_name}: {name}"
    else:
        game["display_name"] = name
    if parent:
        game["parent_game"] = {
            "id": parent.get("id"),
            "name": parent.get("name"),
            "display_name": parent.get("display_name") or parent.get("name"),
            "slug": parent.get("slug"),
            "short_name": parent.get("short_name"),
        }
    source = game
    source_id = game.get("identity_source_game_id")
    if not source_id and game.get("inherit_player_ids") is not False:
        source_id = game.get("parent_game_id")
    if source_id:
        source = await db.games.find_one({"id": source_id}, {"_id": 0}) or game
    seen = set()
    fields = []
    for field in (source.get("player_id_fields") or []) + (game.get("player_id_fields") or []):
        if not isinstance(field, dict) or not field.get("key") or field["key"] in seen:
            continue
        seen.add(field["key"])
        fields.append(field)
    game["identity_game_slug"] = source.get("slug") or game.get("slug")
    game["identity_game_name"] = source.get("name") or game.get("name")
    game["effective_player_id_fields"] = fields
    return game


def _required_game_fields(game: dict | None) -> list[dict]:
    """Die Pflicht-IDs eines Spiels (nach ``_enrich_game_identity`` samt denen des Hauptspiels)."""
    fields = []
    for field in (game or {}).get("effective_player_id_fields") or (game or {}).get("player_id_fields") or []:
        if isinstance(field, dict) and field.get("required") is not False and field.get("key"):
            fields.append(field)
    return fields


def _profile_player_ids(user: dict | None, game: dict | None) -> dict:
    """Die Spiel-IDs aus dem Profil für dieses Spiel: die des Hauptspiels gelten für seine Versionen (wie im Profil
    gruppiert), eigene Werte der Version gehen vor."""
    if not game:
        return {}
    profile_ids = (user or {}).get("game_ids") or {}
    source_slug = game.get("identity_game_slug")
    source_ids = (profile_ids.get(source_slug) if source_slug else {}) or {}
    own_ids = profile_ids.get(game.get("slug")) or {}
    return {**source_ids, **own_ids}


def _missing_game_fields(game: dict | None, player_ids: dict | None) -> list[str]:
    """Namen der Pflicht-IDs, die in ``player_ids`` fehlen oder leer sind."""
    return [
        field.get("label") or field.get("key")
        for field in _required_game_fields(game)
        if not str((player_ids or {}).get(field.get("key"), "")).strip()
    ]


async def _audit_tournament_action(db, action: str, actor_id: str | None,
                                   target_id: str, data: dict | None = None) -> None:
    # Strukturarbeit ist der zweite Schreibweg neben den Ergebnissen; welche
    # Engine dabei bedient wurde, steht in den mitgegebenen Daten.
    await record_write(
        (data or {}).get("engine") or "unknown",
        action,
        tournament_id=target_id,
        format_key=(data or {}).get("format"),
    )
    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": action,
        "target_id": target_id,
        "actor_id": actor_id,
        "data": data or {},
        "created_at": now_utc().isoformat(),
    })


async def _create_initial_stage_bracket_preview(db, tournament: dict, actor_id: str | None) -> dict | None:
    """Create a V2 preview stage for free/custom bracket formats."""
    if not _can_create_initial_stage_preview(tournament):
        return None
    tid = tournament["id"]
    if await db.tournament_stages.count_documents({"tournament_id": tid}):
        return None
    if await db.matches_v2.count_documents({"tournament_id": tid}):
        return None

    stage_defaults = _stage_defaults_for_tournament_format(tournament, None)
    if not stage_defaults:
        return None
    stage = {
        **stage_defaults,
        "id": new_id(),
        "tournament_id": tid,
        "created_at": now_utc().isoformat(),
        "updated_at": now_utc().isoformat(),
        "created_by": actor_id,
    }
    registrations = await db.tournament_registrations.find(
        {"tournament_id": tid, "status": {"$in": ["approved", "checked_in"]}},
        {"_id": 0},
    ).to_list(5000)
    try:
        matches = build_matches_v2_from_schema(tournament, stage, registrations, preview=True)
    except BracketSchemaError:
        return None
    if not matches:
        return None

    await db.tournament_stages.insert_one(stage)
    await db.matches_v2.insert_many(matches)
    await persist_competition_versions(db, tournament, "graph")
    await _audit_tournament_action(
        db,
        "tournament.stage.preview_create",
        actor_id,
        tid,
        {
            "stage_id": stage["id"],
            "stage_type": stage.get("stage_type"),
            "match_type": stage.get("match_type"),
            "match_count": len(matches),
            "participant_count": len(registrations),
        },
    )
    return {
        "ok": True,
        "engine": "stages",
        "stage_id": stage["id"],
        "match_count": len(matches),
        "preview": True,
        "participant_count": len(registrations),
    }



# Wann ein Spiel beim Neubau verschwinden darf, steht seit #2120 in ``services/tournament_guard`` - dieselbe Regel
# zählt dort die begonnenen Spiele für die Rückfragen.
_v2_match_can_be_rebuilt = match_can_be_rebuilt


async def _rebuild_checkin_bracket_after_staff_change(db, tournament: dict, actor_id: str | None) -> dict | None:
    """Rebuild the fixed check-in bracket after staff changes, until real play starts."""
    tid = tournament["id"]
    registrations = await db.tournament_registrations.find(
        {"tournament_id": tid, "status": {"$in": ["approved", "checked_in"]}},
        {"_id": 0},
    ).to_list(5000)
    if len(registrations) < 2:
        return None

    v2_matches = await db.matches_v2.find({"tournament_id": tid}, {"_id": 0}).to_list(3000)
    match_plan = _collect_match_plan(v2_matches)
    locked_v2 = [m.get("id") for m in v2_matches if not _v2_match_can_be_rebuilt(m)]
    if locked_v2:
        return {
            "ok": False,
            "reason": "matches_started",
            "preview": False,
            "participant_count": len(registrations),
            "locked_match_count": len(locked_v2),
        }

    stages = await db.tournament_stages.find(
        {"tournament_id": tid},
        {"_id": 0},
    ).sort("number", 1).to_list(200)
    if stages:
        if v2_matches:
            # Alle Kennungen, die gleich gelöscht werden - nicht nur die gelesenen (#2386, Review).
            match_ids = await db.matches_v2.distinct("id", {"tournament_id": tid})
            withdrawn = await held_calls(db, match_ids)
            if match_ids:
                await db.match_reports_v2.delete_many({"match_id": {"$in": match_ids}})
            await db.matches_v2.delete_many({"tournament_id": tid})
            await free_stations_of_deleted_matches(db, match_ids)
            await tell_withdrawn_calls(db, withdrawn)

        changed_stages: list[dict] = []
        total_matches = 0
        for stage in stages:
            try:
                matches = build_matches_v2_from_schema(tournament, stage, registrations, preview=False)
            except BracketSchemaError as exc:
                return {
                    "ok": False,
                    "reason": "schema_error",
                    "detail": str(exc),
                    "preview": False,
                    "participant_count": len(registrations),
                }
            if not matches:
                continue
            _apply_match_plan(matches, match_plan, _v2_plan_key)
            await db.matches_v2.insert_many(matches)
            # Gemischt (#1548): schon beim Bau entschiedene Auslosungen (Liga, kampflose Runde) ins Protokoll.
            await record_build_draws(db, matches, actor_id=actor_id)
            await db.tournament_stages.update_one(
                {"id": stage["id"]},
                {"$set": {"status": "ready", "updated_at": now_utc().isoformat()}},
            )
            changed_stages.append({
                "stage_id": stage["id"],
                "stage_number": stage.get("number"),
                "stage_type": stage.get("stage_type"),
                "match_count": len(matches),
            })
            total_matches += len(matches)

        if not changed_stages:
            return None
        await persist_competition_versions(db, tournament, "graph")
        await _audit_tournament_action(
            db,
            "tournament.stage.checkin_rebuild_after_registration",
            actor_id,
            tid,
            {
                "stage_count": len(changed_stages),
                "match_count": total_matches,
                "participant_count": len(registrations),
            },
        )
        # Unterbesetzte Läufe (#1550): nach jedem Neubau prüfen.
        await evaluate_after_write(db, tid, actor_id=actor_id, trigger="checkin")
        return {
            "ok": True,
            "engine": "stages",
            "match_count": total_matches,
            "participant_count": len(registrations),
            "stages": changed_stages,
            "preview": False,
            "reason": "checkin_rebuild",
        }

    return None


async def _resolve_tid(slug_or_id: str) -> str:
    """Resolve slug to id if needed. Returns id or raises 404."""
    db = get_db()
    t, _ = await find_by_slug_or_history(db.tournaments, slug_or_id, {"id": 1})
    if not t:
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    return t["id"]


TOURNAMENT_BUSY_DETAIL = "Eine Turnieraktion wird bereits verarbeitet. Bitte erneut versuchen."
REGISTRATION_WAIT_DEFAULT_SECONDS = 20.0
REGISTRATION_WAIT_MIN_SECONDS = 2.0
REGISTRATION_WAIT_MAX_SECONDS = 60.0


def registration_wait_seconds(environ=None) -> float:
    """Wie lange An- und Abmeldungen auf die Turnier-Sperre warten (#1826).

    Am Einlass scannen Gruppen den Vor-Ort-QR-Code im selben Moment; jede Anmeldung hält die Sperre kurz (Platz zählen,
    Vorschau, Startgeld). Die Anfragen stellen sich daher an, statt nach zwei Sekunden mit „bitte erneut versuchen“
    abzubrechen. Einstellbar über ``REGISTRATION_LOCK_WAIT_SECONDS`` (2 bis 60 Sekunden, Standard 20)."""
    raw = str((environ if environ is not None else os.environ).get("REGISTRATION_LOCK_WAIT_SECONDS", "")).strip()
    try:
        value = float(raw) if raw else REGISTRATION_WAIT_DEFAULT_SECONDS
    except ValueError:
        value = REGISTRATION_WAIT_DEFAULT_SECONDS
    if not math.isfinite(value):
        value = REGISTRATION_WAIT_DEFAULT_SECONDS
    return min(REGISTRATION_WAIT_MAX_SECONDS, max(REGISTRATION_WAIT_MIN_SECONDS, value))


async def _serialized_tournament_write(tid: str):
    """Serialize critical writes for one canonical tournament across workers."""
    db = get_db()
    resolved_tid = await _resolve_tid(tid)
    try:
        async with mutation_lock(db, tournament_write_resource(resolved_tid)):
            yield resolved_tid
    except MutationLockBusy:
        raise HTTPException(status_code=409, detail=TOURNAMENT_BUSY_DETAIL)


async def _serialized_registration_write(tid: str):
    """Wie ``_serialized_tournament_write``, aber mit der Wartezeit für An- und Abmeldungen (#1826)."""
    db = get_db()
    resolved_tid = await _resolve_tid(tid)
    try:
        async with mutation_lock(db, tournament_write_resource(resolved_tid), wait_seconds=registration_wait_seconds()):
            yield resolved_tid
    except MutationLockBusy:
        raise HTTPException(status_code=409, detail=TOURNAMENT_BUSY_DETAIL)


# ---------- Swiss / Groups specific ----------
async def _competition_engine(db, tid: str, tournament: dict | None = None) -> str:
    """Which store this tournament writes to.

    Existing documents decide first: a tournament stays in the engine it was
    built in, so neither generator can move a running one behind the organiser's
    back. A stage without matches already counts - it is the structure the next
    round will be written into.

    Only a tournament that has nothing yet follows its format, and every format
    now points at the graph. The classic store is no longer read at all (#231).
    """
    if await db.tournament_stages.count_documents({"tournament_id": tid}):
        return GRAPH
    if await db.matches_v2.count_documents({"tournament_id": tid}):
        return GRAPH
    return preferred_engine((tournament or {}).get("format"))
