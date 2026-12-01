"""Turnier-Chat nach der Profilregel (#2700, Runde 5): ``routes/tournament_chat_routes.py``, ``routes/chat_routes.py``.

Wer den Chat liest, ohne das Turnier zu leiten, sieht eine Person ohne gelistetes Profil mit dem Benutzernamen - ohne
Anzeigename, Bild und echte Kennung (statt ihrer eine Ersatzkennung je Turnier). Gelistete Profile und die eigenen
Nachrichten wie bisher. Dasselbe gilt für die Benachrichtigungen „Neue Turniernachricht“ und „Erwähnung“ und für die
Vorschau in der Liste der Chats. Die Leitung des Turniers sieht Namen und Kennungen wie bisher. Melden aus der App geht mit
der Ersatzkennung weiter. Team- und Match-Chat bleiben, wie sie sind.

Alle Namen sind erfunden, Bilder nur Pfade. Listen werden nie nach ihrer Reihenfolge verglichen.
"""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def person(flow, name: str, *, public: bool) -> dict:
    user = await flow.add_user(role="player", name=f"Probe {name}")
    fields = {"privacy_public_profile": public, "avatar_url": f"/uploads/probe-chat-{name}.webp", "username": f"chatgamer-{name}",
              "display_name": f"Chatklarname {name}"}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    user.update(fields)
    return user


async def world(flow) -> dict:
    tournament = await flow.create_tournament(status="live", show_chat=True)
    people = {"privat": await person(flow, "privat", public=False), "offen": await person(flow, "offen", public=True),
              "ich": await person(flow, "ich", public=False)}
    for user in people.values():
        await flow.register(tournament, user)
    for key, text in (("privat", "Probe von privat"), ("offen", "Probe von offen"), ("ich", "Probe von mir @chatgamer-offen")):
        flow.act_as(people[key])
        res = await flow.post(f"/api/tournaments/{tournament['id']}/chat", json={"message": text})
        assert res.status_code == 200, res.text
    return {"t": tournament, **people}


def by_text(rows: list[dict]) -> dict[str, dict]:
    return {row["message"]: row for row in rows}


@pytest.mark.asyncio
async def test_der_turnier_chat_zeigt_fremde_nach_der_profilregel(flow):
    w = await world(flow)
    flow.act_as(w["ich"])
    res = await flow.get(f"/api/tournaments/{w['t']['id']}/chat")
    assert res.status_code == 200, res.text
    rows = by_text(res.json())
    hidden = rows["Probe von privat"]
    assert (hidden["author"]["display_name"], hidden["author"].get("username"), hidden["author"]["avatar_url"]) == (
        w["privat"]["username"], None, None)
    assert hidden["author"]["id"].startswith("anon-") and hidden["user_id"] == hidden["author"]["id"]
    assert w["privat"]["id"] not in res.text and w["privat"]["display_name"] not in res.text
    shown = rows["Probe von offen"]
    assert (shown["author"]["display_name"], shown["user_id"]) == (w["offen"]["display_name"], w["offen"]["id"]), "gelistet wie bisher"
    mine = rows["Probe von mir @chatgamer-offen"]
    assert (mine["user_id"], mine["author"]["display_name"], mine.get("own")) == (w["ich"]["id"], w["ich"]["display_name"], True)

    # Die Leitung des Turniers wie bisher.
    flow.act_as(await flow.add_staff("Probe Leitung"))
    lead = by_text((await flow.get(f"/api/tournaments/{w['t']['id']}/chat")).json())
    assert (lead["Probe von privat"]["user_id"], lead["Probe von privat"]["author"]["display_name"]) == (
        w["privat"]["id"], w["privat"]["display_name"])


@pytest.mark.asyncio
async def test_benachrichtigungen_und_chatliste_nennen_den_benutzernamen(flow):
    w = await world(flow)
    notes = await flow.db.notifications.find({"user_id": w["ich"]["id"], "kind": "tournament_chat_message"}, {"_id": 0}).to_list(20)
    bodies = [note["body"] for note in notes]
    assert f"{w['privat']['username']}: Probe von privat" in bodies, bodies
    assert not any(w["privat"]["display_name"] in body for body in bodies), bodies

    # „ich“ (privat) hat „offen“ erwähnt.
    mention = await flow.db.notifications.find_one({"user_id": w["offen"]["id"], "kind": "tournament_chat_mention"}, {"_id": 0})
    assert mention["body"].startswith(f"{w['ich']['username']} hat dich erwähnt"), mention["body"]

    flow.act_as(w["privat"])
    assert (await flow.post(f"/api/tournaments/{w['t']['id']}/chat", json={"message": "Zuletzt von privat"})).status_code == 200
    flow.act_as(w["ich"])
    overview = (await flow.get("/api/chats")).json()["items"]
    item = next(row for row in overview if row["kind"] == "tournament")
    assert item["last_message"]["author"] == w["privat"]["username"]
    assert item["last_message"]["author_id"] != w["privat"]["id"]


@pytest.mark.asyncio
async def test_melden_aus_der_app_geht_mit_der_ersatzkennung(flow):
    w = await world(flow)
    flow.act_as(w["ich"])
    hidden = by_text((await flow.get(f"/api/tournaments/{w['t']['id']}/chat")).json())["Probe von privat"]
    details = f"Das gehört nicht hierher\n\nGemeldete Nachricht ({hidden['id']}): „Probe von privat“"
    res = await flow.post("/api/moderation/reports", json={"target_user_id": hidden["user_id"], "category": "spam", "details": details})
    assert res.status_code == 200, res.text
    # Die Antwort verrät die echte Kennung nicht - gespeichert ist die Person dahinter.
    assert res.json()["report"]["target_user_id"] == hidden["user_id"]
    assert w["privat"]["id"] not in res.text
    report = await flow.db.user_reports.find_one({"reporter_id": w["ich"]["id"]}, {"_id": 0})
    assert (report["target_user_id"], report["message_kind"]) == (w["privat"]["id"], "tournament")
