"""Rundgang für neue Konten (#2690): eine kurze, überspringbare Führung über die Website - Profil, Events, Turniere,
Erfolge, App und Benachrichtigungen. Gezeigt wird er im Web (``frontend/src/components/onboarding``); die App bekommt
ihn in einem eigenen Paket.

Am Konto steht, was der Server sich merkt - nicht nur im Browser, damit der Rundgang auf einem anderen Gerät nicht
wiederkommt:

- ``onboarding_auto``: Das Konto ist angelegt worden, seit es den Rundgang gibt (Registrierung im Web, mit Google, in
  der App oder Einladung durch die Verwaltung). Nur diese Konten sehen ihn nach der ersten Anmeldung von selbst. Ältere
  Konten haben das Feld nicht - ihnen wird er nicht aufgedrängt, sie sehen in Mein Bereich nur den Hinweis „Kurzer
  Rundgang?“, den man schließen kann.
- ``onboarding_seen_at``: wann der Rundgang zum ersten Mal erschienen ist. Danach kommt er nie mehr von selbst.
- ``onboarding_completed_at``: wann er zum ersten Mal bis zum Ende durchgegangen wurde. Nur dann setzt der Server das
  Signal ``tutorial_done`` (``SIGNAL_RULES[...]["server"]`` - ein Client kann es nicht melden), genau einmal, und der
  Erfolg „Rundgang“ wird erreichbar. Überspringen gibt keinen Erfolg; ein wiederholter Rundgang zählt nicht noch einmal.
- ``onboarding_hint_closed_at``: wann der Hinweis in Mein Bereich geschlossen wurde.

Alle vier gehen mit dem Konto (``services/account_erasure.py``) und stehen in der Datenauskunft unter ``user``.
"""
from __future__ import annotations

from datetime import datetime

from models import now_utc

TOUR_SIGNAL = "tutorial_done"
# Die Schritte des Rundgangs, wie die Website sie zeigt (components/onboarding/steps.js). Fertig ist er erst, wenn jeder
# davon gezeigt wurde. Mehr Einträge oder längere nimmt die Route nicht an (MAX_STEP_ENTRIES, MAX_STEP_LENGTH); unbekannte
# Schlüssel zählen nicht.
STEPS = ("profile", "events", "tournaments", "achievements", "app", "notifications")
MAX_STEP_ENTRIES = 12
MAX_STEP_LENGTH = 40
# Leicht gehärtet (Review N1): Abgeschlossen werden kann erst, wenn der Rundgang erschienen ist (``seen``) - und frühestens
# so viele Sekunden danach. Niemand liest sechs Schritte schneller; ein direkter Aufruf ohne Rundgang zählt so nicht.
MIN_TOUR_SECONDS = 3

AUTO_FIELD = "onboarding_auto"
SEEN_FIELD = "onboarding_seen_at"
COMPLETED_FIELD = "onboarding_completed_at"
HINT_CLOSED_FIELD = "onboarding_hint_closed_at"
FIELDS = (AUTO_FIELD, SEEN_FIELD, COMPLETED_FIELD, HINT_CLOSED_FIELD)


def new_account_fields() -> dict:
    """Für jedes neu angelegte Konto: Es sieht den Rundgang nach der ersten Anmeldung von selbst."""
    return {AUTO_FIELD: True}


def view(user: dict | None) -> dict:
    """Was die Website über den Rundgang einer Person wissen muss: ``auto`` - jetzt von selbst zeigen (neues Konto, nie
    gesehen); ``hint`` - in Mein Bereich auf ihn hinweisen (älteres Konto, nie gesehen, Hinweis nicht geschlossen)."""
    user = user or {}
    untouched = not user.get(SEEN_FIELD) and not user.get(COMPLETED_FIELD)
    auto = bool(user.get(AUTO_FIELD))
    return {
        "auto": auto and untouched,
        "hint": not auto and untouched and not user.get(HINT_CLOSED_FIELD),
        "seen_at": user.get(SEEN_FIELD),
        "completed_at": user.get(COMPLETED_FIELD),
        "hint_closed_at": user.get(HINT_CLOSED_FIELD),
        "steps": list(STEPS),
    }


async def load(db, user_id: str) -> dict:
    return await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1, **{field: 1 for field in FIELDS}}) or {}


async def _stamp_once(db, user_id: str, field: str) -> bool:
    """Setzt das Feld nur, wenn es noch leer ist - der erste Zeitpunkt bleibt. True, wenn es jetzt gesetzt wurde."""
    result = await db.users.update_one({"id": user_id, field: None}, {"$set": {field: now_utc().isoformat()}})
    return result.modified_count == 1


async def mark_seen(db, user_id: str) -> dict:
    """Der Rundgang ist erschienen: Von selbst kommt er danach nicht mehr - auf keinem Gerät."""
    await _stamp_once(db, user_id, SEEN_FIELD)
    return view(await load(db, user_id))


async def close_hint(db, user_id: str) -> dict:
    """Der Hinweis „Kurzer Rundgang?“ in Mein Bereich ist weggeklickt. Wiederholen geht weiter über die Grunddaten."""
    await _stamp_once(db, user_id, HINT_CLOSED_FIELD)
    return view(await load(db, user_id))


def all_steps_seen(steps) -> bool:
    """Alle Schritte gezeigt? Nur bekannte Schlüssel zählen - Zusätzliches ändert nichts."""
    return set(STEPS) <= {str(step) for step in steps or ()}


def _stamp(value) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value)) if value else None
    except ValueError:
        return None


def ready_to_finish(user: dict | None, now: datetime | None = None) -> bool:
    """Darf der Rundgang jetzt als abgeschlossen gelten? Nur, wenn er erschienen ist und seitdem ``MIN_TOUR_SECONDS``
    vergangen sind."""
    seen = _stamp((user or {}).get(SEEN_FIELD))
    if seen is None or seen.tzinfo is None:
        return False
    return ((now or now_utc()) - seen).total_seconds() >= MIN_TOUR_SECONDS


async def finish_tour(db, user_id: str) -> bool:
    """Bis zum Ende durchgegangen. Beim ersten Mal (und nur dann) zählt der Server das Signal für den Erfolg „Rundgang“;
    ``onboarding_completed_at`` wird dafür atomar beansprucht, so zählt auch ein doppelter Aufruf nur einmal. Scheitert das
    Zählen, wird der Abschluss zurückgenommen - der nächste Versuch zählt dann. True, wenn es der erste Abschluss war."""
    from services import achievement_counters as counters

    first = await _stamp_once(db, user_id, COMPLETED_FIELD)
    await _stamp_once(db, user_id, SEEN_FIELD)
    if not first:
        return False
    try:
        await counters.record_signal(user_id, TOUR_SIGNAL, 1, trusted=True)
    except Exception:
        await db.users.update_one({"id": user_id}, {"$unset": {COMPLETED_FIELD: ""}})
        raise
    return True
