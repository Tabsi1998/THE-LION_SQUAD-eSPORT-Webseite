"""Erfolge neu, Stufe 3, Teil A (#2741): Katalog, Tipp beim Siegel, neue Erfolge und die Datenschutz-Regel für ungefundene
Geheime.

- Katalog: einstufige Gruppen ohne „ I“, Negativ- und Fun-Stufen mit 0 Punkten, Gründungsmitglied legendär, Nachteule und
  Jahressieger neu, jede geheime Gruppe mit Tipp, die Texte passend zu den Zählern.
- Prüfung: ein Tipp mit Namen oder Code ist ein Fehler, eine geheime Gruppe ohne Tipp eine Warnung, Negativ mit Punkten ein
  Fehler.
- Siegel: Mitglied und Admin bekommen je ungefundener Gruppe nur Tipp und Finder-Anteil - in keiner Antwort Name, Code oder
  Beschreibung eines ungefundenen Geheimen.
- Verwaltung: Tipp pflegen (mit Prüfung), der Seed überschreibt eine gepflegte Fassung nicht, Export und Import tragen ihn.
- Wächter: jede geheime und legendäre Gruppe hat im Web eine eigene Szene (scenes/sceneCodes.json).

Namen der Geheimen kommen aus dem Katalog, damit der Test keine nennt. Erfundene Personen."""
import json
import pathlib
import sys
from datetime import datetime, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
import achievement_catalog as catalog  # noqa: E402
import badges  # noqa: E402
from achievement_catalog.validate import hint_problem, validate_catalog  # noqa: E402
from services import achievement_counters as counters  # noqa: E402
from services import achievement_visibility as visibility  # noqa: E402

SCENES = pathlib.Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "achievements" / "scenes"
SCENE_CODES = SCENES / "sceneCodes.json"
SCENE_SETS = SCENES / "sets"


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


def _groups() -> dict[str, dict]:
    return {g["code"]: g for g in catalog.ACHIEVEMENT_GROUPS}


def _tiers_of(code: str) -> list[dict]:
    return [t for t in catalog.ACHIEVEMENT_TIERS if t["group_code"] == code]


# ------------------------------------------------------------------ Katalog

def test_einstufige_gruppen_heissen_wie_die_gruppe():
    groups = _groups()
    checked = 0
    for code, group in groups.items():
        if group.get("catalog") not in {"A", "B", "C", "D", "E", "F", "G", "H", "I"}:
            continue
        tiers = _tiers_of(code)
        if len(tiers) == 1:
            checked += 1
            assert tiers[0]["name"] == group["name"], (code, tiers[0]["name"])
            if group.get("name_f"):
                assert tiers[0]["name_f"] == group["name_f"], code
        elif len(tiers) > 1:
            assert tiers[0]["name"].endswith(" I"), code
    assert checked >= 40


def test_negativ_und_fun_bringen_keine_punkte():
    negative = {code for code, g in _groups().items() if g.get("is_negative")}
    tiers = [t for t in catalog.ACHIEVEMENT_TIERS if t["group_code"] in negative]
    assert len(tiers) >= 50
    assert {t["points"] for t in tiers} == {0}
    assert {t["group_code"] for t in tiers} >= {"neg_fun", "neg_secret_fun"}


def test_gruendungsmitglied_ist_legendaer_besonders_fuer_alle_und_bleibt_unerreichbar():
    group = _groups()["founding_member"]
    (tier,) = _tiers_of("founding_member")
    assert tier["material"] == "legendary" and tier["points"] == catalog.material_points("legendary")
    assert group.get("retired") and group.get("retired_reason")
    # Fabian 02.12.2026: in „Besonders“ und für alle sichtbar - nicht mehr nur für Mitglieder.
    assert group["category"] == "special" and group["member_only"] is False and tier["member_only"] is False


def test_neue_erfolge_eulenstunde_und_jahressieger():
    groups = _groups()
    owl, champ = groups["night_owl"], groups["year_champion"]
    # Fabian 02.12.2026: „Eulenstunde“ - die öffentliche „Nachteule“ (Matches ab 23 Uhr) bleibt, kein Name doppelt.
    assert owl["category"] == "hidden" and owl["name"] == "Eulenstunde"
    assert owl["hint"] == "Manche Erfolge gibt es nur, wenn andere schlafen."
    assert groups["night_owl_match"]["name"] == "Nachteule"
    names = [g["name"] for g in catalog.ACHIEVEMENT_GROUPS if not g.get("is_negative")]
    assert names.count("Nachteule") == 1 and names.count("Eulenstunde") == 1
    assert "auch eine frühere" in champ["how_to"] and "beim Abschluss" not in champ["how_to"]
    (owl_tier,) = _tiers_of("night_owl")
    assert owl_tier["material"] == "hidden" and owl_tier["condition_key"] == "night_owl_matches"
    assert champ["category"] == "special" and champ["name_f"] == "Jahressiegerin"
    (champ_tier,) = _tiers_of("year_champion")
    assert champ_tier["material"] == "legendary" and champ_tier["condition_key"] == "season_wins" and champ_tier["progress_target"] == 1
    assert champ_tier["name_f"] == "Jahressiegerin"
    assert "night_owl_matches" in catalog.COUNTER_KEYS_V2


def test_jede_geheime_gruppe_hat_einen_tipp_der_nichts_verraet():
    secret = [g for g in catalog.ACHIEVEMENT_GROUPS if g.get("category") == "hidden"]
    assert len(secret) == 15
    for group in secret:
        assert group.get("hint"), group["code"]
        assert hint_problem(group, group["hint"]) is None, group["code"]
        assert len(group["hint"]) <= 200


def test_texte_passen_zu_den_zaehlern():
    groups = _groups()
    assert "22 und 6 Uhr" in groups["night_shift"]["how_to"]
    assert "Saison" not in groups["first_egg"]["description"]
    assert "alle Winter" in groups["snow_king"]["how_to"]
    assert "Anfang" in groups["sprinter"]["hint"]


def test_der_code_katalog_besteht_die_pruefung():
    report = validate_catalog(catalog.ACHIEVEMENT_GROUPS, catalog.ACHIEVEMENT_TIERS, catalog.CONDITION_KEY_STATUS)
    assert report["errors"] == [], report["errors"][:5]
    assert not [w for w in report["warnings"] if w["code"] == "group_hint_missing"]


def test_pruefung_tipp_punkte():
    group = {"code": "geheim_probe", "name": "Probe-Fund", "name_f": "Probe-Finderin", "category": "hidden", "hidden": True, "public": True,
             "description": "x", "how_to": "x", "art": "secret"}
    tier = {"code": "geheim_probe_1", "group_code": "geheim_probe", "name": "Probe-Fund", "material": "hidden", "rank": 9, "points": 40,
            "description": "x", "how_to": "x", "manual_only": True}
    ok = validate_catalog([{**group, "hint": "Schau genau hin."}], [tier])
    assert ok["errors"] == []
    codes = lambda report: {f["code"] for f in report["errors"]} | {f["code"] for f in report["warnings"]}  # noqa: E731
    assert "group_hint_missing" in codes(validate_catalog([group], [tier]))
    for leak in ("Hier wartet der probe-fund.", "Für jede Probe-Finderin.", "Code geheim_probe."):
        assert "group_hint_reveals" in {f["code"] for f in validate_catalog([{**group, "hint": leak}], [tier])["errors"]}, leak
    assert "group_hint_reveals" in {f["code"] for f in validate_catalog([{**group, "hint": "x" * 201}], [tier])["errors"]}
    negative = {"code": "neg_probe", "name": "Patzer", "category": "negative", "is_negative": True, "public": False}
    neg_tier = {"code": "neg_probe_1", "group_code": "neg_probe", "name": "Patzer", "material": "bronze", "rank": 3, "points": 5, "manual_only": True}
    assert "tier_points_negative" in {f["code"] for f in validate_catalog([negative], [neg_tier])["errors"]}
    assert validate_catalog([negative], [{**neg_tier, "points": 0}])["errors"] == []


# ------------------------------------------------------------------ Wächter: Szenen im Web

def test_jede_geheime_und_legendaere_gruppe_hat_eine_neutrale_szene():
    """Je geheimer und legendärer Gruppe eine neutrale Kennung (``scene_id``) und im Web genau eine Datei dazu - die Datei
    heißt nach der Kennung, nie nach Code oder Name. sceneCodes.json liest nur dieser Test (und Vitest)."""
    codes = json.loads(SCENE_CODES.read_text(encoding="utf-8"))
    groups = _groups()
    secret = {g["code"] for g in catalog.ACHIEVEMENT_GROUPS if g.get("category") == "hidden"}
    legendary = {t["group_code"] for t in catalog.ACHIEVEMENT_TIERS if t.get("material") == "legendary" and groups[t["group_code"]].get("catalog") == "D"}
    assert set(codes["secret"]) == secret and len(secret) == 15
    assert set(codes["legendary"]) == legendary and len(legendary) == 18
    ids = {**codes["secret"], **codes["legendary"]}
    assert {code: groups[code]["scene_id"] for code in ids} == ids
    assert len(set(ids.values())) == len(ids)
    files = {path.stem for path in SCENE_SETS.glob("*.jsx")}
    # Dazu die Blechplaketten der Negativ- und Fun-Stufen (Teil B, eigener Wächter unten).
    assert files == set(ids.values()) | set(codes["negative"].values())
    for code, scene_id in ids.items():
        assert code.replace("_", "") not in scene_id and code not in scene_id, code
        text = (SCENE_SETS / f"{scene_id}.jsx").read_text(encoding="utf-8")
        assert (f'kind: "{"secret" if code in secret else "legendary"}"') in text, code
    # Keine andere Gruppe trägt eine Szene.
    assert {g["code"] for g in catalog.ACHIEVEMENT_GROUPS if g.get("scene_id")} == set(ids)


# ------------------------------------------------------------------ Teil B: Blechplaketten

def _negative_tiers() -> list[dict]:
    negative = {g["code"] for g in catalog.ACHIEVEMENT_GROUPS if g.get("is_negative")}
    return [t for t in catalog.ACHIEVEMENT_TIERS if t["group_code"] in negative]


def test_jede_negativ_stufe_hat_eine_eigene_plakette():
    """Teil B (#2741): jede der 50 Negativ- und Fun-Stufen trägt ihre eigene neutrale Kennung - an der Stufe, nicht an der
    Gruppe - und im Web genau eine Datei der Art „negative“. Kennungen kommen nie doppelt vor, auch nicht mit Geheim und
    Legendär, und verraten weder Code noch Namen."""
    codes = json.loads(SCENE_CODES.read_text(encoding="utf-8"))
    tiers = _negative_tiers()
    assert len(tiers) == 50
    assert {t["code"]: t.get("scene_id") for t in tiers} == codes["negative"] == catalog.NEGATIVE_SCENE_IDS
    ids = list(codes["negative"].values())
    assert len(set(ids)) == 50
    assert not set(ids) & (set(codes["secret"].values()) | set(codes["legendary"].values()))
    for code, scene_id in codes["negative"].items():
        assert code.replace("neg_", "").replace("_", "") not in scene_id, code
        text = (SCENE_SETS / f"{scene_id}.jsx").read_text(encoding="utf-8")
        assert 'kind: "negative"' in text, code
        assert f'"{code}"' not in text, code
    # Die Kennung hängt an der Stufe - keine Negativ-Gruppe trägt eine.
    assert not [g["code"] for g in catalog.ACHIEVEMENT_GROUPS if g.get("is_negative") and g.get("scene_id")]
    assert set(catalog.SECRET_NEGATIVE_GROUPS) == {"neg_fun", "neg_secret_fun"}


def test_scene_of_nimmt_erst_die_stufe_dann_die_gruppe():
    assert badges.scene_of({"scene_id": "s111111"}, {"scene_id": "s222222"}) == "s111111"
    assert badges.scene_of({}, {"scene_id": "s222222"}) == "s222222"
    assert badges.scene_of(None, None) is None
    assert badges.material_fields({"code": "x", "level": 1, "scene_id": "s111111"}, {"code": "g"})["scene_id"] == "s111111"
    assert "scene_id" not in badges.material_fields({"code": "x", "level": 1}, {"code": "g"})


@pytest.mark.asyncio
async def test_plakette_kommt_nur_mit_der_vergebenen_stufe(flow):
    """Die Kennung einer Plakette kommt mit der vergebenen Stufe - und die ist wie bisher für alle sichtbar, die das Profil
    sehen dürfen, auch auf fremden Profilen samt Szene (Fabian, 02.12.2026). Vor der Vergabe steht sie nirgends (außer in der
    Verwaltung): Die geheimen Fun-Awards und Patzer folgen damit der Geheim-Regel - keine Kennung vor dem Fund."""
    owner = await _public_person(flow, name="Pechvogel")
    other = await _public_person(flow, name="Zuschauerin")
    ids = catalog.NEGATIVE_SCENE_IDS
    for code in ("neg_ping_panic", "neg_afk"):
        assert await badges.award_achievement(owner["id"], code)
    unseen = [scene for code, scene in ids.items() if code not in {"neg_ping_panic", "neg_afk"}]
    for viewer in (owner, other):
        flow.act_as(viewer)
        for url in ("/api/achievements/me", "/api/achievements/overview", f"/api/achievements/user/{owner['id']}", "/api/achievements/groups",
                    "/api/achievements/me/summary", f"/api/users/public/{owner['username']}", "/api/users/public-list"):
            res = await flow.get(url)
            assert res.status_code == 200, url
            assert not [s for s in unseen if s in res.text], (url, "Kennung einer nicht vergebenen Plakette")
    flow.act_as(other)
    assert ids["neg_ping_panic"] not in (await flow.get("/api/achievements/me")).text
    # Auf dem fremden Profil: die vergebenen Plaketten samt Szene, für alle sichtbar.
    foreign = (await flow.get(f"/api/achievements/user/{owner['id']}")).json()
    foreign_tiers = {t["code"]: t for g in foreign["groups"] for t in g["tiers"]}
    assert foreign_tiers["neg_ping_panic"]["scene_id"] == ids["neg_ping_panic"]
    assert foreign_tiers["neg_afk"]["scene_id"] == ids["neg_afk"]
    flow.act_as(owner)
    me = (await flow.get("/api/achievements/me")).json()
    tiers = {t["code"]: t for g in me["groups"] for t in g["tiers"]}
    assert tiers["neg_ping_panic"]["scene_id"] == ids["neg_ping_panic"]
    assert tiers["neg_afk"]["scene_id"] == ids["neg_afk"]
    assert tiers["neg_afk"]["points"] == 0
    awards = {a["code"]: a for a in me["awards"]}
    assert awards["neg_ping_panic"]["scene_id"] == ids["neg_ping_panic"]
    # Die Verwaltung sieht jede Vergabe mit ihrer Plakette.
    admin = await flow.add_user(role="superadmin", name="Vorfallpflege")
    flow.act_as(admin)
    rows = {r["tier_code"]: r for r in (await flow.get("/api/admin/achievements/negative/awards")).json()}
    assert rows["neg_ping_panic"]["scene_id"] == ids["neg_ping_panic"] and rows["neg_afk"]["scene_id"] == ids["neg_afk"]
    tiers = {t["code"]: t for t in (await flow.get("/api/admin/achievements/tiers")).json()}
    assert all(tiers[code]["scene_id"] == scene for code, scene in ids.items())


@pytest.mark.asyncio
async def test_kachel_traegt_szene_und_band_der_letzten_vergabe(flow):
    """Nachprüfung #2741: die Dashboard-Kachel zeigt die letzte Vergabe mit Wappen bzw. Szene - dafür trägt sie die Kennung."""
    person = await _public_person(flow, name="Kachelblick")
    assert await badges.award_achievement(person["id"], "ehrenloewe_1")
    flow.act_as(person)
    summary = (await flow.get("/api/achievements/me/summary")).json()
    last = summary["last_award"]
    assert last["code"] == "ehrenloewe_1" and last["scene_id"] == _groups()["ehrenloewe"]["scene_id"]


# ------------------------------------------------------------------ Zähler und Auslöser

def _match(mid: str, when: str, mine: str = "r1", theirs: str = "r-ot") -> dict:
    return {"id": mid, "tournament_id": "t1", "status": "completed", "stage_number": 1, "round": 1, "order": 1,
            "completed_at": when, "updated_at": when,
            "slots": [{"slot": 1, "registration_id": mine}, {"slot": 2, "registration_id": theirs}],
            "results": [{"registration_id": mine, "rank": 1, "score": 2}, {"registration_id": theirs, "rank": 2, "score": 1}]}


@pytest.mark.asyncio
async def test_nachteule_zaehlt_matches_zwischen_zwei_und_vier_uhr_wien(flow):
    me = await flow.add_user(name="Mondschein")
    other = await flow.add_user(name="Gegenueber")
    await flow.db.tournaments.insert_one({"id": "t1", "slug": "t1", "title": "Eins", "status": "completed", "game_id": "g1"})
    await flow.db.tournament_registrations.insert_many([
        {"id": "r1", "tournament_id": "t1", "user_id": me["id"], "status": "approved"},
        {"id": "r-ot", "tournament_id": "t1", "user_id": other["id"], "status": "approved"},
    ])
    await flow.db.matches_v2.insert_many([
        _match("vorher", "2026-11-10T00:59:00+00:00"),   # 01:59 Wien - zu früh
        _match("treffer", "2026-11-10T01:30:00+00:00"),  # 02:30 Wien
        _match("grenze", "2026-11-10T02:59:00+00:00"),   # 03:59 Wien
        _match("danach", "2026-11-10T03:00:00+00:00"),   # 04:00 Wien - zu spät
        _match("sommer", "2026-07-10T01:30:00+00:00"),   # 03:30 Wien (Sommerzeit)
    ])
    assert (await counters.compute(me["id"], {"night_owl_matches"}))["night_owl_matches"] == 3
    await badges.evaluate_user_progress(me["id"])
    assert await flow.db.user_achievements.find_one({"user_id": me["id"], "tier_code": "night_owl_1"})


@pytest.mark.asyncio
async def test_jahressieger_kommt_mit_platz_eins_der_jahreswertung(flow):
    winner = await flow.add_user(name="Jahresbeste")
    second = await flow.add_user(name="Knapp-dahinter")
    await flow.db.season_standings.insert_many([
        {"season_id": "jahr-2026", "user_id": winner["id"], "rank": 1, "points": 318},
        {"season_id": "jahr-2026", "user_id": second["id"], "rank": 2, "points": 290},
    ])
    for person in (winner, second):
        await badges.evaluate_user_progress(person["id"], ["season"])
    assert await flow.db.user_achievements.find_one({"user_id": winner["id"], "tier_code": "year_champion_1"})
    assert not await flow.db.user_achievements.find_one({"user_id": second["id"], "tier_code": "year_champion_1"})


# ------------------------------------------------------------------ Siegel und Datenschutz

async def _secret_catalog(db):
    from services import achievement_reach as reach
    groups = [g async for g in db.achievement_groups.find({"hidden": True, "is_negative": {"$ne": True}}, {"_id": 0}).sort("sort_order", 1)
              if not reach.is_retired(g)]
    tiers = [t async for t in db.achievements.find({"group_code": {"$in": [g["code"] for g in groups]}}, {"_id": 0})]
    return groups, tiers


def _words(groups, tiers, *, except_group: str | None) -> list[str]:
    """Codes, Namen und Beschreibungen aller Geheimen außer einer - als JSON-Zeichenkette, damit nur genaue Treffer zählen."""
    words = []
    for group in groups:
        if group["code"] != except_group:
            words += [group["code"], group.get("name"), group.get("name_f"), group.get("description"), group.get("how_to")]
    for tier in tiers:
        if tier["group_code"] != except_group:
            words += [tier["code"], tier.get("name"), tier.get("name_f"), tier.get("description")]
    # „Gefunden.“ steht an jeder geheimen Stufe - das verrät nichts und steht auch an der gefundenen.
    return sorted({f'"{word}"' for word in words if word and word != "Gefunden."})


async def _public_person(flow, *, role: str = "user", name: str) -> dict:
    user = await flow.add_user(role=role, name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"privacy_public_profile": True, "privacy_achievements_public": True}})
    return user


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["user", "club_admin", "superadmin"])
async def test_siegel_zeigen_nur_tipp_und_anteil(flow, role):
    groups, tiers = await _secret_catalog(flow.db)
    found_group = groups[0]["code"]
    found_tier = next(t["code"] for t in tiers if t["group_code"] == found_group)
    viewer = await _public_person(flow, role=role, name=f"Blick-{role}")
    assert await badges.award_achievement(viewer["id"], found_tier)
    # Eine zweite Person hat alles gefunden - so haben die Siegel einen Anteil über null.
    finder = await _public_person(flow, name="Spurenleser")
    for group in groups:
        assert await badges.award_achievement(finder["id"], next(t["code"] for t in tiers if t["group_code"] == group["code"]))
    visibility.reset_rarity_cache()
    words = _words(groups, tiers, except_group=found_group)
    flow.act_as(viewer)
    hints = {g["hint"] for g in groups if g["code"] != found_group}
    for url in ("/api/achievements/me", "/api/achievements/overview", f"/api/achievements/user/{viewer['id']}"):
        res = await flow.get(url)
        assert res.status_code == 200, url
        assert not [w for w in words if w in res.text], (url, [w for w in words if w in res.text][:3])
        hidden = res.json()["hidden"]
        assert hidden["total"] == len(groups) and hidden["earned"] == 1, url
        assert len(hidden["sealed"]) == len(groups) - 1, url
        assert {row["hint"] for row in hidden["sealed"]} == hints, url
        for row in hidden["sealed"]:
            assert set(row) == {"hint", "found_percent"}, row
            assert 0 < row["found_percent"] <= 100
    # Neutrale Szenen-Kennung (#2741): die der gefundenen Gruppe steht da, die der ungefundenen nirgends.
    found_scene = next(g["scene_id"] for g in groups if g["code"] == found_group)
    other_scenes = [g["scene_id"] for g in groups if g["code"] != found_group]
    for url in ("/api/achievements/me", "/api/achievements/overview", f"/api/achievements/user/{viewer['id']}", f"/api/achievements/user/{finder['id']}",
                "/api/achievements/groups", "/api/achievements/groups?category=hidden&mine=true", "/api/achievements/me/summary",
                f"/api/users/public/{finder['username']}", "/api/users/public-list"):
        res = await flow.get(url)
        assert res.status_code == 200, url
        assert not [w for w in words if w in res.text], (url, [w for w in words if w in res.text][:3])
        assert not [s for s in other_scenes if s in res.text], (url, "fremde Szenen-Kennung")
    me = (await flow.get("/api/achievements/me")).json()
    found = next(g for g in me["groups"] if g["code"] == found_group)
    assert found["scene_id"] == found_scene and found["tiers"][0]["scene_id"] == found_scene
    assert next(a for a in me["awards"] if a["code"] == found_tier)["scene_id"] == found_scene


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["user", "superadmin"])
async def test_fremdes_profil_zeigt_nur_die_zahl_ohne_siegel_und_tipps(flow, role):
    """Fabian 02.12.2026: Siegel mit Tipp und Anteil gibt es nur für die eigene Person - fremde Profile zeigen nur
    „x von y gefunden“, auch für Admins. Wer nicht angemeldet ist, sieht ebenfalls keine Siegel."""
    groups, _tiers = await _secret_catalog(flow.db)
    owner = await _public_person(flow, name="Profilinhaberin")
    viewer = await _public_person(flow, role=role, name=f"Gast-{role}")
    hints = [g["hint"] for g in groups]
    flow.act_as(viewer)
    res = await flow.get(f"/api/achievements/user/{owner['id']}")
    assert res.status_code == 200
    assert res.json()["hidden"] == {"total": len(groups), "earned": 0}
    assert not [h for h in hints if h in res.text]
    own = (await flow.get(f"/api/achievements/user/{viewer['id']}")).json()
    assert len(own["hidden"]["sealed"]) == len(groups)
    flow.act_as(None)
    for url in (f"/api/achievements/user/{owner['id']}", "/api/achievements/overview"):
        res = await flow.get(url)
        assert "sealed" not in res.json()["hidden"], url
        assert not [h for h in hints if h in res.text], url




# ------------------------------------------------------------------ Verwaltung

@pytest.mark.asyncio
async def test_verwaltung_pflegt_den_tipp_und_der_seed_laesst_ihn_stehen(flow):
    admin = await flow.add_user(role="superadmin", name="Katalogpflege")
    flow.act_as(admin)
    group = await flow.db.achievement_groups.find_one({"code": "night_owl"}, {"_id": 0})
    revealing = await flow.patch("/api/admin/achievements/groups/night_owl", json={"hint": f"Werde zur {group['name']}."})
    assert revealing.status_code == 400 and "Namen" in revealing.json()["detail"]
    saved = await flow.patch("/api/admin/achievements/groups/night_owl", json={"hint": "  Bleib   lange wach.  "})
    assert saved.status_code == 200
    assert saved.json()["hint"] == "Bleib lange wach." and saved.json()["hint_manual"] is True
    await badges.seed_badges()
    after = await flow.db.achievement_groups.find_one({"code": "night_owl"}, {"_id": 0})
    assert after["hint"] == "Bleib lange wach."
    # Ohne Pflege setzt der Seed den Tipp aus dem Code - auch auf einen alten Stand ohne Tipp.
    await flow.db.achievement_groups.update_one({"code": "konami"}, {"$unset": {"hint": ""}})
    await badges.seed_badges()
    assert (await flow.db.achievement_groups.find_one({"code": "konami"}, {"_id": 0}))["hint"] == _groups()["konami"]["hint"]
    # Prüfung in der Verwaltung: der gespeicherte Katalog ohne Fehler.
    check = (await flow.get("/api/admin/achievements/catalog/check")).json()
    assert check["errors"] == [], check["errors"][:3]


@pytest.mark.asyncio
async def test_export_und_import_tragen_den_tipp(flow):
    admin = await flow.add_user(role="superadmin", name="Austausch")
    flow.act_as(admin)
    exported = (await flow.get("/api/admin/achievements/catalog/export")).json()
    owl = next(g for g in exported["groups"] if g["code"] == "night_owl")
    assert owl["hint"] == _groups()["night_owl"]["hint"]
    payload = {"groups": [{**owl, "hint": "Wer wach bleibt, sieht mehr."}], "tiers": [], "dry_run": False}
    res = await flow.post("/api/admin/achievements/catalog/import", json=payload)
    assert res.status_code == 200 and res.json()["applied"] is True, res.json()
    stored = await flow.db.achievement_groups.find_one({"code": "night_owl"}, {"_id": 0})
    assert stored["hint"] == "Wer wach bleibt, sieht mehr." and stored["hint_manual"] is True
    leak = await flow.post("/api/admin/achievements/catalog/import", json={"groups": [{**owl, "hint": owl["name"]}], "tiers": [], "dry_run": True})
    assert "group_hint_reveals" in {f["code"] for f in leak.json()["check"]["errors"]}


@pytest.mark.asyncio
async def test_punkte_werden_aus_dem_katalog_gerechnet(flow):
    """Erfolgspunkte stehen nicht an der Vergabe, sondern kommen beim Lesen aus der Stufe - 0 Punkte für Negatives und 250 für
    das Gründungsmitglied gelten darum ohne Migration auch für alte Vergaben."""
    person = await flow.add_user(name="Alter-Bestand")
    await flow.db.user_achievements.insert_many([
        {"id": "alt-1", "user_id": person["id"], "tier_code": "founding_member_1", "group_code": "founding_member", "material": "gold", "rank": 5,
         "earned_at": datetime(2024, 1, 1, tzinfo=timezone.utc).isoformat()},
        {"id": "alt-2", "user_id": person["id"], "tier_code": "neg_holzmedaille", "group_code": "neg_misc", "earned_at": "2024-02-01T10:00:00+00:00"},
    ])
    progress = await visibility.my_progress(flow.db, person["id"])
    assert progress["points"] == catalog.material_points("legendary")
    assert progress["negative"] == 1


# ------------------------------------------------------------------ Band und Migration 24

@pytest.mark.asyncio
async def test_band_zeigt_die_jahreszahl_der_saison_nicht_das_jahr_der_vergabe(flow):
    person = await _public_person(flow, name="Bandtraegerin")
    await flow.db.seasons.insert_many([
        {"id": "jw-2025", "name": "Jahreswertung 2025", "status": "completed", "start_date": "2025-01-01T00:00:00+00:00"},
        {"id": "jw-2026", "name": "Herbstwertung", "status": "completed", "start_date": "2026-01-01T00:00:00+00:00"},
    ])
    await flow.db.season_standings.insert_many([
        {"season_id": "jw-2026", "user_id": person["id"], "rank": 1},
        {"season_id": "jw-2025", "user_id": person["id"], "rank": 1},
    ])
    await badges.evaluate_user_progress(person["id"], ["season"])
    award = await flow.db.user_achievements.find_one({"user_id": person["id"], "tier_code": "year_champion_1"}, {"_id": 0})
    assert award, "Jahressieger vergeben"
    flow.act_as(person)
    me = (await flow.get("/api/achievements/me")).json()
    tier = next(g for g in me["groups"] if g["code"] == "year_champion")["tiers"][0]
    assert tier["band_year"] == "2025", "die früheste gewonnene Jahreswertung, nicht das Jahr der Vergabe"
    assert next(a for a in me["awards"] if a["code"] == "year_champion_1")["band_year"] == "2025"
    # Mit der Jahreswertung im Grund gilt sie (Name ohne Zahl: das Jahr des Beginns).
    await flow.db.user_achievements.update_one({"id": award["id"]}, {"$set": {"context.reason.ref": {"type": "season", "id": "jw-2026"}}})
    me = (await flow.get("/api/achievements/me")).json()
    assert next(g for g in me["groups"] if g["code"] == "year_champion")["tiers"][0]["band_year"] == "2026"
    assert badges.season_year({"name": "Saison", "start_date": "2024-03-01"}) == "2024"
    assert badges.season_year(None) is None


@pytest.mark.asyncio
async def test_migration_24_gleicht_xp_nur_nach_oben_an_und_merkt_jahressieger_vor(flow):
    from services import migrations, xp

    founder = await flow.add_user(name="Erstmitglied")
    late = await flow.add_user(name="Spaetere")
    # Alter Stand: Gründungsmitglied als Gold (60 Punkte → 600 XP), dazu eine Negativ-Stufe mit 5 Punkten.
    await flow.db.user_achievements.insert_one({"id": "alt-gm", "user_id": founder["id"], "tier_code": "founding_member_1", "group_code": "founding_member",
                                                "material": "gold", "rank": 5, "earned_at": "2024-01-01T00:00:00+00:00"})
    await xp.grant(founder["id"], "achievement", "founding_member_1", amount=60 * xp.ACHIEVEMENT_FACTOR)
    await xp.grant(founder["id"], "achievement", "neg_holzmedaille", amount=5 * xp.ACHIEVEMENT_FACTOR)
    total_before = (await flow.db.user_xp.find_one({"user_id": founder["id"]}))["total"]
    level_before = (await flow.db.user_xp.find_one({"user_id": founder["id"]}))["level"]
    await flow.db.seasons.insert_one({"id": "jw-alt", "name": "Jahreswertung 2025", "status": "completed"})
    await flow.db.season_standings.insert_many([{"season_id": "jw-alt", "user_id": late["id"], "rank": 1},
                                               {"season_id": "jw-alt", "user_id": founder["id"], "rank": 2}])

    result = await migrations.migrate_achievements_stage3_2741(flow.db)
    assert "1 founding members" in result and "1 year champions" in result
    corr = await flow.db.xp_events.find_one({"user_id": founder["id"], "source": "correction", "ref": migrations.FOUNDING_XP_REF}, {"_id": 0})
    assert corr["amount"] == (250 - 60) * xp.ACHIEVEMENT_FACTOR
    after = await flow.db.user_xp.find_one({"user_id": founder["id"]})
    assert after["total"] >= total_before + corr["amount"] and after["level"] >= level_before
    # Die Negativ-XP bleiben.
    assert await flow.db.xp_events.find_one({"user_id": founder["id"], "source": "achievement", "ref": "neg_holzmedaille"})
    queued = await flow.db.achievement_eval_queue.find_one({"user_id": late["id"]}, {"_id": 0})
    assert queued and "season" in (queued.get("sources") or [])
    assert queued["reason"] == "year_champion_2741"
    assert not await flow.db.achievement_eval_queue.find_one({"user_id": founder["id"], "reason": "year_champion_2741"}), "Platz 2 gewinnt nichts"

    # Ein zweiter Lauf ändert nichts.
    again = await migrations.migrate_achievements_stage3_2741(flow.db)
    assert "0 founding members" in again
    assert await flow.db.xp_events.count_documents({"user_id": founder["id"], "source": "correction"}) == 1
    assert (await flow.db.user_xp.find_one({"user_id": founder["id"]}))["total"] == after["total"]
    assert [v for v, name, _fn in migrations.MIGRATIONS if name == "achievements_stage3_2741"] == [24]


GONE = {
    "geloescht": {"is_active": False},
    "anonymisiert": {"anonymized_at": "2026-11-01T10:00:00+00:00", "is_active": False, "username": None},
    "gesperrt": {"is_banned": True},
}


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", sorted(GONE))
async def test_migration_24_merkt_keine_geloeschten_anonymisierten_oder_gesperrten_konten_vor(flow, kind):
    """Nachprüfung #2741: ``season_standings`` bleibt bei der Löschung stehen - der Jahressieger darf trotzdem nur an Konten,
    die es noch gibt (aktiv, nicht gesperrt, nicht anonymisiert; wie achievement_recount.ACCOUNTS)."""
    from services import migrations

    person = await flow.add_user(name=f"Frueher-{kind}")
    await flow.db.users.update_one({"id": person["id"]}, {"$set": GONE[kind]})
    await flow.db.seasons.insert_one({"id": "jw-weg", "name": "Jahreswertung 2024", "status": "completed"})
    await flow.db.season_standings.insert_one({"season_id": "jw-weg", "user_id": person["id"], "rank": 1})
    result = await migrations.migrate_achievements_stage3_2741(flow.db)
    assert "0 year champions" in result
    assert not await flow.db.achievement_eval_queue.find_one({"user_id": person["id"]})


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", sorted(GONE))
async def test_auswertung_vergibt_nichts_an_geloeschte_anonymisierte_oder_gesperrte_konten(flow, kind):
    """Auch der normale Saison-Abschluss wertet jede Zeile von ``season_standings`` aus - ein Konto, das es nicht mehr gibt
    (oder das gesperrt ist), bekommt dabei keine Stufe."""
    person = await flow.add_user(name=f"Abschluss-{kind}")
    await flow.db.users.update_one({"id": person["id"]}, {"$set": GONE[kind]})
    await flow.db.season_standings.insert_one({"season_id": "jw-abschluss", "user_id": person["id"], "rank": 1})
    assert await badges.evaluate_user_progress(person["id"], ["season"]) == 0
    assert not await flow.db.user_achievements.find_one({"user_id": person["id"]})


@pytest.mark.asyncio
async def test_migration_24_nimmt_bei_mehrfachsiegern_die_frueheste_saison(flow):
    from services import migrations

    person = await flow.add_user(name="Mehrfachsiegerin")
    await flow.db.seasons.insert_many([
        {"id": "jw-c", "name": "Jahreswertung 2026", "status": "completed", "start_date": "2026-01-01T00:00:00+00:00"},
        {"id": "jw-a", "name": "Jahreswertung 2024", "status": "completed", "start_date": "2024-01-01T00:00:00+00:00"},
        {"id": "jw-b", "name": "Jahreswertung 2025", "status": "completed", "start_date": "2025-01-01T00:00:00+00:00"},
    ])
    await flow.db.season_standings.insert_many([{"season_id": sid, "user_id": person["id"], "rank": 1} for sid in ("jw-c", "jw-b", "jw-a")])
    await migrations.migrate_achievements_stage3_2741(flow.db)
    queued = await flow.db.achievement_eval_queue.find_one({"user_id": person["id"]}, {"_id": 0})
    assert [occ["ref"]["id"] for occ in queued["occasions"]] == ["jw-a"]


def test_eine_geaenderte_szene_startet_den_backend_job():
    """Der Wächter oben liest jede Datei unter scenes/sets - eine Änderung dort muss den Backend-Job starten (Nachprüfung
    #2741), wie sceneCodes.json."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("ci_changed_areas_2741", pathlib.Path(__file__).resolve().parents[2] / "scripts/ci-changed-areas.py")
    areas = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(areas)
    for scene_id in ("sbee44c", "sfaa43d"):
        assert "backend" in areas.areas_for(f"frontend/src/components/achievements/scenes/sets/{scene_id}.jsx"), scene_id
    assert "backend" in areas.areas_for("frontend/src/components/achievements/scenes/sceneCodes.json")


@pytest.mark.asyncio
async def test_laufband_teilen_und_postfach_tragen_die_szene_des_wappens(flow):
    """Nachprüfung #2741: auch Laufband, Erfolg der Woche, Teilen-Seite und Postfach zeigen das Wappen - dafür tragen sie die
    neutrale Kennung der Gruppe (wo die Gruppe ohnehin zu sehen ist)."""
    from services import achievement_share

    person = await _public_person(flow, name="Wappentraegerin")
    assert await badges.award_achievement(person["id"], "ehrenloewe_1")
    award = await flow.db.user_achievements.find_one({"user_id": person["id"], "tier_code": "ehrenloewe_1"}, {"_id": 0})
    scene = _groups()["ehrenloewe"]["scene_id"]
    recent = await visibility.recent_unlocks(flow.db, 5)
    assert next(row for row in recent if row["tier_code"] == "ehrenloewe_1")["scene_id"] == scene
    shared = await achievement_share.share_payload(flow.db, award["id"])
    assert shared["scene_id"] == scene
    outbox = await flow.db.achievement_outbox.find_one({"user_id": person["id"], "tier_code": "ehrenloewe_1"}, {"_id": 0})
    assert outbox and outbox["scene_id"] == scene

