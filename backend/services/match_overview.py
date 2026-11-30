"""Compact, permission-aware match lists for web and mobile dashboards."""
from __future__ import annotations

from datetime import datetime, timezone

from services.competition_read import load_match_call_fields, load_match_reports, load_matches_by_query
from services.match_audience import acting_registration_ids as acting_ids_for
from services.station_labels import attach_station_info
from services.league_scope import NOT_LEAGUE
from services.tournament_permissions import RESULT_STAFF_ROLES, is_global_tournament_staff
from services.tournament_rules import match_policy, players_can_report
from services.v2_match_flows import REPORT_CLOSED_STATUSES, report_state


# Ein Spiel in Klärung (#1134) bleibt in beiden Listen: bei der Turnierleitung ganz oben, beim Spieler mit „In Klärung“.
OPEN_MATCH_STATUSES = {"ready", "scheduled", "in_progress", "waiting_result", "disputed"}
ACTIVE_REGISTRATION_STATUSES = {"registered", "approved", "checked_in"}
ACTIVE_OPERATION_TOURNAMENT_STATUSES = {"check_in", "live", "paused"}
MATCH_STATUS_PRIORITY = {
    "disputed": -1,
    "in_progress": 0,
    "waiting_result": 1,
    "ready": 2,
    "scheduled": 3,
}


def match_registration_ids(match: dict) -> list[str]:
    ids: list[str] = []
    for key in ("participant_a_id", "participant_b_id"):
        if match.get(key):
            ids.append(match[key])
    ids.extend(
        slot["registration_id"]
        for slot in match.get("slots") or []
        if slot.get("registration_id")
    )
    return list(dict.fromkeys(ids))


def match_overview_sort_key(match: dict) -> tuple:
    status_priority = MATCH_STATUS_PRIORITY.get(str(match.get("status") or ""), 9)
    scheduled = match.get("scheduled_at")
    parsed = datetime.max.replace(tzinfo=timezone.utc)
    if scheduled:
        try:
            parsed = datetime.fromisoformat(str(scheduled).replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            parsed = parsed.astimezone(timezone.utc)
        except (TypeError, ValueError):
            parsed = datetime.max.replace(tzinfo=timezone.utc)
    return (
        status_priority,
        parsed,
        int(match.get("round") or match.get("matchday_number") or 9999),
        str(match.get("match_key") or match.get("id") or ""),
    )


async def _team_ids_for_user(db, user_id: str) -> list[str]:
    memberships = await db.team_members.find(
        {"user_id": user_id},
        {"_id": 0, "team_id": 1},
    ).to_list(200)
    return [row["team_id"] for row in memberships if row.get("team_id")]


async def _active_registrations_for_user(db, user: dict) -> list[dict]:
    team_ids = await _team_ids_for_user(db, user["id"])
    identity_query: dict = {"user_id": user["id"]}
    if team_ids:
        identity_query = {"$or": [{"user_id": user["id"]}, {"team_id": {"$in": team_ids}}]}
    registrations = await db.tournament_registrations.find(
        {**identity_query, "status": {"$in": sorted(ACTIVE_REGISTRATION_STATUSES)}},
        {"_id": 0, "id": 1, "tournament_id": 1, "user_id": 1, "team_id": 1, "squad_id": 1},
    ).to_list(250)
    if not any(reg.get("squad_id") for reg in registrations):
        return registrations
    # Co-Team einer Liga (#1649): dessen Spiele gehören nur zu Kader, Captain, Vertreter und Hauptteam-Leitung - nicht
    # zu jedem Mitglied des Hauptteams.
    from services.match_audience import player_ids, teams_by_id

    teams = await teams_by_id(db, registrations)
    return [reg for reg in registrations
            if not reg.get("squad_id") or user["id"] in player_ids(reg, teams.get(reg.get("team_id") or ""))]


async def _matches_for_query(db, query: dict, per_collection_limit: int = 240) -> list[dict]:
    return await load_matches_by_query(db, query, per_store_limit=per_collection_limit)


# Wie die Warteschlange (services/match_scheduler.py): läuft bis zum Ergebnis, aufgerufen mit Station und offenem Spiel.
LIVE_RUNNING_STATUSES = {"in_progress", "running", "waiting_result"}
LIVE_CALL_STATUSES = {"pending", "preview", "ready", "scheduled"}


def live_state(match: dict) -> str | None:
    """``running``, ``called`` oder ``None`` - Website und App pausieren damit die Saison-Deko (#1169)."""
    status = str(match.get("status") or "")
    if status in LIVE_RUNNING_STATUSES or (match.get("started_at") and status in LIVE_CALL_STATUSES):
        return "running"
    if match.get("called_at") and match.get("station_id") and status in LIVE_CALL_STATUSES:
        return "called"
    return None


def _registration_label(registration: dict | None, team_map: dict[str, dict]) -> str:
    if not registration:
        return ""
    direct = registration.get("display_name") or registration.get("ingame_name")
    if direct:
        return str(direct)
    team = team_map.get(registration.get("team_id") or "") or {}
    if team.get("tag") and team.get("name"):
        return f"[{team['tag']}] {team['name']}"
    return str(team.get("name") or team.get("tag") or "")


def _report_task(match: dict, policy: dict, acting_ids: set[str], now: datetime) -> str | None:
    """Was für die eigene Seite beim Ergebnis zu tun ist (#1139, #1132): „confirm“, wenn die Gegenseite gemeldet hat und
    die eigene Meldung fehlt; „report“, wenn das Spiel läuft oder seine Zeit da ist und noch niemand gemeldet hat."""
    if not players_can_report(policy) or str(match.get("status") or "") in REPORT_CLOSED_STATUSES:
        return None
    mine = [rid for rid in match_registration_ids(match) if rid in acting_ids]
    if not mine or len(match_registration_ids(match)) < 2:
        return None
    # Vorfälle (D.5, #1619): Meldungen von vor einem Neustart oder einer Wiederholung zählen nicht - es gibt nichts zu bestätigen.
    from services.league_incident_rules import current_reports

    state = report_state(current_reports(match), mine[0])["status"]
    if state == "confirm":
        return "confirm"
    if state != "open":
        return None
    scheduled = None
    if match.get("scheduled_at"):
        try:
            scheduled = datetime.fromisoformat(str(match["scheduled_at"]).replace("Z", "+00:00"))
            scheduled = scheduled if scheduled.tzinfo else scheduled.replace(tzinfo=timezone.utc)
        except ValueError:
            scheduled = None
    if match.get("status") in {"in_progress", "waiting_result"} or (scheduled and scheduled <= now):
        return "report"
    return None


async def compact_match_overviews(
    db,
    matches: list[dict],
    own_registration_ids: set[str] | None = None,
    result_match_ids: set[str] | None = None,
    acting_registration_ids: set[str] | None = None,
) -> list[dict]:
    own_registration_ids = own_registration_ids or set()
    result_match_ids = result_match_ids or set()
    acting_registration_ids = acting_registration_ids or set()
    await attach_station_info(db, matches)
    tournament_ids = list({match.get("tournament_id") for match in matches if match.get("tournament_id")})
    registration_ids = list({rid for match in matches for rid in match_registration_ids(match)})
    tournaments = await db.tournaments.find(
        {"id": {"$in": tournament_ids}},
        {"_id": 0, "id": 1, "title": 1, "slug": 1, "event_mode": 1, "result_entry_mode": 1, "schedule_mode": 1,
         "is_online": 1, "is_hybrid": 1},
    ).to_list(max(100, len(tournament_ids))) if tournament_ids else []
    stage_ids = list({match.get("stage_id") for match in matches if match.get("stage_id")})
    stages = {
        row["id"]: row
        for row in await db.tournament_stages.find(
            {"id": {"$in": stage_ids}}, {"_id": 0, "id": 1, "settings": 1, "event_mode": 1, "result_entry_mode": 1, "schedule_mode": 1},
        ).to_list(max(100, len(stage_ids)))
    } if stage_ids and acting_registration_ids else {}
    reports = await load_match_reports(db, [match.get("id") for match in matches]) if acting_registration_ids else {}
    now = datetime.now(timezone.utc)
    registrations = await db.tournament_registrations.find(
        {"id": {"$in": registration_ids}},
        {"_id": 0, "id": 1, "display_name": 1, "ingame_name": 1, "team_id": 1},
    ).to_list(max(200, len(registration_ids))) if registration_ids else []
    team_ids = list({row.get("team_id") for row in registrations if row.get("team_id")})
    from services.team_history import teams_by_id
    team_map = await teams_by_id(db, team_ids, {"_id": 0, "id": 1, "name": 1, "tag": 1})

    # Aufgerufen und gestartet (#1169) stehen nicht in der allgemeinen Spielform - eine schmale Abfrage nach Kennung.
    call_rows = await load_match_call_fields(db, [match.get("id") for match in matches])
    tournament_map = {row["id"]: row for row in tournaments}
    registration_map = {row["id"]: row for row in registrations}
    summaries = []
    for match in matches:
        participant_ids = match_registration_ids(match)
        participant_names = [
            label
            for label in (_registration_label(registration_map.get(rid), team_map) for rid in participant_ids)
            if label
        ]
        opponent_names = [
            label
            for rid in participant_ids
            if rid not in own_registration_ids
            for label in [_registration_label(registration_map.get(rid), team_map)]
            if label
        ]
        tournament = tournament_map.get(match.get("tournament_id") or "") or {}
        summaries.append({
            "id": match.get("id"),
            "collection": match.get("collection") or "matches_v2",
            "status": match.get("status"),
            "scheduled_at": match.get("scheduled_at"),
            "tournament_id": match.get("tournament_id"),
            "tournament_title": tournament.get("title"),
            "tournament_slug": tournament.get("slug"),
            "round": match.get("round") or match.get("matchday_number"),
            "round_name": match.get("round_name") or match.get("matchday_label"),
            "match_key": match.get("match_key"),
            "station_id": match.get("station_id"),
            "station_label": match.get("station_label") or match.get("station_name") or (match.get("station") or {}).get("name"),
            # Station im Klartext (#1220): „Station A · Switch 2“ - Website und App zeigen diesen Text.
            "station_text": match.get("station_text"),
            # Aufgerufen oder läuft (#1169): solange pausiert die Saison-Deko in Website und App.
            "live_state": live_state({**match, **call_rows.get(match.get("id") or "", {})}),
            "participant_names": participant_names,
            "opponent_name": ", ".join(opponent_names),
            "participant_count": len(participant_ids),
            "is_own_match": bool(own_registration_ids.intersection(participant_ids)),
            "can_submit_result": match.get("id") in result_match_ids,
            "needs_result": match.get("status") in {"in_progress", "waiting_result", "disputed"},
            "disputed": match.get("status") == "disputed",
            # Eine echte Aufgabe für die Startseite (#1139): „Ergebnis melden“ oder „Ergebnis bestätigen“.
            "report_task": _report_task({**match, "reports": reports.get(match.get("id") or "", [])},
                                        match_policy(match, tournament, stages.get(match.get("stage_id") or "")),
                                        acting_registration_ids, now) if acting_registration_ids else None,
        })
    return summaries


async def own_match_overviews(db, user: dict, limit: int = 12) -> tuple[list[dict], list[dict]]:
    registrations = await _active_registrations_for_user(db, user)
    registration_ids = {row["id"] for row in registrations if row.get("id")}
    if not registration_ids:
        return [], registrations
    query = {
        "$or": [
            {"participant_a_id": {"$in": sorted(registration_ids)}},
            {"participant_b_id": {"$in": sorted(registration_ids)}},
            {"slots.registration_id": {"$in": sorted(registration_ids)}},
        ],
        "status": {"$in": sorted(OPEN_MATCH_STATUSES)},
    }
    matches = sorted(await _matches_for_query(db, query), key=match_overview_sort_key)[:limit]
    # Ergebnis melden oder bestätigen ist eine Aufgabe der Verantwortlichen (#1136) - nur sie bekommen sie angezeigt.
    acting = await acting_ids_for(db, registrations, user.get("id"))
    return await compact_match_overviews(db, matches, registration_ids, acting_registration_ids=acting), registrations


SCHEDULE_TASK_CLOSED = REPORT_CLOSED_STATUSES | {"in_progress", "waiting_result"}
LINEUP_TASK_STATUSES = ("completed", "forfeit")
LINEUP_TASK_LIMIT = 30


async def own_match_tasks(db, user: dict, registrations: list[dict]) -> list[dict]:
    """Was die eigene Seite außer dem Ergebnis zu tun hat (#2110) - nur für die Verantwortlichen (Captain und Vertreter
    eines Co-Teams, sonst die Teamleitung), nie für Unbeteiligte:

    - ``schedule``: ein offener Terminvorschlag der anderen Seite (oder der Turnierleitung) wartet auf Antwort,
    - ``lineup``: nach dem Ergebnis fehlt die eigene Aufstellung und die Nachtragsfrist läuft noch.

    Website und App lesen beides als Aufgabe auf der Startseite (``/api/mobile/dashboard``)."""
    from services.league_games import amend_deadline_for

    acting = await acting_ids_for(db, registrations, user.get("id"))
    if not acting:
        return []
    mine = sorted(acting)
    sides = {"$or": [{"participant_a_id": {"$in": mine}}, {"participant_b_id": {"$in": mine}},
                     {"slots.registration_id": {"$in": mine}}]}
    proposed = await _matches_for_query(
        db, {**sides, "schedule_status": "proposed", "status": {"$nin": sorted(SCHEDULE_TASK_CLOSED)}}, 100)
    # Ohne Maps gibt es nichts nachzutragen - das prüft schon die Abfrage („games.0“).
    # Index ``lineups_missing`` (database.py); die neuesten Spiele zuerst - ältere sind ohnehin über der Frist.
    missing = await load_matches_by_query(
        db, {"lineups_missing": {"$in": mine}, "status": {"$in": list(LINEUP_TASK_STATUSES)}, "games.0": {"$exists": True}},
        per_store_limit=LINEUP_TASK_LIMIT, sort=[("completed_at", -1)])
    open_by_match: dict[str, list[dict]] = {}
    if proposed:
        for row in await db.match_schedule_proposals.find(
            {"match_id": {"$in": [match["id"] for match in proposed]}, "status": "pending"},
            {"_id": 0, "match_id": 1, "actor_registration_id": 1, "scheduled_at": 1},
        ).to_list(500):
            open_by_match.setdefault(row["match_id"], []).append(row)
    tasks: list[tuple[str, dict, str | None]] = []
    for match in proposed:
        own = acting.intersection(match_registration_ids(match))
        waiting = [row for row in open_by_match.get(match["id"], []) if row.get("actor_registration_id") not in own]
        if waiting:
            tasks.append(("schedule", match, min(str(row.get("scheduled_at") or "") for row in waiting) or None))
    # Verschiebung beantworten (#2194): ein offener Antrag der anderen Seite.
    # Die kanonische Form der Spiele kennt die Anträge nicht - die Liga-Termine lesen sie selbst.
    from services.league_schedule import matches_with_open_requests

    rescheduling = await matches_with_open_requests(db, sides, sorted(SCHEDULE_TASK_CLOSED))
    for match in rescheduling:
        own = acting.intersection(match_registration_ids(match))
        waiting = [row for row in match.get("reschedule_requests") or []
                   if isinstance(row, dict) and row.get("status") == "pending" and row.get("requested_registration_id") not in own]
        if waiting:
            tasks.append(("reschedule", match, str(waiting[0].get("to_at") or "") or None))
    tournament_ids = sorted({match.get("tournament_id") for match in missing if match.get("tournament_id")})
    tournaments = {row["id"]: row for row in await db.tournaments.find(
        {"id": {"$in": tournament_ids}}, {"_id": 0}).to_list(len(tournament_ids) + 5)} if tournament_ids else {}
    now = datetime.now(timezone.utc)
    from services.league_participants import is_solo_staffel

    for match in missing:
        if is_solo_staffel(tournaments.get(match.get("tournament_id"))):
            # Solo (#1629): Nachtragen gibt es dort nicht - fehlt eine Liste, durfte die Person nicht spielen; das klärt die Leitung.
            continue
        deadline = amend_deadline_for(tournaments.get(match.get("tournament_id")), match)
        if deadline and deadline >= now:
            tasks.append(("lineup", match, deadline.isoformat()))
    # Jetzt einchecken (#1652, D.2): das Fenster ist offen, die eigene Seite fehlt noch.
    from services.match_flow import open_checkin_tasks

    for match, until in await open_checkin_tasks(db, acting, sides, now=now):
        tasks.append(("checkin", match, until))
    if not tasks:
        return []
    summaries = await compact_match_overviews(db, [match for _task, match, _when in tasks], acting)
    return [
        {"task": task, "match_id": match.get("id"), "until": when if task in {"lineup", "checkin"} else None,
         # Teilnehmerliste einmal je Spiel (#2204): Der Text der Aufgabe sagt, was fehlt.
         "series": (tournaments.get(match.get("tournament_id")) or {}).get("lineup_mode") == "series",
         "proposed_at": when if task in {"schedule", "reschedule"} else None,
         "tournament_title": summary.get("tournament_title"), "opponent_name": summary.get("opponent_name") or ""}
        for (task, match, when), summary in zip(tasks, summaries)
    ]


async def own_squad_tasks(db, user: dict, registrations: list[dict]) -> list[dict]:
    """„Kader auffüllen“ (#2202): für Co-Teams in einer nicht beendeten Staffel, deren Kader unter der Mindestgröße liegt - für
    Captain, Vertreter und die Leitung des Hauptteams. Der Stand kommt jedes Mal frisch; reicht der Kader, ist die Aufgabe
    weg. Eigene Aufgabe neben ``own_match_tasks``: Die Teamleitung pflegt den Kader auch, wenn ein Captain da ist."""
    from services.squad_shortage import open_shortages

    return [
        {"task": "squad", "registration_id": row["registration_id"], "team_id": row["team_id"], "squad_name": row["squad_name"],
         "size": row["size"], "min_size": row["min_size"], "tournament_title": row["tournament"].get("title")}
        for row in await open_shortages(db, registrations)
        if user.get("id") in row["care_ids"]
    ]


def _assignment_matches(assignment: dict, match: dict) -> bool:
    scope = assignment.get("scope") or "tournament"
    scope_id = assignment.get("scope_id")
    if scope == "tournament":
        return True
    if not scope_id:
        return True
    field_by_scope = {
        "match": "id",
        "stage": "stage_id",
        "station": "station_id",
        "group": "group_id",
    }
    field = field_by_scope.get(scope)
    return bool(field and match.get(field) == scope_id)


async def _staffeln_with_results(db, user: dict) -> list[str]:
    from services.league_permissions import can, staffel_access

    query = (await staffel_access(db, user)).query()
    if query is None:
        return []
    rows = await db.tournaments.find({**query, "status": {"$in": sorted(ACTIVE_OPERATION_TOURNAMENT_STATUSES)}},
                                     {"_id": 0, "id": 1, "league_context": 1}).to_list(500)
    return [row["id"] for row in rows if await can(user, "results", row["league_context"].get("league_id"), db=db)]


async def operational_match_overviews(
    db,
    user: dict,
    exclude_match_ids: set[str] | None = None,
    limit: int = 12,
) -> list[dict]:
    exclude_match_ids = exclude_match_ids or set()
    global_staff = is_global_tournament_staff(user)
    assignments: list[dict] = []
    if not global_staff:
        assignments = await db.tournament_staff_assignments.find(
            {
                "user_id": user["id"],
                "role": {"$in": sorted(RESULT_STAFF_ROLES)},
                "is_active": {"$ne": False},
            },
            {"_id": 0, "tournament_id": 1, "scope": 1, "scope_id": 1},
        ).to_list(250)

    assigned_ids = list({row.get("tournament_id") for row in assignments if row.get("tournament_id")})
    tournament_query: dict = {"status": {"$in": sorted(ACTIVE_OPERATION_TOURNAMENT_STATUSES)}, **NOT_LEAGUE}
    if not global_staff:
        tournament_query["id"] = {"$in": assigned_ids}
    active_tournaments = await db.tournaments.find(
        tournament_query,
        {"_id": 0, "id": 1},
    ).to_list(500)
    tournament_ids = [row["id"] for row in active_tournaments if row.get("id")]
    # Staffeln nur mit Liga-Recht (#2203): weder der Bereich Turnierleitung noch ein Helfer-Einsatz gibt dort Ergebnisse.
    league_ids = await _staffeln_with_results(db, user)
    tournament_ids += league_ids
    if not tournament_ids:
        return []

    query = {
        "tournament_id": {"$in": tournament_ids},
        "status": {"$in": sorted(OPEN_MATCH_STATUSES)},
    }
    candidates = [
        match for match in await _matches_for_query(db, query)
        if match.get("id") not in exclude_match_ids
        and (global_staff or match.get("tournament_id") in league_ids or any(
            row.get("tournament_id") == match.get("tournament_id") and _assignment_matches(row, match)
            for row in assignments
        ))
    ]
    matches = sorted(candidates, key=match_overview_sort_key)[:limit]
    result_ids = {match.get("id") for match in matches if match.get("id")}
    return await compact_match_overviews(db, matches, result_match_ids=result_ids)
