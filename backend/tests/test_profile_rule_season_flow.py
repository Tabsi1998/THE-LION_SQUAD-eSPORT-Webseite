"""Die Profilregel (#2700, Entscheidung 01.12.) in der Jahreswertung: ``season_service.shown_standings``.

``/api/seasons/{slug}/standings``, ``/api/seasons/active/featured``, die Discord-Rangliste und der Führende auf der
App-Startseite: Ohne gelistetes Profil steht der Benutzername im angezeigten Namen - kein Bild, kein Anzeigename, kein
``username`` (also kein Profil-Link) und statt der Kennung eine Ersatzkennung je Saison. Gesperrte, abgeschaltete und
gelöschte Konten heißen „Spieler“. Die eigene Zeile bleibt echt (``own``), die Leitung mit Zwei-Faktor behält Namen und
Kennungen (Bilder nur gelistet, #2676). ``created_at``, ``user_type`` und ``is_club_member`` stehen in keiner
öffentlichen Antwort. Interne Aufrufer rechnen ungefiltert.

Listen werden nie nach ihrer Reihenfolge verglichen, wo sie keine Rangfolge sind (auch echtes MongoDB). Alle Namen sind
erfunden, Bilder nur Pfade.
"""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402

INTERNAL = ("created_at", "user_type", "is_club_member")


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def face(name: str) -> str:
    return f"/uploads/probe-saison-{name}.webp"


async def person(flow, name: str, *, public: bool = True, **fields) -> dict:
    user = await flow.add_user(role="player", name=f"Probe {name}")
    fields = {"privacy_public_profile": public, "avatar_url": face(name), "username": f"probegamer-{name}",
              "display_name": f"Probeklarname {name}", "user_type": "community", "is_club_member": False, **fields}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    user.update(fields)
    return user


def leaks(text: str, user: dict) -> list[str]:
    """Was von ``user`` in einer Antwort steht: Kennung, Benutzername, Anzeigename, Bild."""
    return [label for label, value in (("id", user["id"]), ("username", user["username"]), ("display_name", user["display_name"]),
                                       ("avatar", user["avatar_url"])) if value in text]


async def season(flow, slug: str, people: list[tuple[dict, int]], status: str = "active") -> str:
    season_id = new_id()
    await flow.db.seasons.insert_one({"id": season_id, "slug": slug, "name": f"Probe {slug}", "status": status,
                                      "start_date": "2026-01-01T00:00:00+00:00"})
    for index, (user, total) in enumerate(people):
        await flow.db.season_points.insert_one({
            "id": new_id(), "season_id": season_id, "user_id": user["id"], "team_id": None, "source_type": "tournament",
            "source_id": f"t-{slug}-{index}", "rank": index + 1, "raw_points": total, "total_points": total,
        })
    return season_id


async def world(flow) -> dict:
    people = {
        "verborgen": await person(flow, "verborgen", public=False),
        "offen": await person(flow, "offen"),
        "inaktiv": await person(flow, "inaktiv", is_active=False),
    }
    season_id = await season(flow, "probe-saison", [(people["verborgen"], 90), (people["offen"], 80), (people["inaktiv"], 70)])
    return {"people": people, "season_id": season_id}


async def strangers(flow) -> dict:
    admin = await flow.add_user(role="superadmin", name="Probe Admin ohne 2FA")
    return {"anonym": None, "fremd": await person(flow, "zaungast"), "admin_ohne_2fa": {**admin, "auth_mfa_verified": False}}


def by_rank(rows: list[dict]) -> dict[int, dict]:
    return {row["rank"]: row for row in rows}


async def standings(flow, slug: str = "probe-saison") -> tuple[list[dict], str]:
    res = await flow.get(f"/api/seasons/{slug}/standings")
    assert res.status_code == 200, res.text
    return res.json()["standings"], res.text


@pytest.mark.asyncio
async def test_jahreswertung_fremde_sehen_benutzername_ohne_bild_anzeigename_und_kennung(flow):
    from services.profile_avatars import HIDDEN_PERSON_NAME

    w = await world(flow)
    people = w["people"]
    for label, viewer in (await strangers(flow)).items():
        flow.act_as(viewer)
        rows, text = await standings(flow)
        ranks = by_rank(rows)
        assert len(ranks) == 3, label
        assert leaks(text, people["verborgen"]) == ["username"], f"{label}: nur der Benutzername"
        hidden = ranks[1]
        assert hidden["id"].startswith("anon-") and hidden["user_id"] == hidden["id"], label
        assert (hidden["username"], hidden["display_name"], hidden["avatar_url"], hidden["own"]) == (None, people["verborgen"]["username"], None, False), label
        assert (hidden["points"], hidden["rank"]) == (90, 1), f"{label}: Platz und Punkte bleiben"
        assert leaks(text, people["inaktiv"]) == [] and ranks[3]["display_name"] == HIDDEN_PERSON_NAME, f"{label}: abgeschaltet als „Spieler“"
        assert set(leaks(text, people["offen"])) == {"id", "username", "display_name", "avatar"}, f"{label}: gelistet wie bisher"
        assert (ranks[2]["user_id"], ranks[2]["username"]) == (people["offen"]["id"], people["offen"]["username"]), label
        assert not any(key in row for row in rows for key in INTERNAL), f"{label}: keine internen Kontofelder"


@pytest.mark.asyncio
async def test_jahreswertung_ersatzkennung_stabil_je_saison_und_verschieden_zwischen_saisons(flow):
    w = await world(flow)
    hidden = w["people"]["verborgen"]
    await season(flow, "probe-vorjahr", [(hidden, 50)], status="completed")
    flow.act_as(None)
    first, _ = await standings(flow)
    again, _ = await standings(flow)
    other, _ = await standings(flow, "probe-vorjahr")
    stand_in = by_rank(first)[1]["user_id"]
    assert stand_in == by_rank(again)[1]["user_id"], "stabil"
    assert by_rank(other)[1]["user_id"] not in (stand_in, hidden["id"]), "eine andere Saison, eine andere"


@pytest.mark.asyncio
async def test_jahreswertung_eigene_zeile_und_leitung(flow):
    w = await world(flow)
    people = w["people"]
    me = people["verborgen"]
    flow.act_as(me)
    rows, text = await standings(flow)
    own = by_rank(rows)[1]
    assert (own["user_id"], own["username"], own["display_name"], own["avatar_url"], own["own"]) == (
        me["id"], me["username"], me["display_name"], face("verborgen"), True), "die eigene Zeile echt, mit „Du“"
    assert by_rank(rows)[3]["user_id"].startswith("anon-") and by_rank(rows)[2]["own"] is False

    flow.act_as(await flow.add_staff("Probe Leitung"))
    rows, text = await standings(flow)
    ranks = by_rank(rows)
    assert {ranks[rank]["user_id"] for rank in (1, 2, 3)} == {people[key]["id"] for key in ("verborgen", "offen", "inaktiv")}
    assert (ranks[1]["username"], ranks[1]["display_name"]) == (me["username"], me["display_name"]), "die Leitung sieht alles"
    assert face("verborgen") not in text and ranks[2]["avatar_url"] == face("offen"), "Bilder wie #2676 nur gelistet"
    assert "anon-" not in text and not any(key in row for row in rows for key in INTERNAL)


@pytest.mark.asyncio
async def test_startseite_featured_nach_der_regel(flow):
    w = await world(flow)
    people = w["people"]
    flow.act_as(None)
    res = await flow.get("/api/seasons/active/featured")
    assert res.status_code == 200, res.text
    ranks = by_rank(res.json()["standings"])
    assert ranks[1]["display_name"] == people["verborgen"]["username"] and ranks[1]["user_id"].startswith("anon-")
    assert leaks(res.text, people["verborgen"]) == ["username"]
    assert ranks[2]["display_name"] == people["offen"]["display_name"]
    assert not any(key in row for row in res.json()["standings"] for key in INTERNAL)


@pytest.mark.asyncio
async def test_discord_rangliste_immer_oeffentlich(flow):
    from services.discord_embeds import context

    w = await world(flow)
    people = w["people"]
    _, rows = await context(flow.db, "ranking")
    names = {row["rank"]: row["name"] for row in rows}
    assert names == {"1": people["verborgen"]["username"], "2": people["offen"]["display_name"], "3": "Spieler"}
    assert people["verborgen"]["display_name"] not in repr(rows)


@pytest.mark.asyncio
async def test_interne_fassung_ungefiltert(flow):
    """Abschluss, Gewinne, ``season_ranks`` und Jahresrückblick rechnen mit echten Kennungen."""
    from routes.season_routes import season_standings_payload
    from services.season_service import aggregate_leaderboard

    w = await world(flow)
    people = w["people"]
    rows = await aggregate_leaderboard(season_id=w["season_id"], limit=10)
    assert {row["id"] for row in rows} == {people[key]["id"] for key in ("verborgen", "offen", "inaktiv")}
    assert {row["display_name"] for row in rows} >= {people["verborgen"]["display_name"]}
    payload = await season_standings_payload("probe-saison")
    assert {row["user_id"] for row in payload["standings"]} == {people[key]["id"] for key in ("verborgen", "offen", "inaktiv")}
