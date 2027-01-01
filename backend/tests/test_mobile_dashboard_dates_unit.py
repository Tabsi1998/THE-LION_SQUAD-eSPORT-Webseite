"""Die Aufgaben der App schreiben das Datum in der einen Schreibweise (#1307) - wie Website und App selbst.

Früher stand dort „Sa 14.11. 18:30“; jetzt „heute 18:30“, „morgen 18:30“ oder „Sa 21. November · 18:30“
(``date_text.format_when``, Wiener Zeit). Die Uhr steht im Test fest, damit nichts um Mitternacht kippt.
"""
from datetime import datetime, timezone

import pytest

from routes import mobile_routes
from services import date_text

NOW = datetime(2026, 11, 13, 10, 0, tzinfo=timezone.utc)  # Fr 13. November, 11:00 in Wien


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(date_text, "now_utc", lambda: NOW)
    monkeypatch.setattr(mobile_routes, "now_utc", lambda: NOW)


def task(kind: str, **fields) -> dict:
    return {"task": kind, "match_id": "m-1", "tournament_title": "Liga", "opponent_name": "Falken", **fields}


def detail(kind: str, **fields) -> str:
    return mobile_routes._match_task_actions([task(kind, **fields)])[0]["detail"]


def test_heute_morgen_und_spaeter_in_der_einen_form():
    assert detail("checkin", until="2026-11-13T17:30:00Z") == "Liga · gegen Falken · bis heute 18:30, im Web"
    assert detail("schedule", proposed_at="2026-11-14T17:30:00Z") == "Liga · gegen Falken · Vorschlag morgen 18:30"
    assert detail("reschedule", proposed_at="2026-11-21T17:30:00Z") == "Liga · gegen Falken · auf Sa 21. November · 18:30, im Web"
    assert detail("lineup", until="2027-01-09T17:30:00Z") == "Liga · gegen Falken · im Web bis Sa 9. Jänner 2027 · 18:30"


def test_ohne_zeit_bleibt_der_text_ohne_datum():
    assert detail("checkin") == "Liga · gegen Falken · im Web"
    assert detail("lineup", until="kein Datum") == "Liga · gegen Falken · im Web"


def test_turnier_check_in_vor_ort_nennt_die_frist_in_wiener_zeit():
    tournament = {"id": "t-1", "title": "LAN-Cup", "self_checkin": False, "check_in_until": "2026-11-14T17:45:00Z",
                  "public_phase": {"state": "check_in"}, "my_registration": {"status": "approved", "can_act": True}}
    action = mobile_routes._dashboard_actions([tournament], [], [])[0]
    assert action["detail"] == "LAN-Cup · bei der Turnierleitung melden, bis morgen 18:45"
