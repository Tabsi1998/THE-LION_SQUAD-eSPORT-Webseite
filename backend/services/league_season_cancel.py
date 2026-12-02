"""Season absagen (#2607, Entscheidung Nr. 302; docs/LIGA.md „Season absagen“).

Ein Knopf statt des Umwegs von Hand (jede Anmeldung ablehnen, jede Staffel absagen, löschen oder archivieren). Die Leitung entscheidet,
nie der Server: keine Mindestzahl, nie automatisch. Eine abgesagte Season wirkt überall wie geschlossen, bleibt aber sichtbar.

- **Wann:** vor dem Start, solange keine Staffel läuft oder Ergebnisse hat. Recht „Liga verwalten“ (``manage``), Grund Pflicht (mindestens
  fünf Zeichen). Team- und Solo-Seasons gleich.
- **In einem Schritt, unter Sperre:** zuerst die Sperren aller Staffeln, dann die der Season, zuletzt die des Map-Pools (dieselbe
  Reihenfolge wie Zuteilen und „Staffel anlegen“). Dann: Season auf ``cancelled`` (mit Grund und Zeit, die Anmeldung ist damit zu), alle offenen
  Anträge abgelehnt (eingereicht, in Prüfung, Warteliste, angenommen - auch zugeteilt), alle Staffeln auf „Abgesagt“, je Teamleitung bzw.
  Person genau eine Nachricht samt Mail (``dedupe_key`` je Season und Person, nie gesammelt), Protokoll ``league.season.cancel``.
- **Idempotent:** Ein zweites Absagen (auch gleichzeitig, auch nach einem Abbruch mittendrin) läuft dieselben Schritte noch einmal - sie
  finden nichts mehr zu tun, und die Nachrichten sind schon verschickt (``dedupe_key``). Die Antwort sagt ``already``.
- **Startrechte:** Die abgesagte Season gibt ``predecessor_id`` frei (``cancelled_predecessor_id``, die Anzeige ``predecessor`` bleibt). So legt
  „Neue Season aus …“ beim Vorgänger wieder eine Season an, und dessen Startrechte gelten dort neu.
- **Zurücknehmen (#2745, Entscheidung Nr. 310):** ``restore`` ist das Gegenstück - dieselben Sperren, idempotent, Pflichtgrund. Season, Staffeln
  (``cancelled_with_season``) und die beim Absagen abgelehnten Anträge (``season_cancelled``) bekommen ihren Stand von vor der Absage zurück;
  von Hand Abgelehntes bleibt. Den Stand davor hält das Absagen dafür fest: ``status_before_cancel`` an Season und Staffel, ``before_cancel``
  am Antrag. Ältere Absagen lesen ihn aus dem Protokoll bzw. der Historie. Staffel-Anmeldungen (``tournament_registrations``) ändert das Absagen
  nicht - sie bleiben, wie sie sind. Die Felder der Absage wandern nach ``cancel_history``.
"""
from __future__ import annotations

import logging
from contextlib import AsyncExitStack
from datetime import timedelta

from models import new_id, now_utc
from services import league_applications, league_participants, league_service
from services.date_text import as_utc
from services.league_mail import send_league_mail
from services.league_permissions import staff_user_ids
from services.league_scope import ONLY_LEAGUE
from services.league_service import CANCELLED, LeagueProblem
from services.log_safe import log_safe
from services.match_audience import responsible_ids, teams_by_id
from services.mutation_lock import (
    MutationLockBusy, league_season_pool_resource, league_season_resource, mutation_lock, tournament_write_resource,
)

logger = logging.getLogger("tls.league_season_cancel")

REASON_MIN = 5
REASON_MAX = 500
LOCK_WAIT_SECONDS = 10.0
REASON_SHORT = f"Bitte einen Grund angeben (mindestens {REASON_MIN} Zeichen). Er steht auf der Ligaseite und in der Nachricht an alle."
BUSY = "An dieser Season wird gerade etwas geändert. Bitte gleich noch einmal versuchen."
FINISHED = "Diese Season ist beendet oder archiviert – absagen geht nur vor dem Start."
RUNNING = "{name} läuft schon – absagen geht nur vor dem Start. Eine laufende Staffel sagst du auf ihrer Seite ab."
SCORED = "{name} hat schon Ergebnisse – absagen geht nur, solange keine Staffel Ergebnisse hat."
RESTORE_OPEN = ("Das Zurücknehmen der letzten Absage ist noch nicht ganz durchgelaufen – erst oben auf der Season-Seite „Zurücknehmen "
                "fortsetzen“, dann kannst du wieder absagen.")
# Staffeln, die schon für sich entschieden sind: Sie bleiben, wie sie sind.
SETTLED_STAFFEL = frozenset({"cancelled", "archived"})
NOTE_KIND = "tournament_cancelled"
SHORTFALL_KEY = "league-season-shortfall"
# Was ein Antrag beim Absagen verliert und beim Zurücknehmen (#2745) wiederbekommt - neben dem Status (``before_cancel``).
SNAPSHOT_FIELDS = ("decided_by", "decided_at", "decision_reason", "auto_accepted", "auto_problem")


def clean_reason(raw) -> str:
    text = " ".join(str(raw or "").split())
    if len(text) < REASON_MIN:
        raise LeagueProblem(REASON_SHORT, 422)
    return text[:REASON_MAX]


def _staffel_name(row: dict) -> str:
    context = row.get("league_context") or {}
    return f"Staffel {context.get('staffel')}" if context.get("staffel") else (row.get("title") or "Eine Staffel")


async def _staffeln(db, season_id: str) -> list[dict]:
    """Alle Staffeln der Season - auch Playoffs und Relegation."""
    return await db.tournaments.find({"league_context.season_id": season_id, **ONLY_LEAGUE},
                                     {"_id": 0, "id": 1, "title": 1, "status": 1, "league_context": 1, "final_table": 1,
                                      "cancelled_with_season": 1, "status_before_cancel": 1, "restored_with_season": 1}).to_list(500)


def told_staffeln(staffeln: list[dict]) -> list[str]:
    """Die Staffeln, deren Teilnehmer die Absage der Season hören: die noch offenen (Vorschau) bzw. die mit der Season abgesagten.
    Wer nur in einer vorher einzeln abgesagten oder archivierten Staffel stand, hat seine Absage schon - Blatt und Nachricht zählen gleich."""
    return [row["id"] for row in staffeln if row.get("status") not in SETTLED_STAFFEL or row.get("cancelled_with_season")]


async def problems(db, season: dict, staffeln: list[dict] | None = None) -> list[str]:
    """Was gegen das Absagen spricht. Leer heißt: es geht. Eine schon abgesagte Season hat keine Probleme (``already``)."""
    status = season.get("status") or "draft"
    if status == CANCELLED:
        return []
    if status in ("completed", "archived"):
        return [FINISHED]
    if await rest_open(db, season):
        # Review #2745: Ein offenes Zurücknehmen zuerst fertig machen - sonst bekämen liegengebliebene Anträge eine zweite Absage.
        return [RESTORE_OPEN]
    rows = staffeln if staffeln is not None else await _staffeln(db, season["id"])
    out = [RUNNING.format(name=_staffel_name(row)) for row in rows
           if row.get("status") in league_service.RUNNING_STAFFEL_STATUSES or isinstance(row.get("final_table"), dict)]
    ids = [row["id"] for row in rows]
    if ids:
        scored = await db.matches_v2.distinct("tournament_id", {"tournament_id": {"$in": ids}, "is_preview": {"$ne": True},
                                                               "status": {"$in": list(league_service.SCORED_MATCH_STATUSES)}})
        named = {row["id"]: _staffel_name(row) for row in rows}
        out += [SCORED.format(name=named[tid]) for tid in sorted(scored) if tid in named]
    return list(dict.fromkeys(out))


# ---------------------------------------------------------------- Wer eine Nachricht bekommt

async def _registrations(db, staffel_ids: list[str]) -> list[dict]:
    if not staffel_ids:
        return []
    from services.squad_registration import ACTIVE_REGISTRATION_STATUSES

    return await db.tournament_registrations.find(
        {"tournament_id": {"$in": staffel_ids}, "status": {"$in": list(ACTIVE_REGISTRATION_STATUSES)}},
        {"_id": 0, "id": 1, "tournament_id": 1, "team_id": 1, "squad_id": 1, "user_id": 1, "registration_type": 1, "display_name": 1,
         "application_id": 1, "created_at": 1}).to_list(5000)


async def audience(db, applications: list[dict], registrations: list[dict], carried: set[str] | None = None) -> dict[str, list[str]]:
    """Je Person die Namen, für die sie die Nachricht bekommt: Captain und Vertreter (ohne beide die Hauptteam-Leitung) je Antrag bzw.
    Co-Team, in der Solo-Liga die Person selbst. Zugeteilte ohne offenen Antrag (Sonderweg „Co-Team zuteilen“) zählen mit - jede
    Person steht nur einmal da, auch mit zwei Co-Teams. ``carried`` sammelt, wer für einen aus dem Vorgänger übernommenen Antrag
    (``carry_over``) zuständig ist - nur diese Personen lesen den Satz zu den Startrechten."""
    out: dict[str, list[str]] = {}

    def add(user_ids, name: str) -> None:
        for user_id in user_ids:
            if user_id and name not in out.setdefault(user_id, []):
                out[user_id].append(name)

    covered: set[str] = set()
    for application in applications:
        people = await league_applications._audience(db, application)
        add(people, application.get("display_name") or "Anmeldung")
        if carried is not None and application.get("carry_over"):
            carried.update(people)
        covered.add(application["id"])
        if application.get("squad_id"):
            covered.add(f"squad:{application['squad_id']}")
        if application.get("user_id"):
            covered.add(f"user:{application['user_id']}")
    sides = [row for row in registrations if row.get("application_id") not in covered and row.get("squad_id")
             and f"squad:{row['squad_id']}" not in covered]
    teams = await teams_by_id(db, [{"team_id": row.get("team_id"), "squad_id": row.get("squad_id")} for row in sides]) if sides else {}
    for row in sides:
        side = {"team_id": row.get("team_id"), "squad_id": row.get("squad_id")}
        add(responsible_ids(side, teams.get(row.get("team_id") or "")), row.get("display_name") or "Co-Team")
        covered.add(f"squad:{row['squad_id']}")
    people = [row for row in registrations if not row.get("squad_id") and row.get("user_id") and row.get("application_id") not in covered
              and f"user:{row['user_id']}" not in covered]
    if people:
        active = {row["id"] for row in await db.users.find(
            {"id": {"$in": sorted({row["user_id"] for row in people})}, "is_active": {"$ne": False}, "is_banned": {"$ne": True}},
            {"_id": 0, "id": 1}).to_list(len(people) + 1)}
        for row in people:
            if row["user_id"] in active:
                add([row["user_id"]], row.get("display_name") or "Spieler")
    return out


async def _open_applications(db, season_id: str) -> list[dict]:
    return await db.league_applications.find({"season_id": season_id, "status": {"$in": list(league_applications.OPEN_STATUSES)}},
                                             {"_id": 0}).to_list(5000)


async def _cancelled_applications(db, season_id: str) -> list[dict]:
    """Die Anträge, die das Absagen abgelehnt hat - für die Nachrichten auch beim Wiederholen."""
    return await db.league_applications.find({"season_id": season_id, "season_cancelled": True}, {"_id": 0}).to_list(5000)


# ---------------------------------------------------------------- Vorschau

async def plan(db, league: dict, season: dict) -> dict:
    """Was das Absagen täte - für das Bestätigungsblatt. Liest nur. Die Zahlen rechnet dieselbe Stelle wie das Absagen selbst."""
    staffeln = await _staffeln(db, season["id"])
    found = await problems(db, season, staffeln)
    applications = await _open_applications(db, season["id"])
    open_ids = told_staffeln(staffeln)
    registrations = await _registrations(db, open_ids)
    people = await audience(db, applications, registrations)
    by_status = {status: 0 for status in league_applications.OPEN_STATUSES}
    for row in applications:
        by_status[row["status"]] += 1
    names = sorted({name for row in people.values() for name in row})
    solo = league_participants.is_solo(league)
    return {
        "season_id": season["id"], "cancelled": season.get("status") == CANCELLED, "can_cancel": not found and season.get("status") != CANCELLED,
        "problems": found, "kind": league_participants.SOLO if solo else "team",
        "applications": len(applications), "applications_by_status": by_status,
        "staffeln": len(open_ids), "registrations": len(registrations),
        # Wer die Nachricht bekommt: Personen (Captain und Vertreter bzw. Spieler) und für welche Teams bzw. Spieler.
        "people": len(people), "teams": len(names),
        "carried": len([row for row in applications if row.get("carry_over")]),
        "predecessor": season.get("predecessor") if season.get("predecessor_id") else None,
    }


# ---------------------------------------------------------------- Absagen

async def cancel(db, league: dict, season: dict, reason, actor: dict) -> dict:
    """Die Season absagen. Wirft ``LeagueProblem`` (422 Grund, 409 begonnen oder besetzt). Siehe Modulkopf."""
    text = clean_reason(reason)
    staffel_ids = sorted(row["id"] for row in await _staffeln(db, season["id"]))
    try:
        async with AsyncExitStack() as stack:
            for tid in staffel_ids:
                await stack.enter_async_context(mutation_lock(db, tournament_write_resource(tid), wait_seconds=LOCK_WAIT_SECONDS))
            await stack.enter_async_context(mutation_lock(db, league_season_resource(season["id"]), wait_seconds=LOCK_WAIT_SECONDS))
            await stack.enter_async_context(mutation_lock(db, league_season_pool_resource(season["id"]), wait_seconds=LOCK_WAIT_SECONDS))
            result = await _cancel_locked(db, league, season["id"], text, actor, staffel_ids)
    except MutationLockBusy:
        raise LeagueProblem(BUSY, 409) from None
    from services.change_events import reset_scope_cache

    reset_scope_cache()
    # Nachrichten erst nach den Sperren: Sie halten nichts auf, doppelt verhindert der ``dedupe_key`` (auch beim Wiederholen).
    result["notified"] = await _tell(db, league, result["season"], await _staffeln(db, season["id"]))
    if not result["already"]:
        await db.audit_logs.insert_one({
            "id": new_id(), "action": "league.season.cancel", "actor_id": actor.get("id"), "target_id": season["id"],
            "data": {"season_id": season["id"], "league_id": league["id"], "reason": text, "applications": result["application_ids"],
                     "staffeln": result["staffel_ids"], "people": result["notified"], "from": result["from"]},
            "created_at": now_utc().isoformat()})
    return result


async def _cancel_locked(db, league: dict, season_id: str, text: str, actor: dict, locked_ids: list[str]) -> dict:
    fresh = await league_service.get_season(db, season_id)
    already = fresh.get("status") == CANCELLED
    staffeln = await _staffeln(db, season_id)
    if sorted(row["id"] for row in staffeln) != locked_ids:
        # Inzwischen kam eine Staffel dazu oder ging weg - sie hielte keine Sperre. Neu laden und noch einmal.
        raise LeagueProblem(league_service.CHANGED_MEANWHILE, 409)
    if not already:
        found = await problems(db, fresh, staffeln)
        if found:
            raise LeagueProblem(found[0], 409)
        now = now_utc().isoformat()
        # Wer zur Absage angemeldet war (Review #2745, N3): die aktiven Staffel-Anmeldungen - für die Empfänger beim Zurücknehmen und für die
        # Plätze, die seither neu belegt wurden. Nur Kennungen von Anmeldungen, keine Person.
        seated = sorted(row["id"] for row in await _registrations(db, [row["id"] for row in staffeln]))
        # Die Belegung zur Absage (Review #2745, N1): Startplätze und Warteliste - das Zurücknehmen stuft netto nur herab, was darüber hinausgeht.
        stats = await league_applications.seat_stats(db, fresh)
        change: dict = {"$set": {"status": CANCELLED, "cancel_reason": text, "cancelled_at": now, "cancelled_by": actor.get("id"),
                                 "status_before_cancel": fresh.get("status") or "draft", "cancel_registration_ids": seated,
                                 "cancel_seats": {"taken": stats["taken"], "waiting": stats["waiting"]}, "updated_at": now}}
        if fresh.get("predecessor_id"):
            # Startrechte (#1627): Der Vorgänger bekommt wieder eine Folge-Season - der eindeutige Index hält nur eine je Vorgänger.
            change["$set"]["cancelled_predecessor_id"] = fresh["predecessor_id"]
            change["$unset"] = {"predecessor_id": ""}
        written = await db.league_seasons.update_one({"id": season_id, "status": {"$nin": [CANCELLED, "completed", "archived"]}}, change)
        if not written.modified_count:
            fresh = await league_service.get_season(db, season_id)
            if fresh.get("status") != CANCELLED:
                raise LeagueProblem(FINISHED, 409)
            already = True
        else:
            fresh = await league_service.get_season(db, season_id)
    reason = fresh.get("cancel_reason") or text
    application_ids = await _reject_all(db, fresh, reason, actor)
    staffel_ids = await _cancel_staffeln(db, staffeln, actor)
    return {"already": already, "season": fresh, "application_ids": application_ids, "staffel_ids": staffel_ids,
            "notified": 0, "from": fresh.get("status_before_cancel")}


async def _reject_all(db, season: dict, reason: str, actor: dict) -> list[str]:
    """Jeder offene Antrag wird abgelehnt - mit dem Grund, der Platz wird frei. Eine Zuteilung bleibt als Nachweis stehen, die Staffel ist abgesagt."""
    done = []
    for application in await _open_applications(db, season["id"]):
        now = now_utc().isoformat()
        step = {"status": league_applications.REJECTED, "by": actor.get("id"), "at": now, "reason": reason, "season_cancelled": True}
        # Für „Absage zurücknehmen“ (#2745): der Stand davor - ohne ``active_key`` (der trägt in der Solo-Liga die Kennung der Person und
        # entsteht beim Zurücknehmen neu).
        before = {"status": application["status"], **{key: application[key] for key in SNAPSHOT_FIELDS if key in application}}
        written = await db.league_applications.update_one(
            {"id": application["id"], "status": application["status"]},
            {"$set": {"status": league_applications.REJECTED, "decided_by": actor.get("id"), "decided_at": now, "decision_reason": reason,
                      "season_cancelled": True, "before_cancel": before, "updated_at": now},
             "$unset": {"active_key": "", "auto_accepted": "", "auto_problem": "", "season_restored": "", "restore_skipped": "", "restore_skipped_round": "",
                        "restore_demoted": "", "restore_told": ""},
             "$push": {"history": step}})
        if not written.modified_count:
            continue
        done.append(application["id"])
        # ``auto_problem`` (Review #2745): Fehlt einmal ``before_cancel``, liest das Zurücknehmen den Hinweis der Season von hier.
        await league_applications._audit(db, "reject", application, actor.get("id"), reason=reason, via="season_cancel",
                                         previous_status=application["status"],
                                         **({"auto_problem": application["auto_problem"]} if application.get("auto_problem") else {}))
    return done


async def _cancel_staffeln(db, staffeln: list[dict], actor: dict) -> list[str]:
    """Jede Staffel, die noch nicht abgesagt oder archiviert ist, auf „Abgesagt“ - ohne eigene Nachricht: Die kommt einmal für die Season."""
    done = []
    for row in staffeln:
        if row.get("status") in SETTLED_STAFFEL:
            continue
        now = now_utc().isoformat()
        # ``status_before_cancel`` (#2745): Auf diesen Stand bringt „Absage zurücknehmen“ die Staffel zurück.
        written = await db.tournaments.update_one({"id": row["id"], "status": row.get("status")},
                                                  {"$set": {"status": "cancelled", "updated_at": now, "cancelled_with_season": True,
                                                            "status_before_cancel": row.get("status") or "draft"},
                                                   "$unset": {"restored_with_season": ""}})
        if not written.modified_count:
            continue
        done.append(row["id"])
        await db.audit_logs.insert_one({
            "id": new_id(), "action": "tournament.status.change", "actor_id": actor.get("id"), "target_id": row["id"],
            "data": {"previous_status": row.get("status"), "status": "cancelled", "via": "season_cancel",
                     "season_id": (row.get("league_context") or {}).get("season_id")},
            "created_at": now})
    return done


SENTENCE_END = ".!?…"
CLOSING = "“”\"'»)"
OPEN_ENDS = ":;,"


def sentence(text: str) -> str:
    """Der Grund als Satz in der Nachricht (Review #2745): Endet er nicht mit einem Satzzeichen, kommt ein Punkt dazu - auch hinter einem
    schließenden Anführungszeichen nur, wenn davor keines steht. Endet er auf „:“, „;“ oder „,“, wird das Zeichen zum Punkt - nie „:.“."""
    text = str(text or "").strip()
    core = text.rstrip(CLOSING)
    if not text or (core and core[-1] in SENTENCE_END):
        return text
    if text[-1] in OPEN_ENDS:
        text = text.rstrip(OPEN_ENDS).rstrip()
        return f"{text}." if text else ""
    return f"{text}."


def texts(league: dict, season: dict, names: list[str], *, carried: bool = False) -> tuple[str, str]:
    """Die Nachricht an eine Person: Season, Grund, für wen. Kein Versprechen, dass die Absage zurückkommt - nimmt die Leitung sie zurück
    (#2745), kommt dazu eine eigene Nachricht. ``carried``: Die Person ist für ein aus dem Vorgänger übernommenes Co-Team zuständig - nur
    dann der Satz zu den Startrechten."""
    title = league_applications._season_title(league, season)
    reason = sentence(season.get("cancel_reason") or "ohne Angabe")
    if league_participants.is_solo(league):
        return "Season abgesagt", f"Die Liga-Leitung hat {title} abgesagt. Grund: {reason} Deine Anmeldung ist damit beendet."
    who = ", ".join(names)
    rights = " Startrechte aus der Vorgänger-Season gelten für die nächste Season weiter." if carried else ""
    return "Season abgesagt", f"Die Liga-Leitung hat {title} abgesagt. Grund: {reason} Betroffen: {who}. Die Anmeldung ist damit beendet.{rights}"


async def _tell(db, league: dict, season: dict, staffeln: list[dict]) -> int:
    """Genau eine Nachricht samt Mail je Person (``dedupe_key`` je Season und Person). Zeitkritisch wie jede Absage (Nr. 261, 267): nie gesammelt."""
    from services.user_notifications import create_user_notification

    try:
        applications = await _cancelled_applications(db, season["id"])
        registrations = await _registrations(db, told_staffeln(staffeln))
        carried: set[str] = set()
        people = await audience(db, applications, registrations, carried)
        page = f"/liga/{league.get('slug')}/{season.get('slug')}"
        sent = 0
        # Wurde die Season schon einmal abgesagt und zurückgenommen (#2745), ist das eine neue Absage - mit eigenem Schlüssel.
        cancel_round = len(season.get("cancel_history") or []) + 1
        suffix = f":{cancel_round}" if cancel_round > 1 else ""
        for user_id in sorted(people):
            headline, text = texts(league, season, people[user_id], carried=user_id in carried)
            key = f"league-season-cancelled:{season['id']}:{user_id}{suffix}"
            if await create_user_notification(user_id, headline, text, url=page, kind=NOTE_KIND,
                                              meta={"category": "tournament_updates", "reason": "league_season_cancelled", "season_id": season["id"],
                                                    "dedupe_key": key, "unique_dedupe": True, "timely": True}):
                sent += 1
            await send_league_mail(db, user_id, headline, text, page, f"{key}:mail", never_collect=True)
        return sent
    except Exception:  # noqa: BLE001 - die Absage ist gespeichert; ein zweites Absagen holt fehlende Nachrichten nach (dedupe_key)
        logger.warning("[liga] Nachricht zur Absage nicht verschickt: %s", log_safe(season.get("id")), exc_info=True)
        return 0


# ---------------------------------------------------------------- Absage zurücknehmen (#2745, Entscheidung Nr. 310)

RESTORE_NOTE_KIND = "tournament_registration"
NOT_CANCELLED = "Diese Season ist nicht abgesagt – es gibt keine Absage zurückzunehmen."
ALREADY_RESTORED = "Die Absage ist schon zurückgenommen – alle haben Bescheid, es gibt nichts mehr zu tun."
RESTORE_FINISHED = "Diese Season war schon beendet oder archiviert, bevor sie abgesagt wurde – die Absage lässt sich nicht zurücknehmen."
STAFFEL_GUESSED = "{name}: Der Stand von vor der Absage ist nicht festgehalten – sie kommt als Entwurf zurück."
APPLICATION_GUESSED = "{name}: Der Stand von vor der Absage ist nicht festgehalten – die Anmeldung kommt als eingereicht zurück."
APPLICATION_TAKEN = "{name}: Inzwischen ist eine andere Anmeldung offen – diese bleibt abgelehnt."
APPLICATION_ERASED = "{name}: Das Konto ist gelöscht – die Anmeldung bleibt abgelehnt."
# Was beim Zurücknehmen abgelehnt bleibt, trägt den Grund in ``restore_skipped`` statt ``season_cancelled`` (Review #2745, P6).
SKIPPED_TAKEN, SKIPPED_ERASED = "taken", "erased"
PREDECESSOR_TAKEN = ("{name} hat inzwischen eine andere Folge-Season ({other}). Diese Season bekommt den Vorgänger darum nicht zurück: "
                     "Startrechte aus {name} gelten in {other}, und „Übernahme neu berechnen“ geht hier nicht mehr. Die übernommenen "
                     "Anmeldungen kommen trotzdem mit ihrem Stand zurück – prüf, wer in welcher Season spielt.")
SEAT_WAITLIST = "{name}: Der Startplatz ist inzwischen vergeben – die Anmeldung kommt auf die Warteliste statt „angenommen“."
SEAT_INBOX = ("{name}: Der Startplatz ist inzwischen vergeben und auf der Warteliste ist kein Platz – die Anmeldung kommt als eingereicht in "
              "den Eingang.")
SEAT_INBOX_NO_WAITLIST = ("{name}: Der Startplatz ist inzwischen vergeben, und die Warteliste ist ausgeschaltet – die Anmeldung kommt als "
                          "eingereicht in den Eingang.")
WAITLIST_FULL = "{name}: Die Warteliste ist inzwischen voll – die Anmeldung kommt als eingereicht in den Eingang."
# Warum ein Antrag nicht mit seinem alten Stand zurückkam - am Schritt der Historie (``demoted_why``), für den Satz der Nachricht.
WHY_SEAT, WHY_SEAT_FULL, WHY_SEAT_OFF, WHY_WAITLIST_FULL = "seat", "seat_waitlist_full", "seat_no_waitlist", "waitlist_full"
RESUME = ("Ein früheres Zurücknehmen ist nicht ganz durchgelaufen – die Season steht schon wieder, aber noch nicht alle Staffeln bzw. "
          "Anmeldungen. „Zurücknehmen fortsetzen“ holt den Rest nach; wer schon Bescheid bekommen hat, bekommt keine zweite Nachricht.")
RESUME_WARNING = ("Das Zurücknehmen der Absage ist nicht ganz durchgelaufen – Staffeln bzw. Anmeldungen stehen noch auf „Abgesagt“. Oben "
                  "auf der Season-Seite „Zurücknehmen fortsetzen“.")
DATES_FOLLOW = "Neue Termine folgen."
DATES_OLD = ("Die Absage ist zurückgenommen, die Termine sind aber noch die von vorher: {what} liegt in der Vergangenheit. Setz neue Termine "
             "im Reiter „Termine“ – dort gehst du auch das Anmeldefenster durch.")


def restore_problems(season: dict) -> list[str]:
    """Was gegen das Zurücknehmen spricht. Leer heißt: es geht. Nur eine abgesagte Season, die vorher weder beendet noch archiviert war."""
    if (season.get("status") or "draft") != CANCELLED:
        return [NOT_CANCELLED]
    if season.get("status_before_cancel") in ("completed", "archived"):
        return [RESTORE_FINISHED]
    return []


def _last_restore(season: dict) -> dict | None:
    """Der letzte Eintrag in ``cancel_history``, wenn er ein Zurücknehmen ist und die Season seither nicht wieder abgesagt wurde."""
    history = season.get("cancel_history") or []
    if season.get("status") == CANCELLED or not history or not isinstance(history[-1], dict) or not history[-1].get("restored_at"):
        return None
    return history[-1]


async def rest_open(db, season: dict) -> bool:
    """Brach ein Zurücknehmen nach der Season ab (Review #2745, P8)? Die Season ist zurückgenommen, aber noch stehen Staffeln mit
    ``cancelled_with_season`` oder Anträge mit ``season_cancelled`` - dann bieten Vorschau und Seite „Zurücknehmen fortsetzen“ an. Ebenso,
    solange der Eintrag in ``cancel_history`` noch kein ``finished_at`` trägt: Dann fehlen Nachrichten oder das Protokoll (Abbruch danach)."""
    entry = _last_restore(season)
    if entry is None:
        return False
    return not entry.get("finished_at") or await _leftovers(db, season["id"])


async def _staffel_before(db, row: dict) -> tuple[str, bool]:
    """Der Stand einer Staffel vor der Absage - ``(status, geraten)``. Seit #2745 steht er an der Staffel, bei älteren Absagen im Protokoll
    (``tournament.status.change`` mit ``via: season_cancel``). Fehlt er, sicher zurück in den Entwurf - und die Vorschau sagt es."""
    stored = row.get("status_before_cancel")
    if stored in league_service.PRE_START_STATUSES:
        return stored, False
    log = await db.audit_logs.find_one({"action": "tournament.status.change", "target_id": row["id"], "data.via": "season_cancel"},
                                       {"_id": 0, "data.previous_status": 1}, sort=[("created_at", -1)])
    previous = ((log or {}).get("data") or {}).get("previous_status")
    if previous in league_service.PRE_START_STATUSES:
        return previous, False
    return "draft", True


async def _application_before(db, application: dict) -> tuple[dict, bool]:
    """Der Stand eines Antrags vor der Absage - ``(Felder samt status, geraten)``. Seit #2745 hält ihn das Absagen fest (``before_cancel``),
    bei älteren Absagen steht der Status im Protokoll (``league.application.reject`` mit ``via: season_cancel``) und die Entscheidung davor
    in der Historie. Fehlt alles, kommt der Antrag als eingereicht in den Eingang - und die Vorschau sagt es."""
    stored = application.get("before_cancel")
    if isinstance(stored, dict) and stored.get("status") in league_applications.OPEN_STATUSES:
        return {key: stored[key] for key in ("status", *SNAPSHOT_FIELDS) if key in stored}, False
    history = [step for step in application.get("history") or [] if isinstance(step, dict)]
    cut = max((index for index, step in enumerate(history) if step.get("season_cancelled")), default=None)
    # Nur echte Entscheidungen zählen - nie ein Schritt einer früheren Absage oder eines früheren Zurücknehmens (Review #2745, P5).
    earlier = [step for step in (history[:cut] if cut is not None else history)
               if not (step.get("season_cancelled") or step.get("season_restored") or step.get("restore_skipped"))]
    data = await _cancel_log(db, application["id"], history[cut].get("at") if cut is not None else None)
    status = data.get("previous_status")
    if status not in league_applications.OPEN_STATUSES:
        status = earlier[-1].get("status") if earlier and earlier[-1].get("status") in league_applications.OPEN_STATUSES else None
    if not status:
        return {"status": league_applications.SUBMITTED}, True
    out: dict = {"status": status, **({"auto_problem": data["auto_problem"]} if data.get("auto_problem") else {})}
    # Entscheidungsfelder tragen nur „angenommen“ und „Warteliste“ - eingereicht und in Prüfung bekommen keine erfundenen.
    step = next((row for row in reversed(earlier) if row.get("status") == status), None)
    if status not in (league_applications.ACCEPTED, league_applications.WAITLIST) or not step:
        return out, False
    auto = bool(step.get("auto"))
    return {**out, "decided_by": None if auto else step.get("by"), "decided_at": step.get("at"), "decision_reason": step.get("reason"),
            **({"auto_accepted": True} if auto and status == league_applications.ACCEPTED else {})}, False


async def _cancel_log(db, application_id: str, cancelled_at: str | None) -> dict:
    """Der Protokolleintrag genau dieser Absage (``league.application.reject`` mit ``via: season_cancel``): der erste ab dem Absage-Schritt
    der Historie - so zählt bei mehreren Absagen derselben Season nie ein älterer (fehlt er, gilt die Historie). Ohne Zeit der jüngste."""
    query = {"action": "league.application.reject", "data.application_id": application_id, "data.via": "season_cancel"}
    if cancelled_at:
        rows = await db.audit_logs.find({**query, "created_at": {"$gte": cancelled_at}}, {"_id": 0, "data": 1}).sort("created_at", 1).to_list(1)
        return (rows[0].get("data") or {}) if rows else {}
    row = await db.audit_logs.find_one(query, {"_id": 0, "data": 1}, sort=[("created_at", -1)])
    return (row or {}).get("data") or {}


def _active_key(application: dict, status: str) -> str | None:
    """Der Schlüssel „ein offener Antrag je Season und Co-Team bzw. Person“ (``active_key``), den das Absagen weggenommen hat. ``None``: Der
    Antrag kann nicht zurück (Konto gelöscht, ohne Zuteilung)."""
    season_id = application["season_id"]
    if not league_participants.is_person_application(application):
        return f"{season_id}:{application['squad_id']}" if application.get("squad_id") else None
    if application.get("user_id"):
        return f"{season_id}:{league_participants.person_entry(application['user_id'])}"
    # Konto gelöscht (wie ``_withdraw_erased_person``): Nur eine Zuteilung bleibt, ohne Kennung im Schlüssel.
    return f"{season_id}:user:erased:{application['id']}" if status == league_applications.ACCEPTED and application.get("assignment") else None


def _basis(season: dict) -> tuple[int, list[str] | None, str | None]:
    """Worauf sich ein (weiteres) Zurücknehmen bezieht: ``(Runde, Anmeldungen zur Absage, Zeitpunkt der Absage)``. Abgesagt: die nächste
    Runde und die Felder an der Season; schon zurückgenommen (Fortsetzen): die Runde des letzten Eintrags in ``cancel_history``. Die Liste der
    Anmeldungen fehlt bei Absagen vor Review #2745 (``None``)."""
    history = season.get("cancel_history") or []
    if season.get("status") == CANCELLED:
        return len(history) + 1, season.get("cancel_registration_ids"), season.get("cancelled_at")
    entry = _last_restore(season) or {}
    return len(history), entry.get("registration_ids"), entry.get("cancelled_at")


def _before_cancel(registration: dict, registration_ids: list[str] | None, cutoff: str | None) -> bool:
    """War diese Staffel-Anmeldung schon zur Absage da? Mit der Liste von der Absage genau diese; bei älteren Absagen der Zeitpunkt der
    Anmeldung gegen den der Absage - als Zeitpunkt verglichen, nicht als Text (fehlt einer, zählt sie als alt)."""
    if registration_ids is not None:
        return registration["id"] in set(registration_ids)
    created, cancelled = as_utc(registration.get("created_at")), as_utc(cutoff)
    return not created or not cancelled or created <= cancelled


async def _new_since_cancel(db, season: dict, round_no: int, registration_ids: list[str] | None, cutoff: str | None) -> tuple[int, int]:
    """Was seit der Absage neu belegt wurde (Review #2745, N1): ``(Startplätze, Plätze auf der Warteliste)``. Neu belegt ist eine Staffel-
    Anmeldung, die zur Absage nicht da war, ein angenommener Antrag ohne Zuteilung bzw. ein Antrag auf der Warteliste, der nicht aus diesem
    Zurücknehmen stammt (die Absage hat jeden offenen Antrag abgelehnt - was jetzt offen ist und nicht zurückgeholt wurde, ist neu)."""
    rows = await league_applications._staffeln(db, season["id"])
    seated = await db.tournament_registrations.find(league_applications._seated_query(rows), {"_id": 0, "id": 1, "created_at": 1}).to_list(5000) \
        if rows else []
    new_seats = sum(1 for row in seated if not _before_cancel(row, registration_ids, cutoff))
    fresh = {"season_id": season["id"], "season_restored": {"$ne": round_no}}
    new_seats += await db.league_applications.count_documents({**fresh, "status": league_applications.ACCEPTED, "assignment": {"$exists": False}})
    new_waiting = await db.league_applications.count_documents({**fresh, "status": league_applications.WAITLIST})
    return new_seats, new_waiting


def _latest_first(applications: list[dict]) -> list[dict]:
    """Die zuletzt eingereichten zuerst - als Zeitpunkt verglichen, nicht als Text (Review #2745); ohne Zeitpunkt ganz hinten."""
    from datetime import datetime, timezone

    oldest = datetime.min.replace(tzinfo=timezone.utc)
    return sorted(applications, key=lambda row: as_utc(row.get("submitted_at") or row.get("created_at")) or oldest, reverse=True)


async def _seat_plan(db, season: dict, items: list[tuple[dict, str]]) -> dict[str, tuple[str, str | None]]:
    """Was jeder zurückgeholte Antrag wird (Review #2745). Grundsatz: der Stand vor der Absage - auch wenn die Season damals legal über
    ``application_slots`` bzw. dem Limit der Warteliste lag (übernommene Anträge, später gesenkte Plätze).

    Netto (N1): Die Absage hält die Belegung fest (``seats_at_cancel``: Startplätze und Warteliste). Herabgestuft wird nur, was das
    Zurückholen über ``max(Plätze, Belegung zur Absage)`` hinaus brächte - zählt die heutige Belegung samt der zurückkehrenden Anträge nicht
    mehr als damals, bleibt alles, wie es war (Zuteilen, Abmelden und Neuanmelden in einer Lücke ändern daran nichts). Ältere Absagen ohne
    diese Zahl zählen, was seit der Absage neu belegt wurde (``_new_since_cancel``). Die zuletzt eingereichten zuerst, übernommene
    (``carry_over``) nie. Angenommen ohne Zuteilung rückt auf die Warteliste, ohne Platz dort in den Eingang; von der Warteliste geht es in den
    Eingang. Mit Zuteilung hält die Anmeldung in der Staffel den Platz schon. ``{antrag: (status, Hinweis, Grund)}`` - der Grund
    (``DEMOTED_WHY``) steht am Schritt der Historie und wählt den Satz der Nachricht."""
    out: dict[str, tuple[str, str | None, str | None]] = {application["id"]: (status, None, None) for application, status in items}
    stats = await league_applications.seat_stats(db, season)
    slots, limit, waitlist = stats["slots"], season.get("application_waitlist_limit"), bool(season.get("application_waitlist"))
    accepted = [application for application, status in items if status == league_applications.ACCEPTED and not application.get("assignment")]
    listed = [application for application, status in items if status == league_applications.WAITLIST]
    waiting = stats["waiting"] + len(listed)
    round_no, registration_ids, cutoff = _basis(season)
    seats = season.get("cancel_seats") if season.get("status") == CANCELLED else (_last_restore(season) or {}).get("seats_at_cancel")
    if isinstance(seats, dict):
        over = max(0, stats["taken"] + len(accepted) - max(slots, int(seats.get("taken") or 0))) if slots else 0
        waiting_cap = max(limit, int(seats.get("waiting") or 0)) if limit else None
    else:
        new_seats, new_waiting = await _new_since_cancel(db, season, round_no, registration_ids, cutoff)
        over = min(max(0, stats["taken"] + len(accepted) - slots), new_seats) if slots else 0
        waiting_cap = limit
    for application in _latest_first([row for row in accepted if not row.get("carry_over")])[:over]:
        name = application.get("display_name") or "Anmeldung"
        if waitlist and (not waiting_cap or waiting < waiting_cap):
            out[application["id"]] = (league_applications.WAITLIST, SEAT_WAITLIST.format(name=name), WHY_SEAT)
            waiting += 1
        elif waitlist:
            out[application["id"]] = (league_applications.SUBMITTED, SEAT_INBOX.format(name=name), WHY_SEAT_FULL)
        else:
            out[application["id"]] = (league_applications.SUBMITTED, SEAT_INBOX_NO_WAITLIST.format(name=name), WHY_SEAT_OFF)
    over_waiting = max(0, waiting - waiting_cap) if waiting_cap and waitlist else 0
    if not isinstance(seats, dict):
        over_waiting = min(over_waiting, new_waiting)
    for application in _latest_first([row for row in listed if not row.get("carry_over")])[:over_waiting]:
        out[application["id"]] = (league_applications.SUBMITTED, WAITLIST_FULL.format(name=application.get("display_name") or "Anmeldung"),
                                  WHY_WAITLIST_FULL)
    return out


async def _restore_audience(db, season: dict, round_no: int, registration_ids: list[str] | None, cutoff: str | None,
                            applications: list[dict] = (), staffel_ids: list[str] = ()) -> tuple[dict[str, list[str]], list[dict], list[dict]]:
    """Wer „Season findet doch statt“ hört: die in dieser Runde zurückgeholten Anträge (``season_restored``) und dazu ``applications``,
    die Anmeldungen der in dieser Runde zurückgeholten Staffeln (``restored_with_season``) und dazu ``staffel_ids`` - aber nur die, die schon
    zur Absage da waren (``_before_cancel``). Wer nach einem Abbruch neu dazukam, war nie abgesagt (Review #2745). ``(Personen, Anträge,
    Anmeldungen)``."""
    restored = await db.league_applications.find({"season_id": season["id"], "season_restored": round_no}, {"_id": 0}).to_list(5000)
    ids = {row["id"] for row in restored}
    rows = [*restored, *[row for row in applications if row["id"] not in ids]]
    staffeln = {row["id"] for row in await _staffeln(db, season["id"]) if row.get("restored_with_season") == round_no} | set(staffel_ids)
    registrations = [row for row in await _registrations(db, sorted(staffeln)) if _before_cancel(row, registration_ids, cutoff)]
    return await audience(db, rows, registrations), rows, registrations


async def _taken_keys(db, keys: list[str]) -> set[str]:
    rows = await db.league_applications.find({"active_key": {"$in": keys}}, {"_id": 0, "active_key": 1}).to_list(len(keys) + 1) if keys else []
    return {row["active_key"] for row in rows}


async def _predecessor_state(db, season: dict) -> dict | None:
    """Bekommt die Season ihren Vorgänger zurück? ``None``: Sie hatte keinen (oder hat ihn noch). Sonst ``{id, name, restored, taken_by}`` -
    ``taken_by`` ist die andere Season, die ihn inzwischen als Vorgänger trägt (der eindeutige Index hält nur eine)."""
    predecessor_id = season.get("cancelled_predecessor_id")
    if not predecessor_id:
        return None
    other = await db.league_seasons.find_one({"predecessor_id": predecessor_id, "id": {"$ne": season["id"]}}, {"_id": 0, "id": 1, "name": 1})
    name = (season.get("predecessor") or {}).get("name")
    if not name:
        row = await db.league_seasons.find_one({"id": predecessor_id}, {"_id": 0, "name": 1})
        name = (row or {}).get("name") or "Die Vorgänger-Season"
    return {"id": predecessor_id, "name": name, "restored": other is None,
            "taken_by": {"id": other["id"], "name": other.get("name")} if other else None}


def _predecessor_hint(state: dict | None) -> str | None:
    if not state or state["restored"]:
        return None
    return PREDECESSOR_TAKEN.format(name=state["name"], other=(state.get("taken_by") or {}).get("name") or "eine andere Season")


def dates_text(season: dict, now=None) -> tuple[str, bool]:
    """Die Termine für die Nachricht „findet doch statt“: was schon in der Zukunft feststeht - Anmeldefenster und Start. Sonst
    „Neue Termine folgen.“ ``(Text, steht ein Termin fest)``."""
    from services import league_late
    from services.date_text import format_moment

    moment = now or now_utc()
    parts = []
    opens = league_service._aware(season.get("application_opens_at"))
    closes = league_late.effective_closes(season)
    if opens and closes and closes > moment:
        parts.append(f"Anmeldung: {format_moment(opens)} bis {format_moment(closes)}." if opens > moment
                     else f"Anmeldung offen bis {format_moment(closes)}.")
    start = league_service._aware(season.get("start_date"))
    if start and start > moment:
        parts.append(f"Start: {format_moment(start, time=False)}.")
    return (" ".join(parts), True) if parts else (DATES_FOLLOW, False)


# Wo eine Anmeldung jetzt steht - für die Nachricht, wenn sie nicht ihren Stand von vor der Absage hat.
STATE_WORDS = {"waitlist": "auf der Warteliste", "submitted": "eingereicht im Eingang der Liga-Leitung", "in_review": "in Prüfung bei der Liga-Leitung",
               "accepted": "angenommen", "rejected": "abgelehnt", "withdrawn": "zurückgezogen"}
# So lange gilt ein laufendes Verschicken als „in Arbeit“ (``telling_until``): Ein zweiter Klick in dieser Zeit ist kein Fortsetzen.
TELLING_MINUTES = 2


def _moved(name: str | None, status: str, why: str | None) -> str:
    """Der Satz für eine Anmeldung, die nicht mit ihrem Stand von vor der Absage dasteht (``name`` ``None``: Solo, per Du). ``why``: der
    Grund des Zurücknehmens (``WHY_*``) - ``None``, wenn sich der Stand danach geändert hat; dann nur, wo sie jetzt steht."""
    where = STATE_WORDS.get(status, "im Eingang der Liga-Leitung")
    whose = "deine Anmeldung" if name is None else "die Anmeldung"
    seat = "Dein Startplatz war inzwischen vergeben" if name is None else f"Für {name} war der Startplatz inzwischen vergeben"
    if why == WHY_SEAT:
        return f"{seat} – {whose} steht jetzt {where}."
    if why == WHY_SEAT_FULL:
        return f"{seat}, und auf der Warteliste war kein Platz – {whose} steht jetzt {where}."
    if why == WHY_SEAT_OFF:
        return f"{seat}, und eine Warteliste gibt es nicht – {whose} steht jetzt {where}."
    if why == WHY_WAITLIST_FULL:
        lead = "Auf der Warteliste war inzwischen kein Platz mehr für dich" if name is None else f"Für {name} war auf der Warteliste inzwischen kein Platz mehr"
        return f"{lead} – {whose} steht jetzt {where}."
    return f"Deine Anmeldung steht inzwischen {where}." if name is None else f"Die Anmeldung von {name} steht inzwischen {where}."


def restore_texts(league: dict, season: dict, names: list[str], reason: str, dates: str, *, demoted: dict | None = None) -> tuple[str, str]:
    """Die Nachricht „findet doch statt“ an eine Person: Season, Grund, für wen, die Termine (oder „Neue Termine folgen.“) und der Weg
    zurückzuziehen. ``demoted`` (Name → ``(Status, Grund)``): Anmeldungen, die nicht mit ihrem Stand von vor der Absage dastehen - je ein
    eigener Satz (``_moved``) statt „gilt wieder“."""
    title = league_applications._season_title(league, season)
    head = f"Die Liga-Leitung hat die Absage von {title} zurückgenommen – die Season findet doch statt. Grund: {sentence(reason or 'ohne Angabe')}"
    solo = league_participants.is_solo(league)
    demoted = demoted or {}
    if solo:
        status, why = next(iter(demoted.values())) if demoted else (None, None)
        state = _moved(None, status, why) if demoted else "Deine Anmeldung gilt wieder mit ihrem Stand von vor der Absage."
        return "Season findet doch statt", (f"{head} {state} {dates} Kannst du nicht mehr mitspielen, zieh deine Anmeldung auf der Ligaseite "
                                            "zurück oder melde dich bei der Liga-Leitung.")
    kept = [name for name in names if name not in demoted]
    parts = []
    if kept:
        parts.append("Die Anmeldung gilt wieder mit ihrem Stand von vor der Absage." if not demoted
                     else f"Für {', '.join(kept)} gilt die Anmeldung wieder mit ihrem Stand von vor der Absage.")
    parts += [_moved(name, status, why) for name, (status, why) in demoted.items()]
    return "Season findet doch statt", (f"{head} Betroffen: {', '.join(names)}. {' '.join(parts)} {dates} Könnt ihr nicht mehr mitspielen, "
                                        "zieht die Anmeldung auf der Ligaseite zurück oder meldet euch bei der Liga-Leitung.")


async def restore_plan(db, league: dict, season: dict) -> dict:
    """Was das Zurücknehmen täte - für das Bestätigungsblatt. Liest nur: Staffeln mit ihrem Stand davor, Anträge je Status, wer eine
    Nachricht bekommt, der Vorgänger und Hinweise. Brach ein Zurücknehmen ab (``rest_open``), zeigt sie den Rest - ``resume``."""
    resume = await rest_open(db, season)
    found = [] if resume else restore_problems(season)
    staffeln = await _staffeln(db, season["id"])
    back = [row for row in staffeln if row.get("cancelled_with_season") and row.get("status") == "cancelled"]
    rows, hints = [], [RESUME] if resume else []
    for row in sorted(back, key=lambda item: _staffel_name(item)):
        status, guessed = await _staffel_before(db, row)
        rows.append({"id": row["id"], "name": _staffel_name(row), "status": status, "guessed": guessed})
        if guessed:
            hints.append(STAFFEL_GUESSED.format(name=_staffel_name(row)))
    candidates: list[tuple[dict, str, str]] = []
    for application in await _cancelled_applications(db, season["id"]):
        before, guessed = await _application_before(db, application)
        key = _active_key(application, before["status"])
        name = application.get("display_name") or "Anmeldung"
        if not key:
            hints.append(APPLICATION_ERASED.format(name=name))
            continue
        if guessed:
            hints.append(APPLICATION_GUESSED.format(name=name))
        candidates.append((application, before["status"], key))
    taken = await _taken_keys(db, sorted({key for _row, _status, key in candidates}))
    by_status = {status: 0 for status in league_applications.OPEN_STATUSES}
    coming: list[dict] = []
    for application, status, key in candidates:
        if key in taken:
            hints.append(APPLICATION_TAKEN.format(name=application.get("display_name") or "Anmeldung"))
            continue
        coming.append((application, status))
    # Plätze und Warteliste wie bei der normalen Vergabe (Review #2745): keine Überbuchung, der Hinweis sagt, wer wohin rückt.
    seats = await _seat_plan(db, season, coming)
    for application, _status in coming:
        status, hint, _why = seats[application["id"]]
        by_status[status] += 1
        if hint:
            hints.append(hint)
    kept = await db.league_applications.count_documents({"season_id": season["id"], "status": league_applications.REJECTED,
                                                         "season_cancelled": {"$ne": True}, "restore_skipped": {"$exists": False}})
    entry = _last_restore(season) or {}
    round_no, registration_ids, cutoff = _basis(season)
    # Nur die Liegengebliebenen dieser Runde (N5) - frühere Runden zählen nicht mit, auch nicht nach einer erneuten Absage.
    skipped = await db.league_applications.count_documents({"season_id": season["id"], "status": league_applications.REJECTED,
                                                            "restore_skipped_round": round_no})
    _people, app_rows, regs = await _restore_audience(db, season, round_no, registration_ids, cutoff, [row for row, _status in coming],
                                                      [row["id"] for row in back])
    # Beim Fortsetzen zählen auch die schon Zurückgeholten ohne Nachricht - wer sie hat, steht am Antrag (``restore_told``) bzw. am Eintrag
    # (``told_registrations``) und bekommt keine zweite (N5).
    told_registrations = set(entry.get("told_registrations") or [])
    people = await audience(db, [row for row in app_rows if row.get("restore_told") != round_no],
                            [row for row in regs if row["id"] not in told_registrations])
    registrations = await _registrations(db, [row["id"] for row in back])
    predecessor = await _predecessor_state(db, season)
    hint = _predecessor_hint(predecessor)
    if hint:
        hints.append(hint)
    dates, dated = dates_text(season)
    return {
        "season_id": season["id"], "cancelled": season.get("status") == CANCELLED, "restored": bool(entry) and not resume, "resume": resume,
        "can_restore": not found, "problems": found, "kind": league_participants.SOLO if league_participants.is_solo(league) else "team",
        "status": (season.get("status") if resume else season.get("status_before_cancel")) or "draft",
        "cancel_reason": season.get("cancel_reason") or entry.get("cancel_reason"), "cancelled_at": season.get("cancelled_at") or entry.get("cancelled_at"),
        "staffeln": rows, "applications": len(coming), "applications_by_status": by_status, "kept_rejected": kept, "skipped": skipped,
        "registrations": len(registrations), "people": len(people), "teams": len({name for row in people.values() for name in row}),
        "predecessor": predecessor, "dates": dates, "dates_set": dated, "hints": hints,
    }


async def restore(db, league: dict, season: dict, reason, actor: dict) -> dict:
    """Die Absage zurücknehmen. Wirft ``LeagueProblem`` (422 Grund, 409 nicht abgesagt, besetzt oder inzwischen geändert). Ein zweites
    Zurücknehmen - auch gleichzeitig - findet nichts mehr zu tun, holt aber nach, was ein Abbruch liegen ließ (``already``)."""
    text = clean_reason(reason)
    if restore_problems(season) and _last_restore(season) is None:
        raise LeagueProblem(restore_problems(season)[0], 409)
    staffel_ids = sorted(row["id"] for row in await _staffeln(db, season["id"]))
    try:
        async with AsyncExitStack() as stack:
            for tid in staffel_ids:
                await stack.enter_async_context(mutation_lock(db, tournament_write_resource(tid), wait_seconds=LOCK_WAIT_SECONDS))
            await stack.enter_async_context(mutation_lock(db, league_season_resource(season["id"]), wait_seconds=LOCK_WAIT_SECONDS))
            await stack.enter_async_context(mutation_lock(db, league_season_pool_resource(season["id"]), wait_seconds=LOCK_WAIT_SECONDS))
            result = await _restore_locked(db, season["id"], text, actor, staffel_ids)
    except MutationLockBusy:
        raise LeagueProblem(BUSY, 409) from None
    from services.change_events import reset_scope_cache

    reset_scope_cache()
    # Für den Hinweis danach (Review #2745): „Jetzt neue Termine setzen“ nur, solange keiner in der Zukunft feststeht.
    result["dates"], result["dates_set"] = dates_text(result["season"])
    if result["already"] and not result["staffel_ids"] and not result["application_ids"] \
            and (_last_restore(result["season"]) or {}).get("finished_at"):
        # Schon fertig zurückgenommen (letzte Prüfrunde): keine Nachricht und kein Push noch einmal - auch nicht an jemanden, der seine
        # Glocke inzwischen geleert hat.
        result["notified"] = 0
        result["message"] = ALREADY_RESTORED
        return result
    told = await _tell_restored(db, league, result["season"])
    result["notified"] = told or 0
    await _finish(db, league, season["id"], told=told)
    return result


class _Notes:
    """Hinweise eines Zurücknehmens (Review #2745, N2/N5): ``texts`` für Blatt und Antwort (mit Namen), ``codes`` für Eintrag und Protokoll
    (nur Art und Kennung - kein Name, den das Löschen eines Kontos übersehen könnte). Jeder Code landet sofort am Eintrag in
    ``cancel_history`` (unter der Sperre, als Ganzes gesetzt) - bricht der Lauf danach ab, schreibt das Fortsetzen ihn ins Protokoll."""

    def __init__(self, db, season: dict):
        self.db = db
        self.texts: list[str] = []
        self.at, self.match = _entry_path(season)
        self.codes: list[dict] = list((_last_restore(season) or {}).get("notes") or [])

    async def add(self, text: str, code: str, ref: str | None) -> None:
        self.texts.append(text)
        self.codes.append({"code": code, "id": ref})
        await self.db.league_seasons.update_one(self.match, {"$set": {f"{self.at}.notes": self.codes}})


def _entry_path(season: dict) -> tuple[str, dict]:
    """Der Pfad des letzten Eintrags in ``cancel_history`` und die Bedingung, die genau ihn trifft (Zeitpunkt des Zurücknehmens)."""
    index = len(season["cancel_history"]) - 1
    at = f"cancel_history.{index}"
    return at, {"id": season["id"], f"{at}.restored_at": season["cancel_history"][index]["restored_at"]}


async def _finish(db, league: dict, season_id: str, *, told: int | None) -> None:
    """Der Abschluss eines Zurücknehmens (Review #2745, N2). Brach das Verschicken ab (``told`` ist ``None``) oder liegt noch etwas: kein
    Protokoll, nicht fertig - das Fortsetzen kommt wieder hierher. Sonst das Protokoll ``league.season.restore`` mit festem Schlüssel je Season
    und Runde (Upsert - Doppelklick, Abbruch und Fortsetzen schreiben nie zwei, ein späterer Abschluss nur den neueren Stand), dann
    ``finished_at``. Die Personenzahl zählen die Merker (``restore_told`` am Antrag, ``told_registrations`` am Eintrag) - nie ein Zähler, der
    bei einem Abbruch zwischen Verschicken und Zählen fehlen könnte."""
    if told is None or await _leftovers(db, season_id):
        return
    fresh = await league_service.get_season(db, season_id)
    entry = _last_restore(fresh)
    if entry is None:
        return
    at, match = _entry_path(fresh)
    round_no = len(fresh["cancel_history"])
    # Brach das Verschicken hart ab (ohne Fehler, etwa ein beendeter Prozess), fehlen Merker - dann ist es nicht fertig.
    if await _messages_open(db, fresh, round_no, entry):
        return
    # Review #2766: Fehlt an einer zurückgeholten Staffel noch die Verschiebung der Fristen, ist es nicht fertig - das Fortsetzen holt sie nach.
    from services.league_staffel_restore import shift_open

    for row in await _staffeln(db, season_id):
        if row.get("restored_with_season") == round_no and await shift_open(db, row["id"], entry.get("cancelled_at"), entry.get("restored_at")):
            return
    now = now_utc().isoformat()
    applications = await db.league_applications.distinct("id", {"season_id": season_id, "season_restored": round_no})
    staffeln = [row["id"] for row in await _staffeln(db, season_id) if row.get("restored_with_season") == round_no]
    people = await _told_people(db, season_id, round_no, entry)
    await db.audit_logs.update_one(
        {"id": f"league.season.restore:{season_id}:{round_no}"},
        {"$setOnInsert": {"action": "league.season.restore", "actor_id": entry.get("restored_by"), "target_id": season_id, "created_at": now,
                          "data.season_id": season_id, "data.league_id": league["id"], "data.round": round_no, "data.reason": entry.get("restore_reason"),
                          "data.status": entry.get("status_before_cancel"), "data.cancel_reason": entry.get("cancel_reason"),
                          "data.predecessor_restored": entry.get("predecessor_restored")},
         "$set": {"data.applications": sorted(applications), "data.staffeln": staffeln, "data.people": people,
                  "data.notes": entry.get("notes") or [], "data.resumed": bool(entry.get("resumed_by"))}},
        upsert=True)
    await db.league_seasons.update_one({**match, f"{at}.finished_at": {"$exists": False}},
                                       {"$set": {f"{at}.finished_at": now}, "$unset": {f"{at}.telling_until": ""}})


async def _told_people(db, season_id: str, round_no: int, entry: dict) -> int:
    """Wie viele Personen „findet doch statt“ gehört haben - aus den Merkern dieser Runde."""
    applications = await db.league_applications.find({"season_id": season_id, "season_restored": round_no, "restore_told": round_no},
                                                     {"_id": 0}).to_list(5000)
    told = entry.get("told_registrations") or []
    registrations = await db.tournament_registrations.find({"id": {"$in": told}}, {"_id": 0}).to_list(len(told) + 1) if told else []
    return len(await audience(db, applications, registrations))


async def _messages_open(db, season: dict, round_no: int, entry: dict) -> bool:
    """Fehlen noch Nachrichten dieser Runde? Über die Merker: ein zurückgeholter Antrag ohne ``restore_told`` bzw. eine betroffene
    Staffel-Anmeldung, die nicht in ``told_registrations`` steht (Review #2745)."""
    _people, applications, registrations = await _restore_audience(db, season, round_no, entry.get("registration_ids"), entry.get("cancelled_at"))
    told = set(entry.get("told_registrations") or [])
    return any(row.get("restore_told") != round_no for row in applications) or any(row["id"] not in told for row in registrations)


async def _leftovers(db, season_id: str) -> bool:
    if await db.tournaments.find_one({"league_context.season_id": season_id, "cancelled_with_season": True, "status": "cancelled", **ONLY_LEAGUE},
                                     {"_id": 1}):
        return True
    return await db.league_applications.find_one({"season_id": season_id, "season_cancelled": True}, {"_id": 1}) is not None


async def _restore_locked(db, season_id: str, text: str, actor: dict, locked_ids: list[str]) -> dict:
    fresh = await league_service.get_season(db, season_id)
    staffeln = await _staffeln(db, season_id)
    if sorted(row["id"] for row in staffeln) != locked_ids:
        raise LeagueProblem(league_service.CHANGED_MEANWHILE, 409)
    already = fresh.get("status") != CANCELLED
    hint = None
    if already:
        if _last_restore(fresh) is None:
            raise LeagueProblem(NOT_CANCELLED, 409)
    else:
        found = restore_problems(fresh)
        if found:
            raise LeagueProblem(found[0], 409)
        predecessor = await _predecessor_state(db, fresh)
        fresh, predecessor, wrote = await _write_season_back(db, fresh, text, actor, predecessor)
        already = not wrote
        hint = _predecessor_hint(predecessor) if wrote else None
    notes = _Notes(db, fresh)
    if hint:
        await notes.add(hint, "predecessor_taken", ((predecessor or {}).get("taken_by") or {}).get("id"))
    round_no = len(fresh.get("cancel_history") or [])
    entry = _last_restore(fresh) or {}
    # Fehlende Nachrichten vor diesem Lauf (über die Merker) - ein abgebrochenes Verschicken, außer ein anderer Lauf verschickt gerade
    # (``telling_until``, ein Doppelklick ist kein Abbruch).
    telling = as_utc(entry.get("telling_until"))
    unfinished = already and not entry.get("finished_at") and not (telling and telling > now_utc()) and await _messages_open(db, fresh, round_no, entry)
    # Review #2766: Auch mit der Season zurückgeholte Staffeln bekommen die Dauer der Absage gutgeschrieben (gespeicherte Spieler-Fristen,
    # laufende Vetos; im Spielbetrieb dazu ``deadline_rests`` und die Spielzeit) - dieselbe Stelle wie beim Zurücknehmen einer einzelnen
    # Staffel, über Merker idempotent, auch beim Fortsetzen. Erst verschieben, solange die Staffel noch abgesagt ist (die Zeit-Jobs lassen
    # dort keine Spieler-Frist auslaufen), dann den Stand zurückschreiben; Zeitpunkt des Zurücknehmens ist der am Eintrag. Nur solange das
    # Zurücknehmen nicht fertig ist: Ein späterer zweiter Klick (alter Tab) verschiebt nichts mehr.
    from services.league_staffel_restore import after_restore

    pending = not entry.get("finished_at") and entry.get("cancelled_at") and entry.get("restored_at")
    if pending:
        # Noch abgesagte Staffeln (etwa nach einem Abbruch zwischen Season und Staffeln): Ihre Absage dauert bis jetzt - schon Verschobenes
        # rückt nur um die Zeit seither nach (``rest_shifted_to``).
        # Im ersten Lauf ist das der Zeitpunkt am Eintrag; festgehalten an der Staffel wie beim einzelnen Zurücknehmen.
        from services.league_staffel_restore import RESTORING

        still = now_utc().isoformat() if already else entry["restored_at"]
        for row in staffeln:
            if row.get("cancelled_with_season") and row.get("status") == "cancelled":
                await db.tournaments.update_one({"id": row["id"], "status": "cancelled"}, {"$set": {RESTORING: still}})
                await after_restore(db, row["id"], "cancelled", entry["cancelled_at"], still)
    staffel_ids = await _restore_staffeln(db, staffeln, actor, round_no, text, notes)
    if pending:
        for row in await _staffeln(db, season_id):
            if row.get("restored_with_season") == round_no:
                await after_restore(db, row["id"], row.get("status"), entry["cancelled_at"], entry["restored_at"])
    application_ids = await _restore_applications(db, fresh, actor, round_no, text, notes)
    # Fortgesetzt (N2) heißt: Ein früherer Lauf brach ab - hier kam noch etwas zurück, oder es fehlten Nachrichten. Ein Doppelklick ist es nicht.
    change: dict = {}
    if already and (staffel_ids or application_ids or unfinished):
        change[f"{notes.at}.resumed_by"] = actor.get("id")
    if not entry.get("finished_at"):
        # Dieser Lauf verschickt gleich (``_tell_restored`` löscht den Merker danach) - noch unter der Sperre gesetzt, damit ein zweiter
        # Klick ihn sicher sieht.
        change[f"{notes.at}.telling_until"] = (now_utc() + timedelta(minutes=TELLING_MINUTES)).isoformat()
    if change:
        await db.league_seasons.update_one(notes.match, {"$set": change})
    return {"already": already, "season": fresh, "application_ids": application_ids, "staffel_ids": staffel_ids, "hints": notes.texts,
            "notified": 0}


async def _write_season_back(db, fresh: dict, text: str, actor: dict, predecessor: dict | None) -> tuple[dict, dict | None, bool]:
    """Die Season auf ihren Stand davor - die Felder der Absage wandern nach ``cancel_history``. Bedingung: noch abgesagt (gleichzeitig
    gewinnt genau einer). Hat inzwischen eine andere Season den Vorgänger übernommen, bleibt er frei. ``(Season, Vorgänger, geschrieben)``."""
    from pymongo.errors import DuplicateKeyError

    now = now_utc().isoformat()
    for attempt in (0, 1):
        back = bool(predecessor and predecessor["restored"])
        entry = {"cancel_reason": fresh.get("cancel_reason"), "cancelled_at": fresh.get("cancelled_at"), "cancelled_by": fresh.get("cancelled_by"),
                 "status_before_cancel": fresh.get("status_before_cancel") or "draft", "restored_at": now, "restored_by": actor.get("id"),
                 "restore_reason": text, "predecessor_id": (predecessor or {}).get("id"), "predecessor_restored": back if predecessor else None,
                 "predecessor_taken_by": ((predecessor or {}).get("taken_by") or {}).get("id"),
                 # Wer zur Absage angemeldet war (N3) - für Empfänger und neu belegte Plätze; fehlt bei Absagen vor Review #2745.
                 **({"registration_ids": fresh["cancel_registration_ids"]} if isinstance(fresh.get("cancel_registration_ids"), list) else {}),
                 # Belegung zur Absage (N1) - fehlt bei Absagen vor dieser Fassung.
                 **({"seats_at_cancel": fresh["cancel_seats"]} if isinstance(fresh.get("cancel_seats"), dict) else {})}
        change = {"$set": {"status": entry["status_before_cancel"], "updated_at": now, **({"predecessor_id": predecessor["id"]} if back else {})},
                  "$unset": {"cancel_reason": "", "cancelled_at": "", "cancelled_by": "", "status_before_cancel": "", "cancelled_predecessor_id": "",
                             "cancel_registration_ids": "", "cancel_seats": ""},
                  "$push": {"cancel_history": entry}}
        try:
            written = await db.league_seasons.update_one({"id": fresh["id"], "status": CANCELLED}, change)
        except DuplicateKeyError:
            if attempt or not back:
                raise
            # Gerade eben hat eine andere Season den Vorgänger übernommen (eindeutiger Index): ohne ihn noch einmal.
            other = await db.league_seasons.find_one({"predecessor_id": predecessor["id"]}, {"_id": 0, "id": 1, "name": 1})
            predecessor = {**predecessor, "restored": False, "taken_by": other}
            continue
        reloaded = await league_service.get_season(db, fresh["id"])
        if not written.modified_count and _last_restore(reloaded) is None:
            raise LeagueProblem(NOT_CANCELLED, 409)
        return reloaded, predecessor, bool(written.modified_count)
    raise LeagueProblem(league_service.CHANGED_MEANWHILE, 409)  # pragma: no cover - die Schleife endet oben


async def _restore_staffeln(db, staffeln: list[dict], actor: dict, round_no: int, text: str, notes: _Notes) -> list[str]:
    """Nur die mit der Season abgesagten Staffeln (``cancelled_with_season``) - eine vorher einzeln abgesagte bleibt abgesagt."""
    done = []
    for row in staffeln:
        if not row.get("cancelled_with_season") or row.get("status") != "cancelled":
            continue
        status, guessed = await _staffel_before(db, row)
        now = now_utc().isoformat()
        written = await db.tournaments.update_one(
            {"id": row["id"], "status": "cancelled", "cancelled_with_season": True},
            {"$set": {"status": status, "updated_at": now, "restored_with_season": round_no},
             "$unset": {"cancelled_with_season": "", "status_before_cancel": ""}})
        if not written.modified_count:
            continue
        done.append(row["id"])
        if guessed:
            await notes.add(STAFFEL_GUESSED.format(name=_staffel_name(row)), "staffel_guessed", row["id"])
        await db.audit_logs.insert_one({
            "id": new_id(), "action": "tournament.status.change", "actor_id": actor.get("id"), "target_id": row["id"],
            "data": {"previous_status": "cancelled", "status": status, "via": "season_restore", "reason": text,
                     "season_id": (row.get("league_context") or {}).get("season_id")},
            "created_at": now})
    return done


async def _restore_applications(db, season: dict, actor: dict, round_no: int, text: str, notes: _Notes) -> list[str]:
    """Nur die beim Absagen abgelehnten Anträge (``season_cancelled``) - mit ihrem Stand davor und einem Schritt in der Historie. Von Hand
    Abgelehntes bleibt abgelehnt. Ist inzwischen ein anderer Antrag desselben Co-Teams bzw. derselben Person offen (``active_key``), bleibt
    dieser abgelehnt. Was so liegen bleibt (vergeben, Konto gelöscht), verliert ``season_cancelled`` und trägt ``restore_skipped`` - es läuft in
    keinem späteren Durchgang wieder mit und verdrängt nie den neueren Antrag (Review #2745, P6)."""
    from pymongo.errors import DuplicateKeyError

    async def keep(application: dict, reason: str, hint: str) -> None:
        now = now_utc().isoformat()
        written = await db.league_applications.update_one(
            {"id": application["id"], "status": league_applications.REJECTED, "season_cancelled": True},
            {"$set": {"restore_skipped": reason, "restore_skipped_round": round_no, "updated_at": now}, "$unset": {"season_cancelled": "", "before_cancel": ""},
             "$push": {"history": {"status": league_applications.REJECTED, "by": actor.get("id"), "at": now, "reason": hint,
                                   "restore_skipped": reason}}})
        if written.modified_count:
            await notes.add(hint, f"application_{reason}", application["id"])

    done = []
    ready: list[tuple[dict, dict, bool, str]] = []
    for application in await _cancelled_applications(db, season["id"]):
        before, guessed = await _application_before(db, application)
        name = application.get("display_name") or "Anmeldung"
        key = _active_key(application, before["status"])
        if not key:
            await keep(application, SKIPPED_ERASED, APPLICATION_ERASED.format(name=name))
            continue
        if await _taken_keys(db, [key]):
            await keep(application, SKIPPED_TAKEN, APPLICATION_TAKEN.format(name=name))
            continue
        ready.append((application, before, guessed, key))
    # Plätze und Warteliste (Review #2745): Hat inzwischen jemand den Platz bekommen - etwa nach einem Abbruch über „automatisch annehmen“ -,
    # rückt der Antrag auf die Warteliste bzw. in den Eingang, statt zu überbuchen.
    seats = await _seat_plan(db, season, [(application, before["status"]) for application, before, _guessed, _key in ready])
    for application, before, guessed, key in ready:
        name = application.get("display_name") or "Anmeldung"
        status, seat_hint, why = seats[application["id"]]
        now = now_utc().isoformat()
        if status == before["status"]:
            restored = {field: before[field] for field in SNAPSHOT_FIELDS if field in before}
        elif status == league_applications.WAITLIST:
            # Eine Entscheidung des Zurücknehmens: wer zurückgenommen hat, wann - ohne Grund für die Teams.
            restored = {"decided_by": actor.get("id"), "decided_at": now, "decision_reason": None}
        else:
            restored = {}
        step = {"status": status, "by": actor.get("id"), "at": now, "reason": text, "season_restored": True,
                **({"demoted_from": before["status"], "demoted_why": why} if status != before["status"] else {})}
        unset = {"season_cancelled": "", "before_cancel": "", "restore_skipped": "", "restore_skipped_round": "",
                 **{field: "" for field in SNAPSHOT_FIELDS if field not in restored}}
        demoted = {"restore_demoted": before["status"]} if status != before["status"] else {}
        try:
            written = await db.league_applications.update_one(
                {"id": application["id"], "status": league_applications.REJECTED, "season_cancelled": True},
                {"$set": {"status": status, "active_key": key, "season_restored": round_no, "updated_at": now, **restored, **demoted},
                 "$unset": unset, "$push": {"history": step}})
        except DuplicateKeyError:
            # Genau jetzt hat ein anderer Antrag den Schlüssel bekommen (eindeutiger Index).
            await keep(application, SKIPPED_TAKEN, APPLICATION_TAKEN.format(name=name))
            continue
        if not written.modified_count:
            continue
        done.append(application["id"])
        if guessed:
            await notes.add(APPLICATION_GUESSED.format(name=name), "application_guessed", application["id"])
        if seat_hint:
            await notes.add(seat_hint, f"application_{status}", application["id"])
        await league_applications._audit(db, "restore", application, actor.get("id"), reason=text, via="season_restore", status=status,
                                         **({"demoted_from": before["status"]} if status != before["status"] else {}))
    return done


async def _tell_restored(db, league: dict, season: dict) -> int:
    """Genau eine Nachricht samt Mail je Person, die ihre Anmeldung zurückbekommt (``dedupe_key`` je Season, Runde und Person) - wie beim
    Absagen über Glocke, Push und Mail, nie gesammelt. Wer nur in einer weiter abgesagten Staffel steht, hört nichts."""
    from services.user_notifications import create_user_notification

    try:
        season = await league_service.get_season(db, season["id"])
        entry = _last_restore(season)
        if not entry:
            return 0
        at, match = _entry_path(season)
        round_no, registration_ids, cutoff = _basis(season)
        # Nur wer von der Absage betroffen war (Review #2745): Wer nach einem Abbruch neu in eine Staffel kam, hört „findet doch statt“ nicht.
        people, applications, registrations = await _restore_audience(db, season, round_no, registration_ids, cutoff)
        # Nicht mit dem Stand von vor der Absage (N4, letzte Prüfrunde): je Person über die Kennung des Antrags, nie über den Anzeigenamen.
        demoted: dict[str, dict[str, tuple[str, str | None]]] = {}
        for row in applications:
            moved = _moved_state(row)
            if moved:
                for user_id in await league_applications._audience(db, row):
                    demoted.setdefault(user_id, {})[row.get("display_name") or "Anmeldung"] = moved
        dates, _dated = dates_text(season)
        page = f"/liga/{league.get('slug')}/{season.get('slug')}"
        sent = 0
        for user_id in sorted(people):
            headline, text = restore_texts(league, season, people[user_id], entry.get("restore_reason") or "", dates, demoted=demoted.get(user_id))
            key = _restore_key(season["id"], round_no, user_id)
            if await create_user_notification(user_id, headline, text, url=page, kind=RESTORE_NOTE_KIND,
                                              meta={"category": "tournament_updates", "reason": "league_season_restored", "season_id": season["id"],
                                                    "dedupe_key": key, "unique_dedupe": True, "timely": True}):
                sent += 1
            await send_league_mail(db, user_id, headline, text, page, f"{key}:mail", never_collect=True)
        # Merker (N5): wer Bescheid hat - am Antrag (``restore_told``) bzw. für Staffel-Anmeldungen am Eintrag (nur Kennungen der Anmeldungen).
        if applications:
            await db.league_applications.update_many({"id": {"$in": [row["id"] for row in applications]}, "restore_told": {"$ne": round_no}},
                                                     {"$set": {"restore_told": round_no}})
        if registrations:
            await _mark_told_registrations(db, season["id"], {row["id"] for row in registrations})
        if not entry.get("finished_at"):
            await db.league_seasons.update_one(match, {"$unset": {f"{at}.telling_until": ""}})
        return sent
    except Exception:  # noqa: BLE001 - zurückgenommen ist gespeichert; „Zurücknehmen fortsetzen“ holt fehlende Nachrichten nach (dedupe_key)
        logger.warning("[liga] Nachricht zum Zurücknehmen nicht verschickt: %s", log_safe(season.get("id")), exc_info=True)
        try:
            # Abgebrochen, nicht mehr „in Arbeit“: Das nächste Zurücknehmen setzt fort.
            current = await league_service.get_season(db, season["id"])
            if _last_restore(current) is not None:
                at, match = _entry_path(current)
                await db.league_seasons.update_one(match, {"$unset": {f"{at}.telling_until": ""}})
        except Exception:  # noqa: BLE001 - dann läuft der Merker nach ``TELLING_MINUTES`` ab
            logger.warning("[liga] Merker telling_until nicht gelöscht: %s", log_safe(season.get("id")), exc_info=True)
        return None


def _moved_state(application: dict) -> tuple[str, str | None] | None:
    """Steht der Antrag nicht mit seinem Stand von vor der Absage da? ``None``: doch - „gilt wieder“. Sonst ``(heutiger Status, Grund)``:
    Herabgestuft ist er genau dann, wenn ``restore_demoted`` gesetzt ist und er heute anders steht als vor der Absage; der Grund des
    Zurücknehmens (``demoted_why``) gilt nur, solange er noch so steht, wie das Zurücknehmen ihn hinstellte - sonst nennt die Nachricht nur
    den heutigen Stand. Hat die Leitung ihn danach umgestellt, gilt dasselbe."""
    steps = [step for step in application.get("history") or [] if isinstance(step, dict) and step.get("season_restored")]
    restored_to = steps[-1].get("status") if steps else application.get("status")
    before = application.get("restore_demoted") or restored_to
    current = application.get("status")
    if current == before:
        return None
    why = steps[-1].get("demoted_why") if steps and current == restored_to and application.get("restore_demoted") else None
    return current, why


def _restore_key(season_id: str, round_no: int, user_id: str) -> str:
    return f"league-season-restored:{season_id}:{round_no}:{user_id}"


async def _mark_told_registrations(db, season_id: str, ids: set[str]) -> None:
    """``told_registrations`` am Eintrag ergänzen - mit Bedingung auf den gelesenen Stand und neu versucht, wenn ein gleichzeitiger Lauf
    dazwischenkam (``$addToSet`` auf ``cancel_history.<n>`` kann nicht jeder Server bzw. mongomock). So geht kein Merker verloren, und die
    Personenzahl im Protokoll stimmt."""
    for _attempt in range(5):
        current = await league_service.get_season(db, season_id)
        entry = _last_restore(current)
        if entry is None:
            return
        at, match = _entry_path(current)
        old = entry.get("told_registrations")
        merged = sorted(set(old or []) | ids)
        if old is not None and set(old) >= ids:
            return
        condition = {f"{at}.told_registrations": old} if old is not None else {f"{at}.told_registrations": {"$exists": False}}
        if (await db.league_seasons.update_one({**match, **condition}, {"$set": {f"{at}.told_registrations": merged}})).modified_count:
            return
    raise RuntimeError("told_registrations: zu viele gleichzeitige Läufe")


async def restored_dates_warning(db, season: dict, now=None) -> str | None:
    """Für „Was fehlt noch?“: Nach dem Zurücknehmen stehen noch die alten Termine. Solange keine Staffel begonnen hat und Start oder
    Anmeldeschluss in der Vergangenheit liegen, sagt die Prüfung es."""
    from services import league_late

    if _last_restore(season) is None or (season.get("status") or "draft") in league_service.CLOSED_SEASON_STATUSES:
        return None
    moment = now or now_utc()
    what = []
    start = league_service._aware(season.get("start_date"))
    if start and start <= moment:
        what.append("der Start")
    closes = league_late.effective_closes(season)
    if closes and closes <= moment:
        what.append("das Ende der Anmeldung")
    if not what:
        return None
    staffeln = await _staffeln(db, season["id"])
    if any(row.get("status") not in league_service.PRE_START_STATUSES and row.get("status") not in SETTLED_STAFFEL for row in staffeln):
        return None
    return DATES_OLD.format(what=" und ".join(what))


# ---------------------------------------------------------------- Konto löschen und Auskunft (#2745)

def export_query(user_id: str) -> dict:
    """Die Seasons, die die Person als Leitung abgesagt bzw. deren Absage sie zurückgenommen hat."""
    return {"$or": [{"cancelled_by": user_id}, {"cancel_history.cancelled_by": user_id}, {"cancel_history.restored_by": user_id},
                    {"cancel_history.resumed_by": user_id}]}


def export_row(user_id: str):
    """Nur die eigenen Schritte: absagen bzw. zurücknehmen, wann und mit welchem Grund - ohne Kennungen anderer."""
    def shape(row: dict) -> dict:
        entries = [entry for entry in row.get("cancel_history") or [] if isinstance(entry, dict)]
        steps = [{"action": "cancel", "at": entry.get("cancelled_at"), "reason": entry.get("cancel_reason")}
                 for entry in [*entries, row] if entry.get("cancelled_by") == user_id]
        steps += [{"action": "restore", "at": entry.get("restored_at"), "reason": entry.get("restore_reason")}
                  for entry in entries if entry.get("restored_by") == user_id]
        steps += [{"action": "resume", "at": entry.get("finished_at") or entry.get("restored_at"), "reason": None}
                  for entry in entries if entry.get("resumed_by") == user_id]
        return {"season_id": row.get("id"), "league_id": row.get("league_id"), "name": row.get("name"),
                "my_steps": sorted(steps, key=lambda step: str(step.get("at") or ""))}
    return shape


async def scrub_person(db, user_id: str) -> int:
    """Die Season bleibt Vereinsinhalt; wer sie abgesagt bzw. die Absage zurückgenommen hat, fällt heraus (``cancelled_by``, je Eintrag in
    ``cancel_history`` ``cancelled_by`` und ``restored_by``) - wie die übrigen Kennungen beim Löschen eines Kontos auf ``None``. Gezielt je
    Eintrag und Feld (``cancel_history.<n>.<feld>`` mit der Kennung als Bedingung): Ein gleichzeitig angehängter Eintrag geht dabei nicht
    verloren (Review #2745) - Einträge werden nur angehängt, ihre Stelle bleibt."""
    done = (await db.league_seasons.update_many({"cancelled_by": user_id}, {"$set": {"cancelled_by": None}})).modified_count
    async for row in db.league_seasons.find(export_query(user_id), {"_id": 0, "id": 1, "cancel_history": 1}):
        for index, entry in enumerate(row.get("cancel_history") or []):
            for key in ("cancelled_by", "restored_by", "resumed_by"):
                if isinstance(entry, dict) and entry.get(key) == user_id:
                    path = f"cancel_history.{index}.{key}"
                    done += (await db.league_seasons.update_one({"id": row["id"], path: user_id}, {"$set": {path: None}})).modified_count
    return done


# ---------------------------------------------------------------- Warnung ohne Mindestzahl (Nr. 302)

async def entry_shortfall(db, season: dict) -> list[dict]:
    """Zu wenige für den Spielplan, sobald die Anmeldung zu ist (Fenster vorbei bzw. Meldeschluss erreicht) und vor dem Start: je aktiver
    Liga N die angenommenen und zugeteilten Teilnehmer gegen das, was ihre Staffeln brauchen (je Staffel mindestens 2, ohne Staffel 2).
    Angenommene ohne Zuteilung zählen bei ihrer Liga N (übernommen) bzw. bei der einzigen Liga N. Leer heißt: nichts zu warnen.
    Keine Mindestzahl der Leitung, nie automatisch abgesagt."""
    if (season.get("status") or "draft") in league_service.CLOSED_SEASON_STATUSES or not _entry_closed(season):
        return []
    staffeln = await _staffeln(db, season["id"])
    regular = [row for row in staffeln if not (row.get("league_context") or {}).get("kind") and row.get("status") not in SETTLED_STAFFEL]
    if any(row.get("status") not in league_service.PRE_START_STATUSES for row in regular):
        return []
    divisions = await db.league_divisions.find({"season_id": season["id"], "status": "active"}, {"_id": 0}).sort("level", 1).to_list(50)
    if not divisions:
        return []
    staffeln_of = {division["id"]: [row for row in regular if (row.get("league_context") or {}).get("division_id") == division["id"]]
                   for division in divisions}
    rows = await league_applications._staffeln(db, season["id"])
    counts = {division["id"]: 0 for division in divisions}
    per_staffel: dict[str, int] = {}
    if rows:
        seated = await db.tournament_registrations.find(league_applications._seated_query(rows), {"_id": 0, "tournament_id": 1}).to_list(5000)
        where = {row["id"]: (row.get("league_context") or {}).get("division_id") for row in rows}
        for row in seated:
            per_staffel[row["tournament_id"]] = per_staffel.get(row["tournament_id"], 0) + 1
            if where.get(row["tournament_id"]) in counts:
                counts[where[row["tournament_id"]]] += 1
    # Angenommene ohne Zuteilung: Sie zählen bei ihrer Liga N - und solange sie warten, kann die Leitung jede Staffel noch auffüllen.
    waiting = {division["id"]: 0 for division in divisions}
    async for row in db.league_applications.find({"season_id": season["id"], "status": league_applications.ACCEPTED,
                                                  "assignment": {"$exists": False}}, {"_id": 0, "carry_over": 1}):
        target = (row.get("carry_over") or {}).get("division_id")
        if target in counts:
            counts[target] += 1
            waiting[target] += 1
        elif len(divisions) == 1:
            counts[divisions[0]["id"]] += 1
            waiting[divisions[0]["id"]] += 1
        else:
            waiting = {key: value + 1 for key, value in waiting.items()}  # ohne Ziel: wartet für jede Liga N
    out = []
    for division in divisions:
        label = league_service.division_label(division)
        own = staffeln_of[division["id"]]
        needed = 2 * max(1, len(own))
        have = counts[division["id"]]
        if have < needed:
            many = len(own) > 1
            out.append({"division_id": division["id"], "label": label, "have": have, "needed": needed,
                        "text": (f"{label}: Für den Spielplan sind zu wenige dabei – {have} angenommen oder zugeteilt, nötig sind mindestens "
                                 f"{needed}{' (2 je Staffel)' if many else ''}. Entscheide, ob die Season so startet, ob du Staffeln "
                                 "zusammenlegst oder ob du sie absagst.")})
            continue
        if waiting[division["id"]]:
            continue
        # Genug in der Liga N, aber ungleich verteilt (etwa 3 und 1): 2 je Staffel gilt für jede einzelne, sobald niemand mehr wartet.
        for row in sorted(own, key=lambda item: str((item.get("league_context") or {}).get("staffel") or "")):
            seated_here = per_staffel.get(row["id"], 0)
            if seated_here < 2:
                name = f"{label} · {_staffel_name(row)}"
                out.append({"division_id": division["id"], "tournament_id": row["id"], "label": name, "have": seated_here, "needed": 2,
                            "text": (f"{name}: Für den Spielplan sind zu wenige dabei – {seated_here} zugeteilt, nötig sind mindestens 2. "
                                     "Entscheide, ob du Teams verschiebst, Staffeln zusammenlegst oder die Season absagst.")})
    return out


def _entry_closed(season: dict) -> bool:
    """Ist die Anmeldung zu? Mit Fenster: dessen wirksames Ende ist vorbei. Ohne Fenster: der Meldeschluss (Wiener Kalendertag) ist vorbei."""
    state = league_applications.window_state(season)
    if state is not None:
        return state == league_applications.CLOSED
    deadline = season.get("registration_deadline")
    if not deadline:
        return False
    from datetime import datetime, time, timedelta

    from services.matchday_schedule import LOCAL_TZ

    try:
        day = datetime.fromisoformat(str(deadline)[:10]).date()
    except ValueError:
        return False
    return now_utc() >= datetime.combine(day + timedelta(days=1), time(0, 0), tzinfo=LOCAL_TZ)


async def shortfall_sweep(db) -> dict:
    """Job „league_season_shortfall“: Ist die Anmeldung zu und fehlen für den Spielplan Teilnehmer, hört die Leitung (``manage``) es einmal
    je Season (``dedupe_key``). Kein Text an Teams, nie automatisch abgesagt."""
    from services.user_notifications import create_user_notification

    told = 0
    seasons = await db.league_seasons.find({"status": {"$in": ["draft", "active", None]}}, {"_id": 0}).to_list(500)
    for season in seasons:
        try:
            short = await entry_shortfall(db, season)
            if not short:
                continue
            league = await db.leagues.find_one({"id": season.get("league_id")}, {"_id": 0}) or {}
            title = league_applications._season_title(league, season)
            text = f"Die Anmeldung für {title} ist zu. " + " ".join(row["text"] for row in short)
            page = f"/admin/leagues/seasons/{season['id']}"
            for user_id in sorted(await staff_user_ids(db, season.get("league_id"), ("manage",))):
                key = f"{SHORTFALL_KEY}:{season['id']}:{user_id}"
                if await create_user_notification(user_id, "Zu wenige für den Spielplan", text, url=page, kind="tournament_registration",
                                                  meta={"reason": "league_season_shortfall", "season_id": season["id"], "dedupe_key": key,
                                                        "unique_dedupe": True}):
                    told += 1
                    await send_league_mail(db, user_id, "Zu wenige für den Spielplan", text, page, f"{key}:mail")
        except Exception:  # noqa: BLE001 - eine Season hält die anderen nicht auf
            logger.warning("[liga] Warnung „zu wenige“ nicht geprüft: %s", log_safe(season.get("id")), exc_info=True)
    return {"told": told}
