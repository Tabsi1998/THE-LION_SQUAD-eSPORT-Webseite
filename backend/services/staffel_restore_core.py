"""Kern des Zurücknehmens einer Staffel-Absage (#2766) - ein Blatt-Modul ohne Rück-Importe.

Hier liegt, was ``league_staffel_restore`` (einzelne Staffel), ``league_season_cancel`` (Season) und die Planung vor „Liga starten“
(``routes.tournament_common``) gemeinsam brauchen: die Merker an der Staffel, das Verschieben gespeicherter Spieler-Fristen um die Dauer
der Absage (``after_restore``, ``moved``) und der Hinweis „Start in der Vergangenheit“ (``start_past``). Es importiert keines dieser
Module - so entsteht kein Import-Kreis (``tests/test_import_cycles_unit.py``).
"""
from __future__ import annotations

from datetime import timedelta

from models import now_utc
from services.date_text import as_utc, format_moment
from services.rest_times import DEADLINE_RESTS
from services.staffel_guard import PRE_START_STATUSES

CANCELLED = "cancelled"

SNAPSHOT = "staffel_cancel"
HISTORY = "staffel_cancel_history"
# Der feste Zeitpunkt eines laufenden Zurücknehmens (Review #2766) - gesetzt vor dem ersten Schreiben, weg mit dem Zurückschreiben.
RESTORING = "staffel_restoring_at"
# Planung vor „Liga starten“ und Vorschau beim Zurücknehmen.
START_PAST = ("Der Start der Staffel ({date}) liegt in der Vergangenheit – die ersten Spielwochen sind schon vorbei. Setz in der Season neue "
              "Termine und übertrag sie („Vorgaben übertragen“), bevor du „Liga starten“ drückst.")


def start_past(tournament: dict, now=None) -> str | None:
    """Liegt das Ende der ersten Spielwoche einer abgesagten bzw. zurückgeholten Staffel vor dem Start schon in der Vergangenheit (Review
    #2766, p9)? Dann der Starttag als Text - für die Vorschau beim Zurücknehmen und die Planung vor „Liga starten“. Sonst ``None``. Nur
    für Staffeln mit einer Absage: Eine gewöhnliche Staffel mit früherem Season-Start (etwa die Abnahme mit festem Kalender) bleibt ohne
    Hinweis wie bisher."""
    from services.matchday_schedule import matchday_settings

    start = as_utc(tournament.get("start_date"))
    if not start or tournament.get("status") not in PRE_START_STATUSES | {CANCELLED}:
        return None
    if tournament.get("status") != CANCELLED and not tournament.get(HISTORY) and not tournament.get("restored_with_season"):
        return None
    try:
        days = int(matchday_settings(tournament)["days"])
    except Exception:  # noqa: BLE001 - ohne lesbare Spielwoche gilt eine Woche
        days = 7
    if start + timedelta(days=days) > (now or now_utc()):
        return None
    return format_moment(start, time=False)


async def after_restore(db, tid: str, status: str | None, cancelled_at: str | None, restored_at: str | None) -> int:
    """Nach dem Zurückholen einer Staffel - einzeln oder mit der Season (``league_season_cancel``): Die Dauer der Absage zählt für die
    Spieler nicht (Fabian, 02.12.2026). Gespeicherte Spieler-Fristen (Antwortfrist auf Terminvorschläge, laufendes Veto, Einspruch gegen
    Strafen dieser Staffel) rücken um die Dauer nach hinten - je Spiel bzw. Strafe einmal (``rest_shifted_for``), damit nach dem
    Zurücknehmen nichts auf einmal ausläuft. Kommt die Staffel in den Spielbetrieb (live oder pausiert), dazu ``deadline_rests`` am Turnier
    für alle berechneten Spieler-Fristen (``rest_times.after_rests``) und die Spielzeit laufender Spiele wie nach einer Pause
    (``match_pause.settle_pause``, je Spiel einmal über ``pause_settled_for``). Idempotent - auch beim Fortsetzen. Gibt zurück, wie viel sich
    geändert hat: beim Fortsetzen heißt mehr als 0, hier fehlte etwas."""
    from services.match_pause import settle_pause

    begin, end = as_utc(cancelled_at), as_utc(restored_at)
    if not begin or not end or end <= begin:
        return 0
    changed = await _shift_stored(db, tid, begin, end, cancelled_at)
    if status in ("live", "paused"):
        pushed = await db.tournaments.update_one({"id": tid, f"{DEADLINE_RESTS}.from": {"$ne": cancelled_at}},
                                                 {"$push": {DEADLINE_RESTS: {"from": cancelled_at, "to": restored_at}}})
        changed += pushed.modified_count + await settle_pause(db, {"id": tid, "paused_at": cancelled_at}, end)
    return changed


def moved(deadline, origin, begin, end, created=None, shifted_to=None) -> str | None:
    """Eine gespeicherte Spieler-Frist nach dem Zurücknehmen (Review #2766) - eine Regel für alle:

    - **Ob:** nur, wenn das Objekt (Verfahren, Strafe, Vorschlag, Veto, Anforderung) vor dem Zurücknehmen (``end``) entstand
      (``created``). Was am oder nach ``end`` entsteht, rechnet seine Fristen schon mit ``deadline_rests`` und wird nie angefasst. Eine
      Frist, die vor der Absage ablief, bleibt ebenso.
    - **Um wie viel:** Die Uhr der Frist steht in der Absage still - ab dem Beginn ihres Fensters (``origin``, bei Nachweisen etwa die
      Entscheidung), frühestens ab der Absage: ``Frist + (end - max(begin, origin))``.
    - **Nachschieben:** Wurde das Objekt schon bis ``shifted_to`` verschoben (Abbruch vor dem Zurückschreiben, die Staffel blieb abgesagt),
      zählt nur noch die Zeit danach - ``begin`` rückt auf ``shifted_to``. Ein erst danach entstandenes Objekt bekommt die ganze Zeit.

    Ohne bekannten Zeitpunkt zählt das Objekt bzw. Fenster als vor der Absage entstanden. ``None``: bleibt, wie es ist."""
    due = as_utc(deadline)
    born = as_utc(created)
    if born and born >= end:
        return None
    done = as_utc(shifted_to)
    if done and (not born or born < done):
        begin = max(begin, done)
    if not due or due <= begin:
        return None
    since = as_utc(origin)
    start = max(begin, since) if since else begin
    if start >= end:
        return None
    return (due + (end - start)).isoformat()


async def _shift_stored(db, tid: str, begin, end, marker: str) -> int:
    """Gespeicherte Spieler-Fristen der Staffel einmal verschieben (``moved``, Merker ``rest_shifted_for``): Einspruch gegen eine Strafe
    (``appeal_until`` ab ``final_at``), Antwort auf den offenen Terminvorschlag (``schedule_deadline_at`` ab dessen ``created_at``), der
    laufende Schritt eines Vetos (ab seinem Beginn) und an jedem Verfahren die Fristen der Spieler (Nachweise ab Einreichen, Stellungnahme,
    MOSS-Datei ab Anforderung, Einspruch gegen den Entscheid ab Entscheidung, ``league_procedures``). Fristen der Leitung bleiben."""
    done = 0
    stamp = end.isoformat()
    for row in await db.competition_sanctions.find(_open_query(tid, marker, stamp, sanction=True), {"_id": 0}).to_list(3000):
        until = _sanction_until(row, begin, end, marker)
        change: dict = {"rest_shifted_for": marker, "rest_shifted_to": stamp, **({"appeal_until": until} if until else {})}
        written = await db.competition_sanctions.update_one({"id": row["id"], **_not_done(marker, stamp)}, {"$set": change})
        done += written.modified_count if until else 0
    rows = await db.matches_v2.find(_open_query(tid, marker, stamp), {"_id": 0}).to_list(3000)
    for row in rows:
        # Wie ``league_procedures.note_moss_upload``: Ändert ein anderer Weg das Spiel zwischen Lesen und Schreiben, auf dem frischen Stand
        # noch einmal. Klappt es dreimal nicht, bleibt der Merker weg - dann ist das Zurücknehmen nicht fertig (``shift_open``), und das
        # Fortsetzen holt es nach.
        for _attempt in range(3):
            change, condition = await _match_change(db, row, begin, end, marker)
            written = await db.matches_v2.update_one(condition, {"$set": change})
            if written.matched_count:
                done += written.modified_count if len(change) > 3 else 0
                break
            row = await db.matches_v2.find_one({"id": row["id"], **_not_done(marker, stamp)}, {"_id": 0})
            if row is None:
                break
    return done


def _not_done(marker: str, stamp: str) -> dict:
    """Noch nicht (oder nur bis vor ``stamp``) für diese Absage verschoben - Merker ``rest_shifted_for`` und ``rest_shifted_to``."""
    return {"$or": [{"rest_shifted_for": {"$ne": marker}}, {"rest_shifted_to": {"$lt": stamp}}]}


def _shifted_to(row: dict, marker: str) -> str | None:
    """Bis wohin dieses Spiel bzw. diese Strafe für diese Absage schon verschoben ist - ``None``: noch gar nicht."""
    return row.get("rest_shifted_to") if row.get("rest_shifted_for") == marker else None


def _open_query(tid: str, marker: str, stamp: str, *, sanction: bool = False) -> dict:
    from services.league_veto_rules import RUNNING

    if sanction:
        return {"tournament_id": tid, "appeal_until": {"$nin": [None, ""]}, "appeal": None, **_not_done(marker, stamp)}
    return {"tournament_id": tid, "is_preview": {"$ne": True},
            "$and": [_not_done(marker, stamp),
                     {"$or": [{"schedule_deadline_at": {"$nin": [None, ""]}}, {"flow.veto.status": RUNNING}, {"disputes.0": {"$exists": True}}]}]}


def _sanction_until(row: dict, begin, end, marker: str) -> str | None:
    born = row.get("final_at") or row.get("created_at")
    return moved(row.get("appeal_until"), born, begin, end, created=born, shifted_to=_shifted_to(row, marker))


async def shift_open(db, tid: str, cancelled_at: str | None, restored_at: str | None) -> bool:
    """Liegt an der Staffel noch ein vor dem Zurücknehmen entstandenes Objekt, dessen Frist noch nicht (bis zum Zurücknehmen) verschoben
    ist? Dann ist das Zurücknehmen nicht fertig - ``_finish`` setzt kein ``finished_at``, und „Zurücknehmen fortsetzen“ holt es nach (Review
    #2766). Ein Spiel ohne etwas zu verschieben (etwa nur ein Protest von nach dem Zurücknehmen) zählt nicht und bekommt den Merker."""
    begin, end = as_utc(cancelled_at), as_utc(restored_at)
    if not begin or not end or end <= begin:
        return False
    stamp = end.isoformat()
    for row in await db.matches_v2.find(_open_query(tid, cancelled_at, stamp), {"_id": 0}).to_list(3000):
        change, condition = await _match_change(db, row, begin, end, cancelled_at)
        if len(change) > 3:
            return True
        await db.matches_v2.update_one(condition, {"$set": {"rest_shifted_for": cancelled_at, "rest_shifted_to": stamp}})
    for row in await db.competition_sanctions.find(_open_query(tid, cancelled_at, stamp, sanction=True), {"_id": 0}).to_list(3000):
        if _sanction_until(row, begin, end, cancelled_at):
            return True
    return False


async def _match_change(db, row: dict, begin, end, marker: str) -> tuple[dict, dict]:
    """Was sich an einem Spiel verschiebt, und die Bedingung auf den gelesenen Stand (``updated_at``, wie ``league_procedures._save_row``:
    Ein Lauf, der vorher gelesen hat, schreibt danach nicht sein altes ``disputes`` zurück)."""
    from services.league_veto_rules import RUNNING

    done = _shifted_to(row, marker)
    change: dict = {"rest_shifted_for": marker, "rest_shifted_to": end.isoformat(), "updated_at": now_utc().isoformat()}
    if row.get("schedule_deadline_at"):
        born = row.get("schedule_deadline_from")
        if not born:
            proposal = await db.match_schedule_proposals.find_one({"match_id": row["id"], "status": "pending"}, {"_id": 0, "created_at": 1},
                                                                  sort=[("created_at", -1)])
            born = (proposal or {}).get("created_at")
        due = moved(row["schedule_deadline_at"], born, begin, end, created=born, shifted_to=done)
        if due:
            change["schedule_deadline_at"] = due
    veto = (row.get("flow") or {}).get("veto") or {}
    if veto.get("status") == RUNNING:
        steps = [step.get("at") for step in veto.get("steps") or [] if isinstance(step, dict) and step.get("at")]
        born = max([veto.get("started_at"), *steps], key=lambda value: as_utc(value) or begin) if veto.get("started_at") or steps else None
        due = moved(veto.get("deadline_at"), born, begin, end, created=born, shifted_to=done)
        if due:
            change["flow.veto.deadline_at"] = due
    disputes, touched = _moved_disputes(row.get("disputes") or [], begin, end, match=row, shifted_to=done)
    if touched:
        change["disputes"] = disputes
    return change, {"id": row["id"], **_not_done(marker, end.isoformat()), "updated_at": row.get("updated_at")}


def evidence_from(row: dict, match: dict | None) -> str | None:
    """Wann das Fenster begann, an dessen Ende ``evidence_until`` eines Verfahrens steht (Review #2766): gespeichert seit #2766
    (``evidence_from``), bei Altdaten hergeleitet - beim Einspruch die angefochtene Entscheidung (``against.decided_at``), beim Protest die
    Entscheidung des Spiels (``match_disputes.decided_at``), bei der Beanstandung die Meldung, deren Bestätigungsfrist läuft. Sonst das
    Einreichen."""
    if row.get("evidence_from"):
        return row["evidence_from"]
    if row.get("kind") == "appeal" and (row.get("against") or {}).get("decided_at"):
        return row["against"]["decided_at"]
    if match:
        if row.get("kind") == "protest":
            from services.match_disputes import decided_at

            decided = decided_at(match)
            if decided:
                return decided.isoformat()
        if row.get("kind") == "objection":
            from services.match_deadlines import single_report

            report = single_report(match) or {}
            if report.get("at"):
                return report["at"]
    return row.get("at")


def _back_in_rest(stamp, begin, end) -> bool:
    moment = as_utc(stamp)
    return bool(moment and begin <= moment <= end)


def statement_origin(row: dict, statement: dict):
    """Wann die Uhr der Stellungnahme lief: ab dem Einreichen - verlängerte die Leitung erst nach Ablauf der alten Frist
    (``extended_from <= extended_at``), ab dem Neustart der Uhr. Lief die alte Frist bei der Verlängerung noch, lief die Uhr durchgehend
    seit dem Einreichen (Review #2766)."""
    start, at = as_utc(statement.get("extended_from")), as_utc(statement.get("extended_at"))
    if start and at and start <= at:
        return statement["extended_from"]
    return row.get("at")


def _moved_disputes(rows: list, begin, end, *, match: dict | None = None, shifted_to=None) -> tuple[list, bool]:
    """Die Spieler-Fristen an den Verfahren eines Spiels (``league_procedures``): Nachweise (``evidence_until`` ab Beginn ihres Fensters,
    ``evidence_from``), Stellungnahme (``statement.due_at``) ab Einreichen, MOSS-Datei ab Anforderung, Einspruch gegen den Entscheid
    (``appeal_until``) ab Entscheidung. Ziel- und Eskalationsfrist (``target_at``, ``escalate_at``) sind Fristen der Leitung und bleiben.
    Lief eine Spieler-Frist in der Absage aus (Altdaten von vor der Sperre im Zeit-Job), wird sie zurückgeholt: die Stellungnahme ohne
    ``expired_at``, die MOSS-Anforderung wieder ``requested``."""
    out, touched = [], False
    for row in rows:
        if not isinstance(row, dict):
            out.append(row)
            continue
        row = dict(row)
        # Ob verschoben wird, entscheidet die Entstehung des Verfahrens (``at``) bzw. des Entscheids - um wie viel der Beginn des Fensters.
        for key, origin, born in (("evidence_until", evidence_from(row, match), row.get("at")),
                                  ("appeal_until", row.get("resolved_at"), row.get("resolved_at"))):
            due = moved(row.get(key), origin, begin, end, created=born, shifted_to=shifted_to)
            if due:
                row[key], touched = due, True
        statement = row.get("statement")
        if isinstance(statement, dict) and not statement.get("at") and not statement.get("text"):
            # Verlängert die Leitung die Stellungnahme, entsteht die Frist neu (``extended_at``); die Uhr läuft ab ``statement_origin``.
            born = statement.get("extended_at") or row.get("at")
            due = moved(statement.get("due_at"), statement_origin(row, statement), begin, end, created=born, shifted_to=shifted_to)
            if due:
                statement = {**statement, "due_at": due}
                if _back_in_rest(statement.get("expired_at"), begin, end):
                    statement["expired_at"] = None
                row["statement"], touched = statement, True
        requests = []
        for item in row.get("moss_requests") or []:
            lapsed = isinstance(item, dict) and item.get("state") == "missing" and _back_in_rest(item.get("missing_at"), begin, end)
            open_ = isinstance(item, dict) and (item.get("state") == "requested" or lapsed)
            due = moved(item.get("due_at"), item.get("at"), begin, end, created=item.get("at"), shifted_to=shifted_to) if open_ else None
            if due:
                item = {**item, "due_at": due}
                if lapsed:
                    item["state"] = "requested"
                    item.pop("missing_at", None)
                touched = True
            requests.append(item)
        if row.get("moss_requests"):
            row["moss_requests"] = requests
        out.append(row)
    return out, touched
