"""TV der Live-Abstimmung am Event-Abend (#1670): Balken live, am Ende der Gewinner.

Der TV läuft mit dem Anzeige-Schlüssel des Events (``routes/event_display_routes.py``). Er zeigt genau eine Abstimmung:
die zuletzt geöffnete, die noch läuft - sonst die zuletzt beendete mit ihrem Gewinner. Eine noch nicht geöffnete steht nur
als Zahl da („gleich geht es los“). Gezählt wird wie überall (``event_polls``): nur Stimmen, die zählen; nach dem Ende das
eingefrorene Ergebnis. Wer wie gestimmt hat, steht nie darin - nur Zahlen je Antwort.
"""
from __future__ import annotations

from datetime import datetime

from models import now_utc
from services import event_polls
from services.event_poll_freeze import _dt, active_voters


def _when(poll: dict, field: str) -> str:
    moment = _dt(poll.get(field))
    return moment.isoformat() if moment else ""


def pick(polls: list[dict], now: datetime, event: dict | None = None) -> dict | None:
    """Die eine Abstimmung für den TV: die zuletzt geöffnete offene, sonst die zuletzt beendete (nur geöffnete zählen)."""
    shown = [poll for poll in polls if poll.get("audience") and poll.get("opened_at")]
    running = [poll for poll in shown if not event_polls.is_closed(poll, now, event)]
    if running:
        return max(running, key=lambda poll: _when(poll, "opened_at"))
    ended = [poll for poll in shown if event_polls.is_closed(poll, now, event)]
    if ended:
        return max(ended, key=lambda poll: _when(poll, "closed_at") or _when(poll, "closes_at") or _when(poll, "opened_at"))
    return None


async def tv_view(db, event: dict, now: datetime | None = None) -> dict:
    now = now or now_utc()
    polls = [poll for poll in await event_polls._polls(db, event["id"]) if poll.get("audience")]
    head = {"id": event["id"], "name": event.get("name") or "", "slug": event.get("slug") or ""}
    waiting = sum(1 for poll in polls if event_polls.is_waiting(poll, now))
    chosen = pick(polls, now, event)
    if not chosen:
        return {"event": head, "poll": None, "waiting": waiting, "cancelled": event.get("status") == "cancelled"}
    chosen = await event_polls._frozen(db, event, chosen, now)
    closed = event_polls.is_closed(chosen, now, event)
    result = event_polls._result(chosen) if chosen.get("final_result") else event_polls._result(
        chosen, await event_polls._counted(db, chosen, await active_voters(db, event["id"])))
    view = {
        "id": chosen["id"], "question": chosen.get("question") or "", "audience": chosen.get("audience"),
        "audience_label": event_polls.AUDIENCE.get(chosen.get("audience") or "", ""),
        "status": "closed" if closed else "open", "opened_at": chosen.get("opened_at"),
        "closed_at": chosen.get("closed_at"), "result": result,
    }
    return {"event": head, "poll": view, "waiting": waiting, "cancelled": event.get("status") == "cancelled"}
