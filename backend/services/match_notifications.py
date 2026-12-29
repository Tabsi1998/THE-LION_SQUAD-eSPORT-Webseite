"""User-facing notifications for match lifecycle events."""
from __future__ import annotations

import logging

from match_rules import participant_source_ids
from services.competition_snapshot import adapt_stage_matches
from services.match_audience import player_user_ids, playing_user_ids, registrations_for_match, responsible_user_ids, users_for
from services.notification_preferences import send_user_template
from services.tournament_permissions import result_staff_user_ids
from services.user_notifications import build_public_url, create_user_notification
from services.date_text import as_utc

logger = logging.getLogger("tls.match_notifications")


def _log_safe(value, limit: int = 120) -> str:
    """Werte ins Protokoll nur ohne Zeilenumbrüche und gekürzt."""
    return str(value or "").replace("\r", " ").replace("\n", " ")[:limit]


def _registration_name(reg: dict | None, fallback: str = "Offen") -> str:
    if not reg:
        return fallback
    return (
        reg.get("display_name")
        or reg.get("ingame_name")
        or reg.get("team_name")
        or reg.get("id")
        or fallback
    )


async def _participant_user_ids(db, registrations: list[dict]) -> set[str]:
    # Ergebnis (#1136, #1192): wer im Spiel antritt - bei Teams die Aufgestellten, ohne Aufstellung jedes Mitglied
    # samt Leitung.
    return await playing_user_ids(db, registrations)


def _canonical_match(match: dict, collection_name: str) -> dict:
    return adapt_stage_matches([match])[0]


def _rank_sort_key(result: dict) -> tuple[int, str]:
    try:
        rank = int(result.get("rank") or 999)
    except (TypeError, ValueError):
        rank = 999
    return rank, str(result.get("registration_id") or "")


def _ranking_result_summary(match: dict, regs_by_id: dict[str, dict]) -> str:
    results = sorted(match.get("results") or [], key=_rank_sort_key)
    if not results:
        return "Das Ergebnis wurde bestätigt."
    parts = []
    for result in results[:4]:
        name = _registration_name(regs_by_id.get(result.get("registration_id")), "Teilnehmer")
        parts.append(f"{result.get('rank')}. {name}")
    suffix = f" (+{len(results) - 4} weitere)" if len(results) > 4 else ""
    return "Ergebnis bestätigt: " + ", ".join(parts) + suffix + "."


def _duel_result_summary(match: dict, regs_by_id: dict[str, dict]) -> str:
    results = match.get("results") or []
    if not results:
        return "Das Ergebnis wurde bestätigt."
    slots = sorted(match.get("slots") or [], key=lambda slot: int(slot.get("position") or 999))
    participants = [slot.get("registration_id") for slot in slots[:2]]
    while len(participants) < 2:
        participants.append(None)
    a_id, b_id = participants
    a = _registration_name(regs_by_id.get(a_id), "Teilnehmer A")
    b = _registration_name(regs_by_id.get(b_id), "Teilnehmer B")
    results_by_id = {result.get("registration_id"): result for result in results}
    score_a = results_by_id.get(a_id, {}).get("score")
    score_b = results_by_id.get(b_id, {}).get("score")
    score = f"{score_a if score_a is not None else 0}:{score_b if score_b is not None else 0}"
    winner_results = [result for result in results if result.get("outcome") == "winner"]
    winner_result = winner_results[0] if len(winner_results) == 1 else None
    winner = _registration_name(
        regs_by_id.get((winner_result or {}).get("registration_id")),
        "Unentschieden",
    )
    if match.get("status") == "forfeit" or any(result.get("forfeit") for result in results):
        return f"{a} gegen {b} wurde per Forfeit gewertet. Gewinner: {winner}."
    return f"{a} gegen {b} ist bestätigt: {score}. Gewinner: {winner}."


def _result_summary(match: dict, regs_by_id: dict[str, dict]) -> str:
    if match.get("match_type") == "duel" and len(match.get("slots") or []) <= 2:
        return _duel_result_summary(match, regs_by_id)
    return _ranking_result_summary(match, regs_by_id)


async def notify_match_result_confirmed(db, match: dict, collection_name: str = "matches_v2", force: bool = False,
                                        dispute_resolved: bool = False) -> int:
    """Create in-app notifications for all users involved in a confirmed match result."""
    source_match = match
    match = _canonical_match(source_match, collection_name)
    reg_ids = participant_source_ids(match)
    if not reg_ids:
        return 0
    # Alle Plätze des Spiels (#2216) - eine Battle-Royale-Lobby hat mehr als 100.
    registrations = await db.tournament_registrations.find(
        {"id": {"$in": reg_ids}},
        {"_id": 0},
    ).to_list(len(reg_ids))
    # Löwen-Rang (#1669): XP für das Spiel und den Sieg - die Wochen-Aufgabe „Ein Spiel spielen“ zählt sie mit.
    try:
        from services.match_xp import match_xp_for_result
        await match_xp_for_result(db, match, registrations)
    except Exception as exc:  # noqa: BLE001 - XP halten kein Ergebnis auf
        logger.warning("[xp] Spiel-XP nicht gutgeschrieben type=%s", type(exc).__name__)
    user_ids = await _participant_user_ids(db, registrations)
    if not user_ids:
        return 0
    # Ein bestätigtes Ergebnis kann für alle Beteiligten Erfolge auslösen (#301).
    try:
        from services.achievement_queue import request_evaluation
        # Wofür (#2740): das Turnier des Spiels als Anlass der Spiel-Zähler - mit dem Ende des Spiels für Zeit-Erfolge.
        # Als einfacher Eintrag (Form wie services/achievement_reason.occasion) - ein Import dorthin schlösse einen Kreis
        # über die Zähler. Eine Korrektur (``force``) ist kein neues Spiel - dann ohne Anlass.
        occasion = None
        if match.get("tournament_id") and not force:
            occasion = {"event": "match", "ref": {"type": "tournament", "id": str(match["tournament_id"])}}
            when = match.get("completed_at") or match.get("updated_at")
            if when:
                occasion["at"] = str(when)
        # Im stillen Modus der Neuberechnung (#2340) melden sich Spiel- und Turnier-Stufen laut, Altansprüche still.
        await request_evaluation(user_ids, "match_result", announce={"match", "tournament"}, occasion=occasion)
    except Exception as exc:  # noqa: BLE001 - Erfolge halten kein Ergebnis auf
        logger.warning("[achievements] Ergebnis nicht zur Auswertung vorgemerkt type=%s", type(exc).__name__)

    regs_by_id = {reg["id"]: reg for reg in registrations if reg.get("id")}
    tournament = await db.tournaments.find_one(
        {"id": match.get("tournament_id")},
        {"_id": 0, "id": 1, "slug": 1, "title": 1},
    ) or {}
    title = "Ergebnis korrigiert" if force else "Ergebnis bestätigt"
    tournament_title = tournament.get("title") or "Turnier"
    summary = _result_summary(match, regs_by_id)
    body = f"{tournament_title}: {summary}"
    if dispute_resolved:
        # Dispute entschieden (#1134): dieselbe Nachricht für alle Spieler - mit Bezug zum Dispute. Wie beim Eröffnen
        # erfährt es das ganze Team, auch wer neben der Aufstellung steht (#1136).
        title = "Dispute entschieden"
        body = f"{tournament_title}: Die Turnierleitung hat den Dispute entschieden. {summary}"
        user_ids = user_ids | await player_user_ids(db, registrations)
    meta = {
        "match_id": match.get("id"),
        "tournament_id": match.get("tournament_id"),
        # Glocke (#1205): „3 neue Ergebnisse in Liga 1“ braucht den Namen.
        "tournament_title": tournament_title,
        "collection": collection_name,
        "force": bool(force),
        **({"dispute_resolved": True} if dispute_resolved else {}),
    }
    result_token = (
        (source_match.get("result_meta") or {}).get("report_id")
        or source_match.get("admin_decision_at")
        or source_match.get("updated_at")
    )
    if result_token:
        meta["dedupe_key"] = f"match-result:{match.get('id')}:{result_token}"
    sent = 0
    for user_id in user_ids:
        await create_user_notification(
            user_id,
            title,
            body,
            url=f"/matches/{match.get('id')}",
            kind="match_result",
            meta=meta,
        )
        sent += 1
    # Weiter, Loser Bracket oder ausgeschieden (#1209) - aus dem gespeicherten Spiel mit seinen Weiterleitungen.
    try:
        from services.tournament_progress import notify_match_progress
        await notify_match_progress(db, source_match)
    except Exception as exc:  # noqa: BLE001 - eine Meldung hält kein Ergebnis auf
        logger.warning("Progress notice failed for match=%s type=%s", _log_safe(match.get("id")), type(exc).__name__)
    if dispute_resolved:
        absolute_url = await build_public_url(f"/matches/{match.get('id')}")
        for user in await users_for(db, user_ids):
            try:
                await send_user_template(
                    user, "dispute_resolved", tournament_title=tournament_title, decision=summary, url=absolute_url,
                    dedupe_key=f"{meta.get('dedupe_key') or match.get('id')}:{user['id']}:dispute-mail",
                    mail_meta={"kind": "dispute_resolved", "match_id": match.get("id"), "user_id": user["id"]},
                )
            except Exception as exc:  # noqa: BLE001 - eine Mail hält keine Entscheidung auf
                logger.warning("Dispute mail failed for match=%s type=%s", _log_safe(match.get("id")), type(exc).__name__)
    return sent


# ---------------------------------------------------------------- Ergebnis melden (#1132)

def _name(reg: dict | None, fallback: str = "Teilnehmer") -> str:
    """Der Name einer Anmeldung für eine Nachricht - nie eine interne Kennung."""
    return (reg or {}).get("display_name") or (reg or {}).get("ingame_name") or (reg or {}).get("team_name") or fallback


def _time_text(milliseconds: float) -> str:
    total = int(round(milliseconds))
    minutes, rest = divmod(total, 60000)
    seconds, millis = divmod(rest, 1000)
    return f"{minutes}:{seconds:02d}.{millis:03d}" if minutes else f"{seconds}.{millis:03d} s"


def _value_text(entry: dict) -> str | None:
    for key in ("score", "points"):
        value = entry.get(key)
        if value is not None:
            return str(int(value)) if float(value).is_integer() else str(value).replace(".", ",")
    if entry.get("time_ms") is not None:
        return _time_text(float(entry["time_ms"]))
    return None


def results_summary(results: list[dict] | None, regs_by_id: dict[str, dict]) -> str:
    """Ein Ergebnis oder eine Meldung als Satz: „NeonFalke gewinnt 2:1.“, „Unentschieden 1:1.“ oder bei
    Durchgängen „1. NeonFalke, 2. LunaByte, 3. KartKönigin.“"""
    ordered = sorted(results or [], key=_rank_sort_key)
    if not ordered:
        return "Noch kein Ergebnis."
    if len(ordered) == 2:
        first, second = ordered
        first_value, second_value = _value_text(first), _value_text(second)
        score = f" {first_value}:{second_value}" if first_value is not None and second_value is not None else ""
        if second.get("forfeit") and not first.get("forfeit"):
            return f"{_name(regs_by_id.get(first.get('registration_id')))} gewinnt durch Wertung."
        if int(first.get("rank") or 0) == int(second.get("rank") or 0):
            return f"Unentschieden{score}."
        return f"{_name(regs_by_id.get(first.get('registration_id')))} gewinnt{score}."
    parts = [f"{entry.get('rank')}. {_name(regs_by_id.get(entry.get('registration_id')))}" for entry in ordered[:4]]
    suffix = f" (+{len(ordered) - 4} weitere)" if len(ordered) > 4 else ""
    return ", ".join(parts) + suffix + "."


def match_title(match: dict, regs_by_id: dict[str, dict]) -> str:
    """„NeonFalke gegen LunaByte“ - bei Durchgängen das Kürzel des Spiels."""
    ids = participant_source_ids(match)
    if len(ids) == 2:
        return f"{_name(regs_by_id.get(ids[0]))} gegen {_name(regs_by_id.get(ids[1]))}"
    return f"Durchgang {match.get('match_key')}" if match.get("match_key") else "Durchgang"


async def _match_context(db, match: dict) -> tuple[dict, list[dict], dict[str, dict]]:
    tournament = await db.tournaments.find_one({"id": match.get("tournament_id")}, {"_id": 0, "id": 1, "slug": 1, "title": 1}) or {}
    registrations = await registrations_for_match(db, match)
    return tournament, registrations, {reg["id"]: reg for reg in registrations if reg.get("id")}


def proposal_sentence(results: list[dict] | None, regs_by_id: dict[str, dict], reporter_id: str | None,
                      viewer_id: str | None) -> str:
    """Eine Meldung der Gegenseite in Worten, aus Sicht der Person, die bestätigen soll (#1159):
    „Frostbiss meldet 2:1 für dich.“ - „… für sich.“ - „… ein Unentschieden 1:1.“ - bei Durchgängen die Plätze."""
    reporter = _name(regs_by_id.get(reporter_id), "Die Gegenseite")
    ordered = sorted(results or [], key=_rank_sort_key)
    if len(ordered) != 2:
        return f"{reporter} meldet: {results_summary(ordered, regs_by_id)}"
    top, bottom = ordered
    top_value, bottom_value = _value_text(top), _value_text(bottom)
    score = f"{top_value}:{bottom_value}" if top_value is not None and bottom_value is not None else ""
    if int(top.get("rank") or 0) == int(bottom.get("rank") or 0):
        return f"{reporter} meldet ein Unentschieden{f' {score}' if score else ''}."
    winner = top.get("registration_id")
    if winner == viewer_id:
        return f"{reporter} meldet {score} für dich." if score else f"{reporter} meldet einen Sieg für dich."
    if winner == reporter_id:
        return f"{reporter} meldet {score} für sich." if score else f"{reporter} meldet einen Sieg für sich."
    return f"{reporter} meldet: {results_summary(ordered, regs_by_id)}"


async def notify_result_reported(db, match: dict, report: dict, actor_id: str | None) -> int:
    """Die erste Meldung ist da (#1132): die Verantwortlichen der Gegenseite sollen bestätigen oder anders melden -
    im Postfach, per Push und, wenn die Person es zulässt, per Mail (``score_reported``). Nur die Gegenseite, nie
    Unbeteiligte; wer gemeldet hat, bekommt nichts."""
    tournament, registrations, regs_by_id = await _match_context(db, match)
    reporter_id = report.get("registration_id")
    others = [reg for reg in registrations if reg.get("id") != reporter_id]
    recipient_ids = await responsible_user_ids(db, others) - {actor_id}
    if not recipient_ids:
        return 0
    tournament_title = tournament.get("title") or "Turnier"
    summary = results_summary(report.get("results"), regs_by_id)
    path = f"/matches/{match.get('id')}"
    absolute_url = await build_public_url(path)
    dedupe = f"match-report:{match.get('id')}:{reporter_id}:{report.get('at')}"
    # Bestätigen mit einem Tipp (#1159): der Satz aus Sicht der Gegenseite, und was „Stimmt“ in der Glocke schickt -
    # dieselbe Meldung noch einmal (nur Plätze und Stand, nie Notiz oder Foto).
    from services.v2_match_flows import public_report_results

    viewer_id = others[0].get("id") if len(others) == 1 else None
    sentence = proposal_sentence(report.get("results"), regs_by_id, reporter_id, viewer_id)
    sent = 0
    for user in await users_for(db, recipient_ids):
        created = await create_user_notification(
            user["id"],
            "Ergebnis gemeldet – bitte bestätigen",
            f"{tournament_title}: {sentence} Stimmt das?",
            url=path,
            kind="match_report",
            meta={"category": "match_reminders", "dedupe_key": dedupe, "match_id": match.get("id"),
                  "tournament_id": match.get("tournament_id"),
                  "confirm_results": public_report_results(report.get("results"))},
        )
        if created:
            sent += 1
        try:
            await send_user_template(
                user, "score_reported", tournament_title=tournament_title, url=absolute_url, summary=summary,
                dedupe_key=f"{dedupe}:{user['id']}:mail",
                mail_meta={"kind": "score_reported", "match_id": match.get("id"), "user_id": user["id"]},
            )
        except Exception as exc:  # noqa: BLE001 - eine Mail hält keine Meldung auf
            logger.warning("Score report mail failed for match=%s type=%s", _log_safe(match.get("id")), type(exc).__name__)
    return sent


async def notify_report_conflict(db, match: dict, actor_registration_id: str | None, actor_id: str | None) -> int:
    """Zwei Meldungen passen nicht zusammen (#1132): die Turnierleitung mit Ergebnis-Recht für dieses Spiel bekommt
    sofort Bescheid und trägt ein; die Gegenseite erfährt, dass die Turnierleitung entscheidet."""
    tournament, registrations, regs_by_id = await _match_context(db, match)
    tournament_title = tournament.get("title") or "Turnier"
    path = f"/matches/{match.get('id')}"
    latest = max((report.get("at") or "" for report in match.get("reports") or []), default="")
    dedupe = f"match-conflict:{match.get('id')}:{latest}"
    sent = 0
    for user_id in sorted(await result_staff_user_ids(db, match) - {actor_id}):
        if await create_user_notification(
            user_id,
            "Ergebnis-Meldungen weichen ab",
            f"{tournament_title} · {match_title(match, regs_by_id)}: Die Meldungen passen nicht zusammen. "
            "Bitte prüfen und das Ergebnis eintragen.",
            url=path,
            kind="match_attention",
            meta={"category": "tournament_updates", "dedupe_key": dedupe, "match_id": match.get("id"),
                  "tournament_id": match.get("tournament_id"), "reason": "report_conflict"},
        ):
            sent += 1
    others = [reg for reg in registrations if reg.get("id") != actor_registration_id]
    for user_id in sorted(await responsible_user_ids(db, others) - {actor_id}):
        if await create_user_notification(
            user_id,
            "Ergebnis in Klärung",
            f"{tournament_title}: Die Gegenseite meldet ein anderes Ergebnis. Die Turnierleitung entscheidet.",
            url=path,
            kind="match_report",
            meta={"category": "match_reminders", "dedupe_key": dedupe, "match_id": match.get("id"),
                  "tournament_id": match.get("tournament_id")},
        ):
            sent += 1
    return sent


# ---------------------------------------------------------------- Termin (#2110)

_WEEKDAYS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")


def _when_text(value) -> str:
    """„So 15. November · 20:00“ in Wiener Zeit (#1307) - wie der Termin auf der Matchseite."""
    from services.date_text import format_moment
    moment = as_utc(value)
    return format_moment(moment) if moment else "einen neuen Termin"


# Was die andere Seite liest - je Ereignis Titel und Satz. ``{who}`` handelt, ``{when}`` ist der vorgeschlagene Termin.
SCHEDULE_EVENTS = {
    "proposed": ("Neuer Terminvorschlag", "{who} schlägt {when} vor. Bitte annehmen, ablehnen oder einen "
                                          "Gegenvorschlag machen."),
    "countered": ("Gegenvorschlag zum Termin", "{who} schlägt stattdessen {when} vor. Bitte annehmen, ablehnen oder "
                                               "einen Gegenvorschlag machen."),
    "accepted": ("Termin bestätigt", "{who} hat {when} angenommen – der Termin steht."),
    "declined": ("Terminvorschlag abgelehnt", "{who} hat {when} abgelehnt. Bitte einen anderen Termin vorschlagen."),
    "withdrawn": ("Terminvorschlag zurückgezogen", "{who} hat den Vorschlag für {when} zurückgezogen."),
}


# Mehrere Termine auf einmal (#2325): eine Nachricht für die ganze Gruppe. ``{count}`` in Worten, ``{when}`` alle Termine.
SCHEDULE_GROUP_EVENTS = {
    "proposed": ("Neue Terminvorschläge", "{who} schlägt {count} Termine vor: {when}. Bitte einen davon annehmen, alle "
                                          "ablehnen oder einen Gegenvorschlag machen.", " oder "),
    "countered": ("Gegenvorschlag zum Termin", "{who} schlägt stattdessen {count} Termine vor: {when}. Bitte einen davon "
                                               "annehmen, alle ablehnen oder einen Gegenvorschlag machen.", " oder "),
    "declined": ("Terminvorschläge abgelehnt", "{who} hat alle {count} Termine abgelehnt ({when}). Bitte einen anderen "
                                               "Termin vorschlagen.", " und "),
    "withdrawn": ("Terminvorschläge zurückgezogen", "{who} hat die {count} vorgeschlagenen Termine zurückgezogen ({when}).",
                  " und "),
}
_COUNT_WORDS = {2: "zwei", 3: "drei"}


def _when_list(proposals: list[dict], last_joiner: str) -> str:
    """„Mo 16.11. 20:00 Uhr, Di 17.11. 19:00 Uhr oder Mi 18.11. 20:30 Uhr“ - früheste zuerst."""
    texts = [_when_text(row.get("scheduled_at")) for row in sorted(proposals, key=lambda row: str(row.get("scheduled_at") or ""))]
    return texts[0] if len(texts) == 1 else ", ".join(texts[:-1]) + last_joiner + texts[-1]


async def notify_schedule_event(db, match: dict, *, event: str, proposal: dict, actor_id: str | None,
                                actor_registration_id: str | None, note: str | None = None,
                                proposals: list[dict] | None = None) -> int:
    """Termin vorgeschlagen, Gegenvorschlag, angenommen, abgelehnt oder zurückgezogen (#2110): die Verantwortlichen
    der anderen Seite (Captain und Vertreter eines Co-Teams, sonst die Teamleitung - ``responsible_user_ids``) bekommen
    es sofort ins Postfach und per Push. Ein Ereignis, keine Erinnerung; wer gehandelt hat, bekommt nichts. Handelt die
    Turnierleitung (ohne eigene Seite), erfahren es beide Seiten. ``proposals``: mehrere Termine einer Gruppe (#2325) -
    dann genau eine Nachricht mit allen Terminen."""
    group = [row for row in proposals or [] if row]
    if event not in (SCHEDULE_GROUP_EVENTS if len(group) > 1 else SCHEDULE_EVENTS):
        return 0
    tournament, registrations, regs_by_id = await _match_context(db, match)
    others = [reg for reg in registrations if reg.get("id") != actor_registration_id]
    recipient_ids = await responsible_user_ids(db, others) - {actor_id}
    if not recipient_ids:
        return 0
    who = _name(regs_by_id.get(actor_registration_id), "Die Gegenseite") if actor_registration_id else "Die Turnierleitung"
    if len(group) > 1:
        title, sentence, joiner = SCHEDULE_GROUP_EVENTS[event]
        text = sentence.format(who=who, count=_COUNT_WORDS.get(len(group), str(len(group))), when=_when_list(group, joiner))
        dedupe = f"match-schedule-group:{group[0].get('group_id') or proposal.get('id')}:{event}"
    else:
        title, sentence = SCHEDULE_EVENTS[event]
        text = sentence.format(who=who, when=_when_text(proposal.get("scheduled_at")))
        dedupe = f"match-schedule:{proposal.get('id')}:{event}"
    if (note or "").strip():
        text = f"{text} Notiz: „{_short(note or '', 120)}“"
    body = f"{tournament.get('title') or 'Turnier'} · {match_title(match, regs_by_id)}: {text}"
    meta = {"category": "match_reminders", "dedupe_key": dedupe,
            "match_id": match.get("id"), "tournament_id": match.get("tournament_id"), "reason": f"schedule_{event}"}
    sent = 0
    for user in await users_for(db, recipient_ids):
        if await create_user_notification(user["id"], title, body, url=f"/matches/{match.get('id')}",
                                          kind="match_schedule", meta=meta):
            sent += 1
    return sent


def _plan_change_text(changes: dict) -> str:
    parts = []
    if "scheduled_at" in changes:
        moved_to = changes["scheduled_at"].get("to")
        parts.append(f"Die Turnierleitung hat den Termin auf {_when_text(moved_to)} gelegt." if moved_to else
                     "Die Turnierleitung hat den festen Termin aufgehoben – es gilt wieder die Terminregel.")
    if "best_of" in changes:
        best_of = changes["best_of"].get("to")
        parts.append(f"Die Turnierleitung hat dieses Spiel auf Best of {best_of} gestellt." if best_of else
                     "Für dieses Spiel gilt wieder das Best of der Staffel.")
    return " ".join(parts)


async def notify_lead_plan_change(db, match: dict, changes: dict, *, actor_id: str | None, token: str) -> int:
    """Die Turnierleitung hat Termin oder Best of eines Spiels geändert (#2201): die Verantwortlichen beider Seiten
    erfahren es sofort. Je Änderung eine Nachricht (``token``), dieselbe Änderung erreicht diese Stelle nicht zweimal."""
    tournament, registrations, regs_by_id = await _match_context(db, match)
    recipient_ids = await responsible_user_ids(db, registrations) - {actor_id}
    body = f"{tournament.get('title') or 'Turnier'} · {match_title(match, regs_by_id)}: {_plan_change_text(changes)}"
    meta = {"category": "match_reminders", "dedupe_key": f"match-plan:{match.get('id')}:{token}", "match_id": match.get("id"),
            "tournament_id": match.get("tournament_id"), "reason": "schedule_lead_changed"}
    title = "Termin geändert" if "scheduled_at" in changes else "Spiel geändert"
    sent = 0
    for user in await users_for(db, recipient_ids):
        if await create_user_notification(user["id"], title, body, url=f"/matches/{match.get('id')}", kind="match_schedule", meta=meta):
            sent += 1
    return sent


# ---------------------------------------------------------------- Dispute (#1134)

def _short(text: str, limit: int = 120) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def lead_url(tournament: dict, match: dict, case: str) -> str:
    """Wohin die Turnierleitung springt (#1158, #1160): ihre Ansicht mit genau diesem Fall."""
    key = tournament.get("slug") or tournament.get("id") or match.get("tournament_id")
    return f"/tournaments/{key}/leitung?fall={case}-{match.get('id')}"


async def notify_dispute_opened(db, match: dict, dispute: dict, actor_id: str | None,
                                actor_registration_id: str | None) -> int:
    """Ein Dispute ist da (#1134): die Turnierleitung mit Ergebnis-Recht für dieses Spiel bekommt sofort Bescheid -
    mit dem Grund, den nur sie sieht. Alle anderen Spieler des Spiels (#1136: bei Teams jedes Mitglied) erfahren, dass
    geprüft wird - ohne den Grund, im Postfach, per Push und, wenn sie es zulassen, per Mail. Niemand sonst."""
    tournament, registrations, regs_by_id = await _match_context(db, match)
    tournament_title = tournament.get("title") or "Turnier"
    title_text = match_title(match, regs_by_id)
    who = _name(regs_by_id.get(actor_registration_id), "Eine Seite") if actor_registration_id else "Die Turnierleitung"
    path = f"/matches/{match.get('id')}"
    dedupe = f"match-dispute:{match.get('id')}:{dispute.get('at')}"
    from services.match_disputes import category_label

    # „Problem melden“ (#1158): der Grund zum Antippen steht vorn; der Knopf führt direkt zur Karte in der Ansicht
    # „Turnierleitung“, wo Meldung, Foto und Ergebnis stehen.
    reason_text = f"{category_label(dispute.get('category'))}: " if dispute.get("category") else ""
    sent = 0
    for user_id in sorted(await result_staff_user_ids(db, match) - {actor_id}):
        if await create_user_notification(
            user_id,
            "Dispute: bitte prüfen",
            f"{tournament_title} · {title_text}: {who} widerspricht – {reason_text}„{_short(dispute.get('reason') or '')}“ "
            "Bitte prüfen und entscheiden.",
            url=lead_url(tournament, match, "ds"),
            kind="match_attention",
            meta={"category": "tournament_updates", "dedupe_key": dedupe, "match_id": match.get("id"),
                  "tournament_id": match.get("tournament_id"), "reason": "dispute"},
        ):
            sent += 1
    absolute_url = await build_public_url(path)
    for user in await users_for(db, await player_user_ids(db, registrations) - {actor_id}):
        if await create_user_notification(
            user["id"],
            "Dispute zu deinem Spiel",
            f"{tournament_title} · {title_text}: Es wurde ein Dispute gemeldet. Die Turnierleitung prüft und entscheidet.",
            url=path,
            kind="match_dispute",
            meta={"category": "match_reminders", "dedupe_key": dedupe, "match_id": match.get("id"),
                  "tournament_id": match.get("tournament_id")},
        ):
            sent += 1
        try:
            await send_user_template(
                user, "dispute_opened", tournament_title=tournament_title, url=absolute_url,
                dedupe_key=f"{dedupe}:{user['id']}:mail",
                mail_meta={"kind": "dispute_opened", "match_id": match.get("id"), "user_id": user["id"]},
            )
        except Exception as exc:  # noqa: BLE001 - eine Mail hält keinen Dispute auf
            logger.warning("Dispute mail failed for match=%s type=%s", _log_safe(match.get("id")), type(exc).__name__)
    return sent


async def notify_dispute_kept(db, match: dict, note: str | None, actor_id: str | None, decided_at: str) -> int:
    """Die Turnierleitung hat entschieden: das Ergebnis bleibt (#1158). Beide Seiten bekommen es - wie „Dispute
    entschieden“ jedes Mitglied (#1136), im Postfach, per Push und, wenn sie es zulassen, per Mail."""
    tournament, registrations, regs_by_id = await _match_context(db, match)
    tournament_title = tournament.get("title") or "Turnier"
    has_result = bool(match.get("results"))
    summary = results_summary(match.get("results"), regs_by_id) if has_result else ""
    decision = f"Das Ergebnis bleibt: {summary}" if has_result else "Das Spiel geht weiter wie geplant."
    if (note or "").strip():
        decision = f"{decision} Begründung: {_short(note or '', 200)}"
    path = f"/matches/{match.get('id')}"
    dedupe = f"match-dispute-kept:{match.get('id')}:{decided_at}"
    absolute_url = await build_public_url(path)
    sent = 0
    for user in await users_for(db, await player_user_ids(db, registrations) - {actor_id}):
        if await create_user_notification(
            user["id"],
            "Dispute entschieden",
            f"{tournament_title} · {match_title(match, regs_by_id)}: Die Turnierleitung hat entschieden. {decision}",
            url=path,
            kind="match_result",
            meta={"match_id": match.get("id"), "tournament_id": match.get("tournament_id"), "dedupe_key": dedupe,
                  "dispute_resolved": True, "decision": "keep"},
        ):
            sent += 1
        try:
            await send_user_template(
                user, "dispute_resolved", tournament_title=tournament_title, decision=decision, url=absolute_url,
                dedupe_key=f"{dedupe}:{user['id']}:mail",
                mail_meta={"kind": "dispute_resolved", "match_id": match.get("id"), "user_id": user["id"]},
            )
        except Exception as exc:  # noqa: BLE001 - eine Mail hält keine Entscheidung auf
            logger.warning("Dispute decision mail failed for match=%s type=%s", _log_safe(match.get("id")), type(exc).__name__)
    return sent
