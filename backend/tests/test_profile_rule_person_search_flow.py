"""Personensuche nach der Profilregel (#2700, Entscheidung 01.12.): ``services/person_search.py``.

Direktnachricht (``/api/messages/users``), Team-Einladung (``/api/teams/{id}/invite-candidates``) und die Erwähnung im
Turnier (``/api/users/mention-search``): Private Profile findet man nur mit dem exakten Benutzernamen (ohne Groß- und
Kleinschreibung) und sieht dann nur ihn - ohne Anzeigename, Bild und ``is_club_member``. Schreiben und Einladen gehen
weiter über die Kennung. Öffentliche Profile und Kontakte wie bisher - Kontakt ist nur, wer einem selbst geschrieben
hat; das gilt auch für die Chatliste und den Chat.

Listen werden nie nach ihrer Reihenfolge verglichen (auch echtes MongoDB). Alle Namen sind erfunden, Bilder nur Pfade.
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


def face(name: str) -> str:
    return f"/uploads/probe-suche-{name}.webp"


async def person(flow, name: str, *, public: bool = True, **fields) -> dict:
    user = await flow.add_user(role="player", name=f"Probe {name}")
    fields = {"privacy_public_profile": public, "avatar_url": face(name), "username": f"suchgamer-{name}",
              "display_name": f"Suchklarname {name}", **fields}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    user.update(fields)
    return user


async def cast(flow) -> dict:
    return {"privat": await person(flow, "privat", public=False), "offen": await person(flow, "offen"),
            "ich": await person(flow, "ich")}


def by_id(rows: list[dict]) -> dict[str, dict]:
    return {row["id"]: row for row in rows}


def reduced(row: dict, user: dict) -> bool:
    """Nur der Benutzername: als angezeigter Name und als ``username``, kein Bild, kein Vereinsstatus."""
    return (row["display_name"], row["username"], row["avatar_url"], "is_club_member" in row) == (user["username"], user["username"], None, False)


@pytest.mark.asyncio
async def test_direktnachricht_private_nur_mit_exaktem_benutzernamen(flow):
    p = await cast(flow)
    flow.act_as(p["ich"])
    partial = by_id((await flow.get("/api/messages/users?q=privat")).json())
    assert p["privat"]["id"] not in partial, "privat nicht mit einem Teil des Namens"
    assert by_id((await flow.get("/api/messages/users?q=Suchklarname")).json()).keys() == {p["offen"]["id"]}, "nie über den Anzeigenamen"
    offen = by_id((await flow.get("/api/messages/users?q=offen")).json())[p["offen"]["id"]]
    assert (offen["display_name"], offen["avatar_url"]) == (p["offen"]["display_name"], face("offen")), "öffentlich wie bisher"

    res = await flow.get("/api/messages/users?q=SUCHGAMER-PRIVAT")
    assert res.status_code == 200, res.text
    found = by_id(res.json())
    assert found.keys() == {p["privat"]["id"]}, "exakt, ohne Groß- und Kleinschreibung"
    assert reduced(found[p["privat"]["id"]], p["privat"]), found
    assert p["privat"]["display_name"] not in res.text and face("privat") not in res.text
    assert found[p["privat"]["id"]]["can_message"] is True

    # Schreiben geht über die Kennung. Kontakt ist aber nur, wer einem selbst geschrieben hat (Entscheidung Runde 4):
    # solange die andere Seite nicht antwortet, bleibt es in Suche, Chatliste und Chat beim Benutzernamen.
    sent = await flow.post(f"/api/messages/direct/{p['privat']['id']}", json={"message": "Probe Hallo"})
    assert sent.status_code == 200, sent.text
    assert reduced(sent.json()["recipient"], p["privat"]), sent.json()["recipient"]
    assert p["privat"]["id"] not in by_id((await flow.get("/api/messages/users?q=privat")).json()), "kein Kontakt: nicht mit einem Teil"
    assert reduced(by_id((await flow.get("/api/messages/users?q=suchgamer-privat")).json())[p["privat"]["id"]], p["privat"])
    chats = await flow.get("/api/messages/conversations")
    assert [reduced(row["user"], p["privat"]) for row in chats.json()] == [True], chats.text
    assert reduced(chats.json()[0]["latest_message"]["recipient"], p["privat"])
    thread = await flow.get(f"/api/messages/direct/{p['privat']['id']}")
    assert reduced(thread.json()["user"], p["privat"]), thread.json()["user"]
    overview = await flow.get("/api/chats")
    direct = [item for item in overview.json()["items"] if item["kind"] == "direct"]
    assert [(item["title"], item["image"]) for item in direct] == [(p["privat"]["username"], None)], direct
    for res in (chats, thread, overview):
        assert p["privat"]["display_name"] not in res.text and face("privat") not in res.text

    # Hat die Person zurückgeschrieben, ist sie ein Kontakt und steht wie bisher da.
    flow.act_as(p["privat"])
    reply = await flow.post(f"/api/messages/direct/{p['ich']['id']}", json={"message": "Probe Antwort"})
    assert reply.status_code == 200, reply.text
    flow.act_as(p["ich"])
    contact = by_id((await flow.get("/api/messages/users?q=privat")).json())[p["privat"]["id"]]
    assert (contact["display_name"], contact["avatar_url"]) == (p["privat"]["display_name"], face("privat")), "Kontakt wie bisher"
    chats = (await flow.get("/api/messages/conversations")).json()
    assert {(row["user"]["display_name"], row["user"]["avatar_url"]) for row in chats} == {(p["privat"]["display_name"], face("privat"))}
    thread = (await flow.get(f"/api/messages/direct/{p['privat']['id']}")).json()
    assert thread["user"]["display_name"] == p["privat"]["display_name"]


@pytest.mark.asyncio
async def test_wer_mir_geschrieben_hat_sieht_mich_nicht_dadurch(flow):
    """Kontakt gilt nur in eine Richtung: Wer einer privaten Person schreibt, macht sich selbst für sie sichtbar,
    nicht sie für sich."""
    p = await cast(flow)
    flow.act_as(p["privat"])
    assert (await flow.post(f"/api/messages/direct/{p['offen']['id']}", json={"message": "Probe Hallo"})).status_code == 200
    flow.act_as(p["offen"])
    chats = (await flow.get("/api/messages/conversations")).json()
    assert [row["user"]["display_name"] for row in chats] == [p["privat"]["display_name"]], "privat hat mir geschrieben"
    flow.act_as(p["privat"])
    mine = (await flow.get("/api/messages/conversations")).json()
    assert [row["user"]["display_name"] for row in mine] == [p["offen"]["display_name"]], "öffentlich wie bisher"


async def search_urls(flow, p) -> dict[str, str]:
    """Die drei Suchen mit „q=“ am Ende: Direktnachricht, Team-Einladung, Erwähnung im Turnier."""
    tournament = await flow.create_tournament(status="live")
    for key in ("privat", "offen", "ich"):
        await flow.register(tournament, p[key])
    flow.act_as(p["ich"])
    created = await flow.post("/api/teams", json={"name": "Probe Suchrudel", "tag": "PSR"})
    assert created.status_code == 200, created.text
    return {"nachricht": "/api/messages/users?q=", "einladung": f"/api/teams/{created.json()['id']}/invite-candidates?q=",
            "erwaehnung": f"/api/users/mention-search?scope=tournament&scope_id={tournament['id']}&q="}


@pytest.mark.asyncio
async def test_ein_at_am_anfang_zaehlt_nicht(flow):
    """„@name“ sucht wie „name“ - überall (Runde 4)."""
    p = await cast(flow)
    urls = await search_urls(flow, p)
    exact = {label: by_id((await flow.get(f"{url}%40SUCHGAMER-privat")).json()) for label, url in urls.items()}
    assert {label: list(rows) for label, rows in exact.items()} == {label: [p["privat"]["id"]] for label in urls}
    assert all(reduced(rows[p["privat"]["id"]], p["privat"]) for rows in exact.values())
    partial = {label: p["offen"]["id"] in by_id((await flow.get(f"{url}%40offen")).json()) for label, url in urls.items()}
    assert partial == {label: True for label in urls}


@pytest.mark.asyncio
async def test_die_suchen_haben_ein_limit_je_konto(flow, still_rate_limit_clock):
    """Je Minute und Konto (Runden 4 und 5): Streng (30) zählt nur, wo private Treffer über den exakten Namen möglich sind -
    Direktnachricht und Team-Einladung. Erwähnungen und die Leitung haben eine deutlich höhere Grenze (120). Die Uhr der
    Drosselung steht (``still_rate_limit_clock``) - ein Minutenwechsel mitten im Test ändert nichts."""
    p = await cast(flow)
    urls = await search_urls(flow, p)
    for label, limit in (("nachricht", 30), ("einladung", 30), ("erwaehnung", 120)):
        first = [(await flow.get(f"{urls[label]}suchgamer-{i:03d}")).status_code for i in range(limit)]
        assert first == [200] * limit, label
        assert (await flow.get(f"{urls[label]}suchgamer-x")).status_code == 429, label

    flow.act_as(await flow.add_staff("Probe Leitung"))
    lead = [(await flow.get(f"{urls['nachricht']}suchgamer-{i:03d}")).status_code for i in range(31)]
    assert lead == [200] * 31, "die Leitung hat die höhere Grenze"


@pytest.mark.asyncio
async def test_team_einladung_private_nur_mit_exaktem_benutzernamen(flow):
    p = await cast(flow)
    flow.act_as(p["ich"])
    created = await flow.post("/api/teams", json={"name": "Probe Suchrudel", "tag": "PSR"})
    assert created.status_code == 200, created.text
    team_id = created.json()["id"]
    url = f"/api/teams/{team_id}/invite-candidates"
    assert p["privat"]["id"] not in by_id((await flow.get(f"{url}?q=privat")).json())
    assert p["privat"]["id"] not in by_id((await flow.get(url)).json()), "ohne Suchwort keine privaten Profile"
    assert p["offen"]["id"] in by_id((await flow.get(f"{url}?q=offen")).json())

    res = await flow.get(f"{url}?q=suchgamer-PRIVAT")
    found = by_id(res.json())
    assert found.keys() == {p["privat"]["id"]} and reduced(found[p["privat"]["id"]], p["privat"]), found
    assert "privacy_public_profile" not in res.text and "anonymized_at" not in res.text, "Entscheidungsfelder bleiben im Server"
    invited = await flow.post(f"/api/teams/{team_id}/invites", json={"user_id": p["privat"]["id"]})
    assert invited.status_code == 200, invited.text
    again = by_id((await flow.get(f"{url}?q=suchgamer-privat")).json())[p["privat"]["id"]]
    assert again["has_pending_invite"] is True


@pytest.mark.asyncio
async def test_erwaehnung_im_turnier_private_nur_mit_exaktem_benutzernamen(flow):
    p = await cast(flow)
    tournament = await flow.create_tournament(status="live")
    for key in ("privat", "offen", "ich"):
        await flow.register(tournament, p[key])
    flow.act_as(p["ich"])
    url = f"/api/users/mention-search?scope=tournament&scope_id={tournament['id']}&q="
    partial = by_id((await flow.get(f"{url}suchgamer")).json())
    assert partial.keys() == {p["offen"]["id"], p["ich"]["id"]}, "private nicht mit einem Teil des Namens"
    found = by_id((await flow.get(f"{url}SUCHGAMER-privat")).json())
    assert found.keys() == {p["privat"]["id"]} and reduced(found[p["privat"]["id"]], p["privat"]), found

    # Die Turnierleitung findet wie bisher alle Beteiligten.
    flow.act_as(await flow.add_staff("Probe Leitung"))
    staff = by_id((await flow.get(f"{url}suchgamer")).json())
    assert staff[p["privat"]["id"]]["display_name"] == p["privat"]["display_name"]


# ------------------------------------------------------------------ Listen mit der Kennung aus der Suche (Runde 5)

@pytest.mark.asyncio
async def test_listen_mit_fremder_kennung_folgen_der_profilregel(flow):
    """Mit der echten Kennung aus der exakten Suche: Freundschaftsanfrage, Blockliste und offene Team-Einladungen zeigen
    ein privates Profil nur mit dem Benutzernamen - bis es ein Kontakt ist. Eine Freundschaft zählt erst nach der Annahme."""
    p = await cast(flow)
    privat = p["privat"]
    flow.act_as(p["ich"])
    target = (await flow.get("/api/messages/users?q=suchgamer-privat")).json()[0]["id"]
    assert target == privat["id"]

    assert (await flow.post(f"/api/friends/{target}/request")).status_code == 200
    friends = await flow.get("/api/friends")
    rows = friends.json()
    assert [reduced(row["user"], privat) for row in rows["outgoing"]] == [True], rows["outgoing"]
    assert [reduced(row["user"], privat) for row in rows["history"]] == [True]

    team = (await flow.post("/api/teams", json={"name": "Probe Listenrudel", "tag": "PLR"})).json()
    assert (await flow.post(f"/api/teams/{team['id']}/invites", json={"user_id": target})).status_code == 200
    invites = await flow.get(f"/api/teams/{team['id']}/invites")
    assert [reduced(row["user"], privat) for row in invites.json()] == [True], invites.json()
    assert invites.json()[0]["inviter"]["display_name"] == p["ich"]["display_name"], "die eigene Person wie bisher"

    assert (await flow.post(f"/api/moderation/blocks/{target}")).status_code == 200
    blocks = await flow.get("/api/moderation/blocks")
    assert [reduced(row["user"], privat) for row in blocks.json()] == [True], blocks.json()
    for res in (friends, invites, blocks):
        assert privat["display_name"] not in res.text and face("privat") not in res.text
    assert (await flow.client.request("DELETE", f"/api/moderation/blocks/{target}")).status_code == 200

    # Die angenommene Freundschaft ist ein Kontakt: dann wie bisher, auch in Blockliste und Einladungen.
    assert (await flow.post(f"/api/friends/{target}/request")).status_code == 200
    flow.act_as(privat)
    incoming = (await flow.get("/api/friends")).json()["incoming"]
    assert [row["user"]["display_name"] for row in incoming] == [p["ich"]["display_name"]], "wer anfragt, zeigt sich"
    assert (await flow.post(f"/api/friends/{incoming[0]['id']}/accept")).status_code == 200
    flow.act_as(p["ich"])
    accepted = (await flow.get("/api/friends")).json()["friends"]
    assert [(row["user"]["display_name"], row["user"]["avatar_url"]) for row in accepted] == [(privat["display_name"], face("privat"))]
    again = (await flow.get(f"/api/teams/{team['id']}/invites")).json()
    assert again[0]["user"]["display_name"] == privat["display_name"]
