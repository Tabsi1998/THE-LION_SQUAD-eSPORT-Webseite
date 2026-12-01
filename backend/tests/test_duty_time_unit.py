"""Zeiten im Dienstplan (#2635): Event-Tag plus Uhrzeit in UTC - über Mitternacht und über die Zeitumstellung.

Feste Daten, weil hier nichts von „jetzt“ abhängt: 25.10.2026 (doppelte Stunde), 29.03.2026 (fehlende Stunde)."""
from datetime import datetime, timezone

import pytest

from services import duty_time


def _event(start: str, end: str | None = None, **extra) -> dict:
    return {"id": "e1", "start_date": start, "end_date": end, **extra}


def _utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def test_ein_tag_aus_beginn_und_ende():
    days = duty_time.event_days(_event("2026-06-13T08:00:00+00:00", "2026-06-13T20:00:00+00:00"))
    assert [(d["date"], d["start"], d["end"]) for d in days] == [("2026-06-13", "10:00", "22:00")]


def test_ein_tag_ueber_mitternacht_bleibt_ein_tag():
    days = duty_time.event_days(_event("2026-06-13T18:00:00+00:00", "2026-06-14T00:00:00+00:00"))
    assert [(d["date"], d["start"], d["end"]) for d in days] == [("2026-06-13", "20:00", "02:00")]
    assert duty_time.crosses_midnight(days[0]) is True


def test_ohne_ende_ein_offener_tag_und_ohne_beginn_keiner():
    days = duty_time.event_days(_event("2026-06-13T08:00:00+00:00"))
    assert days[0]["end"] is None and days[0]["end_at"] is None
    assert duty_time.event_days({"id": "e"}) == []


def test_laenger_als_ein_tag_ohne_tage_je_kalendertag_einer():
    days = duty_time.event_days(_event("2026-06-12T16:00:00+00:00", "2026-06-14T14:00:00+00:00"))
    assert [(d["date"], d["start"], d["end"]) for d in days] == [
        ("2026-06-12", "18:00", "00:00"), ("2026-06-13", "00:00", "00:00"), ("2026-06-14", "00:00", "16:00")]
    # Ein Tag bis genau 24:00 geht nicht „über Mitternacht“ - 01:00 bleibt am Tag selbst.
    assert duty_time.crosses_midnight(days[1]) is False
    start, _end = duty_time.resolve(days[1], "01:00", "03:00")
    assert start.astimezone(duty_time.VIENNA).date().isoformat() == "2026-06-13"


def test_mehrtaegig_aus_den_tagen_des_events():
    event = _event("2026-06-12T16:00:00+00:00", "2026-06-14T14:00:00+00:00", days=[
        {"date": "2026-06-12", "start": "18:00", "end": "23:00", "start_at": "2026-06-12T16:00:00+00:00", "end_at": "2026-06-12T21:00:00+00:00"},
        {"date": "2026-06-13", "start": "10:00", "end": "02:00", "start_at": "2026-06-13T08:00:00+00:00", "end_at": "2026-06-14T00:00:00+00:00",
         "door_at": "2026-06-13T07:30:00+00:00", "title": "Finaltag"},
    ])
    days = duty_time.event_days(event)
    assert [(d["date"], d["start"], d["end"], d["title"]) for d in days] == [("2026-06-12", "18:00", "23:00", ""), ("2026-06-13", "10:00", "02:00", "Finaltag")]
    assert days[1]["door_at"] == "2026-06-13T07:30:00+00:00"
    assert duty_time.find_day(days, "2026-06-13") is days[1] and duty_time.find_day(days, "2026-06-20") is None


def test_ende_vor_beginn_heisst_nach_mitternacht():
    day = {"date": "2026-06-13", "start": "10:00", "end": "23:00", "start_at": "2026-06-13T08:00:00+00:00", "end_at": "2026-06-13T21:00:00+00:00"}
    start, end = duty_time.resolve(day, "22:00", "02:00")
    assert (_utc(start), _utc(end)) == ("2026-06-13T20:00:00+00:00", "2026-06-14T00:00:00+00:00")
    assert duty_time.minutes(start, end) == 240


def test_nachtdienst_gehoert_in_die_nacht_des_tages():
    night = {"date": "2026-06-13", "start": "20:00", "end": "02:00", "start_at": "2026-06-13T18:00:00+00:00", "end_at": "2026-06-14T00:00:00+00:00"}
    start, end = duty_time.resolve(night, "01:00", "03:00")
    assert (_utc(start), _utc(end)) == ("2026-06-13T23:00:00+00:00", "2026-06-14T01:00:00+00:00")
    # Abbau genau zum Ende gehört noch dazu, Aufbau am Morgen bleibt am Tag selbst.
    assert _utc(duty_time.resolve(night, "02:00", "04:00")[0]) == "2026-06-14T00:00:00+00:00"
    assert _utc(duty_time.resolve(night, "08:00", "12:00")[0]) == "2026-06-13T06:00:00+00:00"


@pytest.mark.parametrize(("start", "end", "sentence"), [
    ("10:00", "10:00", "Beginn und Ende sind gleich."),
    ("25:00", "10:00", "Der Beginn fehlt oder ist keine Uhrzeit (HH:MM)."),
    ("10:00", "", "Das Ende fehlt oder ist keine Uhrzeit (HH:MM)."),
])
def test_falsche_eingaben_sagen_warum(start, end, sentence):
    day = {"date": "2026-06-13", "start": "10:00", "end": "22:00"}
    with pytest.raises(duty_time.TimeError) as caught:
        duty_time.resolve(day, start, end)
    assert str(caught.value) == sentence


def test_ohne_tag_kein_zeitpunkt():
    with pytest.raises(duty_time.TimeError):
        duty_time.resolve({}, "10:00", "12:00")


def test_doppelte_stunde_im_oktober_dauer_aus_utc():
    day = {"date": "2026-10-24", "start": "18:00", "end": "23:00", "start_at": "2026-10-24T16:00:00+00:00", "end_at": "2026-10-24T21:00:00+00:00"}
    start, end = duty_time.resolve(day, "22:00", "06:00")
    assert (_utc(start), _utc(end)) == ("2026-10-24T20:00:00+00:00", "2026-10-25T05:00:00+00:00")
    assert duty_time.minutes(start, end) == 9 * 60
    # 02:30 gibt es zweimal - gemeint ist die erste (noch Sommerzeit), wie im Web.
    same_night = {"date": "2026-10-25", "start": "00:00", "end": "08:00"}
    first, _ = duty_time.resolve(same_night, "02:30", "04:00")
    assert _utc(first) == "2026-10-25T00:30:00+00:00"
    assert duty_time.minutes(*duty_time.resolve(same_night, "02:30", "04:00")) == 150


def test_fehlende_stunde_im_maerz_dauer_aus_utc():
    day = {"date": "2026-03-28", "start": "18:00", "end": "23:00"}
    start, end = duty_time.resolve(day, "22:00", "06:00")
    assert (_utc(start), _utc(end)) == ("2026-03-28T21:00:00+00:00", "2026-03-29T04:00:00+00:00")
    assert duty_time.minutes(start, end) == 7 * 60
    # 02:30 gibt es nicht - die Uhr rückt vor auf 03:30.
    gap_day = {"date": "2026-03-29", "start": "00:00", "end": "08:00"}
    start, end = duty_time.resolve(gap_day, "02:30", "04:00")
    assert duty_time.wall_clocks(start, end) == ("03:30", "04:00")
    assert duty_time.minutes(start, end) == 30
    # Endet ein Dienst in der Lücke vor seinem eigenen Beginn, sagt das Formular warum.
    with pytest.raises(duty_time.TimeError) as caught:
        duty_time.resolve(gap_day, "02:30", "03:00")
    assert "Zeitumstellung" in str(caught.value)


def test_aufbau_und_abbau_tage_vor_und_nach_dem_event():
    """Review #2635, Punkt 8: je Plan bis zu drei Tage davor („Aufbau“) und danach („Abbau“) - ohne Event-Zeiten."""
    event = _event("2026-06-13T08:00:00+00:00", "2026-06-13T20:00:00+00:00")
    days = duty_time.plan_days(event, 2, 1)
    assert [(d["date"], d["kind"], d["title"]) for d in days] == [
        ("2026-06-11", "setup", "Aufbau"), ("2026-06-12", "setup", "Aufbau"), ("2026-06-13", "event", ""), ("2026-06-14", "teardown", "Abbau")]
    assert days[0]["start_at"] is None and days[0]["end_at"] is None
    start, end = duty_time.resolve(days[1], "16:00", "22:00")
    assert duty_time.minutes(start, end) == 360 and start.astimezone(duty_time.VIENNA).date().isoformat() == "2026-06-12"
    assert duty_time.plan_days(event, 9, 9)[0]["date"] == "2026-06-10", "höchstens drei Tage"
    assert duty_time.plan_days({"id": "ohne"}, 2, 2) == [], "ohne Termin keine Tage"
