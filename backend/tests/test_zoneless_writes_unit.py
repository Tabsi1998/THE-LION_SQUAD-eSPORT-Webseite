"""Schreiben einheitlich (#1568, Nachzug aus dem Review): Kommt ein Zeitpunkt ohne Zone über die API, gilt er als Wiener
Uhr und wird als UTC mit Zone gespeichert - Modelle (``models.ClubDateTime``), ``date_text.to_utc_iso`` und die Schreibwege
von Spielen, Events, Turnieren, Fast Laps, Seasons, News und Zugangslinks. Web und App schicken schon mit Zone.

Erwartete Zeitpunkte werden mit der Zeitzone berechnet, nie fest eingetragen - lokal in Wien und in der CI in UTC.
"""
import pathlib
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

VIENNA = ZoneInfo("Europe/Vienna")
SEASONS = [
    pytest.param("2026-07-04T18:00:00", datetime(2026, 7, 4, 18, 0), id="sommer"),
    pytest.param("2026-12-05T18:00:00", datetime(2026, 12, 5, 18, 0), id="winter"),
]


def vienna_utc(wall: datetime) -> datetime:
    return wall.replace(tzinfo=VIENNA).astimezone(timezone.utc)


@pytest.mark.parametrize("raw,wall", SEASONS)
def test_spiel_und_news_routen_lesen_die_wiener_uhr(raw, wall):
    from routes.match_routes import _moment
    from routes.news_routes import _parse_dt

    assert _moment(raw) == _parse_dt(raw) == vienna_utc(wall)


@pytest.mark.parametrize("raw,wall", SEASONS)
def test_eingabe_ohne_zone_wird_utc_mit_zone(raw, wall):
    from services.date_text import from_input, to_utc_iso

    expected = vienna_utc(wall)
    assert from_input(wall) == expected  # Pydantic liefert einen Text ohne Zone als datetime ohne Zone
    assert to_utc_iso(wall) == expected.isoformat()
    assert to_utc_iso(raw) == expected.isoformat()
    assert to_utc_iso(raw + "+02:00") == datetime.fromisoformat(raw + "+02:00").astimezone(timezone.utc).isoformat()
    assert to_utc_iso(None) is None and to_utc_iso("") is None


@pytest.mark.parametrize("raw,wall", SEASONS)
def test_modelle_verstehen_eingaben_ohne_zone_als_wiener_uhr(raw, wall):
    from models import EventUpdate, LeagueSeasonUpdate, MatchScheduleProposalGroupCreate, MatchUpdate, NewsUpdate, TournamentUpdate
    from routes.access_link_routes import AccessLinkCreate

    expected = vienna_utc(wall)
    assert MatchUpdate(scheduled_at=raw).scheduled_at == expected
    assert EventUpdate(start_date=raw).start_date == expected
    assert TournamentUpdate(check_in_from=raw).check_in_from == expected
    assert NewsUpdate(published_at=raw).published_at == expected
    assert LeagueSeasonUpdate(start_date=raw).start_date == expected
    assert MatchScheduleProposalGroupCreate(scheduled_ats=[raw]).scheduled_ats == [expected]
    assert AccessLinkCreate(target_type="tournament", target_id="t1", expires_at=raw).expires_at == expected
    # Mit Zone bleibt es derselbe Zeitpunkt.
    assert MatchUpdate(scheduled_at=raw + "Z").scheduled_at == wall.replace(tzinfo=timezone.utc)


@pytest.mark.parametrize("raw,wall", SEASONS)
def test_schreibwege_speichern_utc_mit_zone(raw, wall):
    from routes.access_link_routes import _utc_iso
    from routes.prize_routes import _deadline_value

    expected = vienna_utc(wall).isoformat()
    assert _utc_iso(wall) == expected
    assert _deadline_value(raw) == expected


def test_doppelte_stunde_auch_beim_schreiben_die_erste():
    from services.date_text import from_input, to_utc_iso

    assert to_utc_iso("2026-10-25T02:30") == datetime(2026, 10, 25, 0, 30, tzinfo=timezone.utc).isoformat()
    assert from_input(datetime(2026, 10, 25, 2, 30)) == datetime(2026, 10, 25, 0, 30, tzinfo=timezone.utc)

def test_rand_des_kalenders_ist_ein_eingabefehler():
    """Jahr 1 in Wien liegt in UTC davor: kein Absturz (500), sondern ein Eingabefehler (422) - Nachprüfung #1568."""
    from pydantic import ValidationError

    from models import MatchUpdate
    from services.date_text import as_utc, to_utc_iso

    assert as_utc("0001-01-01T00:30:00") is None
    assert to_utc_iso(datetime(1, 1, 1, 0, 30)) is None
    with pytest.raises(ValidationError):
        MatchUpdate(scheduled_at="0001-01-01T00:30:00")
    # Am anderen Ende passt es noch: 9999-12-31 23:30 in Wien ist 22:30 UTC.
    assert MatchUpdate(scheduled_at="9999-12-31T23:30:00").scheduled_at == datetime(9999, 12, 31, 22, 30, tzinfo=timezone.utc)
