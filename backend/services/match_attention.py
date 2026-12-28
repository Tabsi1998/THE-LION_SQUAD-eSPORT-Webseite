"""„Braucht Aufmerksamkeit“ für die Turnierleitung (#1160): was hängt, mit dem passenden Knopf.

Je Turnier eine Liste, die der Server jedes Mal frisch rechnet - Erledigtes verschwindet von selbst:

- „Ergebnis fehlt“ (``rm-<spiel>``): geplante Zeit plus Dauer plus 5 Minuten vorbei - oder, ohne geplante Zeit, so lange
  an einer Station gestartet. Ohne Zeit und ohne Station gibt es diesen Fall nicht. Knopf „Eintragen“.
- „Streitfall offen“ (``ds-<spiel>``): ein Dispute wartet auf Entscheidung (#1134, #1158). Knopf „Ansehen“.
- „Meldungen weichen ab“ (``rc-<spiel>``): zwei Spieler-Meldungen passen nicht zusammen (#1132). Knopf „Eintragen“.
- „Station defekt“ (``st-<station>``): eine defekte Station, auf die noch Spiele warten. Knopf „Umlegen“.
- „Nicht erschienen?“ (``ns-<spiel>``): die Frist ist um, der Server schlägt „kampflos verloren“ vor (#1551; im Lauf
  mit mehr als zwei Spielern: nur markieren, der Lauf bleibt offen, #1823). Knöpfe „<Name> nicht erschienen“ und
  „Verlängern“; die Nachricht dazu schickt der Fristen-Job (match_deadline_sweep).

Jeder Fall hat eine eigene Adresse: /tournaments/<slug>/leitung?fall=<id> - die Startseite der Verwaltung und die
Benachrichtigungen verlinken genau dorthin.

Benachrichtigung: je neuem Fall genau eine, an die Turnierleitung mit Ergebnis-Recht für dieses Spiel (bei Stationen
auch die Stationsleitung der Station) - im wichtigen Android-Kanal („Aufrufe & Spielstart“, Art ``match_attention``).
Streitfälle und abweichende Meldungen melden sich schon beim Eintreffen (match_notifications); der Sammler hier
schickt nur „Ergebnis fehlt“ und „Station defekt“, weil die ohne eigenes Ereignis entstehen. Spieler und Unbeteiligte
bekommen nichts.
"""
from __future__ import annotations

import logging
from datetime import datetime

from models import REGISTRATION_LIMIT, now_utc
from services.league_incident_rules import current_reports
from services.league_scope import is_league_staffel
from services.station_checkin import appeared_ids as station_appeared_ids, enabled as station_checkin_enabled
from services.match_deadlines import no_show_action, no_show_candidates, no_show_deadline, no_show_due_text
from services.match_disputes import DECIDED_STATUSES, PROCEDURE_WORDS, category_label, open_dispute, open_procedure_rows
from services.match_duration import load_duration_game
from services.match_timing import OPEN_STATUSES, filled_slots, registration_name, timing
from services.round_labels import rounds_by_section, side_round_label, stage_kind
from services.station_labels import attach_station_info, station_text
from services.tournament_permissions import result_staff_user_ids
from services.user_notifications import create_user_notification
from services.v2_match_flows import reports_conflict

logger = logging.getLogger("tls.match_attention")

ACTIVE_TOURNAMENT_STATUSES = {"check_in", "live", "paused"}
WAITING_STATUSES = {"pending", "ready", "scheduled", "in_progress", "running", "waiting_result"}
NO_SHOW_STATUSES = {"ready", "scheduled"}


def _names(match: dict, regs_by_id: dict[str, dict]) -> str:
    names = [registration_name(regs_by_id.get(slot["registration_id"])) for slot in filled_slots(match)]
    return " gegen ".join(names) if len(names) == 2 else f"{len(names)} Teilnehmer"


def _labeler(tournament: dict, matches: list[dict], stages: dict[str, dict] | None):
    """Wie ein Fall sein Spiel nennt - wie Baum, Stationen und Karten (#1860): „Loser Runde 1 · Durchgang LA“,
    „Winner Runde 2“, „Viertelfinale“. ``matches``: alle Spiele des Turniers (daraus die Zählung je Baumteil)."""
    rounds = rounds_by_section(matches)

    def label(match: dict) -> str:
        key = str(match.get("match_key") or "")
        if not (rounds_by_section([match]) or match.get("round_name") or match.get("matchday_label")):
            return key or "Spiel"
        stage = (stages or {}).get(match.get("stage_id") or "") or {}
        kind = stage_kind(stage.get("stage_type"), (tournament or {}).get("format"), match.get("match_type"))
        name = side_round_label(match, matches, rounds=rounds, kind=kind)
        heat = str(match.get("match_type") or "duel") != "duel" or len(match.get("slots") or []) > 2
        # Kurze Kürzel („A“, „LA“, „R1-3“) sind der Durchgang - wie die Stationen (queueWhat im Web).
        if heat and key and key != name and (len(key) <= 3 or any(char.isdigit() for char in key)):
            return f"{name} · Durchgang {key}"
        return name or key or "Spiel"

    return label


def _dispute_words(tournament: dict, row: dict) -> tuple[str, str, str]:
    """Titel, Grund und wer ohne Seite gemeldet hat - in einer Liga-Staffel mit dem Grund aus der Liste der Season (etwa
    „Cheat-Verdacht“, den ``category`` nur als „Sonstiges“ kennt) und „Liga-Leitung“ statt „Turnierleitung“ (#1619, E.2)."""
    if not is_league_staffel(tournament):
        return "Streitfall gemeldet", category_label(row.get("category")), "Turnierleitung"
    from services import league_protest_settings

    reason = league_protest_settings.reason_label(league_protest_settings.effective(tournament, None), row.get("reason_key") or row.get("category"))
    title = f"{PROCEDURE_WORDS[row['kind']]} eingegangen" if row.get("kind") in PROCEDURE_WORDS else "Streitfall gemeldet"
    return title, reason, "Liga-Leitung"


def attention_items(tournament: dict, matches: list[dict], stations: list[dict], regs_by_id: dict[str, dict],
                    now: datetime, *, stages: dict[str, dict] | None = None, game: dict | None = None) -> list[dict]:
    """Die Fälle eines Turniers - ``matches``: alle Spiele des Turniers, mit Stationstext (attach_station_info)."""
    items: list[dict] = []
    _label = _labeler(tournament, matches, stages)
    for match in matches:
        status = str(match.get("status") or "pending")
        procedures = open_procedure_rows(match) if status in DECIDED_STATUSES else []
        if procedures and len(filled_slots(match)) >= 2 and not match.get("is_preview"):
            # Liga (E.2, #1619): Ein Protest oder Einspruch, dessen Ergebnis vorläufig zählt, lässt das Spiel „completed“ - der Fall
            # steht trotzdem hier. Entschieden wird auf der Matchseite, an der Karte des Verfahrens.
            row = procedures[-1]
            title, reason, lead_word = _dispute_words(tournament, row)
            by = registration_name(regs_by_id.get(row.get("registration_id"))) if row.get("registration_id") else lead_word
            items.append({"match_id": match.get("id"), "station_text": "", "label": _label(match), "names": _names(match, regs_by_id),
                          "id": f"vf-{match.get('id')}", "kind": "procedure", "title": title,
                          "detail": f"{by}: „{reason}“ – das Ergebnis zählt vorläufig",
                          "action": "open", "since": row.get("at")})
            continue
        if status not in OPEN_STATUSES or len(filled_slots(match)) < 2 or match.get("is_preview"):
            continue
        base = {"match_id": match.get("id"), "station_text": match.get("station_text") or "", "label": _label(match),
                "names": _names(match, regs_by_id)}
        if status == "disputed":
            row = open_dispute(match) or {}
            title, reason, lead_word = _dispute_words(tournament, row)
            by = registration_name(regs_by_id.get(row.get("registration_id"))) if row.get("registration_id") else lead_word
            items.append({**base, "id": f"ds-{match.get('id')}", "kind": "dispute", "title": title,
                          "detail": f"{by}: „{reason}“", "action": "view", "since": row.get("at")})
            continue
        if isinstance(match.get("pending_result"), dict):
            continue
        proposal = match.get("no_show_proposal")
        # Je Person (#1823): im Lauf bleibt der Fall offen für alle, die noch nicht als nicht erschienen markiert sind.
        candidates = no_show_candidates(match)
        # Liga-Staffel: ein Vorschlag nur aus dem Check-in (D.2, #1652: Regel ``check_in``, Teilnehmer = die fehlenden Seiten);
        # ein alter ohne Check-in (#2201) zeigt keine Karte mehr, „Ergebnis fehlt“ bleibt.
        open_proposal = isinstance(proposal, dict) and not proposal.get("decision") and (
            not is_league_staffel(tournament) or proposal.get("rule") == "check_in")
        if open_proposal and proposal.get("rule") == "check_in":
            # Nur, solange das Fenster wirklich zu ist und die Seite noch fehlt - nach einem neuen Termin (E.1 „Neu ansetzen“)
            # oder dem Nachtragen räumt der Fristen-Job den Vorschlag ab, die Karte verschwindet sofort.
            due = no_show_deadline(match, tournament, (stages or {}).get(match.get("stage_id") or ""))
            open_proposal = bool(due and due["due_at"] <= now and set(due.get("missing") or []) & set(candidates))
            candidates = [item for item in candidates if item in set(due.get("missing") or [])] if open_proposal else []
        appeared = set(station_appeared_ids(match)) if station_checkin_enabled(tournament) else set()
        if open_proposal and appeared:
            # Selbst-Check-in an der Station (#1654): wer fehlt, steht vorne; wer per QR angetreten ist, bleibt wählbar
            # (die Leitung sieht ihn vielleicht nicht) - markiert, Werten nur mit Rückfrage.
            candidates = sorted(candidates, key=lambda item: item in appeared)
        # Mit einer Meldung gilt der Vorschlag nicht mehr (Bestätigen gäbe 409) - sie darf „Ergebnis fehlt“ nicht verdecken.
        if open_proposal and status in NO_SHOW_STATUSES and not match.get("started_at") and not match.get("reports") and candidates:
            # Liga-Check-in (D.2): die Leitung kann die fehlende Seite auch nachtragen - das steht in der Karte mit.
            action = "kampflos werten, Seite nachtragen oder verlängern" if proposal.get("rule") == "check_in" else no_show_action(match)
            items.append({**base, "id": f"ns-{match.get('id')}", "kind": "no_show", "title": "Nicht erschienen?",
                          "detail": f"{no_show_due_text(match, proposal)} – {action}.",
                          "action": "no_show", "since": proposal.get("due_at"),
                          "participants": [{"registration_id": registration_id,
                                            "name": registration_name(regs_by_id.get(registration_id)),
                                            **({"appeared": True} if registration_id in appeared else {})}
                                           for registration_id in candidates]})
            continue
        # Vorfälle (D.5, #1619): Meldungen von vor einem Neustart oder einer Wiederholung zählen nicht mehr.
        if reports_conflict(current_reports(match)):
            items.append({**base, "id": f"rc-{match.get('id')}", "kind": "report_conflict", "title": "Meldungen weichen ab",
                          "detail": "Die Spieler melden verschiedene Ergebnisse.", "action": "enter", "since": None})
            continue
        info = timing(match, tournament, now, stage=(stages or {}).get(match.get("stage_id") or ""), game=game)
        if info.get("missing"):
            items.append({**base, "id": f"rm-{match.get('id')}", "kind": "result_missing", "title": "Ergebnis fehlt",
                          "detail": f"{info.get('overdue_minutes') or 0} Min. über der Zeit", "action": "enter",
                          "since": info.get("due_at"), "overdue_minutes": info.get("overdue_minutes")})
    by_station: dict[str, list[dict]] = {}
    for match in matches:
        if match.get("station_id") and str(match.get("status") or "pending") in WAITING_STATUSES and len(filled_slots(match)) >= 2:
            by_station.setdefault(match["station_id"], []).append(match)
    for station in stations:
        waiting = by_station.get(station.get("id") or "", [])
        if station.get("status") != "broken" or not waiting:
            continue
        count = len(waiting)
        items.append({
            "id": f"st-{station['id']}", "kind": "station_broken", "title": "Station defekt", "action": "move",
            "station_id": station["id"], "station_text": station_text(station.get("name") or station.get("label"), station.get("device_type")) or station.get("name") or "Station",
            "label": _label(waiting[0]), "names": _names(waiting[0], regs_by_id),
            "detail": f"{count} Spiel wartet darauf" if count == 1 else f"{count} Spiele warten darauf",
            "match_ids": [match.get("id") for match in waiting], "since": station.get("broken_at") or station.get("updated_at"),
        })
    order = {"dispute": 0, "no_show": 1, "station_broken": 2, "result_missing": 3, "report_conflict": 4}
    items.sort(key=lambda item: (order.get(item["kind"], 9), -(item.get("overdue_minutes") or 0), item.get("station_text") or ""))
    return items


def station_query(tournament: dict) -> dict:
    """Die Stationen eines Turniers - dazu die geteilten Stationen seines Events ohne eigenes Turnier (#1801, #1162):
    Wird eine davon defekt, während dieses Turnier dort spielt, ist das auch hier ein Fall."""
    own = {"tournament_id": tournament["id"]}
    if not tournament.get("event_id"):
        return own
    return {"$or": [own, {"tournament_id": None, "event_id": tournament["event_id"]}]}


async def tournament_attention(db, tournament: dict, *, now: datetime | None = None) -> tuple[list[dict], dict[str, dict]]:
    """Die Fälle eines Turniers aus der Datenbank - und die Spiele dazu (für die Empfänger)."""
    now = now or now_utc()
    # Alle Spiele, nicht nur offene: die Runden je Baumteil zählen wie im Baum (#1860).
    matches = await db.matches_v2.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(3000)
    await attach_station_info(db, matches)
    stations = await db.stations.find(station_query(tournament), {"_id": 0}).to_list(500)
    registrations = await db.tournament_registrations.find(
        {"tournament_id": tournament["id"]}, {"_id": 0, "id": 1, "display_name": 1, "ingame_name": 1, "team_name": 1}).to_list(REGISTRATION_LIMIT)
    regs_by_id = {row["id"]: row for row in registrations if row.get("id")}
    stages = {row["id"]: row for row in await db.tournament_stages.find(
        {"tournament_id": tournament["id"]}, {"_id": 0, "id": 1, "settings": 1, "stage_type": 1}).to_list(200) if row.get("id")}
    items = attention_items(tournament, matches, stations, regs_by_id, now, stages=stages, game=await load_duration_game(db, tournament))
    return items, {match["id"]: match for match in matches if match.get("id")}


async def sweep(db, *, now: datetime | None = None) -> int:
    """Je neuem Fall „Ergebnis fehlt“ oder „Station defekt“ genau eine Benachrichtigung an die Turnierleitung."""
    now = now or now_utc()
    sent = 0
    tournaments = await db.tournaments.find({"status": {"$in": sorted(ACTIVE_TOURNAMENT_STATUSES)}}, {"_id": 0, "creation_key": 0}).to_list(100)
    for tournament in tournaments:
        items, matches = await tournament_attention(db, tournament, now=now)
        for item in items:
            if item["kind"] not in {"result_missing", "station_broken"}:
                continue
            related = [matches[match_id] for match_id in (item.get("match_ids") or [item.get("match_id")]) if match_id in matches]
            recipients: set[str] = set()
            for match in related:
                recipients |= await result_staff_user_ids(db, match)
            key = tournament.get("slug") or tournament["id"]
            where = f"{item['station_text']} · " if item.get("station_text") else ""
            title = f"Ergebnis fehlt: {item['station_text']}" if item["kind"] == "result_missing" and item.get("station_text") else (
                "Ergebnis fehlt" if item["kind"] == "result_missing" else f"Station defekt: {item['station_text']}")
            body = (f"{tournament.get('title') or 'Turnier'} · {item['label']}: {where}{item['names']} ist {item.get('overdue_minutes') or 0} "
                    "Minuten über der Zeit.") if item["kind"] == "result_missing" else (
                f"{tournament.get('title') or 'Turnier'}: {item['station_text']} ist defekt - {item['detail']}. Bitte umlegen.")
            for user_id in sorted(recipients):
                if await create_user_notification(
                    user_id, title, body, url=f"/tournaments/{key}/leitung?fall={item['id']}", kind="match_attention",
                    meta={"category": "tournament_updates", "tournament_id": tournament["id"], "match_id": item.get("match_id"),
                          "station_id": item.get("station_id"), "reason": item["kind"],
                          # Ein Fall, eine Nachricht: neu nur, wenn sich Zeitpunkt (Plan) oder Defekt ändern.
                          "dedupe_key": f"attention:{item['id']}:{item.get('since') or ''}"},
                ):
                    sent += 1
    return sent
