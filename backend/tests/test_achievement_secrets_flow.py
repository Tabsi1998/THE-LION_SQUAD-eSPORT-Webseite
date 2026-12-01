"""Geheime Erfolge bleiben geheim: Codes, Namen und Hinweise ungefundener geheimer Erfolge stehen in keiner Antwort an
Personen, die sie nicht gefunden haben - anonym und angemeldet, auf der Erfolge-Seite, im Profil, in der Spielerliste und
auf Teilen-Seiten. Wer einen gefunden hat, sieht ihn - auch Admins nur so (#2736); alle zeigt nur die Verwaltung.
Gezählt wird offen („x von y gefunden“)."""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
import badges  # noqa: E402
from services import achievement_visibility as visibility  # noqa: E402

FOUND = ["lion_tamer_1", "snow_king_1", "konami_1", "lost_1", "explorer_1"]
# Namen, Hinweise und Codes der Geheimen oben - nichts davon darf bei Unwissenden ankommen.
SECRETS = ["Löwenbändiger", "Konami", "Verlaufen", "Entdecker", "Schneekönig", "zwanzigmal", "Tastenfolge",
           "lion_tamer", "snow_king", "konami", "explorer"]
# Wer selbst nur den Schneekönig gefunden hat, sieht ihn - die anderen nicht.
NOT_SNOW = [s for s in SECRETS if s not in ("Schneekönig", "snow_king")]


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        await badges.seed_badges()
        visibility.reset_rarity_cache()
        yield instance
    finally:
        visibility.reset_rarity_cache()
        await shutdown()


async def finder(flow) -> dict:
    """Eine Person mit öffentlichem Profil, die fünf Geheime gefunden hat - und einen öffentlichen Erfolg."""
    user = await flow.add_user(name="Spuerhund")
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"privacy_public_profile": True, "privacy_achievements_public": True}})
    for code in FOUND + ["matches_won_1"]:
        assert await badges.award_achievement(user["id"], code)
    visibility.reset_rarity_cache()
    return user


def leaks(text: str, words: list[str]) -> list[str]:
    return [word for word in words if word in text]


@pytest.mark.asyncio
async def test_ungefundene_geheime_stehen_in_keiner_antwort(flow):
    found = await finder(flow)
    award_id = (await flow.db.user_achievements.find_one({"user_id": found["id"], "tier_code": "lion_tamer_1"}))["id"]
    curious = await flow.add_user(name="Neugierig")
    urls = ["/api/achievements/groups", "/api/achievements/groups?category=hidden", "/api/achievements/overview",
            f"/api/achievements/user/{found['id']}", f"/api/users/public/{found['username']}", "/api/users/public-list"]
    for who in (None, curious):
        flow.act_as(who)
        for url in urls + (["/api/achievements/me", "/api/achievements/me/summary", "/api/achievements/groups?mine=true"] if who else []):
            res = await flow.get(url)
            assert res.status_code == 200, url
            assert not leaks(res.text, SECRETS), (bool(who), url, leaks(res.text, SECRETS))
        # Geheimes hat keine Teilen-Seite und keine Teilen-Karte.
        assert (await flow.get(f"/api/achievements/award/{award_id}")).status_code == 404
        assert (await flow.get(f"/api/achievements/share/{award_id}.png")).status_code == 404
    # Gezählt wird offen: im Profil alle sechs Erfolge, in der Spielerliste der öffentliche als Top-Erfolg.
    flow.act_as(None)
    profile = (await flow.get(f"/api/users/public/{found['username']}")).json()
    assert profile["stats"]["badges"] == 6 and [b["code"] for b in profile["badges"]] == ["matches_won_1"]
    listed = next(row for row in (await flow.get("/api/users/public-list")).json() if row["id"] == found["id"])
    assert listed["achievements_count"] == 6 and listed["top_achievement"]["code"] == "matches_won_1"
    foreign = (await flow.get(f"/api/achievements/user/{found['id']}")).json()
    assert foreign["hidden"]["earned"] == 5


@pytest.mark.asyncio
async def test_wer_ihn_gefunden_hat_sieht_ihn(flow):
    found = await finder(flow)
    other = await flow.add_user(name="Schneefan")
    assert await badges.award_achievement(other["id"], "snow_king_1")
    visibility.reset_rarity_cache()
    flow.act_as(other)
    for url in (f"/api/achievements/user/{found['id']}", f"/api/users/public/{found['username']}", "/api/achievements/overview"):
        res = await flow.get(url)
        assert "snow_king" in res.text or "Schneekönig" in res.text, url
        assert not leaks(res.text, NOT_SNOW), (url, leaks(res.text, NOT_SNOW))
    # Die Person selbst sieht ihre Funde überall - auch im Laufband und in der Seltenheit.
    flow.act_as(found)
    overview = (await flow.get("/api/achievements/overview")).json()
    assert "lion_tamer" in overview["rarity"]["groups"] and "lion_tamer_1" in overview["rarity"]["tiers"]
    assert any(row["tier_code"] == "lion_tamer_1" for row in overview["recent"])
    # Admins sehen auf Erfolge-Seite und Profil nur ihre eigenen Funde (#2736) - alles zeigt nur die Verwaltung.
    flow.act_as(await flow.add_user(role="superadmin", name="Verwaltung"))
    overview = (await flow.get("/api/achievements/overview")).json()
    assert "konami" not in overview["rarity"]["groups"]
    assert "lion_tamer" not in {g["code"] for g in (await flow.get(f"/api/achievements/user/{found['id']}")).json()["groups"]}
    assert {"konami", "lion_tamer"} <= {g["code"] for g in (await flow.get("/api/admin/achievements/groups")).json()}


@pytest.mark.asyncio
async def test_erfolg_der_woche_ist_nie_geheim(flow):
    found = await finder(flow)
    start, end, key = visibility.week_window()
    inside = (start + timedelta(hours=1)).isoformat()
    await flow.db.user_achievements.update_many({"user_id": found["id"]}, {"$set": {"earned_at": inside}})
    visibility.reset_rarity_cache()
    week = await visibility.achievement_of_week(flow.db, force=True)
    assert week["award"]["tier_code"] == "matches_won_1", "der seltenere geheime Fund ist kein Erfolg der Woche"
    # Eine früher abgelegte geheime Wahl sehen nur, wer sie gefunden hat.
    await flow.db.settings.update_one({"id": visibility.WEEK_SETTING_ID}, {"$set": {"week_key": key, "award": {
        "tier_code": "lion_tamer_1", "group_code": "lion_tamer", "name": "Löwenbändiger I", "description": "Das Logo zwanzigmal angeklickt."}}})
    flow.act_as(None)
    assert (await flow.get("/api/achievements/overview")).json()["week"]["award"] is None
    flow.act_as(found)
    assert (await flow.get("/api/achievements/overview")).json()["week"]["award"]["tier_code"] == "lion_tamer_1"
