"""Altwerte ohne Zone (#1568): ein Termin, der als „2026-07-04T18:00:00“ in der Datenbank liegt, meint die Wiener Uhr -
so zeigen ihn Web und App. Kalender, Abo-Feed (ICS), Erinnerungen, Countdown und Vergleiche mit „jetzt“ lesen ihn
gleich, im Sommer wie im Winter. Werte mit Zone bleiben, wie sie sind; ein ``datetime`` ohne Zone ist UTC (so liefert
die Datenbank).

Erwartete Zeitpunkte werden mit der Zeitzone berechnet, nie fest eingetragen - die Prüfung läuft lokal in Wien und in
der CI in UTC.
"""
import pathlib
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services import calendar_items, event_days  # noqa: E402
from services.date_text import as_utc, format_moment  # noqa: E402
from services.public_phase import derive_public_phase  # noqa: E402
from services.tournament_reminders import due_checkin_reminders  # noqa: E402

VIENNA = ZoneInfo("Europe/Vienna")
# Sommer (MESZ, +2) und Winter (MEZ, +1) - die Zeitumstellung liegt dazwischen.
SEASONS = [
    pytest.param("2026-07-04T18:00:00", datetime(2026, 7, 4, 18, 0), id="sommer"),
    pytest.param("2026-12-05T18:00:00", datetime(2026, 12, 5, 18, 0), id="winter"),
]


def vienna_utc(wall: datetime) -> datetime:
    """Eine Wiener Wanduhr als Zeitpunkt in UTC - berechnet, nicht eingetragen."""
    return wall.replace(tzinfo=VIENNA).astimezone(timezone.utc)


def stamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


# ---------------------------------------------------------------- die eine Regel
@pytest.mark.parametrize("raw,wall", SEASONS)
def test_text_ohne_zone_ist_wiener_uhr(raw, wall):
    assert as_utc(raw) == vienna_utc(wall)
    assert as_utc(raw).tzinfo == timezone.utc
    assert as_utc(raw.replace("T", " ")) == vienna_utc(wall)


@pytest.mark.parametrize("raw,wall", SEASONS)
def test_werte_mit_zone_bleiben(raw, wall):
    assert as_utc(raw + "+00:00") == wall.replace(tzinfo=timezone.utc)
    assert as_utc(raw + "Z") == wall.replace(tzinfo=timezone.utc)
    assert as_utc(raw + "+02:00") == wall.replace(tzinfo=timezone(timedelta(hours=2)))


@pytest.mark.parametrize("raw,wall", SEASONS)
def test_datetime_ohne_zone_ist_utc_wie_aus_der_datenbank(raw, wall):
    assert as_utc(wall) == wall.replace(tzinfo=timezone.utc)
    assert as_utc(wall.replace(tzinfo=VIENNA)) == vienna_utc(wall)


def test_reiner_tag_bleibt_mitternacht_utc_wie_im_web():
    assert as_utc("2026-07-04") == datetime(2026, 7, 4, tzinfo=timezone.utc)
    assert as_utc(date(2026, 7, 4)) == datetime(2026, 7, 4, tzinfo=timezone.utc)


def test_zeitumstellung_wie_im_web():
    # 29.03.2026 02:30 gibt es nicht - die Uhr rückt um die fehlende Stunde vor (03:30 MESZ).
    assert as_utc("2026-03-29T02:30:00") == vienna_utc(datetime(2026, 3, 29, 3, 30))
    # 25.10.2026 02:30 gibt es zweimal - gemeint ist die erste (noch MESZ).
    assert as_utc("2026-10-25T02:30:00") == datetime(2026, 10, 25, 2, 30, tzinfo=VIENNA, fold=0).astimezone(timezone.utc)
    assert as_utc("2026-10-25T02:30:00").astimezone(VIENNA).utcoffset() == timedelta(hours=2)
    # Derselbe Zeitpunkt wie asInstant und fromViennaInput im Web (zonelessValues.test.js).
    assert as_utc("2026-10-25T02:30") == datetime(2026, 10, 25, 0, 30, tzinfo=timezone.utc)


@pytest.mark.parametrize("value", [None, "", "kein Datum", "2026-02-30T18:00:00", 42])
def test_unlesbares_ist_none(value):
    assert as_utc(value) is None


# ---------------------------------------------------------------- Kalender, ICS, Erinnerung
def _event(raw: str) -> dict:
    end = (datetime.fromisoformat(raw) + timedelta(hours=3)).isoformat()
    return {"id": "e1", "slug": "sommerfest", "name": "Sommerfest", "status": "published", "visibility": "public",
            "start_date": raw, "end_date": end}


def _tournament(raw: str) -> dict:
    base = datetime.fromisoformat(raw)
    return {"id": "t1", "slug": "cup", "title": "Cup", "status": "registration_closed", "visibility": "public",
            "registration_enabled": True, "start_date": raw,
            "check_in_from": (base - timedelta(minutes=30)).isoformat(), "check_in_until": base.isoformat()}


@pytest.mark.parametrize("raw,wall", SEASONS)
def test_kalender_und_ics_lesen_altwerte_als_wiener_uhr(raw, wall):
    expected = vienna_utc(wall)
    item = calendar_items.event_items(_event(raw))[0]
    assert as_utc(item["start"]) == expected
    assert as_utc(item["end"]) == expected + timedelta(hours=3)

    ics = calendar_items.ics_single(item, origin="https://example.test")
    assert f"DTSTART:{stamp(expected)}" in ics
    assert f"DTEND:{stamp(expected + timedelta(hours=3))}" in ics
    # Die Erinnerung im ICS hängt am Beginn - eine Stunde vorher, also gleich verschoben.
    assert "TRIGGER:-PT60M" in ics


@pytest.mark.parametrize("raw,wall", SEASONS)
def test_alt_und_neuwert_ergeben_denselben_termin(raw, wall):
    new = vienna_utc(wall).isoformat()
    old_item = calendar_items.event_items(_event(raw))[0]
    new_item = calendar_items.event_items({**_event(raw), "start_date": new,
                                           "end_date": (vienna_utc(wall) + timedelta(hours=3)).isoformat()})[0]
    assert as_utc(old_item["start"]) == as_utc(new_item["start"])
    assert calendar_items.ics_single(old_item, origin="https://example.test", now=vienna_utc(wall)) == \
        calendar_items.ics_single(new_item, origin="https://example.test", now=vienna_utc(wall))
    # Anzeige (Mail, Discord, Website) und Kalender nennen dieselbe Uhrzeit.
    assert format_moment(raw) == format_moment(new) == calendar_items.vienna(old_item["start"])
    assert f"{wall:%H:%M}" in format_moment(raw)


@pytest.mark.parametrize("raw,wall", SEASONS)
def test_check_in_text_im_kalender_nennt_die_wiener_uhr(raw, wall):
    note = calendar_items.check_in_note(_tournament(raw))
    assert f"{wall - timedelta(minutes=30):%H:%M}" in note
    assert f"bis {wall:%H:%M} Uhr" in note


@pytest.mark.parametrize("raw,wall", SEASONS)
def test_check_in_erinnerung_kommt_zur_wiener_uhr(raw, wall):
    tournament = _tournament(raw)
    opens = vienna_utc(wall) - timedelta(minutes=30)
    due = due_checkin_reminders(tournament, opens - timedelta(minutes=10))
    assert [spec.label for spec, _ in due] == ["opens_10m"]
    assert due[0][1] == opens
    # Eine Stunde daneben (UTC gelesen) darf nichts fällig sein.
    assert due_checkin_reminders(tournament, opens - timedelta(minutes=10) + wall.replace(tzinfo=VIENNA).utcoffset()) == []


@pytest.mark.parametrize("raw,wall", SEASONS)
def test_countdown_zielt_auf_die_wiener_uhr(raw, wall):
    event = {**_event(raw), "has_registration": False}
    phase = derive_public_phase(event, "event", now=vienna_utc(wall) - timedelta(hours=1))
    assert phase["state"] != "live"
    assert as_utc(phase["target_at"]) == vienna_utc(wall)
    running = derive_public_phase(event, "event", now=vienna_utc(wall) + timedelta(minutes=5))
    assert running["state"] == "live"


@pytest.mark.parametrize("raw,wall", SEASONS)
def test_eventtag_eines_altwerts(raw, wall):
    assert event_days._dt(raw) == vienna_utc(wall)
