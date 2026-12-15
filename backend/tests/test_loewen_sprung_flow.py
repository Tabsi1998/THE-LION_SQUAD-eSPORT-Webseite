"""Löwen-Sprung, Teil 2 (#3018): Rundenstart und Rundenende über die API - wann „Verirrt, aber flink“ vergeben wird.

Eine plausible Runde ab 500 Punkten vergibt den Erfolg und meldet ihn als neu (``newly_awarded``), eine zweite am selben
Tag zählt nicht noch einmal. Unter der Schwelle, mit fremdem oder kaputtem Startzeichen oder mit unmöglichen Punkten zählt
nichts; Gäste bekommen kein Startzeichen, und das Signal lässt sich nicht als Client-Signal melden. Erfundene Personen."""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import now_utc  # noqa: E402
import achievement_catalog as catalog  # noqa: E402
import badges  # noqa: E402
from services import achievement_counters as counters  # noqa: E402
from services import loewen_sprung as game  # noqa: E402

TIER = next(tier["code"] for tier in catalog.ACHIEVEMENT_TIERS if tier.get("condition_key") == "loewen_sprung_days")


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        await badges.seed_badges()
        yield instance
    finally:
        await shutdown()


async def awards(flow, user_id: str) -> list[dict]:
    return await flow.db.user_achievements.find({"user_id": user_id, "tier_code": TIER}, {"_id": 0, "tier_code": 1}).to_list(10)


def started_ago(user_id: str, seconds: float) -> str:
    """Ein Startzeichen, als hätte die Runde vor ``seconds`` begonnen."""
    return game.start_token(user_id, now_utc() - timedelta(seconds=seconds))


def honest(seconds: float, coins: int = 0) -> dict:
    """Punkte, wie sie das Spiel nach ``seconds`` ohne Pause zeigt: Mindesttempo plus Beschleunigung."""
    walked = (game.START_SPEED * seconds + game.ACCELERATION * seconds * seconds / 2) // game.SCORE_UNIT
    return {"score": int(walked) + coins * game.COIN_POINTS, "coins": coins, "seconds": seconds}


def test_der_erfolg_steht_im_katalog():
    group = next(g for g in catalog.ACHIEVEMENT_GROUPS if g["code"] == "lost_but_quick")
    assert group["name"] == "Verirrt, aber flink" and group["category"] == "community"
    assert group["condition_key"] == "loewen_sprung_days" and "loewen_sprung_days" in catalog.COUNTER_KEYS_V2
    assert counters.SIGNAL_RULES[game.SIGNAL]["server"] is True


@pytest.mark.asyncio
async def test_start_gibt_ein_startzeichen_nur_angemeldet(flow):
    flow.act_as(None)
    assert (await flow.post("/api/spiel/loewen-sprung/start")).status_code == 401
    member = await flow.add_user(name="Mila Sprung")
    flow.act_as(member)
    response = await flow.post("/api/spiel/loewen-sprung/start")
    assert response.status_code == 200
    body = response.json()
    assert body["threshold"] == game.THRESHOLD
    assert game.elapsed_seconds(member["id"], body["token"]) is not None


@pytest.mark.asyncio
async def test_plausible_runde_ab_500_vergibt_den_erfolg_einmal(flow):
    member = await flow.add_user(name="Jona Flink")
    flow.act_as(member)
    round_ = honest(40, coins=4)
    assert round_["score"] >= game.THRESHOLD
    first = await flow.post("/api/spiel/loewen-sprung/ende", json={"token": started_ago(member["id"], 42), **round_})
    assert first.status_code == 200, first.text
    assert first.json()["counted"] is True and first.json()["newly_awarded"] >= 1
    assert len(await awards(flow, member["id"])) == 1
    # Noch eine Runde am selben Tag: nichts Neues.
    again = await flow.post("/api/spiel/loewen-sprung/ende", json={"token": started_ago(member["id"], 42), **round_})
    assert again.status_code == 200
    assert again.json() == {"counted": False, "threshold": game.THRESHOLD, "newly_awarded": 0}
    assert len(await awards(flow, member["id"])) == 1


@pytest.mark.asyncio
async def test_unter_der_schwelle_zaehlt_nichts(flow):
    member = await flow.add_user(name="Ida Kurz")
    flow.act_as(member)
    response = await flow.post("/api/spiel/loewen-sprung/ende", json={"token": started_ago(member["id"], 12), **honest(10)})
    assert response.status_code == 200
    assert response.json()["counted"] is False
    assert await flow.db[counters.SIGNALS].find_one({"user_id": member["id"], "name": game.SIGNAL}) is None
    assert await awards(flow, member["id"]) == []


@pytest.mark.asyncio
async def test_unmoegliche_runden_werden_abgelehnt(flow):
    cheat = await flow.add_user(name="Theo Turbo")
    other = await flow.add_user(name="Lea Fremd")
    flow.act_as(cheat)
    cases = [
        # 9999 Punkte nach zehn Sekunden.
        {"token": started_ago(cheat["id"], 10), "score": 9999, "coins": 0, "seconds": 10},
        # Angeblich eine Minute gespielt, das Startzeichen ist aber erst fünf Sekunden alt.
        {"token": started_ago(cheat["id"], 5), **honest(60)},
        # Startzeichen eines anderen Kontos oder ein selbst gebasteltes.
        {"token": started_ago(other["id"], 60), **honest(40, coins=4)},
        {"token": "1700000000000.erfunden", **honest(40, coins=4)},
    ]
    for body in cases:
        response = await flow.post("/api/spiel/loewen-sprung/ende", json=body)
        assert response.status_code == 422, body
    assert await flow.db[counters.SIGNALS].find_one({"user_id": cheat["id"], "name": game.SIGNAL}) is None
    assert await awards(flow, cheat["id"]) == []


@pytest.mark.asyncio
async def test_als_client_signal_unbekannt(flow):
    member = await flow.add_user(name="Nora Direkt")
    flow.act_as(member)
    response = await flow.post("/api/achievements/signals", json={"items": [{"name": game.SIGNAL, "count": 1}]})
    assert response.status_code == 200
    assert response.json()["accepted"] == 0
    assert await awards(flow, member["id"]) == []


@pytest.mark.asyncio
async def test_rate_limit_je_konto(flow, still_rate_limit_clock):
    member = await flow.add_user(name="Paul Oft")
    flow.act_as(member)
    statuses = [(await flow.post("/api/spiel/loewen-sprung/start")).status_code for _ in range(41)]
    assert statuses[:40] == [200] * 40
    assert statuses[40] == 429
