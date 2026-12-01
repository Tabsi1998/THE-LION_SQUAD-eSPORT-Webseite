"""Pausen-Vorschlag im Dienstplan (#2635, Stufe 2): versetzte Pausen halten die Mindestbesetzung, Vorschläge erfüllen die Vorgaben,
ohne passende Zeit kommt der Vorschlag mit Warnung - reine Rechnung, feste Wintertage (Wien UTC+1). Namen sind erfunden."""
from services import duty_breaks, duty_checks

DATE = "2026-12-12"
DAY = {"date": DATE, "start": "09:00", "end": "22:00", "start_at": "2026-12-12T08:00:00+00:00", "end_at": "2026-12-12T21:00:00+00:00",
       "door_at": None, "title": "", "kind": "event"}
RULES = dict(duty_checks.DEFAULT_RULES)
NAMES = {"anna": "Anna", "ben": "Ben", "carla": "Carla", "dora": "Dora", "emil": "Emil"}


def at(clock: str) -> str:
    hours, minutes = (int(part) for part in clock.split(":"))
    return f"{DATE}T{hours - 1:02d}:{minutes:02d}:00+00:00"


def block(shift_id: str, user: str, start: str, end: str, area: str = "einlass", kind: str = "duty") -> dict:
    return {"id": shift_id, "user_id": user, "area_id": area, "kind": kind, "event_day": DATE, "start_at": at(start), "end_at": at(end)}


def area(minimum: int, want: int = 0) -> dict:
    return {"id": "einlass", "name": "Einlass", "staffing": [{"id": "w", "event_day": DATE, "start_at": at("10:00"), "end_at": at("18:00"),
                                                               "min": minimum, "want": max(want, minimum)}]}


def suggest(shifts, areas, rules=RULES):
    return duty_breaks.suggest(days=[DAY], rules=rules, areas=areas, shifts=shifts, names=NAMES)


def as_breaks(rows):
    return [{"id": row["id"], "user_id": row["user_id"], "area_id": row["area_id"], "kind": "break", "event_day": row["event_day"],
             "start_at": row["start_at"], "end_at": row["end_at"]} for row in rows]


def test_drei_lange_dienste_bekommen_versetzte_pausen_und_der_bereich_bleibt_besetzt():
    shifts = [block("a", "anna", "10:00", "18:00"), block("b", "ben", "10:00", "18:00"), block("c", "carla", "10:00", "18:00")]
    rows = suggest(shifts, [area(2)])
    assert [(row["name"], row["start"], row["end"], row["why"], row["staffing_ok"]) for row in rows] == [
        ("Ben", "13:15", "13:45", "no_break", True),
        ("Anna", "13:45", "14:15", "no_break", True),
        ("Carla", "14:15", "14:45", "no_break", True),
    ]
    assert rows[1]["id"] == duty_breaks.suggestion_id("anna", duty_checks._span(rows[1])[0])
    assert rows[1]["text"] == "Anna: Pause Sa 12. Dezember · 13:45–14:15 (Einlass) – sonst 8 Std. am Stück ohne Pause."
    # Mit den Vorschlägen hält der Plan die Vorgaben und die Mindestbesetzung.
    plan = shifts + as_breaks(rows)
    hints = duty_checks.evaluate(days=[DAY], rules=RULES, areas=[area(2)], shifts=plan, names=NAMES)
    assert [hint["code"] for hint in hints] == []
    assert suggest(plan, [area(2)]) == [], "nichts mehr vorzuschlagen"


def test_ohne_passende_zeit_kommt_der_vorschlag_mit_warnung():
    shifts = [block("a", "anna", "10:00", "18:00"), block("b", "ben", "10:00", "18:00")]
    rows = suggest(shifts, [area(2)])
    assert [row["staffing_ok"] for row in rows] == [False, False]
    assert all(row["text"].endswith("Achtung: Einlass ist dann unter der Mindestbesetzung.") for row in rows)
    assert rows[0]["short_area_ids"] == ["einlass"]
    # Trotzdem nicht beide gleichzeitig - die Lücke bleibt so klein wie möglich.
    first, second = (duty_checks._span(row) for row in rows)
    assert not duty_checks.overlaps(first, second)


def test_zu_wenig_pause_ergaenzt_die_fehlende_zeit_im_laengsten_stueck():
    shifts = [block("d1", "dora", "09:00", "12:00"), block("d2", "dora", "12:15", "16:00")]
    rows = suggest(shifts, [area(0)])
    assert [(row["start"], row["end"], row["minutes"], row["why"]) for row in rows] == [("14:00", "14:15", 15, "break_short")]
    assert "6 Std. 45 Min. Dienst am Tag, bisher 15 Min. Pause" in rows[0]["text"]


def test_wer_die_vorgaben_einhaelt_bekommt_nichts():
    shifts = [block("e", "emil", "10:00", "15:00"), block("a", "anna", "10:00", "18:00"), block("p", "anna", "13:00", "13:30", kind="break")]
    assert suggest(shifts, [area(1)]) == []


def test_sehr_langer_dienst_bekommt_mehrere_pausen_und_jedes_stueck_passt():
    shifts = [block("a", "anna", "06:00", "22:00")]
    rows = suggest(shifts, [])
    assert 2 <= len(rows) <= duty_breaks.MAX_PER_DAY
    work = duty_checks._subtract([duty_checks._span(shifts[0])], [duty_checks._span(row) for row in rows])
    assert max(duty_checks._length([piece]) for piece in work) <= RULES["max_block_minutes"]


def test_raster_und_pausenlaenge_aus_den_vorgaben():
    rules = {**RULES, "grid_minutes": 30, "break_minutes": 45}
    rows = suggest([block("a", "anna", "10:07", "18:07")], [], rules)
    assert len(rows) == 1 and rows[0]["minutes"] == 60, "45 Minuten auf das 30-Minuten-Raster aufgerundet"
    assert rows[0]["start"].endswith((":00", ":30"))
