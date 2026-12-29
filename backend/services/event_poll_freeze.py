"""Zählen und Einfrieren der Abstimmungen am Event (#2612, #2627) - der Kern, auf den auch Anmeldung, Absage und
Begleitpersonen zugreifen.

Eigenes Modul, damit die unteren Module (``event_registration``, ``event_changes``, Kontolöschung) vor einer Änderung an
Anmeldungen einfrieren können, ohne ``event_polls`` zu importieren - das zeigt selbst auf sie (Nachricht „Neue
Abstimmung“, Ort-Pläne) und schlösse sonst einen Import-Kreis (Wächter ``test_import_cycles_unit``). Hier steht nur, was
das Zählen braucht: wer abstimmt (``Voters``), welche Stimmen zählen, die Sperre je Abstimmung und das Einfrieren.
``event_polls`` reicht alles weiter.

**Einfrieren (#2627)**

Das Ergebnis einer beendeten Abstimmung steht in ``final_result`` - nur Zahlen, genau einmal geschrieben (bedingt auf
``final_result: None``, unter der Sperre der Abstimmung). Eingefroren wird

- beim Beenden (``close_poll``) und beim ersten Lesen nach dem Ende (``event_polls._frozen``),
- vor jeder Änderung, die ändert, wessen Stimme zählt (``freeze_ended``): neuer Status einer Anmeldung, Abmelden,
  Neuanmelden nach Storno, Begleitpersonen entfernen oder lösen, Absage des Events, Kontolöschung,
- und vom Zeitjob ``event_poll_freeze`` kurz nach der Frist (``freeze_sweep``).
"""
from __future__ import annotations

import logging
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import datetime, timedelta, timezone

from models import now_utc
from services import ballot_views
from services.log_safe import log_safe
from services.mutation_lock import MutationLockBusy, mutation_lock
from services.date_text import as_utc

logger = logging.getLogger("tls.events.polls")

POLL_LIMIT = 10
VOTERS = ("registered", "with_companions")
VOTERS_WITH_COMPANIONS = "with_companions"
ELIGIBLE_STATUSES = ("registered", "checked_in")
VOTER_USER = "user"
VOTER_COMPANION = "companion"
# So lange wartet eine Stimme bzw. das Beenden auf die Sperre der Abstimmung.
POLL_LOCK_WAIT = 3.0


# ---------------------------------------------------------------- Zeit

def _dt(value) -> datetime | None:
    """Ein gespeicherter Zeitpunkt in UTC - ohne Zone gilt die Wiener Uhr (#1568, ``date_text.as_utc``)."""
    return as_utc(value)


def has_ended(poll: dict, now: datetime) -> bool:
    """Das eigene Ende der Abstimmung: „Jetzt beenden“ oder die Frist (genau zur Frist ist sie schon zu). Nur dann wird
    das Ergebnis eingefroren - der Status des Events allein nie (Nachprüfung N2: eine Absage lässt sich zurücknehmen)."""
    if poll.get("closed_at") or poll.get("final_result"):
        return True
    closes = _dt(poll.get("closes_at"))
    return bool(closes and now >= closes)


def end_of(poll: dict, now: datetime) -> datetime:
    """Wann die Abstimmung zu war: beendet, Frist - der frühere Zeitpunkt."""
    ends = [moment for moment in (_dt(poll.get("closed_at")), _dt(poll.get("closes_at"))) if moment]
    return min(ends) if ends else now


# ---------------------------------------------------------------- Wer abstimmt

def voter_key(kind: str, ref: str) -> str:
    return f"{kind}:{ref}"


def _row_key(row: dict) -> str:
    return row.get("voter_key") or voter_key(VOTER_USER, row.get("user_id") or "")


async def _active_user_ids(db, event_id: str) -> set[str]:
    return {uid for uid in await db.event_registrations.distinct(
        "user_id", {"event_id": event_id, "status": {"$in": list(ELIGIBLE_STATUSES)}}) if uid}


class Voters:
    """Wer bei einem Event gerade abstimmen darf: die Konten der Angemeldeten und ihre Begleitpersonen (#2615).
    ``skipped`` (#2636): je Wähler die Standorte, die seine Anmeldung abgewählt hat - über die Pläne eines Standorts
    stimmt nur ab, wer dort dabei ist; eine Begleitung folgt der Auswahl ihrer Anmeldung."""

    def __init__(self, users: set[str], companions: dict[str, str] | None = None, skipped: dict[str, set[str]] | None = None):
        self.users = users
        self.companions = companions or {}
        self.skipped = skipped or {}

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
        place = poll.get("location_key")
        if place:
            out = {key for key in out if place not in self.skipped.get(key, ())}
        return out


async def _skipped(db, event_id: str) -> dict[str, set[str]]:
    """Wer welche Standorte abgewählt hat (#2636) - als Wähler-Schlüssel, Begleitungen mit der Auswahl ihrer Anmeldung."""
    out: dict[str, set[str]] = {}
    async for row in db.event_registrations.find(
            {"event_id": event_id, "status": {"$in": list(ELIGIBLE_STATUSES)}, "skipped_locations.0": {"$exists": True}},
            {"_id": 0, "user_id": 1, "skipped_locations": 1, "companions": 1}):
        skipped = {str(key) for key in row.get("skipped_locations") or [] if key}
        if row.get("user_id"):
            out[voter_key(VOTER_USER, row["user_id"])] = skipped
        for item in row.get("companions") or []:
            if isinstance(item, dict) and item.get("id"):
                out[voter_key(VOTER_COMPANION, item["id"])] = skipped
    return out


async def active_voters(db, event_id: str) -> Voters:
    from services.event_companions import eligible_companions

    return Voters(await _active_user_ids(db, event_id), await eligible_companions(db, event_id, ELIGIBLE_STATUSES),
                  await _skipped(db, event_id))


# ---------------------------------------------------------------- Zählen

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


def open_options(poll: dict) -> list[dict]:
    """Die Antworten, die zur Wahl stehen - ohne die eines abgesagten Plans (#2636)."""
    return [option for option in poll.get("options") or [] if isinstance(option, dict) and not option.get("cancelled")]


def _tally(poll: dict, counted: list[dict]) -> dict:
    # Gewertet wird nur unter den Antworten, die zur Wahl stehen (#2636): ein abgesagter Plan gewinnt nie.
    return ballot_views.tally([row.get("choices") or [] for row in counted], ballot_views.options_view(open_options(poll)))


# ---------------------------------------------------------------- Einfrieren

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
    if fresh.get("audience"):
        # Live-Abstimmung (#1670): Die Person hinter der Siegerantwort steht mit dem Ergebnis fest - eine spätere Änderung
        # an den Antworten verschiebt den Sieg nicht mehr auf jemand anderen.
        final["winner_user_id"] = _option_person(fresh, final)
    written = await db.event_polls.update_one({"id": fresh["id"], "final_result": None}, {"$set": {"final_result": final}})
    after = await db.event_polls.find_one({"id": fresh["id"]}, {"_id": 0}) or fresh
    if written.modified_count and after.get("location_key"):
        await _decide_site(db, event["id"], after)
    if written.modified_count and after.get("audience"):
        await _reward_winner(after)
    return after


def _option_person(poll: dict, final: dict) -> str | None:
    """Das Konto hinter der siegreichen Antwort - nur bei einer klaren Mehrheit, nie bei Gleichstand oder ohne Stimmen."""
    if final.get("outcome") != "winner":
        return None
    for option in poll.get("options") or []:
        if isinstance(option, dict) and option.get("code") == final.get("winner") and not option.get("cancelled"):
            return option.get("user_id") or None
    return None


def audience_winner(poll: dict) -> str | None:
    """Live-Abstimmung (#1670): wer gewonnen hat - so, wie es beim Einfrieren festgeschrieben wurde."""
    final = poll.get("final_result") or {}
    if not poll.get("audience") or final.get("outcome") != "winner":
        return None
    return final.get("winner_user_id") or None


async def _reward_winner(poll: dict) -> None:
    """Das Abzeichen „Vom Publikum gewählt“: die Auswertung der siegreichen Person anstoßen (Zähler ``audience_votes_won``).
    Ein Fehler hier hält das Einfrieren nicht auf - der nächtliche Abgleich holt es nach."""
    winner = audience_winner(poll)
    if not winner:
        return
    try:
        from services.achievement_queue import request_evaluation

        await request_evaluation([winner], "event_audience_vote", sources={"event"})
    except Exception:
        logger.warning("Abstimmung %s: Abzeichen nicht angestoßen", log_safe(poll.get("id")), exc_info=True)


async def _decide_site(db, event_id: str, poll: dict) -> None:
    """Abstimmung über die Pläne eines Standorts (#2636): ohne Eingriff der Leitung entscheidet sie. Ein Fehler hier hält
    das Einfrieren nicht auf - die Leitung kann den Plan dann selbst festlegen."""
    from services.event_sites import decide_from_poll

    try:
        await decide_from_poll(db, event_id, poll)
    except Exception:
        logger.warning("Event %s: Ergebnis der Abstimmung %s nicht als Plan übernommen", log_safe(event_id),
                       log_safe(poll.get("id")), exc_info=True)


# Was ``freeze_ended`` tut, wenn die Sperre einer Abstimmung belegt ist (#2627, Review):
ON_BUSY_RAISE = "raise"   # ``MutationLockBusy`` an den Aufrufer, bevor sich etwas ändert („bitte gleich noch einmal“)
ON_BUSY_SKIP = "skip"     # auslassen - nur für den Zeitjob, der ändert nichts und versucht es in einer Minute wieder
ON_BUSY_FORCE = "force"   # mehrmals länger warten, dann ohne Sperre einfrieren - für Wege, die nicht abbrechen dürfen
FORCE_ATTEMPTS = 3
FORCE_WAIT_SECONDS = 10.0


async def _freeze_fresh(db, event_id: str, poll: dict, now: datetime) -> bool:
    fresh = await db.event_polls.find_one({"id": poll["id"]}, {"_id": 0}) or poll
    if fresh.get("final_result"):
        return False
    after = await _freeze_locked(db, {"id": event_id}, fresh, now)
    return bool(after.get("final_result"))


async def _freeze_one(db, event_id: str, poll: dict, now: datetime, on_busy: str) -> bool:
    attempts = FORCE_ATTEMPTS if on_busy == ON_BUSY_FORCE else 1
    wait = FORCE_WAIT_SECONDS if on_busy == ON_BUSY_FORCE else POLL_LOCK_WAIT
    for _attempt in range(attempts):
        try:
            async with mutation_lock(db, f"event_poll:{poll['id']}", wait_seconds=wait):
                return await _freeze_fresh(db, event_id, poll, now)
        except MutationLockBusy:
            if on_busy == ON_BUSY_RAISE:
                raise
            if on_busy == ON_BUSY_SKIP:
                logger.info("Event %s: Abstimmung %s gerade gesperrt, der nächste Lauf friert sie ein", log_safe(event_id),
                            log_safe(poll["id"]))
                return False
    # Ohne Sperre geht das, weil die Abstimmung schon zu ist: Eine Stimme nimmt ``cast`` danach nicht mehr an, gezählt wird
    # nur, was bis zum Ende ankam (``before=end``), und geschrieben nur, solange ``final_result`` fehlt.
    logger.warning("Event %s: Abstimmung %s blieb gesperrt, wird ohne Sperre eingefroren", log_safe(event_id), log_safe(poll["id"]))
    return await _freeze_fresh(db, event_id, poll, now)


async def freeze_ended(db, event_id: str, *, on_busy: str = ON_BUSY_RAISE) -> int:
    """Vor einer Änderung an Anmeldungen oder Begleitpersonen (#2627): die abgelaufenen, noch nicht eingefrorenen
    Abstimmungen des Events jetzt einfrieren - mit dem Stand vor der Änderung. Sonst fielen beim ersten Lesen nach der
    Frist die Stimmen heraus, deren Anmeldung inzwischen nicht mehr zählt (nicht erschienen, Storno, Absage) oder deren
    Begleitung entfernt wurde. Je Abstimmung unter ihrer Sperre; doppelt aufgerufen friert es genau einmal ein.

    ``on_busy``: siehe ``ON_BUSY_*``. Vorgabe ist ``raise`` - die Wege unter der Platzsperre und die Absage antworten dann
    mit 409, bevor sich etwas ändert. Gibt zurück, wie viele jetzt eingefroren wurden."""
    now = now_utc()
    rows = await db.event_polls.find({"event_id": event_id, "final_result": None}, {"_id": 0}).to_list(POLL_LIMIT * 2)
    frozen = 0
    for poll in rows:
        if has_ended(poll, now) and await _freeze_one(db, event_id, poll, now, on_busy):
            frozen += 1
    return frozen


@asynccontextmanager
async def live_polls_held(db, event_id: str):
    """Das Event geht zu Ende (beendet oder archiviert, #1670): Live-Abstimmungen, die noch laufen oder warten, endet die
    Leitung damit mit - wie „Jetzt beenden“, unter derselben Sperre. So steht der Gewinner fest und bekommt sein
    Abzeichen, statt dass der TV „Beendet“ mit Live-Zahlen zeigt, die sich danach noch verschieben. Eine Absage endet
    sie nicht (Nachprüfung N2: sie lässt sich zurücknehmen).

    Zuerst werden die Sperren aller dieser Abstimmungen geholt; ist eine belegt, kommt ``MutationLockBusy``, bevor sich
    irgendetwas ändert. Beendet wird erst, wenn der Aufrufer das zurückgegebene ``end()`` aufruft - also nachdem das Event
    gespeichert ist. Schlägt das Speichern fehl, bleiben alle Abstimmungen, wie sie waren."""
    rows = await db.event_polls.find({"event_id": event_id, "audience": {"$ne": None}, "final_result": None},
                                     {"_id": 0}).to_list(POLL_LIMIT * 2)
    rows.sort(key=lambda poll: poll["id"])  # feste Reihenfolge: zwei Worker warten nicht übers Kreuz aufeinander
    async with AsyncExitStack() as held:
        for poll in rows:
            await held.enter_async_context(mutation_lock(db, f"event_poll:{poll['id']}", wait_seconds=POLL_LOCK_WAIT))

        async def end() -> int:
            ended = 0
            for poll in rows:
                now = now_utc()
                fresh = await db.event_polls.find_one({"id": poll["id"]}, {"_id": 0}) or poll
                if not has_ended(fresh, now):
                    written = await db.event_polls.update_one({"id": fresh["id"], "closed_at": None},
                                                              {"$set": {"closed_at": now.isoformat(), "updated_at": now.isoformat()}})
                    ended += written.modified_count
                    fresh = await db.event_polls.find_one({"id": fresh["id"]}, {"_id": 0}) or fresh
                await _freeze_locked(db, {"id": event_id}, fresh, now)
            return ended

        yield end


async def freeze_for_account(db, user_id: str) -> None:
    """Vor der Kontolöschung: Die eigenen Stimmen und die der eigenen Begleitungen gehen - abgelaufene Abstimmungen der
    Events, an denen das Konto hängt, frieren vorher ein. Die Löschung bricht nicht ab: Bleibt eine Sperre belegt, wird
    ohne sie eingefroren (``force``)."""
    events = set(await db.event_poll_votes.distinct("event_id", {"user_id": user_id}))
    events |= set(await db.event_registrations.distinct(
        "event_id", {"$or": [{"user_id": user_id}, {"companions.user_id": user_id}]}))
    for event_id in sorted(event for event in events if event):
        await freeze_ended(db, event_id, on_busy=ON_BUSY_FORCE)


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
        frozen += await freeze_ended(db, event_id, on_busy=ON_BUSY_SKIP)
    return {"frozen": frozen}
