"""Prestige am Namen im Chat (#2755): Team-, Turnier- und Matchchat liefern das Prestige des Autors mit, damit Web und
App Stern, Zeichen oder Farbe zeigen. Verborgene Profile und Zuschauer bekommen es nicht. Erfundene Daten."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def person(flow, name: str, *, prestige: int = 0, public: bool = True) -> dict:
    user = await flow.add_user(name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"privacy_public_profile": public, "username": f"benutzer-{name}"}})
    if prestige:
        await flow.db.user_xp.insert_one({"user_id": user["id"], "total": 0, "level": 1, "prestige": prestige})
    return user


async def say(flow, collection: str, key: str, target: str, user: dict, text: str) -> None:
    await flow.db[collection].insert_one({"id": new_id(), key: target, "user_id": user["id"], "message": text, "created_at": now_utc().isoformat()})


@pytest.mark.asyncio
async def test_prestige_map_nur_mit_prestige_und_hoechstens_fuenf(flow):
    from services.xp_view import prestige_map

    stern = await person(flow, "stern", prestige=2)
    legende = await person(flow, "legende", prestige=9)
    ohne = await person(flow, "ohne")
    found = await prestige_map(flow.db, [stern["id"], legende["id"], ohne["id"], None, ""])
    assert found == {stern["id"]: 2, legende["id"]: 5}
    assert await prestige_map(flow.db, []) == {}


@pytest.mark.asyncio
async def test_teamchat_traegt_das_prestige(flow):
    stern = await person(flow, "stern", prestige=3)
    ohne = await person(flow, "ohne")
    team = {"id": new_id(), "name": "Probe Rot", "tag": "PRR", "captain_id": stern["id"], "owner_id": stern["id"],
            "member_ids": [stern["id"], ohne["id"]], "is_public": True}
    await flow.db.teams.insert_one(dict(team))
    await say(flow, "team_chat_messages", "team_id", team["id"], ohne, "Hallo")
    flow.act_as(stern)
    sent = await flow.post(f"/api/teams/{team['id']}/chat", json={"message": "Aufstellung"})
    assert sent.status_code == 200, sent.text
    assert sent.json()["author"]["prestige"] == 3
    res = await flow.get(f"/api/teams/{team['id']}/chat")
    assert res.status_code == 200, res.text
    rows = res.json()
    assert isinstance(rows, list), rows
    shown = {row["author"]["display_name"]: row["author"]["prestige"] for row in rows}
    assert shown == {"stern": 3, "ohne": 0}


@pytest.mark.asyncio
async def test_turnierchat_prestige_nur_bei_offenem_profil_ausser_fuer_die_leitung(flow):
    tournament = await flow.create_tournament(status="live", show_chat=True)
    offen = await person(flow, "offen", prestige=4)
    zu = await person(flow, "zu", prestige=5, public=False)
    leser = await person(flow, "leser", prestige=2, public=False)
    for user in (offen, zu, leser):
        await flow.register(tournament, user)
        flow.act_as(user)
        sent = await flow.post(f"/api/tournaments/{tournament['id']}/chat", json={"message": f"Probe {user['id']}"})
        assert sent.status_code == 200, sent.text
        assert sent.json()["author"]["prestige"] == {offen["id"]: 4, zu["id"]: 5, leser["id"]: 2}[user["id"]], "eigene Nachricht"

    def by_author(rows: list[dict]) -> dict[str, object]:
        return {row["message"].removeprefix("Probe "): row["author"].get("prestige") for row in rows}

    flow.act_as(leser)
    res = await flow.get(f"/api/tournaments/{tournament['id']}/chat")
    assert res.status_code == 200, res.text
    assert by_author(res.json()) == {offen["id"]: 4, zu["id"]: None, leser["id"]: 2}, "verborgen: kein Prestige, das eigene schon"

    flow.act_as(await flow.add_staff("Probe Leitung"))
    res = await flow.get(f"/api/tournaments/{tournament['id']}/chat")
    assert res.status_code == 200, res.text
    assert by_author(res.json()) == {offen["id"]: 4, zu["id"]: 5, leser["id"]: 2}, "die Leitung sieht alles"


@pytest.mark.asyncio
async def test_vorschau_der_chatliste_fragt_kein_prestige_ab(flow):
    from services.profile_avatars import shown_authors

    offen = await person(flow, "offen", prestige=4)
    leser = await person(flow, "leser")
    shown = await shown_authors(flow.db, "tournament:probe", [offen["id"]], leser, lead=False, with_prestige=False)
    assert "prestige" not in shown[offen["id"]]


@pytest.mark.asyncio
async def test_matchchat_prestige_fuer_teilnehmende_nicht_fuer_zuschauer(flow):
    stern = await person(flow, "stern", prestige=1)
    gegner = await person(flow, "gegner")
    tournament = await flow.create_tournament(status="live")
    reg_a = await flow.register(tournament, stern)
    reg_b = await flow.register(tournament, gegner)
    match_id = new_id()
    await flow.db.matches_v2.insert_one({"id": match_id, "tournament_id": tournament["id"], "status": "scheduled", "round": 1,
                                         "slots": [{"slot": 1, "status": "filled", "registration_id": reg_a["id"]},
                                                   {"slot": 2, "status": "filled", "registration_id": reg_b["id"]}]})
    await say(flow, "match_chat_messages", "match_id", match_id, stern, "gg")

    flow.act_as(stern)
    sent = await flow.post(f"/api/matches/{match_id}/chat", json={"message": "glhf"})
    assert sent.status_code == 200, sent.text
    assert sent.json()["author"]["prestige"] == 1, "eigene Nachricht"

    flow.act_as(gegner)
    res = await flow.get(f"/api/matches/{match_id}/chat")
    assert res.status_code == 200, res.text
    assert [row["author"]["prestige"] for row in res.json()] == [1, 1]

    flow.act_as(None)
    res = await flow.get(f"/api/matches/{match_id}/chat")
    assert res.status_code == 200, res.text
    assert all("prestige" not in (row.get("author") or {}) for row in res.json()), "Zuschauer: ohne Prestige"


@pytest.mark.asyncio
async def test_matchchat_kein_prestige_bei_verborgenem_profil(flow):
    zu = await person(flow, "zu", prestige=4, public=False)
    gegner = await person(flow, "gegner", prestige=2)
    tournament = await flow.create_tournament(status="live")
    reg_a = await flow.register(tournament, zu)
    reg_b = await flow.register(tournament, gegner)
    match_id = new_id()
    await flow.db.matches_v2.insert_one({"id": match_id, "tournament_id": tournament["id"], "status": "scheduled", "round": 1,
                                         "slots": [{"slot": 1, "status": "filled", "registration_id": reg_a["id"]},
                                                   {"slot": 2, "status": "filled", "registration_id": reg_b["id"]}]})
    await say(flow, "match_chat_messages", "match_id", match_id, zu, "gg")
    await say(flow, "match_chat_messages", "match_id", match_id, gegner, "wp")

    flow.act_as(gegner)
    res = await flow.get(f"/api/matches/{match_id}/chat")
    assert res.status_code == 200, res.text
    assert [row["author"]["prestige"] for row in res.json()] == [0, 2], "verborgen: kein Prestige, das eigene schon"

    flow.act_as(zu)
    res = await flow.get(f"/api/matches/{match_id}/chat")
    assert res.status_code == 200, res.text
    assert [row["author"]["prestige"] for row in res.json()] == [4, 2], "das eigene Prestige trotz verborgenem Profil"
