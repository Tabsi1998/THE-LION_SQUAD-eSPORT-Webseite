"""Match/Score/Dispute routes."""
import logging
import re
from datetime import datetime, timedelta

from pymongo import ReturnDocument
from fastapi import APIRouter, HTTPException, Depends, Request
from database import get_db
from services.chat_attachments import register_chat_access
from services.profile_avatars import hidden_names, hidden_person_name, listed_accounts, stand_in_id, visible_avatars
from services.xp_view import prestige_map
from services import league_permissions
from services.league_permissions import READ
from services import checkin_rules
from services.permissions import is_tournament_lead, tournament_lead_filter
from services import moderation_standing
from auth import get_current_user, get_optional_user
from services.visibility import hide_unseen_event_links
from services.tournament_permissions import (
    CHECKIN_STAFF_ROLES,
    READ_STAFF_ROLES,
    RESULT_STAFF_ROLES,
    has_match_result_permission,
    has_tournament_staff_permission,
    leads_tournament,
    require_tournament_staff_permission,
    tournament_lead_user_ids,
)
from models import (
    MatchChatCreate,
    MatchScheduleProposalCreate,
    MatchScheduleProposalDecision,
    MatchScheduleProposalGroupCreate,
    MatchScheduleProposalGroupDecision,
    MatchResultUndo,
    MatchV2ResultSubmit,
    MatchUpdate,
    MatchScoreReport,
    MatchDispute,
    MatchDisputeDecision,
    MatchLineupAmend,
    now_utc,
    new_id,
)
from services.competition_read import canonical_match_for_source, find_match_source
from services.match_overview import own_match_overviews
from services.match_duration import load_duration_game, with_effective_durations
from services.match_public_view import public_match_view, public_tournament_view
from services.match_planning import (
    STATION_GONE,
    restore_change,
    undo_revision,
    written_state,
    ensure_plan_keeps_result_state,
    ensure_station_open,
    ensure_station_slot_available,
    station_open_for_matches,
    ensure_tournament_accepts_results,
)
from services.match_v2_results import MatchV2ResultError, checked_results
from services.mutation_lock import MutationLockBusy, mutation_lock, tournament_write_resource
from services.rate_limit import enforce_rate_limit
from services import word_filter
from services.station_labels import attach_station_info
from match_rules import match_allows_draw
from services.match_audience import acting_registration, player_ids, player_user_ids, teams_by_id
# Solange ein Spiel einen dieser Zustände hat, darf ein Aufruf (#1122) stehen bleiben.
from services.match_calls import CALL_OPEN_STATUSES, call_view
from services import league_procedures
from services.match_disputes import CATEGORIES as DISPUTE_CATEGORIES, CLOSED_DETAIL as DISPUTE_CLOSED_DETAIL, dispute_window
from services.match_notifications import (
    proposal_sentence,
    notify_lead_plan_change,
    notify_schedule_event,
    notify_dispute_kept,
    notify_dispute_opened,
    notify_report_conflict,
    notify_result_reported,
    results_summary,
)
from services.tournament_rules import match_policy, players_can_report, schedule_proposals_enabled
from services.user_notifications import create_user_notification
from services.v2_result_submission import submit_v2_result
from services import league_games
from services import league_incidents
from services import league_result_rules
from services import league_schedule
from services import match_flow
from services.v2_match_flows import (
    REPORT_CLOSED_STATUSES,
    dispute_entry,
    is_duplicate_dispute,
    is_duplicate_report,
    public_report_results,
    report_consensus,
    report_entry,
    report_state,
    reports_conflict,
    results_for_forfeit,
    validate_forfeit_note,
)
from services.competition_usage import engine_for_match, record_write
from services.match_forfeit import apply_forfeit
from services.match_lead import entry_info
from services.result_hold import ensure_no_hold, hold_result, undo_result
from services.match_proofs import claim_proof, visible_proofs
from services.schedule_proposal_time import refuse_expired_proposal, refuse_past_proposal
from services.date_text import to_utc_iso, from_input, as_utc
# Die Leitung rufen (``@leitung`` usw.) - als Benutzernamen reserviert (#2700).
from services.usernames import STAFF_MENTION_HANDLES

router = APIRouter(prefix="/api/matches", tags=["matches"])
logger = logging.getLogger("tls.match")
# Turnierleitung über alle Turniere; Helfer nur über ihren Einsatz (has_tournament_staff_permission).
STAFF_ROLES = {"tournament_admin", "club_admin", "superadmin"}
MENTION_RE = re.compile(r"@([A-Za-z0-9_.-]{2,32})")
USER_PUBLIC_PROJECTION = {
    "_id": 0,
    "id": 1,
    "username": 1,
    "display_name": 1,
    "avatar_url": 1,
}
TOURNAMENT_MUTATION_LOCKED_DETAIL = "Turnier ist gesperrt und kann nur noch angesehen oder geloescht werden."


async def _ensure_match_tournament_unlocked(db, match: dict) -> None:
    tournament = await db.tournaments.find_one({"id": match.get("tournament_id")}, {"_id": 0, "locked_at": 1})
    if tournament and tournament.get("locked_at"):
        raise HTTPException(status_code=423, detail=TOURNAMENT_MUTATION_LOCKED_DETAIL)


async def _ensure_staffel_open(db, match: dict) -> None:
    """Abgeschlossene Liga-Staffel (F.1, #1645): Ergebnis, Stand und Wertung eines Spiels ändert niemand mehr - 409 mit dem Satz,
    dass erst wieder geöffnet wird. Dieselbe Sperre wie in den Schreibfunktionen (``league_final_read``)."""
    from services.league_final_read import ensure_not_closed

    await ensure_not_closed(db, match.get("tournament_id"))


async def _sees_internal(match: dict, user: dict | None) -> bool:
    """Notizen, Entscheidungs-Begründungen, Einsprüche und Meldungen im Detail sieht nur, wer das Turnier leitet."""
    if not user:
        return False
    return await has_tournament_staff_permission(user, match.get("tournament_id"), READ_STAFF_ROLES, capability=READ)


# Die Regeln stehen an einer Stelle (services/tournament_rules, #1132): ohne Angabe melden online und hybrid die
# Spieler selbst, vor Ort trägt die Turnierleitung ein - Admin-Anzeige und Planungs-Warnung rechnen gleich.
_match_policy = match_policy
_players_can_report = players_can_report
_schedule_proposals_enabled = schedule_proposals_enabled


async def _audit_match_action(db, action: str, match: dict, actor_id: str | None, data: dict | None = None) -> None:
    # Jede auditierte Match-Aenderung ist zugleich ein Schreibvorgang einer der
    # beiden Engines. Die Messung hängt deshalb hier und nicht an jedem
    # einzelnen Aufrufer.
    await record_write(
        engine_for_match(match),
        action,
        tournament_id=match.get("tournament_id"),
    )
    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": action,
        "target_id": match.get("tournament_id") or match.get("id"),
        "actor_id": actor_id,
        "data": {
            "match_id": match.get("id"),
            "stage_id": match.get("stage_id"),
            "match_key": match.get("match_key"),
            **(data or {}),
        },
        "created_at": now_utc().isoformat(),
    })


async def _find_match_any(match_id: str) -> tuple[dict, str]:
    source = await find_match_source(get_db(), match_id)
    if source:
        return source.match, source.collection
    raise HTTPException(status_code=404, detail="Match nicht gefunden")


async def _serialized_match_write(match_id: str):
    match, _collection = await _find_match_any(match_id)
    try:
        async with mutation_lock(get_db(), tournament_write_resource(match["tournament_id"])):
            yield
    except MutationLockBusy:
        raise HTTPException(status_code=409, detail="Eine Turnieraktion wird bereits verarbeitet. Bitte erneut versuchen.")


def _registration_ids_for_match(match: dict) -> list[str]:
    if match.get("slots"):
        return [
            slot.get("registration_id")
            for slot in match.get("slots") or []
            if slot.get("registration_id")
        ]
    return [
        reg_id
        for reg_id in [match.get("participant_a_id"), match.get("participant_b_id")]
        if reg_id
    ]


async def _registrations_for_match(match: dict) -> list[dict]:
    reg_ids = _registration_ids_for_match(match)
    if not reg_ids:
        return []
    # So viele, wie das Spiel Plätze hat (#2216): Free for All und Battle Royale legen alle Anmeldungen in ein Spiel.
    return await get_db().tournament_registrations.find(
        {"id": {"$in": reg_ids}},
        {"_id": 0},
    ).to_list(len(reg_ids))


async def _public_user_map(user_ids: list[str], viewer: dict | None) -> dict[str, dict]:
    if not user_ids:
        return {}
    db = get_db()
    # Nur was Matchseite und Matchchat zeigen - keine Kontorolle (#2110). Das Bild nach der gemeinsamen Regel (#2676): das
    # eigene immer, sonst nur bei gelistetem Profil.
    users = await db.users.find(
        {"id": {"$in": user_ids}},
        {"_id": 0, "id": 1, "username": 1, "display_name": 1},
    ).to_list(500)
    avatars = await visible_avatars(db, user_ids, viewer)
    return {u["id"]: {**u, "avatar_url": avatars.get(u["id"])} for u in users}


def _user_label(user: dict | None) -> str:
    return (user or {}).get("display_name") or (user or {}).get("username") or "Benutzer"


def _match_label(match: dict) -> str:
    return match.get("match_key") or match.get("round_name") or match.get("id") or "Match"


async def _match_participant_user_ids(db, match: dict) -> set[str]:
    # Matchchat und Spiel-Hinweise (#1136): alle Spieler - bei Teams jedes Mitglied samt Leitung.
    return await player_user_ids(db, await _registrations_for_match(match))


def _staff_assignment_matches_match(assignment: dict, match: dict) -> bool:
    scope = assignment.get("scope") or "tournament"
    scope_id = assignment.get("scope_id")
    if scope == "tournament" or not scope_id:
        return True
    if scope == "match":
        return scope_id == match.get("id")
    if scope == "stage":
        return scope_id == match.get("stage_id")
    if scope == "station":
        return scope_id == match.get("station_id")
    return False


async def _match_staff_user_ids(db, match: dict) -> set[str]:
    tournament_id = match.get("tournament_id")
    user_ids: set[str] = set()
    # Liga-Staffel (#2203): die Liga-Rechte statt der Turnierleitung, Helfer bleiben (sie lesen mit).
    league_staff = await tournament_lead_user_ids(db, tournament_id)
    global_staff = [{"id": user_id} for user_id in league_staff] if league_staff is not None else await db.users.find(
        {**tournament_lead_filter(), "is_active": True, "is_banned": {"$ne": True}},
        {"_id": 0, "id": 1},
    ).to_list(200)
    user_ids.update(row.get("id") for row in global_staff if row.get("id"))
    if tournament_id:
        assignments = await db.tournament_staff_assignments.find(
            {
                "tournament_id": tournament_id,
                "is_active": {"$ne": False},
                "role": {"$in": sorted(READ_STAFF_ROLES | RESULT_STAFF_ROLES)},
            },
            {"_id": 0, "user_id": 1, "scope": 1, "scope_id": 1},
        ).to_list(500)
        user_ids.update(
            row.get("user_id")
            for row in assignments
            if row.get("user_id") and _staff_assignment_matches_match(row, match)
        )
    return {user_id for user_id in user_ids if user_id}


async def _match_chat_user_ids(db, match: dict) -> set[str]:
    return (await _match_participant_user_ids(db, match)) | (await _match_staff_user_ids(db, match))


def _match_requires_staff_chat_notice(policy: dict) -> bool:
    return (
        policy.get("event_mode") == "local"
        or policy.get("result_entry_mode") == "staff_only"
        or policy.get("schedule_mode") == "fixed_by_staff"
    )


async def _mentioned_match_user_ids(db, match: dict, message: str) -> set[str]:
    handles = {handle.lower() for handle in MENTION_RE.findall(message or "")}
    user_handles = sorted(handles - STAFF_MENTION_HANDLES)
    if not user_handles:
        return set()
    candidates = await db.users.find(
        {
            "is_active": True,
            "is_banned": {"$ne": True},
            "$or": [{"username": {"$regex": f"^{re.escape(handle)}$", "$options": "i"}} for handle in user_handles],
        },
        {"_id": 0, "id": 1, "role": 1, "areas": 1},
    ).to_list(100)
    allowed_ids = await _match_chat_user_ids(db, match)
    staffel = await tournament_lead_user_ids(db, match.get("tournament_id"), ()) is not None
    return {
        candidate["id"]
        for candidate in candidates
        if candidate.get("id") in allowed_ids or (not staffel and is_tournament_lead(candidate))
    }


async def _notify_match_chat_message(
    db,
    match: dict,
    collection: str,
    sender: dict,
    message: dict,
) -> None:
    tournament = await db.tournaments.find_one({"id": match.get("tournament_id")}, {"_id": 0}) or {}
    stage = await db.tournament_stages.find_one(
        {"id": match.get("stage_id")}, {"_id": 0, "creation_key": 0}
    ) if match.get("stage_id") else None
    policy = _match_policy(match, tournament, stage)
    handles = {handle.lower() for handle in MENTION_RE.findall(message.get("message") or "")}
    staff_requested = bool(handles & STAFF_MENTION_HANDLES)
    participant_ids = await _match_participant_user_ids(db, match)
    staff_ids = await _match_staff_user_ids(db, match) if staff_requested or _match_requires_staff_chat_notice(policy) else set()
    mentioned_ids = await _mentioned_match_user_ids(db, match, message.get("message") or "")
    if staff_requested:
        mentioned_ids.update(staff_ids)

    sender_id = sender.get("id")
    match_title = _match_label(match)
    tournament_title = tournament.get("title") or "Turnier"
    url = f"/matches/{match.get('id')}"
    from services.chat_attachments import chat_message_preview
    body = f"{_user_label(sender)}: {chat_message_preview(message, 140)}"
    meta = {
        "match_id": match.get("id"),
        "tournament_id": match.get("tournament_id"),
        "stage_id": match.get("stage_id"),
        "message_id": message.get("id"),
    }

    for recipient_id in {uid for uid in mentioned_ids if uid and uid != sender_id}:
        await create_user_notification(
            recipient_id,
            title=f"Markierung im Matchchat: {match_title}",
            body=body,
            url=url,
            kind="match_chat_mention",
            meta=meta,
        )

    message_recipient_ids = (participant_ids | staff_ids) - mentioned_ids - {sender_id}
    for recipient_id in {uid for uid in message_recipient_ids if uid}:
        await create_user_notification(
            recipient_id,
            title=f"Neue Matchnachricht: {tournament_title}",
            body=body,
            url=url,
            kind="match_chat_message",
            meta=meta,
        )


async def _user_registration_for_match(match: dict, user: dict | None) -> dict | None:
    if not user:
        return None
    reg_ids = _registration_ids_for_match(match)
    if not reg_ids:
        return None
    db = get_db()
    return await db.tournament_registrations.find_one(
        {"id": {"$in": reg_ids}, "user_id": user["id"]},
        {"_id": 0},
    )


async def _acting_registration_for_match(match: dict, user: dict | None) -> dict | None:
    """Die Anmeldung, für die diese Person im Spiel handelt (#1136): die eigene, sonst die ihres Teams als Teamleitung
    oder Co-Leitung. Damit melden, bestätigen, widersprechen und planen dieselben Leute, die auch einchecken."""
    if not user:
        return None
    return await acting_registration(get_db(), await _registrations_for_match(match), user.get("id"))


async def _plans_as_lead(match: dict, user: dict | None) -> bool:
    """Plant die Person dieses Spiel als Leitung? In einer Staffel (#2203): „Spiele betreuen“ - aber nicht im eigenen Spiel, dort gilt
    der normale Weg als Captain oder Vertreter."""
    if not await has_match_result_permission(user, match, capability="matches"):
        return False
    return not await league_permissions.conflict_of_interest(get_db(), user, match)


async def _can_act_for_match(match: dict, user: dict | None) -> bool:
    # Staffel (#2203): die Seite handelt selbst, von der Leitung nur „Spiele betreuen“.
    return bool(await _plans_as_lead(match, user) or await _acting_registration_for_match(match, user))


async def _can_submit_result_for_match(match: dict, user: dict | None) -> bool:
    return await has_match_result_permission(user, match)


async def _can_forfeit_match(match: dict, user: dict | None) -> bool:
    return bool(user and await has_match_result_permission(user, match))


async def _can_read_match(match: dict, user: dict | None) -> bool:
    tournament_id = match.get("tournament_id")
    return (
        await has_tournament_staff_permission(user, tournament_id, READ_STAFF_ROLES, capability=READ)
        or await has_tournament_staff_permission(user, tournament_id, READ_STAFF_ROLES, "match", match.get("id"), capability=READ)
        or await has_tournament_staff_permission(user, tournament_id, READ_STAFF_ROLES, "stage", match.get("stage_id"), capability=READ)
        or bool(await _user_registration_for_match(match, user))
        or bool(await _acting_registration_for_match(match, user))
    )


async def _require_result_permission(user: dict, match: dict, *, capability="results") -> None:
    allowed = await has_match_result_permission(user, match, capability=capability)
    if not allowed:
        raise HTTPException(status_code=403, detail="Keine Turnierberechtigung für diese Aktion")


async def _require_undisputed_or_both(user: dict, match: dict) -> None:
    """Staffel (#2203): Bei offenem Streitfall schließt eine Korrektur den Protest - dafür braucht es auch „Proteste“."""
    if str(match.get("status") or "") == "disputed" or league_procedures.has_open(match):
        await _require_result_permission(user, match, capability="disputes")


def _require_procedure_result(user: dict, match: dict, reason: str | None, force: bool) -> None:
    """Liga (#1619, E.2): Ein Ergebnis zu einem Spiel mit offenem Verfahren entscheidet es mit - nur mit Begründung, und über einen
    Einspruch nie durch die Person der Ausgangsentscheidung."""
    refusal = league_procedures.result_refusal(match, user, reason, force=force)
    if refusal:
        raise HTTPException(status_code=refusal[0], detail=refusal[1])


async def _result_conflict(db, user: dict | None, match: dict) -> dict | None:
    """Für die Matchseite: befangen, obwohl die Person hier sonst entscheiden dürfte - sonst ``None``. Spieler ohne Liga-Recht
    bekommen keine Meldung: sie handeln als Seite."""
    if not user:
        return None
    for capability in ("results", "disputes", "matches"):
        if await has_match_result_permission(user, match, capability=capability):
            return await league_permissions.conflict_of_interest(db, user, match)
    return None


async def _assert_match_visible(match: dict, user: dict | None) -> None:
    if await _can_read_match(match, user):
        return
    # Dieselbe Regel wie für das Turnier (#1592): Teilnehmende sehen jedes Spiel ihres Turniers.
    from routes.tournament_common import tournament_hidden_reason

    db = get_db()
    t = await db.tournaments.find_one({"id": match.get("tournament_id")}, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    hidden = await tournament_hidden_reason(db, t, user)
    if hidden == 404:
        raise HTTPException(status_code=404, detail="Match nicht gefunden")
    if hidden:
        raise HTTPException(status_code=403, detail="Match ist nicht sichtbar")


async def _attachment_allowed(db, context: dict, user: dict | None) -> bool:
    """Anhänge im Match-Chat sieht, wer das Match sehen darf (services/chat_attachments.py)."""
    try:
        match, _collection = await _find_match_any(context.get("match_id"))
        await _assert_match_visible(match, user)
    except HTTPException:
        return False
    return True


register_chat_access("match", _attachment_allowed)


async def _rewrite_matchday_schedule(db, tournament_id: str | None) -> None:
    """Nach einer Entscheidung über einen Vorschlag gilt für die Partie vielleicht wieder Heimrecht oder
    Standardzeit - nachtragen, damit Erinnerungen und Anzeigen den geltenden Termin lesen (#235)."""
    if not tournament_id:
        return
    from services.matchday_schedule import persist_matchday_schedule

    tournament = await db.tournaments.find_one({"id": tournament_id}, {"_id": 0})
    if tournament:
        await persist_matchday_schedule(db, tournament)


def _moment(value) -> datetime | None:
    """Ein gespeicherter Zeitpunkt in UTC - ohne Zone gilt die Wiener Uhr (#1568, ``date_text.as_utc``)."""
    return as_utc(value)


def _is_future(value) -> bool:
    moment = _moment(value)
    return bool(moment and moment > now_utc())


def _schedule_deadline(match: dict, tournament: dict | None = None) -> str:
    """Die Antwortfrist eines neuen Vorschlags oder Gegenvorschlags. Die am Spiel gespeicherte gehört zum vorigen
    Vorschlag (#2201) - nur eine fest eingestellte Frist in ``settings`` gilt weiter, solange sie nicht abgelaufen ist."""
    fixed = (match.get("settings") or {}).get("schedule_deadline_at")
    if fixed and _is_future(fixed):
        return fixed
    hours = int((tournament or {}).get("match_schedule_response_hours") or (match.get("settings") or {}).get("schedule_response_hours") or 72)
    # Liga (P2, docs/LIGA.md): Zeit in einer Sperrzeit zählt nicht mit - ohne Sperrzeiten genau „jetzt + Stunden“.
    from services.matchday_schedule import response_deadline

    due = response_deadline(tournament, now_utc(), hours, rests=True)
    return (due or now_utc() + timedelta(hours=hours)).isoformat()


def _refuse_blocked_moment(tournament: dict | None, moment) -> None:
    """Liga (docs/LIGA.md, Abschnitt 5): ein Terminvorschlag in einer Sperrzeit oder Sperrwoche geht nicht."""
    from services.matchday_schedule import blocked_period_at

    blocked = blocked_period_at(tournament, moment)
    if not blocked:
        return
    first, last = blocked.get("start_date"), blocked.get("end_date")

    from services.date_text import format_moment, format_range

    # „Do 24. – Sa 26. Dezember“ (#1307) - ein Tag allein ohne Spanne.
    span = format_moment(str(first)[:10], fallback=str(first)) if first == last else format_range(str(first)[:10], str(last)[:10], fallback=f"{first} bis {last}")
    raise HTTPException(status_code=409, detail=f"In dieser Zeit wird nicht gespielt ({blocked.get('label') or 'Sperrzeit'}, "
                                                f"{span}) – bitte einen anderen Termin vorschlagen.")


DUPLICATE_TIME_DETAIL = "Diesen Termin hast du schon eingetragen – bitte einen anderen wählen."
OFFERED_TIME_DETAIL = "Steht schon zur Auswahl – passt er, einfach „Annehmen“ tippen; sonst einen anderen Termin wählen."


def _proposal_time_problems(tournament: dict | None, match: dict, moments: list[datetime]) -> list[dict]:
    """Mehrere Termine auf einmal (#2325): jeder Termin einzeln - in der Zukunft, nicht in einer Sperrzeit, nicht doppelt.
    Je Problem eine Zeile mit der Stelle in der Eingabe; leer: alle passen. Dieselben Sätze wie beim einzelnen Vorschlag -
    und nicht strenger als er: die Spielwoche ist nur ein Hinweis (``_proposal_time_hints``)."""
    problems: list[dict] = []
    seen: list[datetime] = []
    for index, raw in enumerate(moments):
        moment = from_input(raw)
        try:
            refuse_past_proposal(moment)
            _refuse_blocked_moment(tournament, moment)
        except HTTPException as refusal:
            problems.append({"index": index, "detail": refusal.detail})
            continue
        if moment in seen:
            problems.append({"index": index, "detail": DUPLICATE_TIME_DETAIL})
            continue
        seen.append(moment)
    return problems


def _proposal_time_hints(tournament: dict | None, match: dict, moments: list[datetime]) -> list[dict]:
    """Hinweise je Termin (#2325), die nichts aufhalten: In einer Staffel mit Terminregeln zählt ein Termin außerhalb der
    Spielwoche nicht für die 72-h-Regel (``home_rule_at``) - er gilt nur, wenn die Gegenseite annimmt. Die 72-h-Regel nennt der
    Satz nur, wenn sie in der Staffel an ist."""
    rules = league_schedule.rules_of(tournament)
    window = league_schedule.window_of(tournament, match) if rules else None
    if not window:
        return []
    last = window.end - timedelta(minutes=1)
    text = (f"Liegt außerhalb der Spielwoche ({league_schedule.when_text(window.start)} bis {league_schedule.when_text(last)}) – "
            "gilt nur, wenn die Gegenseite annimmt" + (f"; die {league_schedule.home_rule_name(rules.get('home_rule_hours'))} greift hier nicht." if rules.get("home_rule") else "."))
    return [{"index": index, "detail": text} for index, raw in enumerate(moments)
            if not window.contains(from_input(raw))]


def _refuse_time_problems(problems: list[dict], count: int) -> None:
    """422 mit allen Problemen je Termin - gespeichert wird dann keiner (#2325)."""
    if not problems:
        return
    if len(problems) == 1:
        message = problems[0]["detail"] if count == 1 else f"Termin {problems[0]['index'] + 1}: {problems[0]['detail']}"
    else:
        message = "Nicht jeder Termin passt – bitte die markierten Termine ändern."
    raise HTTPException(status_code=422, detail={"code": "schedule_times_invalid", "message": message, "errors": problems})


async def _refresh_schedule_escalation(match: dict, collection: str) -> dict:
    status = match.get("schedule_status")
    deadline = match.get("schedule_deadline_at")
    if status not in {"proposed", "declined"} or not deadline:
        return match
    try:
        dt = _moment(deadline)
        if dt and now_utc() > dt:
            # Nur die gelesene Frist: Ein neuer Vorschlag seit dem Lesen hat eine eigene (#2201).
            changed = await get_db()[collection].update_one(
                {"id": match["id"], "schedule_status": status, "schedule_deadline_at": deadline},
                {"$set": {"schedule_status": "escalated", "updated_at": now_utc().isoformat()}},
            )
            if changed.matched_count:
                match["schedule_status"] = "escalated"
            else:
                fresh = await get_db()[collection].find_one({"id": match["id"]}, {"_id": 0})
                return fresh or match
    except Exception:
        logger.warning("[match] Terminfrist von %s nicht geprüft", _log_safe(match.get("id")), exc_info=True)
    return match


def _public_registration(reg: dict | None, user: dict | None, is_staff: bool) -> dict | None:
    if not reg:
        return None
    is_self = bool(user and reg.get("user_id") == user.get("id"))
    if is_staff:
        return reg
    out = {
        "id": reg.get("id"),
        "tournament_id": reg.get("tournament_id"),
        "status": reg.get("status"),
        "display_name": reg.get("display_name") or reg.get("ingame_name"),
        "ingame_name": reg.get("ingame_name"),
        "team_id": reg.get("team_id"),
        "user": reg.get("user"),
    }
    if is_self:
        out["user_id"] = reg.get("user_id")
    return out


async def _guest_marks(db, tournament: dict | None, participants: list[dict]) -> list[dict]:
    """Gastteams (#1665): die Plakette je Seite - nur in einer Liga-Staffel, aus dem Kennzeichen am Hauptteam."""
    if (tournament or {}).get("league_context"):
        from services import league_guests

        await league_guests.mark(db, participants, team_of=lambda row: (row.get("team") or {}).get("id"))
    return participants


async def _match_participants(match: dict, user: dict | None) -> list[dict]:
    db = get_db()
    regs = await _registrations_for_match(match)
    is_staff = await leads_tournament(user, match.get("tournament_id"))
    reg_by_id = {r["id"]: r for r in regs}
    user_ids = list({r.get("user_id") for r in regs if r.get("user_id")})
    team_ids = list({r.get("team_id") for r in regs if r.get("team_id")})
    users = await _public_user_map(user_ids, user)
    from services.team_history import teams_by_id
    teams = await teams_by_id(db, team_ids, {"_id": 0, "id": 1, "name": 1, "tag": 1, "logo_url": 1})
    viewer_id = (user or {}).get("id")

    if match.get("slots"):
        source_slots = match.get("slots") or []
    else:
        source_slots = [
            {"slot": 1, "status": "filled" if match.get("participant_a_id") else "pending", "registration_id": match.get("participant_a_id")},
            {"slot": 2, "status": "filled" if match.get("participant_b_id") else "pending", "registration_id": match.get("participant_b_id")},
        ]

    participants = []
    for slot in source_slots:
        reg = reg_by_id.get(slot.get("registration_id")) or {}
        public_reg = _public_registration({**reg, "user": users.get(reg.get("user_id"))} if reg else None, user, is_staff) or {}
        user_doc = users.get(reg.get("user_id") or "")
        team = teams.get(reg.get("team_id") or "")
        # Wer das Spiel leitet oder selbst spielt, sieht das Konto; alle anderen nur das Bild einer Einzelanmeldung (#2676) -
        # kein Benutzername, keine Kennung, die nicht ohnehin auf der öffentlichen Turnierseite steht.
        sees_account = is_staff or bool(viewer_id and reg.get("user_id") == viewer_id)
        if user_doc and not sees_account:
            avatar = None if (team or reg.get("anonymized_at")) else user_doc.get("avatar_url")
            shown_user = {"avatar_url": avatar} if avatar else None
        else:
            shown_user = user_doc
        participants.append({
            "slot": slot.get("slot"),
            "status": slot.get("status"),
            "registration_id": reg.get("id") or slot.get("registration_id"),
            "display_name": public_reg.get("display_name")
                or reg.get("display_name")
                or reg.get("ingame_name")
                or (team or {}).get("name")
                or (user_doc or {}).get("display_name")
                or ((user_doc or {}).get("username") if sees_account else None),
            "team": team,
            "user": shown_user,
        })
    return participants


def _log_safe(value, limit: int = 120) -> str:
    """Werte aus Anfragen ins Protokoll nur ohne Zeilenumbrüche und gekürzt."""
    return str(value or "").replace("\r", " ").replace("\n", " ")[:limit]


def _accepts_reports(match: dict) -> bool:
    """Nimmt das Spiel noch Meldungen an? Nicht, wenn es entschieden, abgesagt oder in Klärung ist - und nicht,
    solange keine zwei Seiten feststehen."""
    if str(match.get("status") or "") in REPORT_CLOSED_STATUSES:
        return False
    return len(_registration_ids_for_match(match)) >= 2


async def _report_view(db, match: dict, acting_reg: dict, can_confirm: bool = True) -> dict:
    # Vorfälle (D.5, #1619): Meldungen von vor einem Neustart oder einer Wiederholung zählen nicht - die Seite fragt neu.
    state = report_state(league_incidents.current_reports(match), acting_reg.get("id"))
    registrations = await _registrations_for_match(match)
    regs_by_id = {reg["id"]: reg for reg in registrations if reg.get("id")}
    own, proposal = state["own"], state["proposal"]
    # Bestätigen mit einem Tipp (#1159): die Meldung der Gegenseite in Worten, von wem und wann. Bestätigen dürfen die
    # Verantwortlichen (#1136); die anderen Mitglieder eines Teams sehen die Meldung ohne Knöpfe.
    proposal_extra = {
        "proposal_text": proposal_sentence(proposal.get("results"), regs_by_id, proposal.get("registration_id"), acting_reg.get("id")),
        "proposal_by": (regs_by_id.get(proposal.get("registration_id")) or {}).get("display_name"),
        "proposal_at": proposal.get("at"),
    } if proposal else {}
    # Foto vom Ergebnis (#1157): die eigene Seite sieht ihr Foto, beim Bestätigen das der Gegenseite - erst nach der
    # Bildprüfung; die Adresse liefert nur an Spieler und Turnierleitung aus.
    photos = await visible_proofs(db, [(own or {}).get("photo_id"), (proposal or {}).get("photo_id")])
    return {
        "status": state["status"],
        "own_summary": results_summary(own.get("results"), regs_by_id) if own else None,
        "own_at": own.get("at") if own else None,
        "own_photo": photos.get((own or {}).get("photo_id") or ""),
        "proposal": public_report_results(proposal.get("results")) if proposal else None,
        "proposal_summary": results_summary(proposal.get("results"), regs_by_id) if proposal else None,
        "proposal_photo": photos.get((proposal or {}).get("photo_id") or ""),
        "can_confirm": can_confirm,
        **proposal_extra,
    }


async def _member_registration_for_match(db, match: dict, user_id: str | None) -> dict | None:
    """Die Anmeldung, zu der diese Person im Spiel gehört - auch als einfaches Team-Mitglied (#1136: player_ids)."""
    if not user_id:
        return None
    registrations = await _registrations_for_match(match)
    teams = await teams_by_id(db, registrations)
    return next((reg for reg in registrations if user_id in player_ids(reg, teams.get(reg.get("team_id") or ""))), None)


async def _squad_player_of_match(db, match: dict, user: dict | None) -> bool:
    """Liga (docs/LIGA.md, Abschnitt 4; #1649): im Matchchat schreibt der ganze Kader eines Co-Teams mit - bei
    Anmeldungen ohne Co-Team bleibt es bei den Verantwortlichen."""
    member_reg = await _member_registration_for_match(db, match, (user or {}).get("id"))
    return bool(member_reg and member_reg.get("squad_id"))


async def _involved_in_match(db, match: dict, user: dict | None) -> bool:
    """Gehört die Person zum Spiel oder leitet sie es? Darin steckt jeder, der handeln darf (``_can_act_for_match`` verlangt
    Rollen, die ``_can_read_match`` mitzählt), dazu jedes Mitglied einer Seite. Alle anderen sind Zuschauer."""
    return bool(user) and (await _can_read_match(match, user)
                           or bool(await _member_registration_for_match(db, match, user.get("id"))))


OUTSIDE_PROPOSAL_FIELDS = ("scheduled_at", "status", "actor_registration_id")


async def _match_page_payload(match: dict, collection: str, user: dict | None = None) -> dict:
    db = get_db()
    match = await _refresh_schedule_escalation(match, collection)
    await attach_station_info(db, [match])
    tournament = await db.tournaments.find_one(
        {"id": match.get("tournament_id")}, {"_id": 0, "creation_key": 0}
    )
    stage = await db.tournament_stages.find_one(
        {"id": match.get("stage_id")}, {"_id": 0, "creation_key": 0}
    )
    proposals = await db.match_schedule_proposals.find(
        {"match_id": match["id"]},
        {"_id": 0},
    ).sort("created_at", -1).to_list(50)
    # Alle Felder bekommt, wer dazugehört oder das Spiel leitet - alle anderen nur Termin, Stand und Seite (#2201).
    involved = await _involved_in_match(db, match, user)
    if involved:
        actors = await _public_user_map(list({p.get("actor_user_id") for p in proposals if p.get("actor_user_id")}), user)
        for proposal in proposals:
            proposal.pop("match_collection", None)
            proposal["actor"] = actors.get(proposal.get("actor_user_id"))
    else:
        proposals = [{key: proposal.get(key) for key in OUTSIDE_PROPOSAL_FIELDS} for proposal in proposals]
    acting_reg = await _acting_registration_for_match(match, user)
    policy = _match_policy(match, tournament, stage)
    # Befangenheit (#2203): Wer dazugehört, entscheidet hier nicht - der Superadmin nur als Notausnahme mit Grund.
    conflict = await _result_conflict(db, user, match)
    can_decide = not conflict or conflict["override"]
    can_submit_result = can_decide and await _can_submit_result_for_match(match, user)
    can_player_report = bool(acting_reg and _players_can_report(policy) and _accepts_reports(match))
    can_manage_schedule = bool(user and await _can_act_for_match(match, user) and _schedule_proposals_enabled(policy))
    # Liga-Termine (#2194): Steht der Termin fest, gibt es keinen neuen Vorschlag mehr - alte offene lassen sich weiter
    # ablehnen und zurückziehen (``can_manage_schedule``, so liest es auch die App).
    can_propose_schedule = can_manage_schedule and not league_schedule.blocks_proposals(tournament, match)
    plans_as_lead = bool(user) and await has_match_result_permission(user, match, capability="matches")
    schedule_block = await league_schedule.page_block(
        db, match, tournament, acting_reg=acting_reg, involved=involved, lead=plans_as_lead,
        # Befangen (auch der Superadmin): das Feld fehlt hier - die Notausnahme mit Grund geht über den Matchplan.
        can_lead_set=plans_as_lead and not conflict, proposals=proposals)
    # Liga-Check-in (#1652, D.2): Stand, Fenster, Anwesende, Hinweise - nur Beteiligte und Leitung; die Leitung trägt im Notfall
    # für eine Seite ein (befangen nur der Superadmin mit Grund).
    checkin_block = await match_flow.page_block(
        db, match, tournament, acting_reg=acting_reg, involved=involved, lead=plans_as_lead,
        can_lead_enter=plans_as_lead and (not conflict or conflict["override"]), conflict=conflict if plans_as_lead else None,
        viewer_id=(user or {}).get("id"))
    # Map-Veto für Zuschauer (D.4, #1651): Wer weder dazugehört noch das Spiel leitet, sieht das Veto nur lesend - ohne Wahl, ohne
    # Eingriff, ohne Grund einer Pause. Liest nur; Start und Fristen löst der Aufruf der Beteiligten bzw. der Job.
    veto_view = None
    if checkin_block is None and collection == "matches_v2":
        from services import league_veto
        if league_veto.rules_mod.rules_of(tournament):
            veto_view = await league_veto.live_block(db, match, tournament, spectator=True)
    # Erst einchecken, dann melden (D.2): der Satz, den auch /report gäbe - die Seite zeigt ihn statt des Meldeformulars.
    report_hint = None
    if can_player_report and checkin_block:
        rows = checkin_block.get("sides") or []
        report_hint = match_flow.report_refusal(
            match, tournament, own_id=acting_reg["id"], names={row["registration_id"]: row["name"] for row in rows},
            consent={row["registration_id"]: {"open": True, "rules_url": row.get("rules_url")} for row in rows if row.get("consent_open")})
    round_number = match.get("matchday_number") or match.get("round")
    league_like = (tournament or {}).get("format") in {"league", "round_robin"} or (stage or {}).get("stage_type") in {"league", "round_robin_groups", "ffa_league"}
    matchday_label = match.get("matchday_label") or match.get("round_name")
    if not matchday_label:
        prefix = "Spieltag" if league_like else "Runde"
        matchday_label = f"{prefix} {round_number}" if round_number else "Match"
    canonical_match = await canonical_match_for_source(db, match, collection)
    # Ergebnis melden (#1132): wo die Meldungen für die eigene Seite stehen - aus dem vollen Datensatz, bevor die
    # öffentliche Sicht die Meldungen der Gegenseite auf Zeit und Seite kürzt. Zum Bestätigen sieht die eigene Seite
    # Plätze und Spielstand der Gegenseite, nie ihre Notiz oder ihren Beweis-Link.
    report_view = None
    if acting_reg and _players_can_report(policy):
        report_view = await _report_view(db, match, acting_reg)
    elif user and _players_can_report(policy):
        # Team-Mitglieder ohne Leitung (#1159): sie sehen die Meldung der Gegenseite, bestätigen kann die Teamleitung.
        member_reg = await _member_registration_for_match(db, match, user.get("id"))
        if member_reg:
            report_view = await _report_view(db, match, member_reg, can_confirm=False)
    # Liga (#1650): Maps, Sieger und Aufstellungen - zum Melden, Bestätigen, Nachtragen und Anzeigen.
    league_block = None
    procedure_viewer = None
    league = await league_games.setup(db, match, tournament, stage)
    if league:
        side = acting_reg or (await _member_registration_for_match(db, match, user.get("id")) if user else None)
        league_block = await league_games.page_block(db, league, side_id=(side or {}).get("id"),
                                                     can_act=bool(acting_reg), staff=bool(can_submit_result),
                                                     can_override=bool(can_submit_result))
        # Regelwerk (#2269): gültige Fassung mit PDF und, für die eigene Seite, der Stand der Zustimmung ihres Co-Teams.
        from services.league_rules import match_rules_info
        league_block["rules"] = await match_rules_info(db, tournament, (side or {}).get("squad_id"))
        # Sperrliste (#2287): die Liste, die für dieses Spiel gilt - festgehalten oder die der Staffel, ganze Klassen mit Einträgen.
        from services import loadout_bans
        league_block["loadout_bans"] = await loadout_bans.effective(db, tournament, match)
        # Erlaubte Ausrüstung (Nr. 99): dieselbe Sicht wie im Regelwerk - nach dem Ergebnis der Schnappschuss von damals.
        league_block["allowed_equipment"] = await loadout_bans.match_allowed(db, tournament, match)
        # Verfahren (#1619, E.2): Beanstandung, Protest, Einspruch - je nach Rolle; öffentlich nur „in Klärung“ (``contested``).
        procedure_league = await league_procedures.context(db, match)
        if procedure_league is not None:
            procedure_viewer = await league_procedures.viewer_for(db, match, user)
            league_block.update(await league_procedures.page_block(db, match, procedure_league, user, viewer=procedure_viewer))
        # Vorfälle (D.5, #1619): ``map_state`` für alle, ``incidents`` und ``incident_info`` nur für Beteiligte und die nicht befangene
        # Leitung - wer befangen ist, sieht wie seine Seite.
        from services.match_proofs import viewer_for
        league_block.update(await league_incidents.page_block(
            db, league, viewer=await viewer_for(db, match, user), conflict=conflict,
            can_lead=bool(user) and await has_match_result_permission(user, match, capability=("results", "disputes"))))
    # Dispute (#1134): jeder Teilnehmer in jedem Modus - vor dem Ergebnis immer, danach bis 30 Minuten nach dem
    # Ergebnis oder bis das nächste Spiel des Siegers beginnt. Website und App zeigen genau das.
    window = await dispute_window(db, match) if acting_reg else {"open": False, "until": None}
    # Aufruf (#1137): aufgerufen um, antreten bis, Station - für den Countdown auf der Matchseite (wie am TV).
    call = await call_view(db, match)
    # Ergebnis-Fenster (#1156, #1370): dieselbe Beschreibung wie in der Ansicht „Turnierleitung“ - Format, Seiten,
    # wohin der Sieger weiterrückt, ein bereitliegendes Ergebnis mit „Rückgängig“. Nur für wer eintragen darf.
    result_entry = None
    report_entry_info = None
    if (can_submit_result or can_player_report) and match.get("slots"):
        stage_matches = await db.matches_v2.find({"stage_id": match.get("stage_id")}, {"_id": 0}).to_list(3000)
        regs_by_id = {reg["id"]: reg for reg in await _registrations_for_match(match) if reg.get("id")}
        info = entry_info(match, tournament=tournament, stage=stage, stage_matches=stage_matches,
                          regs_by_id=regs_by_id, viewer_id=(user or {}).get("id"))
        if can_submit_result:
            result_entry = {**info, "conflict_override": bool(conflict and conflict["override"])}
        # Spieler-Meldung (#1157): dieselben Bausteine - Format, Seiten, wohin es weitergeht. Ohne Internes der Leitung.
        report_entry_info = {key: value for key, value in info.items() if key not in {"result_note", "hold"}}
    if not await _sees_internal(match, user):
        viewer_id = (user or {}).get("id")
        match = public_match_view(match, viewer_id)
        canonical_match = public_match_view(canonical_match, viewer_id)
    if procedure_viewer is not None:
        # Verfahren (#1619, Nr. 133): Einzelheiten stehen je nach Rolle im Block ``league.procedures`` - den Datensatz selbst sieht
        # nur die nicht befangene Leitung vollständig, auch wer sonst Internes sieht (befangen: wie die eigene Seite).
        match = league_procedures.strip_rows(match, procedure_viewer)
        canonical_match = league_procedures.strip_rows(canonical_match, procedure_viewer)
    # Die Dauer, die gilt (#1554) - die App rechnet die Kette nicht selbst.
    duration_game = await load_duration_game(db, tournament)
    with_effective_durations([match, canonical_match], stages=[stage], tournament=tournament, game=duration_game)
    if tournament and not await _sees_internal(match, user):
        # Das Event am Turnier nur, wenn die Person es sehen darf (#1473, #1592).
        tournament = dict(tournament)
        await hide_unseen_event_links(db, user, [tournament])
    return {
        "match": match,
        "canonical_match": canonical_match,
        "tournament": public_tournament_view(tournament),
        "stage": stage,
        "participants": await _guest_marks(db, tournament, await _match_participants(match, user)),
        "schedule_proposals": proposals,
        "can_act": bool(user and await _can_act_for_match(match, user)),
        "can_report_score": can_player_report,
        "can_player_report_result": can_player_report,
        "report_state": report_view,
        "allows_draw": match_allows_draw(match),
        "can_submit_result": can_submit_result,
        "can_staff_submit_result": can_submit_result,
        "can_propose_schedule": can_propose_schedule,
        "can_manage_schedule": can_manage_schedule,
        "can_dispute": bool(acting_reg and window["open"]),
        "dispute_until": window["until"],
        "in_dispute": str(match.get("status") or "") == "disputed",
        "call": call,
        "result_entry": result_entry,
        "report_entry": report_entry_info if can_player_report else None,
        "report_hint": report_hint,
        "can_forfeit": can_decide and await _can_forfeit_match(match, user),
        "can_decide_dispute": can_decide and bool(user) and await has_match_result_permission(user, match, capability="disputes"),
        "conflict": conflict,
        "event_mode": policy["event_mode"],
        "result_entry_mode": policy["result_entry_mode"],
        "schedule_mode": policy["schedule_mode"],
        "collection": collection,
        "acting_registration_id": acting_reg.get("id") if acting_reg else None,
        "matchday": round_number,
        "matchday_label": matchday_label,
        "league": league_block,
        "schedule_block": schedule_block,
        "checkin": checkin_block,
        "veto_view": veto_view,
    }


@router.get("/upcoming")
async def my_upcoming(me: dict = Depends(get_current_user)):
    matches, _registrations = await own_match_overviews(get_db(), me)
    return matches


@router.get("/{match_id}/page")
async def get_match_page(match_id: str, user: dict | None = Depends(get_optional_user)):
    match, collection = await _find_match_any(match_id)
    await _assert_match_visible(match, user)
    return await _match_page_payload(match, collection, user)


@router.get("/{match_id}/schedule-proposals")
async def list_schedule_proposals(match_id: str, user: dict | None = Depends(get_optional_user)):
    match, collection = await _find_match_any(match_id)
    await _assert_match_visible(match, user)
    payload = await _match_page_payload(match, collection, user)
    return payload["schedule_proposals"]


@router.post("/{match_id}/schedule-proposals")
async def create_schedule_proposal(match_id: str, body: MatchScheduleProposalCreate,
                                   me: dict = Depends(get_current_user),
                                   _mutation: None = Depends(_serialized_match_write)):
    db = get_db()
    match, collection = await _find_match_any(match_id)
    acting_reg = await _acting_registration_for_match(match, me)
    tournament = await db.tournaments.find_one({"id": match.get("tournament_id")}, {"_id": 0})
    stage = await db.tournament_stages.find_one({"id": match.get("stage_id")}, {"_id": 0}) if match.get("stage_id") else None
    policy = _match_policy(match, tournament, stage)
    if not _schedule_proposals_enabled(policy):
        raise HTTPException(status_code=403, detail="Terminvorschläge sind für dieses Match nicht aktiviert")
    if not await _can_act_for_match(match, me):
        raise HTTPException(status_code=403, detail="Nur wer im Match spielt oder es leitet, darf Termine vorschlagen")
    if league_schedule.blocks_proposals(tournament, match):
        raise HTTPException(status_code=409, detail=league_schedule.FIXED_DETAIL)
    _refuse_blocked_moment(tournament, body.scheduled_at)
    now_iso = now_utc().isoformat()
    normalized_note = (body.note or "").strip() or None
    existing = await db.match_schedule_proposals.find_one({
        "match_id": match_id,
        "actor_user_id": me["id"],
        "scheduled_at": to_utc_iso(body.scheduled_at),
        "note": normalized_note,
        "status": "pending",
        "kind": "proposal",
    }, {"_id": 0, "match_collection": 0})
    if existing:
        return {**existing, "idempotent_replay": True}
    # Nur in der Zukunft (#2124): einen Termin von gestern kann niemand mehr spielen. Erst nach der Wiederholung -
    # ein doppelt gesendeter Vorschlag bekommt seine Antwort, auch wenn die 5 Minuten inzwischen knapp sind.
    refuse_past_proposal(body.scheduled_at)
    doc = {
        "id": new_id(),
        "match_id": match_id,
        "match_collection": collection,
        "tournament_id": match.get("tournament_id"),
        "stage_id": match.get("stage_id"),
        "actor_user_id": me["id"],
        "actor_registration_id": acting_reg.get("id") if acting_reg else None,
        "scheduled_at": to_utc_iso(body.scheduled_at),
        "note": normalized_note,
        "status": "pending",
        "kind": "proposal",
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    await db.match_schedule_proposals.insert_one(doc)
    await getattr(db, collection).update_one({"id": match_id}, {"$set": {
        "schedule_status": "proposed",
        "schedule_deadline_at": _schedule_deadline(match, tournament), "schedule_deadline_from": now_utc().isoformat(),
        "updated_at": now_iso,
    }, "$unset": {"schedule_escalated_at": ""}})
    doc.pop("_id", None)
    doc.pop("match_collection", None)
    doc["idempotent_replay"] = False
    await _tell_schedule(db, match, "proposed", doc, me, doc["actor_registration_id"], normalized_note)
    return doc


# ---------------------------------------------------------------- Mehrere Termine auf einmal (#2325)
# Eine Gruppe sind bis zu drei offene Vorschläge mit gemeinsamer ``group_id``, Notiz und ``created_at``. Jeder bleibt ein
# eigener Vorschlag: Annehmen, 72-h-Regel (frühester gültiger Heimvorschlag) und App lesen sie wie bisher einzeln.


async def _schedule_write_context(db, match_id: str, me: dict) -> tuple[dict, str, dict | None, dict | None]:
    """Spiel, Ablage, Turnier und eigene Seite - mit denselben Prüfungen wie beim einzelnen Vorschlag."""
    match, collection = await _find_match_any(match_id)
    tournament = await db.tournaments.find_one({"id": match.get("tournament_id")}, {"_id": 0})
    stage = await db.tournament_stages.find_one({"id": match.get("stage_id")}, {"_id": 0}) if match.get("stage_id") else None
    if not _schedule_proposals_enabled(_match_policy(match, tournament, stage)):
        raise HTTPException(status_code=403, detail="Terminvorschläge sind für dieses Match nicht aktiviert")
    if not await _can_act_for_match(match, me):
        raise HTTPException(status_code=403, detail="Nur wer im Match spielt oder es leitet, darf Termine vorschlagen")
    return match, collection, tournament, await _acting_registration_for_match(match, me)


def _public_proposal(doc: dict) -> dict:
    return {key: value for key, value in doc.items() if key not in {"_id", "match_collection"}}


async def _insert_proposal_group(db, match: dict, collection: str, me: dict,
                                 acting_reg: dict | None, moments: list[datetime], note: str | None, *,
                                 kind: str = "proposal", parent: dict | None = None) -> list[dict]:
    """Alle Termine einer Gruppe auf einmal - entweder alle oder keiner. Das Spiel schreibt danach ``_mark_proposed``."""
    now_iso = now_utc().isoformat()
    group_id = new_id()
    docs = []
    for moment in sorted(moments, key=from_input):
        doc = {
            "id": new_id(), "match_id": match["id"], "match_collection": collection, "tournament_id": match.get("tournament_id"),
            "stage_id": match.get("stage_id"), "actor_user_id": me["id"],
            "actor_registration_id": acting_reg.get("id") if acting_reg else None,
            "scheduled_at": to_utc_iso(moment), "note": note, "status": "pending", "kind": kind, "group_id": group_id,
            "created_at": now_iso, "updated_at": now_iso,
        }
        if parent:
            doc["parent_proposal_id"] = parent["id"]
            if parent.get("group_id"):
                doc["parent_group_id"] = parent["group_id"]
        docs.append(doc)
    try:
        await db.match_schedule_proposals.insert_many([dict(doc) for doc in docs], ordered=True)
    except BaseException:
        # Nichts halb gespeichert - auch nicht, wenn die Anfrage mittendrin abbricht (CancelledError): was schon drin ist,
        # geht wieder raus.
        await _drop_group(db, group_id)
        raise
    return [_public_proposal(doc) for doc in docs]


async def _drop_group(db, group_id: str) -> None:
    await db.match_schedule_proposals.delete_many({"group_id": group_id, "status": "pending"})


async def _mark_proposed(db, match: dict, collection: str, tournament: dict | None) -> None:
    """Das Spiel wartet auf eine Antwort, mit neuer Frist - erst, wenn alle Termine (und beim Gegenvorschlag das Schließen der
    alten) gespeichert sind; ein gescheiterter Versuch lässt keine verlängerte Frist zurück."""
    await getattr(db, collection).update_one({"id": match["id"]}, {"$set": {
        "schedule_status": "proposed",
        "schedule_deadline_at": _schedule_deadline(match, tournament), "schedule_deadline_from": now_utc().isoformat(),
        "updated_at": now_utc().isoformat(),
    }, "$unset": {"schedule_escalated_at": ""}})


async def _replayed_group(db, query: dict, isos: list[str]) -> list[dict] | None:
    """Doppelt gesendet (#2325, wie beim einzelnen Vorschlag): eine offene Gruppe derselben Person mit derselben Notiz, deren
    offene Termine genau die gesendeten sind - nicht mehr und nicht weniger."""
    hits = await db.match_schedule_proposals.find(
        {**query, "status": "pending", "group_id": {"$exists": True}, "scheduled_at": {"$in": isos}},
        {"_id": 0, "group_id": 1}).to_list(50)
    for group_id in dict.fromkeys(row["group_id"] for row in hits):
        members = await db.match_schedule_proposals.find(
            {**query, "status": "pending", "group_id": group_id}, {"_id": 0, "match_collection": 0}).to_list(50)
        if sorted(row["scheduled_at"] for row in members) == sorted(isos):
            return sorted(members, key=lambda row: row["scheduled_at"])
    return None


@router.post("/{match_id}/schedule-proposals/group")
async def create_schedule_proposal_group(match_id: str, body: MatchScheduleProposalGroupCreate,
                                         me: dict = Depends(get_current_user),
                                         _mutation: None = Depends(_serialized_match_write)):
    """Bis zu drei Termine auf einmal (#2325): jeder einzeln geprüft, gespeichert werden alle oder keiner, die Gegenseite
    bekommt genau eine Nachricht. Der einzelne Vorschlag (``POST /schedule-proposals``) bleibt für App und ältere Seiten."""
    db = get_db()
    match, collection, tournament, acting_reg = await _schedule_write_context(db, match_id, me)
    if league_schedule.blocks_proposals(tournament, match):
        raise HTTPException(status_code=409, detail=league_schedule.FIXED_DETAIL)
    note = (body.note or "").strip() or None
    isos = [to_utc_iso(moment) for moment in body.scheduled_ats]
    replay = await _replayed_group(db, {"match_id": match_id, "actor_user_id": me["id"], "kind": "proposal", "note": note}, isos)
    if replay:
        return {"group_id": replay[0]["group_id"], "proposals": replay, "idempotent_replay": True}
    _refuse_time_problems(_proposal_time_problems(tournament, match, body.scheduled_ats), len(isos))
    docs = await _insert_proposal_group(db, match, collection, me, acting_reg, body.scheduled_ats, note)
    await _mark_proposed(db, match, collection, tournament)
    await _tell_schedule(db, match, "proposed", docs[0], me, docs[0]["actor_registration_id"], note, group=docs)
    return {"group_id": docs[0]["group_id"], "proposals": docs, "idempotent_replay": False,
            "hints": _proposal_time_hints(tournament, match, body.scheduled_ats)}


async def _open_group_members(db, proposal: dict) -> list[dict]:
    """Die noch offenen Vorschläge der Gruppe - ohne Gruppe nur der Vorschlag selbst, solange er offen ist."""
    if proposal.get("group_id"):
        return await db.match_schedule_proposals.find(
            {"match_id": proposal["match_id"], "group_id": proposal["group_id"], "status": "pending"},
            {"_id": 0, "match_collection": 0}).sort("scheduled_at", 1).to_list(50)
    return [_public_proposal(proposal)] if proposal.get("status") == "pending" else []


def _own_proposal(proposal: dict, me: dict, acting_reg: dict | None) -> bool:
    """Hat die eigene Seite (ohne Seite: die Person selbst) den Vorschlag gemacht? Wie beim Zurückziehen (#2110)."""
    if acting_reg:
        return bool(proposal.get("actor_registration_id") and proposal.get("actor_registration_id") == acting_reg.get("id"))
    return proposal.get("actor_user_id") == me["id"]


@router.post("/{match_id}/schedule-proposals/{proposal_id}/group-decision")
async def decide_schedule_proposal_group(match_id: str, proposal_id: str, body: MatchScheduleProposalGroupDecision,
                                         me: dict = Depends(get_current_user),
                                         _mutation: None = Depends(_serialized_match_write)):
    """Für alle offenen Termine der Gruppe eines Vorschlags (#2325): alle ablehnen, alle zurückziehen oder mit bis zu drei
    Terminen gegenvorschlagen. Ohne Gruppe gilt es für den einen Vorschlag. Angenommen wird ein Termin über ``/decision``."""
    db = get_db()
    match, collection, tournament, acting_reg = await _schedule_write_context(db, match_id, me)
    proposal = await db.match_schedule_proposals.find_one({"id": proposal_id, "match_id": match_id}, {"_id": 0})
    if not proposal:
        raise HTTPException(status_code=404, detail="Terminvorschlag nicht gefunden")
    stage = await db.tournament_stages.find_one({"id": match.get("stage_id")}, {"_id": 0}) if match.get("stage_id") else None
    note = (body.note or "").strip() or None
    members = await _open_group_members(db, proposal)
    completed = {"decline": "declined", "counter": "countered", "withdraw": "withdrawn"}[body.action]
    if not members:
        if proposal.get("status") == completed and proposal.get("decision_user_id") == me["id"]:
            if completed == "countered":
                counters = await db.match_schedule_proposals.find(
                    {"match_id": match_id, "parent_proposal_id": proposal_id, "actor_user_id": me["id"]},
                    {"_id": 0, "match_collection": 0}).sort("scheduled_at", 1).to_list(50)
                if counters:
                    return {"group_id": counters[0].get("group_id"), "proposals": counters, "idempotent_replay": True}
            return {"ok": True, "status": completed, "idempotent_replay": True}
        raise HTTPException(status_code=409, detail="Über diesen Terminvorschlag wurde bereits entschieden")
    own = _own_proposal(proposal, me, acting_reg)
    lead = await _plans_as_lead(match, me)
    if body.action == "withdraw" and not (own or await leads_tournament(me, match.get("tournament_id"), "matches")):
        raise HTTPException(status_code=403, detail="Zurückziehen kann nur die Seite, die den Termin vorgeschlagen hat.")
    if body.action == "decline" and own and acting_reg and not lead:
        raise HTTPException(status_code=400, detail="Der eigene Vorschlag muss von der Gegenseite bestätigt werden – "
                                                    "zurückziehen geht mit „Zurückziehen“.")
    if body.action == "counter":
        if not body.scheduled_ats:
            raise HTTPException(status_code=400, detail="Gegenvorschlag braucht Datum und Uhrzeit")
        if league_schedule.blocks_proposals(tournament, match):
            raise HTTPException(status_code=409, detail=league_schedule.FIXED_DETAIL)
        # Ein Termin, der schon zur Auswahl steht, ist kein Gegenvorschlag, sondern eine Annahme - am Termin selbst gesagt, sonst
        # schlösse der Gegenvorschlag genau den Termin, der passt (#2325).
        problems = _proposal_time_problems(tournament, match, body.scheduled_ats)
        offered = {_moment(row.get("scheduled_at")) for row in members}
        flagged = {row["index"] for row in problems}
        problems += [{"index": index, "detail": OFFERED_TIME_DETAIL} for index, raw in enumerate(body.scheduled_ats)
                     if index not in flagged and (from_input(raw)) in offered]
        _refuse_time_problems(sorted(problems, key=lambda row: row["index"]), len(body.scheduled_ats))
    now_iso = now_utc().isoformat()
    member_ids = [row["id"] for row in members]
    change = {"status": completed, "decision_user_id": me["id"], "updated_at": now_iso}
    if body.action != "withdraw":
        change["decision_note"] = note
    actor_reg_id = (acting_reg or {}).get("id")
    if body.action == "counter":
        # Erst die neuen Termine, dann die alten schließen - scheitert das, gehen die neuen wieder raus (alle oder keiner).
        docs = await _insert_proposal_group(db, match, collection, me, acting_reg, body.scheduled_ats, note,
                                            kind="counter", parent=proposal)
        try:
            await db.match_schedule_proposals.update_many({"id": {"$in": member_ids}, "status": "pending"}, {"$set": change})
        except BaseException:
            # Alle oder keiner: die neuen Termine wieder raus, schon geschlossene alte wieder offen.
            await _drop_group(db, docs[0]["group_id"])
            try:
                await db.match_schedule_proposals.update_many(
                    {"id": {"$in": member_ids}, "status": completed, "decision_user_id": me["id"], "updated_at": now_iso},
                    {"$set": {"status": "pending"}, "$unset": {"decision_user_id": "", "decision_note": ""}})
            except Exception:  # noqa: BLE001 - der ursprüngliche Fehler zählt, er geht gleich weiter
                logger.warning("[match] Gegenvorschlag für %s nicht ganz zurückgebaut", _log_safe(match.get("id")), exc_info=True)
            raise
        await _mark_proposed(db, match, collection, tournament)
        await _tell_schedule(db, match, "countered", docs[0], me, actor_reg_id, note, group=docs)
        return {"group_id": docs[0]["group_id"], "proposals": docs, "idempotent_replay": False,
                "hints": _proposal_time_hints(tournament, match, body.scheduled_ats)}
    await db.match_schedule_proposals.update_many({"id": {"$in": member_ids}, "status": "pending"}, {"$set": change})
    if body.action == "withdraw":
        await _after_withdraw(db, match, collection, now_iso)
        await _tell_schedule(db, match, "withdrawn", members[0], me, actor_reg_id, group=members)
        return {"ok": True, "status": "withdrawn", "count": len(members), "idempotent_replay": False}
    await _status_after_decline(db, match, collection, tournament, stage, now_iso)
    await _tell_schedule(db, match, "declined", members[0], me, actor_reg_id, note, group=members)
    return {"ok": True, "status": "declined", "count": len(members), "idempotent_replay": False}


async def _tell_schedule(db, match: dict, event: str, proposal: dict, me: dict, actor_registration_id: str | None,
                         note: str | None = None, group: list[dict] | None = None) -> None:
    """Die andere Seite erfährt jede Terminaktion sofort (#2110) - mehrere Termine einer Gruppe in einer Nachricht (#2325).
    Eine Nachricht hält die Aktion nie auf."""
    try:
        await notify_schedule_event(db, match, event=event, proposal=proposal, actor_id=me.get("id"),
                                    actor_registration_id=actor_registration_id, note=note, proposals=group)
    except Exception:  # noqa: BLE001 - die Terminaktion ist schon gespeichert
        logger.warning("[match] Terminnachricht für %s nicht verschickt", _log_safe(match.get("id")), exc_info=True)


async def _withdraw_proposal(db, match: dict, collection: str, proposal: dict, me: dict,
                             acting_reg: dict | None) -> dict:
    """Den eigenen, noch offenen Vorschlag zurückziehen (#2110) - die Seite, die vorgeschlagen hat, oder die
    Turnierleitung. Bleibt danach nichts offen, ist die Partie wieder ohne Vorschlag (oder beim angenommenen Termin)."""
    # Mit eigener Seite zählt die Seite; nur ohne Seite (etwa die Turnierleitung) die eigene Person.
    if not (_own_proposal(proposal, me, acting_reg) or await leads_tournament(me, match.get("tournament_id"), "matches")):
        raise HTTPException(status_code=403, detail="Zurückziehen kann nur die Seite, die den Termin vorgeschlagen hat.")
    if proposal.get("status") == "withdrawn" and proposal.get("decision_user_id") == me["id"]:
        return {"ok": True, "status": "withdrawn", "idempotent_replay": True}
    if proposal.get("status") != "pending":
        raise HTTPException(status_code=409, detail="Über diesen Terminvorschlag wurde bereits entschieden")
    now_iso = now_utc().isoformat()
    await db.match_schedule_proposals.update_one({"id": proposal["id"], "status": "pending"}, {"$set": {
        "status": "withdrawn",
        "decision_user_id": me["id"],
        "updated_at": now_iso,
    }})
    await _after_withdraw(db, match, collection, now_iso)
    # Wer handelt, ist die eigene Seite - oder die Turnierleitung ohne Seite: dann erfahren es beide Seiten.
    await _tell_schedule(db, match, "withdrawn", proposal, me, (acting_reg or {}).get("id"))
    return {"ok": True, "status": "withdrawn", "idempotent_replay": False}


async def _after_withdraw(db, match: dict, collection: str, now_iso: str) -> None:
    """Der Stand nach dem Zurückziehen (#2110) - für einen Vorschlag wie für eine ganze Gruppe (#2325)."""
    if not await db.match_schedule_proposals.count_documents({"match_id": match["id"], "status": "pending"}):
        # Nichts mehr offen: keine Antwortfrist, keine Eskalation - der angenommene Termin gilt weiter, sonst Heimrecht
        # oder Standardtermin (der Planer schreibt ihn gleich nach).
        if await db.match_schedule_proposals.count_documents({"match_id": match["id"], "status": "accepted"}):
            change = {"$set": {"schedule_status": "accepted", "updated_at": now_iso},
                      "$unset": {"schedule_deadline_at": "", "schedule_escalated_at": ""}}
        else:
            change = {"$set": {"updated_at": now_iso},
                      "$unset": {"schedule_status": "", "schedule_deadline_at": "", "schedule_escalated_at": ""}}
        await getattr(db, collection).update_one({"id": match["id"]}, change)
        await _rewrite_matchday_schedule(db, match.get("tournament_id"))


async def _status_after_decline(db, match: dict, collection: str, tournament: dict | None, stage: dict | None,
                                now_iso: str) -> None:
    """Der Stand nach einer Ablehnung. In Spielwochen (#2201) gilt oft trotzdem ein Termin: der vereinbarte, sonst Heimrecht
    oder Standardtermin - dann zeigt das Spiel nicht „abgelehnt“, und keine Frist meldet sich bei der Leitung. Nur wenn
    wirklich keiner gilt, bleibt es dabei. Andere Formate kennen keinen Standardtermin und bleiben bei „abgelehnt“."""
    from services.matchday_schedule import plays_in_matchdays

    target = getattr(db, collection)
    if not plays_in_matchdays(tournament or {}, stage):
        # Ist noch ein anderer Vorschlag offen (etwa ein Termin einer Gruppe, #2325), wartet das Spiel weiter auf Antwort.
        still_open = await db.match_schedule_proposals.count_documents({"match_id": match["id"], "status": "pending"})
        await target.update_one({"id": match["id"]}, {"$set": {"schedule_status": "proposed" if still_open else "declined",
                                                               "updated_at": now_iso}})
        await _rewrite_matchday_schedule(db, match.get("tournament_id"))
        return
    if await db.match_schedule_proposals.count_documents({"match_id": match["id"], "status": "pending"}):
        # Ein anderer Vorschlag ist noch offen: seine Frist läuft weiter.
        await target.update_one({"id": match["id"]}, {"$set": {"schedule_status": "proposed", "updated_at": now_iso}})
    elif await db.match_schedule_proposals.count_documents({"match_id": match["id"], "status": "accepted"}):
        await target.update_one({"id": match["id"]}, {"$set": {"schedule_status": "accepted", "updated_at": now_iso},
                                                      "$unset": {"schedule_deadline_at": "", "schedule_escalated_at": ""}})
    else:
        await target.update_one({"id": match["id"]}, {
            "$set": {"updated_at": now_iso},
            "$unset": {"schedule_status": "", "schedule_deadline_at": "", "schedule_escalated_at": ""}})
    await _rewrite_matchday_schedule(db, match.get("tournament_id"))
    fresh = await target.find_one({"id": match["id"]}, {"_id": 0, "scheduled_at": 1, "schedule_status": 1})
    if fresh and not fresh.get("scheduled_at") and not fresh.get("schedule_status"):
        await target.update_one({"id": match["id"]}, {"$set": {
            "schedule_status": "declined", "schedule_deadline_at": _schedule_deadline(match, tournament), "schedule_deadline_from": now_utc().isoformat(), "updated_at": now_iso}})


@router.post("/{match_id}/schedule-proposals/{proposal_id}/decision")
async def decide_schedule_proposal(match_id: str, proposal_id: str, body: MatchScheduleProposalDecision,
                                   me: dict = Depends(get_current_user),
                                   _mutation: None = Depends(_serialized_match_write)):
    db = get_db()
    match, collection = await _find_match_any(match_id)
    proposal = await db.match_schedule_proposals.find_one({"id": proposal_id, "match_id": match_id}, {"_id": 0})
    if not proposal:
        raise HTTPException(status_code=404, detail="Terminvorschlag nicht gefunden")
    tournament = await db.tournaments.find_one({"id": match.get("tournament_id")}, {"_id": 0})
    stage = await db.tournament_stages.find_one({"id": match.get("stage_id")}, {"_id": 0}) if match.get("stage_id") else None
    policy = _match_policy(match, tournament, stage)
    if not _schedule_proposals_enabled(policy):
        raise HTTPException(status_code=403, detail="Terminabstimmung ist für dieses Match nicht aktiviert")
    if not await _can_act_for_match(match, me):
        raise HTTPException(status_code=403, detail="Keine Berechtigung für diesen Termin")
    acting_reg = await _acting_registration_for_match(match, me)
    if body.action == "withdraw":
        return await _withdraw_proposal(db, match, collection, proposal, me, acting_reg)
    if (
        not await _plans_as_lead(match, me)
        and acting_reg
        and proposal.get("actor_registration_id") == acting_reg.get("id")
        and body.action in {"accept", "decline"}
    ):
        raise HTTPException(status_code=400, detail="Der eigene Vorschlag muss von der Gegenseite bestätigt werden – "
                                                    "zurückziehen geht mit „Zurückziehen“.")
    now_iso = now_utc().isoformat()
    normalized_note = (body.note or "").strip() or None
    completed_action = {"accept": "accepted", "decline": "declined", "counter": "countered"}[body.action]
    if (
        proposal.get("status") == completed_action
        and proposal.get("decision_user_id") == me["id"]
        and proposal.get("decision_note") == normalized_note
    ):
        if completed_action == "countered" and body.scheduled_at:
            existing_counter = await db.match_schedule_proposals.find_one({
                "parent_proposal_id": proposal_id,
                "actor_user_id": me["id"],
                "scheduled_at": to_utc_iso(body.scheduled_at),
                "note": normalized_note,
            }, {"_id": 0, "match_collection": 0})
            if existing_counter:
                return {**existing_counter, "idempotent_replay": True}
        response = {"ok": True, "status": completed_action, "idempotent_replay": True}
        if completed_action == "accepted":
            response["scheduled_at"] = proposal.get("scheduled_at")
        return response
    if proposal.get("status") != "pending":
        raise HTTPException(status_code=409, detail="Über diesen Terminvorschlag wurde bereits entschieden")
    if body.action in {"accept", "counter"} and league_schedule.blocks_proposals(tournament, match):
        raise HTTPException(status_code=409, detail=league_schedule.FIXED_DETAIL)
    if body.action == "accept":
        scheduled_at = proposal.get("scheduled_at")
        # Abgelaufen (#2124): ein Termin, der schon vorbei ist, lässt sich nicht mehr annehmen.
        refuse_expired_proposal(scheduled_at)
        await db.match_schedule_proposals.update_one({"id": proposal_id}, {"$set": {
            "status": "accepted",
            "decision_user_id": me["id"],
            "decision_note": normalized_note,
            "updated_at": now_iso,
        }})
        # Liga-Check-in (D.2, #1652): eine Verlängerung gehört zum alten Fenster; die Termin-Revision steigt (Codex zu D.3, #1618).
        await getattr(db, collection).update_one({"id": match_id}, checkin_rules.new_time_change(tournament, {"$set": {
            "scheduled_at": scheduled_at,
            "schedule_status": "accepted",
            # Der geltende Termin steht in der Partie, mit Quelle (#235).
            "schedule_source": "accepted",
            "schedule_written_at": now_iso,
            "status": "scheduled" if match.get("status") in {"pending", "ready", "preview"} else match.get("status"),
            "updated_at": now_iso,
        }, "$unset": {"schedule_deadline_at": "", "schedule_escalated_at": ""}}))  # Der Termin steht: keine Frist mehr.
        # Mehrere Termine (#2325): die übrigen derselben Gruppe sind erledigt - in jedem Format, nicht nur in der Liga.
        if proposal.get("group_id"):
            await db.match_schedule_proposals.update_many(
                {"match_id": match_id, "group_id": proposal["group_id"], "status": "pending", "id": {"$ne": proposal_id}},
                {"$set": {"status": "declined", "decision_rule": "agreed_elsewhere", "updated_at": now_iso}})
        # Liga-Termine (#2194): Einigung in die Historie; mit Regeln schließen die übrigen offenen Vorschläge.
        await league_schedule.after_agreement(db, match, tournament, proposal, me, (acting_reg or {}).get("id"))
        await _tell_schedule(db, match, "accepted", proposal, me, (acting_reg or {}).get("id"), normalized_note)
        return {"ok": True, "status": "accepted", "scheduled_at": scheduled_at, "idempotent_replay": False}
    if body.action == "decline":
        await db.match_schedule_proposals.update_one({"id": proposal_id}, {"$set": {
            "status": "declined",
            "decision_user_id": me["id"],
            "decision_note": normalized_note,
            "updated_at": now_iso,
        }})
        await _status_after_decline(db, match, collection, tournament, stage, now_iso)
        await _tell_schedule(db, match, "declined", proposal, me, (acting_reg or {}).get("id"), normalized_note)
        return {"ok": True, "status": "declined", "idempotent_replay": False}
    if not body.scheduled_at:
        raise HTTPException(status_code=400, detail="Gegenvorschlag braucht Datum und Uhrzeit")
    _refuse_blocked_moment(tournament, body.scheduled_at)
    refuse_past_proposal(body.scheduled_at)
    counter = {
        "id": new_id(),
        "match_id": match_id,
        "match_collection": collection,
        "tournament_id": match.get("tournament_id"),
        "stage_id": match.get("stage_id"),
        "actor_user_id": me["id"],
        "actor_registration_id": acting_reg.get("id") if acting_reg else None,
        "scheduled_at": to_utc_iso(body.scheduled_at),
        "note": normalized_note,
        "status": "pending",
        "kind": "counter",
        "parent_proposal_id": proposal_id,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    if proposal.get("group_id"):
        counter["parent_group_id"] = proposal["group_id"]
    # Wie im Web (#2325): erst der Gegenvorschlag, dann den beantworteten Vorschlag schließen - scheitert das, geht der
    # Gegenvorschlag wieder raus und schon geschlossene sind wieder offen. Das Spiel schreibt erst danach.
    await db.match_schedule_proposals.insert_one(dict(counter))
    closed = {"status": "countered", "decision_user_id": me["id"], "decision_note": normalized_note, "updated_at": now_iso}
    try:
        await db.match_schedule_proposals.update_one({"id": proposal_id}, {"$set": closed})
        if proposal.get("group_id"):
            # Gegenvorschlag aus der App zu einem Termin einer Gruppe: er antwortet auf die ganze Gruppe - sonst bliebe der Rest
            # offen, und die 72-h-Regel setzte trotz Gegenvorschlag den Heimtermin.
            await db.match_schedule_proposals.update_many(
                {"match_id": match_id, "group_id": proposal["group_id"], "status": "pending", "id": {"$ne": proposal_id}},
                {"$set": closed})
    except BaseException:
        await db.match_schedule_proposals.delete_one({"id": counter["id"], "status": "pending"})
        try:
            await db.match_schedule_proposals.update_many(
                {"match_id": match_id, "status": "countered", "decision_user_id": me["id"], "updated_at": now_iso,
                 "$or": [{"id": proposal_id}, *([{"group_id": proposal["group_id"]}] if proposal.get("group_id") else [])]},
                {"$set": {"status": "pending"}, "$unset": {"decision_user_id": "", "decision_note": ""}})
        except Exception:  # noqa: BLE001 - der ursprüngliche Fehler zählt, er geht gleich weiter
            logger.warning("[match] Gegenvorschlag für %s nicht ganz zurückgebaut", _log_safe(match_id), exc_info=True)
        raise
    await _mark_proposed(db, match, collection, tournament)
    counter.pop("_id", None)
    counter.pop("match_collection", None)
    counter["idempotent_replay"] = False
    await _tell_schedule(db, match, "countered", counter, me, counter["actor_registration_id"], normalized_note)
    return counter


@router.get("/{match_id}/chat")
async def list_match_chat(match_id: str, user: dict | None = Depends(get_optional_user)):
    db = get_db()
    match, _collection = await _find_match_any(match_id)
    await _assert_match_visible(match, user)
    messages = await db.match_chat_messages.find(
        {"match_id": match_id},
        {"_id": 0},
    ).sort("created_at", 1).to_list(500)
    viewer_id = (user or {}).get("id")
    messages = [word_filter.public_moderation(m) for m in messages if word_filter.visible_to(m, viewer_id)]
    users = await _public_user_map(list({m.get("user_id") for m in messages if m.get("user_id")}), user)
    # Prestige am Namen (#2755) nach derselben Regel wie das Bild: nur bei gelistetem Profil und am eigenen Konto. Zuschauer
    # bekommen den Autor nach ``_spectator_authors``, ganz ohne Prestige.
    prestige = await prestige_map(db, await listed_accounts(db, users) | ({viewer_id} & set(users)))
    for uid, row in users.items():
        row["prestige"] = prestige.get(uid, 0)
    # Zuschauer (#2697, Regel aus services/profile_avatars.py): vom Autor nur Name und Bild nach ``_spectator_authors``, statt
    # der Kennung des Kontos eine Ersatzkennung je Spiel - Web und App gruppieren damit weiter. Eigene Nachrichten tragen
    # die echte Kennung (so erkennt die App sie) und ``own``; Teilnehmende und Leitung sehen alles wie bisher.
    spectator = not await _involved_in_match(db, match, user)
    shown = await _spectator_authors(db, match, users) if spectator else {}
    for message in messages:
        author_id = message.get("user_id")
        author = users.get(author_id)
        own = bool(viewer_id and author_id == viewer_id)
        message["own"] = own
        if spectator and not own:
            author = shown.get(author_id) or ({"display_name": hidden_person_name(None), "avatar_url": None} if author_id else None)
            message["user_id"] = stand_in_id(f"match:{match.get('id') or match_id}", author_id) if author_id else None
        message["author"] = author
    return messages


async def _spectator_authors(db, match: dict, users: dict[str, dict]) -> dict[str, dict]:
    """Was Zuschauer vom Autor einer Nachricht sehen (#2697) - nie Benutzername-Feld oder Kennung, dieselbe Regel wie auf
    der Teamseite: Bei gelistetem Profil Anzeigename (ohne ihn den Benutzernamen) und Bild. Wer als Einzelanmeldung in
    diesem Spiel steht, mit dem Namen, den die Spielseite ohnehin zeigt, ohne Bild. Alle anderen - auch Mitglieder einer
    Team-Anmeldung und die Leitung - unter ``hidden_person_name`` (#2700: der Benutzername) ohne Bild."""
    from routes.tournament_common import _team_entry

    listed = await listed_accounts(db, users)
    names = await hidden_names(db, users)
    solo: dict[str, str] = {}
    for reg in await _registrations_for_match(match):
        user_id = reg.get("user_id")
        if user_id and not _team_entry(reg):
            # Ohne Namen in der Anmeldung nie der Anzeigename des Kontos (#2700) - dann der Benutzername.
            name = reg.get("display_name") or reg.get("ingame_name") or names.get(user_id)
            if name:
                solo.setdefault(user_id, name)
    shown = {}
    for user_id, author in users.items():
        if user_id in listed:
            shown[user_id] = {"display_name": author.get("display_name") or author.get("username"),
                              "avatar_url": author.get("avatar_url")}
        elif user_id in solo:
            shown[user_id] = {"display_name": solo[user_id], "avatar_url": None}
        else:
            shown[user_id] = {"display_name": names.get(user_id) or hidden_person_name(None), "avatar_url": None}
    return shown


@router.post("/{match_id}/chat")
async def post_match_chat(match_id: str, body: MatchChatCreate, request: Request, me: dict = Depends(get_current_user)):
    db = get_db()
    await moderation_standing.require_chat_allowed(db, me)
    match, collection = await _find_match_any(match_id)
    await _ensure_match_tournament_unlocked(db, match)
    if not await _can_act_for_match(match, me) and not await _squad_player_of_match(db, match, me):
        raise HTTPException(status_code=403, detail="Nur wer im Match spielt oder es leitet, darf im Matchchat schreiben")
    await enforce_rate_limit(
        request,
        "matches:chat:user-match",
        limit=30,
        window_seconds=300,
        subject=f"{me['id']}:{match_id}",
    )
    text = body.message.strip()
    if not text and not body.attachment_ids and not body.sticker_id:
        raise HTTPException(status_code=400, detail="Nachricht darf nicht leer sein")
    from services.chat_attachments import claim_attachments
    from services.stickers import sticker_for_message
    message_id = new_id()
    sticker = await sticker_for_message(db, body.sticker_id, text, body.attachment_ids, me["id"])
    attachments = await claim_attachments(db, me["id"], body.attachment_ids, {
        "type": "match", "match_id": match_id, "message_id": message_id,
    })
    now_iso = now_utc().isoformat()
    doc = {
        "id": message_id,
        "match_id": match_id,
        "tournament_id": match.get("tournament_id"),
        "stage_id": match.get("stage_id"),
        "user_id": me["id"],
        "message": text,
        "attachments": attachments,
        "sticker": sticker,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    verdict = await word_filter.screen_message(db, doc, kind="match", context={"match_id": match_id, "tournament_id": match.get("tournament_id")})
    await db.match_chat_messages.insert_one(doc)
    if verdict != "hold":
        try:
            from services import xp
            await xp.grant(me["id"], "community_chat", doc["id"])
        except Exception as exc:  # noqa: BLE001 - XP hält keine Nachricht auf
            logger.warning("[xp] community_chat für Nachricht %s nicht gutgeschrieben type=%s", doc["id"], type(exc).__name__)
        try:
            await _notify_match_chat_message(db, match, collection, me, doc)
        except Exception:
            logger.warning("[match] Chat-Benachrichtigung zu %s fehlgeschlagen", _log_safe(match_id), exc_info=True)
    try:
        # Über die Warteschlange (#2338): eine Auswertung je Person und Takt, nicht eine volle je Nachricht.
        from services.achievement_queue import request_chat_evaluation
        await request_chat_evaluation(me["id"])
    except Exception:
        logger.warning("[achievements] Chatnachricht in %s nicht vorgemerkt", _log_safe(match_id), exc_info=True)
    doc.pop("_id", None)
    doc["author"] = {
        "id": me.get("id"),
        "username": me.get("username"),
        "display_name": me.get("display_name"),
        "avatar_url": me.get("avatar_url"),
        "prestige": (await prestige_map(db, [me.get("id")])).get(me.get("id"), 0),
    }
    doc["own"] = True
    return doc


@router.post("/{match_id}/result")
async def submit_match_result(match_id: str, body: MatchV2ResultSubmit,
                              force: bool = False,
                              me: dict = Depends(get_current_user)):
    db = get_db()
    match, _collection = await _find_match_any(match_id)
    await _require_result_permission(me, match)
    await _require_undisputed_or_both(me, match)
    await league_permissions.require_no_conflict(db, me, match, action="result", conflict_reason=body.conflict_reason, record=False)
    await _ensure_match_tournament_unlocked(db, match)
    await _ensure_staffel_open(db, match)
    await ensure_tournament_accepts_results(db, match["tournament_id"])
    try:
        async with mutation_lock(db, tournament_write_resource(match["tournament_id"])):
            match, _collection = await _find_match_any(match_id)
            await _ensure_match_tournament_unlocked(db, match)
            await _ensure_staffel_open(db, match)
            await ensure_tournament_accepts_results(db, match["tournament_id"])
            await _require_result_permission(me, match)
            await _require_undisputed_or_both(me, match)
            _require_procedure_result(me, match, body.reason, force)
            await league_permissions.require_no_conflict(db, me, match, action="result", conflict_reason=body.conflict_reason)
            raw_results = [entry.model_dump() for entry in body.results]
            tournament = await db.tournaments.find_one({"id": match["tournament_id"]}, {"_id": 0, "league_context": 1})
            # Liga (#1650): Doppel-Einsatz über Staffeln derselben Season - Prüfen und Schreiben unter der Season-Sperre.
            async with league_games.season_lock(db, tournament):
                return await league_procedures.guard(db, await _submit_staff_result(db, match, body, raw_results, me, force), me)
    except MutationLockBusy:
        raise HTTPException(status_code=409, detail="Eine Turnieraktion wird bereits verarbeitet. Bitte erneut versuchen.")
    except MatchV2ResultError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    except league_games.LeagueGamesError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


async def _submit_staff_result(db, match: dict, body: MatchV2ResultSubmit, raw_results: list[dict], me: dict,
                               force: bool) -> dict:
    """Ergebnis der Turnierleitung schreiben - der Aufrufer hält Turnier- und (bei Liga) Season-Sperre."""
    # Vorfälle (D.5, #1619): Solange ein Vorfall offen ist, trägt auch die Leitung kein Ergebnis ein - erst entscheiden. Ist
    # entschieden, stellt das eingetragene Ergebnis die Serie fest (auch nach einer Wiederholung, die niemand neu gemeldet hat).
    hold = league_incidents.result_block(match)
    if hold and hold["code"] in league_incidents.OPEN_HOLD_CODES:
        raise HTTPException(status_code=409, detail=f"{hold['text']} Bitte zuerst über den Vorfall entscheiden.")
    try:
        # Ergebnisregel übergehen (C.3, #1617): Liga-Leitung mit „Ergebnisse“ und Grund - nie Best of, Pool oder Aufstellung.
        override = await league_result_rules.override_reason(db, me, match, body.rule_override_reason)
    except league_result_rules.RuleProblem as problem:
        raise HTTPException(status_code=problem.status_code, detail=problem.detail) from None
    games, missing, league, lineups = await _staff_games(db, match, body, raw_results, skip_rules=bool(override))
    # Keine Map zählt doppelt (§ 9.4): Eine neu gestartete oder wiederholte Position trägt „wiederholt“ und ihren Vorfall.
    games = league_incidents.mark_replays(match, games)
    saved = league_games.with_series(games, lineups)
    if body.hold:
        # Ergebnis-Fenster (#1156): 10 Sekunden „Rückgängig“, erst danach Baum, TV und Nachrichten.
        # Notausnahme (#2203): Der Grund geht nur mit, wenn die Person wirklich befangen ist.
        conflict = await league_permissions.conflict_of_interest(db, me, match)
        held = await hold_result(db, match, raw_results, actor=me, note=body.note, proof_url=body.proof_url,
                                 force=force, reason=body.reason, games=games, lineups_missing=missing, lineups=lineups,
                                 conflict_reason=(body.conflict_reason or "").strip() if conflict else None)
        if league and saved:
            await league_games.lock_lineup_ids(db, league, saved, league.reg_ids)
            await league_games.log_both_sides_kept(db, league, saved, league.reg_ids, me.get("id"))
        if override and games:
            await _audit_match_action(db, "match.games.rule_override", match, me.get("id"), {"reason": override})
        return held
    ensure_no_hold(match)
    outcome = await submit_v2_result(
        db,
        match,
        raw_results,
        actor_id=me["id"],
        proof_url=body.proof_url,
        note=body.note,
        force=force,
        audit_action="match.result.submit",
        reason=body.reason,
        games=games,
        lineups_missing=missing,
        match_lineups=lineups,
    )
    if match.get("incidents"):
        # Vorfälle (D.5, #1619): Das eingetragene Ergebnis stellt eine entschiedene Serie fest.
        await league_incidents.settle_by_result(db, match["id"], me["id"])
    if games is not None and match.get("games") and not outcome.get("idempotent_replay"):
        # Liga (#1650): Maps der Turnierleitung korrigiert - eigener Eintrag mit Grund im Protokoll.
        await _audit_match_action(db, "match.games.correct", match, me.get("id"), {
            "games": len(games), **({"reason": body.reason.strip()} if (body.reason or "").strip() else {}),
        })
    if league and saved and not outcome.get("idempotent_replay"):
        # Spiel-ID je Season (#2108): erst nach dem Speichern des Ergebnisses festhalten.
        await league_games.lock_lineup_ids(db, league, saved, league.reg_ids)
        await league_games.log_both_sides_kept(db, league, saved, league.reg_ids, me.get("id"))
    if override and games and not outcome.get("idempotent_replay"):
        await _audit_match_action(db, "match.games.rule_override", match, me.get("id"), {"reason": override})
    return outcome


async def _staff_games(db, match: dict, body: MatchV2ResultSubmit,
                       raw_results: list[dict], *, skip_rules: bool = False) -> tuple[list[dict] | None, list[str] | None,
                                                         "league_games.LeagueSetup | None", dict | None]:
    """Liga (#1650): Maps der Turnierleitung prüfen. Ohne Maps bleiben die des Spiels - außer das neue Ergebnis passt
    nicht mehr zu ihnen, dann fallen sie weg (eine Korrektur des Stands ohne Maps). Andere Turniere: nichts. Dazu der
    Liga-Aufbau, damit der Aufrufer nach dem Speichern die Spiel-IDs festhält (#2108), und die Teilnehmerlisten (#2204)."""
    league = await league_games.setup(db, match)
    if not league:
        return None, None, None, None
    normalized = await checked_results(db, match, raw_results)
    if body.games and league.is_series:
        games, lineups, missing = league_games.admin_series(league, [game.model_dump() for game in body.games], body.lineups, normalized,
                                                            skip_rules=skip_rules)
        await league_games.check_double_use(db, league, league_games.with_series(None, lineups), set(league.reg_ids))
        return games, missing, league, lineups
    if body.games:
        games, missing = league_games.admin_games(league, [game.model_dump() for game in body.games], normalized, skip_rules=skip_rules)
        await league_games.check_double_use(db, league, games, set(league.reg_ids))
        return games, missing, league, None
    if match.get("games"):
        try:
            league_games.check_results(league, match["games"], normalized)
        except league_games.LeagueGamesError:
            return [], [], league, ({} if match.get("lineups") else None)
    return None, None, league, None


@router.post("/{match_id}/result/undo")
async def undo_match_result(match_id: str, body: MatchResultUndo | None = None, me: dict = Depends(get_current_user)):
    """„Rückgängig“ (#1156): nur der letzte Eintrag eines Spiels, nur mit Ergebnis-Recht, mit Protokoll. Liegt das
    Ergebnis noch bereit, fällt es weg; ist es schon draußen, nimmt der Server auch das Weiterrücken zurück - oder sagt,
    warum es nicht mehr geht."""
    db = get_db()
    match, _collection = await _find_match_any(match_id)
    await _require_result_permission(me, match)
    conflict_reason = body.conflict_reason if body else None
    await league_permissions.require_no_conflict(db, me, match, action="result_undo", conflict_reason=conflict_reason, record=False)
    await _ensure_match_tournament_unlocked(db, match)
    await _ensure_staffel_open(db, match)
    try:
        async with mutation_lock(db, tournament_write_resource(match["tournament_id"])):
            match, _collection = await _find_match_any(match_id)
            await _ensure_staffel_open(db, match)
            await league_permissions.require_no_conflict(db, me, match, action="result_undo", conflict_reason=conflict_reason)
            return await league_procedures.guard(db, await undo_result(db, match, actor_id=me["id"], hold_id=(body.hold_id if body else None)), me)
    except MutationLockBusy:
        raise HTTPException(status_code=409, detail="Eine Turnieraktion wird bereits verarbeitet. Bitte erneut versuchen.")
    except MatchV2ResultError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/{match_id}")
async def get_match(match_id: str, user: dict | None = Depends(get_optional_user)):
    m, _collection = await _find_match_any(match_id)
    await _assert_match_visible(m, user)
    if await _sees_internal(m, user):
        # Verfahren (E.2, #1619, Nr. 133/137): ungekürzt nur für die nicht befangene Leitung mit „Proteste“ oder „Ergebnisse“.
        return await league_procedures.for_viewer(get_db(), m, user)
    return public_match_view(m, (user or {}).get("id"))


async def _record_plan_change(db, before: dict, after: dict, me: dict, reason: str | None = None) -> None:
    """Termin oder Best of je Spiel von der Turnierleitung geändert (#2201): immer ins Protokoll, mit altem und neuem Wert.
    In Spielwochen erfahren es die Verantwortlichen beider Seiten; sonst plant die Leitung am Stück um, dort keine Nachricht."""
    changes = {}
    if _moment(before.get("scheduled_at")) != _moment(after.get("scheduled_at")):
        changes["scheduled_at"] = {"from": before.get("scheduled_at"), "to": after.get("scheduled_at")}
    if before.get("best_of") != after.get("best_of"):
        changes["best_of"] = {"from": before.get("best_of"), "to": after.get("best_of")}
    if not changes:
        return
    await _audit_match_action(db, "match.plan.change", after, me.get("id"),
                              {"changes": changes, **({"reason": reason} if reason else {})})
    from services.matchday_schedule import plays_in_matchdays

    tournament = await db.tournaments.find_one({"id": after.get("tournament_id")}, {"_id": 0, "creation_key": 0, "billing": 0})
    stage = await db.tournament_stages.find_one({"id": after.get("stage_id")}, {"_id": 0}) if after.get("stage_id") else None
    if not plays_in_matchdays(tournament or {}, stage):
        return
    try:
        await notify_lead_plan_change(db, after, changes, actor_id=me.get("id"), token=str(after.get("updated_at")))
    except Exception:  # noqa: BLE001 - die Änderung ist schon gespeichert
        logger.warning("[match] Nachricht zur Planänderung für %s nicht verschickt", _log_safe(after.get("id")), exc_info=True)


@router.put("/{match_id}")
@router.patch("/{match_id}")
async def update_match(match_id: str, body: MatchUpdate, me: dict = Depends(get_current_user),
                       _mutation: None = Depends(_serialized_match_write)):
    db = get_db()
    # Canonical, engine-aware update: multi-slot (v2) matches are updated in place
    # for operational fields; scores/winners for v2 are set via POST /{id}/result.
    v2_collection = getattr(db, "matches_v2", None)
    v2_match = await v2_collection.find_one({"id": match_id}, {"_id": 0}) if v2_collection is not None else None
    if v2_match:
        await _ensure_match_tournament_unlocked(db, v2_match)
        await _ensure_staffel_open(db, v2_match)
        await require_tournament_staff_permission(
            me, v2_match["tournament_id"], CHECKIN_STAFF_ROLES, "match", match_id, capability="matches"
        )
        nullable_fields = {"scheduled_at", "station_id", "admin_note", "map", "best_of", "duration_minutes"}
        raw = body.model_dump(exclude_unset=True)
        # Termin des eigenen Spiels (#2203): setzt eine zweite Person, der Superadmin nur als Notausnahme mit Grund.
        await league_permissions.require_no_conflict(db, me, v2_match, action="match_plan", conflict_reason=raw.pop("conflict_reason", None))
        # Grund zum Termin (#2194): in Historie und Protokoll, nie am Spiel selbst.
        schedule_reason = " ".join(str(raw.pop("schedule_reason", None) or "").split()) or None
        for result_field in ("score_a", "score_b", "winner_id"):
            raw.pop(result_field, None)
        updates = {k: v for k, v in raw.items() if v is not None or k in nullable_fields}
        if "scheduled_at" in updates:
            updates["scheduled_at"] = to_utc_iso(updates["scheduled_at"])
            # Von der Turnierleitung gesetzt: gilt, bis sie es ändert - der Spieltag-Lauf fasst es nicht an (#235).
            # Leer gesetzt heißt: die Regel gilt wieder.
            updates["schedule_source"] = "manual" if updates["scheduled_at"] else None
        if updates.get("scheduled_at") and v2_match.get("status") in {"pending", "ready", "preview"} and "status" not in updates:
            updates["status"] = "scheduled"
        ensure_plan_keeps_result_state(v2_match, updates)
        new_station = updates.get("station_id") if updates.get("station_id") != v2_match.get("station_id") else None
        if new_station:
            await ensure_station_open(db, new_station)
        await ensure_station_slot_available(db, v2_match, updates, "matches_v2")
        if updates and all(v2_match.get(key) == value for key, value in updates.items()):
            # Auch die Wiederholung zeigt Verfahren nur, soweit diese Person sie sehen darf (#1619, Nr. 133/137).
            return {**await league_procedures.for_viewer(db, v2_match, me), "idempotent_replay": True}
        updates["updated_at"] = now_utc().isoformat()
        change: dict = {"$set": updates}
        # Ein Aufruf (#1122) endet, wenn das Spiel losgeht, entschieden wird oder an eine andere Station wandert.
        status_moved = "status" in updates and updates["status"] not in CALL_OPEN_STATUSES
        station_moved = "station_id" in updates and updates["station_id"] != v2_match.get("station_id")
        if v2_match.get("called_at") and (status_moved or station_moved):
            change["$unset"] = {"called_at": ""}
        if "scheduled_at" in updates and _moment(updates["scheduled_at"]) != _moment(v2_match.get("scheduled_at")):
            # Liga-Check-in (D.2, #1652): eine Verlängerung der Leitung gehört zum alten Fenster - der neue Termin bringt sein eigenes;
            # die Termin-Revision steigt (Codex zu D.3, #1618), auch zurück auf den alten Termin.
            tournament_scope = await db.tournaments.find_one({"id": v2_match["tournament_id"]},
                                                             {"_id": 0, "league_context": 1, "checkin_rules": 1})
            change = checkin_rules.new_time_change(tournament_scope, change)
        before = await db.matches_v2.find_one_and_update({"id": match_id}, change, projection={"_id": 0},
                                                         return_document=ReturnDocument.BEFORE) or v2_match
        if new_station and not await station_open_for_matches(db, new_station):
            # Die Station wurde zwischen Prüfung und Schreiben gelöscht (Codex zu #1611): exakt zurück auf den Stand vor
            # dem Schreiben (auch ein entferntes „aufgerufen um“) - nur, wenn das Spiel noch so dasteht wie geschrieben.
            # Auch die Termin-Revision (Codex-Nachprüfung zu D.3): sonst wären Check-ins und Veto ungültig, obwohl der Termin blieb.
            rollback = undo_revision(before, change, restore_change(before, [*updates, *change.get("$unset", {})]))
            back = await db.matches_v2.update_one(written_state(match_id, change), rollback)
            if not back.matched_count:
                logger.warning("[match] %s an gelöschter Station %s, inzwischen fremd geändert - nicht zurückgesetzt",
                               _log_safe(match_id), _log_safe(new_station))
            raise HTTPException(status_code=409, detail=STATION_GONE)
        if station_moved and v2_match.get("station_id"):
            # Umlegen (#1160): die alte Station gibt das Spiel ab - eine defekte bleibt defekt, sonst ist sie frei.
            old = await db.stations.find_one({"id": v2_match["station_id"], "current_match_id": match_id}, {"_id": 0, "status": 1})
            if old:
                await db.stations.update_one({"id": v2_match["station_id"]}, {
                    "$set": {"current_match_id": None, "current_match_type": None, "updated_at": updates["updated_at"],
                             **({} if old.get("status") == "broken" else {"status": "free"})},
                    "$unset": {"called_at": ""}})
        updated = await db.matches_v2.find_one({"id": match_id}, {"_id": 0})
        if "$unset" in change or ("status" in updates and updates["status"] != v2_match.get("status")):
            # Aufruf vorbei oder Stand geändert: der Lauf ist womöglich wieder umbaubar oder entschieden - die
            # Lauf-Umbau-Auswertung läuft erneut, auch nach aufgegebener Warteschlange (#2033). Die Turnier-Sperre
            # hält schon ``_serialized_match_write``; sie ist nicht wiedereintrittsfähig, also direkt auswerten.
            from services.heat_rebuild import evaluate_after_write
            await evaluate_after_write(db, v2_match.get("tournament_id"), actor_id=me.get("id"), trigger="match_update")
        await _record_plan_change(db, before, updated, me, schedule_reason)
        await league_schedule.lead_changed(db, before, updated, me, schedule_reason)
        return {**await league_procedures.for_viewer(db, updated, me), "idempotent_replay": False}
    raise HTTPException(status_code=404, detail="Match nicht gefunden")


def _latest_own_lineup(match: dict, registration_id: str) -> list[str] | None:
    """Die Teilnehmerliste der letzten eigenen Meldung (#2204)."""
    own = [report for report in match.get("reports") or [] if report.get("registration_id") == registration_id]
    return (own[-1].get("lineup") or None) if own else None


def _latest_own_games(match: dict, registration_id: str) -> list[dict] | None:
    """Die Maps der letzten eigenen Meldung - eine gleiche Meldung mit anderen Maps ist keine Wiederholung (#1650)."""
    own = [report for report in match.get("reports") or [] if report.get("registration_id") == registration_id]
    return (own[-1].get("games") or None) if own else None


async def _report_v2(db, match: dict, body: MatchScoreReport, me: dict, tournament: dict | None = None,
                     stage: dict | None = None) -> dict:
    """Take one participant's view of a graph match result.

    Nothing is decided by a single report. Only when two different participants
    submit the same ranking does the result get written - the same rule the
    classic flow follows, so a player cannot rank themselves into the next
    round on their own.
    """
    if not body.results:
        raise HTTPException(
            status_code=422,
            detail="Für dieses Match wird eine Platzierungsliste gemeldet, keine zwei Punktstände.",
        )
    my_registration = await _acting_registration_for_match(match, me)
    if not my_registration:
        raise HTTPException(status_code=403, detail="Nicht Teilnehmer dieses Matches")
    status = str(match.get("status") or "")
    if isinstance(match.get("pending_result"), dict):
        raise HTTPException(status_code=409, detail="Die Turnierleitung trägt gerade das Ergebnis ein.")
    if status == "disputed":
        raise HTTPException(status_code=409, detail="Dieses Spiel ist in Klärung – die Turnierleitung entscheidet.")
    if status in REPORT_CLOSED_STATUSES:
        raise HTTPException(status_code=409, detail="Dieses Spiel ist schon entschieden.")
    if match.get("incidents"):
        # Vorfälle (D.5, #1619): Wird eine Map neu gestartet oder wiederholt, beschreiben frühere Meldungen die ungültige Austragung -
        # für Vergleich, Wiederholung derselben Meldung und Bestätigung zählt nur, was danach gemeldet wurde.
        match = {**match, "reports": league_incidents.current_reports(match)}
    # Liga-Check-in (D.2, #1652): mit Check-in-Regeln melden die Captains erst, wenn beide Seiten für diesen Termin eingecheckt
    # sind und keine Regelfassung offen ist - der Satz sagt, wer fehlt. Die Leitung trägt über /result weiter ohne Check-in ein.
    checkin_sides = None
    if match_flow.rules_of(tournament):
        checkin_sides = await match_flow.sides(db, match, tournament)
        refusal = match_flow.report_refusal(match, tournament, own_id=my_registration["id"], names=checkin_sides.names,
                                            consent=checkin_sides.consent)
        if refusal:
            raise HTTPException(status_code=409, detail=refusal)

    # Jede Meldung wird geprüft wie ein Ergebnis der Turnierleitung: alle Teilnehmer genau einmal, Plätze passend
    # zum Spielstand. So vergleicht der Server zwei Meldungen inhaltlich - nicht nur ihre Schreibweise.
    try:
        results = public_report_results(await checked_results(db, match, [entry.model_dump(exclude_none=True) for entry in body.results]))
    except MatchV2ResultError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    # Liga (docs/LIGA.md, #1650): Maps, Sieger und die eigene Aufstellung je Map - ohne Maps nur als Bestätigung.
    league = await league_games.setup(db, match, tournament, stage)
    games = lineup = None
    if league and match.get("incidents"):
        # Vorfälle (D.5, #1619): Mit „Serie pausiert“ beginnt keine weitere Map, solange eine in Klärung ist.
        paused = league_incidents.report_refusal(match, (await league_incidents.settings_for(db, tournament))["clarification_mode"],
                                                 [game.position for game in body.games or []])
        if paused:
            raise HTTPException(status_code=409, detail=paused)
    if league:
        try:
            games, lineup = await league_games.prepare_report(
                db, league, [game.model_dump() for game in body.games or []], my_registration["id"], results, body.lineup,
                photo_id=body.photo_id)
        except league_games.LeagueGamesError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail)
    if is_duplicate_report(match, me["id"], results) and (
            not league or (_latest_own_games(match, my_registration["id"]) == games and _latest_own_lineup(match, my_registration["id"]) == lineup)):
        match.pop("_id", None)
        match["idempotent_replay"] = True
        return match

    # Foto vom Ergebnis (#1157): das eigene, eben hochgeladene Foto dieses Spiels gehört jetzt zur Meldung.
    photo = await claim_proof(db, body.photo_id, owner_id=me["id"], match_id=match["id"], kind="report")
    entry = report_entry(me["id"], my_registration["id"], results, proof_url=body.screenshot_url, note=body.note,
                         photo_id=(photo or {}).get("id"))
    if games:
        entry["games"] = games
        # Der Regelstand, mit dem geprüft wurde (C.3): Bestätigungen richten sich nach ihm, nicht nach einer späteren Regel.
        entry[league_result_rules.SNAPSHOT_KEY] = league.rule_snapshot()
    if lineup:
        entry["lineup"] = lineup
    if checkin_sides is not None:
        # Fehlte nur der Start-Klick, setzt die erste gültige Meldung den Start nach - einmal (D.2, #1652).
        await match_flow.start_by_report(db, match, tournament, user=me, registration_id=my_registration["id"])
    await getattr(db, "matches_v2").update_one(
        {"id": match["id"]},
        {"$push": {"reports": entry}, "$set": {"updated_at": now_utc().isoformat()}},
    )
    if league:
        await league_games.remember_pool(db, league)
        await league_games.refresh_lineup_index(db, match["id"])
        # Spiel-ID je Season (#2108): erst nach dem Speichern der Meldung festhalten.
        await league_games.lock_lineup_ids(db, league, league_games.with_series(games, {my_registration["id"]: lineup} if lineup else None), {my_registration["id"]})
    await _audit_match_action(db, "match.games.report" if games else "match.result.report", match, me.get("id"), {
        "result_count": len(results), **({"games": len(games)} if games else {}),
    })

    stored = await getattr(db, "matches_v2").find_one({"id": match["id"]}, {"_id": 0}) or match
    # Vorfälle (D.5, #1619): Solange einer offen ist oder die Serie noch festgestellt werden muss, ruht das Bestätigen - die
    # Meldung ist gespeichert, gültig wird nichts. Meldungen von vor einem Neustart oder einer Wiederholung zählen nicht mehr.
    current = league_incidents.current_reports(stored)
    agreed = report_consensus(current)
    hold = league_incidents.result_block(stored) if league else None
    if not agreed or hold:
        conflict = reports_conflict(current)
        # Wer gemeldet hat, sieht auf der Seite, wie es weitergeht; die anderen bekommen eine Nachricht (#1132).
        try:
            if conflict:
                await notify_report_conflict(db, stored, my_registration["id"], me.get("id"))
            elif not agreed:
                await notify_result_reported(db, stored, entry, me.get("id"))
        except Exception as exc:  # noqa: BLE001 - eine Nachricht hält keine Meldung auf
            logger.warning("Report notification failed for match=%s type=%s", _log_safe(match.get("id")), type(exc).__name__)
        return _awaiting(stored, "conflict" if conflict else "clarification" if hold else "waiting", (hold or {}).get("text"))
    try:
        return await _confirm_agreed_result(db, stored, league, agreed, actor_id=me["id"], proof_url=body.screenshot_url, note=body.note)
    except league_incidents.IncidentProblem as problem:
        # Die Meldungen passen nicht zur Entscheidung über einen Vorfall: Das Ergebnis trägt die Leitung ein.
        return _awaiting(stored, "clarification", problem.detail)


def _awaiting(stored: dict, status: str, hold: str | None = None) -> dict:
    """Die Antwort auf eine Meldung, die noch kein Ergebnis ist: ``report_status`` ``waiting`` | ``conflict`` | ``clarification``."""
    stored["idempotent_replay"] = False
    stored["awaiting_confirmation"] = True
    stored["report_status"] = status
    if hold:
        stored["result_hold"] = hold
    return stored


async def _confirm_agreed_result(db, stored: dict, league, agreed: list[dict], *, actor_id: str, proof_url: str | None = None,
                                 note: str | None = None) -> dict:
    """Zwei übereinstimmende Meldungen werden zum Ergebnis - beim Bestätigen und, wenn das Bestätigen wegen eines Vorfalls geruht
    hat, sobald nichts mehr dagegen steht (``league_incident_routes``). Der Aufrufer hält Turnier- und Season-Sperre."""
    reports = league_incidents.current_reports(stored)
    final_games, missing = (league_games.consensus_games(reports, league.reg_ids) if league
                            else (None, []))
    final_lineups = None
    if league and league.is_series and final_games is not None:
        final_lineups, missing = league_games.consensus_lineups(reports, league.reg_ids)
    if league and league.solo and final_games is not None:
        # Solo (#1629, P3, S8): Fehlt einer Seite die Aufstellung (Bestätigung aus der App), ist es die Person selbst - nur, wenn sie
        # spielen darf (``person_lineups``); sonst bleibt die Seite in ``missing`` und die Leitung hört davon (``tell_missing_lineups``).
        final_games, final_lineups, missing = league_games.with_people_lineups(league.person_lineups(), final_games, final_lineups,
                                                                               league.reg_ids)
    if league and final_games is not None and stored.get("incidents"):
        # Vorfälle (D.5): je Position genau eine geltende Austragung - wiederholt, zugesprochen oder nicht gezählt.
        final_games, agreed = await league_incidents.finalize(db, stored, final_games, agreed)
        if not league.is_series:
            missing = league_games.missing_lineups(final_games, league.reg_ids)
    try:
        outcome = await submit_v2_result(
            db,
            stored,
            agreed,
            actor_id=actor_id,
            proof_url=proof_url,
            note=note,
            force=False,
            audit_action="match.result.auto_resolution",
            games=final_games,
            lineups_missing=missing if final_games is not None else None,
            match_lineups=final_lineups,
        )
    except MatchV2ResultError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if missing and final_games is not None:
        # Bestätigt ohne Aufstellung (App): die Seite trägt sie im Web nach (Schritt 7 in docs/LIGA.md).
        await league_games.tell_missing_lineups(db, outcome.get("match") or stored, missing)
    confirmed = outcome.get("match") or stored
    confirmed["idempotent_replay"] = bool(outcome.get("idempotent_replay"))
    confirmed["awaiting_confirmation"] = False
    return confirmed


@router.post("/{match_id}/report")
async def report_score(match_id: str, body: MatchScoreReport, me: dict = Depends(get_current_user),
                       _mutation: None = Depends(_serialized_match_write)):
    db = get_db()
    m, collection = await _find_match_any(match_id)
    await _ensure_match_tournament_unlocked(db, m)
    await _ensure_staffel_open(db, m)
    await ensure_tournament_accepts_results(db, m["tournament_id"])
    tournament = await db.tournaments.find_one({"id": m.get("tournament_id")}, {"_id": 0})
    stage = await db.tournament_stages.find_one({"id": m.get("stage_id")}, {"_id": 0}) if m.get("stage_id") else None
    policy = _match_policy(m, tournament, stage)
    if not _players_can_report(policy):
        raise HTTPException(status_code=403, detail="Ergebnisse werden für dieses Match durch die Turnierleitung eingetragen")
    try:
        # Liga (#1650): Doppel-Einsatz über Staffeln derselben Season - nach der Turnier-Sperre die Season-Sperre.
        async with league_games.season_lock(db, tournament):
            # Die Antwort trägt das ganze Spiel: Verfahren darin nur, soweit diese Person sie sehen darf (E.2, #1619, Nr. 133/137),
            # Vorfälle nie roh (D.5) - die Seite liest ihre gefilterte Sicht im Block ``league`` der Matchseite.
            return league_incidents.without_incidents(
                await league_procedures.guard(db, await _report_v2(db, m, body, me, tournament, stage), me))
    except MutationLockBusy:
        raise HTTPException(status_code=409, detail="Eine Turnieraktion wird bereits verarbeitet. Bitte erneut versuchen.")


@router.put("/{match_id}/lineups")
async def amend_lineups(match_id: str, body: MatchLineupAmend, me: dict = Depends(get_current_user),
                        _mutation: None = Depends(_serialized_match_write)):
    """Aufstellung oder Teilnehmerliste nachtragen (Liga, #1650, #2204): Captain oder Vertreter der eigenen Seite bis
    ``lineup_amend_hours`` nach dem Ergebnis; die Turnierleitung jederzeit für eine genannte Seite, mit Grund."""
    db = get_db()
    match, _collection = await _find_match_any(match_id)
    await _ensure_match_tournament_unlocked(db, match)
    await _ensure_staffel_open(db, match)
    league = await league_games.setup(db, match)
    if not league:
        raise HTTPException(status_code=404, detail="Aufstellungen gibt es nur bei Liga-Spielen.")
    staff = bool(body.registration_id) and await has_match_result_permission(me, match)
    acting = None if staff else await _acting_registration_for_match(match, me)
    if not staff and not acting:
        raise HTTPException(status_code=403, detail="Die Aufstellung tragen Captain und Vertreter der eigenen Seite nach.")
    if staff:
        # Als Leitung ist es eine Korrektur des Spiels (#2203): die eigene Seite trägt ohne ``registration_id`` nach.
        await league_permissions.require_no_conflict(db, me, match, action="lineups", conflict_reason=body.conflict_reason)
    side_id = body.registration_id if staff else acting["id"]
    try:
        async with league_games.season_lock(db, league.tournament):
            if league.is_series:
                updated = await league_games.amend_participants(
                    db, league, body.lineup, registration_id=side_id, actor_id=me["id"], staff=staff, reason=body.reason)
            else:
                updated = await league_games.amend_lineups(
                    db, league, [game.model_dump() for game in body.games or []],
                    registration_id=side_id, actor_id=me["id"], staff=staff, reason=body.reason,
                )
    except league_games.LeagueGamesError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)
    except MutationLockBusy:
        raise HTTPException(status_code=409, detail="Eine Turnieraktion wird bereits verarbeitet. Bitte erneut versuchen.")
    # Die Antwort ist das ganze Spiel: Verfahren nur, soweit diese Person sie sehen darf (E.2, #1619), Vorfälle nie roh (D.5).
    return {**league_incidents.without_incidents(await league_procedures.for_viewer(db, updated, me)), "idempotent_replay": False}


@router.post("/{match_id}/dispute")
async def dispute(match_id: str, body: MatchDispute, me: dict = Depends(get_current_user),
                  _mutation: None = Depends(_serialized_match_write)):
    db = get_db()
    # Engine-unabhaengig: ein Einspruch muss in beiden Speichern moeglich sein,
    # sonst kann ein Turnier im Graph-System nicht vollstaendig gespielt werden.
    m, collection = await _find_match_any(match_id)
    await _ensure_match_tournament_unlocked(db, m)
    await _ensure_staffel_open(db, m)
    acting_reg = await _acting_registration_for_match(m, me)
    if not acting_reg and not await leads_tournament(me, m.get("tournament_id"), "disputes"):
        raise HTTPException(status_code=403, detail="Nicht Teilnehmer dieses Matches")
    reason = body.reason.strip()
    # Ein beendetes Liga-Verfahren (zurückgezogen, entschieden) ist keine Wiederholung derselben Meldung mehr.
    pending = [row for row in m.get("disputes") or []
               if not (league_procedures.is_procedure(row) and league_procedures.state_of(row) != league_procedures.OPEN)]
    if is_duplicate_dispute({"disputes": pending}, me["id"], reason):
        m.pop("_id", None)
        # Auch die Wiederholung zeigt fremde Verfahren nur gekürzt (#1619, Nr. 133).
        return {**league_incidents.without_incidents(await league_procedures.for_viewer(db, m, me)), "idempotent_replay": True}
    # Liga-Staffel (#1619, E.2): derselbe Endpunkt schreibt ein Verfahren mit ``id`` und ``kind`` - Beanstandung vor, Protest nach
    # der Bestätigung. Turniere laufen darunter unverändert weiter.
    league = await league_procedures.context(db, m) if collection == "matches_v2" else None
    if league is not None:
        stage = await db.tournament_stages.find_one({"id": m.get("stage_id")}, {"_id": 0, "creation_key": 0})
        try:
            opened = await league_procedures.submit(
                db, m, league, user=me, registration_id=(acting_reg or {}).get("id"), reason=reason, reason_key=body.reason_key,
                category=body.category, claimed=body.claimed, notified_immediately=body.notified_immediately,
                incident_id=body.incident_id, photo_id=body.photo_id, stage=stage)
        except league_procedures.ProcedureProblem as problem:
            raise HTTPException(status_code=problem.status_code, detail=problem.detail) from None
        try:
            from badges import on_dispute_opened
            await on_dispute_opened(me["id"], match_id=match_id)
        except Exception:
            logger.warning("[achievements] Dispute in %s nicht ausgewertet", _log_safe(match_id), exc_info=True)
        viewer = await league_procedures.viewer_for(db, opened["match"], me)
        return {**league_incidents.without_incidents(league_procedures.strip_rows(opened["match"], viewer)), "idempotent_replay": False,
                "procedure_id": opened["entry"]["id"]}
    if not reason:
        raise HTTPException(status_code=422, detail="Bitte kurz beschreiben, was nicht stimmt.")
    # „Problem melden“ (#1158): ein Grund zum Antippen - ohne Angabe „Sonstiges“.
    category = (body.category or "other").strip()
    if category not in DISPUTE_CATEGORIES:
        raise HTTPException(status_code=422, detail="Bitte einen Grund wählen: Falsches Ergebnis, Regelverstoß, Technik oder Sonstiges.")
    # Wer bis wann (#1134): vor dem Ergebnis immer, danach 30 Minuten - und nur, bis das nächste Spiel des Siegers
    # beginnt. Die Turnierleitung korrigiert ohnehin direkt.
    if acting_reg and not (await dispute_window(db, m))["open"]:
        raise HTTPException(status_code=409, detail=DISPUTE_CLOSED_DETAIL)
    photo = await claim_proof(db, body.photo_id, owner_id=me["id"], match_id=match_id, kind="dispute")
    entry = {**dispute_entry(me["id"], reason, category=category, photo_id=(photo or {}).get("id")),
             **({"registration_id": acting_reg["id"]} if acting_reg else {})}
    change = {"status": "disputed", "updated_at": now_utc().isoformat()}
    # Für „Ergebnis bleibt“ (#1158): in welchem Stand das Spiel vor dem Dispute war.
    if str(m.get("status") or "") != "disputed":
        change["status_before_dispute"] = m.get("status") or "pending"
    await getattr(db, collection).update_one({"id": match_id}, {
        "$push": {"disputes": entry},
        "$set": change,
    })
    await _audit_match_action(db, "match.dispute.open", m, me.get("id"), {
        "reason_length": len((body.reason or "").strip()),
    })
    m = await getattr(db, collection).find_one({"id": match_id}, {"_id": 0})
    # Die Turnierleitung erfährt sofort davon, die anderen Spieler des Spiels auch (#1134) - niemand sonst.
    try:
        await notify_dispute_opened(db, m, entry, me.get("id"), (acting_reg or {}).get("id"))
    except Exception as exc:  # noqa: BLE001 - eine Nachricht hält keinen Dispute auf
        logger.warning("Dispute notification failed for match=%s type=%s", _log_safe(match_id), type(exc).__name__)
    # Phase B v4.1: trigger negative achievement for the user who disputed
    try:
        from badges import on_dispute_opened
        await on_dispute_opened(me["id"], match_id=match_id)
    except Exception:
        logger.warning("[achievements] Dispute in %s nicht ausgewertet", _log_safe(match_id), exc_info=True)
    m["idempotent_replay"] = False
    # Vorfälle (D.5, #1619) gehören nie roh in eine Antwort - die Seite liest sie gefiltert im Block ``league`` der Matchseite.
    return league_incidents.without_incidents(m)


@router.post("/{match_id}/dispute/decision")
async def decide_dispute(match_id: str, body: MatchDisputeDecision, me: dict = Depends(get_current_user),
                         _mutation: None = Depends(_serialized_match_write)):
    """Die Turnierleitung entscheidet mit einem Tipp (#1158): „Ergebnis bleibt“ (ohne Ergebnis: weiter wie bisher).
    „Ergebnis ändern“ läuft über das Ergebnis-Fenster - eine Korrektur mit Grund, die den Dispute ebenfalls schließt.
    Entscheiden darf, wer Ergebnisse eintragen darf; beide Seiten bekommen die Entscheidung."""
    db = get_db()
    m, collection = await _find_match_any(match_id)
    await _require_result_permission(me, m, capability="disputes")
    await league_permissions.require_no_conflict(db, me, m, action="dispute_decision", conflict_reason=body.conflict_reason)
    await _ensure_match_tournament_unlocked(db, m)
    await _ensure_staffel_open(db, m)
    pending = league_procedures.open_rows(m)
    if pending:
        # Liga (#1619, E.2): je Verfahren eine Entscheidung mit Pflichtbegründung - derselbe Weg wie ``/procedures/{id}/decision``.
        target = next((row for row in pending if row["id"] == body.procedure_id), pending[0] if len(pending) == 1 else None)
        if target is None:
            raise HTTPException(status_code=409, detail="Zu diesem Spiel laufen mehrere Verfahren. Bitte je Verfahren entscheiden.")
        if league_procedures.decided_by(target) == me.get("id"):
            raise HTTPException(status_code=403, detail=league_permissions.OWN_DECISION_DETAIL)
        league = await league_procedures.context(db, m)
        try:
            decided = await league_procedures.decide_keep(db, m, league, target["id"], user=me, note=body.note or "")
        except league_procedures.ProcedureProblem as problem:
            raise HTTPException(status_code=problem.status_code, detail=problem.detail) from None
        return {"ok": True, "decision": "keep", "status": decided.get("status"), "procedure_id": target["id"]}
    if str(m.get("status") or "") != "disputed":
        raise HTTPException(status_code=409, detail="Zu diesem Spiel ist kein Dispute offen.")
    now_iso = now_utc().isoformat()
    note = (body.note or "").strip() or None
    previous = str(m.get("status_before_dispute") or "")
    if previous not in {"completed", "forfeit", "pending", "ready", "scheduled", "in_progress", "running", "waiting_result"}:
        previous = ("forfeit" if m.get("forfeit_registration_id") else "completed") if m.get("results") else (
            "waiting_result" if m.get("started_at") else "ready")
    disputes = [
        {**row, "resolved_at": row.get("resolved_at") or now_iso, "resolved_by": row.get("resolved_by") or me["id"],
         **({} if row.get("resolved_at") else {"decision": "keep", **({"decision_note": note} if note else {})})}
        for row in m.get("disputes") or [] if isinstance(row, dict)
    ]
    await getattr(db, collection).update_one({"id": match_id}, {
        "$set": {"status": previous, "disputes": disputes, "dispute_resolved_at": now_iso, "dispute_resolved_by": me["id"],
                 "updated_at": now_iso},
        "$unset": {"status_before_dispute": ""},
    })
    await _audit_match_action(db, "match.dispute.keep", m, me.get("id"), {"status": previous, **({"note": note} if note else {})})
    decided = await getattr(db, collection).find_one({"id": match_id}, {"_id": 0}) or m
    try:
        await notify_dispute_kept(db, decided, note, me.get("id"), now_iso)
    except Exception as exc:  # noqa: BLE001 - eine Nachricht hält keine Entscheidung auf
        logger.warning("Dispute decision notification failed for match=%s type=%s", _log_safe(match_id), type(exc).__name__)
    return {"ok": True, "decision": "keep", "status": previous}


async def _forfeit_v2(db, match: dict, body: dict, me: dict, force: bool) -> dict:
    """Record a walkover on a graph match.

    Which participant gave up can be stated directly, or derived when only the
    survivor is named and the match has exactly two sides - that keeps the call
    identical to the classic one for the common duel case.
    """
    try:
        note = validate_forfeit_note(body.get("note") or body.get("reason"))
        forfeiting = (body.get("forfeit_registration_id") or "").strip()
        if not forfeiting:
            survivor = (body.get("winner_id") or "").strip()
            others = [item for item in _registration_ids_for_match(match) if item != survivor]
            if not survivor or len(others) != 1:
                raise MatchV2ResultError(
                    "Bitte forfeit_registration_id angeben - bei mehr als zwei Teilnehmern "
                    "lässt sich der Aufgebende nicht aus dem Sieger ableiten."
                )
            forfeiting = others[0]
        results_for_forfeit(match, forfeiting)
        ensure_no_hold(match)
    except MatchV2ResultError as exc:
        raise HTTPException(status_code=exc.status_code if exc.status_code == 409 else 422, detail=str(exc))
    # Die Wertung samt Eintrag „nicht erschienen“ (walkover) - derselbe Weg wie das Ergebnis-Fenster (#1156).
    try:
        return await apply_forfeit(db, match, forfeiting, note=note, actor_id=me["id"], force=force)
    except MatchV2ResultError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))


@router.post("/{match_id}/forfeit")
async def forfeit(match_id: str, body: dict, me: dict = Depends(get_current_user),
                  force: bool = False,
                  _mutation: None = Depends(_serialized_match_write)):
    """Admin forfeit - winner_id is the surviving participant.

    P0 — Penalty Transparency: a justification note (≥5 chars) is mandatory and
    will be visible to the affected player in /api/penalties/me.

    Graph matches take the same route: there the walkover is expressed as an
    ordinary ranking with the forfeiting participant last, so advancement,
    standings and exports need no special case for it.
    """
    db = get_db()
    m, collection = await _find_match_any(match_id)
    await _require_result_permission(me, m)
    await league_permissions.require_no_conflict(db, me, m, action="forfeit", conflict_reason=body.get("conflict_reason"))
    # Vorfälle (D.5, #1619, Nr. 146): Solange ein Vorfall offen ist, wird nicht kampflos gewertet - erst entscheiden oder schließen.
    blocked = league_incidents.forfeit_refusal(m)
    if blocked:
        raise HTTPException(status_code=409, detail=blocked)
    await _ensure_match_tournament_unlocked(db, m)
    await _ensure_staffel_open(db, m)
    await ensure_tournament_accepts_results(db, m["tournament_id"])
    return await league_procedures.guard(db, await _forfeit_v2(db, m, body, me, force), me)
