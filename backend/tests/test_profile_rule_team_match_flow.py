"""Die Profilregel (#2676) auf der Teamseite und im Matchchat (#2697): ``services/profile_avatars.py``.

Teamseite: Wer weder zum Team gehört noch es pflegt (anonym, fremd, Admin ohne Zwei-Faktor), sieht Mitglieder ohne
gelistetes Profil mit Rolle und Benutzername (#2700, im Feld ``display_name``, nie als ``username``) - ohne Bild,
Anzeigename und Kennung; gesperrte Konten als „Spieler“. Statt der Kennung steht eine Ersatzkennung je Team, mit der
Rollen (``leader_id``, ``co_leader_ids``) und ``member_ids`` weiter zusammenpassen. Mitglieder, Leitung, Admins und die
Pflege sehen alles wie bisher.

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
from models import now_utc  # noqa: E402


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
    from services.profile_avatars import HIDDEN_PERSON_NAME

    world = await team_world(flow)
    people, team = world["people"], world["team"]
    for label, viewer in (await outside_viewers(flow)).items():
        flow.act_as(viewer)
        res = await flow.get(f"/api/teams/{team['id']}")
        assert res.status_code == 200, f"{label}: {res.text}"
        body = res.json()
        for key in ("leitung", "verborgen"):
            assert leaks(res.text, people[key]) == ["username"], f"{label}: {key} nur mit Benutzername, ohne Bild, Anzeigename und Kennung"
        assert leaks(res.text, people["gesperrt"]) == [], f"{label}: gesperrt als „Spieler“"
        for key in ("co", "offen"):
            assert set(leaks(res.text, people[key])) == {"id", "username", "display_name", "avatar"}, f"{label}: {key} gelistet wie bisher"

        members = {row["id"]: row for row in body["members"]}
        assert len(members) == 5 and set(body["member_ids"]) == set(members), f"{label}: Mitglieder und Kennungen passen zusammen"
        hidden = [row for row in members.values() if row.get("private")]
        assert len(hidden) == 3, label
        for row in hidden:
            assert row["id"].startswith("anon-"), label
            assert (row["username"], row["avatar_url"]) == (None, None), f"{label}: kein ``username`` - also kein Profil-Link"
        assert {row["display_name"] for row in hidden} == {people["leitung"]["username"], people["verborgen"]["username"], HIDDEN_PERSON_NAME}, label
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


# ---------------------------------------------------------------------------------------------------------------- Matchchat

async def say(flow, match_id: str, user: dict, text: str) -> None:
    await flow.db.match_chat_messages.insert_one({"id": new_id(), "match_id": match_id, "user_id": user["id"], "message": text,
                                                  "created_at": now_utc().isoformat()})


async def match_world(flow) -> dict:
    people = {"verborgen": await person(flow, "spielt-verborgen", public=False), "offen": await person(flow, "spielt-offen")}
    tournament = await flow.create_tournament(status="live")
    regs = [await flow.register(tournament, people[key]) for key in ("verborgen", "offen")]
    matches = []
    for _ in range(2):
        match_id = new_id()
        await flow.db.matches_v2.insert_one({"id": match_id, "tournament_id": tournament["id"], "status": "scheduled", "round": 1,
                                             "slots": [{"slot": index + 1, "status": "filled", "registration_id": reg["id"]}
                                                       for index, reg in enumerate(regs)]})
        await say(flow, match_id, people["verborgen"], "Probe eins")
        await say(flow, match_id, people["verborgen"], "Probe zwei")
        await say(flow, match_id, people["offen"], "Probe drei")
        matches.append(match_id)
    return {"tournament": tournament, "people": people, "matches": matches}


def by_text(messages: list[dict]) -> dict:
    return {message["message"]: message for message in messages}


@pytest.mark.asyncio
async def test_matchchat_zuschauer_bekommen_ersatzkennung_je_spiel(flow):
    world = await match_world(flow)
    people = world["people"]
    first, second = world["matches"]
    for label, viewer in (("anonym", None), ("fremd", await person(flow, "zuschauer"))):
        flow.act_as(viewer)
        res = await flow.get(f"/api/matches/{first}/chat")
        assert res.status_code == 200, f"{label}: {res.text}"
        rows = by_text(res.json())
        for key in ("verborgen", "offen"):
            assert set(leaks(res.text, people[key])) <= {"display_name", "avatar"}, f"{label}: keine Kennung, kein Benutzername von {key}"
        assert face("spielt-verborgen") not in res.text, f"{label}: kein verborgenes Bild"
        assert rows["Probe drei"]["author"] == {"display_name": people["offen"]["display_name"], "avatar_url": face("spielt-offen")}, label
        assert rows["Probe eins"]["author"] == {"display_name": people["verborgen"]["display_name"], "avatar_url": None}, label
        # Gruppieren wie bisher: dieselbe Person, dieselbe Ersatzkennung - eine andere Person, eine andere.
        assert rows["Probe eins"]["user_id"] == rows["Probe zwei"]["user_id"], label
        assert rows["Probe eins"]["user_id"] != rows["Probe drei"]["user_id"], label
        assert all(row["user_id"].startswith("anon-") and row["own"] is False for row in rows.values()), label

        again = by_text((await flow.get(f"/api/matches/{first}/chat")).json())
        assert again["Probe eins"]["user_id"] == rows["Probe eins"]["user_id"], f"{label}: stabil im Spiel"
        elsewhere = by_text((await flow.get(f"/api/matches/{second}/chat")).json())
        assert elsewhere["Probe eins"]["user_id"] != rows["Probe eins"]["user_id"], f"{label}: verschieden zwischen Spielen"


@pytest.mark.asyncio
async def test_matchchat_eigene_nachricht_bleibt_erkennbar(flow):
    """Auch wer nicht mehr dazugehört (eine alte Nachricht, die Anmeldung ist weg), erkennt die eigene: echte Kennung und ``own``."""
    world = await match_world(flow)
    first = world["matches"][0]
    former = await person(flow, "frueher-dabei", public=False)
    await say(flow, first, former, "Probe vier")
    flow.act_as(former)
    rows = by_text((await flow.get(f"/api/matches/{first}/chat")).json())
    assert rows["Probe vier"]["user_id"] == former["id"] and rows["Probe vier"]["own"] is True
    assert rows["Probe vier"]["author"]["avatar_url"] == face("frueher-dabei"), "das eigene Bild immer"
    assert rows["Probe eins"]["user_id"].startswith("anon-") and rows["Probe eins"]["own"] is False


@pytest.mark.asyncio
async def test_matchchat_teilnehmende_und_leitung_sehen_wie_bisher(flow):
    world = await match_world(flow)
    people = world["people"]
    first = world["matches"][0]
    viewers = {"selbst": people["verborgen"], "teilnehmer": people["offen"],
               "leitung": await flow.add_user(role="tournament_admin", name="Probe Turnierleitung"),
               "admin": await flow.add_user(role="superadmin", name="Probe Superadmin")}
    for label, viewer in viewers.items():
        flow.act_as(viewer)
        res = await flow.get(f"/api/matches/{first}/chat")
        assert res.status_code == 200, f"{label}: {res.text}"
        rows = by_text(res.json())
        assert rows["Probe eins"]["user_id"] == people["verborgen"]["id"], label
        assert rows["Probe eins"]["author"]["username"] == people["verborgen"]["username"], label
        assert rows["Probe drei"]["author"]["id"] == people["offen"]["id"], label
        assert rows["Probe eins"]["own"] is (viewer is people["verborgen"]), label
        assert "anon-" not in res.text, label
        # Das Bild bleibt bei der Regel aus #2676: das eigene immer, sonst nur gelistet - auch für die Leitung.
        assert (face("spielt-verborgen") in res.text) is (label == "selbst"), label


@pytest.mark.asyncio
async def test_matchchat_gesendete_nachricht_traegt_own(flow):
    world = await match_world(flow)
    flow.act_as(world["people"]["offen"])
    sent = await flow.post(f"/api/matches/{world['matches'][0]}/chat", json={"message": "Probe fünf"})
    assert sent.status_code == 200, sent.text
    assert sent.json()["own"] is True and sent.json()["user_id"] == world["people"]["offen"]["id"]


@pytest.mark.asyncio
async def test_matchchat_name_fuer_zuschauer_nur_gelistet_oder_einzelanmeldung(flow):
    """Einzelanmeldung: der Name der Anmeldung (steht ohnehin in der Teilnehmerliste), ohne Bild. Gelistet ohne Anzeigenamen:
    der Benutzername. Alle anderen - hier eine Turnierleitung mit privatem Profil - mit dem Benutzernamen (#2700) ohne Bild."""
    world = await match_world(flow)
    people, first = world["people"], world["matches"][0]
    await flow.db.tournament_registrations.update_one({"tournament_id": world["tournament"]["id"], "user_id": people["verborgen"]["id"]},
                                                      {"$set": {"display_name": "Probe Startname"}})
    lead_private = await person(flow, "leitung-privat", public=False)
    lead_listed = await person(flow, "leitung-offen", display_name=None)
    await say(flow, first, lead_private, "Probe Leitung privat")
    await say(flow, first, lead_listed, "Probe Leitung offen")
    for label, viewer in (("anonym", None), ("fremd", await person(flow, "zaungast"))):
        flow.act_as(viewer)
        res = await flow.get(f"/api/matches/{first}/chat")
        rows = by_text(res.json())
        assert rows["Probe eins"]["author"] == {"display_name": "Probe Startname", "avatar_url": None}, label
        assert people["verborgen"]["display_name"] not in res.text, f"{label}: der Name der Anmeldung, nicht der des Kontos"
        assert rows["Probe Leitung privat"]["author"] == {"display_name": lead_private["username"], "avatar_url": None}, label
        assert leaks(res.text, lead_private) == ["username"], f"{label}: nur der Benutzername"
        assert rows["Probe Leitung offen"]["author"] == {"display_name": lead_listed["username"], "avatar_url": face("leitung-offen")}, label
        assert lead_listed["id"] not in res.text, f"{label}: auch gelistet keine Kennung"


@pytest.mark.asyncio
async def test_matchchat_benutzername_statt_anzeigename_und_spieler_bei_gesperrten(flow):
    """#2700: Eine Einzelanmeldung ohne eigenen Namen zeigt Zuschauern den Benutzernamen, nie den Anzeigenamen des Kontos.
    Ein gesperrtes Konto heißt „Spieler“."""
    from services.profile_avatars import HIDDEN_PERSON_NAME

    world = await match_world(flow)
    people, first = world["people"], world["matches"][0]
    await flow.db.tournament_registrations.update_one({"tournament_id": world["tournament"]["id"], "user_id": people["verborgen"]["id"]},
                                                      {"$set": {"display_name": None, "ingame_name": None}})
    banned = await person(flow, "gesperrt-privat", public=False, is_banned=True)
    await say(flow, first, banned, "Probe gesperrt")
    flow.act_as(None)
    res = await flow.get(f"/api/matches/{first}/chat")
    rows = by_text(res.json())
    assert rows["Probe eins"]["author"] == {"display_name": people["verborgen"]["username"], "avatar_url": None}
    assert people["verborgen"]["display_name"] not in res.text, "nie der Anzeigename"
    assert rows["Probe gesperrt"]["author"] == {"display_name": HIDDEN_PERSON_NAME, "avatar_url": None}
    assert leaks(res.text, banned) == []


async def team_entry(flow, tournament: dict, team: dict, owner: dict, *, squad_id: str | None = None) -> dict:
    reg = {"id": new_id(), "tournament_id": tournament["id"], "user_id": owner["id"], "team_id": team["id"], "display_name": team["name"],
           "registration_type": "team", "status": "approved", **({"squad_id": squad_id} if squad_id else {})}
    await flow.db.tournament_registrations.insert_one(dict(reg))
    return reg


async def duel(flow, tournament: dict, regs: list[dict]) -> str:
    match_id = new_id()
    await flow.db.matches_v2.insert_one({"id": match_id, "tournament_id": tournament["id"], "status": "scheduled", "round": 1,
                                         "slots": [{"slot": index + 1, "status": "filled", "registration_id": reg["id"]}
                                                   for index, reg in enumerate(regs)]})
    return match_id


async def team_match_world(flow) -> dict:
    """Ein Teamspiel (ganzes Team) und ein Co-Team-Spiel gegen dasselbe Team. ``privat`` ist einfaches Mitglied mit privatem
    Profil, ``kader`` steht privat im Co-Team, ``mitglied`` ist einfaches Mitglied und im Co-Team, ``gegner`` leitet die
    Gegenseite."""
    p = {
        "chef": await person(flow, "rudel-chef"),
        "privat": await person(flow, "rudel-privat", public=False),
        "mitglied": await person(flow, "rudel-mitglied"),
        "kader": await person(flow, "kader-privat", public=False),
        "gegner": await person(flow, "gegner-chef", public=False),
    }
    rudel = {"id": new_id(), "name": "Probe Rudel", "tag": "PRL", "leader_id": p["chef"]["id"], "co_leader_ids": [], "is_public": True,
             "member_ids": [p[key]["id"] for key in ("chef", "privat", "mitglied", "kader")], "join_code": "Ru4dL7"}
    rivals = {"id": new_id(), "name": "Probe Gegner", "tag": "PGG", "leader_id": p["gegner"]["id"], "co_leader_ids": [], "is_public": True,
              "member_ids": [p["gegner"]["id"]], "join_code": "Gg8nR2"}
    await flow.db.teams.insert_many([dict(rudel), dict(rivals)])
    squad = {"id": new_id(), "team_id": rudel["id"], "name": "Probe Kader", "status": "active",
             "member_ids": [p["kader"]["id"], p["mitglied"]["id"]]}
    await flow.db.team_squads.insert_one(dict(squad))

    team_cup = await flow.create_tournament(status="live", team_mode="team", team_size=2)
    team_match = await duel(flow, team_cup, [await team_entry(flow, team_cup, rudel, p["chef"]), await team_entry(flow, team_cup, rivals, p["gegner"])])
    await say(flow, team_match, p["privat"], "Probe Team privat")
    await say(flow, team_match, p["chef"], "Probe Team Chef")
    await say(flow, team_match, p["gegner"], "Probe Gegner")

    squad_cup = await flow.create_tournament(status="live", team_mode="team", team_size=2)
    squad_match = await duel(flow, squad_cup, [await team_entry(flow, squad_cup, rudel, p["chef"], squad_id=squad["id"]),
                                               await team_entry(flow, squad_cup, rivals, p["gegner"])])
    await say(flow, squad_match, p["kader"], "Probe Kader")
    return {"people": p, "team_match": team_match, "squad_match": squad_match}


async def no_second_factor_admin(flow) -> dict:
    admin = await flow.add_user(role="superadmin", name="Probe Admin ohne 2FA")
    return {**admin, "auth_mfa_verified": False}


@pytest.mark.asyncio
async def test_matchchat_teamspiel_zuschauer_und_beteiligte(flow):
    world = await team_match_world(flow)
    p, match_id = world["people"], world["team_match"]
    for label, viewer in (("anonym", None), ("admin_ohne_2fa", await no_second_factor_admin(flow))):
        flow.act_as(viewer)
        res = await flow.get(f"/api/matches/{match_id}/chat")
        assert res.status_code == 200, f"{label}: {res.text}"
        rows = by_text(res.json())
        # Ein Teammitglied steht nicht einzeln in der Teilnehmerliste: privat steht hier der Benutzername (#2700) ohne Bild.
        assert rows["Probe Team privat"]["author"] == {"display_name": p["privat"]["username"], "avatar_url": None}, label
        assert rows["Probe Gegner"]["author"] == {"display_name": p["gegner"]["username"], "avatar_url": None}, label
        assert rows["Probe Team Chef"]["author"] == {"display_name": p["chef"]["display_name"], "avatar_url": face("rudel-chef")}, label
        assert rows["Probe Team privat"]["user_id"].startswith("anon-") and rows["Probe Team privat"]["user_id"] != rows["Probe Gegner"]["user_id"], label
        for key in ("privat", "gegner"):
            assert leaks(res.text, p[key]) == ["username"], f"{label}: {key} nur mit Benutzername"
        assert p["chef"]["id"] not in res.text and p["chef"]["username"] not in res.text, label

    viewers = {"einfaches_teammitglied": p["mitglied"], "gegner_leitung": p["gegner"], "selbst": p["privat"],
               "admin_mit_2fa": await flow.add_user(role="superadmin", name="Probe Admin mit 2FA")}
    for label, viewer in viewers.items():
        flow.act_as(viewer)
        res = await flow.get(f"/api/matches/{match_id}/chat")
        rows = by_text(res.json())
        assert rows["Probe Team privat"]["user_id"] == p["privat"]["id"], label
        assert rows["Probe Team privat"]["author"]["username"] == p["privat"]["username"], label
        assert rows["Probe Gegner"]["author"]["id"] == p["gegner"]["id"], label
        assert rows["Probe Team privat"]["own"] is (label == "selbst"), label
        assert "anon-" not in res.text, label
        assert (face("rudel-privat") in res.text) is (label == "selbst"), f"{label}: das Bild nach der Regel aus #2676"


@pytest.mark.asyncio
async def test_matchchat_coteam_zuschauer_und_beteiligte(flow):
    world = await team_match_world(flow)
    p, match_id = world["people"], world["squad_match"]
    for label, viewer in (("anonym", None), ("admin_ohne_2fa", await no_second_factor_admin(flow))):
        flow.act_as(viewer)
        res = await flow.get(f"/api/matches/{match_id}/chat")
        assert res.status_code == 200, f"{label}: {res.text}"
        row = by_text(res.json())["Probe Kader"]
        assert row["author"] == {"display_name": p["kader"]["username"], "avatar_url": None} and row["user_id"].startswith("anon-"), label
        assert leaks(res.text, p["kader"]) == ["username"], label
    for label, viewer in (("kader_mitglied", p["mitglied"]), ("hauptteam_leitung", p["chef"]), ("gegner_leitung", p["gegner"])):
        flow.act_as(viewer)
        row = by_text((await flow.get(f"/api/matches/{match_id}/chat")).json())["Probe Kader"]
        assert row["user_id"] == p["kader"]["id"] and row["author"]["username"] == p["kader"]["username"], label


# ---------------------------------------------------------------------------------------------------------------- Turnier-Chat

@pytest.mark.asyncio
async def test_turnierchat_bilder_nach_der_regel(flow):
    hidden, listed = await person(flow, "chat-verborgen", public=False), await person(flow, "chat-offen")
    tournament = await flow.create_tournament(status="live", show_chat=True)
    for user in (hidden, listed):
        await flow.register(tournament, user)
        await flow.db.tournament_chat_messages.insert_one({"id": new_id(), "tournament_id": tournament["id"], "user_id": user["id"],
                                                           "message": f"Probe von {user['username']}", "created_at": now_utc().isoformat()})
    for label, viewer, sees_hidden in (("teilnehmer", listed, False), ("selbst", hidden, True),
                                       ("leitung", await flow.add_user(role="tournament_admin", name="Probe Leitung"), False)):
        flow.act_as(viewer)
        res = await flow.get(f"/api/tournaments/{tournament['id']}/chat")
        assert res.status_code == 200, f"{label}: {res.text}"
        authors = {row["message"]: row["author"] for row in res.json()}
        shown_hidden = authors[f"Probe von {hidden['username']}"]
        assert authors[f"Probe von {listed['username']}"]["avatar_url"] == face("chat-offen"), label
        assert shown_hidden["avatar_url"] == (face("chat-verborgen") if sees_hidden else None), label
        # Der Benutzername steht immer da - für Fremde seit Runde 5 im angezeigten Namen (test_profile_rule_tournament_chat_flow).
        assert hidden["username"] in (shown_hidden["username"], shown_hidden["display_name"]), label
