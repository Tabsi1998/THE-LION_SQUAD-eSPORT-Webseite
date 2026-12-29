"""Check-in direkt aus der Benachrichtigung (#1165).

Online und hybrid trägt die Check-in-Meldung den Knopf „Jetzt einchecken“ - in der Android-Leiste (Kategorie am
Expo-Push) und im Browser (Knopf auf die Turnierseite mit ?checkin=1). Der Knopf öffnet App oder Seite, eingecheckt wird
dort - nicht vom Sperrbildschirm (Entscheidung vom 07.12.2026). Vor Ort gibt es keinen Knopf, der Text nennt die
Turnierleitung.
Bei Teams bekommen Teamleitung und Co-Leitung die Meldung; der zweite Tipp schadet nicht.
"""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import new_id, now_utc  # noqa: E402
from services import web_push  # noqa: E402
from services.push_notifications import CHECKIN_CATEGORY, _push_payload  # noqa: E402
from services.tournament_reminders import checkin_action_allowed, schedule_checkin_reminders  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def test_knopf_nur_online_und_solange_der_check_in_offen_ist():
    assert checkin_action_allowed({"event_mode": "online"}, "open_now")
    assert checkin_action_allowed({"event_mode": "hybrid"}, "closes_10m")
    assert checkin_action_allowed({}, "open_now"), "ohne Angabe online"
    assert not checkin_action_allowed({"event_mode": "local"}, "open_now")
    assert not checkin_action_allowed({"event_mode": "online"}, "opens_10m"), "10 Minuten vorher ginge der Check-in nicht"


def _note(**meta):
    return {"id": "n1", "user_id": "u1", "kind": "tournament_checkin", "title": "Check-in ist offen",
            "body": "Cup: Check-in ist jetzt offen.", "url": "/tournaments/cup", "meta": meta}


def test_app_push_bekommt_die_kategorie_nur_mit_knopf():
    row = {"token": "ExponentPushToken[x]", "channel_set": 2}
    with_button = _push_payload(_note(tournament_id="t1", checkin_action=True), row)
    assert with_button["categoryId"] == CHECKIN_CATEGORY == "tournament_checkin"
    assert with_button["data"]["meta"]["tournament_id"] == "t1"
    assert "categoryId" not in _push_payload(_note(tournament_id="t1"), row), "vor Ort ohne Knopf"
    # Mit App-Sperre ohne Inhalt (#1052) - und ohne Knopf.
    assert "categoryId" not in _push_payload(_note(tournament_id="t1", checkin_action=True), {**row, "private_content": True})


def test_browser_knopf_oeffnet_die_turnierseite_vor_ort_kein_knopf():
    # Kein Check-in vom Sperrbildschirm (Entscheidung vom 07.12.2026): der Knopf öffnet die Seite, die dort eincheckt.
    online = web_push.build_payload(_note(tournament_id="t-1", checkin_action=True), "https://club.example")
    assert online["actions"] == [{"action": "checkin", "title": "Jetzt einchecken", "url": "/tournaments/cup?checkin=1"}]
    assert online["url"] == "/tournaments/cup", "ein Tipp auf die Meldung öffnet nur das Turnier"
    with_query = web_push.build_payload({**_note(checkin_action=True), "url": "/tournaments/cup?access=abc#stand"}, "https://club.example")
    assert with_query["actions"][0]["url"] == "/tournaments/cup?access=abc&checkin=1#stand"
    local = web_push.build_payload(_note(tournament_id="t-1"), "https://club.example")
    assert "actions" not in local


async def _team(flow, *, leader: dict, co_leader: dict, member: dict) -> dict:
    doc = {"id": new_id(), "name": "Löwen", "tag": "LÖW", "leader_id": leader["id"], "co_leader_ids": [co_leader["id"]],
           "member_ids": [leader["id"], co_leader["id"], member["id"]]}
    await flow.db.teams.insert_one(dict(doc))
    for user, role in ((leader, "leader"), (co_leader, "co_leader"), (member, "member")):
        await flow.db.team_members.insert_one({"team_id": doc["id"], "user_id": user["id"], "role": role})
    return doc


@pytest.mark.asyncio
async def test_meldungen_online_mit_knopf_vor_ort_ohne(flow):
    player = await flow.add_user(name="Spielerin")
    times = {"status": "check_in", "start_date": (now_utc() + timedelta(hours=1)).isoformat(),
             "check_in_from": (now_utc() - timedelta(minutes=30)).isoformat(),
             "check_in_until": (now_utc() + timedelta(minutes=10)).isoformat()}
    online = await flow.create_tournament(event_mode="online", **times)
    hybrid = await flow.create_tournament(event_mode="hybrid", **times)
    local = await flow.create_tournament(event_mode="local", **times)
    for tournament in (online, hybrid, local):
        await flow.register(tournament, player)

    await schedule_checkin_reminders(now_utc())
    rows = await flow.db.notifications.find({"kind": "tournament_checkin"}, {"_id": 0}).to_list(10)
    notes = {row["meta"]["tournament_id"]: row for row in rows}
    assert notes[online["id"]]["meta"]["checkin_action"] is True
    assert notes[hybrid["id"]]["meta"]["checkin_action"] is True
    assert "checkin_action" not in notes[local["id"]]["meta"]
    assert "vor Ort bei der Turnierleitung melden" in notes[local["id"]]["body"]


@pytest.mark.asyncio
async def test_team_kapitaen_und_co_kapitaen_zweiter_tipp_schadet_nicht(flow):
    leader = await flow.add_user(name="Kapitän")
    co_leader = await flow.add_user(name="Co-Kapitän")
    member = await flow.add_user(name="Mitglied")
    team = await _team(flow, leader=leader, co_leader=co_leader, member=member)
    tournament = await flow.create_tournament(
        event_mode="online", team_mode="team", status="check_in", start_date=(now_utc() + timedelta(hours=1)).isoformat(),
        check_in_from=(now_utc() - timedelta(minutes=30)).isoformat(), check_in_until=(now_utc() + timedelta(minutes=10)).isoformat())
    registration = {"id": new_id(), "tournament_id": tournament["id"], "user_id": leader["id"], "team_id": team["id"],
                    "display_name": "Löwen", "status": "approved"}
    await flow.db.tournament_registrations.insert_one(dict(registration))

    await schedule_checkin_reminders(now_utc())
    receivers = {row["user_id"] for row in await flow.db.notifications.find({"kind": "tournament_checkin"}, {"_id": 0}).to_list(10)}
    assert receivers == {leader["id"], co_leader["id"]}, "das Mitglied bekommt keinen Knopf"

    # Beide tippen fast gleichzeitig auf „Jetzt einchecken“: einmal eingecheckt, der zweite Tipp meldet nur „schon da“.
    flow.act_as(co_leader)
    first = await flow.post(f"/api/tournaments/{tournament['id']}/checkin")
    assert first.status_code == 200 and first.json() == {"ok": True, "idempotent_replay": False}
    flow.act_as(leader)
    second = await flow.post(f"/api/tournaments/{tournament['id']}/checkin")
    assert second.status_code == 200 and second.json() == {"ok": True, "idempotent_replay": True}
    stored = await flow.db.tournament_registrations.find_one({"id": registration["id"]}, {"_id": 0})
    assert stored["status"] == "checked_in"

    flow.act_as(member)
    refused = await flow.post(f"/api/tournaments/{tournament['id']}/checkin")
    assert refused.status_code == 404, "ein einfaches Mitglied checkt das Team nicht ein"
