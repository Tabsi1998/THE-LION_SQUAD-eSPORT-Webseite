"""Geheime Erfolge auch vor Admins geheim (#2736): Club-Admin und Superadmin (mit bestätigter Zwei-Faktor-Anmeldung) sehen
im Profil - eigenem wie fremdem -, auf der Erfolge-Seite und in der Spielerliste genau, was ein Mitglied sieht: Geheimes
erst, wenn sie es selbst gefunden haben. Alles sieht nur die Verwaltung (/api/admin/achievements/...). Nicht öffentliche
Gruppen („Intern“) erscheinen im Katalog ebenfalls nur in der Verwaltung. Die Namen der Geheimen kommen aus dem Katalog,
damit der Test keine nennt. Erfundene Personen."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
import badges  # noqa: E402
import achievement_catalog as catalog  # noqa: E402
from achievement_catalog import tier as catalog_tier  # noqa: E402
from services import achievement_visibility as visibility  # noqa: E402

ADMIN_ROLES = ("superadmin", "club_admin")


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


async def secret_catalog(db) -> tuple[list[dict], list[dict]]:
    """Die geheimen Gruppen (nicht negativ, nicht mehr erreichbare ausgenommen) und ihre Stufen - aus dem Katalog."""
    from services import achievement_reach as reach
    groups = [g async for g in db.achievement_groups.find({"hidden": True, "is_negative": {"$ne": True}}, {"_id": 0}).sort("sort_order", 1)
              if not reach.is_retired(g)]
    tiers = [t async for t in db.achievements.find({"group_code": {"$in": [g["code"] for g in groups]}}, {"_id": 0}).sort("rank", 1)]
    return groups, tiers


def secret_words(groups: list[dict], tiers: list[dict], *, except_group: str) -> list[str]:
    """Codes und Namen aller Geheimen außer einer Gruppe - als JSON-Zeichenkette, damit nur genaue Treffer zählen."""
    words = []
    for group in groups:
        if group["code"] != except_group:
            words += [group["code"], group.get("name"), group.get("name_f")]
    for tier in tiers:
        if tier["group_code"] != except_group:
            words += [tier["code"], tier.get("name"), tier.get("name_f")]
    # Ein Name, den auch eine öffentliche Gruppe trägt (seit #2741 „Nachteule“: geheim und „Matches ab 23 Uhr“), verrät nichts.
    public = {g.get(key) for g in catalog.ACHIEVEMENT_GROUPS if g.get("public") and not g.get("hidden") and not g.get("is_negative")
              for key in ("name", "name_f")}
    return [f'"{word}"' for word in words if word and word not in public]


def leaks(text: str, words: list[str]) -> list[str]:
    return [word for word in words if word in text]


async def public_person(flow, *, role: str = "user", name: str) -> dict:
    user = await flow.add_user(role=role, name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"privacy_public_profile": True, "privacy_achievements_public": True}})
    return user


async def setup(flow, role: str):
    """Ein Admin, der genau eine geheime Gruppe gefunden hat, und eine Person, die alle gefunden hat."""
    groups, tiers = await secret_catalog(flow.db)
    assert len(groups) >= 3, "der Katalog braucht mehrere geheime Gruppen"
    found_group = groups[0]["code"]
    found_tier = next(t["code"] for t in tiers if t["group_code"] == found_group)
    admin = await public_person(flow, role=role, name=f"Verwaltung-{role}")
    assert await badges.award_achievement(admin["id"], found_tier)
    finder = await public_person(flow, name="Spuerhund")
    for group in groups:
        first = next(t["code"] for t in tiers if t["group_code"] == group["code"])
        assert await badges.award_achievement(finder["id"], first)
    assert await badges.award_achievement(finder["id"], "matches_won_1")
    visibility.reset_rarity_cache()
    return admin, finder, groups, tiers, found_group, found_tier


def hidden_codes(groups: list[dict]) -> set[str]:
    return {g["code"] for g in groups if g.get("hidden")}


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ADMIN_ROLES)
async def test_admin_sieht_im_eigenen_profil_nur_gefundene_geheime(flow, role):
    admin, _finder, groups, tiers, found_group, found_tier = await setup(flow, role)
    words = secret_words(groups, tiers, except_group=found_group)
    flow.act_as(admin)
    me = (await flow.get("/api/achievements/me")).json()
    assert hidden_codes(me["groups"]) == {found_group}
    assert {key: me["hidden"][key] for key in ("total", "earned")} == {"total": len(groups), "earned": 1}
    # Siegel (#2741): je ungefundener Gruppe nur Tipp und Anteil - die Namen prüft ``leaks`` unten.
    assert len(me["hidden"]["sealed"]) == len(groups) - 1
    assert not leaks((await flow.get("/api/achievements/me")).text, words)
    # Gefundenes steht da - Katalog und Vergaben.
    assert any(a["code"] == found_tier for a in me["awards"])
    for url in ("/api/achievements/me/summary", "/api/achievements/groups", "/api/achievements/groups?mine=true",
                "/api/achievements/groups?category=hidden", "/api/achievements/groups?category=hidden&mine=true",
                "/api/achievements/overview", f"/api/achievements/user/{admin['id']}", f"/api/users/public/{admin['username']}",
                "/api/users/public-list"):
        res = await flow.get(url)
        assert res.status_code == 200, url
        assert not leaks(res.text, words), (url, leaks(res.text, words))
    mine = (await flow.get("/api/achievements/groups?category=hidden&mine=true")).json()
    assert hidden_codes(mine) == {found_group}
    assert hidden_codes((await flow.get("/api/achievements/groups")).json()) == set()
    own_profile = (await flow.get(f"/api/achievements/user/{admin['id']}")).json()
    assert hidden_codes(own_profile["groups"]) == {found_group}


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ADMIN_ROLES)
async def test_fremdes_profil_zeigt_dem_admin_nur_selbst_gefundene_geheime(flow, role):
    admin, finder, groups, tiers, found_group, found_tier = await setup(flow, role)
    words = secret_words(groups, tiers, except_group=found_group)
    flow.act_as(admin)
    foreign = (await flow.get(f"/api/achievements/user/{finder['id']}")).json()
    assert hidden_codes(foreign["groups"]) == {found_group}
    assert {a["code"] for a in foreign["awards"] if a["code"] != "matches_won_1"} == {found_tier}
    # Gezählt wird offen: die Person hat alle gefunden.
    assert foreign["hidden"]["earned"] == len(groups)
    for url in (f"/api/achievements/user/{finder['id']}", f"/api/users/public/{finder['username']}", "/api/users/public-list",
                "/api/achievements/overview"):
        res = await flow.get(url)
        assert res.status_code == 200, url
        assert not leaks(res.text, words), (url, leaks(res.text, words))
    profile = (await flow.get(f"/api/users/public/{finder['username']}")).json()
    assert {b["code"] for b in profile["badges"]} == {found_tier, "matches_won_1"}
    overview = (await flow.get("/api/achievements/overview")).json()
    hidden_rarity = {code for code in overview["rarity"]["groups"] if code in {g["code"] for g in groups}}
    assert hidden_rarity == {found_group}


@pytest.mark.asyncio
async def test_admin_sieht_dasselbe_wie_ein_mitglied_mit_denselben_funden(flow):
    admin, finder, _groups, tiers, found_group, found_tier = await setup(flow, "superadmin")
    member = await public_person(flow, name="Mitglied")
    assert await badges.award_achievement(member["id"], found_tier)
    visibility.reset_rarity_cache()
    # Eigene Regeln, die an der Rolle hängen und nichts mit Geheimem zu tun haben: Gruppen der Leitung (#2339) sieht ganz,
    # wer sie schaffen kann; die Verein-Kategorie fremder Profile sieht das Admin-Team (viewer_sees_club).
    role_bound = {g["code"] async for g in flow.db.achievement_groups.find({"staff_only": True}, {"_id": 0, "code": 1})}
    assert role_bound, "der Katalog hat Gruppen der Leitung"
    role_bound |= {g["code"] async for g in flow.db.achievement_groups.find({}, {"_id": 0, "code": 1, "category": 1, "member_only": 1})
                   if visibility._group_is_member_only(g)}
    seen = {}
    for who in (admin, member):
        flow.act_as(who)
        foreign = (await flow.get(f"/api/achievements/user/{finder['id']}")).json()
        own = (await flow.get("/api/achievements/me")).json()
        seen[who["id"]] = (hidden_codes(foreign["groups"]), hidden_codes(own["groups"]), own["hidden"],
                           sorted(g["code"] for g in own["groups"] if g["code"] not in role_bound),
                           sorted(g["code"] for g in foreign["groups"] if g["code"] not in role_bound))
    assert seen[admin["id"]] == seen[member["id"]]
    assert seen[member["id"]][0] == {found_group}


@pytest.mark.asyncio
async def test_verwaltung_zeigt_weiter_alle(flow):
    admin, finder, groups, tiers, _found_group, _found_tier = await setup(flow, "superadmin")
    flow.act_as(admin)
    listed = {g["code"] for g in (await flow.get("/api/admin/achievements/groups")).json()}
    assert {g["code"] for g in groups} <= listed
    listed_tiers = {t["code"] for t in (await flow.get("/api/admin/achievements/tiers")).json()}
    assert {t["code"] for t in tiers} <= listed_tiers
    awards = (await flow.get(f"/api/admin/achievements/users/{finder['id']}/awards")).json()
    first_tiers = {next(t["code"] for t in tiers if t["group_code"] == g["code"]) for g in groups}
    assert first_tiers <= {row["tier_code"] for row in awards}


@pytest.mark.asyncio
async def test_interne_gruppen_nur_in_der_verwaltung(flow):
    await flow.db.achievement_groups.insert_one({
        "code": "intern_entwurf", "id": "intern_entwurf", "name": "Entwurf Intern", "category": "community", "public": False,
        "hidden": False, "is_special": False, "is_negative": False, "icon": "trophy", "accent_color": "#23AAE1",
        "description": "Noch nicht freigegeben.", "sort_order": 990})
    await flow.db.achievements.insert_one(catalog_tier("intern_entwurf_1", "intern_entwurf", "wood", "Entwurf Intern I", "Noch nicht freigegeben.",
                                                       manual_only=True) | {"id": "intern_entwurf_1"})
    for role in ADMIN_ROLES:
        admin = await public_person(flow, role=role, name=f"Intern-{role}")
        flow.act_as(admin)
        for url in ("/api/achievements/groups", "/api/achievements/groups?mine=true", "/api/achievements/me",
                    f"/api/achievements/user/{admin['id']}"):
            res = await flow.get(url)
            assert res.status_code == 200, url
            assert "intern_entwurf" not in res.text, (role, url)
        assert "intern_entwurf" in {g["code"] for g in (await flow.get("/api/admin/achievements/groups")).json()}


@pytest.mark.asyncio
async def test_known_secrets_kennt_keine_admin_ausnahme(flow):
    admin, _finder, groups, _tiers, found_group, _found_tier = await setup(flow, "superadmin")
    known = await visibility.known_secrets(flow.db, admin)
    assert known is not None, "None hieße: alles - das gibt es nur in der Verwaltung"
    assert {g["code"] for g in groups} & known == {found_group}
    assert await visibility.known_secrets(flow.db, None) == set()
