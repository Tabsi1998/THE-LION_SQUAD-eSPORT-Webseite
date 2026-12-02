"""Absage einer einzelnen Staffel zurücknehmen (#2766, wie Entscheidung Nr. 310; docs/LIGA.md „Staffel: Absage zurücknehmen“).

Das Gegenstück zu „Staffel absagen“ (Staffel-Seite, ``POST /tournaments/{id}/status`` mit ``cancelled``) - nach demselben Muster wie das
Zurücknehmen einer Season-Absage (``league_season_cancel.restore``): Vorschau, Pflichtgrund, eine Nachricht an alle Betroffenen, Protokoll,
Fortsetzen nach einem Abbruch.

**Was das Absagen einer einzelnen Staffel verändert** (seit #2120 unverändert, auch in Season 1): nur den Stand der Staffel
(``status: cancelled``, eine laufende Pause wird abgerechnet und fällt weg), dazu ein Protokolleintrag ``tournament.status.change`` mit
``previous_status`` und die Nachricht „Turnier abgesagt“ an die Spieler der aktiven Anmeldungen. Anmeldungen, Anträge, Zuteilungen,
Spielplan und Spiele bleiben, wie sie sind - und eine abgesagte Staffel nimmt niemanden neu auf (``squad_registration``). Der Grund steht
nur in der Nachricht. Seit #2766 hält das Absagen dazu fest (``staffel_cancel``): Stand davor, Grund, wer und wann, die Kennungen der
aktiven Anmeldungen und ihre Zahl, eine Pause bis.

**Zurücknehmen** bringt die Staffel auf ihren Stand von vorher (vor dem Start der Entwurf, danach Spielbetrieb oder Pausiert). Weil das
Absagen nichts mitgenommen hat, kommt nichts zurück, was die Leitung inzwischen von Hand herausgenommen hat - Anmeldungen, Spiele und
Ergebnisse bleiben unberührt. Die Zeit der Absage zählt wie eine Pause nicht als Spielzeit (``match_pause.settle_pause``), und keine
Frist läuft in ihr weiter (Fabian, 02.12.2026): ``deadline_rests`` am Turnier verlängert berechnete Fristen (``matchday_schedule.
after_rests``), gespeicherte verschiebt ``_shift_stored`` einmal. Erneut absagen geht erst, wenn ein offenes Zurücknehmen fortgesetzt ist.
Altdaten ohne ``staffel_cancel`` lesen den Stand aus dem Protokoll; fehlt er auch dort, kommt die Staffel ohne festen Spielplan als
Entwurf, mit festem Spielplan pausiert zurück - und die Vorschau sagt es. Die Felder der Absage wandern nach ``staffel_cancel_history``.

**Nicht hier:** Ist die Season abgesagt, kommt zuerst die Season zurück. Eine mit der Season abgesagte Staffel (``cancelled_with_season``)
kommt nur mit der Season zurück (``league_season_cancel``).
"""
from __future__ import annotations

import logging
from datetime import timedelta

from models import now_utc
from services import league_participants, league_service
from services.date_text import as_utc
from services.league_mail import send_league_mail
from services.league_season_cancel import BUSY, LOCK_WAIT_SECONDS, TELLING_MINUTES, clean_reason, sentence
from services.league_service import CANCELLED, LeagueProblem
from services.log_safe import log_safe
from services.matchday_schedule import DEADLINE_RESTS
from services.mutation_lock import MutationLockBusy, league_season_resource, mutation_lock, tournament_write_resource

logger = logging.getLogger("tls.league_staffel_restore")

SNAPSHOT = "staffel_cancel"
HISTORY = "staffel_cancel_history"
# Der feste Zeitpunkt eines laufenden Zurücknehmens (Review #2766) - gesetzt vor dem ersten Schreiben, weg mit dem Zurückschreiben.
RESTORING = "staffel_restoring_at"
# Wer von der Absage betroffen war: dieselben Stände wie die Nachricht „Turnier abgesagt“ (``CANCEL_NOTIFIED_STATUSES``).
AFFECTED_STATUSES = ("pending", "approved", "checked_in", "waitlist")
SEAT_STATUSES = ("pending", "approved", "checked_in")
BACK_STATUSES = frozenset({"draft", "live", "paused"})
FINISHED_BEFORE = frozenset({"completed", "results_published", "archived"})
OPEN_MATCH_STATUSES = ("pending", "ready", "scheduled", "in_progress", "running", "waiting_result")
NOTE_KIND = "tournament_registration"
NOTE_REASON = "league_staffel_restored"

NOT_CANCELLED = "Diese Staffel ist nicht abgesagt – es gibt keine Absage zurückzunehmen."
NOT_A_STAFFEL = "Das ist keine Liga-Staffel."
SEASON_FIRST = ("Die Season ist abgesagt – nimm zuerst auf der Season-Seite die Absage der Season zurück. Danach holst du diese Staffel "
                "hier einzeln zurück.")
WITH_SEASON = ("Diese Staffel wurde mit der Season abgesagt – sie kommt mit der Season zurück: auf der Season-Seite „Zurücknehmen "
               "fortsetzen“.")
SEASON_CLOSED = ("Die Season ist beendet oder archiviert – darin holst du keine Staffel zurück. Soll die Staffel doch gespielt werden, "
                 "stell zuerst auf der Season-Seite im Reiter „Überblick“ den Stand der Season zurück (etwa auf „Läuft“); danach geht das "
                 "Zurücknehmen hier.")
RESTORE_OPEN = ("Das Zurücknehmen der letzten Absage ist noch nicht ganz durchgelaufen – erst im Überblick „Zurücknehmen fortsetzen“, "
                "dann kannst du wieder absagen.")
RESTS = "Offene Fristen verlängern sich um {span} – um die Dauer der Absage. Nichts wird deswegen sofort gewertet oder als überfällig gemeldet."
NO_RESTS = ("Wann abgesagt wurde, ist nicht festgehalten – offene Fristen verlängern sich darum nicht. Prüf nach dem Zurücknehmen offene "
            "Meldungen und Terminvorschläge.")
START_PAST = ("Der Start der Staffel ({date}) liegt in der Vergangenheit – die ersten Spielwochen sind schon vorbei. Setz in der Season neue "
              "Termine und übertrag sie („Vorgaben übertragen“), bevor du „Liga starten“ drückst.")
STAFFEL_CLOSED = "Diese Staffel ist abgeschlossen – der Endstand steht. Zurückholen geht nicht."
LOCKED = "Diese Staffel ist gesperrt – erst im Reiter „Einstellungen“ entsperren, dann zurücknehmen."
FINISHED = "Diese Staffel war schon beendet oder archiviert, bevor sie abgesagt wurde – die Absage lässt sich nicht zurücknehmen."
OVERBOOKED = ("Seit der Absage {came} – zusammen wären es {have} bei {places} Plätzen. Nimm zuerst im Reiter „Teilnehmer“ heraus, wer "
              "zu viel ist, dann geht das Zurücknehmen.")
ALREADY_RESTORED = "Die Absage ist schon zurückgenommen – alle haben Bescheid, es gibt nichts mehr zu tun."
GUESSED_DRAFT = "Der Stand von vor der Absage ist nicht festgehalten – die Staffel kommt als „Vor dem Start“ zurück. Prüf sie danach."
GUESSED_PAUSED = ("Der Stand von vor der Absage ist nicht festgehalten. Die Staffel hat schon einen festen Spielplan – sie kommt als "
                  "„Pausiert“ zurück, und du entscheidest, wann es weitergeht.")
NO_CUTOFF = ("Wann abgesagt wurde, ist nicht festgehalten – die Nachricht geht an alle, die jetzt in der Staffel stehen.")
REMOVED = "{count} seit der Absage herausgenommen – {verb} draußen und {hears} nichts."
OLD_DATES = ("Spielwochen und Termine sind die von vorher – prüf im Reiter „Spielplan“, ob du offene Spiele verschieben musst.")
RESUME = ("Ein früheres Zurücknehmen ist nicht ganz durchgelaufen – die Staffel steht schon wieder, aber noch nicht alle haben Bescheid. "
          "„Zurücknehmen fortsetzen“ holt das nach; wer schon Bescheid bekommen hat, bekommt keine zweite Nachricht.")
STATE_WORDS = {"draft": "Vor dem Start", "live": "Spielbetrieb", "paused": "Pausiert"}


def _plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _name(tournament: dict) -> str:
    context = tournament.get("league_context") or {}
    return f"Staffel {context.get('staffel')}" if context.get("staffel") else (tournament.get("title") or "Die Staffel")


# ---------------------------------------------------------------- Absagen: der Schnappschuss (#2766)

async def snapshot(db, tournament: dict, previous: str | None, reason: str | None, actor_id: str | None) -> dict:
    """Was das Absagen einer Staffel festhält, damit „Absage zurücknehmen“ den Stand von vorher kennt: Stand, Grund, wer und wann, die
    aktiven Anmeldungen (nur Kennungen) und ihre Zahl, eine Pause bis. Für ``$set`` am Turnier - im selben Schreiben wie der Stand."""
    rows = await db.tournament_registrations.find({"tournament_id": tournament["id"], "status": {"$in": list(AFFECTED_STATUSES)}},
                                                  {"_id": 0, "id": 1, "status": 1}).to_list(5000)
    clean = " ".join(str(reason or "").split())[:500] or None
    seated = sorted(row["id"] for row in rows if row.get("status") in SEAT_STATUSES)
    return {"status_before": previous or "draft", "reason": clean, "cancelled_at": now_utc().isoformat(), "cancelled_by": actor_id,
            "registration_ids": sorted(row["id"] for row in rows), "seat_ids": seated, "seats": len(seated),
            **({"paused_until": tournament["paused_until"]} if previous == "paused" and tournament.get("paused_until") else {})}


def cancel_problem(tournament: dict, status: str | None) -> str | None:
    """Erneut absagen, solange ein Zurücknehmen offen ist (Review #2766, N1): erst fortsetzen - sonst bekämen Betroffene ohne Nachricht zum
    Zurücknehmen schon die nächste Absage, und der offene Eintrag bliebe liegen."""
    if status != CANCELLED or tournament.get("status") == CANCELLED:
        return None
    entry = _last_restore(tournament)
    return RESTORE_OPEN if entry is not None and not entry.get("finished_at") else None


# ---------------------------------------------------------------- Stand vor der Absage

async def _cancel_log(db, tid: str) -> dict | None:
    """Der Protokolleintrag der letzten eigenen Absage: ``tournament.status.change`` auf ``cancelled`` - nie der einer Season-Absage."""
    return await db.audit_logs.find_one({"action": "tournament.status.change", "target_id": tid, "data.status": CANCELLED,
                                         "data.via": {"$ne": "season_cancel"}},
                                        {"_id": 0, "actor_id": 1, "created_at": 1, "data": 1}, sort=[("created_at", -1)])


async def _fixed_matches(db, tid: str) -> int:
    return await db.matches_v2.count_documents({"tournament_id": tid, "is_preview": {"$ne": True}})


async def before(db, tournament: dict) -> dict:
    """Der Stand vor der Absage samt Herkunft. Seit #2766 aus ``staffel_cancel``, bei älteren Absagen aus dem Protokoll. Ein Stand vor dem
    Start heißt für eine Staffel immer „Entwurf“ (#2262). Fehlt er ganz: ohne festen Spielplan der Entwurf, mit festem Spielplan pausiert -
    ``guessed``. ``{status, guessed, finished, cancelled_at, cancelled_by, reason, registration_ids, seats, paused_until}``."""
    stored = tournament.get(SNAPSHOT) if isinstance(tournament.get(SNAPSHOT), dict) else None
    if stored:
        previous, info = stored.get("status_before"), {
            "cancelled_at": stored.get("cancelled_at"), "cancelled_by": stored.get("cancelled_by"), "reason": stored.get("reason"),
            "registration_ids": stored.get("registration_ids") if isinstance(stored.get("registration_ids"), list) else None,
            "seat_ids": stored.get("seat_ids") if isinstance(stored.get("seat_ids"), list) else None,
            "seats": stored.get("seats"), "paused_until": stored.get("paused_until")}
    else:
        log = await _cancel_log(db, tournament["id"])
        previous = ((log or {}).get("data") or {}).get("previous_status")
        info = {"cancelled_at": (log or {}).get("created_at"), "cancelled_by": (log or {}).get("actor_id"), "reason": None,
                "registration_ids": None, "seat_ids": None, "seats": None, "paused_until": None}
    if previous in FINISHED_BEFORE:
        return {**info, "status": previous, "guessed": False, "finished": True}
    if previous in league_service.PRE_START_STATUSES:
        return {**info, "status": "draft", "guessed": False, "finished": False}
    if previous in BACK_STATUSES:
        return {**info, "status": previous, "guessed": False, "finished": False}
    guess = "paused" if await _fixed_matches(db, tournament["id"]) else "draft"
    return {**info, "status": guess, "guessed": True, "finished": False}


def _affected(registration: dict, ids: list[str] | None, cutoff: str | None) -> bool:
    """War diese Anmeldung zur Absage da? Mit der Liste von der Absage genau diese, bei Altdaten der Zeitpunkt der Anmeldung gegen den
    der Absage (als Zeitpunkt verglichen; fehlt einer, zählt sie als alt) - wie ``league_season_cancel._before_cancel``."""
    if ids is not None:
        return registration["id"] in set(ids)
    created, cancelled = as_utc(registration.get("created_at")), as_utc(cutoff)
    return not created or not cancelled or created <= cancelled


async def _registrations(db, tid: str, statuses=AFFECTED_STATUSES) -> list[dict]:
    query: dict = {"tournament_id": tid}
    if statuses is not None:
        query["status"] = {"$in": list(statuses)}
    return await db.tournament_registrations.find(query, {"_id": 0, "id": 1, "status": 1, "team_id": 1, "squad_id": 1, "user_id": 1,
                                                          "display_name": 1, "squad_name": 1, "created_at": 1, "updated_at": 1}).to_list(5000)


# ---------------------------------------------------------------- Was dagegen spricht

def _last_restore(tournament: dict) -> dict | None:
    """Der letzte Eintrag in ``staffel_cancel_history``, wenn er ein Zurücknehmen ist und die Staffel seither nicht wieder abgesagt wurde."""
    history = tournament.get(HISTORY) or []
    if tournament.get("status") == CANCELLED or not history or not isinstance(history[-1], dict) or not history[-1].get("restored_at"):
        return None
    return history[-1]


async def rest_open(db, tournament: dict) -> bool:
    """Brach ein Zurücknehmen ab? Die Staffel steht wieder, aber der letzte Eintrag hat noch kein ``finished_at`` - dann fehlen
    Nachrichten oder das Protokoll, und Blatt und Seite bieten „Zurücknehmen fortsetzen“ an."""
    entry = _last_restore(tournament)
    return entry is not None and not entry.get("finished_at")


async def _seat_problem(db, tournament: dict, state: dict) -> str | None:
    """Keine Überbuchung (netto, wie bei der Season): Es zählt die Belegung zur Absage - auch wenn die Staffelgröße seither gesenkt wurde.
    Zu viel ist nur, was seit der Absage einen Platz bekam und über ``max(Plätze, Belegung zur Absage)`` hinaus ginge - auch von der
    Warteliste nachgerückt (Review #2766, N2: gezählt gegen die Anmeldungen, die zur Absage einen Platz hatten, ``seat_ids``). Altdaten
    kennen nur den Zeitpunkt der Anmeldung. Das Zurücknehmen nimmt dann niemanden heraus - die Leitung entscheidet."""
    places = int(tournament.get("max_participants") or 0)
    if not places:
        return None
    rows = await _registrations(db, tournament["id"], SEAT_STATUSES)
    seat_ids = state.get("seat_ids")
    if isinstance(seat_ids, list):
        came = [row for row in rows if row["id"] not in set(seat_ids)]
        at_cancel = len(seat_ids)
    else:
        came = [row for row in rows if not _affected(row, state["registration_ids"], state["cancelled_at"])]
        at_cancel = state["seats"] if isinstance(state.get("seats"), int) else len(rows) - len(came)
    over = min(max(0, len(rows) - max(places, at_cancel)), len(came))
    if not over:
        return None
    solo = league_participants.is_solo_staffel(tournament)
    word = _plural(len(came), "Spieler" if solo else "Co-Team", "Spieler" if solo else "Co-Teams")
    return OVERBOOKED.format(came=f"{'ist' if len(came) == 1 else 'sind'} {word} dazugekommen", have=len(rows), places=places)


async def problems(db, tournament: dict, season: dict | None, state: dict | None = None) -> list[str]:
    """Was gegen das Zurücknehmen spricht. Leer heißt: es geht."""
    if tournament.get("status") != CANCELLED:
        return [NOT_CANCELLED]
    if (season or {}).get("status") == CANCELLED:
        return [SEASON_FIRST]
    if tournament.get("cancelled_with_season"):
        return [WITH_SEASON]
    if (season or {}).get("status") in ("completed", "archived"):
        return [SEASON_CLOSED]
    if isinstance(tournament.get("final_table"), dict):
        return [STAFFEL_CLOSED]
    if tournament.get("locked_at"):
        return [LOCKED]
    state = state or await before(db, tournament)
    if state["finished"]:
        return [FINISHED]
    seat = await _seat_problem(db, tournament, state)
    return [seat] if seat else []


# ---------------------------------------------------------------- Vorschau

def span_text(begin, end) -> str:
    """Die Dauer der Absage in Worten: „3 Tage“, „1 Tag“, unter einem Tag „5 Stunden“."""
    if not begin or not end or end <= begin:
        return "0 Stunden"
    seconds = (end - begin).total_seconds()
    if seconds >= 86400:
        days = round(seconds / 86400)
        return _plural(days, "Tag", "Tage")
    return _plural(max(1, round(seconds / 3600)), "Stunde", "Stunden")


def start_past(tournament: dict, now=None) -> str | None:
    """Liegt das Ende der ersten Spielwoche einer abgesagten bzw. zurückgeholten Staffel vor dem Start schon in der Vergangenheit (Review
    #2766, p9)? Dann der Starttag als Text - für die Vorschau beim Zurücknehmen und die Planung vor „Liga starten“. Sonst ``None``. Nur
    für Staffeln mit einer Absage: Eine gewöhnliche Staffel mit früherem Season-Start (etwa die Abnahme mit festem Kalender) bleibt ohne
    Hinweis wie bisher."""
    from services.date_text import format_moment
    from services.matchday_schedule import matchday_settings

    start = as_utc(tournament.get("start_date"))
    if not start or tournament.get("status") not in league_service.PRE_START_STATUSES | {CANCELLED}:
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


async def _audience(db, tournament: dict, entry_ids: list[str] | None, cutoff: str | None, told: set[str] = frozenset()) \
        -> tuple[dict[str, list[str]], list[dict]]:
    """Wer „Staffel findet doch statt“ hört - dieselben Personen wie bei der Absage: alle Spieler der Anmeldungen, die zur Absage aktiv
    waren und es noch sind. Wer inzwischen herausgenommen wurde oder neu dazukam, hört nichts. ``(Person → Namen, Anmeldungen)``."""
    from services.match_audience import player_user_ids, users_for

    rows = [row for row in await _registrations(db, tournament["id"]) if _affected(row, entry_ids, cutoff)]
    out: dict[str, list[str]] = {}
    for row in rows:
        if row["id"] in told:
            continue
        name = row.get("display_name") or row.get("squad_name") or ("Spieler" if league_participants.is_solo_staffel(tournament) else "Co-Team")
        for user in await users_for(db, await player_user_ids(db, [row])):
            if name not in out.setdefault(user["id"], []):
                out[user["id"]].append(name)
    return out, rows


async def _removed(db, tournament: dict, state: dict) -> int:
    """Zur Absage aktiv, inzwischen von Hand herausgenommen - bleibt draußen."""
    rows = await _registrations(db, tournament["id"], None)
    ids, cutoff = state["registration_ids"], as_utc(state["cancelled_at"])
    if ids is not None:
        return sum(1 for row in rows if row["id"] in set(ids) and row.get("status") not in AFFECTED_STATUSES)
    return sum(1 for row in rows if row.get("status") not in AFFECTED_STATUSES and cutoff and _affected(row, None, state["cancelled_at"])
               and (as_utc(row.get("updated_at")) or cutoff) > cutoff)


async def restore_plan(db, league: dict, season: dict, tournament: dict) -> dict:
    """Was das Zurücknehmen täte - für das Bestätigungsblatt. Liest nur. Brach ein Zurücknehmen ab, zeigt sie den Rest (``resume``)."""
    resume = await rest_open(db, tournament)
    entry = _last_restore(tournament) or {}
    if resume:
        state = {"status": tournament.get("status"), "guessed": bool(entry.get("guessed")), "cancelled_at": entry.get("cancelled_at"),
                 "reason": entry.get("cancel_reason"), "registration_ids": entry.get("registration_ids"), "seats": entry.get("seats")}
        found = [SEASON_FIRST] if season.get("status") == CANCELLED else []
    else:
        state = await before(db, tournament) if tournament.get("status") == CANCELLED else None
        found = await problems(db, tournament, season, state)
    hints = [RESUME] if resume else []
    solo = league_participants.is_solo_staffel(tournament)
    people: dict = {}
    rows: list = []
    removed = 0
    fixed = await _fixed_matches(db, tournament["id"])
    open_fixed = await db.matches_v2.count_documents({"tournament_id": tournament["id"], "is_preview": {"$ne": True},
                                                     "status": {"$in": list(OPEN_MATCH_STATUSES)}})
    if state:
        if state.get("guessed") and not resume:
            hints.append(GUESSED_PAUSED if state["status"] == "paused" else GUESSED_DRAFT)
        if not state.get("cancelled_at"):
            hints.append(NO_CUTOFF)
        told = set(entry.get("told_registrations") or [])
        people, rows = await _audience(db, tournament, state.get("registration_ids"), state.get("cancelled_at"), told)
        if not resume:
            removed = await _removed(db, tournament, state)
            if removed:
                hints.append(REMOVED.format(count=_plural(removed, "Spieler" if solo else "Co-Team", "Spieler" if solo else "Co-Teams"),
                                            verb="bleibt" if removed == 1 else "bleiben", hears="hört" if removed == 1 else "hören"))
        if state["status"] in ("live", "paused") and open_fixed:
            hints.append(OLD_DATES)
            if not resume:
                hints.append(RESTS.format(span=span_text(as_utc(state["cancelled_at"]), now_utc())) if state.get("cancelled_at") else NO_RESTS)
        if state["status"] == "draft" and not resume:
            start = start_past(tournament)
            if start:
                hints.append(START_PAST.format(date=start))
    return {
        "tournament_id": tournament["id"], "name": _name(tournament), "season_id": season["id"],
        "cancelled": tournament.get("status") == CANCELLED, "restored": bool(entry) and not resume, "resume": resume,
        "can_restore": not found and (resume or tournament.get("status") == CANCELLED), "problems": found,
        "kind": league_participants.SOLO if solo else "team",
        "status": (state or {}).get("status"), "guessed": bool((state or {}).get("guessed")),
        "cancel_reason": (state or {}).get("reason"), "cancelled_at": (state or {}).get("cancelled_at"),
        "registrations": len(rows), "removed": removed, "people": len(people),
        "matches": {"fixed": fixed, "open": open_fixed}, "hints": hints,
    }


# ---------------------------------------------------------------- Zurücknehmen

async def restore(db, league: dict, season: dict, tournament: dict, reason, actor: dict) -> dict:
    """Die Absage zurücknehmen. Wirft ``LeagueProblem`` (422 Grund, 409 nicht abgesagt, Season abgesagt, überbucht oder besetzt). Ein
    zweites Zurücknehmen - auch gleichzeitig - ändert nichts mehr, holt aber nach, was ein Abbruch liegen ließ (``already``)."""
    text = clean_reason(reason)
    tid = tournament["id"]
    try:
        async with mutation_lock(db, tournament_write_resource(tid), wait_seconds=LOCK_WAIT_SECONDS):
            async with mutation_lock(db, league_season_resource(season["id"]), wait_seconds=LOCK_WAIT_SECONDS):
                result = await _restore_locked(db, season["id"], tid, text, actor)
    except MutationLockBusy:
        raise LeagueProblem(BUSY, 409) from None
    from services.change_events import reset_scope_cache

    reset_scope_cache()
    entry = _last_restore(result["tournament"]) or {}
    if result["already"] and entry.get("finished_at"):
        # Schon fertig zurückgenommen: keine Nachricht, kein Protokoll noch einmal.
        return {**result, "notified": 0, "message": ALREADY_RESTORED}
    told = await _tell(db, league, season, tid)
    await _finish(db, league, season, tid, told=told)
    fresh = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    return {**result, "tournament": fresh, "notified": told or 0}


def _entry_path(tournament: dict) -> tuple[str, dict]:
    """Der Pfad des letzten Eintrags in ``staffel_cancel_history`` und die Bedingung, die genau ihn trifft."""
    index = len(tournament[HISTORY]) - 1
    at = f"{HISTORY}.{index}"
    return at, {"id": tournament["id"], f"{at}.restored_at": tournament[HISTORY][index]["restored_at"]}


async def _restore_locked(db, season_id: str, tid: str, text: str, actor: dict) -> dict:
    fresh = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    season = await league_service.get_season(db, season_id)
    if fresh.get("status") == CANCELLED:
        state = await before(db, fresh)
        found = await problems(db, fresh, season, state)
        if found:
            raise LeagueProblem(found[0], 409)
        # Review #2766: Der Zeitpunkt des Zurücknehmens steht fest, bevor etwas geschrieben wird - ein Fortsetzen nimmt denselben. Erst die
        # gespeicherten Spieler-Fristen verschieben, solange die Staffel noch abgesagt ist (die Zeit-Jobs lassen dort keine Spieler-Frist
        # auslaufen), dann den Stand zurückschreiben.
        restoring = await _restoring_at(db, fresh)
        if as_utc(state.get("cancelled_at")) and as_utc(restoring) > as_utc(state["cancelled_at"]):
            await _shift_stored(db, tid, as_utc(state["cancelled_at"]), as_utc(restoring), state["cancelled_at"])
        wrote = await _write_back(db, fresh, state, text, actor, restoring)
        fresh = await db.tournaments.find_one({"id": tid}, {"_id": 0})
        if not wrote:
            if _last_restore(fresh) is None:
                raise LeagueProblem(NOT_CANCELLED, 409)
        return {"already": not wrote, "tournament": fresh, "status": fresh.get("status"),
                "hints": [GUESSED_PAUSED if state["status"] == "paused" else GUESSED_DRAFT] if wrote and state["guessed"] else []}
    entry = _last_restore(fresh)
    if entry is None:
        raise LeagueProblem(NOT_CANCELLED, 409)
    if season.get("status") == CANCELLED:
        raise LeagueProblem(SEASON_FIRST, 409)
    at, match = _entry_path(fresh)
    if not entry.get("finished_at"):
        # Brach ein Lauf nach dem Zurückschreiben ab (Review #2766, M1), holt das Fortsetzen nach, was danach kam: Protokoll des Stands,
        # Spielzeit und gespeicherte Fristen - alles über feste Schlüssel bzw. Merker, also nie doppelt.
        await _status_log(db, fresh, entry)
        moved = await _after_back(db, fresh, entry)
        # Fortgesetzt (N4, wie bei der Season) heißt: Ein früherer Lauf brach ab - es kam noch etwas nach, oder es fehlen Nachrichten. Ein
        # Doppelklick ist es nicht, auch nicht in der Lücke zwischen Verschicken und Abschluss.
        telling = as_utc(entry.get("telling_until"))
        unfinished = not (telling and telling > now_utc()) and await _messages_open(db, fresh, entry)
        change = {f"{at}.telling_until": (now_utc() + timedelta(minutes=TELLING_MINUTES)).isoformat()}
        if moved or unfinished:
            change[f"{at}.resumed_by"] = actor.get("id")
        await db.tournaments.update_one(match, {"$set": change})
        fresh = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    return {"already": True, "tournament": fresh, "status": fresh.get("status"), "hints": []}


def _status_log_id(tournament: dict) -> str:
    return f"tournament.status.change:staffel_restore:{tournament['id']}:{len(tournament.get(HISTORY) or [])}"


async def _status_log(db, tournament: dict, entry: dict) -> None:
    """Das Protokoll des Stands (``tournament.status.change`` mit ``via: staffel_restore``) mit festem Schlüssel je Staffel und Runde -
    Zurückschreiben und Fortsetzen schreiben es nie zweimal (Review #2766, M1)."""
    await db.audit_logs.update_one(
        {"id": _status_log_id(tournament)},
        {"$setOnInsert": {"action": "tournament.status.change", "actor_id": entry.get("restored_by"), "target_id": tournament["id"],
                          "created_at": entry.get("restored_at"),
                          "data": {"previous_status": CANCELLED, "status": entry.get("status_before"), "via": "staffel_restore",
                                   "reason": entry.get("restore_reason"), "guessed": bool(entry.get("guessed")),
                                   "season_id": (tournament.get("league_context") or {}).get("season_id")}}},
        upsert=True)


async def _after_back(db, tournament: dict, entry: dict) -> int:
    return await after_restore(db, tournament["id"], entry.get("status_before"), entry.get("cancelled_at"), entry.get("restored_at"))


async def after_restore(db, tid: str, status: str | None, cancelled_at: str | None, restored_at: str | None) -> int:
    """Nach dem Zurückholen einer Staffel - einzeln oder mit der Season (``league_season_cancel``): Die Dauer der Absage zählt für die
    Spieler nicht (Fabian, 02.12.2026). Gespeicherte Spieler-Fristen (Antwortfrist auf Terminvorschläge, laufendes Veto, Einspruch gegen
    Strafen dieser Staffel) rücken um die Dauer nach hinten - je Spiel bzw. Strafe einmal (``rest_shifted_for``), damit nach dem
    Zurücknehmen nichts auf einmal ausläuft. Kommt die Staffel in den Spielbetrieb (live oder pausiert), dazu ``deadline_rests`` am Turnier
    für alle berechneten Spieler-Fristen (``matchday_schedule.after_rests``) und die Spielzeit laufender Spiele wie nach einer Pause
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


async def _restoring_at(db, fresh: dict) -> str:
    """Der Zeitpunkt dieses Zurücknehmens (``staffel_restoring_at``), festgehalten vor dem ersten Schreiben. Solange die Staffel noch
    abgesagt ist, dauert die Absage an: Auch ein Fortsetzen nach einem Abbruch vor dem Zurückschreiben nimmt jetzt - die schon verschobenen
    Fristen rücken nur um die Zeit seither nach (``rest_shifted_to``), und ``deadline_rests`` endet am tatsächlichen Zurückschreiben
    (Review #2766)."""
    stamp = now_utc().isoformat()
    await db.tournaments.update_one({"id": fresh["id"], "status": CANCELLED}, {"$set": {RESTORING: stamp}})
    return stamp


async def _write_back(db, fresh: dict, state: dict, text: str, actor: dict, stamp: str) -> bool:
    """Die Staffel auf ihren Stand davor - die Felder der Absage wandern nach ``staffel_cancel_history``. Bedingung: noch abgesagt und
    nicht mit der Season (gleichzeitig gewinnt genau einer). ``stamp``: der feste Zeitpunkt des Zurücknehmens (``_restoring_at``). Danach:
    Protokoll des Stands und die Zeit der Absage als Pause."""
    now = now_utc()
    status = state["status"]
    entry = {"status_before": status, "guessed": state["guessed"], "cancel_reason": state.get("reason"), "cancelled_at": state.get("cancelled_at"),
             "cancelled_by": state.get("cancelled_by"), "restored_at": stamp, "restored_by": actor.get("id"), "restore_reason": text,
             "telling_until": (now + timedelta(minutes=TELLING_MINUTES)).isoformat(),
             **({"registration_ids": state["registration_ids"]} if isinstance(state.get("registration_ids"), list) else {}),
             **({"seats": state["seats"]} if isinstance(state.get("seats"), int) else {})}
    change: dict = {"$set": {"status": status, "updated_at": now.isoformat()}, "$unset": {SNAPSHOT: "", RESTORING: ""}, "$push": {HISTORY: entry}}
    if status in ("live", "paused") and as_utc(state.get("cancelled_at")):
        # Fristen ruhen für die Dauer der Absage (Fabian, 02.12.2026) - im selben Schreiben wie der Stand, darum nie halb.
        change["$push"][DEADLINE_RESTS] = {"from": state["cancelled_at"], "to": stamp}
    if status == "paused":
        # Wieder pausiert: Die Pause beginnt jetzt; eine „Pause bis“ von der Absage gilt, solange sie in der Zukunft liegt.
        change["$set"]["paused_at"] = stamp
        until = as_utc(state.get("paused_until"))
        if until and until > as_utc(stamp):
            change["$set"]["paused_until"] = state["paused_until"]
    written = await db.tournaments.update_one({"id": fresh["id"], "status": CANCELLED, "cancelled_with_season": {"$ne": True}}, change)
    if not written.modified_count:
        return False
    current = await db.tournaments.find_one({"id": fresh["id"]}, {"_id": 0})
    entry = _last_restore(current) or entry
    await _status_log(db, current, entry)
    # Bricht es ab hier ab, holt „Zurücknehmen fortsetzen“ beides nach (``_restore_locked``).
    await _after_back(db, current, entry)
    return True


# ---------------------------------------------------------------- Nachricht und Abschluss

STATE_SENTENCES = {
    "draft": "Die Staffel steht wieder vor dem Start – Spielplan und Termine bekommt {you} wie gewohnt.",
    "live": "Der Spielbetrieb geht weiter – Spiele und Ergebnisse von vorher gelten.",
    "paused": "Die Staffel ist pausiert – wann es weitergeht, sagt die Liga-Leitung.",
}


def texts(league: dict, season: dict, tournament: dict, names: list[str], reason: str) -> tuple[str, str]:
    """„Staffel findet doch statt“ an eine Person: Staffel, Grund, für wen, wie es weitergeht. Solo per Du."""
    from services.league_applications import _season_title

    title = f"{_name(tournament)} in {_season_title(league, season)}".strip()
    head = f"Die Liga-Leitung hat die Absage von {title} zurückgenommen – die Staffel findet doch statt. Grund: {sentence(reason or 'ohne Angabe')}"
    status = tournament.get("status") or "draft"
    if league_participants.is_solo_staffel(tournament):
        state = STATE_SENTENCES.get(status, STATE_SENTENCES["draft"]).format(you="du")
        return "Staffel findet doch statt", f"{head} Deine Anmeldung gilt wieder. {state}"
    state = STATE_SENTENCES.get(status, STATE_SENTENCES["draft"]).format(you="ihr")
    return "Staffel findet doch statt", f"{head} Die Anmeldung von {', '.join(names)} gilt wieder. {state}"


def _key(tid: str, round_no: int, user_id: str) -> str:
    return f"league-staffel-restored:{tid}:{round_no}:{user_id}"


async def _tell(db, league: dict, season: dict, tid: str) -> int | None:
    """Genau eine Nachricht samt Mail je Person (``dedupe_key`` je Staffel, Runde und Person) - wie die Absage über Glocke, Push und Mail,
    nie gesammelt. Danach die Merker (``told_registrations``, nur Kennungen von Anmeldungen). ``None``: abgebrochen."""
    from services.user_notifications import create_user_notification

    try:
        tournament = await db.tournaments.find_one({"id": tid}, {"_id": 0})
        entry = _last_restore(tournament)
        if not entry:
            return 0
        round_no = len(tournament[HISTORY])
        told = set(entry.get("told_registrations") or [])
        # Wer schon Bescheid hat (Merker am Eintrag), bekommt nach einem Abbruch keine zweite Nachricht - dazu hält der ``dedupe_key``.
        people, rows = await _audience(db, tournament, entry.get("registration_ids"), entry.get("cancelled_at"), told)
        page = f"/liga/{league.get('slug')}/{season.get('slug')}"
        sent = 0
        pending = {row["id"] for row in rows if row["id"] not in told}
        if pending:
            for user_id in sorted(people):
                headline, text = texts(league, season, tournament, people[user_id], entry.get("restore_reason") or "")
                key = _key(tid, round_no, user_id)
                if await create_user_notification(user_id, headline, text, url=page, kind=NOTE_KIND,
                                                  meta={"category": "tournament_updates", "reason": NOTE_REASON, "tournament_id": tid,
                                                        "season_id": season["id"], "dedupe_key": key, "unique_dedupe": True, "timely": True}):
                    sent += 1
                await send_league_mail(db, user_id, headline, text, page, f"{key}:mail", never_collect=True)
            await _mark_told(db, tid, pending)
        at, match = _entry_path(tournament)
        await db.tournaments.update_one(match, {"$unset": {f"{at}.telling_until": ""}})
        return sent
    except Exception:  # noqa: BLE001 - zurückgenommen ist gespeichert; „Zurücknehmen fortsetzen“ holt fehlende Nachrichten nach (dedupe_key)
        logger.warning("[liga] Nachricht zum Zurücknehmen der Staffel nicht verschickt: %s", log_safe(tid), exc_info=True)
        try:
            current = await db.tournaments.find_one({"id": tid}, {"_id": 0})
            if _last_restore(current) is not None:
                at, match = _entry_path(current)
                await db.tournaments.update_one(match, {"$unset": {f"{at}.telling_until": ""}})
        except Exception:  # noqa: BLE001 - dann läuft der Merker nach ``TELLING_MINUTES`` ab
            logger.warning("[liga] Merker telling_until nicht gelöscht: %s", log_safe(tid), exc_info=True)
        return None


async def _mark_told(db, tid: str, ids: set[str]) -> None:
    """``told_registrations`` am Eintrag ergänzen - mit Bedingung auf den gelesenen Stand, neu versucht, wenn ein gleichzeitiger Lauf
    dazwischenkam (wie ``league_season_cancel._mark_told_registrations``)."""
    for _attempt in range(5):
        current = await db.tournaments.find_one({"id": tid}, {"_id": 0})
        entry = _last_restore(current)
        if entry is None:
            return
        at, match = _entry_path(current)
        old = entry.get("told_registrations")
        if old is not None and set(old) >= ids:
            return
        condition = {f"{at}.told_registrations": old} if old is not None else {f"{at}.told_registrations": {"$exists": False}}
        if (await db.tournaments.update_one({**match, **condition},
                                            {"$set": {f"{at}.told_registrations": sorted(set(old or []) | ids)}})).modified_count:
            return
    raise RuntimeError("told_registrations: zu viele gleichzeitige Läufe")


async def _messages_open(db, tournament: dict, entry: dict) -> bool:
    _people, rows = await _audience(db, tournament, entry.get("registration_ids"), entry.get("cancelled_at"))
    told = set(entry.get("told_registrations") or [])
    return any(row["id"] not in told for row in rows)


async def _finish(db, league: dict, season: dict, tid: str, *, told: int | None) -> None:
    """Der Abschluss: Brach das Verschicken ab (``told`` ist ``None``) oder fehlen Merker, kein Protokoll - das Fortsetzen kommt wieder
    hierher. Sonst das Protokoll ``league.staffel.restore`` mit festem Schlüssel je Staffel und Runde (Upsert - Doppelklick, Abbruch und
    Fortsetzen schreiben nie zwei), dann ``finished_at``."""
    if told is None:
        return
    tournament = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    entry = _last_restore(tournament)
    if entry is None or await _messages_open(db, tournament, entry) or await shift_open(db, tid, entry.get("cancelled_at"), entry.get("restored_at")):
        return
    at, match = _entry_path(tournament)
    round_no = len(tournament[HISTORY])
    told_ids = entry.get("told_registrations") or []
    people, _rows = await _audience(db, tournament, told_ids, None) if told_ids else ({}, [])
    now = now_utc().isoformat()
    await db.audit_logs.update_one(
        {"id": f"league.staffel.restore:{tid}:{round_no}"},
        {"$setOnInsert": {"action": "league.staffel.restore", "actor_id": entry.get("restored_by"), "target_id": tid, "created_at": now,
                          "data.tournament_id": tid, "data.season_id": season["id"], "data.league_id": league["id"], "data.round": round_no,
                          "data.reason": entry.get("restore_reason"), "data.status": entry.get("status_before"),
                          "data.cancel_reason": entry.get("cancel_reason"), "data.guessed": bool(entry.get("guessed"))},
         "$set": {"data.registrations": len(told_ids), "data.people": len(people), "data.resumed": bool(entry.get("resumed_by"))}},
        upsert=True)
    await db.tournaments.update_one({**match, f"{at}.finished_at": {"$exists": False}},
                                    {"$set": {f"{at}.finished_at": now}, "$unset": {f"{at}.telling_until": ""}})


# ---------------------------------------------------------------- Verwaltung, Konto löschen und Auskunft

PRIVATE_FIELDS = (SNAPSHOT, HISTORY, DEADLINE_RESTS, RESTORING, "cancelled_with_season", "status_before_cancel", "restored_with_season")


async def admin_view(db, tournament: dict) -> dict:
    """Für die Staffel-Seite (nur „Liga verwalten“): Ist sie einzeln oder mit der Season abgesagt, steht ein Zurücknehmen noch aus?"""
    return {"cancelled_with_season": bool(tournament.get("cancelled_with_season")), "pending": await rest_open(db, tournament)}


def strip(tournament: dict) -> None:
    """Was Absage und Zurücknehmen an der Staffel hinterlassen (Kennungen von Leitung und Anmeldungen), steht in keiner Antwort - die
    Verwaltung liest ``staffel_restore`` (``admin_view``)."""
    for field in PRIVATE_FIELDS:
        tournament.pop(field, None)


def export_query(user_id: str) -> dict:
    """Die Staffeln, die die Person als Leitung einzeln abgesagt bzw. deren Absage sie zurückgenommen hat."""
    return {"$or": [{f"{SNAPSHOT}.cancelled_by": user_id}, {f"{HISTORY}.cancelled_by": user_id}, {f"{HISTORY}.restored_by": user_id},
                    {f"{HISTORY}.resumed_by": user_id}]}


def export_row(user_id: str):
    """Nur die eigenen Schritte: absagen bzw. zurücknehmen, wann und mit welchem Grund - ohne Kennungen anderer."""
    def shape(row: dict) -> dict:
        entries = [entry for entry in row.get(HISTORY) or [] if isinstance(entry, dict)]
        current = row.get(SNAPSHOT) if isinstance(row.get(SNAPSHOT), dict) else {}
        steps = [{"action": "cancel", "at": entry.get("cancelled_at"), "reason": entry.get("cancel_reason")}
                 for entry in entries if entry.get("cancelled_by") == user_id]
        if current.get("cancelled_by") == user_id:
            steps.append({"action": "cancel", "at": current.get("cancelled_at"), "reason": current.get("reason")})
        steps += [{"action": "restore", "at": entry.get("restored_at"), "reason": entry.get("restore_reason")}
                  for entry in entries if entry.get("restored_by") == user_id]
        steps += [{"action": "resume", "at": entry.get("finished_at") or entry.get("restored_at"), "reason": None}
                  for entry in entries if entry.get("resumed_by") == user_id]
        return {"tournament_id": row.get("id"), "season_id": (row.get("league_context") or {}).get("season_id"), "title": row.get("title"),
                "my_steps": sorted(steps, key=lambda step: str(step.get("at") or ""))}
    return shape


async def scrub_person(db, user_id: str) -> int:
    """Die Staffel bleibt Vereinsinhalt; wer sie abgesagt bzw. die Absage zurückgenommen hat, fällt heraus - gezielt je Feld und Eintrag
    (``staffel_cancel_history.<n>.<feld>`` mit der Kennung als Bedingung), damit ein gleichzeitig angehängter Eintrag nicht verloren geht."""
    done = (await db.tournaments.update_many({f"{SNAPSHOT}.cancelled_by": user_id}, {"$set": {f"{SNAPSHOT}.cancelled_by": None}})).modified_count
    async for row in db.tournaments.find(export_query(user_id), {"_id": 0, "id": 1, HISTORY: 1}):
        for index, entry in enumerate(row.get(HISTORY) or []):
            for key in ("cancelled_by", "restored_by", "resumed_by"):
                if isinstance(entry, dict) and entry.get(key) == user_id:
                    path = f"{HISTORY}.{index}.{key}"
                    done += (await db.tournaments.update_one({"id": row["id"], path: user_id}, {"$set": {path: None}})).modified_count
    return done
