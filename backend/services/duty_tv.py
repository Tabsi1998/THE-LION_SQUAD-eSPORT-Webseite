"""TV „Wer ist gerade wo“ (#2635, Stufe 4, Teil 5).

Ein Bildschirm in der Halle zeigt je Bereich, wer gerade Dienst hat, wer in der Pause ist und wer als Nächstes kommt. Wie im
Bauplan festgelegt, geht das nur mit **Schalter und Anzeige-Schlüssel**: Die Leitung schaltet die Ansicht am Dienstplan ein
(``tv_enabled``), und der Bildschirm braucht den Anzeige-Schlüssel des Events aus TV & Beamer (``routes/event_display_routes.py``).

Gezeigt wird nur der **veröffentlichte** Stand (wie „Mein Dienst“): Namen wie im Plan der Helfer, Bereich, Ort und Ansprechperson.
Nie Telefon, Aufgaben, Konten, Bilder, Geleistet-Stand oder Wünsche. Ein Block ohne Konto (gelöscht) fehlt.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from models import now_utc
from services import duty_time
from services.date_text import as_utc

# So weit voraus zeigt die Tafel, wer als Nächstes kommt. Alle in diesem Fenster kommen mit: Die Tafel zeigt die ersten Namen
# und zählt den Rest („+ 4 weitere“) - gekürzt ohne Hinweis würden Leute fehlen (TAB-353).
NEXT_HOURS = 3
TV_OFF = "Die TV-Ansicht des Dienstplans ist ausgeschaltet. Die Leitung schaltet sie am Dienstplan des Events ein."


def _published_blocks(rows: list[dict]) -> list[dict]:
    """Die Blöcke wie beim letzten Veröffentlichen - ohne Block ohne Konto."""
    return [
        {**row["published"], "id": row["id"]}
        for row in rows
        if row.get("published") and row["published"].get("user_id")
    ]


def _clock(value) -> str:
    return duty_time.wall_clocks(value, value)[0]


def build(
    event: dict,
    roster: dict,
    rows: list[dict],
    names: dict[str, str],
    location_names: dict[str, str],
    now: datetime,
) -> dict:
    """Die Antwort für die Tafel - je Bereich ``now`` (Dienst jetzt), ``breaks`` (Pause jetzt) und ``next`` (beginnt bald)."""
    blocks = _published_blocks(rows)
    horizon = now + timedelta(hours=NEXT_HOURS)
    cancelled = event.get("status") == "cancelled"

    def running(block: dict) -> bool:
        start, end = as_utc(block.get("start_at")), as_utc(block.get("end_at"))
        return bool(start and end and start <= now < end)

    def upcoming(block: dict) -> bool:
        start = as_utc(block.get("start_at"))
        return bool(start and now < start <= horizon)

    def person(block: dict, *, at: str) -> dict:
        return {
            "name": names.get(block.get("user_id")) or "Unbekannt",
            at: _clock(block.get(f"{at}_at")),
        }

    # Eine Pause liegt oft mitten im Dienst: Wer gerade Pause hat, steht dort und nicht bei „jetzt im Dienst“.
    resting = {
        b.get("user_id") for b in blocks if b.get("kind") == "break" and running(b)
    }
    areas = []
    for area in roster.get("published_areas") or []:
        here = [block for block in blocks if block.get("area_id") == area.get("id")]
        on_duty = sorted(
            (
                b
                for b in here
                if (b.get("kind") or "duty") == "duty"
                and running(b)
                and b.get("user_id") not in resting
            ),
            key=lambda b: (b.get("end_at") or "", names.get(b.get("user_id")) or ""),
        )
        on_break = sorted(
            (b for b in here if b.get("kind") == "break" and running(b)),
            key=lambda b: (b.get("end_at") or "", names.get(b.get("user_id")) or ""),
        )
        busy = {
            b.get("user_id")
            for b in here
            if (b.get("kind") or "duty") == "duty" and running(b)
        }
        coming = sorted(
            (
                b
                for b in here
                if (b.get("kind") or "duty") == "duty"
                and upcoming(b)
                and b.get("user_id") not in busy
            ),
            key=lambda b: (b.get("start_at") or "", names.get(b.get("user_id")) or ""),
        )
        areas.append(
            {
                "id": area.get("id"),
                "name": area.get("name") or "Bereich",
                "color": area.get("color"),
                "place": area.get("place") or "",
                "location": location_names.get(area.get("location_key")) or None,
                # Abgesagt: keine Namen, auch nicht die Ansprechperson.
                "contact_name": (
                    names.get(area.get("contact_user_id"))
                    if area.get("contact_user_id") and not cancelled
                    else None
                ),
                "now": [] if cancelled else [person(b, at="end") for b in on_duty],
                "breaks": [] if cancelled else [person(b, at="end") for b in on_break],
                "next": [] if cancelled else [person(b, at="start") for b in coming],
            }
        )
    later = sorted(
        b.get("start_at")
        for b in blocks
        if as_utc(b.get("start_at")) and as_utc(b.get("start_at")) > now
    )
    # Wann sich die Tafel wieder ändert: der nächste Beginn oder das nächste Ende eines Blocks - der TV lädt dann sofort nach.
    stamps = [
        as_utc(value) for b in blocks for value in (b.get("start_at"), b.get("end_at"))
    ]
    moments = sorted(moment for moment in stamps if moment and moment > now)
    return {
        "event": {
            "id": event["id"],
            "name": event.get("name") or "Event",
            "slug": event.get("slug"),
        },
        "cancelled": cancelled,
        "now": now.isoformat(),
        "areas": areas,
        "next_change_at": None if cancelled or not moments else moments[0].isoformat(),
        # Der nächste Dienst überhaupt, wenn gerade niemand eingeteilt ist („Dienst beginnt um …“).
        "next_start_at": None if cancelled else (later[0] if later else None),
    }


async def tv_view(db, event: dict, now: datetime | None = None) -> dict | None:
    """Die Tafel eines Events - ``None``, wenn die Ansicht aus ist oder es keinen veröffentlichten Plan gibt."""
    from services import duty_roster

    roster = await db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0})
    if (
        not roster
        or not roster.get("tv_enabled")
        or roster.get("published_version") is None
    ):
        return None
    rows = await db.duty_shifts.find(
        {"roster_id": roster["id"], "published": {"$ne": None}},
        {"_id": 0, "id": 1, "published": 1},
    ).to_list(duty_roster.SHIFT_MAX + 50)
    areas = roster.get("published_areas") or []
    people = await duty_roster._people(
        db,
        {(row.get("published") or {}).get("user_id") for row in rows}
        | {area.get("contact_user_id") for area in areas},
    )
    names = {uid: entry["name"] for uid, entry in people.items()}
    days = duty_roster.plan_days(event, roster)
    location_names = {
        place["key"]: place["name"]
        for place in duty_roster._event_head(event, days)["locations"]
    }
    return build(event, roster, rows, names, location_names, now or now_utc())
