"""Schweizer Runden und Gruppen erzeugen.
"""
from typing import Literal

from fastapi import HTTPException, Depends
from pydantic import BaseModel, Field
from database import get_db
from auth import get_optional_user
from services.custom_bracket import (
    BracketSchemaError,
    build_matches_v2_from_schema,
    groups_from_generated_matches,
)
from services.competition_standings import public_group
from services.competition_versions import persist_competition_versions
from services import group_knockout, phase_best_of, swiss_rounds
from services import tournament_guard
from services.station_runtime import free_stations_of_deleted_matches, held_calls, tell_withdrawn_calls
from models import BEST_OF_LIMIT, REGISTRATION_LIMIT, GROUP_LIMIT, now_utc, new_id
from routes.tournament_common import (
    require_lead_of,
    _audit_tournament_action,
    _default_group_count,
    _ensure_tournament_unlocked,
    _get_visible_tournament,
    _is_tournament_staff,
    _resolve_tid,
    _serialized_tournament_write,
)
from routes.tournament_router import router


async def _dedicated_stage(db, tournament: dict, stage_type: str, settings: dict,
                           name: str, actor_id: str | None) -> dict:
    """Find or create the one stage a Swiss or group tournament runs in."""
    tid = tournament["id"]
    stage = await db.tournament_stages.find_one(
        {"tournament_id": tid, "stage_type": stage_type}, {"_id": 0})
    if stage:
        merged = {**(stage.get("settings") or {}), **settings}
        if merged != (stage.get("settings") or {}):
            await db.tournament_stages.update_one(
                {"id": stage["id"]},
                {"$set": {"settings": merged, "updated_at": now_utc().isoformat()}},
            )
            stage["settings"] = merged
        return stage
    number = await db.tournament_stages.count_documents({"tournament_id": tid}) + 1
    stage = {
        "id": new_id(),
        "tournament_id": tid,
        "name": name,
        "number": number,
        "stage_type": stage_type,
        "match_type": "duel",
        "settings": {
            "min_players": 2,
            "match_size": 2,
            "qualifiers_per_match": 1,
            "score_type": "points",
            "calculation": "points",
            **settings,
        },
        "status": "pending",
        "created_at": now_utc().isoformat(),
        "updated_at": now_utc().isoformat(),
        "created_by": actor_id,
    }
    await db.tournament_stages.insert_one(dict(stage))
    return stage


async def _swiss_next_round_graph(db, tournament: dict, actor_id: str | None) -> dict:
    """„Schweizer Runde“ von Hand. Paarung, Abschlussregel und Schreiben liegen in ``services/swiss_rounds`` (#1559) -
    derselbe Weg, den die automatische nächste Runde nimmt."""
    stage = await _dedicated_stage(db, tournament, "swiss", {}, "Schweizer System", actor_id)
    try:
        created = await swiss_rounds.create_round(db, tournament, stage, actor_id=actor_id)
    except swiss_rounds.SwissRoundProblem as problem:
        raise HTTPException(status_code=problem.status, detail=problem.message)
    return {key: created[key] for key in ("ok", "engine", "stage_id", "round", "match_count")}


async def _swiss_tournament(db, tid: str) -> dict:
    """Ein Schweizer Turnier, das sich noch ändern lässt: nicht gesperrt (423), nicht vorbei oder abgesagt (409)."""
    t = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    if not t or t.get("format") != "swiss":
        raise HTTPException(status_code=400, detail="Schweizer Runden gibt es nur bei Turnieren im Schweizer System.")
    await _ensure_tournament_unlocked(db, tid)
    problem = tournament_guard.finished_problem(t) or (SWISS_CANCELLED if t.get("status") == "cancelled" else None)
    if problem:
        raise HTTPException(status_code=409, detail=problem)
    return t


SWISS_CANCELLED = "Das Turnier ist abgesagt – es gibt keine neue Runde."


@router.post("/{tid}/swiss/next-round")
async def swiss_next_round(tid: str, me: dict = Depends(require_lead_of("season")),
                           _mutation_tid: str = Depends(_serialized_tournament_write)):
    db = get_db()
    tid = await _resolve_tid(tid)
    t = await _swiss_tournament(db, tid)
    return await _swiss_next_round_graph(db, t, me.get("id"))


@router.post("/{tid}/swiss/undo-round")
async def swiss_undo_round(tid: str, me: dict = Depends(require_lead_of("season")),
                           _mutation_tid: str = Depends(_serialized_tournament_write)):
    """„Letzte Runde zurücknehmen“ (#2120, TA11): eine falsch erzeugte Runde verschwindet wieder - solange keines ihrer
    Spiele aufgerufen, gestartet, gemeldet oder gewertet ist (ein Freilos zählt nicht) und keines an einer Station
    hängt. Danach erzeugt „Schweizer Runde“ sie neu."""
    db = get_db()
    tid = await _resolve_tid(tid)
    t = await _swiss_tournament(db, tid)
    stage = await db.tournament_stages.find_one({"tournament_id": tid, "stage_type": "swiss"}, {"_id": 0})
    matches = await db.matches_v2.find({"stage_id": stage["id"]}, {"_id": 0}).to_list(3000) if stage else []
    if not matches:
        raise HTTPException(status_code=409, detail="Es gibt noch keine Runde zum Zurücknehmen.")
    round_number = max(int(match.get("round") or 0) for match in matches)
    last_round = [match for match in matches if int(match.get("round") or 0) == round_number]
    match_ids = [match["id"] for match in last_round if match.get("id")]
    # Eine eingeplante Station (station_id) hält die Runde wie ein Aufruf - genau wie die Seite (Review #2120).
    if not await swiss_rounds.round_untouched(db, last_round):
        raise HTTPException(
            status_code=409,
            detail=f"In Runde {round_number} hat schon ein Spiel begonnen oder steht an einer Station – die Runde "
                   "bleibt. Einzelne Ergebnisse korrigierst du im Reiter „Spiele“.",
        )
    await db.matches_v2.delete_many({"id": {"$in": match_ids}})
    if len(match_ids) == len(matches):
        await db.tournament_stages.update_one(
            {"id": stage["id"]}, {"$set": {"status": "pending", "updated_at": now_utc().isoformat()}})
    await persist_competition_versions(db, t, "graph")
    await _audit_tournament_action(
        db, "tournament.swiss.undo_round", me.get("id"), tid,
        {"engine": "graph", "stage_id": stage["id"], "round": round_number, "match_count": len(match_ids)},
    )
    return {"ok": True, "round": round_number, "match_count": len(match_ids)}


async def _groups_generate_graph(db, tournament: dict, group_count: int, actor_id: str | None,
                                 force: bool = False) -> dict:
    tid = tournament["id"]
    # Gruppen neu generieren löscht alle Spiele der Gruppenphase (#2120, TA10): echte Spiele nur mit Bestätigung, die
    # ihre Zahl nennt - vorher gingen Ergebnisse ohne Warnung verloren.
    current = await db.tournament_stages.find_one(
        {"tournament_id": tid, "stage_type": "round_robin_groups"}, {"_id": 0, "id": 1})
    if current and not force:
        impact = tournament_guard.match_impact(
            await tournament_guard.tournament_matches(db, {"stage_id": current["id"]}))
        if impact["match_count"]:
            raise HTTPException(status_code=409, detail=tournament_guard.confirm_detail(
                "confirm_destruction",
                f"Neue Gruppen löschen alle Spiele der Gruppenphase ({tournament_guard.impact_text(impact)}) samt "
                "Ergebnissen.",
                impact,
            ))
    stage = await _dedicated_stage(
        db, tournament, "round_robin_groups", {"group_count": group_count}, "Gruppenphase", actor_id)
    regs = await db.tournament_registrations.find(
        {"tournament_id": tid, "status": {"$in": ["approved", "checked_in"]}},
        {"_id": 0},
    ).to_list(REGISTRATION_LIMIT)
    if len(regs) < 2:
        raise HTTPException(status_code=400, detail="Mindestens 2 Teilnehmer benötigt")
    try:
        matches = build_matches_v2_from_schema(tournament, stage, regs, preview=False)
    except BracketSchemaError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not matches:
        raise HTTPException(status_code=400, detail="Die Gruppenphase erzeugt keine Spiele.")

    groups = groups_from_generated_matches(matches)
    # Ohne Gruppe nichts löschen (#2845): vorher endete das leere Speichern in einem Serverfehler - nach dem Löschen
    # der alten Gruppen und Spiele.
    if not groups:
        raise HTTPException(status_code=400, detail="Die Auslosung ergibt keine Gruppe. Prüfe Anzahl der Gruppen und "
                                                    "Teilnehmer.")
    group_id_by_section = {group["section"]: group["id"] for group in groups}
    for match in matches:
        group_id = group_id_by_section.get(match.get("section") or "")
        if group_id:
            match["group_id"] = group_id
    # Best of der Gruppenphase (#1778): steht an jedem neuen Spiel.
    phase_best_of.stamp_new(matches, stage.get("settings"))

    old_match_ids = await db.matches_v2.distinct("id", {"stage_id": stage["id"]})
    withdrawn = await held_calls(db, old_match_ids)
    if old_match_ids:
        await db.match_reports_v2.delete_many({"match_id": {"$in": old_match_ids}})
    await db.matches_v2.delete_many({"stage_id": stage["id"]})
    await free_stations_of_deleted_matches(db, old_match_ids)
    await tell_withdrawn_calls(db, withdrawn)
    await db.tournament_groups.delete_many({"tournament_id": tid})
    await db.tournament_groups.insert_many([
        {**group, "tournament_id": tid, "created_at": now_utc().isoformat()}
        for group in groups
    ])
    await db.matches_v2.insert_many(matches)
    await db.tournament_stages.update_one(
        {"id": stage["id"]},
        {"$set": {"status": "ready", "updated_at": now_utc().isoformat()}},
    )
    await persist_competition_versions(db, tournament, "graph")
    # Neue Gruppen (#1778): Plätze im Baum, die aus den alten Gruppen kamen und noch nicht gespielt sind, warten wieder.
    await group_knockout.fill_from_groups(db, tournament, actor_id=actor_id)
    # Der Status bleibt (#2120, TA10): vorher setzte „Gruppen generieren“ jedes Turnier hart auf „Live“, sogar ein
    # beendetes. Gestartet wird über „Turnier starten“.
    await _audit_tournament_action(
        db, "tournament.groups.generate", actor_id, tid,
        {"engine": "graph", "stage_id": stage["id"], "group_count": len(groups),
         "match_count": len(matches), "force": force},
    )
    return {
        "ok": True,
        "engine": "graph",
        "stage_id": stage["id"],
        "group_count": len(groups),
        "match_count": len(matches),
    }


def _requested_group_count(body: dict | None, tournament: dict) -> int:
    """Gewünschte Anzahl der Gruppen; ohne Angabe die Vorgabe aus der Feldgröße.

    Eine ungültige Zahl ist eine klare 400 (#2845) - vorher ein Serverfehler (Text, ``null``) oder still zwei Gruppen
    (``0``)."""
    raw = (body or {}).get("group_count", _default_group_count(tournament))
    if isinstance(raw, bool) or not isinstance(raw, (int, str)) or not str(raw).strip().isdigit():
        raise HTTPException(status_code=400, detail="Anzahl der Gruppen muss eine ganze Zahl ab 1 sein.")
    count = int(str(raw).strip())
    if not 1 <= count <= GROUP_LIMIT:
        raise HTTPException(status_code=400, detail=f"Anzahl der Gruppen muss zwischen 1 und {GROUP_LIMIT} liegen.")
    return count


@router.post("/{tid}/groups/generate")
async def groups_generate(tid: str, body: dict | None = None, force: bool = False,
                          me: dict = Depends(require_lead_of("season")),
                          _mutation_tid: str = Depends(_serialized_tournament_write)):
    db = get_db()
    tid = await _resolve_tid(tid)
    t = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    if not t or t.get("format") != "groups":
        raise HTTPException(status_code=400, detail="Gruppen gibt es nur beim Format „Gruppenphase“.")
    # Sperre und Ende (#2120, TA10): ein gesperrtes oder beendetes Turnier bekommt keine neuen Gruppen.
    await _ensure_tournament_unlocked(db, tid)
    finished = tournament_guard.finished_problem(t)
    if finished:
        raise HTTPException(status_code=409, detail=finished)
    group_count = _requested_group_count(body, t)
    return await _groups_generate_graph(db, t, group_count, me.get("id"), force=force)


@router.get("/{tid}/groups")
async def list_groups(tid: str, user=Depends(get_optional_user)):
    db = get_db()
    tid = await _resolve_tid(tid)
    await _get_visible_tournament(tid, user)
    groups = await db.tournament_groups.find({"tournament_id": tid}, {"_id": 0}).to_list(GROUP_LIMIT)
    if await _is_tournament_staff(tid, user):
        return groups
    # Entscheidung bei Gleichstand und Widerspruch im Baum (#1778): Begründung und wer entschied, nur für die Leitung.
    return [public_group(group) for group in groups]


# ---------------------------------------------------------------- Gruppenphase → K.-o.-Phase (#1778)

class RoundBestOfPayload(BaseModel):
    round: int = Field(ge=1, le=16)
    best_of: int | None = Field(default=None, ge=1, le=BEST_OF_LIMIT)


class PhaseBestOfPayload(BaseModel):
    """Best of je Phase und Runde (#1778, Teil 2). Leer heißt: wie die Phase bzw. wie am Turnier."""
    group_best_of: int | None = Field(default=None, ge=1, le=BEST_OF_LIMIT)
    knockout_best_of: int | None = Field(default=None, ge=1, le=BEST_OF_LIMIT)
    best_of_rounds: list[RoundBestOfPayload] = Field(default_factory=list, max_length=16)
    bronze_best_of: int | None = Field(default=None, ge=1, le=BEST_OF_LIMIT)


class GroupKnockoutPayload(BaseModel):
    # Wie viele je Gruppe in den Baum einziehen.
    per_group: int = Field(default=2, ge=1, le=8)
    # Spiel um Platz 3 - leer: wie am Turnier eingestellt.
    bronze_match: bool | None = None
    # Best of je Phase und Runde - leer: bisherige Einstellung bleibt.
    best_of: PhaseBestOfPayload | None = None
    # Setzmuster (Teil 3): Kreuzsetzung oder Auslosung, sobald alle Gruppen fertig sind.
    seeding: Literal["cross", "draw"] = "cross"


def _knockout_best_of(body: PhaseBestOfPayload) -> dict:
    return {"best_of": body.knockout_best_of, "bronze_best_of": body.bronze_best_of,
            "best_of_rounds": [row.model_dump() for row in body.best_of_rounds]}


class GroupTieDecisionPayload(BaseModel):
    # Die Reihenfolge der Punktgleichen, Beste zuerst.
    order: list[str] = Field(min_length=2, max_length=64)
    reason: str = Field(min_length=1, max_length=group_knockout.REASON_MAX)


async def _groups_tournament(db, tid: str) -> dict:
    t = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    if not t or t.get("format") != "groups":
        raise HTTPException(status_code=400, detail="Die K.-o.-Phase nach Gruppen gibt es nur beim Format „Gruppenphase“.")
    await _ensure_tournament_unlocked(db, tid)
    finished = tournament_guard.finished_problem(t)
    if finished:
        raise HTTPException(status_code=409, detail=finished)
    return t


@router.post("/{tid}/groups/knockout")
async def groups_knockout(tid: str, body: GroupKnockoutPayload | None = None, force: bool = False,
                          me: dict = Depends(require_lead_of("season")),
                          _mutation_tid: str = Depends(_serialized_tournament_write)):
    """Legt die K.-o.-Phase nach den Gruppen an (oder neu): Kreuzsetzung aus den Gruppenplätzen, fertige Gruppen ziehen
    sofort ein, die übrigen nach ihrem letzten Spiel."""
    db = get_db()
    tid = await _resolve_tid(tid)
    t = await _groups_tournament(db, tid)
    body = body or GroupKnockoutPayload()
    group_stage = await db.tournament_stages.find_one(
        {"tournament_id": tid, "stage_type": group_knockout.GROUP_STAGE_TYPE}, {"_id": 0})
    groups = await db.tournament_groups.find({"tournament_id": tid}, {"_id": 0}).to_list(GROUP_LIMIT)
    if not group_stage or not groups:
        raise HTTPException(status_code=409, detail="Erst die Gruppen auslosen – der Baum entsteht aus ihren Plätzen.")
    group_keys = sorted({str(group.get("group_key")) for group in groups if group.get("group_key")})
    largest = max(len(group.get("participant_ids") or []) for group in groups)
    if body.per_group > largest:
        raise HTTPException(status_code=400, detail=f"Die größte Gruppe hat {largest} Teilnehmer – so viele können "
                                                    "höchstens je Gruppe einziehen.")
    if len(group_keys) * body.per_group < 2:
        raise HTTPException(status_code=400, detail="Für einen Baum braucht es mindestens zwei, die einziehen.")
    bronze = bool(t.get("bronze_match")) if body.bronze_match is None else body.bronze_match
    schema = group_knockout.knockout_schema(group_keys, body.per_group, bronze)
    total_rounds = len(group_knockout.cross_first_round(group_keys, body.per_group)).bit_length() - 1
    knockout_best_of = None
    if body.best_of:
        knockout_best_of, problem = phase_best_of.clean_settings(_knockout_best_of(body.best_of), total_rounds)
        if problem:
            raise HTTPException(status_code=400, detail=problem)

    stage = await db.tournament_stages.find_one(
        {"tournament_id": tid, "settings.source": "groups"}, {"_id": 0})
    if stage:
        impact = tournament_guard.match_impact(
            await tournament_guard.tournament_matches(db, {"stage_id": stage["id"]}))
        if impact["match_count"] and not force:
            raise HTTPException(status_code=409, detail=tournament_guard.confirm_detail(
                "confirm_destruction",
                f"Ein neuer Baum löscht alle Spiele der K.-o.-Phase ({tournament_guard.impact_text(impact)}) samt "
                "Ergebnissen.",
                impact,
            ))
        settings = {**(stage.get("settings") or {}), "schema": schema, "per_group": body.per_group,
                    "bronze_match": bronze, "seeding": body.seeding, **(knockout_best_of or {})}
        await db.tournament_stages.update_one(
            {"id": stage["id"]}, {"$set": {"settings": settings, "updated_at": now_utc().isoformat()}})
        stage["settings"] = settings
    else:
        last = await db.tournament_stages.find({"tournament_id": tid}, {"_id": 0, "number": 1}).sort("number", -1).to_list(1)
        stage = {
            "id": new_id(),
            "tournament_id": tid,
            "name": group_knockout.KNOCKOUT_STAGE_NAME,
            "number": int((last[0].get("number") if last else 0) or 0) + 1,
            "stage_type": "single_elimination",
            "match_type": "duel",
            "settings": {"min_players": 2, "match_size": 2, "qualifiers_per_match": 1, "score_type": "points",
                         "calculation": "points", "source": "groups", "schema": schema,
                         "per_group": body.per_group, "bronze_match": bronze, "seeding": body.seeding,
                         **(knockout_best_of or {})},
            "status": "pending",
            "created_at": now_utc().isoformat(),
            "updated_at": now_utc().isoformat(),
            "created_by": me.get("id"),
        }
        await db.tournament_stages.insert_one(dict(stage))
    try:
        matches = build_matches_v2_from_schema(t, stage, [], preview=False)
    except BracketSchemaError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    phase_best_of.stamp_new(matches, stage.get("settings"))
    if body.seeding == "draw":
        group_knockout.mark_for_draw(matches)

    old_match_ids = await db.matches_v2.distinct("id", {"stage_id": stage["id"]})
    withdrawn = await held_calls(db, old_match_ids)
    if old_match_ids:
        await db.match_reports_v2.delete_many({"match_id": {"$in": old_match_ids}})
    await db.matches_v2.delete_many({"stage_id": stage["id"]})
    await free_stations_of_deleted_matches(db, old_match_ids)
    await tell_withdrawn_calls(db, withdrawn)
    await db.matches_v2.insert_many(matches)
    await db.tournament_stages.update_one(
        {"id": stage["id"]}, {"$set": {"status": "ready", "updated_at": now_utc().isoformat()}})
    if body.best_of and body.best_of.group_best_of != (group_stage.get("settings") or {}).get("best_of"):
        await phase_best_of.apply(db, t, group_stage, {"best_of": body.best_of.group_best_of})
    await persist_competition_versions(db, t, "graph")
    await _audit_tournament_action(
        db, "tournament.groups.knockout", me.get("id"), tid,
        {"engine": "graph", "stage_id": stage["id"], "per_group": body.per_group, "bronze_match": bronze,
         "seeding": body.seeding,
         "group_count": len(group_keys), "match_count": len(matches), "force": force,
         **({"best_of": body.best_of.model_dump()} if body.best_of else {})},
    )
    outcome = await group_knockout.fill_from_groups(db, t, actor_id=me.get("id"))
    return {"ok": True, "stage_id": stage["id"], "match_count": len(matches), "filled_match_ids": outcome["changed"]}


@router.get("/{tid}/groups/advancement")
async def groups_advancement(tid: str, me: dict = Depends(require_lead_of("season"))):
    """Je Gruppe: fertig, wer auf welchem Platz einzieht, Freilose und offene Gleichstände."""
    db = get_db()
    tid = await _resolve_tid(tid)
    t = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    if not t or t.get("format") != "groups":
        raise HTTPException(status_code=400, detail="Das gibt es nur beim Format „Gruppenphase“.")
    state = await group_knockout._load(db, tid)
    if not state:
        return {"groups": [], "seeding": "cross", "drawn": False}
    return {**group_knockout.seeding_of(state), "groups": [
        {**row, "places": {str(place): rid for place, rid in row["places"].items()}}
        for row in group_knockout.advancement_overview(state, t)
    ]}


@router.post("/{tid}/groups/{group_id}/tie-decision")
async def groups_tie_decision(tid: str, group_id: str, body: GroupTieDecisionPayload,
                              me: dict = Depends(require_lead_of("season")),
                              _mutation_tid: str = Depends(_serialized_tournament_write)):
    """Gleichstand, den die Tabellenregeln nicht lösen: Die Leitung legt die Reihenfolge fest - mit Begründung im
    Protokoll. Danach ziehen die Plätze in den Baum ein."""
    db = get_db()
    tid = await _resolve_tid(tid)
    t = await _groups_tournament(db, tid)
    group = await db.tournament_groups.find_one({"tournament_id": tid, "id": group_id}, {"_id": 0})
    if not group:
        raise HTTPException(status_code=404, detail="Gruppe nicht gefunden")
    state = await group_knockout._load(db, tid)
    row = next((item for item in group_knockout.advancement_overview(state, t) if item["group_key"] == group.get("group_key")),
               {}) if state else {}
    problem = group_knockout.decision_problem(group, row, body.order, body.reason)
    if problem:
        raise HTTPException(status_code=409, detail=problem)
    decision = {
        "order": group_knockout.merged_decision(group, body.order),
        "reason": body.reason.strip(),
        "decided_by": me.get("id"),
        "decided_at": now_utc().isoformat(),
    }
    await db.tournament_groups.update_one({"id": group["id"]}, {"$set": {"placement_decision": decision}})
    await _audit_tournament_action(
        db, "tournament.groups.tie_decision", me.get("id"), tid,
        {"engine": "graph", "group_id": group["id"], "order": body.order, "reason": body.reason.strip()},
    )
    outcome = await group_knockout.fill_from_groups(db, t, actor_id=me.get("id"))
    return {"ok": True, "filled_match_ids": outcome["changed"]}


async def _phase_stages(db, tid: str) -> tuple[dict | None, dict | None]:
    group_stage = await db.tournament_stages.find_one(
        {"tournament_id": tid, "stage_type": group_knockout.GROUP_STAGE_TYPE}, {"_id": 0})
    knockout = await db.tournament_stages.find_one({"tournament_id": tid, "settings.source": "groups"}, {"_id": 0})
    return group_stage, knockout


async def _best_of_overview(db, t: dict, group_stage: dict | None, knockout: dict | None) -> dict:
    knockout_matches = await db.matches_v2.find(
        {"stage_id": knockout["id"]}, {"_id": 0, "round": 1, "section": 1}).to_list(5000) if knockout else []
    return {
        "tournament_best_of": int(t.get("best_of") or 1),
        "group_best_of": ((group_stage or {}).get("settings") or {}).get("best_of"),
        "knockout": {**phase_best_of.summary(knockout, knockout_matches, t),
                     "per_group": (knockout.get("settings") or {}).get("per_group")} if knockout else None,
    }


@router.get("/{tid}/groups/best-of")
async def groups_best_of(tid: str, me: dict = Depends(require_lead_of("season"))):
    """Best of je Phase und Runde (#1778, Teil 2): Einstellung und je Runde der Wert, der gilt."""
    db = get_db()
    tid = await _resolve_tid(tid)
    t = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    if not t or t.get("format") != "groups":
        raise HTTPException(status_code=400, detail="Das gibt es nur beim Format „Gruppenphase“.")
    group_stage, knockout = await _phase_stages(db, tid)
    return await _best_of_overview(db, t, group_stage, knockout)


@router.put("/{tid}/groups/best-of")
async def groups_best_of_update(tid: str, body: PhaseBestOfPayload, me: dict = Depends(require_lead_of("season")),
                                _mutation_tid: str = Depends(_serialized_tournament_write)):
    """Ändert das Best of der Gruppenphase und der K.-o.-Phase (je Runde, Spiel um Platz 3). Spiele, die schon
    begonnen haben, gewertet sind oder einzeln ein anderes Best of bekamen, behalten ihren Wert."""
    db = get_db()
    tid = await _resolve_tid(tid)
    t = await _groups_tournament(db, tid)
    group_stage, knockout = await _phase_stages(db, tid)
    if not group_stage:
        raise HTTPException(status_code=409, detail="Erst die Gruppen auslosen.")
    knockout_settings = None
    if knockout:
        matches = await db.matches_v2.find({"stage_id": knockout["id"]}, {"_id": 0, "round": 1, "section": 1}).to_list(5000)
        knockout_settings, problem = phase_best_of.clean_settings(_knockout_best_of(body), phase_best_of.round_count(matches))
        if problem:
            raise HTTPException(status_code=400, detail=problem)
    elif body.knockout_best_of or body.best_of_rounds or body.bronze_best_of:
        raise HTTPException(status_code=409, detail="Die K.-o.-Phase gibt es noch nicht – ihr Best of stellst du beim "
                                                    "Anlegen ein.")
    outcome = {"changed": 0, "kept": 0}
    for stage, settings in ((group_stage, {"best_of": body.group_best_of}), (knockout, knockout_settings)):
        if stage and settings is not None:
            part = await phase_best_of.apply(db, t, stage, settings)
            outcome = {key: outcome[key] + part[key] for key in outcome}
    await persist_competition_versions(db, t, "graph")
    await _audit_tournament_action(db, "tournament.groups.best_of", me.get("id"), tid,
                                   {"engine": "graph", **body.model_dump(), **outcome})
    return {"ok": True, **outcome, **await _best_of_overview(db, t, group_stage, knockout)}
