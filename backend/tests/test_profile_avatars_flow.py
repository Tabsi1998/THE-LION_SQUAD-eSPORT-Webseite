"""Profilbilder überall nach derselben Sichtbarkeitsregel (#2676): ``services/profile_avatars.visible_avatars``.

Die eigene Person sieht ihr Bild immer; alle anderen - Gäste, Mitglieder, die Leitung, ein Speziallink - nur bei einem
Profil, das auf öffentlichen Listen stehen darf (öffentlich, nicht gesperrt, nicht deaktiviert, nicht gelöscht). Geprüft
an der Teilnehmerliste eines Events, an den Anmeldungen und am Baum eines Turniers und an der Spielseite samt Matchchat.
Wer fremd ist, bekommt dort nur das Bild - keinen Benutzernamen und keine Kennung, die nicht ohnehin öffentlich stehen.
Listen werden nie nach ihrer Reihenfolge verglichen (auch echtes MongoDB). Alle Namen sind erfunden, Bilder nur Pfade.
"""
import pathlib
import sys
from datetime import timedelta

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
    user = await flow.add_user(name=name)
    fields = {"privacy_public_profile": public, "avatar_url": face(name), "username": f"benutzer-{name}", **fields}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    user.update(fields)
    return user


async def cast(flow) -> dict:
    return {
        "offen": await person(flow, "offen"),
        "zu": await person(flow, "zu", public=False),
        "gesperrt": await person(flow, "gesperrt", is_banned=True),
        "inaktiv": await person(flow, "inaktiv", is_active=False),
    }


@pytest.mark.asyncio
async def test_die_regel_selbst_immer_andere_nur_gelistet(flow):
    from services.profile_avatars import visible_avatars

    people = await cast(flow)
    ids = [user["id"] for user in people.values()] + [None, "", "walkin:x"]
    assert await visible_avatars(flow.db, ids, None) == {people["offen"]["id"]: face("offen")}
    assert await visible_avatars(flow.db, ids, people["zu"]) == {people["offen"]["id"]: face("offen"), people["zu"]["id"]: face("zu")}
    lead = await flow.add_user(role="tournament_admin", name="leitung")
    assert await visible_avatars(flow.db, ids, lead) == {people["offen"]["id"]: face("offen")}, "auch die Leitung nur gelistet"
    assert await visible_avatars(flow.db, [], people["zu"]) == {}


@pytest.mark.asyncio
async def test_verborgener_name_ist_der_benutzername(flow):
    """#2700 (Entscheidung 01.12.): Fremde sehen bei nicht gelistetem Profil den Benutzernamen, nie den Anzeigenamen;
    „Spieler“ nur ohne Benutzernamen und bei gesperrten, abgeschalteten oder gelöschten Konten."""
    from services.profile_avatars import HIDDEN_PERSON_NAME, hidden_names, hidden_person_name

    people = await cast(flow)
    gone = await person(flow, "geloescht", public=False, anonymized_at="2026-11-01T00:00:00+00:00")
    nameless = await person(flow, "namenlos", public=False, username="")
    ids = [user["id"] for user in (*people.values(), gone, nameless)] + [None, "fehlt"]
    assert await hidden_names(flow.db, ids) == {
        people["offen"]["id"]: "benutzer-offen", people["zu"]["id"]: "benutzer-zu", people["gesperrt"]["id"]: HIDDEN_PERSON_NAME,
        people["inaktiv"]["id"]: HIDDEN_PERSON_NAME, gone["id"]: HIDDEN_PERSON_NAME, nameless["id"]: HIDDEN_PERSON_NAME,
    }
    assert hidden_person_name(None) == HIDDEN_PERSON_NAME
    assert hidden_person_name({"username": "  ", "display_name": "Klarname"}) == HIDDEN_PERSON_NAME, "nie der Anzeigename"
    assert await hidden_names(flow.db, []) == {}


@pytest.mark.asyncio
async def test_event_eigene_kachel_mit_bild(flow):
    people = await cast(flow)
    start = now_utc() + timedelta(days=4)
    event = {"id": new_id(), "slug": "bild-lan", "name": "Probe Bild-LAN", "status": "registration_open", "visibility": "public",
             "start_date": start.isoformat(), "end_date": (start + timedelta(hours=5)).isoformat(), "has_registration": True,
             "show_participants": True, "max_participants": 20}
    await flow.db.events.insert_one(dict(event))
    for key in ("offen", "zu"):
        user = people[key]
        await flow.db.event_registrations.insert_one({"id": new_id(), "event_id": event["id"], "user_id": user["id"], "display_name": user["display_name"],
                                                      "status": "registered", "companion_count": 0, "created_at": now_utc().isoformat()})
    for label, viewer, sees_zu in (("selbst", people["zu"], True), ("anonym", None, False), ("leitung", await flow.add_user(role="tournament_admin", name="leitung"), False)):
        flow.act_as(viewer)
        res = await flow.get(f"/api/events/{event['slug']}")
        rows = {row["user_id"]: row for row in res.json()["registrations"]}
        assert rows[people["offen"]["id"]]["avatar_url"] == face("offen"), label
        assert rows[people["zu"]["id"]]["avatar_url"] == (face("zu") if sees_zu else None), label
        if not sees_zu:
            assert face("zu") not in res.text, label


@pytest.mark.asyncio
async def test_turnier_anmeldungen_und_baum(flow):
    people = await cast(flow)
    tournament = await flow.create_tournament(max_participants=8)
    for key in ("offen", "zu", "gesperrt"):
        await flow.register(tournament, people[key])
    viewers = {
        "anonym": None, "fremd": await person(flow, "fremd"), "selbst": people["zu"],
        "leitung": await flow.add_user(role="tournament_admin", name="leitung"),
    }
    for label, viewer in viewers.items():
        flow.act_as(viewer)
        for path in ("registrations", "bracket"):
            res = await flow.get(f"/api/tournaments/{tournament['id']}/{path}")
            assert res.status_code == 200, f"{label} {path}: {res.text}"
            text = res.text
            assert face("offen") in text, f"{label} {path}: gelistetes Profil mit Bild"
            assert face("gesperrt") not in text, f"{label} {path}"
            assert (face("zu") in text) is (label == "selbst"), f"{label} {path}: verborgenes Profil nur für sich selbst"
            if label in ("anonym", "fremd"):
                # Fremde bekommen nur das Bild - keinen Benutzernamen, keine Kennung der Person.
                for key in ("offen", "zu", "gesperrt"):
                    assert people[key]["username"] not in text and people[key]["id"] not in text, f"{label} {path}: {key}"
            rows = res.json() if path == "registrations" else res.json()["registrations"]
            offen_row = next(row for row in rows if row.get("display_name") == "offen")
            avatar = (offen_row.get("user") or {}).get("avatar_url") or offen_row.get("avatar_url")
            assert avatar == face("offen"), f"{label} {path}"


@pytest.mark.asyncio
async def test_turnier_team_zeigt_kein_bild_der_anmeldenden_person(flow):
    people = await cast(flow)
    tournament = await flow.create_tournament(team_mode="team", team_size=2, max_participants=4)
    team = {"id": new_id(), "name": "Probe Rudel", "tag": "PR", "member_ids": [people["offen"]["id"]], "leader_id": people["offen"]["id"]}
    await flow.db.teams.insert_one(dict(team))
    await flow.db.tournament_registrations.insert_one({"id": new_id(), "tournament_id": tournament["id"], "user_id": people["offen"]["id"],
                                                       "team_id": team["id"], "registration_type": "team", "display_name": team["name"], "status": "approved"})
    flow.act_as(None)
    for path in ("registrations", "bracket"):
        res = await flow.get(f"/api/tournaments/{tournament['id']}/{path}")
        assert res.status_code == 200 and face("offen") not in res.text, f"{path}: das Team zeigt sein Logo, nicht die Person"


@pytest.mark.asyncio
async def test_turnier_geloeschtes_konto_traegt_ein_kennzeichen(flow):
    """Gelöscht (#2676): Einzelanmeldungen eines gelöschten Kontos tragen `deleted` - das Raster zeigt ein neutrales Symbol
    statt „GU“. Ein Team bleibt ein Team, auch wenn die Person gelöscht ist, die es angemeldet hat."""
    from services.account_erasure import _registrations, anonymized_account_update

    people = await cast(flow)
    weg = await person(flow, "weg")
    solo = await flow.create_tournament(max_participants=8)
    await flow.register(solo, weg)
    await flow.register(solo, people["offen"])
    team_cup = await flow.create_tournament(team_mode="team", team_size=2, max_participants=4)
    team = {"id": new_id(), "name": "Probe Rest", "tag": "PRT", "member_ids": [weg["id"]], "leader_id": weg["id"]}
    await flow.db.teams.insert_one(dict(team))
    await flow.db.tournament_registrations.insert_one({"id": new_id(), "tournament_id": team_cup["id"], "user_id": weg["id"], "team_id": team["id"],
                                                       "registration_type": "team", "display_name": team["name"], "status": "approved"})
    now = now_utc().isoformat()
    await flow.db.users.update_one({"id": weg["id"]}, anonymized_account_update(now))
    await _registrations(flow.db, weg["id"], now)

    for viewer in (None, await flow.add_user(role="tournament_admin", name="leitung")):
        flow.act_as(viewer)
        for path in ("registrations", "bracket"):
            res = await flow.get(f"/api/tournaments/{solo['id']}/{path}")
            rows = res.json() if path == "registrations" else res.json()["registrations"]
            gone = next(row for row in rows if row.get("display_name") == "Gelöschter User")
            assert gone["deleted"] is True, path
            assert not next(row for row in rows if row.get("display_name") == "offen").get("deleted"), path
            team_rows = (await flow.get(f"/api/tournaments/{team_cup['id']}/registrations")).json()
            assert [row.get("deleted") for row in team_rows] == [None], "das Team bleibt ein Team"


async def match_with(flow, people) -> tuple[dict, str]:
    tournament = await flow.create_tournament(status="live")
    reg_zu = await flow.register(tournament, people["zu"])
    reg_offen = await flow.register(tournament, people["offen"])
    match_id = new_id()
    await flow.db.matches_v2.insert_one({"id": match_id, "tournament_id": tournament["id"], "status": "scheduled", "round": 1,
                                         "slots": [{"slot": 1, "status": "filled", "registration_id": reg_zu["id"]},
                                                   {"slot": 2, "status": "filled", "registration_id": reg_offen["id"]}]})
    await flow.db.match_chat_messages.insert_one({"id": new_id(), "match_id": match_id, "user_id": people["zu"]["id"], "message": "Probe gg",
                                                  "created_at": now_utc().isoformat()})
    return tournament, match_id


@pytest.mark.asyncio
async def test_spielseite_und_matchchat(flow):
    people = await cast(flow)
    _tournament, match_id = await match_with(flow, people)

    flow.act_as(None)
    res = await flow.get(f"/api/matches/{match_id}/page")
    assert res.status_code == 200, res.text
    sides = {row["display_name"]: row for row in res.json()["participants"]}
    assert sides["zu"]["user"] is None, "verborgen: kein Bild, kein Benutzername, keine Kennung"
    assert sides["offen"]["user"] == {"avatar_url": face("offen")}, "gelistet: nur das Bild"
    for key in ("zu", "offen"):
        assert people[key]["username"] not in res.text and people[key]["id"] not in res.text, key
    assert sides["zu"]["display_name"] == "zu", "der Anzeigename bleibt wie auf der Turnierseite"
    chat = await flow.get(f"/api/matches/{match_id}/chat")
    assert chat.status_code == 200 and face("zu") not in chat.text, "auch im Matchchat kein verborgenes Bild"

    flow.act_as(people["zu"])
    sides = {row["display_name"]: row for row in (await flow.get(f"/api/matches/{match_id}/page")).json()["participants"]}
    assert sides["zu"]["user"]["avatar_url"] == face("zu"), "das eigene Bild immer"
    assert sides["offen"]["user"] == {"avatar_url": face("offen")}

    flow.act_as(await flow.add_user(role="tournament_admin", name="leitung"))
    res = await flow.get(f"/api/matches/{match_id}/page")
    sides = {row["display_name"]: row for row in res.json()["participants"]}
    assert sides["zu"]["user"]["username"] == people["zu"]["username"], "die Leitung sieht weiter, wer spielt"
    assert sides["zu"]["user"]["avatar_url"] is None and face("zu") not in res.text, "aber kein verborgenes Bild"
    assert sides["offen"]["user"]["avatar_url"] == face("offen")
