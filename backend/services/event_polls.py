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

**Live-Abstimmung am Event-Abend (#1670)**

``audience`` macht eine Abstimmung zur Publikumsabstimmung: Spiel des Abends, Publikumsliebling oder Beste Aktion. Sie
beginnt im Stand ``waiting`` und nimmt erst Stimmen an, wenn die Leitung sie öffnet (``opened_at``); beendet wird sie wie
jede andere. Je Person genau eine Antwort, das Ergebnis ist immer live (der TV zeigt die Balken,
``services/event_audience_tv.py``). Eine Antwort kann eine Person nennen (``user_id``) - gewinnt sie, bekommt diese
Person beim Einfrieren das Abzeichen „Vom Publikum gewählt“ (Zähler ``audience_votes_won``). Öffentlich steht die
Kennung nirgends, nur die Verwaltung sieht sie.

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
from services import ballot_views, event_sites
from services.event_sites import skipped_of
from services.log_safe import log_safe
from services.mutation_lock import MutationLockBusy
# Zählen und Einfrieren stehen in event_poll_freeze (#2627) - hier weitergereicht, damit alle Aufrufer bleiben, wie sie sind.
from services.event_poll_freeze import (  # noqa: F401
    ELIGIBLE_STATUSES, POLL_LOCK_WAIT, VOTER_COMPANION, VOTER_USER, VOTERS, VOTERS_WITH_COMPANIONS, Voters, _counted, _dt,
    _freeze_locked, _lock, _row_key, _tally, active_voters, end_of, freeze_ended, freeze_sweep, has_ended, live_polls_held,
    open_options, voter_key,
)

logger = logging.getLogger("tls.events.polls")

POLL_LIMIT = 10
OPTION_MIN, OPTION_MAX = 2, 12
QUESTION_MIN, QUESTION_MAX = 3, 200
LABEL_MAX = 80
RESULTS = ("live", "after_close")
# Ist das Event vorbei, archiviert oder abgesagt, ist jede Abstimmung daran beendet (Review #2612-12).
FINISHED_EVENT_STATUSES = ("completed", "archived", "cancelled")
CODE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
# Erinnerung vor der Frist (#2618): so viele Stunden vorher, 0 = keine. Vorgabe auch für ältere Abstimmungen ohne Feld.
REMINDER_DEFAULT_HOURS = 24
REMINDER_MAX_HOURS = 168
REMINDER_KIND = "event_poll_reminder"
REMINDER_CATEGORY = "tournament_updates"

STATUS_LABELS = {"waiting": "noch nicht offen", "open": "offen", "closed": "beendet"}
# Live-Abstimmung am Event-Abend (#1670): die drei Arten mit ihrem Namen.
AUDIENCE = {"game_of_night": "Spiel des Abends", "crowd_favourite": "Publikumsliebling", "best_action": "Beste Aktion"}
NOT_OPEN = "Die Abstimmung ist noch nicht geöffnet – die Leitung gibt sie gleich frei."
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
    # Standorte (#2636): über die Pläne eines Standorts stimmt nur ab, wer dort dabei ist.
    "location_skipped": "Zu diesem Standort kommst du laut deiner Anmeldung nicht – über seine Pläne stimmen nur die ab, die dort dabei sind.",
}
PLAN_CANCELLED = "Dieser Plan ist abgesagt – bitte wähle einen anderen."


class PollError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


# ---------------------------------------------------------------- Zeit


def _event_over(event: dict | None) -> bool:
    return (event or {}).get("status") in FINISHED_EVENT_STATUSES


def is_closed(poll: dict, now: datetime, event: dict | None = None) -> bool:
    """Zu zum Abstimmen und Anzeigen: eigenes Ende, oder das Event ist beendet, archiviert oder abgesagt."""
    return has_ended(poll, now) or _event_over(event)


def is_waiting(poll: dict, now: datetime) -> bool:
    """Live-Abstimmung (#1670), die die Leitung noch nicht geöffnet hat - abgestimmt wird erst danach."""
    return bool(poll.get("audience")) and not poll.get("opened_at") and not has_ended(poll, now)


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


def _audience(raw) -> str | None:
    value = str(raw or "").strip()
    if not value:
        return None
    if value not in AUDIENCE:
        raise PollError(400, "Art der Live-Abstimmung: Spiel des Abends, Publikumsliebling oder Beste Aktion.")
    return value


async def _with_people(db, raw, options: list[dict], audience: str | None, previous: list[dict] | None = None) -> list[dict]:
    """Live-Abstimmung (#1670): eine Antwort darf eine Person nennen - sie bekommt beim Sieg das Abzeichen. Die Kennung
    muss ein Konto sein; bei anderen Abstimmungen gibt es das Feld nicht. Beim Ändern bleibt die Person einer Antwort, wenn
    ``user_id`` fehlt; leer (``null`` oder "") nimmt sie heraus."""
    if not audience:
        return options
    items = raw if isinstance(raw, list) else []
    before = {option.get("code"): option.get("user_id") for option in previous or [] if isinstance(option, dict)}
    seen: set[str] = set()
    for index, option in enumerate(options):
        item = items[index] if index < len(items) and isinstance(items[index], dict) else {}
        user_id = str((item.get("user_id") if "user_id" in item else before.get(option.get("code"))) or "").strip()
        option.pop("user_id", None)
        if not user_id:
            continue
        if user_id in seen:
            raise PollError(400, f"Antwort {index + 1}: Diese Person steht schon bei einer anderen Antwort.")
        if user_id != before.get(option.get("code")) and not await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1}):
            raise PollError(400, f"Antwort {index + 1}: Diese Person gibt es nicht.")
        seen.add(user_id)
        option["user_id"] = user_id
    return options


def _people(options: list[dict]) -> dict:
    return {option.get("code"): option.get("user_id") for option in options if isinstance(option, dict) and option.get("user_id")}


def _voters(raw) -> str:
    value = str(raw or VOTERS[0])
    if value not in VOTERS:
        raise PollError(400, "Wer abstimmt: nur Angemeldete (registered) oder auch Begleitpersonen (with_companions).")
    return value


def _reminder_hours(raw) -> int:
    if raw is None:
        return REMINDER_DEFAULT_HOURS
    if isinstance(raw, bool) or not isinstance(raw, int) or not 0 <= raw <= REMINDER_MAX_HOURS:
        raise PollError(400, f"Erinnerung: 0 (keine) bis {REMINDER_MAX_HOURS} Stunden vor der Frist.")
    return raw


def reminder_hours(poll: dict) -> int:
    """Wie viele Stunden vor der Frist erinnert wird - ältere Abstimmungen ohne Feld mit der Vorgabe."""
    value = poll.get("reminder_hours")
    return value if isinstance(value, int) and not isinstance(value, bool) else REMINDER_DEFAULT_HOURS


def reminder_at(poll: dict) -> datetime | None:
    """Wann die Erinnerung fällig ist - ohne Frist, abgeschaltet oder bei einer Live-Abstimmung (#1670) nie: die läuft am
    Abend vor Ort, und vor dem Öffnen könnte ohnehin niemand abstimmen."""
    if poll.get("audience"):
        return None
    closes = _dt(poll.get("closes_at"))
    hours = reminder_hours(poll)
    return closes - timedelta(hours=hours) if closes and hours else None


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


async def viewer(db, event: dict, user: dict | None, link: dict | None = None) -> dict:
    """Wer schaut: der Stand der eigenen Anmeldung und - mit Begleit-Link oder verknüpftem Konto - die Begleitung."""
    from services.access_links import validate_access_link
    from services.event_companions import context

    own = None
    own_skipped: set[str] = set()
    if user and user.get("id"):
        registration = await db.event_registrations.find_one(
            {"event_id": event["id"], "user_id": user["id"]}, {"_id": 0, "status": 1, "skipped_locations": 1})
        own = (registration or {}).get("status")
        own_skipped = skipped_of(registration)
    if not link and user:
        link = await validate_access_link(db, None, "event", event["id"], user, "view")
    ctx = await context(db, link)
    companion = None
    if ctx:
        # Eine Begleitung folgt der Standort-Auswahl ihrer Anmeldung (#2636).
        companion = {"id": ctx["companion"]["id"], "status": ctx["registration"].get("status"),
                     "registration_id": ctx["registration"]["id"], "user_id": ctx["companion"].get("user_id"),
                     "skipped": skipped_of(ctx["registration"])}
    return {"user": user if user and user.get("id") else None, "own": own, "companion": companion, "own_skipped": own_skipped}


def right_for(poll: dict, who: dict) -> tuple[tuple[str, str] | None, str | None]:
    """Das eine Stimmrecht der Person bei dieser Abstimmung (Art, Kennung) - sonst der Grund."""
    own = who.get("own")
    place = poll.get("location_key")
    if own in ELIGIBLE_STATUSES:
        if place and place in (who.get("own_skipped") or set()):
            return None, "location_skipped"
        return (VOTER_USER, who["user"]["id"]), None
    companion = who.get("companion")
    if companion:
        if (poll.get("voters") or VOTERS[0]) != VOTERS_WITH_COMPANIONS:
            return None, "companions_excluded"
        if companion["status"] in ELIGIBLE_STATUSES and place and place in (companion.get("skipped") or set()):
            return None, "location_skipped"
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


def _result(poll: dict, counted: list[dict] | None = None) -> dict:
    """Das Ergebnis - nach dem Ende das eingefrorene (``final_result``), sonst der Stand der gezählten Stimmen. Ein
    abgesagter Plan (#2636) steht nicht mehr darin."""
    options = ballot_views.options_view(open_options(poll))
    tallied = poll.get("final_result") or _tally(poll, counted or [])
    view = ballot_views.result_view(
        counts=tallied.get("counts") or {}, options=options, outcome=tallied.get("outcome") or "none",
        outcome_label=OUTCOME_LABELS.get(tallied.get("outcome") or "none", ""), valid=tallied.get("valid"),
        winner=tallied.get("winner") or "",
    )
    # Der Name einer Antwort kommt immer aus allen Antworten - auch ein später abgesagter Sieger heißt nie nur „plan-b“.
    view["winner_label"] = all_labels(poll).get(view["winner"], view["winner_label"]) if view["winner"] else view["winner_label"]
    return view


def all_labels(poll: dict) -> dict[str, str]:
    return ballot_views.labels_of(ballot_views.options_view(poll.get("options")))


async def _deliver_site_notices(db, event_id: str, poll: dict) -> None:
    """Hat das Einfrieren einer Abstimmung über die Pläne eines Standorts Zeit oder Ort geändert (#2636), geht die
    Nachricht gleich hinaus - sonst spätestens mit dem Zeitjob."""
    if not poll.get("location_key"):
        return
    from services.event_site_actions import deliver_notices

    try:
        await deliver_notices(db, event_id)
    except Exception:
        logger.warning("Event %s: Nachricht nach der Abstimmung nicht verschickt", log_safe(event_id), exc_info=True)


async def _frozen(db, event: dict, poll: dict, now: datetime) -> dict:
    """Ist die Abstimmung zu, aber noch nicht eingefroren, jetzt einfrieren (beim ersten Lesen nach der Frist)."""
    if poll.get("final_result") or not has_ended(poll, now):
        return poll
    try:
        async with _lock(db, poll["id"]):
            frozen = await _freeze_locked(db, event, poll, now)
    except MutationLockBusy:
        # Gerade stimmt jemand ab oder beendet - dieses Lesen zeigt den Stand, das nächste das eingefrorene Ergebnis.
        return poll
    await _deliver_site_notices(db, event["id"], frozen)
    return frozen


def _cancelled_options(poll: dict, event: dict | None) -> list[dict]:
    """Die Antworten abgesagter Pläne (#2636) mit Grund - die Seite zeigt sie durchgestrichen, wählbar sind sie nicht."""
    place = event_sites.find_place(event or {}, poll.get("location_key") or "") if poll.get("location_key") else None
    reasons = {plan["key"]: plan.get("cancel_reason") or "" for plan in event_sites.plans_of(place or {})}
    return [{"code": str(option.get("code") or ""), "label": str(option.get("label") or ""),
             "reason": reasons.get(option.get("code"), "")}
            for option in poll.get("options") or [] if isinstance(option, dict) and option.get("cancelled")]


def _base(poll: dict, now: datetime, event: dict | None = None) -> dict:
    options = ballot_views.options_view(open_options(poll))
    status = "closed" if is_closed(poll, now, event) else "waiting" if is_waiting(poll, now) else "open"
    max_choices = min(int(poll.get("max_choices") or 1), max(len(options), 1))
    return {
        "id": poll["id"], "event_id": poll.get("event_id"), "question": poll.get("question") or "",
        "options": options, "max_choices": max_choices, "multiple": max_choices > 1,
        # Abstimmung über die Pläne eines Standorts (#2636): an ihn gebunden; abgesagte Pläne stehen gesondert.
        "location_key": poll.get("location_key"), "cancelled_options": _cancelled_options(poll, event),
        "closes_at": poll.get("closes_at"), "closed_at": poll.get("closed_at"),
        "results_visibility": poll.get("results_visibility") or "live", "voters": poll.get("voters") or "registered",
        "status": status, "status_label": STATUS_LABELS[status],
        # Live-Abstimmung am Event-Abend (#1670): Art, Name der Art und wann die Leitung sie geöffnet hat.
        "audience": poll.get("audience"), "audience_label": AUDIENCE.get(poll.get("audience") or "", ""),
        "opened_at": poll.get("opened_at"),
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
        labels = all_labels(poll)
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
    remind = reminder_at(poll)
    created = _dt(poll.get("created_at"))
    if remind and created and remind <= created:
        remind = None   # kürzer als der Vorlauf: entfällt (``reminder_sweep``)
    view.update({"result": _result(poll, counted), "voters_count": int(final["valid"]) if final else len(counted),
                 "eligible_count": len(active.keys(poll)),
                 # Erinnerung vor der Frist (#2618) - nur für die Verwaltung.
                 "reminder_hours": reminder_hours(poll), "reminder_at": remind.isoformat() if remind else None,
                 "reminded_at": poll.get("reminded_at"),
                 "place_plan_poll": bool(plan_keys and codes) and all(code in plan_keys for code in codes)
                 and not poll.get("location_key"),
                 # Über die Pläne eines Standorts (#2636): das Ergebnis entscheidet ihn, wenn die Leitung nichts festlegt.
                 "site_poll": bool(poll.get("location_key")),
                 # Live-Abstimmung (#1670): welche Antwort welche Person meint (Kennung und Name) - nur für die Verwaltung.
                 "option_people": await _option_people(db, poll),
                 "created_at": poll.get("created_at"), "updated_at": poll.get("updated_at")})
    return view


async def _option_people(db, poll: dict) -> dict:
    ids = [option["user_id"] for option in poll.get("options") or [] if isinstance(option, dict) and option.get("user_id")]
    if not ids:
        return {}
    names = {row["id"]: row.get("display_name") or row.get("username") or ""
             async for row in db.users.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "username": 1, "display_name": 1})}
    return {option["code"]: {"user_id": option["user_id"], "name": names.get(option["user_id"], "")}
            for option in poll.get("options") or [] if isinstance(option, dict) and option.get("user_id")}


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
    message = f"{'Jetzt live' if poll.get('audience') else 'Stimm ab'}: {poll['question']}"
    if poll.get("closes_at"):
        message += f" Abstimmen bis {vienna(poll['closes_at'])}."
    # Eine normale Info (Review #2612-12): nicht zeitkritisch wie eine Absage - Ruhezeit und Sammel-Mail gelten.
    return await inform_registrants(db, event, title="Neue Abstimmung", message=message, dedupe=f"event-poll:{poll['id']}",
                                    statuses=ELIGIBLE_STATUSES, urgent=False, location_key=poll.get("location_key"))


# Eine Erinnerung geht nicht an Events in diesen Ständen (wie „Neue Abstimmung“, dazu vorbei).
REMINDER_SKIPPED_EVENT_STATUSES = ("draft", *FINISHED_EVENT_STATUSES)


async def _unvoted_accounts(db, event: dict, poll: dict) -> list[str]:
    """Die Konten aller, die bei dieser Abstimmung abstimmen dürfen und es noch nicht getan haben - Angemeldete und, wenn
    die Abstimmung sie mitzählt, Begleitpersonen mit eigenem Konto (dieselbe Regel wie beim Zählen, ``Voters.keys``)."""
    active = await active_voters(db, event["id"])
    voted = {_row_key(row) async for row in db.event_poll_votes.find({"poll_id": poll["id"]}, {"_id": 0, "user_id": 1, "voter_key": 1})}
    accounts = set()
    for key in active.keys(poll) - voted:
        kind, _, ref = key.partition(":")
        account = ref if kind == VOTER_USER else active.companions.get(ref)
        if account:
            accounts.add(account)
    return sorted(accounts)


async def _remind(db, event: dict, poll: dict) -> tuple[int, int]:
    """Die Erinnerung einer Abstimmung: je Person genau eine - ``unique_dedupe`` (Teilindex ``user_unique_dedupe``) hält auch
    parallele Läufe auf. ``stale_after``: Endet die Ruhezeit der Person erst nach der Frist, bleibt nur die Glocke (ein Push
    danach wäre überholt). Gibt zurück: wie viele angelegt, bei wie vielen ein Fehler."""
    from services.calendar_items import vienna
    from services.event_changes import _recipients
    from services.user_notifications import create_user_notification

    name = event.get("name") or "Event"
    path = f"/events/{event.get('slug') or event['id']}"
    body = f"Du hast noch nicht abgestimmt: {poll.get('question') or ''} Abstimmen bis {vienna(poll['closes_at'])}."
    sent = failed = 0
    for user in await _recipients(db, await _unvoted_accounts(db, event, poll)):
        try:
            doc = await create_user_notification(
                user["id"], f"{name}: Abstimmung endet bald", body, path, kind=REMINDER_KIND,
                meta={"category": REMINDER_CATEGORY, "event_id": event["id"], "poll_id": poll["id"],
                      "dedupe_key": f"event-poll-reminder:{poll['id']}:{user['id']}", "unique_dedupe": True,
                      "stale_after": poll["closes_at"]},
            )
            sent += 1 if doc else 0   # None: schon erinnert (dedupe_key) oder alle Wege abgeschaltet - kein Fehler
        except Exception:
            failed += 1
            logger.warning("Event %s: Erinnerung an %s nicht angelegt", log_safe(event["id"]), log_safe(user["id"]), exc_info=True)
    return sent, failed


async def reminder_sweep(db) -> dict:
    """Zeitjob ``event_poll_reminders`` (#2618): kurz vor der Frist alle erinnern, die abstimmen dürfen und noch nicht
    abgestimmt haben. Fällig ab ``reminder_at`` bis zur Frist; danach, ohne Frist, abgeschaltet oder beendet nie. Ist die
    Abstimmung kürzer als der Vorlauf (Erinnerung läge vor dem Anlegen), entfällt sie. Nach dem Senden steht
    ``reminded_at`` an der Abstimmung - eine zweite Runde gibt es nicht, auch nicht nach einer neuen Frist. Schlägt es bei
    einer Person fehl (oder bricht ein Lauf ab), bleibt ``reminded_at`` leer, und der nächste Lauf holt nur nach, wer noch
    fehlt (``dedupe_key``) - bis zur Frist."""
    now = now_utc()
    rows = await db.event_polls.find(
        {"final_result": None, "closed_at": None, "reminded_at": None, "closes_at": {"$gt": now.isoformat()}}, {"_id": 0},
    ).to_list(1000)
    polls = notified = 0
    for poll in rows:
        due, closes, created = reminder_at(poll), _dt(poll.get("closes_at")), _dt(poll.get("created_at"))
        if not due or not closes or now < due or now >= closes or (created and due <= created):
            continue
        event = await db.events.find_one({"id": poll.get("event_id")}, {"_id": 0, "id": 1, "name": 1, "slug": 1, "status": 1})
        if not event or event.get("status") in REMINDER_SKIPPED_EVENT_STATUSES:
            continue
        sent, failed = await _remind(db, event, poll)
        notified += sent
        if failed:
            continue   # nachholen im nächsten Lauf - wer schon eine hat, bekommt keine zweite
        await db.event_polls.update_one({"id": poll["id"], "reminded_at": None}, {"$set": {"reminded_at": now.isoformat()}})
        polls += 1
    return {"polls": polls, "notified": notified}


def _site_options(event: dict, location_key: str, options: list[dict], previous: list[dict] | None = None) -> list[dict]:
    """Abstimmung über die Pläne eines Standorts (#2636): jede Antwort ist ein Plan dieses Standorts (Code = Schlüssel).
    Abgesagte Pläne kommen nicht neu dazu; eine schon gesperrte Antwort bleibt gesperrt."""
    place = event_sites.find_place(event, location_key)
    if not place or not event_sites.plans_of(place):
        raise PollError(400, "Diesen Standort mit Plänen gibt es bei diesem Event nicht – bitte die Seite neu laden.")
    if not event_sites.is_active(place):
        raise PollError(409, f"„{event_sites.site_label(place)}“ ist abgesagt – darüber wird nicht abgestimmt.")
    if previous is None and place.get("chosen_plan"):
        raise PollError(409, f"Bei „{event_sites.site_label(place)}“ ist schon ein Plan festgelegt – eine Abstimmung entscheidet "
                             "nichts mehr. Zum Abstimmen zuerst eine Absage oder Festlegung zurücknehmen.")
    plans = {plan["key"]: plan for plan in event_sites.plans_of(place)}
    locked = {option.get("code") for option in previous or [] if option.get("cancelled")}
    out = []
    for option in options:
        plan = plans.get(option["code"])
        if not plan:
            raise PollError(400, f"„{option['label']}“ ist kein Plan von „{event_sites.site_label(place)}“.")
        if not event_sites.plan_open(plan) and option["code"] not in locked:
            raise PollError(409, f"„{option['label']}“ ist abgesagt – nur offene Pläne stehen zur Wahl.")
        out.append({**option, **({"cancelled": True} if not event_sites.plan_open(plan) else {})})
    return out


async def create_poll(db, event: dict, raw: dict, me: dict, *, notify: bool = False) -> dict:
    now = now_utc()
    if await db.event_polls.count_documents({"event_id": event["id"]}) >= POLL_LIMIT:
        raise PollError(409, f"Höchstens {POLL_LIMIT} Abstimmungen je Event.")
    options = _options(raw.get("options"))
    audience = _audience(raw.get("audience"))
    location_key = str(raw.get("location_key") or "").strip() or None
    if audience and location_key:
        raise PollError(400, "Eine Live-Abstimmung gehört nicht zu den Plänen eines Standorts.")
    options = await _with_people(db, raw.get("options"), options, audience)
    if audience:
        # Je Person eine Antwort, Ergebnis immer live (#1670) - sonst zeigt der TV keine Balken.
        raw = {**raw, "max_choices": 1, "results_visibility": "live", "reminder_hours": 0,
               "question": raw.get("question") or AUDIENCE[audience]}
    if location_key:
        options = _site_options(event, location_key, options)
        if await db.event_polls.find_one({"event_id": event["id"], "location_key": location_key}, {"_id": 0, "id": 1}):
            raise PollError(409, "Über die Pläne dieses Standorts gibt es schon eine Abstimmung.")
    poll = {
        "id": new_id(), "event_id": event["id"], "question": _question(raw.get("question")), "options": options,
        "max_choices": _max_choices(raw.get("max_choices"), options),
        "closes_at": _closes(raw.get("closes_at"), now, must_be_future=True),
        "results_visibility": _results(raw.get("results_visibility")), "voters": _voters(raw.get("voters")),
        "reminder_hours": _reminder_hours(raw.get("reminder_hours")), "reminded_at": None,
        "closed_at": None, "created_by": me["id"], "created_at": now.isoformat(), "updated_at": now.isoformat(),
        **({"location_key": location_key} if location_key else {}),
        # Eine Live-Abstimmung kündigt sich erst beim Öffnen an - vorher kann niemand abstimmen.
        **({"audience": audience, "opened_at": None, "notify_on_open": bool(notify)} if audience else {}),
    }
    await db.event_polls.insert_one(dict(poll))
    await _audit(db, "event.poll.create", me, event,
                 {"poll_id": poll["id"], "question": poll["question"], "options": len(options)})
    view = await admin_view(db, event, poll, now=now)
    view["notice"] = await _notice(db, event, poll) if notify and not audience else None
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
        options = await _with_people(db, raw.get("options"), options, poll.get("audience"), previous=poll.get("options"))
        if poll.get("location_key"):
            options = _site_options(event, poll["location_key"], options, previous=poll.get("options"))
        kept = {option["code"] for option in options}
        gone = [option["label"] for option in poll.get("options") or [] if option["code"] in voted and option["code"] not in kept]
        if gone:
            raise PollError(409, f"Für „{gone[0]}“ gibt es schon Stimmen – die Antwort bleibt; ändern lässt sich nur ihre Beschriftung.")
        if closed and kept != {option["code"] for option in poll.get("options") or []}:
            raise PollError(409, "Die Abstimmung ist beendet – Antworten lassen sich nur noch umbenennen.")
        if closed and _people(options) != _people(poll.get("options") or []):
            # Das Abzeichen hängt an der Person, die beim Ende hinter der Siegerantwort stand (#1670, Review).
            raise PollError(409, "Die Abstimmung ist beendet – wer hinter einer Antwort steht, bleibt.")
        updates["options"] = options
    if "max_choices" in raw or "options" in raw:
        updates["max_choices"] = _max_choices(raw.get("max_choices", poll.get("max_choices")), options)
        if poll.get("audience") and updates["max_choices"] != 1:
            raise PollError(400, "Bei einer Live-Abstimmung hat jede Person genau eine Stimme.")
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
        if poll.get("audience") and updates["results_visibility"] != "live":
            raise PollError(400, "Eine Live-Abstimmung zeigt das Ergebnis immer sofort.")
    # ``null`` heißt beim Ändern „bleibt“, nicht „zurück auf die Vorgabe“.
    if raw.get("reminder_hours") is not None and _reminder_hours(raw.get("reminder_hours")) != reminder_hours(poll):
        # Eine schon verschickte Erinnerung bleibt die eine - umstellen geht nur, solange sie noch aussteht.
        if poll.get("reminded_at"):
            raise PollError(409, "Die Erinnerung ist schon hinausgegangen – je Person gibt es nur eine.")
        updates["reminder_hours"] = _reminder_hours(raw.get("reminder_hours"))
        if poll.get("audience") and updates["reminder_hours"]:
            raise PollError(400, "Eine Live-Abstimmung läuft am Abend vor Ort – eine Erinnerung gibt es dafür nicht.")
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


async def open_poll(db, event: dict, poll_id: str, me: dict) -> dict:
    """Live-Abstimmung öffnen (#1670): ab jetzt nimmt sie Stimmen an. Nur einmal; eine beendete öffnet nicht wieder."""
    poll = await _poll(db, event, poll_id)
    if not poll.get("audience"):
        raise PollError(400, "Öffnen gibt es nur bei einer Live-Abstimmung – andere sind ab dem Anlegen offen.")
    if _event_over(event):
        raise PollError(409, "Das Event ist vorbei – die Abstimmung öffnet nicht mehr.")
    now = now_utc()
    if has_ended(poll, now):
        raise PollError(409, "Die Abstimmung ist beendet – sie öffnet nicht wieder.")
    if not poll.get("opened_at"):
        opened = await db.event_polls.update_one({"id": poll["id"], "opened_at": None, "closed_at": None},
                                                 {"$set": {"opened_at": now.isoformat(), "updated_at": now.isoformat()}})
        poll = await db.event_polls.find_one({"id": poll["id"]}, {"_id": 0}) or poll
        if opened.modified_count:
            await _audit(db, "event.poll.open", me, event, {"poll_id": poll["id"]})
            notice = await _notice(db, event, poll) if poll.get("notify_on_open") else None
            return {**await admin_view(db, event, poll, now=now), "notice": notice}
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
    await _deliver_site_notices(db, event["id"], poll)
    return await admin_view(db, event, poll, now=now)


async def delete_poll(db, event: dict, poll_id: str, me: dict) -> dict:
    poll = await _poll(db, event, poll_id)
    removed = (await db.event_poll_votes.delete_many({"poll_id": poll["id"]})).deleted_count
    await db.event_polls.delete_one({"id": poll["id"]})
    await _audit(db, "event.poll.delete", me, event, {"poll_id": poll["id"], "question": poll.get("question"), "votes": removed})
    return {"ok": True, "votes": removed}


# ---------------------------------------------------------------- Abstimmen

def _choices(raw, poll: dict) -> list[str]:
    codes = [option["code"] for option in ballot_views.options_view(open_options(poll))]
    chosen = [str(code) for code in raw] if isinstance(raw, list) else []
    if not chosen:
        raise PollError(400, "Bitte eine Antwort wählen.")
    if len(set(chosen)) != len(chosen):
        raise PollError(400, "Jede Antwort zählt nur einmal.")
    # Ein abgesagter Plan (#2636) ist keine Antwort mehr - mit eigenem Satz, damit die Person weiß, warum.
    if any(option.get("code") in chosen and option.get("cancelled") for option in poll.get("options") or [] if isinstance(option, dict)):
        raise PollError(409, PLAN_CANCELLED)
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
    _choices(raw_choices, poll)   # Unsinnige Eingaben schon vor der Sperre ablehnen; gültig ist die Prüfung darunter.
    try:
        # Prüfen und Schreiben unter der Sperre der Abstimmung: Beenden und Einfrieren warten, bis die Stimme steht - und
        # eine Stimme, die nach dem Ende kommt, sieht hier das Ende (Review #2612-11).
        async with _lock(db, poll["id"]):
            poll = await db.event_polls.find_one({"id": poll["id"]}, {"_id": 0}) or poll
            now = now_utc()
            if is_closed(poll, now, event):
                raise PollError(409, "Die Frist ist vorbei – die Abstimmung ist zu."
                                if poll.get("closes_at") and not poll.get("closed_at") else "Die Abstimmung ist beendet.")
            if is_waiting(poll, now):
                raise PollError(409, NOT_OPEN)
            # Das Stimmrecht unter der Sperre noch einmal: eine Begleitung, die gerade entfernt wurde, stimmt nicht mehr ab.
            who = await viewer(db, event, user, link)
            right, reason = right_for(poll, who)
            if not right:
                raise PollError(403, REASON_TEXTS.get(reason or "", REASON_TEXTS["not_registered"]))
            # Die Antworten unter der Sperre noch einmal (#2636): ein Plan, der gerade abgesagt wurde, zählt nicht mehr.
            choices = _choices(raw_choices, poll)
            await _write_vote(db, event, poll, right, who, choices, now)
    except MutationLockBusy as exc:
        raise PollError(409, "Gerade ist viel los bei dieser Abstimmung – bitte gleich noch einmal abstimmen.") from exc
    active = await active_voters(db, event["id"])
    return await poll_view(db, poll, user, now=now, who=who, active=active, event=event)


async def forget_event(db, event_id: str) -> None:
    """Mit dem Event gehen seine Abstimmungen samt Stimmen."""
    await db.event_poll_votes.delete_many({"event_id": event_id})
    await db.event_polls.delete_many({"event_id": event_id})


# ---------------------------------------------------------------- Konto

async def export_people(db, user_id: str) -> list[dict]:
    """Auskunft (#1670): bei welcher Live-Abstimmung die Person hinter einer Antwort steht und ob sie gewonnen hat."""
    out = []
    query = {"$or": [{"options.user_id": user_id}, {"final_result.winner_user_id": user_id}]}
    rows = await db.event_polls.find(query, {"_id": 0, "id": 1, "event_id": 1, "question": 1, "audience": 1,
                                             "options": 1, "final_result": 1}).to_list(1000)
    for poll in rows:
        labels = [option.get("label") for option in poll.get("options") or []
                  if isinstance(option, dict) and option.get("user_id") == user_id]
        out.append({"event_id": poll.get("event_id"), "poll_id": poll.get("id"), "question": poll.get("question"),
                    "audience": poll.get("audience"), "options": labels,
                    "won": (poll.get("final_result") or {}).get("winner_user_id") == user_id})
    return out


async def scrub_person(db, user_id: str) -> None:
    """Kontolöschung (#1670): Die Kennung fällt aus den Antworten und aus dem eingefrorenen Sieg - die Antwort und das
    Ergebnis in Zahlen bleiben."""
    query = {"$or": [{"options.user_id": user_id}, {"final_result.winner_user_id": user_id}]}
    for poll in await db.event_polls.find(query, {"_id": 0, "id": 1, "options": 1, "final_result": 1}).to_list(1000):
        options = [{key: value for key, value in option.items() if key != "user_id"}
                   if isinstance(option, dict) and option.get("user_id") == user_id else option
                   for option in poll.get("options") or []]
        updates: dict = {"options": options}
        if (poll.get("final_result") or {}).get("winner_user_id") == user_id:
            updates["final_result.winner_user_id"] = None
        await db.event_polls.update_one({"id": poll["id"]}, {"$set": updates})
