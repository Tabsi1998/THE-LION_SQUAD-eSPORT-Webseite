"""Eine Regel überall (#1568, Nachzug aus dem Review): Spiel-, Liga-, Chat- und News-Leser lesen einen Zeitpunkt ohne Zone
wie Kalender und Erinnerung als Wiener Uhr - Check-in und Antwortfrist eines Spiels sehen nicht mehr zwei verschiedene
Zeiten. Das Schreiben prüft test_zoneless_writes_unit.py.

Erwartete Zeitpunkte werden mit der Zeitzone berechnet, nie fest eingetragen - lokal in Wien und in der CI in UTC.
"""
import importlib
import pathlib
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services.date_text import as_utc  # noqa: E402

VIENNA = ZoneInfo("Europe/Vienna")
SEASONS = [
    pytest.param("2026-07-04T18:00:00", datetime(2026, 7, 4, 18, 0), id="sommer"),
    pytest.param("2026-12-05T18:00:00", datetime(2026, 12, 5, 18, 0), id="winter"),
]
READERS = [
    ("services.checkin_rules", "moment"),
    ("services.match_deadlines", "_parse"),
    ("services.live_queue", "_parse"),
    ("services.match_scheduler", "_parse"),
    ("services.matchday_schedule", "_parse"),
    ("services.league_schedule", "_moment"),
    ("services.match_planning", "_parse_dt"),
    ("services.match_timing", "_parse"),
    ("services.match_calls", "_parse"),
    ("services.match_disputes", "_parse"),
    ("services.tournament_notices", "_parse"),
    ("services.news_publish", "parse_dt"),
    ("services.league_calendar", "_utc"),
    ("services.league_late", "aware"),
    ("services.seasons", "_parse_until"),
    ("routes.chat_routes", "_parse"),
]


def vienna_utc(wall: datetime) -> datetime:
    return wall.replace(tzinfo=VIENNA).astimezone(timezone.utc)


def reader(module: str, name: str):
    return getattr(importlib.import_module(module), name)


def wall_text(moment: datetime) -> str:
    """Ein Zeitpunkt als Wiener Wanduhr ohne Zone - so liegen Altwerte in der Datenbank."""
    return moment.astimezone(VIENNA).replace(tzinfo=None).isoformat(timespec="seconds")


# ---------------------------------------------------------------- Lesen
@pytest.mark.parametrize("module,name", READERS)
@pytest.mark.parametrize("raw,wall", SEASONS)
def test_leser_nehmen_die_wiener_uhr(module, name, raw, wall):
    assert reader(module, name)(raw) == vienna_utc(wall)
    # Mit Zone bleibt der Zeitpunkt, wie er ist.
    assert reader(module, name)(raw + "+00:00") == wall.replace(tzinfo=timezone.utc)


@pytest.mark.parametrize("raw,wall", SEASONS)
def test_check_in_und_antwortfrist_sehen_denselben_termin(raw, wall):
    from services import checkin_rules, match_deadlines

    assert checkin_rules.moment(raw) == match_deadlines._parse(raw) == as_utc(raw)


@pytest.mark.parametrize("raw,wall", SEASONS)
def test_spieluebersicht_sortiert_nach_wiener_uhr(raw, wall):
    from services.match_overview import match_overview_sort_key

    assert match_overview_sort_key({"scheduled_at": raw})[1] == vienna_utc(wall)


def test_abgelaufener_vorschlag_nach_wiener_uhr():
    from services.schedule_proposal_time import refuse_expired_proposal

    past = wall_text(datetime.now(timezone.utc) - timedelta(minutes=30))
    with pytest.raises(HTTPException) as refused:
        refuse_expired_proposal(past)
    assert refused.value.status_code == 409
    refuse_expired_proposal(wall_text(datetime.now(timezone.utc) + timedelta(minutes=30)))


def test_news_ist_veroeffentlicht_nach_wiener_uhr():
    from routes.seo_render_routes import is_published_now

    assert is_published_now({"published_at": wall_text(datetime.now(timezone.utc) - timedelta(minutes=30))}) is True
    assert is_published_now({"published_at": wall_text(datetime.now(timezone.utc) + timedelta(minutes=30))}) is False


@pytest.mark.parametrize("raw,wall", SEASONS)
def test_texte_nennen_die_wiener_uhr_nicht_die_des_servers(raw, wall):
    from services.discord_design import vienna_time
    from services.league_rule_vars import _local
    from services.tournament_progress import _clock

    zoned = vienna_utc(wall).isoformat()
    for value in (raw, zoned):
        assert _clock(value) == "18:00"
        assert vienna_time(value) == "18:00 Uhr"
        assert _local(value).endswith("18:00 Uhr")

@pytest.mark.parametrize("raw,wall", SEASONS)
def test_saison_vorschau_bleibt_in_wiener_zeit(raw, wall):
    """Die Saison-Vorschau zeigt den Zeitpunkt in Wien („…T12:00:00+01:00“), nicht in UTC (Nachprüfung #1568)."""
    from services.seasons import _parse_until

    moment = _parse_until(raw)
    assert moment == vienna_utc(wall)
    assert moment.utcoffset() == wall.replace(tzinfo=VIENNA).utcoffset()
    assert moment.isoformat() == wall.replace(tzinfo=VIENNA).isoformat()
