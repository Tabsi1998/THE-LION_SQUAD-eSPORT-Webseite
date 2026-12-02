"""Der Zeit-Job der Verfahren (E.2, #1619; docs/LIGA.md, „Wer baut was“) - läuft im Fristen-Job (``match_deadline_sweep``).

Er erinnert und eskaliert, **er entscheidet nie**:

- **Zielfrist** (Nr. 135): Ist ``target_at`` erreicht, bekommt die zuständige Person eine Erinnerung (``reminded_at``). Bleibt das
  Verfahren bis ``escalate_at`` offen (Zielfrist plus ``protest_escalate_hours``, gespeichert beim „Übernehmen“), geht es an die
  Leitung mit „manage“ (``escalated_at``). Hat nach ``protest_target_hours`` noch niemand übernommen, ebenfalls. Jede Eskalation hat
  ihren eigenen Schlüssel - nach einer neuen Übernahme wird eine zweite zugestellt.
- **Stellungnahme**: Läuft ``statement.due_at`` ohne Text ab, erfährt es die Leitung (``statement.expired_at``).
- **MOSS**: Fehlt eine angeforderte Datei nach ``due_at``, steht die Anforderung auf ``missing`` und die Leitung bekommt einen Hinweis.
- **Abgesagte Staffel** (#2766): Stellungnahme und MOSS laufen nicht aus, solange die Staffel abgesagt ist - es sind Fristen der Spieler.
  Zielfrist und Eskalation der Leitung laufen weiter.

Jeder Schritt setzt erst seinen Merker (mit Bedingung auf den gelesenen Stand) und schickt dann die Nachricht - ein zweiter Lauf
findet nichts mehr. Alle Fristen ruhen in Sperrzeiten, weil sie mit ``response_deadline`` gerechnet und gespeichert sind.
"""
from __future__ import annotations

import logging
from datetime import datetime

from models import now_utc
from services import league_procedure_notify as notify
from services import league_procedures as procedures
from services.log_safe import log_safe
from services.match_proof_refs import parse

logger = logging.getLogger("tls.league_procedures")


async def _step(db, match: dict, league, row: dict, now: datetime) -> tuple[dict, list]:
    """Was an diesem Verfahren fällig ist: der geänderte Eintrag und die Nachrichten dazu."""
    row = dict(row)
    todo: list = []
    assignee, target = row.get("assignee"), parse(row.get("target_at"))
    if assignee and target and now >= target and not row.get("reminded_at"):
        row["reminded_at"] = now.isoformat()
        todo.append((notify.target_reached, ()))
    # Die Eskalationsfrist steht am Verfahren (``escalate_at``, gesetzt beim Einreichen und bei jedem „Übernehmen“). Nur Einträge
    # von vor dieser Regel rechnen sie noch aus der Einstellung.
    escalate = parse(row.get("escalate_at"))
    if escalate is None:
        # Fristen der Leitung ruhen nicht für die Dauer einer zurückgenommenen Absage (#2766, Fabian, 02.12.2026).
        escalate = (procedures.response_deadline(league.tournament, target, league.settings["protest_escalate_hours"], rests=False)
                    if assignee and target
                    else procedures.response_deadline(league.tournament, row.get("at"), league.settings["protest_target_hours"], rests=False))
    if not row.get("escalated_at") and escalate and now >= escalate:
        row["escalated_at"] = now.isoformat()
        todo.append((notify.escalated, ()))
    if (league.tournament or {}).get("status") == "cancelled":
        # Abgesagte Staffel (#2766, wie der Veto-Job): Fristen der Spieler (Stellungnahme, MOSS-Datei) laufen nicht aus - beim Zurücknehmen
        # rücken sie um die Dauer der Absage nach hinten. Die Fristen der Leitung oben laufen weiter.
        return row, todo
    slot = row.get("statement") or {}
    due = parse(slot.get("due_at"))
    if slot.get("registration_id") and due and now > due and not slot.get("text") and not slot.get("expired_at"):
        row["statement"] = {**slot, "expired_at": now.isoformat()}
        todo.append((notify.statement_expired, ()))
    requests = [dict(item) for item in row.get("moss_requests") or []]
    for item in requests:
        if item.get("state") == "requested" and (parse(item.get("due_at")) or now) < now:
            item.update({"state": "missing", "missing_at": now.isoformat()})
            todo.append((notify.moss_missing, (dict(item),)))
    row["moss_requests"] = requests
    return row, todo


async def sweep(db, *, now: datetime | None = None) -> dict:
    """Ein Lauf über alle Spiele mit offenem Verfahren - unabhängig vom Stand des Turniers: Ein Protest läuft auch, wenn die Staffel
    schon zu Ende gespielt ist."""
    now = now or now_utc()
    counts = {"reminded": 0, "escalated": 0, "statement_expired": 0, "moss_missing": 0}
    matches = await db.matches_v2.find(
        # ``disputes.state`` zuerst: darauf liegt der Index ``procedure_state`` (database.py) - ``$elemMatch`` grenzt danach ein.
        {"disputes.state": procedures.OPEN,
         "disputes": {"$elemMatch": {"kind": {"$in": list(procedures.KINDS)}, "state": procedures.OPEN}}}, {"_id": 0}).to_list(500)
    for match in matches:
        try:
            league = await procedures.context(db, match)
            if league is None:
                continue
            for original in procedures.open_rows(match):
                row, todo = await _step(db, match, league, original, now)
                if not todo:
                    continue
                try:
                    match = await procedures._save_row(db, match, row)
                except procedures.ProcedureProblem:
                    break  # gerade geändert - der nächste Lauf rechnet auf dem neuen Stand
                for send, args in todo:
                    await send(db, match, league, row, *args)
                    key = {notify.target_reached: "reminded", notify.escalated: "escalated",
                           notify.statement_expired: "statement_expired", notify.moss_missing: "moss_missing"}[send]
                    counts[key] += 1
        except Exception:  # noqa: BLE001 - ein Spiel hält die anderen nicht auf
            logger.warning("[procedures] Spiel %s nicht geprüft", log_safe(match.get("id")), exc_info=True)
    return counts
