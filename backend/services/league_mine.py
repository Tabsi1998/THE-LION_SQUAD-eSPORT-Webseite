"""„Meine Ligen“ in der App (#1643): je laufender Staffel der eigenen Co-Teams Abzeichen, Platz und Zone, nächstes Spiel und was die
eigene Seite gerade zu tun hat - dazu das nächste Spiel über alle Ligen für die Startseite („Mein nächstes Spiel“).

- **Ligen**: dieselben Zeilen wie „Aktuelle Ligen“ im eigenen Profil (``league_current.for_player``, Sicht der Person selbst), dazu die
  Co-Teams, für die die Person handelt, ohne im Kader zu stehen (Leitung des Hauptteams). ``can_act`` sagt, ob sie für die Seite handelt.
- **Aufgaben** je Staffel, nur für die Verantwortlichen der Seite (wie die Startseite, ``match_overview``): Termin beantworten
  (``schedule``, ``reschedule``), Ergebnis melden oder bestätigen (``report``, ``confirm``), Map-Veto am Zug (``veto``), einchecken
  (``checkin``, der Ready-Check), Aufstellung nachtragen (``lineup``). Die App öffnet damit die Matchseite.
"""
from __future__ import annotations

from services import league_current, league_guests
from services.league_veto_rules import RUNNING, SYSTEM_KINDS, veto_of
from services.match_overview import _active_registrations_for_user, acting_ids_for, own_match_overviews, own_match_tasks

MATCH_LIMIT = 50
VETO_LIMIT = 30
# Reihenfolge der Aufgaben in einer Karte - was eilt, steht oben.
TASK_ORDER = ("veto", "checkin", "confirm", "report", "schedule", "reschedule", "lineup")


def veto_turn(match: dict) -> str | None:
    """Die Anmeldung, die im laufenden Map-Veto gerade am Zug ist - nie bei Decider oder Vorgabe, nie nach dem Start."""
    veto = veto_of(match)
    if not veto or veto.get("status") != RUNNING or match.get("started_at"):
        return None
    steps = (veto.get("template") or {}).get("steps") or []
    index = int(veto.get("step") or 0)
    if index >= len(steps) or steps[index].get("kind") in SYSTEM_KINDS:
        return None
    return veto.get("team_a") if steps[index].get("team") == "A" else veto.get("team_b")


async def _veto_tasks(db, acting: set[str]) -> list[dict]:
    mine = sorted(acting)
    query = {"$or": [{"participant_a_id": {"$in": mine}}, {"participant_b_id": {"$in": mine}}, {"slots.registration_id": {"$in": mine}}],
             "flow.veto.status": RUNNING}
    tasks = []
    # Roh aus ``matches_v2`` wie das Veto selbst - die kanonische Spielform kennt ``flow`` nicht.
    for match in await db.matches_v2.find(query, {"_id": 0}).to_list(VETO_LIMIT):
        if veto_turn(match) in acting:
            tasks.append({"task": "veto", "match_id": match.get("id"), "registration_ids": [veto_turn(match)],
                          "until": (veto_of(match) or {}).get("deadline_at")})
    return tasks


def _task(kind: str, row: dict) -> dict:
    return {"kind": kind, "match_id": row.get("match_id") or row.get("id"),
            "at": row.get("until") or row.get("proposed_at") or row.get("scheduled_at"),
            "opponent": row.get("opponent_name") or None, "series": bool(row.get("series"))}


async def for_me(db, user: dict) -> dict:
    from services.profile_visibility import scope_for

    registrations = await _active_registrations_for_user(db, user)
    acting = await acting_ids_for(db, registrations, user.get("id")) if registrations else set()
    rows = await league_current.for_player(db, user["id"], user, scope=await scope_for(user, user),
                                           registration_ids=[row.get("id") for row in registrations])
    await league_guests.mark(db, rows)
    if not rows:
        return {"leagues": [], "next_match": None}
    staffeln = {row["registration_id"]: row for row in rows}
    # Je Anmeldung, nicht je Turnier (#1643): Handelt jemand für zwei Co-Teams derselben Staffel, steht jede Aufgabe nur auf der Karte
    # der Seite, die im Spiel steht.
    by_registration: dict[str, list[dict]] = {}

    def add(task: dict, kind: str, registration_ids) -> None:
        for registration_id in set(registration_ids or []) & acting:
            by_registration.setdefault(registration_id, []).append(_task(kind, task))

    if acting:
        # Nur offene Spiele (``OPEN_MATCH_STATUSES``), die nächsten zuerst - erledigte verdrängen hier keine Aufgabe.
        matches, _ = await own_match_overviews(db, user, limit=MATCH_LIMIT)
        for match in matches:
            if match.get("report_task") in {"report", "confirm"}:
                add(match, match["report_task"], match.get("own_registration_ids"))
        for task in await own_match_tasks(db, user, registrations):
            add(task, task["task"], task.get("registration_ids"))
        # Das Veto liest ``matches_v2`` roh und kennt den Gegner nicht - die offenen Spiele oben nennen ihn.
        opponents = {match.get("id"): match.get("opponent_name") for match in matches if match.get("opponent_name")}
        for task in await _veto_tasks(db, acting):
            add({**task, "opponent_name": opponents.get(task.get("match_id"))}, "veto", task.get("registration_ids"))
    leagues = []
    for registration_id, row in staffeln.items():
        can_act = registration_id in acting
        tasks = by_registration.get(registration_id, []) if can_act else []
        tasks = sorted(tasks, key=lambda task: (TASK_ORDER.index(task["kind"]) if task["kind"] in TASK_ORDER else 99,
                                                str(task.get("at") or "")))
        leagues.append({**row, "can_act": can_act, "tasks": tasks})
    upcoming = [(row["next_match"], row) for row in leagues if (row.get("next_match") or {}).get("scheduled_at")]
    next_match = None
    if upcoming:
        match, row = min(upcoming, key=lambda pair: str(pair[0]["scheduled_at"]))
        next_match = {**match, "registration_id": row["registration_id"], "squad_name": row.get("squad_name") or row.get("display_name"),
                      "badge": row.get("badge")}
    return {"leagues": leagues, "next_match": next_match}
