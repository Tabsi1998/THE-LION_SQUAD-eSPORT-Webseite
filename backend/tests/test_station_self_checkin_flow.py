"""Selbst-Check-in an der Station per QR (#1654) durch die echten Routen.

- Die Leitung holt den QR-Weg der Station (``…/live-queue/station-code``), ein Spieler scannt ihn
  (``POST …/station-checkin/{station}``) und gilt als angetreten - die Leitung sieht es in der Warteschlange.
- Sind alle Anmeldungen angetreten, startet das Spiel von selbst; noch einmal scannen ist harmlos.
- Ohne die Option (Standard) lehnen die Wege ab, ein falscher Code oder ein fremdes Konto auch.
"""

import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_live_queue_flow import call, first_round, on_site, queue, start  # noqa: E402
from flow_harness import make_flow  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def station_path(flow, tournament, station) -> str:
    response = await flow.get(f"/api/tournaments/{tournament['id']}/live-queue/station-code?station_id={station['id']}")
    assert response.status_code == 200, response.text
    return response.json()["path"]


def code_of(path: str) -> str:
    return path.split("code=", 1)[1]


async def scan(flow, tournament, station, code):
    return await flow.post(f"/api/tournaments/{tournament['id']}/station-checkin/{station['id']}", json={"code": code})


@pytest.mark.asyncio
async def test_both_players_scan_and_the_match_starts_by_itself(flow):
    staff, tournament, stations, players = await on_site(flow, station_self_checkin=True)
    match = (await first_round(flow, tournament))[0]
    station = stations[0]
    path = await station_path(flow, tournament, station)
    assert f"/antreten/{station['id']}?code=" in path
    assert code_of(path) == code_of(await station_path(flow, tournament, station)), "der Aushang bleibt gültig"
    called = await call(flow, tournament, station, match)
    assert called.status_code == 200, called.text

    first, second = (players[slot["registration_id"]] for slot in match["slots"])
    flow.act_as(first)
    done = await scan(flow, tournament, station, code_of(path))
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["started"] is False and body["state"] == "called" and body["mine"] is True
    assert [row["appeared"] for row in body["lineup"]] == [True, False], "wer da ist, rückt vor"
    again = await scan(flow, tournament, station, code_of(path))
    assert again.json()["idempotent_replay"] is True

    flow.act_as(staff)
    entry = (await queue(flow, tournament))["matches"][match["id"]]
    assert entry["state"] == "called" and len(entry["appeared_names"]) == 1

    flow.act_as(second)
    last = await scan(flow, tournament, station, code_of(path))
    assert last.status_code == 200, last.text
    assert last.json()["started"] is True and last.json()["state"] == "running"
    stored = await flow.reload(match)
    assert stored["started_at"] and not stored.get("called_at")
    assert (await scan(flow, tournament, station, code_of(path))).json()["idempotent_replay"] is True
    audit = await flow.db.audit_logs.find({"action": "match.started", "data.self_checkin": True}, {"_id": 0}).to_list(5)
    assert len(audit) == 1


@pytest.mark.asyncio
async def test_without_the_option_wrong_code_or_other_account_nothing_changes(flow):
    staff, tournament, stations, players = await on_site(flow)
    match, other = (await first_round(flow, tournament))[:2]
    station = stations[0]
    path = await station_path(flow, tournament, station)
    assert (await call(flow, tournament, station, match)).status_code == 200
    flow.act_as(players[match["slots"][0]["registration_id"]])
    off = await scan(flow, tournament, station, code_of(path))
    assert off.status_code == 409 and "aus" in off.json()["detail"]

    await flow.db.tournaments.update_one({"id": tournament["id"]}, {"$set": {"station_self_checkin": True}})
    assert (await scan(flow, tournament, station, "falsch")).status_code == 403
    assert (await scan(flow, tournament, station, "größ")).status_code == 403, "Umlaute im Code sind falsch, kein 500"
    flow.act_as(players[other["slots"][0]["registration_id"]])
    stranger = await scan(flow, tournament, station, code_of(path))
    assert stranger.status_code == 403
    stored = await flow.reload(match)
    assert not stored.get("self_checkin") and not stored.get("started_at")


@pytest.mark.asyncio
async def test_a_new_call_starts_the_count_again(flow):
    staff, tournament, stations, players = await on_site(flow, station_self_checkin=True)
    match = (await first_round(flow, tournament))[0]
    station = stations[0]
    code = code_of(await station_path(flow, tournament, station))
    assert (await call(flow, tournament, station, match)).status_code == 200
    flow.act_as(players[match["slots"][0]["registration_id"]])
    assert (await scan(flow, tournament, station, code)).status_code == 200
    await flow.db.matches_v2.update_one({"id": match["id"]}, {"$set": {"called_at": "2026-01-01T10:00:00+00:00"}})
    view = await flow.get(f"/api/tournaments/{tournament['id']}/station-checkin/{station['id']}?code={code}")
    assert view.status_code == 200, view.text
    assert [row["appeared"] for row in view.json()["lineup"]] == [False, False]


def test_only_on_site_and_only_when_switched_on():
    from services.station_checkin import all_appeared, appeared_ids, enabled

    assert not enabled({"event_mode": "local"})
    assert enabled({"event_mode": "local", "station_self_checkin": True})
    assert not enabled({"event_mode": "online", "station_self_checkin": True})
    match = {"called_at": "a", "self_checkin": {"called_at": "a", "registration_ids": ["r1"]},
             "slots": [{"registration_id": "r1"}, {"registration_id": "r2"}]}
    assert appeared_ids(match) == ["r1"] and not all_appeared(match, ["r1"]) and all_appeared(match, ["r1", "r2"])
    assert appeared_ids({**match, "called_at": "b"}) == []


@pytest.mark.asyncio
async def test_a_team_scan_counts_for_the_whole_team_and_only_the_lineup_may_scan(flow):
    staff, tournament, stations, players = await on_site(flow, station_self_checkin=True)
    match = (await first_round(flow, tournament))[0]
    station = stations[0]
    code = code_of(await station_path(flow, tournament, station))
    team_reg, solo_reg = (slot["registration_id"] for slot in match["slots"])
    mate = await flow.add_user(name="Aufgestellt")
    # Team mit Aufstellung (#1192): nur die Aufgestellten treten an, die Person der Anmeldung hier nicht.
    await flow.db.tournament_registrations.update_one(
        {"id": team_reg}, {"$set": {"team_id": "team-1654", "lineup": [mate["id"]]}},
    )
    assert (await call(flow, tournament, station, match)).status_code == 200

    flow.act_as(players[team_reg])
    assert (await scan(flow, tournament, station, code)).status_code == 403, "nicht aufgestellt"
    flow.act_as(mate)
    done = await scan(flow, tournament, station, code)
    assert done.status_code == 200, done.text
    assert done.json()["started"] is False
    stored = await flow.reload(match)
    assert stored["self_checkin"]["registration_ids"] == [team_reg], "ein Scan setzt das ganze Team"

    flow.act_as(players[solo_reg])
    last = await scan(flow, tournament, station, code)
    assert last.status_code == 200, last.text
    assert last.json()["started"] is True


@pytest.mark.asyncio
async def test_a_broken_station_keeps_the_call_even_when_everyone_is_there(flow):
    staff, tournament, stations, players = await on_site(flow, station_self_checkin=True)
    match = (await first_round(flow, tournament))[0]
    station = stations[0]
    code = code_of(await station_path(flow, tournament, station))
    assert (await call(flow, tournament, station, match)).status_code == 200
    first, second = (players[slot["registration_id"]] for slot in match["slots"])
    flow.act_as(first)
    assert (await scan(flow, tournament, station, code)).status_code == 200
    await flow.db.stations.update_one({"id": station["id"]}, {"$set": {"status": "broken"}})
    flow.act_as(second)
    last = await scan(flow, tournament, station, code)
    assert last.status_code == 200, last.text
    assert last.json()["started"] is False and last.json()["state"] == "called"
    stored = await flow.reload(match)
    assert not stored.get("started_at") and len(stored["self_checkin"]["registration_ids"]) == 2


@pytest.mark.asyncio
async def test_a_seat_freed_after_the_call_keeps_the_call_like_start_would(flow):
    staff, tournament, stations, players = await on_site(flow, station_self_checkin=True)
    match = (await first_round(flow, tournament))[0]
    station = stations[0]
    code = code_of(await station_path(flow, tournament, station))
    assert (await call(flow, tournament, station, match)).status_code == 200
    first = players[match["slots"][0]["registration_id"]]
    # Ein Vorspiel wurde korrigiert: der zweite Platz ist wieder offen - „Starten“ der Leitung lehnt das ab.
    await flow.db.matches_v2.update_one(
        {"id": match["id"]}, {"$set": {"slots.1.registration_id": None, "participant_b_id": None}},
    )
    flow.act_as(staff)
    assert (await start(flow, tournament, station, match)).status_code == 409
    flow.act_as(first)
    alone = await scan(flow, tournament, station, code)
    assert alone.status_code == 200, alone.text
    assert alone.json()["started"] is False and alone.json()["state"] == "called"
    stored = await flow.reload(match)
    assert not stored.get("started_at")


@pytest.mark.asyncio
async def test_after_the_deadline_only_the_missing_side_is_proposed_as_no_show(flow):
    from datetime import timedelta

    from models import now_utc
    from services.match_deadline_sweep import sweep

    staff, tournament, stations, players = await on_site(flow, station_self_checkin=True)
    match = (await first_round(flow, tournament))[0]
    station = stations[0]
    code = code_of(await station_path(flow, tournament, station))
    assert (await call(flow, tournament, station, match)).status_code == 200
    here, away = (slot["registration_id"] for slot in match["slots"])
    flow.act_as(players[here])
    assert (await scan(flow, tournament, station, code)).status_code == 200
    # Die Frist ist um: Aufruf (und damit der Stand des Selbst-Check-ins) liegt eine halbe Stunde zurück.
    past = (now_utc() - timedelta(minutes=30)).isoformat()
    await flow.db.matches_v2.update_one({"id": match["id"]}, {"$set": {
        "called_at": past, "scheduled_at": past, "self_checkin.called_at": past}})
    assert (await sweep(flow.db))["proposed"] == 1
    proposal = (await flow.reload(match))["no_show_proposal"]
    assert proposal["missing_registration_ids"] == [away] and proposal["appeared_registration_ids"] == [here]
    note = await flow.db.notifications.find_one({"kind": "match_attention", "meta.reason": "no_show"}, {"_id": 0})
    assert "Per QR angetreten sind alle außer" in note["body"]

    flow.act_as(staff)
    lead = await flow.get(f"/api/tournaments/{tournament['id']}/lead")
    assert lead.status_code == 200, lead.text
    item = next(row for row in lead.json()["attention"] if row["kind"] == "no_show")
    offered = [(row["registration_id"], row.get("appeared", False)) for row in item["participants"]]
    assert offered == [(away, False), (here, True)], "wer fehlt, steht vorne - wer per QR da ist, bleibt wählbar"
    decide = f"/api/tournaments/{tournament['id']}/lead/no-show/{match['id']}"
    asked = await flow.post(decide, json={"action": "confirm", "registration_id": here})
    assert asked.status_code == 409 and "QR" in asked.json()["detail"], "per QR angetreten: erst nach Rückfrage"
    assert not (await flow.reload(match)).get("forfeit_registration_id")
    confirmed = await flow.post(decide, json={"action": "confirm", "registration_id": away})
    assert confirmed.status_code == 200, confirmed.text
    assert (await flow.reload(match))["forfeit_registration_id"] == away


@pytest.mark.asyncio
async def test_the_lead_may_still_rule_a_qr_appeared_side_as_no_show_after_asking(flow):
    """Ein Scan von irgendwo (Foto des Aushangs) sperrt die Leitung nicht: nach Rückfrage wertet sie trotzdem."""
    from datetime import timedelta

    from models import now_utc
    from services.match_deadline_sweep import sweep

    staff, tournament, stations, players = await on_site(flow, station_self_checkin=True)
    match = (await first_round(flow, tournament))[0]
    station = stations[0]
    code = code_of(await station_path(flow, tournament, station))
    assert (await call(flow, tournament, station, match)).status_code == 200
    here, away = (slot["registration_id"] for slot in match["slots"])
    flow.act_as(players[here])
    assert (await scan(flow, tournament, station, code)).status_code == 200
    past = (now_utc() - timedelta(minutes=30)).isoformat()
    await flow.db.matches_v2.update_one({"id": match["id"]}, {"$set": {
        "called_at": past, "scheduled_at": past, "self_checkin.called_at": past}})
    assert (await sweep(flow.db))["proposed"] == 1

    flow.act_as(staff)
    decide = f"/api/tournaments/{tournament['id']}/lead/no-show/{match['id']}"
    ruled = await flow.post(decide, json={"action": "confirm", "registration_id": here, "despite_qr": True})
    assert ruled.status_code == 200, ruled.text
    assert (await flow.reload(match))["forfeit_registration_id"] == here
    audit = await flow.db.audit_logs.find_one({"action": "match.no_show.confirmed"}, {"_id": 0})
    assert audit["data"]["despite_qr"] is True


@pytest.mark.asyncio
async def test_a_new_code_makes_the_old_printout_worthless(flow):
    staff, tournament, stations, players = await on_site(flow, station_self_checkin=True)
    match = (await first_round(flow, tournament))[0]
    station = stations[0]
    old = code_of(await station_path(flow, tournament, station))
    assert (await call(flow, tournament, station, match)).status_code == 200

    renew = f"/api/tournaments/{tournament['id']}/live-queue/station-code/renew"
    player = players[match["slots"][0]["registration_id"]]
    flow.act_as(player)
    refused = await flow.post(renew, json={"station_id": station["id"]})
    assert refused.status_code == 403, "nur, wer die Station bedient"

    flow.act_as(staff)
    renewed = await flow.post(renew, json={"station_id": station["id"]})
    assert renewed.status_code == 200, renewed.text
    new = code_of(renewed.json()["path"])
    reprint = code_of(await station_path(flow, tournament, station))
    assert new != old and reprint == new, "der neue Druck zeigt den neuen"

    flow.act_as(player)
    assert (await scan(flow, tournament, station, old)).status_code == 403, "der alte Aushang zählt nicht mehr"
    assert (await scan(flow, tournament, station, new)).status_code == 200


@pytest.mark.asyncio
async def test_when_everyone_appeared_the_deadline_proposes_nothing(flow):
    from datetime import timedelta

    from models import now_utc
    from services.match_deadline_sweep import sweep

    staff, tournament, stations, players = await on_site(flow, station_self_checkin=True)
    match = (await first_round(flow, tournament))[0]
    station = stations[0]
    code = code_of(await station_path(flow, tournament, station))
    assert (await call(flow, tournament, station, match)).status_code == 200
    # Defekte Station: alle sind da, das Spiel startet aber nicht von selbst -
    # die Frist darf dann niemanden „nicht erschienen“ nennen.
    await flow.db.stations.update_one({"id": station["id"]}, {"$set": {"status": "broken"}})
    for slot in match["slots"]:
        flow.act_as(players[slot["registration_id"]])
        assert (await scan(flow, tournament, station, code)).status_code == 200
    past = (now_utc() - timedelta(minutes=30)).isoformat()
    await flow.db.matches_v2.update_one({"id": match["id"]}, {"$set": {
        "called_at": past, "scheduled_at": past, "self_checkin.called_at": past}})
    assert (await sweep(flow.db))["proposed"] == 0
    assert not (await flow.reload(match)).get("no_show_proposal")
