"""Abstimmung im Event (#2612): Die Verwaltung legt am Event Abstimmungen an, die Angemeldeten stimmen ab.

Kein zweites System: Antworten, Auszählung und Ergebnis haben die Form aus ``ballot_views`` - dieselbe wie bei den
Versammlungen (#327). Anders als dort zählt hier die Website selbst, weil eine Rodelbahn kein Vereinsbeschluss ist.

**Einstellbar je Abstimmung**

- ``closes_at``: die Frist (optional). Sie ist ausschließlich: genau zur Frist ist die Abstimmung zu. Maßgeblich ist der
  Zeitpunkt, zu dem der Server die Stimme annimmt. Ohne Frist bleibt sie offen, bis die Verwaltung sie beendet.
- ``max_choices``: 1 heißt eine Antwort, mehr heißt bis zu so viele.
- ``results_visibility``: ``live`` (Ergebnis sofort) oder ``after_close`` (erst nach der Frist bzw. dem Beenden).
- ``voters``: wer abstimmt - ``registered`` (nur die Angemeldeten) oder ``with_companions`` (dazu ihre Begleitpersonen
  mit eigenem, verknüpftem Konto, #2615). Umstellen nur, solange noch niemand abgestimmt hat.

**Wer abstimmt**

Nur Angemeldete (``registered``, ``checked_in``). Wer abgesagt hat oder auf der Warteliste steht, stimmt nicht ab: Die
Abstimmung entscheidet über den Ablauf für die, die fix dabei sind, und eine Warteliste soll keine Stimmen sammeln
können. Rückt jemand nach, stimmt er ab dann mit. Sagt jemand ab, zählt seine Stimme nicht mehr - sie bleibt gespeichert
und zählt wieder, falls die Anmeldung zurückkommt.

**Wähler als Schlüssel**

Eine Stimme gehört einem Wähler ``voter_key`` aus Art und Kennung: ``user:<id>`` für Angemeldete, ``companion:<id>`` für
Begleitpersonen (#2615). Das Konto, das handelt, steht als ``user_id`` daneben (Rechte, Kontolöschung, Auskunft). Eine
Begleitung stimmt nur mit eigenem, verknüpftem Konto ab (Entscheidung 29.11.2026) - über den Link allein sieht sie das
Event, stimmt aber nicht ab. Ein Konto stimmt je Event genau einmal: als Angemeldete oder als Begleitung, nie beides. Die Ansicht zeigt das Stimmrecht
als Liste ``rights`` wie bei den Versammlungen; eine Person hat bei einem Event höchstens eines. Eine Begleitung zählt,
solange ihre Anmeldung zählt und sie darin steht - dieselbe Regel wie für die anmeldende Person selbst.

**Geheim**

Wer wie gestimmt hat, steht nirgends offen. Die Person sieht ihre eigene Stimme, die Verwaltung nur Zahlen. Das
Protokoll hält Anlegen, Ändern, Beenden und Löschen fest - nie eine Stimme.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from pymongo.errors import DuplicateKeyError

from models import new_id, now_utc
from services import ballot_views
from services.log_safe import log_safe
from services.mutation_lock import MutationLockBusy, mutation_lock

logger = logging.getLogger("tls.events.polls")

POLL_LIMIT = 10
OPTION_MIN, OPTION_MAX = 2, 12
QUESTION_MIN, QUESTION_MAX = 3, 200
LABEL_MAX = 80
RESULTS = ("live", "after_close")
VOTERS = ("registered", "with_companions")
VOTERS_WITH_COMPANIONS = "with_companions"
ELIGIBLE_STATUSES = ("registered", "checked_in")
# Ist das Event vorbei, archiviert oder abgesagt, ist jede Abstimmung daran beendet (Review #2612-12).
FINISHED_EVENT_STATUSES = ("completed", "archived", "cancelled")
CODE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
VOTER_USER = "user"
VOTER_COMPANION = "companion"
# So lange wartet eine Stimme bzw. das Beenden auf die Sperre der Abstimmung.
POLL_LOCK_WAIT = 3.0

STATUS_LABELS = {"open": "offen", "closed": "beendet"}
OUTCOME_LABELS = {"winner": "Mehrheit", "tie": "Gleichstand", "none": "Noch keine Stimmen"}
REASON_TEXTS = {
    "login": "Abstimmen können nur Angemeldete – melde dich zuerst an.",
    "not_registered": "Abstimmen können nur Angemeldete dieses Events.",
    "waitlist": "Du stehst auf der Warteliste – abstimmen kannst du, sobald du nachrückst.",
    "cancelled": "Du hast dich abgemeldet – abstimmen können nur Angemeldete.",
    "no_show": "Du bist als nicht erschienen eingetragen – abstimmen können nur Angemeldete.",
    # Begleitpersonen (#2615)
    "companions_excluded": "Bei dieser Abstimmung stimmen nur die Angemeldeten selbst ab.",
    "companion_waitlist": "Die Anmeldung, mit der du kommst, steht auf der Warteliste – abstimmen kannst du, sobald sie nachrückt.",
    "companion_inactive": "Die Anmeldung, mit der du kommst, gilt nicht mehr – abstimmen geht darum nicht.",
    "companion_needs_account": "Zum Abstimmen melde dich an und verknüpfe deinen Link mit deinem Konto.",
}


class PollError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


# ---------------------------------------------------------------- Zeit

def _dt(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        moment = value
    else:
        try:
            moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _event_over(event: dict | None) -> bool:
    return (event or {}).get("status") in FINISHED_EVENT_STATUSES


def has_ended(poll: dict, now: datetime) -> bool:
    """Das eigene Ende der Abstimmung: „Jetzt beenden“ oder die Frist (genau zur Frist ist sie schon zu). Nur dann wird
    das Ergebnis eingefroren - der Status des Events allein nie (Nachprüfung N2: eine Absage lässt sich zurücknehmen)."""
    if poll.get("closed_at") or poll.get("final_result"):
        return True
    closes = _dt(poll.get("closes_at"))
    return bool(closes and now >= closes)


def is_closed(poll: dict, now: datetime, event: dict | None = None) -> bool:
    """Zu zum Abstimmen und Anzeigen: eigenes Ende, oder das Event ist beendet, archiviert oder abgesagt."""
    return has_ended(poll, now) or _event_over(event)


def end_of(poll: dict, now: datetime) -> datetime:
    """Wann die Abstimmung zu war: beendet, Frist - der frühere Zeitpunkt."""
    ends = [moment for moment in (_dt(poll.get("closed_at")), _dt(poll.get("closes_at"))) if moment]
    return min(ends) if ends else now


def results_visible(poll: dict, now: datetime) -> bool:
    """Ergebnis sofort, oder erst nach dem eigenen Ende - ein abgesagtes Event deckt ein verdecktes Ergebnis nicht auf."""
    return poll.get("results_visibility") == "live" or has_ended(poll, now)


def _same_minute(a, b) -> bool:
    """Die Maske schickt eine Frist auf die Minute genau zurück - Sekunden machen sie nicht zu einer anderen."""
    first, second = _dt(a), _dt(b)
    if not first or not second:
        return first == second
    return first.replace(second=0, microsecond=0) == second.replace(second=0, microsecond=0)


# ---------------------------------------------------------------- Prüfen

def _options(raw, existing: list[dict] | None = None) -> list[dict]:
    if not isinstance(raw, list) or len(raw) < OPTION_MIN:
        raise PollError(400, "Eine Abstimmung braucht mindestens zwei Antworten.")
    if len(raw) > OPTION_MAX:
        raise PollError(400, f"Höchstens {OPTION_MAX} Antworten je Abstimmung.")
    used = {option["code"] for option in existing or []}
    taken: set[str] = set()
    seen: set[str] = set()
    out = []
    for index, item in enumerate(raw):
        item = item if isinstance(item, dict) else {}
        label = " ".join(str(item.get("label") or "").split())
        if not label:
            raise PollError(400, f"Antwort {index + 1} ist leer.")
        if len(label) > LABEL_MAX:
            raise PollError(400, f"Antwort {index + 1}: höchstens {LABEL_MAX} Zeichen.")
        if label.casefold() in seen:
            raise PollError(400, f"Die Antwort „{label}“ steht doppelt da.")
        seen.add(label.casefold())
        code = str(item.get("code") or "").strip().lower()
        if code and not CODE.match(code):
            raise PollError(400, f"Antwort {index + 1}: Code nur aus Kleinbuchstaben, Ziffern und Bindestrich.")
        if code in taken:
            raise PollError(400, f"Antwort {index + 1}: Code steht doppelt da.")
        if code:
            taken.add(code)
        out.append({"code": code, "label": label})
    # Neue Antworten ohne Code bekommen den nächsten freien - nie einen, den es früher gab (alte Stimmen zeigen sonst auf
    # die neue Antwort).
    number = 1
    for option in out:
        if option["code"]:
            continue
        while f"o{number}" in taken or f"o{number}" in used:
            number += 1
        option["code"] = f"o{number}"
        taken.add(option["code"])
    return out


def _question(raw) -> str:
    question = " ".join(str(raw or "").split())
    if not QUESTION_MIN <= len(question) <= QUESTION_MAX:
        raise PollError(400, f"Die Frage braucht {QUESTION_MIN} bis {QUESTION_MAX} Zeichen.")
    return question


def _max_choices(raw, options: list[dict]) -> int:
    try:
        value = int(raw if raw is not None else 1)
    except (TypeError, ValueError):
        value = 0
    if not 1 <= value <= len(options):
        raise PollError(400, f"Wie viele Antworten jede Person wählen darf: 1 bis {len(options)}.")
    return value


def _results(raw) -> str:
    value = str(raw or "live")
    if value not in RESULTS:
        raise PollError(400, "Ergebnis: sofort sichtbar (live) oder erst nach der Frist (after_close).")
    return value


def _voters(raw) -> str:
    value = str(raw or VOTERS[0])
    if value not in VOTERS:
        raise PollError(400, "Wer abstimmt: nur Angemeldete (registered) oder auch Begleitpersonen (with_companions).")
    return value


def _closes(raw, now: datetime, *, must_be_future: bool) -> str | None:
    if raw in (None, ""):
        return None
    moment = _dt(raw)
    if not moment:
        raise PollError(400, "Die Frist ist kein gültiger Zeitpunkt.")
    if must_be_future and moment <= now:
        raise PollError(400, "Die Frist liegt in der Vergangenheit – zum sofortigen Schließen ‚Jetzt beenden‘ nutzen.")
    return moment.astimezone(timezone.utc).isoformat()


# ---------------------------------------------------------------- Lesen

async def _active_user_ids(db, event_id: str) -> set[str]:
    return {uid for uid in await db.event_registrations.distinct(
        "user_id", {"event_id": event_id, "status": {"$in": list(ELIGIBLE_STATUSES)}}) if uid}


class Voters:
    """Wer bei einem Event gerade abstimmen darf: die Konten der Angemeldeten und ihre Begleitpersonen (#2615)."""

    def __init__(self, users: set[str], companions: dict[str, str] | None = None):
        self.users = users
        self.companions = companions or {}

    def keys(self, poll: dict) -> set[str]:
        """Die Wähler, deren Stimme bei dieser Abstimmung zählt. Eine Begleitung mit Konto, die selbst angemeldet ist,
        zählt nur einmal - mit der eigenen Anmeldung."""
        out = {voter_key(VOTER_USER, uid) for uid in self.users}
        if (poll.get("voters") or VOTERS[0]) == VOTERS_WITH_COMPANIONS:
            # Nur Begleitungen mit Konto, und jedes Konto nur einmal - auch wenn es (Altbestand) in zwei Anmeldungen stünde.
            counted = set(self.users)
            for cid, uid in sorted(self.companions.items()):
                if uid and uid not in counted:
                    counted.add(uid)
                    out.add(voter_key(VOTER_COMPANION, cid))
        return out


async def active_voters(db, event_id: str) -> Voters:
    from services.event_companions import eligible_companions

    return Voters(await _active_user_ids(db, event_id), await eligible_companions(db, event_id, ELIGIBLE_STATUSES))


async def viewer(db, event: dict, user: dict | None, link: dict | None = None) -> dict:
    """Wer schaut: der Stand der eigenen Anmeldung und - mit Begleit-Link oder verknüpftem Konto - die Begleitung."""
    from services.access_links import validate_access_link
    from services.event_companions import context

    own = None
    if user and user.get("id"):
        registration = await db.event_registrations.find_one(
            {"event_id": event["id"], "user_id": user["id"]}, {"_id": 0, "status": 1})
        own = (registration or {}).get("status")
    if not link and user:
        link = await validate_access_link(db, None, "event", event["id"], user, "view")
    ctx = await context(db, link)
    companion = None
    if ctx:
        companion = {"id": ctx["companion"]["id"], "status": ctx["registration"].get("status"),
                     "registration_id": ctx["registration"]["id"], "user_id": ctx["companion"].get("user_id")}
    return {"user": user if user and user.get("id") else None, "own": own, "companion": companion}


def right_for(poll: dict, who: dict) -> tuple[tuple[str, str] | None, str | None]:
    """Das eine Stimmrecht der Person bei dieser Abstimmung (Art, Kennung) - sonst der Grund."""
    own = who.get("own")
    if own in ELIGIBLE_STATUSES:
        return (VOTER_USER, who["user"]["id"]), None
    companion = who.get("companion")
    if companion:
        if (poll.get("voters") or VOTERS[0]) != VOTERS_WITH_COMPANIONS:
            return None, "companions_excluded"
        if companion["status"] in ELIGIBLE_STATUSES:
            # Nur mit dem eigenen, verknüpften Konto - über den Link allein nicht (Entscheidung 29.11.2026).
            viewer_id = (who.get("user") or {}).get("id")
            if not companion.get("user_id") or companion["user_id"] != viewer_id:
                return None, "companion_needs_account"
            return (VOTER_COMPANION, companion["id"]), None
        if own in ("waitlist", "cancelled", "no_show"):
            return None, own
        return None, "companion_waitlist" if companion["status"] == "waitlist" else "companion_inactive"
    if not who.get("user"):
        return None, "login"
    if own in ("waitlist", "cancelled", "no_show"):
        return None, own
    return None, "not_registered"


async def eligibility(db, event: dict, user: dict | None, poll: dict | None = None, link: dict | None = None) -> tuple[bool, str | None]:
    """Darf die Person abstimmen? Sonst der Grund (``login``, ``not_registered``, ``waitlist``, ``cancelled`` …)."""
    right, reason = right_for(poll or {}, await viewer(db, event, user, link))
    return bool(right), reason


def voter_key(kind: str, ref: str) -> str:
    return f"{kind}:{ref}"


def _row_key(row: dict) -> str:
    return row.get("voter_key") or voter_key(VOTER_USER, row.get("user_id") or "")


async def _counted(db, poll: dict, active: Voters, before: datetime | None = None) -> list[dict]:
    """Die Stimmen, die zählen: die der Wähler, die gerade abstimmen dürfen (Angemeldete, je nach Einstellung ihre
    Begleitpersonen) - mit ``before`` nur die, die bis zum Ende angenommen wurden (die Sperre lässt danach keine mehr zu;
    gleich lautende Zeitstempel zählen, die Uhr ist grob)."""
    rows = await db.event_poll_votes.find({"poll_id": poll["id"]}, {"_id": 0, "user_id": 1, "voter_key": 1, "choices": 1,
                                                                    "voted_at": 1, "updated_at": 1}).to_list(5000)
    keys = active.keys(poll)
    rows = [row for row in rows if _row_key(row) in keys]
    if before is not None:
        rows = [row for row in rows if (_dt(row.get("voted_at") or row.get("updated_at")) or datetime.min.replace(tzinfo=timezone.utc)) <= before]
    return rows


def _tally(poll: dict, counted: list[dict]) -> dict:
    return ballot_views.tally([row.get("choices") or [] for row in counted], ballot_views.options_view(poll.get("options")))


def _result(poll: dict, counted: list[dict] | None = None) -> dict:
    """Das Ergebnis - nach dem Ende das eingefrorene (``final_result``), sonst der Stand der gezählten Stimmen."""
    options = ballot_views.options_view(poll.get("options"))
    tallied = poll.get("final_result") or _tally(poll, counted or [])
    return ballot_views.result_view(
        counts=tallied.get("counts") or {}, options=options, outcome=tallied.get("outcome") or "none",
        outcome_label=OUTCOME_LABELS.get(tallied.get("outcome") or "none", ""), valid=tallied.get("valid"),
        winner=tallied.get("winner") or "",
    )


def _lock(db, poll_id: str):
    """Abstimmen und Beenden laufen je Abstimmung nacheinander: Eine Stimme rutscht nie nach dem Ende durch, und das
    eingefrorene Ergebnis enthält jede Stimme, die vorher angenommen wurde (Review #2612-11)."""
    return mutation_lock(db, f"event_poll:{poll_id}", wait_seconds=POLL_LOCK_WAIT)


async def _freeze_locked(db, event: dict, poll: dict, now: datetime) -> dict:
    """Das Ergebnis festschreiben (nur einmal, nur Zahlen): die Stimmen der Angemeldeten, die vor dem Ende ankamen.
    Spätere Abmeldungen und Kontolöschungen ändern es danach nicht mehr. Der Aufrufer hält die Sperre."""
    fresh = await db.event_polls.find_one({"id": poll["id"]}, {"_id": 0}) or poll
    if fresh.get("final_result") or not has_ended(fresh, now):
        return fresh
    counted = await _counted(db, fresh, await active_voters(db, event["id"]), before=end_of(fresh, now))
    final = {**_tally(fresh, counted), "frozen_at": now.isoformat()}
    await db.event_polls.update_one({"id": fresh["id"], "final_result": None}, {"$set": {"final_result": final}})
    return await db.event_polls.find_one({"id": fresh["id"]}, {"_id": 0}) or fresh


async def freeze_ended(db, event_id: str, *, strict: bool = True) -> int:
    """Vor einer Änderung an Anmeldungen oder Begleitpersonen (#2627): die abgelaufenen, noch nicht eingefrorenen
    Abstimmungen des Events jetzt einfrieren - mit dem Stand vor der Änderung. Sonst fielen beim ersten Lesen nach der
    Frist die Stimmen heraus, deren Anmeldung inzwischen nicht mehr zählt (nicht erschienen, Storno, Absage) oder deren
    Begleitung entfernt wurde. Je Abstimmung unter ihrer Sperre; doppelt aufgerufen friert es genau einmal ein.

    ``strict``: Ist eine Sperre zu lange belegt, geht ``MutationLockBusy`` an den Aufrufer (die Wege unter der Platzsperre
    antworten dann „bitte gleich noch einmal“). Ohne ``strict`` geht es weiter - Absage und Kontolöschung halten nicht an
    einer Abstimmung, der Zeitjob friert kurz danach ein. Gibt zurück, wie viele jetzt eingefroren wurden."""
    now = now_utc()
    rows = await db.event_polls.find({"event_id": event_id, "final_result": None}, {"_id": 0}).to_list(POLL_LIMIT * 2)
    frozen = 0
    for poll in rows:
        if not has_ended(poll, now):
            continue
        try:
            async with _lock(db, poll["id"]):
                fresh = await db.event_polls.find_one({"id": poll["id"]}, {"_id": 0}) or poll
                if fresh.get("final_result"):
                    continue
                after = await _freeze_locked(db, {"id": event_id}, fresh, now)
        except MutationLockBusy:
            if strict:
                raise
            logger.warning("Event %s: Abstimmung %s gerade gesperrt, der Zeitjob friert sie ein", log_safe(event_id),
                           log_safe(poll["id"]))
            continue
        frozen += 1 if after.get("final_result") else 0
    return frozen


async def freeze_sweep(db) -> dict:
    """Zeitjob ``event_poll_freeze`` (#2627): abgelaufene Abstimmungen kurz nach der Frist einfrieren, ohne auf das erste
    Lesen zu warten. Die Frist steht in UTC als ISO-Text; gesucht wird mit einer Minute Spielraum, entschieden mit
    ``has_ended``."""
    now = now_utc()
    cutoff = (now + timedelta(minutes=1)).isoformat()
    rows = await db.event_polls.find(
        {"final_result": None, "$or": [{"closed_at": {"$ne": None}}, {"closes_at": {"$lte": cutoff}}]},
        {"_id": 0, "id": 1, "event_id": 1, "closes_at": 1, "closed_at": 1},
    ).to_list(1000)
    frozen = 0
    for event_id in sorted({row["event_id"] for row in rows if row.get("event_id") and has_ended(row, now)}):
        frozen += await freeze_ended(db, event_id, strict=False)
    return {"frozen": frozen}


async def _frozen(db, event: dict, poll: dict, now: datetime) -> dict:
    """Ist die Abstimmung zu, aber noch nicht eingefroren, jetzt einfrieren (beim ersten Lesen nach der Frist)."""
    if poll.get("final_result") or not has_ended(poll, now):
        return poll
    try:
        async with _lock(db, poll["id"]):
            return await _freeze_locked(db, event, poll, now)
    except MutationLockBusy:
        # Gerade stimmt jemand ab oder beendet - dieses Lesen zeigt den Stand, das nächste das eingefrorene Ergebnis.
        return poll


def _base(poll: dict, now: datetime, event: dict | None = None) -> dict:
    options = ballot_views.options_view(poll.get("options"))
    status = "closed" if is_closed(poll, now, event) else "open"
    max_choices = int(poll.get("max_choices") or 1)
    return {
        "id": poll["id"], "event_id": poll.get("event_id"), "question": poll.get("question") or "",
        "options": options, "max_choices": max_choices, "multiple": max_choices > 1,
        "closes_at": poll.get("closes_at"), "closed_at": poll.get("closed_at"),
        "results_visibility": poll.get("results_visibility") or "live", "voters": poll.get("voters") or "registered",
        "status": status, "status_label": STATUS_LABELS[status],
    }


async def poll_view(db, poll: dict, user: dict | None, *, now: datetime, who: dict,
                    active: Voters, event: dict | None = None) -> dict:
    """Eine Abstimmung, wie die Event-Seite und die App sie der Person zeigen."""
    if event is not None:
        poll = await _frozen(db, event, poll, now)
    view = _base(poll, now, event)
    right, reason = right_for(poll, who)
    ok = bool(right)
    rights = []
    if right:
        key = voter_key(*right)
        own = await db.event_poll_votes.find_one({"poll_id": poll["id"], "voter_key": key}, {"_id": 0, "choices": 1})
        choices = list((own or {}).get("choices") or [])
        labels = ballot_views.labels_of(view["options"])
        rights.append({
            "right_id": key, "for": "self" if right[0] == VOTER_USER else "companion", "name": "",
            "state": "used" if own else "open", "choices": choices,
            "option": choices[0] if choices else "", "option_label": labels.get(choices[0], "") if choices else "",
            "can_use": view["status"] == "open",
        })
    visible = results_visible(poll, now)
    view.update({
        "rights": rights, "can_vote": bool(rights) and view["status"] == "open",
        "reason": None if ok else reason, "reason_text": "" if ok else REASON_TEXTS.get(reason or "", ""),
        "result": (_result(poll) if poll.get("final_result") else _result(poll, await _counted(db, poll, active))) if visible else None,
        "result_hidden": not visible,
    })
    return view


async def admin_view(db, event: dict, poll: dict, *, now: datetime, active: Voters | None = None) -> dict:
    """Für die Verwaltung: immer das Ergebnis als Zahlen, dazu wie viele abstimmen dürfen und abgestimmt haben.
    ``place_plan_poll``: die Antworten sind die Ort-Pläne (#2613) - das Ergebnis lässt sich als Ort übernehmen."""
    from services.event_place_plans import stored_plans

    if active is None:
        active = await active_voters(db, event["id"])
    poll = await _frozen(db, event, poll, now)
    counted = await _counted(db, poll, active)
    view = _base(poll, now, event)
    plan_keys = {plan["key"] for plan in stored_plans(event)}
    codes = [option["code"] for option in view["options"]]
    final = poll.get("final_result")
    view.update({"result": _result(poll, counted), "voters_count": int(final["valid"]) if final else len(counted),
                 "eligible_count": len(active.keys(poll)),
                 "place_plan_poll": bool(plan_keys and codes) and all(code in plan_keys for code in codes),
                 "created_at": poll.get("created_at"), "updated_at": poll.get("updated_at")})
    return view


async def _polls(db, event_id: str) -> list[dict]:
    return await db.event_polls.find({"event_id": event_id}, {"_id": 0}).sort([("created_at", 1)]).to_list(POLL_LIMIT * 2)


async def polls_for_event(db, event: dict, user: dict | None, link: dict | None = None) -> list[dict]:
    """``link``: der gültige Zugangslink des Abrufs - ein Begleit-Link (#2615) gibt das Stimmrecht der Begleitung."""
    now = now_utc()
    polls = await _polls(db, event["id"])
    if not polls:
        return []
    who = await viewer(db, event, user, link)
    active = await active_voters(db, event["id"])
    return [await poll_view(db, poll, user, now=now, who=who, active=active, event=event) for poll in polls]


async def admin_polls(db, event: dict) -> list[dict]:
    now = now_utc()
    active = await active_voters(db, event["id"])
    return [await admin_view(db, event, poll, now=now, active=active) for poll in await _polls(db, event["id"])]


# ---------------------------------------------------------------- Verwaltung

async def _audit(db, action: str, me: dict, event: dict, data: dict) -> None:
    await db.audit_logs.insert_one({"id": new_id(), "action": action, "actor_id": me["id"], "target_id": event["id"],
                                    "data": data, "created_at": now_utc().isoformat()})


async def _poll(db, event: dict, poll_id: str) -> dict:
    poll = await db.event_polls.find_one({"id": poll_id, "event_id": event["id"]}, {"_id": 0})
    if not poll:
        raise PollError(404, "Diese Abstimmung gibt es bei diesem Event nicht.")
    return poll


async def _notice(db, event: dict, poll: dict) -> dict | None:
    """Neue Abstimmung (#2612): wer abstimmen darf, erfährt es einmal - nicht die Warteliste."""
    from services.calendar_items import vienna
    from services.event_changes import inform_registrants

    if event.get("status") in ("draft", "archived", "cancelled"):
        return None
    message = f"Stimm ab: {poll['question']}"
    if poll.get("closes_at"):
        message += f" Abstimmen bis {vienna(poll['closes_at'])}."
    # Eine normale Info (Review #2612-12): nicht zeitkritisch wie eine Absage - Ruhezeit und Sammel-Mail gelten.
    return await inform_registrants(db, event, title="Neue Abstimmung", message=message, dedupe=f"event-poll:{poll['id']}",
                                    statuses=ELIGIBLE_STATUSES, urgent=False)


async def create_poll(db, event: dict, raw: dict, me: dict, *, notify: bool = False) -> dict:
    now = now_utc()
    if await db.event_polls.count_documents({"event_id": event["id"]}) >= POLL_LIMIT:
        raise PollError(409, f"Höchstens {POLL_LIMIT} Abstimmungen je Event.")
    options = _options(raw.get("options"))
    poll = {
        "id": new_id(), "event_id": event["id"], "question": _question(raw.get("question")), "options": options,
        "max_choices": _max_choices(raw.get("max_choices"), options),
        "closes_at": _closes(raw.get("closes_at"), now, must_be_future=True),
        "results_visibility": _results(raw.get("results_visibility")), "voters": _voters(raw.get("voters")),
        "closed_at": None, "created_by": me["id"], "created_at": now.isoformat(), "updated_at": now.isoformat(),
    }
    await db.event_polls.insert_one(dict(poll))
    await _audit(db, "event.poll.create", me, event,
                 {"poll_id": poll["id"], "question": poll["question"], "options": len(options)})
    view = await admin_view(db, event, poll, now=now)
    view["notice"] = await _notice(db, event, poll) if notify else None
    return view


async def update_poll(db, event: dict, poll_id: str, raw: dict, me: dict) -> dict:
    """Ändern: Frage, Antworten, Frist und Einstellungen. Eine Antwort mit Stimmen bleibt - nur ihre Beschriftung ändert sich."""
    now = now_utc()
    poll = await _poll(db, event, poll_id)
    closed = has_ended(poll, now)
    updates: dict = {}
    if "question" in raw:
        updates["question"] = _question(raw.get("question"))
    options = poll.get("options") or []
    voted: set[str] = set()
    most = 0
    async for row in db.event_poll_votes.find({"poll_id": poll["id"]}, {"_id": 0, "choices": 1}):
        voted.update(row.get("choices") or [])
        most = max(most, len(row.get("choices") or []))
    if "options" in raw:
        options = _options(raw.get("options"), existing=poll.get("options"))
        kept = {option["code"] for option in options}
        gone = [option["label"] for option in poll.get("options") or [] if option["code"] in voted and option["code"] not in kept]
        if gone:
            raise PollError(409, f"Für „{gone[0]}“ gibt es schon Stimmen – die Antwort bleibt; ändern lässt sich nur ihre Beschriftung.")
        if closed and kept != {option["code"] for option in poll.get("options") or []}:
            raise PollError(409, "Die Abstimmung ist beendet – Antworten lassen sich nur noch umbenennen.")
        updates["options"] = options
    if "max_choices" in raw or "options" in raw:
        updates["max_choices"] = _max_choices(raw.get("max_choices", poll.get("max_choices")), options)
        # Wer schon mehr Antworten gewählt hat, behielte sonst mehrere Stimmen (Review #2612-6).
        if updates["max_choices"] < most:
            raise PollError(409, f"Es wurde schon mit bis zu {most} Antworten abgestimmt – weniger erlauben geht nicht mehr.")
        if closed and updates["max_choices"] != int(poll.get("max_choices") or 1):
            raise PollError(409, "Die Abstimmung ist beendet – die Zahl der Antworten bleibt.")
    if "closes_at" in raw and not _same_minute(raw.get("closes_at") or None, poll.get("closes_at")):
        # Unverändert (auf die Minute) bleibt die gespeicherte Frist. Sonst: Verlängern geht nur, solange sie läuft - eine
        # neue Frist öffnet eine beendete nicht wieder (Review #2612-8), und eine laufende bekommt keine Frist in der
        # Vergangenheit, die Stimmen still herausfallen ließe (Nachprüfung N1) - dafür gibt es „Jetzt beenden“.
        if closed:
            raise PollError(409, "Die Abstimmung ist beendet – eine neue Frist öffnet sie nicht wieder.")
        updates["closes_at"] = _closes(raw.get("closes_at"), now, must_be_future=True)
    if "results_visibility" in raw:
        updates["results_visibility"] = _results(raw.get("results_visibility"))
    if "voters" in raw and _voters(raw.get("voters")) != (poll.get("voters") or VOTERS[0]):
        # Nach dem Ende bleibt, wer gezählt wurde - das eingefrorene Ergebnis passt sonst nicht mehr zur Einstellung.
        if closed:
            raise PollError(409, "Die Abstimmung ist beendet – wer abstimmt, bleibt.")
        updates["voters"] = _voters(raw.get("voters"))
    if updates:
        updates["updated_at"] = now.isoformat()
        if "voters" in updates:
            # Wer abstimmt, ändert sich nur ohne Stimmen (Review 6) - geprüft und geschrieben unter der Sperre der
            # Abstimmung, damit weder eine Stimme noch das Einfrieren dazwischenrutscht.
            try:
                async with _lock(db, poll["id"]):
                    if await db.event_poll_votes.count_documents({"poll_id": poll["id"]}):
                        raise PollError(409, "Es wurde schon abgestimmt – wer abstimmt, lässt sich nicht mehr ändern.")
                    fresh = await db.event_polls.find_one({"id": poll["id"]}, {"_id": 0}) or poll
                    if has_ended(fresh, now_utc()):
                        raise PollError(409, "Die Abstimmung ist beendet – wer abstimmt, bleibt.")
                    await db.event_polls.update_one({"id": poll["id"]}, {"$set": updates})
            except MutationLockBusy as exc:
                raise PollError(409, "Gerade wird abgestimmt – bitte gleich noch einmal speichern.") from exc
        else:
            await db.event_polls.update_one({"id": poll["id"]}, {"$set": updates})
        await _audit(db, "event.poll.update", me, event, {"poll_id": poll["id"], "fields": sorted(updates)})
    poll.update(updates)
    return await admin_view(db, event, poll, now=now)


async def close_poll(db, event: dict, poll_id: str, me: dict) -> dict:
    """Früher beenden: unter derselben Sperre wie das Abstimmen - danach steht das Ergebnis fest (``final_result``)."""
    poll = await _poll(db, event, poll_id)
    try:
        async with _lock(db, poll["id"]):
            now = now_utc()
            fresh = await db.event_polls.find_one({"id": poll["id"]}, {"_id": 0}) or poll
            if not has_ended(fresh, now):
                ended = await db.event_polls.update_one({"id": poll["id"], "closed_at": None},
                                                        {"$set": {"closed_at": now.isoformat(), "updated_at": now.isoformat()}})
                if ended.modified_count:
                    await _audit(db, "event.poll.close", me, event, {"poll_id": poll["id"]})
            poll = await _freeze_locked(db, event, fresh, now)
    except MutationLockBusy as exc:
        raise PollError(409, "Gerade wird abgestimmt – bitte gleich noch einmal beenden.") from exc
    return await admin_view(db, event, poll, now=now)


async def delete_poll(db, event: dict, poll_id: str, me: dict) -> dict:
    poll = await _poll(db, event, poll_id)
    removed = (await db.event_poll_votes.delete_many({"poll_id": poll["id"]})).deleted_count
    await db.event_polls.delete_one({"id": poll["id"]})
    await _audit(db, "event.poll.delete", me, event, {"poll_id": poll["id"], "question": poll.get("question"), "votes": removed})
    return {"ok": True, "votes": removed}


# ---------------------------------------------------------------- Abstimmen

def _choices(raw, poll: dict) -> list[str]:
    codes = [option["code"] for option in ballot_views.options_view(poll.get("options"))]
    chosen = [str(code) for code in raw] if isinstance(raw, list) else []
    if not chosen:
        raise PollError(400, "Bitte eine Antwort wählen.")
    if len(set(chosen)) != len(chosen):
        raise PollError(400, "Jede Antwort zählt nur einmal.")
    unknown = [code for code in chosen if code not in codes]
    if unknown:
        raise PollError(400, "Diese Antwort gibt es bei dieser Abstimmung nicht.")
    limit = int(poll.get("max_choices") or 1)
    if len(chosen) > limit:
        raise PollError(400, "Bitte nur eine Antwort wählen." if limit == 1 else f"Bitte höchstens {limit} Antworten wählen.")
    # In der Reihenfolge der Antworten - dieselbe Wahl ist immer dieselbe Liste.
    return [code for code in codes if code in chosen]


async def _write_vote(db, event: dict, poll: dict, right: tuple[str, str], who: dict, choices: list[str], now: datetime) -> None:
    kind, ref = right
    key = voter_key(kind, ref)
    stamp = now.isoformat()
    # Das Konto, das handelt: bei Angemeldeten das eigene, bei einer Begleitung ihr verknüpftes (sonst keines).
    user_id = who["user"]["id"] if kind == VOTER_USER else (who.get("companion") or {}).get("user_id")
    fields = {"choices": choices, "updated_at": stamp, "voted_at": stamp, "user_id": user_id, "event_id": event["id"],
              "voter_kind": kind}
    if kind == VOTER_COMPANION:
        fields["registration_id"] = who["companion"]["registration_id"]
    where = {"poll_id": poll["id"], "voter_key": key}
    try:
        # Eine Zeile je Wähler: zwei gleichzeitige Stimmen derselben Person treffen dieselbe Zeile, die spätere gilt.
        await db.event_poll_votes.update_one(where, {"$set": fields, "$setOnInsert": {"id": new_id(), "created_at": stamp}},
                                             upsert=True)
    except DuplicateKeyError:
        # Auf echtem MongoDB legen zwei gleichzeitige Upserts nicht beide an - der zweite trifft den eindeutigen Index.
        logger.info("Event %s: Stimme gleichzeitig abgegeben, zweite als Änderung", log_safe(event["id"]))
        await db.event_poll_votes.update_one(where, {"$set": fields})


async def cast(db, event: dict, poll_id: str, user: dict | None, raw_choices, link: dict | None = None) -> dict:
    """Eine Stimme abgeben oder ändern - je Wähler genau eine, bis zur Frist. ``link``: ein Begleit-Link (#2615) lässt
    die Begleitung ohne Konto abstimmen."""
    poll = await _poll(db, event, poll_id)
    if event.get("status") == "cancelled":
        raise PollError(409, "Das Event ist abgesagt – abgestimmt wird nicht mehr.")
    if _event_over(event):
        raise PollError(409, "Das Event ist vorbei – die Abstimmung ist beendet.")
    who = await viewer(db, event, user, link)
    right, reason = right_for(poll, who)
    if not right:
        raise PollError(401 if reason == "login" else 403, REASON_TEXTS.get(reason or "", REASON_TEXTS["not_registered"]))
    choices = _choices(raw_choices, poll)
    try:
        # Prüfen und Schreiben unter der Sperre der Abstimmung: Beenden und Einfrieren warten, bis die Stimme steht - und
        # eine Stimme, die nach dem Ende kommt, sieht hier das Ende (Review #2612-11).
        async with _lock(db, poll["id"]):
            poll = await db.event_polls.find_one({"id": poll["id"]}, {"_id": 0}) or poll
            now = now_utc()
            if is_closed(poll, now, event):
                raise PollError(409, "Die Frist ist vorbei – die Abstimmung ist zu."
                                if poll.get("closes_at") and not poll.get("closed_at") else "Die Abstimmung ist beendet.")
            # Das Stimmrecht unter der Sperre noch einmal: eine Begleitung, die gerade entfernt wurde, stimmt nicht mehr ab.
            who = await viewer(db, event, user, link)
            right, reason = right_for(poll, who)
            if not right:
                raise PollError(403, REASON_TEXTS.get(reason or "", REASON_TEXTS["not_registered"]))
            await _write_vote(db, event, poll, right, who, choices, now)
    except MutationLockBusy as exc:
        raise PollError(409, "Gerade ist viel los bei dieser Abstimmung – bitte gleich noch einmal abstimmen.") from exc
    active = await active_voters(db, event["id"])
    return await poll_view(db, poll, user, now=now, who=who, active=active)


async def forget_event(db, event_id: str) -> None:
    """Mit dem Event gehen seine Abstimmungen samt Stimmen."""
    await db.event_poll_votes.delete_many({"event_id": event_id})
    await db.event_polls.delete_many({"event_id": event_id})
