"""Erfolgsnamen nach der Person („Schneekönig“ / „Schneekönigin“): weibliche Formen im Katalog (``name_f``), die
Einstellung am Konto (automatisch nach dem Geschlecht, männlich, weiblich) und überall, wo der Erfolg einer Person steht,
ihre Form - im allgemeinen Katalog der heutige Name. Die Einstellung selbst steht in keiner fremden Antwort."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
import achievement_catalog as catalog  # noqa: E402
import badges  # noqa: E402
from achievement_catalog.validate import validate_catalog  # noqa: E402
from services import achievement_names as names  # noqa: E402

FIELD = names.FIELD


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        await badges.seed_badges()
        yield instance
    finally:
        await shutdown()


def test_katalog_kennt_die_weiblichen_formen_auch_je_stufe():
    groups = catalog.GROUP_BY_CODE
    tiers = catalog.TIER_BY_CODE
    assert groups["snow_king"]["name_f"] == "Schneekönigin" and tiers["snow_king_1"]["name_f"] == "Schneekönigin I"
    assert tiers["achievements_unlocked_7"]["name_f"] == "Sammlerin VII"
    assert tiers["app_user_3"]["name_f"] == "App-Nutzerin III"
    assert tiers["meetings_2"]["name_f"] == "Versammlungsbesucherin II"
    assert tiers["neg_mute_master"]["name_f"] == "Mute-Meisterin"
    # Sachnamen und Neutrales bleiben ohne.
    assert "name_f" not in groups["win_streak"] and "name_f" not in groups["membership_tenure"]
    # Jede Form gehört zu einer Gruppe, die es gibt - ein Tippfehler im Code fiele sonst still durch.
    assert set(catalog.GROUP_NAMES_F) <= set(groups) and set(catalog.TIER_NAMES_F) <= set(tiers)
    with_f = [g for g in catalog.ACHIEVEMENT_GROUPS if g.get("name_f")]
    assert len(with_f) >= 60
    for group in with_f:
        own = [t for t in catalog.ACHIEVEMENT_TIERS if t["group_code"] == group["code"]]
        assert own and all(t.get("name_f") and t["name_f"] != t["name"] for t in own), group["code"]


# Namen, die wie eine Person enden, aber keine weibliche Form brauchen: Sachen, Neutrales, Englisches.
NO_FEMALE_FORM = {
    "Geheime Patzer", "Marathoner", "Multitalent", "Immer schneller", "Teamgeist", "Live im Turnier", "Kreativgeist",
    "Hundert Prozent", "Dauerbrenner", "Geist", "Rage Quitter", "Null-Achter", "Tilt Master", "Patchday-Opfer",
}
PERSON_ENDING = __import__("re").compile(r"(er|or|ent|ist|ant|eur|ling)$")


def test_jeder_name_wie_eine_person_hat_eine_weibliche_form_oder_steht_bewusst_ohne():
    """Wächter: ein neuer Name wie „Spätzünder“ fällt auf, wenn ihm die weibliche Form fehlt."""
    groups = catalog.GROUP_BY_CODE
    missing = []
    for doc in [*catalog.ACHIEVEMENT_GROUPS, *catalog.ACHIEVEMENT_TIERS]:
        group = groups.get(doc.get("group_code")) if "group_code" in doc else None
        if group and str(doc["name"]).startswith(str(group["name"])):
            continue  # Stufe mit dem Gruppennamen: die Gruppe entscheidet
        if not doc.get("name_f") and PERSON_ENDING.search(str(doc["name"]).split()[-1]) and doc["name"] not in NO_FEMALE_FORM:
            missing.append(doc["name"])
    assert missing == []
    assert catalog.TIER_BY_CODE["neg_late_checkin"]["name_f"] == "Spätzünderin"


@pytest.mark.asyncio
async def test_seed_setzt_und_entfernt_die_weibliche_form_wie_im_katalog(flow):
    db = flow.db
    assert (await db.achievement_groups.find_one({"code": "snow_king"}))["name_f"] == "Schneekönigin"
    assert (await db.achievements.find_one({"code": "snow_king_1"}))["name_f"] == "Schneekönigin I"
    # Eine Form, die der Katalog nicht (mehr) kennt, und eine fehlende - der nächste Start bringt beides in Ordnung.
    await db.achievement_groups.update_one({"code": "win_streak"}, {"$set": {"name_f": "Alte Form"}})
    await db.achievements.update_one({"code": "win_streak_1"}, {"$set": {"name_f": "Alte Form I"}})
    await db.achievements.update_one({"code": "snow_king_1"}, {"$unset": {"name_f": ""}})
    await badges.seed_badges()
    assert "name_f" not in await db.achievement_groups.find_one({"code": "win_streak"}, {"_id": 0})
    assert "name_f" not in await db.achievements.find_one({"code": "win_streak_1"}, {"_id": 0})
    assert (await db.achievements.find_one({"code": "snow_king_1"}))["name_f"] == "Schneekönigin I"


@pytest.mark.asyncio
async def test_weibliche_form_im_admin_bearbeiten_und_eine_fehlende_blockiert_keinen_import(flow):
    from services import achievement_admin
    admin = await flow.add_user(role="superadmin", name="chef")
    flow.act_as(admin)
    # Eine Stufe ohne weibliche Form in einer Gruppe mit einer: nur ein Hinweis, kein Fehler.
    res = await flow.post("/api/admin/achievements/tiers", json={
        "code": "achievements_unlocked_8", "group_code": "achievements_unlocked", "name": "Sammler VIII", "description": "x",
        "how_to": "x", "material": "legendary", "condition_key": "achievements_unlocked", "progress_target": 999})
    assert res.status_code == 200, res.text
    check = await achievement_admin.catalog_check(flow.db)
    assert not [e for e in check["errors"] if e["code"] == "tier_name_f_missing"]
    assert any(w["code"] == "tier_name_f_missing" and w["tier"] == "achievements_unlocked_8" for w in check["warnings"])
    # Ein ganz anderer Import geht durch.
    result = await achievement_admin.import_catalog(flow.db, {"groups": [{"code": "win_streak", "description": "Neue Beschreibung."}], "tiers": []}, admin)
    assert result["applied"] is True, result["check"]["errors"]
    # Die Form lässt sich setzen, säubern und wieder entfernen - an Stufe und Gruppe.
    res = await flow.patch("/api/admin/achievements/tiers/achievements_unlocked_8", json={"name_f": "  Sammlerin   VIII "})
    assert res.status_code == 200 and res.json()["name_f"] == "Sammlerin VIII"
    res = await flow.patch("/api/admin/achievements/tiers/achievements_unlocked_8", json={"name_f": ""})
    assert res.status_code == 200 and "name_f" not in res.json()
    res = await flow.post("/api/admin/achievements/groups", json={"code": "eigene", "name": "Eigener Held", "name_f": "Eigene Heldin"})
    assert res.status_code == 200 and res.json()["name_f"] == "Eigene Heldin"
    res = await flow.patch("/api/admin/achievements/groups/eigene", json={"name_f": None})
    assert res.status_code == 200 and "name_f" not in res.json()
    # Export und Import nehmen die Form mit.
    assert "name_f" in achievement_admin.TIER_FIELDS and "name_f" in achievement_admin.GROUP_FIELDS


def test_pruefung_verlangt_vollstaendige_und_echte_weibliche_formen():
    group = {"code": "g", "name": "Sammler", "name_f": "Sammlerin", "category": "profile", "public": True, "description": "x", "how_to": "x", "art": "a"}
    good = {"code": "g_1", "group_code": "g", "name": "Sammler I", "name_f": "Sammlerin I", "description": "x", "how_to": "x", "points": 5, "manual_only": True}
    assert validate_catalog([group], [good])["errors"] == []
    missing = {**good, "name_f": None}
    report = validate_catalog([group], [missing])
    assert report["errors"] == [] and [w["code"] for w in report["warnings"] if w["code"].startswith("tier_name_f")] == ["tier_name_f_missing"]
    same = {**good, "name_f": "Sammler I"}
    assert [e["code"] for e in validate_catalog([group], [same])["errors"]] == ["name_f_same"]
    empty = {**group, "name_f": " "}
    assert "name_f_empty" in [e["code"] for e in validate_catalog([empty], [good])["errors"]]


def test_welche_form_gilt():
    assert names.form_of(None) == "male"
    # Niemand wird ungefragt umbenannt (Fabian): das Geschlecht allein ändert nichts, nur die eigene Wahl.
    assert names.form_of({"gender": "female"}) == "male"
    assert names.form_of({"gender": "diverse"}) == "male" and names.form_of({"gender": None}) == "male"
    assert names.form_of({"gender": "female", FIELD: "male"}) == "male"
    assert names.form_of({"gender": "male", FIELD: "female"}) == "female"
    # Die Frage kommt nur bei „weiblich“ ohne eigene Wahl.
    assert names.asks_for_form({"gender": "female"}) is True
    assert names.asks_for_form({"gender": "female", FIELD: "male"}) is False and names.asks_for_form({"gender": "female", FIELD: "female"}) is False
    assert names.asks_for_form({"gender": "male"}) is False and names.asks_for_form(None) is False
    assert names.name_for({"name": "Schneekönig I", "name_f": "Schneekönigin I"}, "female") == "Schneekönigin I"
    assert names.name_for({"name": "Siegesserie I"}, "female") == "Siegesserie I", "ohne weibliche Form der heutige Name"


async def queen(flow, **fields) -> dict:
    """Eine Person, die die weibliche Form gewählt hat - Schneekönigin (geheim) und Siegerin (öffentlich)."""
    fields = {FIELD: "female", **fields}
    user = await flow.add_user(name="Flockenfee")
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"gender": "female", "privacy_public_profile": True, "privacy_achievements_public": True, **fields}})
    await badges.award_achievement(user["id"], "snow_king_1")
    await badges.award_achievement(user["id"], "matches_won_1")
    return {**user, "gender": "female", **fields}


def names_in(groups: list[dict], code: str) -> tuple[str, list[str]]:
    group = next(g for g in groups if g["code"] == code)
    return group["name"], [t["name"] for t in group["tiers"]]


@pytest.mark.asyncio
async def test_eigene_und_oeffentliche_erfolge_in_der_form_der_person(flow):
    me = await queen(flow)
    flow.act_as(me)
    mine = (await flow.get("/api/achievements/me")).json()
    assert names_in(mine["groups"], "snow_king") == ("Schneekönigin", ["Schneekönigin I"])
    assert names_in(mine["groups"], "achievements_unlocked")[1][0] == "Sammlerin I", "auch noch nicht erreichte Stufen"
    award = next(a for a in mine["awards"] if a["code"] == "snow_king_1")
    assert award["name"] == "Schneekönigin I" and award["group_name"] == "Schneekönigin"
    assert "name_f" not in award
    # Jemand anderes sieht ihr Profil - mit ihrer Form, ohne ihre Einstellung. Geheimes nur, wer es selbst gefunden hat.
    other = await flow.add_user(name="Besucher")
    flow.act_as(other)
    res = await flow.get(f"/api/achievements/user/{me['id']}")
    assert names_in(res.json()["groups"], "matches_won")[0] == "Siegerin"
    assert FIELD not in res.text and '"gender"' not in res.text
    profile = await flow.get(f"/api/users/public/{me['username']}")
    assert any(b["name"] == "Siegerin I" for b in profile.json()["badges"])
    assert FIELD not in profile.text
    await badges.award_achievement(other["id"], "snow_king_1")
    res = await flow.get(f"/api/achievements/user/{me['id']}")
    assert names_in(res.json()["groups"], "snow_king") == ("Schneekönigin", ["Schneekönigin I"])
    # Der allgemeine Katalog ohne Person bleibt beim heutigen Namen - auch für sie selbst ohne „mine“.
    flow.act_as(me)
    catalog_groups = (await flow.get("/api/achievements/groups", params={"category": "profile"})).json()
    assert names_in(catalog_groups, "achievements_unlocked")[0] == "Sammler"
    own_catalog = (await flow.get("/api/achievements/groups", params={"category": "profile", "mine": "true"})).json()
    assert names_in(own_catalog, "achievements_unlocked")[0] == "Sammlerin"


@pytest.mark.asyncio
async def test_laufband_teilen_und_benachrichtigung_in_der_form_der_person(flow):
    me = await queen(flow)
    recent = (await flow.get("/api/achievements/overview")).json()["recent"]
    mine = next(row for row in recent if row["tier_code"] == "matches_won_1")
    assert mine["name"] == "Siegerin I" and mine["group_name"] == "Siegerin"
    assert FIELD not in str(recent) and "gender" not in mine["user"]
    award_id = (await flow.db.user_achievements.find_one({"user_id": me["id"], "tier_code": "matches_won_1"}))["id"]
    shared = (await flow.get(f"/api/achievements/award/{award_id}")).json()
    assert shared["name"] == "Siegerin I" and FIELD not in shared["user"]
    queued = await flow.db.achievement_outbox.find_one({"user_id": me["id"], "tier_code": "snow_king_1"}, {"_id": 0})
    assert queued["tier_name"] == "Schneekönigin I" and queued["group_name"] == "Schneekönigin"


@pytest.mark.asyncio
async def test_ohne_eigene_wahl_der_heutige_name_und_einmal_die_frage(flow):
    me = await queen(flow, **{FIELD: None})
    await flow.db.users.update_one({"id": me["id"]}, {"$unset": {FIELD: ""}})
    flow.act_as(me)
    mine = (await flow.get("/api/achievements/me")).json()
    assert names_in(mine["groups"], "snow_king") == ("Schneekönig", ["Schneekönig I"]), "niemand wird ungefragt umbenannt"
    assert mine["name_form_hint"] is True
    # Fremde erfahren weder die Frage noch das Geschlecht.
    other = await flow.add_user(name="Besucher")
    flow.act_as(other)
    for url in (f"/api/achievements/user/{me['id']}", f"/api/users/public/{me['username']}", "/api/achievements/overview"):
        text = (await flow.get(url)).text
        assert "name_form_hint" not in text and '"gender"' not in text and FIELD not in text, url
    assert (await flow.get("/api/achievements/me")).json()["name_form_hint"] is False, "Besucher ohne Geschlecht: keine Frage"
    # „Nein danke“ merkt die Wahl: keine Frage mehr, weiter der heutige Name.
    flow.act_as(me)
    res = await flow.patch("/api/users/me", json={FIELD: "male"})
    assert res.status_code == 200 and res.json()[FIELD] == "male", "die eigene Antwort zeigt die Einstellung"
    mine = (await flow.get("/api/achievements/me")).json()
    assert mine["name_form_hint"] is False and names_in(mine["groups"], "snow_king")[0] == "Schneekönig"
    # „Ja“: ab jetzt die weibliche Form.
    assert (await flow.patch("/api/users/me", json={FIELD: "female"})).status_code == 200
    mine = (await flow.get("/api/achievements/me")).json()
    assert mine["name_form_hint"] is False and names_in(mine["groups"], "snow_king") == ("Schneekönigin", ["Schneekönigin I"])
    for wrong in ("auto", "irgendwas"):
        assert (await flow.patch("/api/users/me", json={FIELD: wrong})).status_code == 422
    # Ein Mann mit weiblicher Form - die Einstellung gilt, nicht das Geschlecht.
    kumpel = await flow.add_user(name="Kumpel")
    await flow.db.users.update_one({"id": kumpel["id"]}, {"$set": {"gender": "male", FIELD: "female"}})
    assert await names.form_for(flow.db, kumpel["id"]) == "female"


def test_die_einstellung_faellt_beim_loeschen_des_kontos_weg():
    from services.account_erasure import profile_fields_to_clear
    assert FIELD in profile_fields_to_clear()
