"""Stufen-Gruppen im Fortschritt (services/achievement_stages.py): „App-Nutzer II – 30 Tage mit der App“ zeigte „0/2“ und
III „0/3“ - die Stufen-Nummer statt der Tage. Jetzt stehen Tage mit der App bzw. Discord-Server des Vereins da, in der
Antwort für Website und App gleich."""
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
import badges  # noqa: E402
from services import achievement_stages as stages  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        await badges.seed_badges()
        yield instance
    finally:
        await shutdown()


async def app_days(db, user_id: str, days: int) -> None:
    start = datetime(2026, 8, 1, 10, 0, tzinfo=timezone.utc)
    await db.refresh_tokens.insert_many([
        {"id": f"rt-{index}", "jti": f"jti-{index}", "user_id": user_id, "client": "mobile", "created_at": start + timedelta(days=index)}
        for index in range(days)
    ])


async def progress_of(flow, group_code: str) -> dict[str, tuple[int, int]]:
    data = (await flow.get("/api/achievements/me")).json()
    group = next(g for g in data["groups"] if g["code"] == group_code)
    return {tier["code"]: (tier["current"], tier["target"]) for tier in group["tiers"]}


@pytest.mark.asyncio
async def test_app_nutzer_zeigt_tage_statt_stufennummer(flow):
    me = await flow.add_user(name="Appnutzerin")
    flow.act_as(me)
    assert await progress_of(flow, "app_user") == {"app_user_1": (0, 1), "app_user_2": (0, 30), "app_user_3": (0, 30)}
    await app_days(flow.db, me["id"], 12)
    await flow.db.user_achievement_stats.delete_many({})
    assert await progress_of(flow, "app_user") == {"app_user_1": (1, 1), "app_user_2": (12, 30), "app_user_3": (12, 30)}


@pytest.mark.asyncio
async def test_app_nutzer_drei_braucht_push_fuer_den_letzten_schritt(flow):
    me = await flow.add_user(name="Dauernutzerin")
    flow.act_as(me)
    await app_days(flow.db, me["id"], 31)
    assert (await progress_of(flow, "app_user"))["app_user_3"] == (29, 30), "ohne Push fehlt der letzte Schritt"
    await flow.db.mobile_push_tokens.insert_one({"token": "ExponentPushToken[x]", "user_id": me["id"], "enabled": True})
    await flow.db.user_achievement_stats.delete_many({})
    assert (await progress_of(flow, "app_user"))["app_user_3"] == (30, 30)


@pytest.mark.asyncio
async def test_ueberall_dabei_zeigt_server_statt_stufennummer(flow):
    me = await flow.add_user(name="Discordlerin")
    flow.act_as(me)
    await flow.db.discord_guilds.insert_many([{"guild_id": f"g{index}", "enabled": True} for index in range(1, 5)]
                                             + [{"guild_id": "alt", "enabled": True, "left_at": "2026-01-01T00:00:00+00:00"}])
    await flow.db.platform_links.insert_one({"id": "dl", "user_id": me["id"], "platform": "discord", "external_id": "d-1"})
    await flow.db.discord_memberships.insert_one({"user_id": me["id"], "guild_id": "g1", "member": True, "discord_id": "d-1"})
    # Vier eingeschaltete Server (der verlassene zählt nicht): einer, die Hälfte (2), alle (4).
    assert await progress_of(flow, "discord_servers") == {"discord_servers_1": (1, 1), "discord_servers_2": (1, 2), "discord_servers_3": (1, 4)}


def test_andere_stufen_behalten_ihr_ziel():
    assert stages.tier_progress({"condition_key": "matches_played", "progress_target": 5}, {"matches_played": 3}) is None
