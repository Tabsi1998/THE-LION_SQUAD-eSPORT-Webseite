"""Die Profilregel (#2676) auf der Teamseite und im Matchchat (#2697): ``services/profile_avatars.py``.

Teamseite: Wer weder zum Team gehört noch es pflegt (anonym, fremd, Admin ohne Zwei-Faktor), sieht Mitglieder ohne
gelistetes Profil nur mit Rolle - ohne Bild, Namen, Benutzername und Kennung; statt der Kennung steht eine Ersatzkennung
je Team, mit der Rollen (``leader_id``, ``co_leader_ids``) und ``member_ids`` weiter zusammenpassen. Mitglieder, Leitung,
Admins und die Pflege sehen alles wie bisher.

Matchchat: Zuschauer (anonym, fremd) bekommen vom Autor nur Anzeigename und Bild nach der Regel und statt der Kennung des
Kontos eine Ersatzkennung je Spiel - stabil im Spiel, verschieden zwischen Spielen. Eigene Nachrichten tragen die echte
Kennung und ``own``. Teilnehmende und Leitung sehen wie bisher.

Listen werden nie nach ihrer Reihenfolge verglichen (auch echtes MongoDB). Alle Namen sind erfunden, Bilder nur Pfade.
"""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def face(name: str) -> str:
    return f"/uploads/probe-bild-{name}.webp"


async def person(flow, name: str, *, public: bool = True, **fields) -> dict:
    user = await flow.add_user(role="player", name=f"Probe {name}")
    fields = {"privacy_public_profile": public, "avatar_url": face(name), "username": f"probekonto-{name}",
              "display_name": f"Probename {name}", **fields}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    user.update(fields)
    return user


def leaks(text: str, user: dict) -> list[str]:
    """Was von ``user`` in einer Antwort steht: Kennung, Benutzername, Anzeigename, Bild."""
    return [label for label, value in (("id", user["id"]), ("username", user["username"]), ("display_name", user["display_name"]),
                                       ("avatar", user["avatar_url"])) if value in text]


# ---------------------------------------------------------------------------------------------------------------- Teamseite

async def team_world(flow) -> dict:
    people = {
        "leitung": await person(flow, "teamleitung", public=False),
        "co": await person(flow, "coleitung"),
        "verborgen": await person(flow, "verborgen", public=False),
        "gesperrt": await person(flow, "gesperrt", is_banned=True),
        "offen": await person(flow, "offen"),
    }
    team = {"id": new_id(), "name": "Probe Rudel", "tag": "PRB", "leader_id": people["leitung"]["id"],
            "co_leader_ids": [people["co"]["id"]], "member_ids": [user["id"] for user in people.values()], "is_public": True,
            "join_code": "Pq7Xk2", "created_at": "2026-01-10T10:00:00+00:00"}
    await flow.db.teams.insert_one(dict(team))
    for user in people.values():
        await flow.db.team_members.insert_one({"team_id": team["id"], "user_id": user["id"], "role": "member"})
    return {"team": team, "people": people}


async def outside_viewers(flow) -> dict:
    admin = await flow.add_user(role="club_admin", name="Probe Admin ohne 2FA")
    return {"anonym": None, "fremd": await person(flow, "fremd"), "admin_ohne_2fa": {**admin, "auth_mfa_verified": False}}


@pytest.mark.asyncio
async def test_teamseite_fremde_sehen_verborgene_nur_mit_rolle(flow):
    world = await team_world(flow)
    people, team = world["people"], world["team"]
    for label, viewer in (await outside_viewers(flow)).items():
        flow.act_as(viewer)
        res = await flow.get(f"/api/teams/{team['id']}")
        assert res.status_code == 200, f"{label}: {res.text}"
        body = res.json()
        for key in ("leitung", "verborgen", "gesperrt"):
            assert leaks(res.text, people[key]) == [], f"{label}: {key} bleibt ohne Bild, Namen, Benutzername und Kennung"
        for key in ("co", "offen"):
            assert set(leaks(res.text, people[key])) == {"id", "username", "display_name", "avatar"}, f"{label}: {key} gelistet wie bisher"

        members = {row["id"]: row for row in body["members"]}
        assert len(members) == 5 and set(body["member_ids"]) == set(members), f"{label}: Mitglieder und Kennungen passen zusammen"
        hidden = [row for row in members.values() if row.get("private")]
        assert len(hidden) == 3, label
        for row in hidden:
            assert row["id"].startswith("anon-"), label
            assert (row["username"], row["display_name"], row["avatar_url"]) == (None, None, None), label
        # Die Rollen stimmen weiter: die Teamleitung ist das verborgene Gesicht mit der Ersatzkennung aus ``leader_id``.
        assert members[body["leader_id"]]["private"] is True, label
        assert body["leader"]["id"] == body["leader_id"] and body["leader"]["private"] is True, label
        assert body["co_leader_ids"] == [people["co"]["id"]], label
        assert members[people["offen"]["id"]]["avatar_url"] == face("offen"), label
        assert body["is_member"] is False and body["can_manage"] is False, label
        assert "join_code" not in body, label


@pytest.mark.asyncio
async def test_teamseite_ersatzkennung_stabil_je_team_und_verschieden_zwischen_teams(flow):
    world = await team_world(flow)
    people = world["people"]
    other = {**world["team"], "id": new_id(), "name": "Probe Zweitrudel", "tag": "PRZ", "join_code": "Zw4Rt9"}
    await flow.db.teams.insert_one(dict(other))
    flow.act_as(None)
    first = (await flow.get(f"/api/teams/{world['team']['id']}")).json()
    again = (await flow.get(f"/api/teams/{world['team']['id']}")).json()
    elsewhere = (await flow.get(f"/api/teams/{other['id']}")).json()
    assert first["leader_id"] == again["leader_id"] and set(first["member_ids"]) == set(again["member_ids"]), "stabil je Team"
    assert first["leader_id"] != elsewhere["leader_id"], "ein anderes Team, eine andere Ersatzkennung"
    assert people["leitung"]["id"] not in (first["leader_id"], elsewhere["leader_id"])


@pytest.mark.asyncio
async def test_teamseite_team_leitung_admin_und_pflege_sehen_wie_bisher(flow):
    world = await team_world(flow)
    people, team = world["people"], world["team"]
    tournaments_grant = await person(flow, "pflege")
    await flow.db.users.update_one({"id": tournaments_grant["id"]}, {"$set": {"areas": ["tournaments"]}})
    viewers = {
        "selbst": people["verborgen"], "teammitglied": people["offen"], "leitung": people["leitung"],
        "admin": await flow.add_user(role="club_admin", name="Probe Admin"), "pflege": {**tournaments_grant, "areas": ["tournaments"]},
    }
    for label, viewer in viewers.items():
        flow.act_as(viewer)
        res = await flow.get(f"/api/teams/{team['id']}")
        assert res.status_code == 200, f"{label}: {res.text}"
        body = res.json()
        assert body["leader_id"] == people["leitung"]["id"], label
        assert set(body["member_ids"]) == {user["id"] for user in people.values()}, label
        members = {row["id"]: row for row in body["members"]}
        assert members[people["verborgen"]["id"]]["username"] == people["verborgen"]["username"], label
        assert not any(row.get("private") for row in members.values()), label
        assert "anon-" not in res.text, label
