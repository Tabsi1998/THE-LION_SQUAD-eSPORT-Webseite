"""Öffentliche Turnier- und Fast-Lap-Antworten (#2185): ``/api/tournaments``, das Turnier, ``/api/f1/challenges`` und die Fast Lap
tragen für Gäste und Mitglieder ohne Rechte nur die erlaubten Felder - auch ein künftiges internes Feld geht nicht hinaus. Die
Leitung und die eingesetzten Helfer sehen weiter alles. Namen sind erfunden."""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import new_id, now_utc  # noqa: E402
from services.event_public import (  # noqa: E402
    INTERNAL_COMPETITION_FIELDS,
    PUBLIC_CHALLENGE_FIELDS,
    PUBLIC_TOURNAMENT_FIELDS,
    _internal_competition_field,
    public_challenge,
    public_tournament,
)

PAID = {"enabled": True, "positions": [{"key": "startgeld", "label": "Startgeld", "amount_cents": 500, "basis": "per_person",
                                        "dolibarr_product_id": 7}]}
# Was Verwaltung und Hintergrund-Jobs an Turnier und Fast Lap schreiben - und ein Feld, das es heute noch gar nicht gibt.
INTERNAL = {
    "billing": PAID, "created_by": "leitung-1", "updated_by": "leitung-1", "locked_by": "leitung-1", "slug_history": ["alt"],
    "discord_skip": False, "discord_registration": True, "discord_thread": {"thread_id": "1"}, "discord_checked_at": "2026-01-01T10:00:00+00:00",
    "newsletter_sent_at": "2026-01-01T10:00:00+00:00", "newsletter_sent_count": 9, "members_notified_at": "2026-01-01T10:00:00+00:00",
    "season_weight": 2, "site_banner_enabled": True, "partner_ids": ["p-intern"], "kuenftiges_internes_feld": "geheim",
}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def stored(flow):
    start = (now_utc() + timedelta(days=2)).isoformat()
    common = {"status": "registration_open", "visibility": "public", "start_date": start, "created_at": now_utc().isoformat(), **INTERNAL}
    await flow.db.tournaments.insert_one({
        "id": "t-1", "slug": "kart-cup", "title": "Kart-Cup", "description": "Vier Runden", "is_public": True, "team_mode": "solo",
        "format": "single_elim", "max_participants": 16, "registration_enabled": True, "discord_link": "https://example.test/server",
        "rules": ["Fair bleiben"], "prize_pool": "Pokal", "event_mode": "local", **common,
    })
    await flow.db.f1_challenges.insert_one({
        "id": "f-1", "slug": "lan-lap", "title": "LAN-Lap", "vehicle": "Kart", "weather": "trocken", "max_attempts": 3, "unlimited_attempts": False,
        "block_club_member_results": False, "is_championship": False, **common,
    })


def assert_public(row, allowed):
    leaked = sorted(set(INTERNAL) & set(row))
    assert not leaked, leaked
    assert set(row) <= allowed, sorted(set(row) - allowed)


@pytest.mark.asyncio
async def test_gast_sieht_keine_internen_felder(flow):
    await stored(flow)
    for viewer in (None, await flow.add_user(role="player", name="mitglied")):
        flow.act_as(viewer)
        listed = next(row for row in (await flow.get("/api/tournaments")).json() if row["id"] == "t-1")
        detail = (await flow.get("/api/tournaments/kart-cup")).json()
        for row in (listed, detail):
            assert_public(row, PUBLIC_TOURNAMENT_FIELDS)
            # Was Turnierseite, Karte und App lesen, bleibt.
            assert (row["title"], row["slug"], row["team_mode"], row["format"], row["max_participants"]) == ("Kart-Cup", "kart-cup", "solo", "single_elim", 16)
            assert row["public_phase"]["state"] and row["rules"] == ["Fair bleiben"] and row["discord_link"] == "https://example.test/server"
            assert row["offer"]["positions"][0]["amount_cents"] == 500 and "dolibarr_product_id" not in row["offer"]["positions"][0]
        assert detail["can_manage_results"] is False and detail["participant_count"] == 0 and "event_gate" in detail

        challenges = (await flow.get("/api/f1/challenges")).json()
        challenge = (await flow.get("/api/f1/challenges/lan-lap")).json()
        for row in (challenges[0], challenge):
            assert_public(row, PUBLIC_CHALLENGE_FIELDS)
            assert (row["title"], row["vehicle"], row["weather"], row["max_attempts"]) == ("LAN-Lap", "Kart", "trocken", 3)
            assert row["public_phase"]["state"] and row["participant_count"] == 0
        assert challenges[0]["track_count"] == 0
        assert challenge["can_manage_times"] is False and challenge["tracks"] == [] and challenge["attempt_limit"] == 3


@pytest.mark.asyncio
async def test_leitung_sieht_weiter_alles(flow):
    await stored(flow)
    lead = await flow.add_user(role="tournament_admin", name="leitung")
    flow.act_as(lead)
    listed = next(row for row in (await flow.get("/api/tournaments")).json() if row["id"] == "t-1")
    detail = (await flow.get("/api/tournaments/kart-cup")).json()
    challenge = (await flow.get("/api/f1/challenges/lan-lap")).json()
    listed_challenge = (await flow.get("/api/f1/challenges")).json()[0]
    for row in (listed, detail, challenge, listed_challenge):
        assert row["created_by"] == "leitung-1" and row["kuenftiges_internes_feld"] == "geheim" and row["season_weight"] == 2


@pytest.mark.asyncio
async def test_helfer_sehen_ihr_turnier_und_ihre_fast_lap_vollstaendig(flow):
    await stored(flow)
    helper = await flow.add_user(role="player", name="helfer")
    await flow.db.tournament_staff_assignments.insert_one({"id": new_id(), "tournament_id": "t-1", "user_id": helper["id"], "role": "referee",
                                                           "scope": "tournament", "is_active": True})
    await flow.db.f1_staff_assignments.insert_one({"id": new_id(), "challenge_id": "f-1", "user_id": helper["id"], "role": "scorekeeper",
                                                   "is_active": True})
    flow.act_as(helper)
    detail = (await flow.get("/api/tournaments/kart-cup")).json()
    assert detail["can_manage_results"] is True and detail["created_by"] == "leitung-1"
    managed = (await flow.get("/api/tournaments", params={"managed": "true"})).json()
    assert managed[0]["id"] == "t-1" and managed[0]["discord_skip"] is False
    challenge = (await flow.get("/api/f1/challenges/lan-lap")).json()
    assert challenge["can_manage_times"] is True and challenge["created_by"] == "leitung-1"
    assert (await flow.get("/api/f1/challenges")).json()[0]["season_weight"] == 2


def test_erlaubte_felder_enthalten_nichts_internes():
    for fields in (PUBLIC_TOURNAMENT_FIELDS, PUBLIC_CHALLENGE_FIELDS):
        assert not INTERNAL_COMPETITION_FIELDS & fields
        assert not [key for key in fields if _internal_competition_field(key) and key != "discord_link"]
        assert not set(INTERNAL) & fields


def test_die_uebergebene_fassung_bleibt_unveraendert():
    doc = {"id": "t", "title": "Cup", "created_by": "x", "kuenftig": 1}
    assert public_tournament(doc) == {"id": "t", "title": "Cup"} and public_challenge(doc) == {"id": "t", "title": "Cup"}
    assert doc["created_by"] == "x" and doc["kuenftig"] == 1
