"""Schichten im Dienstplan (#2718): Schichten prüfen, Zellen des Schicht-Rasters, über Mitternacht, an Aufbau-Tagen, über die
Zeitumstellung und „halber Tag frei“ - reine Rechnung.

Feste Daten, weil hier nichts von „jetzt“ abhängt: 28./29.03.2026 (fehlende Stunde in der Nacht auf den 29.), 24./25.10.2026
(doppelte Stunde in der Nacht auf den 25.)."""
from datetime import datetime, timedelta, timezone

import pytest

from services import duty_shift_defs as defs_mod
from services import duty_time


def _day(date: str, start: str = "08:00", end: str = "22:00") -> dict:
    """Ein Event-Tag mit Beginn und Ende in Wiener Uhr - ein Ende vor dem Beginn liegt am nächsten Tag."""
    first = datetime.fromisoformat(date).date()
    begin, finish = duty_time.clock(start), duty_time.clock(end)
    start_at = duty_time._local(first, begin)
    end_at = duty_time._local(first + timedelta(days=1) if finish <= begin else first, finish)
    return {"date": date, "start": start, "end": end, "start_at": start_at.isoformat(), "end_at": end_at.isoformat(), "door_at": None,
            "title": "", "kind": "event"}


def _defs(*rows) -> list[dict]:
    return [{"id": f"s{index}", "name": name, "start": start, "end": end, "days": None} for index, (name, start, end) in enumerate(rows)]


def _vienna(value) -> str:
    return value.astimezone(duty_time.VIENNA).strftime("%d.%m. %H:%M")


def test_schichten_pruefen_namen_eindeutig_und_tage_aus_dem_plan():
    days = [_day("2026-06-13"), _day("2026-06-14")]
    rows = defs_mod.clean_defs([{"name": " Früh ", "start": "08:00", "end": "13:00"},
                                {"name": "Spät", "start": "13:00", "end": "18:00", "days": ["2026-06-14"]}], days)
    # Gespeichert wird der Tag relativ zum Event (Review #2718): der zweite Event-Tag.
    assert [(row["name"], row["start"], row["end"], row["days"]) for row in rows] == [
        ("Früh", "08:00", "13:00", None), ("Spät", "13:00", "18:00", ["event:2"])]
    # Alle Tage gewählt heißt „an allen Tagen“ - so zieht die Schicht mit, wenn Aufbau-Tage dazukommen.
    assert defs_mod.clean_defs([{"name": "Früh", "start": "08:00", "end": "13:00", "days": ["2026-06-14", "2026-06-13"]}], days)[0]["days"] is None
    # Die Kennung bleibt bei vorhandenen Schichten, neue bekommen eine eigene.
    again = defs_mod.clean_defs([{"id": rows[0]["id"], "name": "Früh", "start": "07:00", "end": "13:00"}, {"id": "erfunden", "name": "X",
                                                                                                        "start": "01:00", "end": "02:00"}], days, rows)
    assert again[0]["id"] == rows[0]["id"] and again[1]["id"] not in {"erfunden", rows[0]["id"]}
    for raw, needle in (
        ([{"name": "Früh", "start": "08:00", "end": "13:00"}, {"name": "früh", "start": "13:00", "end": "18:00"}], "zweimal"),
        ([{"name": "", "start": "08:00", "end": "13:00"}], "Namen"),
        ([{"name": "Früh", "start": "8", "end": "13:00"}], "keine Uhrzeit"),
        ([{"name": "Früh", "start": "08:00", "end": "08:00"}], "gleich"),
        ([{"name": "Früh", "start": "08:00", "end": "13:00", "days": ["2026-07-01"]}], "Diesen Tag"),
        ([{"name": "Früh", "start": "08:00", "end": "13:00", "days": []}], "mindestens einen Tag"),
    ):
        with pytest.raises(defs_mod.DefError) as caught:
            defs_mod.clean_defs(raw, days)
        assert needle in str(caught.value), raw
    with pytest.raises(defs_mod.DefError):
        defs_mod.clean_defs([{"name": f"S{index}", "start": "08:00", "end": "09:00"} for index in range(defs_mod.DEFS_MAX + 1)], days)


def test_nachtschicht_ueber_mitternacht_und_die_nacht_eines_tages_ueber_mitternacht():
    day = _day("2026-06-13", "18:00", "23:00")
    shifts = _defs(("Spät", "14:00", "22:00"), ("Nacht", "22:00", "06:00"))
    start, end = defs_mod.cell_span([day], shifts, {"id": "a"}, "2026-06-13", "s1")
    assert (_vienna(start), _vienna(end)) == ("13.06. 22:00", "14.06. 06:00")
    assert duty_time.minutes(start, end) == 8 * 60
    # Ein Tag, der selbst über Mitternacht geht (Sa 20:00 – So 02:00): eine Schicht „00:00–04:00“ ist die Nacht des Samstags.
    late = _day("2026-06-13", "20:00", "02:00")
    late_shifts = _defs(("Nach Mitternacht", "00:00", "04:00"))
    start, end = defs_mod.cell_span([late], late_shifts, {"id": "a"}, "2026-06-13", "s0")
    assert (_vienna(start), _vienna(end)) == ("14.06. 00:00", "14.06. 04:00")


@pytest.mark.parametrize("date, hours", [("2026-03-28", 7), ("2026-10-24", 9)])
def test_nachtschicht_in_der_nacht_der_zeitumstellung(date, hours):
    """22:00–06:00 hat in der Nacht auf den 29.03. sieben Stunden, auf den 25.10. neun - die Dauer kommt aus UTC."""
    day = _day(date)
    start, end = defs_mod.cell_span([day], _defs(("Nacht", "22:00", "06:00")), {"id": "a"}, date, "s0")
    assert duty_time.minutes(start, end) == hours * 60
    assert start.tzinfo is not None and start.astimezone(timezone.utc).utcoffset().total_seconds() == 0


def test_eine_schicht_die_es_wegen_der_zeitumstellung_nicht_gibt_wird_abgelehnt():
    days = [_day("2026-03-29", "01:00", "12:00")]
    # 02:30 gibt es am 29.03. nicht (wird 03:30) - bis 03:00 bliebe nichts übrig.
    with pytest.raises(defs_mod.DefError) as caught:
        defs_mod.clean_defs([{"name": "Kurz", "start": "02:30", "end": "03:00"}], days)
    assert "„Kurz“ am" in str(caught.value) and "Zeitumstellung" in str(caught.value)
    # Im Oktober gibt es 02:30 zweimal - gemeint ist das erste.
    october = [_day("2026-10-25", "01:00", "12:00")]
    start, end = defs_mod.cell_span(october, _defs(("Kurz", "02:00", "02:30")), {"id": "a"}, "2026-10-25", "s0")
    assert duty_time.minutes(start, end) == 30


def test_aufbau_tag_ohne_event_zeiten_und_tage_der_schicht():
    event = {"id": "e1", "start_date": "2026-06-13T08:00:00+00:00", "end_date": "2026-06-13T20:00:00+00:00"}
    days = duty_time.plan_days(event, 1, 1)
    assert [day["kind"] for day in days] == ["setup", "event", "teardown"]
    shifts = defs_mod.clean_defs([{"name": "Aufbau", "start": "09:00", "end": "17:00", "days": ["2026-06-12"]},
                                  {"name": "Früh", "start": "08:00", "end": "13:00"}], days)
    start, end = defs_mod.cell_span(days, shifts, {"id": "a"}, "2026-06-12", shifts[0]["id"])
    assert (_vienna(start), _vienna(end)) == ("12.06. 09:00", "12.06. 17:00")
    assert defs_mod.cell_span(days, shifts, {"id": "a"}, "2026-06-13", shifts[0]["id"]) is None, "nur am gewählten Tag"
    assert defs_mod.cell_span(days, shifts, {"id": "a"}, "2026-06-14", shifts[1]["id"]) is not None, "„alle Tage“ heißt auch Abbau"
    assert [row["name"] for row in defs_mod.day_defs(days, shifts, "2026-06-12")] == ["Aufbau", "Früh"]


def test_tage_relativ_zum_event_folgen_einer_verschiebung():
    """Review #2718 (M2): Gespeichert wird „Event-Tag 2“ bzw. „Aufbau-Tag 1 vor dem Event“, nicht das Datum - verschiebt sich das
    Event, gilt die Schicht an den neuen Tagen. Fällt ein Tag weg, sagt ``lost_days`` welcher."""
    event = {"id": "e1", "start_date": "2026-06-12T08:00:00+00:00", "end_date": "2026-06-13T20:00:00+00:00"}
    days = duty_time.plan_days(event, 1, 1)
    assert [day["key"] for day in days] == ["setup:1", "event:1", "event:2", "teardown:1"]
    rows = defs_mod.clean_defs([{"name": "Aufbau", "start": "09:00", "end": "17:00", "days": ["2026-06-11"]},
                                {"name": "Früh", "start": "08:00", "end": "13:00", "days": ["event:2"]}], days)
    assert [row["days"] for row in rows] == [["setup:1"], ["event:2"]]
    moved = duty_time.plan_days({**event, "start_date": "2026-06-19T08:00:00+00:00", "end_date": "2026-06-20T20:00:00+00:00"}, 1, 1)
    assert [row["name"] for row in defs_mod.day_defs(moved, rows, "2026-06-18")] == ["Aufbau"]
    assert [row["name"] for row in defs_mod.day_defs(moved, rows, "2026-06-20")] == ["Früh"]
    assert defs_mod.cell_span(moved, rows, {"id": "a"}, "2026-06-13", rows[1]["id"]) is None, "das alte Datum gilt nicht mehr"
    # Ein Tag weniger und ohne Aufbau: „Event-Tag 2“ und „Aufbau-Tag 1“ gibt es nicht mehr.
    shorter = duty_time.plan_days({**event, "end_date": "2026-06-12T20:00:00+00:00"}, 0, 0)
    assert defs_mod.lost_days(rows, shorter) == {rows[0]["id"]: ["setup:1"], rows[1]["id"]: ["event:2"]}
    assert defs_mod.key_label("event:2") == "Event-Tag 2" and defs_mod.key_label("setup:1") == "Aufbau-Tag 1 vor dem Event"
    # Eine Schicht mit einem Tag, den es gerade nicht gibt, hält das Speichern nicht auf (Review #2718, N2): der Tag bleibt
    # (kommt er zurück, gilt sie wieder), der Hinweis „Schicht ohne Tag“ nennt ihn. Nur Unsinn wird abgelehnt.
    kept = defs_mod.clean_defs([{"name": "X", "start": "08:00", "end": "09:00", "days": ["event:9", "event:1"]}], days)
    assert kept[0]["days"] == ["event:1", "event:9"] and defs_mod.lost_days(kept, days) == {kept[0]["id"]: ["event:9"]}
    for wrong in (["quatsch"], ["event:x"], ["setup:4"], ["2031-01-01"]):
        with pytest.raises(defs_mod.DefError):
            defs_mod.clean_defs([{"name": "X", "start": "08:00", "end": "09:00", "days": wrong}], days)


def test_doppelte_stunde_im_oktober_sagt_welche_zeit_gemeint_ist():
    """Review #2718 (L3): In der Nacht auf den 25.10. gibt es 02:00–02:59 zweimal - die Meldung sagt dazu, welche."""
    from services import duty_roster

    def line(start, end):
        return duty_roster._shift_line({"start_at": start, "end_at": end, "kind": "break"}, {})

    assert line("2026-10-25T00:00:00+00:00", "2026-10-25T00:30:00+00:00") == "So 25. Oktober · 02:00–02:30 (Sommerzeit) · Pause"
    assert line("2026-10-25T01:00:00+00:00", "2026-10-25T01:30:00+00:00") == "So 25. Oktober · 02:00–02:30 (Winterzeit) · Pause"
    assert line("2026-10-25T00:30:00+00:00", "2026-10-25T01:15:00+00:00") == "So 25. Oktober · 02:30 (Sommerzeit)–02:15 (Winterzeit) · Pause"
    assert line("2026-10-24T20:00:00+00:00", "2026-10-25T04:00:00+00:00") == "Sa 24. Oktober · 22:00–05:00 · Pause", "sonst ohne Zusatz"


def test_eigene_zeiten_je_bereich_und_gilt_hier_nicht():
    days = [_day("2026-06-13")]
    shifts = _defs(("Früh", "08:00", "13:00"), ("Spät", "13:00", "18:00"))
    rows = defs_mod.clean_overrides([{"shift_id": "s1", "start": "13:00", "end": "20:00"}, {"shift_id": "s0", "off": True}], shifts, days)
    assert rows == [{"shift_id": "s0", "off": True}, {"shift_id": "s1", "start": "13:00", "end": "20:00"}]
    bar = {"id": "bar", "shift_overrides": rows}
    assert defs_mod.cell_span(days, shifts, bar, "2026-06-13", "s0") is None
    start, end = defs_mod.cell_span(days, shifts, bar, "2026-06-13", "s1")
    assert (_vienna(start), _vienna(end)) == ("13.06. 13:00", "13.06. 20:00")
    # Gleich wie die Schicht selbst: kein eigener Eintrag.
    assert defs_mod.clean_overrides([{"shift_id": "s0", "start": "08:00", "end": "13:00"}], shifts, days) == []
    with pytest.raises(defs_mod.DefError):
        defs_mod.clean_overrides([{"shift_id": "gibt-es-nicht", "off": True}], shifts, days)


def test_zellen_mit_besetzung_wie_im_uhrzeit_raster():
    days = [_day("2026-06-13")]
    shifts = _defs(("Früh", "08:00", "13:00"), ("Spät", "13:00", "18:00"))
    start, end = defs_mod.cell_span(days, shifts, {"id": "a"}, "2026-06-13", "s0")
    staffing = [{"event_day": "2026-06-13", "start_at": start.isoformat(), "end_at": end.isoformat(), "min": 2, "want": 3}]
    area = {"id": "a", "staffing": staffing}
    blocks = [{"id": f"b{index}", "user_id": f"u{index}", "area_id": "a", "kind": "duty", "event_day": "2026-06-13", "shift_id": "s0",
               "start_at": start.isoformat(), "end_at": end.isoformat()} for index in range(1)]
    cells = defs_mod.cells(days, shifts, [area], blocks)
    early = next(cell for cell in cells if cell["shift_id"] == "s0")
    late = next(cell for cell in cells if cell["shift_id"] == "s1")
    assert (early["count"], early["min"], early["want"], early["state"], early["user_ids"]) == (1, 2, 3, "short", ["u0"])
    assert (late["count"], late["state"], late["start"], late["end"]) == (0, "free", "13:00", "18:00")
    blocks += [{**blocks[0], "id": "b9", "user_id": "u9"}, {**blocks[0], "id": "b8", "user_id": "u8"}, {**blocks[0], "id": "b7", "user_id": "u7"}]
    early = next(cell for cell in defs_mod.cells(days, shifts, [area], blocks) if cell["shift_id"] == "s0")
    assert (early["count"], early["state"]) == (4, "over")


def test_zelle_nimmt_nur_besetzung_die_die_schicht_ueberwiegend_abdeckt():
    """Review #2718 (a): Ein Zeitraum der Besetzung zählt für eine Schicht nur, wenn er mehr als die Hälfte davon abdeckt - ein
    kurzes Berühren (Früh-Besetzung bis 14:00, Spät ab 13:30) nicht."""
    days = [_day("2026-06-13")]
    shifts = _defs(("Früh", "10:00", "14:00"), ("Spät", "13:30", "18:00"), ("Mittag", "12:00", "15:00"))
    start, end = defs_mod.cell_span(days, shifts, {"id": "a"}, "2026-06-13", "s0")
    area = {"id": "a", "staffing": [{"event_day": "2026-06-13", "start_at": start.isoformat(), "end_at": end.isoformat(), "min": 2, "want": 3}]}
    cells = {cell["shift_id"]: cell for cell in defs_mod.cells(days, shifts, [area], [])}
    assert (cells["s0"]["min"], cells["s0"]["want"], cells["s0"]["state"]) == (2, 3, "short")
    assert (cells["s1"]["min"], cells["s1"]["state"]) == (0, "free"), "30 von 270 Minuten - kein Bezug"
    assert (cells["s2"]["min"], cells["s2"]["state"]) == (2, "short"), "120 von 180 Minuten - überwiegend"


def test_halber_tag_frei():
    days = [_day("2026-06-13")]
    shifts = _defs(("Früh", "08:00", "13:00"), ("Spät", "13:00", "18:00"), ("Nacht", "22:00", "06:00"))
    span = {name: defs_mod.cell_span(days, shifts, {"id": "a"}, "2026-06-13", shift_id) for shift_id, name in (("s0", "früh"), ("s1", "spät"), ("s2", "nacht"))}

    def duty(name):
        start, end = span[name]
        return {"kind": "duty", "start_at": start.isoformat(), "end_at": end.isoformat()}

    assert defs_mod.day_free(days, shifts, "2026-06-13", [duty("früh")]) == {"text": "ab 13:00 frei", "free_shifts": ["Spät", "Nacht"]}
    assert defs_mod.day_free(days, shifts, "2026-06-13", [duty("spät")])["text"] == "bis 13:00 frei und ab 18:00 frei"
    assert defs_mod.day_free(days, shifts, "2026-06-13", [duty("nacht")])["text"] == "bis 22:00 frei"
    assert defs_mod.day_free(days, shifts, "2026-06-13", [duty("früh"), duty("spät"), duty("nacht")]) is None, "ganzer Tag"
    assert defs_mod.day_free(days, shifts[:1], "2026-06-13", [duty("früh")]) is None, "nur eine Schicht - nichts „frei“"
    assert defs_mod.day_free(days, shifts, "2026-06-13", []) is None
