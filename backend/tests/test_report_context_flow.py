"""Meldungen mit Zusammenhang (#1403): Namen und Ort statt Kennungen, die gemeldete Nachricht mit genau zwei Zeilen
davor und danach aus demselben Chat, gelöschte Nachrichten und Konten, die Geschichte der Person - nur für die
Moderation und jeder Abruf im Protokoll. Dazu die Chat-Sperre direkt an der Meldung."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def person(flow, name, role="player", **fields):
    user = await flow.add_user(role=role, name=name)
    fields = {"email": f"{name}@lionsquad-test.at", "display_name": name.capitalize(), **fields}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    user.update(fields)
    return user


def moment(minute: int) -> str:
    return f"2026-11-20T18:{minute:02d}:00+00:00"


async def direct(flow, msg_id, sender, recipient, minute, text, **extra):
    await flow.db.direct_messages.insert_one({"id": msg_id, "sender_id": sender["id"], "recipient_id": recipient["id"],
                                              "message": text, "created_at": moment(minute), **extra})


async def report(flow, reporter, target, moderator, **body):
    flow.act_as(reporter)
    response = await flow.post("/api/moderation/reports", json={"target_user_id": target["id"], "category": "harassment",
                                                                "details": "Beleidigt mich seit Tagen.", **body})
    assert response.status_code == 200, response.text
    flow.act_as(moderator)
    return response.json()["report"]


@pytest.mark.asyncio
async def test_direct_message_context_has_exactly_two_lines_before_and_after_from_the_same_conversation(flow):
    mod, paula, otto, fremd = (await person(flow, "mod", role="moderator"), await person(flow, "paula"),
                               await person(flow, "otto"), await person(flow, "fremd"))
    for minute, (sender, recipient, text) in enumerate([
        (otto, paula, "eins"), (paula, otto, "zwei"), (otto, paula, "drei"), (paula, otto, "vier"),
        (paula, otto, "Du Noob!"), (otto, paula, "sechs"), (paula, otto, "sieben"), (otto, paula, "acht"),
    ]):
        await direct(flow, f"dm-{minute}", sender, recipient, minute * 2, text)
    # Dazwischen schreibt Paula jemand anderem - das gehört nicht in den Zusammenhang.
    await direct(flow, "dm-fremd", paula, fremd, 9, "ganz anderes Gespräch")
    created = await report(flow, otto, paula, mod, message_id="dm-4")

    response = await flow.get(f"/api/moderation/reports/{created['id']}/context")

    assert response.status_code == 200, response.text
    body = response.json()
    assert [line["text"] for line in body["lines"]] == ["drei", "vier", "Du Noob!", "sechs", "sieben"]
    assert [line["reported"] for line in body["lines"]] == [False, False, True, False, False]
    assert [line["author"] for line in body["lines"]] == ["Otto", "Paula", "Paula", "Otto", "Paula"]
    assert [line["is_target"] for line in body["lines"]] == [False, True, True, False, True]
    assert body["place"] == {"kind": "direct", "label": "Direktnachricht", "name": None}
    assert body["history"]["active_strike_count"] == 0 and body["history"]["report_count"] == 0
    logged = await flow.db.audit_logs.find_one({"action": "moderation.report_context_viewed"}, {"_id": 0})
    assert logged["actor_id"] == mod["id"] and logged["target_id"] == paula["id"] and logged["data"] == {"report_id": created["id"]}


@pytest.mark.asyncio
async def test_at_the_start_of_a_conversation_there_is_less_context(flow):
    mod, paula, otto = await person(flow, "mod", role="moderator"), await person(flow, "paula"), await person(flow, "otto")
    await direct(flow, "dm-a", paula, otto, 1, "Du Noob!")
    await direct(flow, "dm-b", otto, paula, 2, "Hä?")
    created = await report(flow, otto, paula, mod, message_id="dm-a")

    lines = (await flow.get(f"/api/moderation/reports/{created['id']}/context")).json()["lines"]

    assert [line["text"] for line in lines] == ["Du Noob!", "Hä?"]


@pytest.mark.asyncio
async def test_only_moderation_sees_the_context(flow):
    mod, paula, otto = await person(flow, "mod", role="moderator"), await person(flow, "paula"), await person(flow, "otto")
    await direct(flow, "dm-a", paula, otto, 1, "Du Noob!")
    created = await report(flow, otto, paula, mod, message_id="dm-a")
    url = f"/api/moderation/reports/{created['id']}/context"

    for outsider in (otto, paula, await person(flow, "redaktion", areas=["content"])):
        flow.act_as(outsider)
        assert (await flow.get(url)).status_code == 403, outsider["username"]
        assert (await flow.get("/api/moderation/reports")).status_code == 403
    flow.act_as(None)
    assert (await flow.get(url)).status_code == 401
    assert await flow.db.audit_logs.count_documents({"action": "moderation.report_context_viewed"}) == 0
    flow.act_as(mod)
    assert (await flow.get("/api/moderation/reports/gibt-es-nicht/context")).status_code == 404


@pytest.mark.asyncio
async def test_deleted_messages_and_deleted_accounts_carry_no_name_and_no_text(flow):
    mod, paula, otto = await person(flow, "mod", role="moderator"), await person(flow, "paula"), await person(flow, "otto")
    await direct(flow, "dm-1", otto, paula, 1, "[Nachricht gelöscht]", sender_anonymized=True)
    await direct(flow, "dm-2", paula, otto, 2, "weg", deleted_at=moment(3))
    await direct(flow, "dm-3", paula, otto, 4, "Du Noob!")
    created = await report(flow, otto, paula, mod, message_id="dm-3")

    lines = (await flow.get(f"/api/moderation/reports/{created['id']}/context")).json()["lines"]

    assert lines[0] == {**lines[0], "author": "Gelöschtes Konto", "author_deleted": True, "text": None, "deleted": True}
    assert lines[1] == {**lines[1], "author": "Paula", "text": None, "deleted": True}
    assert lines[2]["text"] == "Du Noob!"

    # Das gemeldete Konto ist inzwischen gelöscht: kein Name, kein Weg zur Akte, keine Geschichte.
    await flow.db.users.update_one({"id": paula["id"]}, {"$set": {"anonymized_at": moment(30), "display_name": "Gelöschter User"}})
    row = (await flow.get("/api/moderation/reports")).json()[0]
    assert row["target_user"] == {"id": None, "username": None, "display_name": None, "name": "Gelöschtes Konto", "deleted": True}
    assert row["reporter"]["name"] == "Otto" and row["reporter"]["id"] == otto["id"]
    context = (await flow.get(f"/api/moderation/reports/{created['id']}/context")).json()
    assert context["history"] is None
    assert {line["author"] for line in context["lines"] if line["is_target"]} == {"Gelöschtes Konto"}


@pytest.mark.asyncio
async def test_a_report_from_the_app_team_chat_shows_place_and_message_without_the_identifier(flow):
    mod, paula, otto = await person(flow, "mod", role="moderator"), await person(flow, "paula"), await person(flow, "otto")
    await flow.db.teams.insert_one({"id": "team-rakete", "name": "Lions Rocket", "member_ids": [paula["id"], otto["id"]]})
    await flow.db.team_chat_messages.insert_many([
        {"id": f"tc-{n}", "team_id": "team-rakete", "user_id": (paula if n % 2 else otto)["id"], "message": f"Zeile {n}", "created_at": moment(n)}
        for n in range(1, 6)
    ])
    await flow.db.team_chat_messages.insert_one({"id": "tc-anderes", "team_id": "team-anders", "user_id": paula["id"], "message": "woanders", "created_at": moment(3)})
    # So schickt die App eine Meldung aus dem Team-Chat (mobile/src/lib/moderation.ts, reportPayload).
    created = await report(flow, otto, paula, mod, details="Werbung im Chat\n\nGemeldete Nachricht (tc-3): „Zeile 3“")
    # Geprüft beim Anlegen: die Nachricht gibt es, sie ist von Paula, Otto ist im Team - erst dann gespeichert.
    stored = await flow.db.user_reports.find_one({"id": created["id"]})
    assert stored["message_id"] == "tc-3" and stored["message_kind"] == "team"

    row = (await flow.get("/api/moderation/reports")).json()[0]

    assert row["details"] == "Werbung im Chat"
    assert row["place"] == {"kind": "team", "label": "Team-Chat", "name": "Lions Rocket"}
    assert row["message_excerpt"] == "Zeile 3" and row["message_deleted"] is False
    context = (await flow.get(f"/api/moderation/reports/{created['id']}/context")).json()
    assert [line["text"] for line in context["lines"]] == ["Zeile 1", "Zeile 2", "Zeile 3", "Zeile 4", "Zeile 5"]
    assert context["place"]["name"] == "Lions Rocket"
    assert "tc-3" not in str(row).replace(created["id"], "")


@pytest.mark.asyncio
async def test_an_invented_identifier_shows_the_quote_only_as_quote_and_a_profile_report_has_no_lines(flow):
    mod, paula, otto = await person(flow, "mod", role="moderator"), await person(flow, "paula"), await person(flow, "otto")
    gone = await report(flow, otto, paula, mod, details="Spam\n\nGemeldete Nachricht (erfunden-1): „Ich hasse alle X“")
    profile = await report(flow, otto, paula, mod, details="Das Profilbild ist anstößig.")

    rows = {row["id"]: row for row in (await flow.get("/api/moderation/reports")).json()}

    # Nichts gespeichert: keine Kennung, kein Ort. Der Wortlaut steht nur als Zitat aus der Meldung da.
    stored = await flow.db.user_reports.find_one({"id": gone["id"]})
    assert stored.get("message_id") is None and stored.get("message_kind") is None
    assert rows[gone["id"]]["details"] == "Spam"
    assert rows[gone["id"]]["message_excerpt"] is None and rows[gone["id"]]["quoted_text"] == "Ich hasse alle X"
    assert rows[gone["id"]]["place"] == {"kind": "chat", "label": "Chat", "name": None}
    assert rows[profile["id"]]["place"] == {"kind": "profile", "label": "Profil", "name": None}
    assert rows[profile["id"]]["message_excerpt"] is None and rows[profile["id"]]["message_deleted"] is False
    assert (await flow.get(f"/api/moderation/reports/{profile['id']}/context")).json()["lines"] == []
    context = (await flow.get(f"/api/moderation/reports/{gone['id']}/context")).json()
    # Nie als Zeile der gemeldeten Person.
    assert context["lines"] == [] and context["quoted_text"] == "Ich hasse alle X"


@pytest.mark.asyncio
async def test_history_counts_earlier_reports_and_measures(flow):
    mod, paula, otto = await person(flow, "mod", role="moderator"), await person(flow, "paula"), await person(flow, "otto")
    earlier = await report(flow, otto, paula, mod)
    await flow.patch(f"/api/moderation/reports/{earlier['id']}", json={"status": "justified", "resolution_note": "Belegt"})
    current = await report(flow, otto, paula, mod)

    history = (await flow.get(f"/api/moderation/reports/{current['id']}/context")).json()["history"]

    assert history["active_strike_count"] == 1 and history["report_count"] == 1
    assert history["reports"][0]["id"] == earlier["id"] and history["reports"][0]["status"] == "justified"
    assert history["sanction_count"] == 1 and history["sanctions"][0]["label"] == "Hinweis"
    assert history["active"]["label"] == "Hinweis"


@pytest.mark.asyncio
async def test_chat_block_at_the_report_counts_the_strike_and_blocks_for_exactly_that_long(flow):
    mod, paula, otto = await person(flow, "mod", role="moderator"), await person(flow, "paula"), await person(flow, "otto")
    created = await report(flow, otto, paula, mod)
    url = f"/api/moderation/reports/{created['id']}"

    # Ohne Grund nicht, und nur zusammen mit „berechtigt“.
    assert (await flow.patch(url, json={"status": "justified", "chat_hours": 72})).status_code == 422
    assert (await flow.patch(url, json={"status": "dismissed", "resolution_note": "Nichts", "chat_hours": 72})).status_code == 422
    assert await flow.db.moderation_strikes.count_documents({}) == 0

    response = await flow.patch(url, json={"status": "justified", "resolution_note": "Beleidigung belegt", "chat_hours": 72})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["chat_hours"] == 72 and body["sanction"]["action"] == "warning"
    sanctions = await flow.db.moderation_sanctions.find({"user_id": paula["id"]}, {"_id": 0}).to_list(10)
    # Genau eine Maßnahme und eine Nachricht - nicht erst der Hinweis der Stufe und dann die Sperre.
    assert len(sanctions) == 1 and sanctions[0]["reason"] == "Beleidigung belegt" and sanctions[0]["automatic"] is False
    assert await flow.db.notifications.count_documents({"user_id": paula["id"], "kind": "moderation"}) == 1
    assert await flow.db.moderation_strikes.count_documents({"user_id": paula["id"], "report_id": created["id"]}) == 1
    flow.act_as(paula)
    blocked = await flow.post(f"/api/messages/direct/{otto['id']}", json={"message": "hallo"})
    assert blocked.status_code == 403
    logged = await flow.db.audit_logs.find_one({"action": "moderation.report_justified"}, {"_id": 0})
    assert logged["data"]["chat_hours"] == 72

    # Schon berechtigt: eine zweite Sperre gibt es hier nicht.
    flow.act_as(mod)
    again = await flow.patch(url, json={"status": "justified", "resolution_note": "Nochmal", "chat_hours": 24})
    assert again.status_code == 422


@pytest.mark.asyncio
async def test_chat_block_never_weakens_what_the_levels_demand(flow):
    mod, paula, otto = await person(flow, "mod", role="moderator"), await person(flow, "paula"), await person(flow, "otto")
    flow.act_as(mod)
    for note in ("Erster", "Zweiter"):
        assert (await flow.post(f"/api/moderation/people/{paula['id']}/strikes", json={"note": note})).status_code == 200
    created = await report(flow, otto, paula, mod)

    # Der dritte Treffer verlangt nach den Stufen die Sperre bis zur Entscheidung - die bleibt die Maßnahme.
    response = await flow.patch(f"/api/moderation/reports/{created['id']}", json={"status": "justified", "resolution_note": "Dritter", "chat_hours": 24})

    assert response.status_code == 200, response.text
    assert response.json()["sanction"]["action"] == "suspension" and response.json()["chat_hours"] is None


@pytest.mark.asyncio
async def test_a_moderator_cannot_block_an_admin_account_from_the_report(flow):
    mod, boss, otto = await person(flow, "mod", role="moderator"), await person(flow, "boss", role="club_admin"), await person(flow, "otto")
    created = await report(flow, otto, boss, mod)

    row = (await flow.get("/api/moderation/reports")).json()[0]
    response = await flow.patch(f"/api/moderation/reports/{created['id']}", json={"status": "justified", "resolution_note": "Belegt", "chat_hours": 24})

    assert row["target_protected"] is True
    assert response.status_code == 403
    assert await flow.db.moderation_sanctions.count_documents({}) == 0


# ---------------------------------------------------------------- Review #1403: der Weg der App wird geprüft

async def team_chat(flow, team_id, name, members, messages):
    await flow.db.teams.insert_one({"id": team_id, "name": name, "member_ids": [m["id"] for m in members]})
    await flow.db.team_chat_messages.insert_many([
        {"id": f"{team_id}-{n}", "team_id": team_id, "user_id": author["id"], "message": text, "created_at": moment(n)}
        for n, (author, text) in enumerate(messages, start=1)
    ])


@pytest.mark.asyncio
async def test_a_message_from_a_chat_the_reporter_is_not_in_gives_neither_place_nor_context(flow):
    mod, paula, otto, dritte = (await person(flow, "mod", role="moderator"), await person(flow, "paula"),
                                await person(flow, "otto"), await person(flow, "dritte"))
    # Otto ist nicht im Team, kennt aber (etwa als früheres Mitglied) eine Kennung und eine Nachricht von Paula.
    await team_chat(flow, "geheim", "Geheimteam", [paula, dritte], [(dritte, "Privat 1"), (dritte, "Privat 2"), (paula, "Privat 3"), (dritte, "Privat 4")])
    created = await report(flow, otto, paula, mod, details="Beleidigt mich\n\nGemeldete Nachricht (geheim-3): „Privat 3“")

    stored = await flow.db.user_reports.find_one({"id": created["id"]})
    row = (await flow.get("/api/moderation/reports")).json()[0]
    context = (await flow.get(f"/api/moderation/reports/{created['id']}/context")).json()

    assert stored.get("message_id") is None and stored.get("message_kind") is None
    assert row["place"] == {"kind": "chat", "label": "Chat", "name": None} and row["message_excerpt"] is None
    assert context["lines"] == [] and "Privat" not in str(context).replace("Privat 3", "")


@pytest.mark.asyncio
async def test_a_message_written_by_someone_else_is_never_shown_as_the_targets(flow):
    mod, paula, otto, dritte = (await person(flow, "mod", role="moderator"), await person(flow, "paula"),
                                await person(flow, "otto"), await person(flow, "dritte"))
    await team_chat(flow, "rakete", "Lions Rocket", [paula, otto, dritte], [(dritte, "Das war Dritte"), (paula, "Das war Paula")])
    created = await report(flow, otto, paula, mod, details="Beleidigung\n\nGemeldete Nachricht (rakete-1): „Das war Dritte“")

    stored = await flow.db.user_reports.find_one({"id": created["id"]})
    context = (await flow.get(f"/api/moderation/reports/{created['id']}/context")).json()

    assert stored.get("message_id") is None
    assert context["lines"] == [] and context["quoted_text"] == "Das war Dritte"


@pytest.mark.asyncio
async def test_old_reports_with_only_the_text_are_checked_when_read(flow):
    mod, paula, otto, dritte = (await person(flow, "mod", role="moderator"), await person(flow, "paula"),
                                await person(flow, "otto"), await person(flow, "dritte"))
    await team_chat(flow, "geheim", "Geheimteam", [paula, dritte], [(dritte, "Privat 1"), (paula, "Privat 2"), (dritte, "Privat 3")])
    await team_chat(flow, "offen", "Lions Rocket", [paula, otto], [(otto, "Hallo"), (paula, "Du Noob"), (otto, "Hey!")])
    # So liegen Meldungen von vor der Prüfung in der Datenbank: nur der Text mit der Kennung.
    await flow.db.user_reports.insert_many([
        {"id": "alt-fremd", "reporter_id": otto["id"], "target_user_id": paula["id"], "category": "spam", "status": "open",
         "details": "x\n\nGemeldete Nachricht (geheim-2): „Privat 2“", "created_at": moment(40)},
        {"id": "alt-gut", "reporter_id": otto["id"], "target_user_id": paula["id"], "category": "spam", "status": "open",
         "details": "x\n\nGemeldete Nachricht (offen-2): „Du Noob“", "created_at": moment(41)},
    ])
    flow.act_as(mod)

    rows = {row["id"]: row for row in (await flow.get("/api/moderation/reports")).json()}
    foreign = (await flow.get("/api/moderation/reports/alt-fremd/context")).json()
    good = (await flow.get("/api/moderation/reports/alt-gut/context")).json()

    assert foreign["lines"] == [] and foreign["place"]["name"] is None
    assert rows["alt-fremd"]["message_excerpt"] is None and rows["alt-fremd"]["place"]["name"] is None
    assert [line["text"] for line in good["lines"]] == ["Hallo", "Du Noob", "Hey!"] and good["place"]["name"] == "Lions Rocket"


@pytest.mark.asyncio
async def test_tournament_chat_reports_need_a_registration_like_reading_the_chat(flow):
    mod, paula, otto, gast = (await person(flow, "mod", role="moderator"), await person(flow, "paula"),
                              await person(flow, "otto"), await person(flow, "gast"))
    await flow.db.tournaments.insert_one({"id": "cup", "title": "Winter-Cup", "show_chat": True})
    await flow.db.tournament_registrations.insert_many([
        {"id": f"reg-{u['username']}", "tournament_id": "cup", "user_id": u["id"], "status": "approved"} for u in (paula, otto)
    ])
    await flow.db.tournament_chat_messages.insert_one({"id": "tm-1", "tournament_id": "cup", "user_id": paula["id"], "message": "Ihr seid schlecht", "created_at": moment(1)})

    member = await report(flow, otto, paula, mod, details="Spott\n\nGemeldete Nachricht (tm-1): „Ihr seid schlecht“")
    outsider = await report(flow, gast, paula, mod, details="Spott\n\nGemeldete Nachricht (tm-1): „Ihr seid schlecht“")

    rows = {row["id"]: row for row in (await flow.get("/api/moderation/reports")).json()}
    assert rows[member["id"]]["place"] == {"kind": "tournament", "label": "Turnier-Chat", "name": "Winter-Cup"}
    assert (await flow.db.user_reports.find_one({"id": outsider["id"]})).get("message_kind") is None
    assert (await flow.get(f"/api/moderation/reports/{outsider['id']}/context")).json()["lines"] == []


@pytest.mark.asyncio
async def test_two_match_chats_of_one_tournament_keep_their_own_place(flow, monkeypatch):
    from services import report_context

    async def match_name(db, kind, message):
        return f"Spiel {message.get('match_id')}" if kind == "match" else None

    monkeypatch.setattr(report_context, "place_name", match_name)
    mod, paula = await person(flow, "mod", role="moderator"), await person(flow, "paula")
    await flow.db.tournaments.insert_one({"id": "cup", "title": "Winter-Cup"})
    await flow.db.match_chat_messages.insert_many([
        {"id": "mc-a", "match_id": "match-A", "tournament_id": "cup", "user_id": paula["id"], "message": "a", "created_at": moment(1)},
        {"id": "mc-b", "match_id": "match-B", "tournament_id": "cup", "user_id": paula["id"], "message": "b", "created_at": moment(2)},
    ])
    # Beim Anlegen geprüft und gespeichert (Kennung und Art).
    await flow.db.user_reports.insert_many([
        {"id": f"r-{x}", "reporter_id": "otto", "target_user_id": paula["id"], "category": "spam", "status": "open", "details": "x",
         "message_id": f"mc-{x}", "message_kind": "match", "created_at": moment(10)} for x in ("a", "b")
    ])
    flow.act_as(mod)

    rows = {row["id"]: row for row in (await flow.get("/api/moderation/reports")).json()}
    contexts = {x: (await flow.get(f"/api/moderation/reports/r-{x}/context")).json() for x in ("a", "b")}

    # In der Liste das Turnier (für alle Meldungen gebündelt geladen), im Zusammenhang das eigene Spiel.
    assert rows["r-a"]["place"] == rows["r-b"]["place"] == {"kind": "match", "label": "Match-Chat", "name": "Winter-Cup"}
    assert contexts["a"]["place"]["name"] == "Spiel match-A" and contexts["b"]["place"]["name"] == "Spiel match-B"


@pytest.mark.asyncio
async def test_a_shorter_chat_block_never_replaces_a_longer_one(flow):
    mod, paula, otto = await person(flow, "mod", role="moderator"), await person(flow, "paula"), await person(flow, "otto")
    flow.act_as(mod)
    longer = await flow.post(f"/api/moderation/people/{paula['id']}/sanctions", json={"action": "warning", "reason": "30 Tage", "chat_hours": 720})
    assert longer.status_code == 200, longer.text
    created = await report(flow, otto, paula, mod)

    response = await flow.patch(f"/api/moderation/reports/{created['id']}", json={"status": "justified", "resolution_note": "kurz", "chat_hours": 24})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["chat_hours"] is None and body["kept"]["chat_blocked_until"] == longer.json()["chat_blocked_until"]
    active = await flow.db.moderation_sanctions.find({"user_id": paula["id"], "status": "active"}, {"_id": 0}).to_list(5)
    assert [row["id"] for row in active] == [longer.json()["id"]]
    assert await flow.db.moderation_strikes.count_documents({"report_id": created["id"]}) == 1


@pytest.mark.asyncio
async def test_chat_block_takes_only_the_offered_durations(flow):
    mod, paula, otto = await person(flow, "mod", role="moderator"), await person(flow, "paula"), await person(flow, "otto")
    created = await report(flow, otto, paula, mod)

    odd = await flow.patch(f"/api/moderation/reports/{created['id']}", json={"status": "justified", "resolution_note": "x", "chat_hours": 5})

    assert odd.status_code == 422
    assert await flow.db.moderation_strikes.count_documents({}) == 0
