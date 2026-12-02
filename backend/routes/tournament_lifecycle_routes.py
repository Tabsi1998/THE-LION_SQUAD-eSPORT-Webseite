"""Turnierstatus wechseln sowie Turniere sperren und entsperren.

Dazu, was im Turnierablauf am Bildschirm gebraucht wird (Meilenstein 60): „Pause bis“ beim Status „Pausiert“ (#1123)
und der Sponsor je Runde für „Runde 2 präsentiert von“ (#1125) - beides nur durch die Turnierleitung.
"""
import logging

from fastapi import HTTPException, Depends
from pydantic import BaseModel, ConfigDict, Field
from database import get_db
from auth import get_current_user
from services.tournament_permissions import (
    STRUCTURE_STAFF_ROLES,
    leads_tournament,
    require_tournament_staff_permission,
)
from services.custom_bracket import BracketSchemaError, build_matches_v2_from_schema
from services.draw_records import record_build_draws
from services.competition_read import load_competition_read_model, observe_structure_read
from services.heat_rebuild import evaluate_after_write
from services.competition_standings import placement_rows_for_structure
from services.competition_versions import persist_competition_versions
from services.tv_display import ROUND_SPONSOR_MAX, pause_until_value, round_sponsor_rows
from models import REGISTRATION_LIMIT, now_utc
from services.log_safe import log_safe
from services.match_pause import settle_pause
from services.league_scope import is_league_staffel
from services.league_service import season_follows_first_staffel
from services.staffel_guard import season_cancelled_problem, staffel_cancelled_problem, staffel_status_problem
from services.station_runtime import free_stations_of_deleted_matches
from services.change_events import reset_scope_cache
from services.public_phase import parse_dt
from routes.tournament_common import (
    require_lead_of,
    _apply_match_plan,
    _audit_tournament_action,
    _collect_match_plan,
    _collect_plan_matches,
    _create_initial_stage_bracket_preview,
    _ensure_tournament_unlocked,
    _planning_report,
    _resolve_tid,
    _serialized_tournament_write,
    _v2_match_can_be_rebuilt,
    _v2_plan_key,
)
from routes.tournament_router import router


logger = logging.getLogger("tls.tournament")

LOCKABLE_TOURNAMENT_STATUSES = {"completed", "results_published", "archived", "cancelled"}
# Erneutes Veröffentlichen, dessen Punkte in einer abgeschlossenen Jahreswertung stehen (#2123): nichts geändert.
SEASON_POINTS_SKIPPED = ("Die Jahrespunkte dieses Turniers stehen in einer abgeschlossenen Jahreswertung und bleiben "
                         "unverändert – wie ihre festgeschriebene Rangliste. Gewinne und Auszeichnungen sind angeglichen.")


def _live_start_blocker(report: dict, force: bool) -> dict | None:
    errors = report.get("errors") or []
    hard_block = any(error.get("type") == "no_playable_matches" for error in errors)
    if not errors or (force and not hard_block):
        return None
    return {
        "code": "tournament_not_ready",
        "message": (
            "Turnier kann ohne spielbares Match nicht gestartet werden."
            if hard_block
            else "Die Turnierplanung enthält Konflikte. Bitte beheben oder „Trotzdem live“ bestätigen."
        ),
        "force_allowed": not hard_block,
        "planning": report,
    }


# Wer in den festen Baum kommt: ohne Check-in alle Bestätigten, mit Check-in nur, wer eingecheckt hat (#1551).
BRACKET_STATUSES = ("approved", "checked_in")
CHECKED_IN_STATUSES = ("checked_in",)


async def _finalize_stage_previews_for_checkin(db, tournament: dict, actor_id: str | None,
                                               statuses: tuple[str, ...] = BRACKET_STATUSES) -> dict | None:
    """Convert stage previews into fixed matches - at the end of the check-in or at the start."""
    tid = tournament["id"]
    stages = await db.tournament_stages.find({"tournament_id": tid}, {"_id": 0}).sort("number", 1).to_list(200)
    if not stages:
        return None
    registrations = await db.tournament_registrations.find(
        {"tournament_id": tid, "status": {"$in": list(statuses)}},
        {"_id": 0},
    ).to_list(5000)
    if len(registrations) < 2:
        return None

    changed_stages: list[dict] = []
    total_matches = 0
    for stage in stages:
        existing_matches = await db.matches_v2.find({"stage_id": stage["id"]}, {"_id": 0}).to_list(3000)
        match_plan = _collect_match_plan(existing_matches)
        if existing_matches and not all(match.get("is_preview") for match in existing_matches):
            continue
        try:
            matches = build_matches_v2_from_schema(tournament, stage, registrations, preview=False)
        except BracketSchemaError:
            continue
        if not matches:
            continue
        _apply_match_plan(matches, match_plan, _v2_plan_key)
        # Vorgeplant, aber der fixe Baum hat andere Spiele (z. B. weniger Eingecheckte): was nicht passt, bleibt ohne
        # Termin, und der Matchplan sagt „Baum hat sich geändert - neu planen“ (bis zum nächsten Übernehmen).
        tree_changed = bool(match_plan) and {_v2_plan_key(match) for match in existing_matches} != {_v2_plan_key(match) for match in matches}
        if existing_matches:
            match_ids = await db.matches_v2.distinct("id", {"stage_id": stage["id"]})
            if match_ids:
                await db.match_reports_v2.delete_many({"match_id": {"$in": match_ids}})
            await db.matches_v2.delete_many({"stage_id": stage["id"]})
            await free_stations_of_deleted_matches(db, match_ids)
        await db.matches_v2.insert_many(matches)
        # Gemischt (#1548): schon beim Bau entschiedene Auslosungen (Liga, kampflose Runde) ins Protokoll.
        await record_build_draws(db, matches, actor_id=actor_id)
        await db.tournament_stages.update_one(
            {"id": stage["id"]},
            {"$set": {"status": "ready", "updated_at": now_utc().isoformat(), **({"schedule_hint": "tree_changed"} if tree_changed else {})}},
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
        "tournament.stage.finalize_checkin",
        actor_id,
        tid,
        {
            "stage_count": len(changed_stages),
            "match_count": total_matches,
            "participant_count": len(registrations),
        },
    )
    # Unterbesetzte Läufe (#1550): gleich nach dem Bau prüfen - zusammenlegen, ausgleichen, abkürzen (oder vorschlagen).
    await evaluate_after_write(db, tid, actor_id=actor_id, trigger="checkin")
    return {
        "ok": True,
        "engine": "stages",
        "match_count": total_matches,
        "participant_count": len(registrations),
        "stages": changed_stages,
        "preview": False,
    }


async def _finalize_bracket_for_checkin(
    db, tournament: dict, actor_id: str | None, *, checked_in_only: bool = False,
) -> dict | None:
    """Run the final bracket mix once: when the check-in ends (only checked-in participants) or, without a check-in,
    when the tournament starts (everyone approved). A fixed bracket stays as it is."""
    tid = tournament["id"]
    stage_count = await db.tournament_stages.count_documents({"tournament_id": tid})
    if not stage_count:
        stage_preview = await _create_initial_stage_bracket_preview(db, tournament, actor_id)
        if stage_preview:
            stage_count = await db.tournament_stages.count_documents({"tournament_id": tid})
    if stage_count:
        statuses = CHECKED_IN_STATUSES if checked_in_only else BRACKET_STATUSES
        finalized = await _finalize_stage_previews_for_checkin(db, tournament, actor_id, statuses)
        return finalized

    v2_matches = await db.matches_v2.find({"tournament_id": tid}, {"_id": 0}).to_list(3000)
    if v2_matches and not all(_v2_match_can_be_rebuilt(match) for match in v2_matches):
        return None
    if v2_matches:
        # Alle Kennungen, die gleich gelöscht werden - nicht nur die gelesenen (#2386, Review).
        match_ids = await db.matches_v2.distinct("id", {"tournament_id": tid})
        if match_ids:
            await db.match_reports_v2.delete_many({"match_id": {"$in": match_ids}})
        await db.matches_v2.delete_many({"tournament_id": tid})
        await free_stations_of_deleted_matches(db, match_ids)

    return None


def _check_in_begin(tournament: dict, now_iso: str) -> dict:
    """„Check-in starten“ vor der eingestellten Zeit (#1938): der Check-in läuft ab jetzt - „Check-in öffnet“ folgt dem,
    sonst stünde auf der Turnierseite „Check-in öffnet in 5 Minuten“, während eingecheckt wird. Ohne Zeit wird der
    Beginn festgehalten; eine schon vergangene Zeit bleibt stehen."""
    planned = parse_dt(tournament.get("check_in_from"))
    if planned and planned <= parse_dt(now_iso):
        return {}
    return {"check_in_from": now_iso}


async def close_check_in(db, tournament: dict, actor_id: str | None) -> dict | None:
    """Check-in-Ende (#1551, E5): der Baum entsteht aus denen, die eingecheckt sind - nicht schon beim Öffnen. Das
    Turnier bleibt im Status „Check-in“ (der Status springt nicht mehr auf „Anmeldung geschlossen“ zurück); am Turnier
    steht ``check_in_closed_at``. Ein zweiter Aufruf baut nichts neu und schreibt kein zweites Protokoll."""
    tid = tournament["id"]
    built = await _finalize_bracket_for_checkin(db, tournament, actor_id, checked_in_only=True)
    if tournament.get("check_in_closed_at"):
        return built
    closed_at = now_utc().isoformat()
    change = {"check_in_closed_at": closed_at, "updated_at": closed_at}
    # Endet der Check-in früher als eingestellt (Turnier starten), gilt das wirkliche Ende (#1938) - Turnierseite, TV und
    # App zeigten sonst ein Ende nach dem Start. Das übergebene Turnier trägt es mit (Statuswechsel im Scheduler).
    planned_end = parse_dt(tournament.get("check_in_until"))
    if not planned_end or planned_end > parse_dt(closed_at):
        change["check_in_until"] = closed_at
    result = await db.tournaments.update_one({"id": tid, "check_in_closed_at": None}, {"$set": change})
    if getattr(result, "modified_count", 0) and "check_in_until" in change:
        tournament["check_in_until"] = closed_at
    if getattr(result, "modified_count", 0):
        participant_count = await db.tournament_registrations.count_documents({"tournament_id": tid, "status": "checked_in"})
        await _audit_tournament_action(db, "tournament.checkin.close", actor_id, tid, {
            "participant_count": participant_count, "bracket_built": bool(built),
        })
    return built


@router.post("/{tid}/lock")
async def lock_tournament(tid: str, me: dict = Depends(require_lead_of("manage")),
                          _mutation_tid: str = Depends(_serialized_tournament_write)):
    db = get_db()
    tid = await _resolve_tid(tid)
    tournament = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    if not tournament:
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    if tournament.get("locked_at"):
        return {"ok": True, "locked_at": tournament["locked_at"], "idempotent_replay": True}
    if tournament.get("status") not in LOCKABLE_TOURNAMENT_STATUSES:
        raise HTTPException(status_code=400, detail="Nur beendete, veröffentlichte, archivierte oder abgesagte Turniere können gesperrt werden.")
    now = now_utc().isoformat()
    await db.tournaments.update_one(
        {"id": tid},
        {"$set": {"locked_at": now, "locked_by": me.get("id"), "updated_at": now}},
    )
    await _audit_tournament_action(db, "tournament.lock", me.get("id"), tid, {"status": tournament.get("status")})
    return {"ok": True, "locked_at": now, "idempotent_replay": False}


@router.post("/{tid}/unlock")
async def unlock_tournament(tid: str, me: dict = Depends(require_lead_of("manage")),
                            _mutation_tid: str = Depends(_serialized_tournament_write)):
    db = get_db()
    tid = await _resolve_tid(tid)
    tournament = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    if not tournament:
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    if not tournament.get("locked_at"):
        return {"ok": True, "idempotent_replay": True}
    now = now_utc().isoformat()
    await db.tournaments.update_one(
        {"id": tid},
        {"$unset": {"locked_at": "", "locked_by": ""}, "$set": {"updated_at": now}},
    )
    await _audit_tournament_action(db, "tournament.unlock", me.get("id"), tid, {"previous_locked_at": tournament.get("locked_at")})
    return {"ok": True, "idempotent_replay": False}


def _pause_change(tournament: dict, previous: str | None, status: str, body: dict) -> tuple[dict, dict]:
    """„Pause bis“ (#1123) beim Statuswechsel: nur zum Status „Pausiert“; ohne Uhrzeit „Kurze Pause“. Jeder andere
    Status (Weiterspielen) löscht die Uhrzeit. Gibt zurück, was gesetzt und was gelöscht wird.

    Spielzeit-Uhr (#1167): Seit wann pausiert ist (``paused_at``) steht ab dem Pausieren am Turnier - auch, wenn nur „Pause
    bis“ geändert wird und es noch fehlt (Pause von vor #1167). Beim Weiterspielen fällt es weg; die Pausendauer der
    laufenden Spiele summiert ``services.match_pause.settle_pause``."""
    pause_set: dict = {}
    pause_unset: dict = {}
    if status == "paused" and (previous != "paused" or not tournament.get("paused_at")):
        pause_set["paused_at"] = now_utc().isoformat()
    if status != "paused" and tournament.get("paused_at"):
        pause_unset["paused_at"] = ""
    if status == "paused" and ("paused_until" in body or previous != "paused"):
        try:
            until = pause_until_value(body.get("paused_until"), now_utc())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        if until:
            pause_set["paused_until"] = until
        elif tournament.get("paused_until"):
            pause_unset["paused_until"] = ""
    elif status != "paused" and tournament.get("paused_until"):
        pause_unset["paused_until"] = ""
    return pause_set, pause_unset


async def _save_pause(db, me: dict, tid: str, pause_set: dict, pause_unset: dict) -> None:
    change: dict = {"$set": {"updated_at": now_utc().isoformat(), **pause_set}}
    if pause_unset:
        change["$unset"] = pause_unset
    await db.tournaments.update_one({"id": tid}, change)
    await _audit_tournament_action(db, "tournament.pause_until", me.get("id"), tid, {"paused_until": pause_set.get("paused_until")})


class PauseUntilUpdate(BaseModel):
    """„Pause bis“ ändern, solange pausiert ist - ``null`` heißt „Kurze Pause“ ohne Uhrzeit."""
    model_config = ConfigDict(extra="forbid")

    paused_until: str | None = Field(default=None, max_length=64)


@router.put("/{tid}/pause")
async def set_pause_until(tid: str, body: PauseUntilUpdate, me: dict = Depends(get_current_user),
                          _mutation_tid: str = Depends(_serialized_tournament_write)):
    """„Pause bis“ (#1123) für die Turnierleitung: nur während der Pause. Der TV zeigt „Weiter um 14:30“ mit Countdown;
    die App kann denselben Wert lesen."""
    db = get_db()
    tid = await _resolve_tid(tid)
    await _ensure_tournament_unlocked(db, tid)
    await require_tournament_staff_permission(me, tid, STRUCTURE_STAFF_ROLES, "tournament", capability="manage")
    tournament = await db.tournaments.find_one({"id": tid}, {"_id": 0, "status": 1, "paused_until": 1, "paused_at": 1})
    if not tournament:
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    if tournament.get("status") != "paused":
        raise HTTPException(status_code=409, detail="„Pause bis“ geht nur, solange das Turnier pausiert ist.")
    pause_set, pause_unset = _pause_change(tournament, "paused", "paused", {"paused_until": body.paused_until})
    if pause_set or pause_unset:
        await _save_pause(db, me, tid, pause_set, pause_unset)
        # „Pause bis“ geändert (#1209): eine Meldung je Uhrzeit.
        from services import tournament_progress
        await tournament_progress.status_changed(db, tid, "paused", "paused")
    return {"paused_until": pause_set.get("paused_until")}


class RoundSponsor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage_id: str | None = Field(default=None, max_length=120)
    section: str | None = Field(default=None, max_length=24)
    round: int = Field(ge=1, le=99)
    sponsor_id: str = Field(min_length=1, max_length=120)


class RoundSponsorsUpdate(BaseModel):
    """Der Sponsor je Runde (#1125) - die ganze Liste; eine leere Liste nimmt alle wieder weg."""
    model_config = ConfigDict(extra="forbid")

    items: list[RoundSponsor] = Field(default_factory=list, max_length=ROUND_SPONSOR_MAX)


@router.put("/{tid}/round-sponsors")
async def set_round_sponsors(tid: str, body: RoundSponsorsUpdate, me: dict = Depends(get_current_user),
                             _mutation_tid: str = Depends(_serialized_tournament_write)):
    """„Runde 2 präsentiert von …“ (#1125): die Turnierleitung wählt je Runde einen Sponsor - nur aktive Sponsoren mit
    dem Haken „TV / Anzeige“. Solange die Runde läuft, zeigt der TV oben den Sponsor; die App kann es genauso."""
    db = get_db()
    tid = await _resolve_tid(tid)
    await _ensure_tournament_unlocked(db, tid)
    await require_tournament_staff_permission(me, tid, STRUCTURE_STAFF_ROLES, "tournament", capability="manage")
    if not await db.tournaments.find_one({"id": tid}, {"_id": 0, "id": 1}):
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    from routes.news_routes import list_sponsors  # dieselbe Liste, die die TV-Seiten bekommen

    tv_sponsor_ids = {row.get("id") for row in await list_sponsors(placement="tv") if row.get("id")}
    try:
        rows = round_sponsor_rows([item.model_dump() for item in body.items], tv_sponsor_ids)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    await db.tournaments.update_one({"id": tid}, {"$set": {"round_sponsors": rows, "updated_at": now_utc().isoformat()}})
    await _audit_tournament_action(db, "tournament.round_sponsors", me.get("id"), tid, {"rounds": len(rows)})
    return {"round_sponsors": rows}


# Die Schritte der Vergabe (#2452) - so heißen sie in ``failed``, wenn einer scheitert.
SETTLE_STEP_LABELS = {
    "placements": "Platzierungen",
    "season_points": "Jahreswertung",
    "awards": "Auszeichnungen",
    "achievements": "Erfolge der Platzierten",
    "prizes": "Gewinne",
}


async def _settle_published_results(db, t: dict, tid: str, me: dict) -> tuple[str | None, list[str]]:
    """Was „Ergebnisse veröffentlicht“ vergibt: Jahreswertung, Auszeichnungen (Platz je Anmeldung), XP und Erfolge der
    Platzierten, Gewinne. Jeder Schritt ist idempotent und für sich abgesichert - scheitert einer, laufen die anderen
    trotzdem (#2452). Die Auszeichnungen stehen vor der Auswertung der Erfolge, damit die Platz-Erfolge den neuen Rang
    lesen und nicht einen alten. Rückgabe: (Hinweis zur Jahreswertung oder ``None``, gescheiterte Schritte)."""
    from services.season_service import season_weight_of, sync_tournament_points
    from badges import on_tournament_completed
    from services.awards import record_tournament_awards
    from services.prize_service import auto_create_for_tournament

    season_points_note = None
    failed: list[str] = []
    # Build placements once through the canonical Legacy/Stage projection. Scheitert das, gibt es keine Platzierungen
    # für Jahreswertung und Erfolge - Auszeichnungen und Gewinne rechnen selbst und laufen trotzdem.
    regs: list[dict] = []
    placements: list[dict] = []
    try:
        regs = await db.tournament_registrations.find(
            {"tournament_id": tid, "status": {"$in": ["approved", "checked_in"]}},
            {"_id": 0},
        ).to_list(REGISTRATION_LIMIT)
        read_model = await load_competition_read_model(db, tid)
        snapshot = read_model.structure_snapshot()
        observe_structure_read(snapshot, surface="season_points")
        placements = placement_rows_for_structure(snapshot, regs, tournament=t)
    except Exception:
        failed.append("placements")
        logger.warning("Platzierungen beim Veröffentlichen nicht berechnet tournament=%s", log_safe(tid), exc_info=True)
    placed_reg_ids = {placement["registration_id"] for placement in placements if placement.get("registration_id")}
    if "placements" in failed:
        # Ohne Platzierungen würde die Jahreswertung allen nur Teilnahme-Punkte geben - dann lieber unverändert lassen.
        failed.append("season_points")
    else:
        season_points_note = await _settle_season_points(db, t, tid, me, regs, placements, placed_reg_ids,
                                                         season_weight_of, sync_tournament_points, failed)
    # Auszeichnungen (#230): je Anmeldung Platz und Bilanz festhalten - bei erneutem Veröffentlichen neu.
    try:
        await record_tournament_awards(db, tid)
    except Exception:
        failed.append("awards")
        logging.getLogger("tls.awards").warning("Auszeichnungen nicht festgehalten tournament=%s", log_safe(tid), exc_info=True)
    if placements:
        try:
            await on_tournament_completed(tid, placements)
        except Exception:
            failed.append("achievements")
            logger.warning("Erfolge der Platzierten nicht ausgewertet tournament=%s", log_safe(tid), exc_info=True)
    elif "placements" in failed:
        failed.append("achievements")
    # Phase 9: Auto-create prize pickups
    try:
        await auto_create_for_tournament(tid)
    except Exception:
        failed.append("prizes")
        logging.getLogger("tls.prizes").warning("Gewinne nicht angelegt tournament=%s", log_safe(tid), exc_info=True)
    return season_points_note, failed


async def _report_settle_failure(db, t: dict, tid: str, me: dict, failed: list[str]) -> None:
    """Ein Abschluss-Schritt beim Veröffentlichen gescheitert (#2460): ins Protokoll und als Alarm in den Betrieb - damit
    es auffällt, auch wenn die Leitung das Fenster mit der Warnung schon geschlossen hat. Hält nie etwas auf."""
    labels = [SETTLE_STEP_LABELS[step] for step in failed]
    await _audit_tournament_action(db, "tournament.results.settle_failed", me.get("id"), tid, {"failed": failed})
    # Der Alarm läuft neben der Antwort (Discord, Mail) - die Leitung wartet nicht darauf. Die Sperrfrist je Turnier hält
    # mehrfaches Veröffentlichen bei einem Alarm.
    try:
        from services.ops_alerts import schedule_notify
        schedule_notify(
            db, "tournament_settle_failed", "Turnierabschluss unvollständig",
            f"Beim Veröffentlichen von „{t.get('title') or tid}“ ist gescheitert: {', '.join(labels)}. "
            "In der Verwaltung beim Turnier unter Werkzeuge „Abschluss nachholen“ tippen.",
            [{"name": "Turnier", "value": str(t.get("title") or tid)[:200]}],
            key=f"tournament_settle_failed:{tid}",
        )
    except Exception:  # noqa: BLE001 - ein Alarm hält keinen Statuswechsel auf
        logger.warning("Alarm zum Turnierabschluss nicht gemeldet tournament=%s", log_safe(tid), exc_info=True)


async def _settle_season_points(db, t: dict, tid: str, me: dict, regs: list[dict], placements: list[dict],
                                placed_reg_ids: set, season_weight_of, sync_tournament_points, failed: list[str]) -> str | None:
    """Die Jahreswertung des Turniers angleichen - scheitert sie, steht ``season_points`` in ``failed``."""
    season_points_note = None
    try:
        weight = season_weight_of(t)
        # Liga-Staffeln (docs/LIGA.md, Abschnitt 7) zählen nicht für die Jahreswertung - ausdrücklich, nicht über
        # season_weight=0. Gewicht 0 = "keine Jahreswertung" (#2095): ebenfalls keine Einträge.
        league_staffel = is_league_staffel(t) or weight <= 0
        wanted: list[tuple] = []
        if not league_staffel:
            wanted = [(p.get("user_id"), p.get("team_id"), p["rank"]) for p in placements
                      if p.get("user_id") or p.get("team_id")]
            # Teilnahme-Punkte für alle ohne Platzierung
            wanted += [(r.get("user_id"), r.get("team_id"), None) for r in regs
                       if r.get("id") not in placed_reg_ids and (r.get("user_id") or r.get("team_id"))]
        # Erneutes Veröffentlichen nach einer Korrektur (#2123, TA22): angleichen statt nur neu anlegen - auch nach
        # einem Wechsel von Mini/Normal/Major bleibt je Person ein Eintrag.
        synced = await sync_tournament_points(tournament_id=tid, source_name=t.get("title"), weight=weight,
                                              wanted=wanted, num_participants=len(regs))
        if synced.get("skipped"):
            # Abgeschlossene Wertungen bleiben, wie sie sind (#2123) - die Leitung erfährt es beim Veröffentlichen.
            season_points_note = SEASON_POINTS_SKIPPED
            await _audit_tournament_action(db, "tournament.season_points.resync_skipped", me.get("id"), tid,
                                           {"closed_seasons": synced.get("closed_seasons", []),
                                            "season_id": synced.get("season_id")})
        elif synced.get("republished") and (synced["updated"] or synced["added"] or synced["removed"]):
            await _audit_tournament_action(db, "tournament.season_points.resync", me.get("id"), tid,
                                           {key: synced[key] for key in ("updated", "added", "removed", "season_id")})
    except Exception:  # die Jahreswertung hält Auszeichnungen und Erfolge nicht auf
        failed.append("season_points")
        logger.warning("Jahreswertung beim Veröffentlichen nicht angeglichen tournament=%s", log_safe(tid), exc_info=True)
    return season_points_note


async def _request_finish_evaluation(db, tid: str, status: str) -> None:
    """Turnierabschluss: alle Angemeldeten neu auswerten (#301) - nicht erst beim Profilbesuch. Im stillen Modus (#2340)
    laut nur, was zum Turnier und zur Jahreswertung gehört; schon vergebene Erfolge kommen nie ein zweites Mal."""
    try:
        from services.achievement_queue import request_evaluation
        from services.achievement_reason import occasion
        from services.match_notifications import _participant_user_ids
        regs = await db.tournament_registrations.find({"tournament_id": tid}, {"_id": 0, "user_id": 1, "team_id": 1}).to_list(REGISTRATION_LIMIT)
        # Wofür (#2740): das Turnier als Anlass - ohne Platz; der kommt nur über on_tournament_completed je Person. Beim
        # Nachholen nicht: was dann kommt, ist ein Nachtrag und kein Ereignis dieses Turniers.
        found = None if status == "recheck" else occasion("tournament", ref={"type": "tournament", "id": tid})
        await request_evaluation(await _participant_user_ids(db, regs), f"tournament_{status}", announce={"tournament", "season"},
                                 occasion=found)
    except Exception:
        logger.warning("[achievements] Auswertung nach Turnierabschluss %s fehlgeschlagen", log_safe(tid), exc_info=True)


# Abschluss nachholen (#2452): bei einem veröffentlichten Turnier Auszeichnungen, Erfolge, Punkte und Gewinne noch einmal
# prüfen - etwa nach einem Fehler beim Veröffentlichen. Ohne Statuswechsel. Wer jetzt etwas Neues bekommt, erhält die
# übliche Meldung zu Erfolg bzw. Gewinn; kein „Turnier beendet“, nichts im Discord-Kanal des Turniers.
RECHECK_STATUSES = {"results_published", "archived"}


async def _recheck_published_results(db, t: dict, tid: str, me: dict) -> dict:
    if t.get("status") not in RECHECK_STATUSES:
        raise HTTPException(status_code=409, detail="Abschluss nachholen geht erst, wenn die Ergebnisse veröffentlicht sind.")
    if is_league_staffel(t):
        raise HTTPException(status_code=409, detail="Eine Liga-Staffel schließt die Liga-Leitung ab, nicht dieser Knopf.")
    note, failed = await _settle_published_results(db, t, tid, me)
    await _request_finish_evaluation(db, tid, "recheck")
    awards = await db.tournament_awards.count_documents({"tournament_id": tid})
    await _audit_tournament_action(db, "tournament.results.rechecked", me.get("id"), tid, {"awards": awards, "failed": failed})
    # Scheitert ein Schritt, sagt die Antwort welcher - die Seite zeigt dann eine Warnung statt „nachgeholt“.
    return {"ok": not failed, "rechecked": True, "awards": awards, "idempotent_replay": True,
            "failed": failed, "failed_labels": [SETTLE_STEP_LABELS[step] for step in failed],
            **({"season_points_note": note} if note else {})}


@router.post("/{tid}/status")
async def set_status(tid: str, body: dict, me: dict = Depends(get_current_user),
                     _mutation_tid: str = Depends(_serialized_tournament_write)):
    db = get_db()
    tid = await _resolve_tid(tid)
    # Abschluss nachholen (#2452) ändert keine Ergebnisse - es geht auch bei einem gesperrten Turnier.
    recheck = body.get("recheck") is True
    if not recheck:
        await _ensure_tournament_unlocked(db, tid)
    await require_tournament_staff_permission(me, tid, STRUCTURE_STAFF_ROLES, "tournament", capability="manage")
    status = body.get("status")
    force = body.get("force") is True
    # Grund der Absage (#2120, TA24): freiwillig, nur für die Nachricht an die Angemeldeten.
    cancel_reason = body.get("reason") if isinstance(body.get("reason"), str) else None
    allowed = {
        "draft", "scheduled", "registration_open", "registration_closed",
        "check_in", "live", "paused", "completed", "results_published",
        "archived", "cancelled",
    }
    if status not in allowed:
        raise HTTPException(status_code=400, detail="Ungültiger Status")
    if not await leads_tournament(me, tid, "manage") and status not in {"check_in", "live", "paused", "completed"}:
        raise HTTPException(status_code=403, detail="Turnierleitung darf nur operative Status setzen")
    t = await db.tournaments.find_one({"id": tid}, {"_id": 0}) or {}
    prev = t.get("status")
    if recheck:
        # Nur für den Stand, der schon gilt - ein Nachholen wechselt nie den Status.
        if status != prev:
            raise HTTPException(status_code=409, detail="Abschluss nachholen geht nur für den aktuellen Status.")
        return await _recheck_published_results(db, t, tid, me)
    # Liga-Staffel (#2109): keine Anmeldung, kein Check-in - ein Check-in ließe sie ohne eingecheckte Teams und Spiele.
    staffel_problem = staffel_status_problem(t, status) if status != prev else None
    if staffel_problem:
        raise HTTPException(status_code=400, detail=staffel_problem)
    # Season abgesagt (#2607): Ihre Staffeln bleiben abgesagt - auch über diesen Weg kommt nichts zurück.
    cancelled = await season_cancelled_problem(db, t) if status != prev else None
    if cancelled:
        raise HTTPException(status_code=409, detail=cancelled)
    # Einzeln abgesagt (#2766): zurück nur über „Absage zurücknehmen“ - mit Stand von vorher, Grund und Nachricht.
    restore_way = staffel_cancelled_problem(t, status) if status != prev else None
    if restore_way:
        raise HTTPException(status_code=409, detail=restore_way)
    if is_league_staffel(t) and status != prev:
        # Review #2766 (N1): Solange ein Zurücknehmen offen ist, erst fortsetzen, dann wieder absagen.
        from services.league_staffel_restore import cancel_problem

        open_restore = cancel_problem(t, status)
        if open_restore:
            raise HTTPException(status_code=409, detail=open_restore)
    pause_set, pause_unset = _pause_change(t, prev, status, body)
    auto_generated_bracket = None
    planning = None
    if prev != status and status == "live" and t.get("matchday_weeks_total"):
        # Liga-Staffel (docs/LIGA.md, Abschnitt 5): Runden ≤ aktive Wochen auch beim Erzeugen des Spielplans - mit den
        # tatsächlich zugeteilten Teams. Sonst bliebe die Vorschau stehen, und die Staffel liefe ohne festen Plan los.
        from services.custom_bracket import league_legs
        from services.league_rounds import rounds_problem

        teams = await db.tournament_registrations.count_documents(
            {"tournament_id": tid, "status": {"$in": list(BRACKET_STATUSES)}})
        problem = rounds_problem(teams, league_legs(t), int(t["matchday_weeks_total"]),
                                 list(t.get("matchday_blocked_weeks") or []))
        if problem:
            raise HTTPException(status_code=400, detail=problem)
    # Der Baum steht erst mit dem Ende des Check-ins (#1551): beim Öffnen bleibt die Vorschau.
    if prev != status and status == "live":
        try:
            fresh_t = {**t, "status": status}
            if prev == "check_in":
                auto_generated_bracket = await close_check_in(db, fresh_t, me.get("id"))
            else:
                auto_generated_bracket = await _finalize_bracket_for_checkin(db, fresh_t, me.get("id"))
        except HTTPException as exc:
            auto_generated_bracket = {"ok": False, "reason": "generator_error", "detail": exc.detail}

        matches, fresh_t = await _collect_plan_matches(db, tid)
        participant_count = await db.tournament_registrations.count_documents({
            "tournament_id": tid,
            "status": {"$in": ["approved", "checked_in"]},
        })
        planning = _planning_report(
            matches,
            fresh_t,
            participant_count=participant_count,
            require_fixed_bracket=True,
        )
        blocker = _live_start_blocker(planning, force)
        if blocker:
            raise HTTPException(status_code=409, detail=blocker)

    if prev != status and prev == "paused" and t.get("paused_at"):
        # Weiterspielen (#1167): die Pause zählt nicht als Spielzeit - auf jedes Spiel, das in der Pause lief.
        await settle_pause(db, t)
    if prev != status:
        changed_at = now_utc().isoformat()
        change: dict = {"$set": {"status": status, "updated_at": changed_at, **pause_set}}
        if status == "check_in":
            change["$set"].update(_check_in_begin(t, changed_at))
        if status == "check_in" and t.get("check_in_closed_at"):
            pause_unset = {**pause_unset, "check_in_closed_at": ""}
        if pause_unset:
            change["$unset"] = pause_unset
        if status != "live" and "running_past_end" in t:
            # Läuft länger (#2194): nicht mehr „live“ - das Merkmal fällt sofort weg, nicht erst im nächsten Lauf.
            change["$unset"] = {**change.get("$unset", {}), "running_past_end": ""}
        if status == "cancelled" and is_league_staffel(t):
            # Staffel absagen (#2766): Den Stand davor hält das Absagen fest - „Absage zurücknehmen“ bringt die Staffel dorthin zurück.
            from services import league_staffel_restore

            change["$set"]["staffel_cancel"] = await league_staffel_restore.snapshot(db, t, prev, cancel_reason, me.get("id"))
        await db.tournaments.update_one({"id": tid}, change)
        reset_scope_cache()  # Live-Meldungen (#1801): Turnier und Event neu nachschlagen
        await _audit_tournament_action(
            db,
            "tournament.status.change",
            me.get("id"),
            tid,
            {
                "previous_status": prev,
                "status": status,
                "forced": force,
                "planning_errors": (planning or {}).get("error_count", 0),
                "planning_warnings": (planning or {}).get("warning_count", 0),
                **({"paused_until": pause_set["paused_until"]} if "paused_until" in pause_set else {}),
            },
        )
    elif pause_set or pause_unset:
        await _save_pause(db, me, tid, pause_set, pause_unset)

    # Turnier-Meldungen (#1209): „Der Turnierbaum ist da“ beim ersten Start, Pause mit Uhrzeit - dieselbe Stelle wie Zeitplan
    # und Station (services/tournament_progress.status_changed).
    if prev != status or pause_set or pause_unset:
        from services import tournament_progress
        await tournament_progress.status_changed(db, tid, prev, status)

    if prev != status and status == "live":
        # Liga (#2201): der Start der ersten Staffel stellt die Season auf „Läuft“. Der Start gilt auch ohne das.
        try:
            await season_follows_first_staffel(db, t, prev, me.get("id"))
        except Exception:  # noqa: BLE001
            logger.warning("Season-Stand beim Start nicht nachgezogen tournament=%s", log_safe(tid), exc_info=True)

    # ---------- Season Points + Badges on results_published ----------
    season_points_note = None
    settle_failed: list[str] | None = None
    if prev != status and status == "results_published":
        season_points_note, settle_failed = await _settle_published_results(db, t, tid, me)
        if settle_failed:
            await _report_settle_failure(db, t, tid, me, settle_failed)

    # „Turnier beendet“ (#1133): einmal je Turnier und Person, beim ersten der beiden Abschluss-Status.
    if prev != status and status in ("completed", "results_published") and prev not in ("completed", "results_published"):
        try:
            from services.registration_notifications import notify_tournament_finished
            await notify_tournament_finished(db, {**t, "id": tid})
        except Exception as exc:  # noqa: BLE001 - eine Nachricht hält keinen Statuswechsel auf
            import logging
            logging.getLogger("tls.tournament").warning("„Turnier beendet“ für %s nicht verschickt type=%s", log_safe(tid), type(exc).__name__)

    # „Abgesagt“ (#2120, TA24): wer angemeldet ist oder auf der Warteliste steht, erfährt es - mit dem freiwilligen
    # Grund aus der Rückfrage. Einmal je Turnier und Person.
    notified = None
    if prev != status and status == "cancelled":
        try:
            from services.registration_notifications import notify_tournament_cancelled
            notified = await notify_tournament_cancelled(db, {**t, "id": tid}, cancel_reason)
        except Exception as exc:  # noqa: BLE001 - eine Nachricht hält keinen Statuswechsel auf
            import logging
            logging.getLogger("tls.tournament").warning("Absage für %s nicht verschickt type=%s", log_safe(tid), type(exc).__name__)

    # Turnierabschluss: alle Angemeldeten neu auswerten (#301) - nicht erst beim Profilbesuch.
    if prev != status and status in ("completed", "results_published"):
        await _request_finish_evaluation(db, tid, status)

    # Discord (#572): die Meldung in den Thread des Turniers, danach das Bracket (#571) - dieselbe Stelle wie
    # Formular, Zeitplan und Station; nur öffentlich, nie mit „Ohne Discord“.
    if prev != status:
        try:
            from services.discord_threads import status_changed
            await status_changed(db, {**t, "id": tid}, prev, status)
        except Exception as exc:  # noqa: BLE001 - Discord hält keinen Statuswechsel auf
            import logging
            logging.getLogger("tls.tournament").warning("Discord-Status für %s nicht gemeldet type=%s", log_safe(tid), type(exc).__name__)
    return {
        "ok": True,
        "auto_generated_bracket": auto_generated_bracket,
        "planning": planning,
        "idempotent_replay": prev == status,
        **({"notified": notified} if notified is not None else {}),
        **({"season_points_note": season_points_note} if season_points_note else {}),
        # Veröffentlichen (#2460): welche Abschluss-Schritte gescheitert sind - die Seite warnt und bietet „Abschluss
        # nachholen“ an. Der Statuswechsel gilt trotzdem.
        **({"failed": settle_failed, "failed_labels": [SETTLE_STEP_LABELS[step] for step in settle_failed]}
           if settle_failed is not None else {}),
    }
