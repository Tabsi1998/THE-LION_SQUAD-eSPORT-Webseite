"""Tickets im Discord (#2252) durch die echte Anwendung - ohne Netz: der Bot und die Räume sind nachgestellt.

Geprüft: ein Raum nur mit Schalter, Ziel und verknüpftem Konto; höchstens einer je Anfrage (auch bei zwei Versuchen);
Rechte der Knöpfe (nur im eigenen Raum, Team = Rolle oder Vereinsverwaltung, die Person nur antworten und schließen);
Antwort aus dem Admin geht in den Raum statt per Mail, ohne Raum wie bisher per Mail; Schließen mit Verlauf per
Direktnachricht und Löschfrist; Löschen nach der Frist; Löschung der Anfrage räumt den Raum mit; /ticket aus dem Discord;
höchstens drei offene Räume je Person über jeden Eingang (auch gleichzeitig) und /ticket je Stunde begrenzt;
die eigene Liste zeigt keine Notiz und keine Discord-Kennungen; die Einstellungen nur mit Vereinsverwaltung."""
import asyncio
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import InterleavedReads, make_flow  # noqa: E402
from models import now_utc  # noqa: E402
from services import discord_ticket_rooms, tickets  # noqa: E402
from spam_forms import form_fields  # noqa: E402

GUILD = "100000000000000001"
CATEGORY = "100000000000000002"
ROLE = "100000000000000003"
OWNER_DISCORD = "300000000000000001"
STAFF_DISCORD = "300000000000000002"
STRANGER_DISCORD = "300000000000000003"


class FakeRooms:
    def __init__(self):
        self.created: list[dict] = []
        self.closed: list[tuple] = []
        self.deleted: list[str] = []
        self.fail_with: str | None = None
        self.counter = 0

    async def create_room(self, **kwargs):
        if self.fail_with:
            return {"ok": False, "reason": self.fail_with}
        self.counter += 1
        self.created.append(kwargs)
        return {"ok": True, "channel_id": f"5000000000000000{self.counter:02d}", "guild_id": kwargs["guild_id"]}

    async def set_closed(self, channel_id, closed, *, name=""):
        self.closed.append((channel_id, closed, name))
        return {"ok": True}

    async def delete_room(self, channel_id):
        self.deleted.append(channel_id)
        return {"ok": True}


class FakeBot:
    def __init__(self):
        self.posts: list[dict] = []
        self.dms: list[dict] = []
        self.offline = False

    async def send_embed(self, channel_id, embed, buttons=None, **kwargs):
        if self.offline:
            return {"ok": False, "reason": "bot_offline"}
        self.posts.append({"channel_id": channel_id, "embed": embed, "buttons": buttons or [], **kwargs})
        return {"ok": True, "message_id": "1", "channel_id": channel_id}

    async def send_dm(self, discord_user_id, embed, buttons=None, image=None):
        self.dms.append({"to": discord_user_id, "embed": embed})
        return {"ok": True}


@pytest_asyncio.fixture
async def flow(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "ticket-tests-secret-with-at-least-32-characters")
    monkeypatch.setenv("FRONTEND_URL", "https://lionsquad.at")
    instance, shutdown = make_flow()
    from services import discord_announcements, discord_runtime

    async def silent(*_args, **_kwargs):
        return None

    rooms, fake_bot = FakeRooms(), FakeBot()
    monkeypatch.setattr(discord_announcements, "notify_board", silent)
    for name in ("create_room", "set_closed", "delete_room"):
        monkeypatch.setattr(discord_ticket_rooms, name, getattr(rooms, name))
    monkeypatch.setattr(discord_runtime.bot, "send_embed", fake_bot.send_embed)
    monkeypatch.setattr(discord_runtime.bot, "send_dm", fake_bot.send_dm)
    instance.rooms, instance.bot = rooms, fake_bot
    # Die Indizes legt database.init_indexes an; hier zählt der eine, auf den open_ticket baut: ein Raum je Anfrage.
    await instance.db.discord_tickets.create_index("contact_id", unique=True)
    await instance.db.discord_guilds.insert_one({"guild_id": GUILD, "name": "Hauptserver", "role": "main", "enabled": True})
    try:
        yield instance
    finally:
        await shutdown()


async def person(flow, name, *, discord_id=None, club=False):
    user = await flow.add_user(role="player", name=name)
    fields = {"email": f"{name.lower()}@lionsquad-test.at", "is_active": True}
    if club:
        fields["areas"] = ["club"]
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    user.update(fields)
    if discord_id:
        await flow.db.platform_links.insert_one({"id": f"l-{name}", "user_id": user["id"], "platform": "discord", "external_id": discord_id})
    return user


async def configure(flow, *, enabled=True, mode="channel", topic="general"):
    await tickets.save_settings(flow.db, {"enabled": enabled, "routes": {topic: {"guild_id": GUILD, "parent_id": CATEGORY, "role_id": ROLE, "mode": mode}}},
                                "test")


async def submit(flow, user, topic="general"):
    flow.act_as(user)
    response = await flow.post("/api/contact/submit", json={"name": user["name"] if "name" in user else "Paula", "email": user["email"], "topic": topic,
                                                            "subject": "Frage zur Liga", "message": "Wann ist der nächste Spieltag?",
                                                            "accept_privacy": True, **form_fields("contact")})
    assert response.status_code == 200, response.text
    return response.json()


async def room_of(flow, contact_id):
    return await flow.db.discord_tickets.find_one({"contact_id": contact_id}, {"_id": 0})


# ---------------------------------------------------------------- Raum öffnen


@pytest.mark.asyncio
async def test_room_only_with_switch_route_and_linked_account(flow):
    linked = await person(flow, "Paula", discord_id=OWNER_DISCORD)
    unlinked = await person(flow, "Otto")
    await configure(flow, enabled=False)
    off = await submit(flow, linked)
    assert off["ticket"] is None and not await room_of(flow, off["id"]), "ausgeschaltet: nur die Anfrage"
    await configure(flow)
    other_topic = await submit(flow, linked, topic="sponsorship")
    assert other_topic["ticket"] is None, "Thema ohne Ziel: nur die Anfrage"
    no_link = await submit(flow, unlinked)
    assert no_link["ticket"] is None and not await room_of(flow, no_link["id"]), "ohne Konto: Mail wie bisher"
    sent = await submit(flow, linked)
    assert sent["ticket"]["url"] == f"https://discord.com/channels/{GUILD}/500000000000000001"
    created = flow.rooms.created[0]
    assert created == {"guild_id": GUILD, "parent_id": CATEGORY, "mode": "channel", "name": created["name"], "discord_user_id": OWNER_DISCORD, "role_id": ROLE}
    assert created["name"].startswith("ticket-") and "paula" not in created["name"].lower(), "kein Name der Person im Kanalnamen"
    opening = flow.bot.posts[0]
    assert opening["content"] == f"<@&{ROLE}>" and opening["mention_role_ids"] == [ROLE], "nur die Rolle wird erwähnt"
    assert [button["label"] for button in opening["buttons"]] == ["Antworten", "Übernehmen", "Schließen"]


@pytest.mark.asyncio
async def test_one_room_per_request_and_failed_attempt_can_retry(flow):
    owner = await person(flow, "Paula", discord_id=OWNER_DISCORD)
    admin = await person(flow, "Vera", club=True)
    await configure(flow)
    flow.rooms.fail_with = "forbidden"
    sent = await submit(flow, owner)
    assert sent["ticket"] is None and (await room_of(flow, sent["id"]))["state"] == "failed"
    flow.act_as(admin)
    inbox = (await flow.get("/api/contact")).json()["items"][0]
    assert inbox["ticket"]["state"] == "failed" and "Kanäle verwalten" in inbox["ticket"]["error"]
    assert "discord_user_id" not in inbox["ticket"], "die Inbox zeigt keine Discord-Kennung"
    flow.rooms.fail_with = None
    retried = await flow.post(f"/api/tickets/contact/{sent['id']}/open")
    assert retried.status_code == 200 and retried.json()["state"] == "open"
    again = await flow.post(f"/api/tickets/contact/{sent['id']}/open")
    assert again.status_code == 200 and again.json()["id"] == retried.json()["id"], "ein zweiter Klick zeigt denselben Raum"
    assert len(flow.rooms.created) == 1, "ein zweiter Klick legt keinen zweiten Raum an"


# ---------------------------------------------------------------- Knöpfe und Rechte


async def opened(flow):
    owner = await person(flow, "Paula", discord_id=OWNER_DISCORD)
    await configure(flow)
    sent = await submit(flow, owner)
    return owner, await room_of(flow, sent["id"])


@pytest.mark.asyncio
async def test_buttons_check_room_and_rights(flow):
    _owner, room = await opened(flow)
    channel = room["channel_id"]
    claim, reopen = tickets.custom_id("claim", room["id"]), tickets.custom_id("reopen", room["id"])
    stranger = await tickets.check_click(flow.db, STRANGER_DISCORD, set(), channel, tickets.custom_id("reply", room["id"]))
    assert stranger == {"ok": False, "reason": "not_allowed"}
    owner_claim = await tickets.check_click(flow.db, OWNER_DISCORD, set(), channel, claim)
    assert owner_claim["reason"] == "staff_only", "die Person übernimmt nicht selbst"
    elsewhere = await tickets.check_click(flow.db, STAFF_DISCORD, {ROLE}, "599999999999999999", claim)
    assert elsewhere["reason"] == "wrong_room", "ein Knopf gilt nur im eigenen Raum"
    assert (await tickets.check_click(flow.db, STAFF_DISCORD, {ROLE}, channel, "tls-ticket:delete:" + room["id"]))["reason"] == "unknown_ticket"
    assert (await tickets.check_click(flow.db, STAFF_DISCORD, {ROLE}, channel, claim))["ok"], "Rolle des Themas = Team"
    assert (await tickets.check_click(flow.db, STAFF_DISCORD, set(), channel, claim))["reason"] == "staff_only"
    await person(flow, "Vera", discord_id=STAFF_DISCORD, club=True)
    assert (await tickets.check_click(flow.db, STAFF_DISCORD, set(), channel, claim))["ok"], "verknüpft mit Vereinsverwaltung = Team"
    result = await tickets.handle_click(flow.db, STAFF_DISCORD, set(), channel, reopen, "Vera")
    assert result == tickets.TEXTS["already_open"]


@pytest.mark.asyncio
async def test_reply_claim_close_reopen_from_discord(flow):
    owner, room = await opened(flow)
    vera = await person(flow, "Vera", discord_id=STAFF_DISCORD, club=True)
    channel = room["channel_id"]
    text = await tickets.handle_reply(flow.db, OWNER_DISCORD, set(), channel, room["id"], "Noch eine Frage dazu", "Paula")
    assert text == "Gesendet."
    contact = await flow.db.contact_messages.find_one({"id": room["contact_id"]}, {"_id": 0})
    assert contact["status"] == "in_progress" and contact["replies"][-1]["team"] is False and contact["replies"][-1]["source"] == "discord"
    result = await tickets.handle_click(flow.db, STAFF_DISCORD, set(), channel, tickets.custom_id("claim", room["id"]), "Vera")
    assert result == "Übernommen."
    contact = await flow.db.contact_messages.find_one({"id": room["contact_id"]}, {"_id": 0})
    assert contact["assigned_to"] == vera["id"], "übernommen heißt zuständig in der Inbox"
    await tickets.handle_reply(flow.db, STAFF_DISCORD, set(), channel, room["id"], "Am Samstag.", "Vera")
    contact = await flow.db.contact_messages.find_one({"id": room["contact_id"]}, {"_id": 0})
    assert contact["status"] == "answered" and contact["replies"][-1]["team"] is True
    result = await tickets.handle_click(flow.db, OWNER_DISCORD, set(), channel, tickets.custom_id("close", room["id"]), "Paula")
    assert result == "Geschlossen."
    closed = await room_of(flow, room["contact_id"])
    assert closed["state"] == "closed" and closed["delete_after"][:10] == (now_utc() + timedelta(days=30)).date().isoformat(), "Vorgabe 30 Tage"
    assert flow.rooms.closed[-1] == (channel, True, f"geschlossen-{room['id'][:6]}")
    dm = flow.bot.dms[-1]
    assert dm["to"] == OWNER_DISCORD and "Am Samstag." in dm["embed"]["description"] and "Noch eine Frage dazu" in dm["embed"]["description"]
    assert (await flow.db.contact_messages.find_one({"id": room["contact_id"]}))["status"] == "closed"
    late = await tickets.handle_reply(flow.db, OWNER_DISCORD, set(), channel, room["id"], "Und noch was", "Paula")
    assert late == tickets.TEXTS["closed"], "ins geschlossene Ticket geht nichts"
    result = await tickets.handle_click(flow.db, OWNER_DISCORD, set(), channel, tickets.custom_id("reopen", room["id"]), "Paula")
    assert result == tickets.TEXTS["staff_only"]
    result = await tickets.handle_click(flow.db, STAFF_DISCORD, {ROLE}, channel, tickets.custom_id("reopen", room["id"]), "Vera")
    assert result == "Wieder geöffnet."
    reopened = await room_of(flow, room["contact_id"])
    assert reopened["state"] == "open" and reopened["delete_after"] is None, "wieder offen hält die Frist an"
    assert owner["id"] == contact["user_id"]


# ---------------------------------------------------------------- Admin


@pytest.mark.asyncio
async def test_admin_reply_goes_to_room_and_falls_back_to_mail(flow):
    _owner, room = await opened(flow)
    admin = await person(flow, "Vera", club=True)
    flow.act_as(admin)
    mails_before = await flow.db.mail_jobs.count_documents({"template_key": "contact_reply"})
    sent = await flow.post(f"/api/contact/{room['contact_id']}/reply", json={"text": "Am Samstag um 18 Uhr.", "request_id": "antwort-0001"})
    assert sent.status_code == 200, sent.text
    assert flow.bot.posts[-1]["embed"]["description"] == "Am Samstag um 18 Uhr." and flow.bot.posts[-1]["channel_id"] == room["channel_id"]
    assert await flow.db.mail_jobs.count_documents({"template_key": "contact_reply"}) == mails_before, "im Raum statt per Mail"
    posts = len(flow.bot.posts)
    again = await flow.post(f"/api/contact/{room['contact_id']}/reply", json={"text": "Am Samstag um 18 Uhr.", "request_id": "antwort-0001"})
    assert again.status_code == 200 and len(flow.bot.posts) == posts, "derselbe Klick postet nicht zweimal"
    flow.bot.offline = True
    await flow.post(f"/api/contact/{room['contact_id']}/reply", json={"text": "Nachtrag", "request_id": "antwort-0002"})
    assert await flow.db.mail_jobs.count_documents({"template_key": "contact_reply"}) == mails_before + 1, "Discord aus: wie bisher die Mail"


@pytest.mark.asyncio
async def test_close_in_inbox_closes_room_and_purge_deletes_after_deadline(flow):
    _owner, room = await opened(flow)
    admin = await person(flow, "Vera", club=True)
    flow.act_as(admin)
    patched = await flow.patch(f"/api/contact/{room['contact_id']}", json={"status": "closed"})
    assert patched.status_code == 200 and patched.json()["ticket"]["state"] == "closed"
    result = await tickets.purge_due(flow.db)
    assert result == 0, "vor der Frist bleibt der Raum"
    result = await tickets.purge_due(flow.db, now=now_utc() + timedelta(days=31))
    assert result == 1
    assert flow.rooms.deleted == [room["channel_id"]]
    gone = await room_of(flow, room["contact_id"])
    assert gone["deleted_at"] and tickets.public_ticket(gone)["url"] == ""
    reopen = await flow.post(f"/api/tickets/contact/{room['contact_id']}/reopen")
    assert reopen.status_code == 409, "ein gelöschter Raum geht nicht wieder auf"


@pytest.mark.asyncio
async def test_deleting_request_takes_room_and_ids_along(flow):
    _owner, room = await opened(flow)
    flow.act_as(await person(flow, "Vera", club=True))
    deleted = await flow.delete(f"/api/contact/{room['contact_id']}")
    assert deleted.status_code == 200
    kept = await room_of(flow, room["contact_id"])
    assert kept["discord_user_id"] is None and kept["user_id"] is None and kept["state"] == "closed"
    result = await tickets.purge_due(flow.db, now=now_utc() + timedelta(seconds=1))
    assert result == 1 and flow.rooms.deleted == [room["channel_id"]]


@pytest.mark.asyncio
async def test_settings_need_club_area_and_known_server(flow):
    flow.act_as(await person(flow, "Otto"))
    assert (await flow.get("/api/tickets/settings")).status_code == 403
    flow.act_as(await person(flow, "Vera", club=True))
    body = {"enabled": True, "routes": {"general": {"guild_id": "199999999999999999", "parent_id": CATEGORY, "role_id": ROLE}}}
    refused = await flow.put("/api/tickets/settings", json=body)
    assert refused.status_code == 400, "nur Server aus dem Verzeichnis"
    body["routes"]["general"]["guild_id"] = GUILD
    body["routes"]["unsinn"] = {"guild_id": GUILD, "parent_id": CATEGORY, "role_id": ROLE}
    body["routes"]["press"] = {"guild_id": GUILD, "parent_id": "kein-id", "role_id": ROLE}
    saved = await flow.put("/api/tickets/settings", json=body)
    assert saved.status_code == 200 and sorted(saved.json()["routes"]) == ["general"], "unbekannte Themen und halbe Ziele fallen heraus"
    assert saved.json()["delete_after_days"] == 30


# ---------------------------------------------------------------- /ticket und eigene Liste


@pytest.mark.asyncio
async def test_ticket_command_from_discord(flow):
    owner = await person(flow, "Paula", discord_id=OWNER_DISCORD)
    await configure(flow)
    assert [row["value"] for row in await tickets.topic_choices(flow.db, GUILD)] == ["general"]
    assert await tickets.topic_choices(flow.db, "199999999999999999") == [], "andere Server: andere Themen"
    result = await tickets.open_from_discord(flow.db, STRANGER_DISCORD, GUILD, "general", "Hallo", "Eine Frage")
    assert result == tickets.TEXTS["not_linked"]
    result = await tickets.open_from_discord(flow.db, OWNER_DISCORD, "199999999999999999", "general", "Hallo", "Eine Frage")
    assert result == tickets.TEXTS["no_route"]
    answer = await tickets.open_from_discord(flow.db, OWNER_DISCORD, GUILD, "general", "Hallo", "Eine Frage")
    assert answer == "Dein Ticket ist offen: <#500000000000000001>"
    contact = await flow.db.contact_messages.find_one({"user_id": owner["id"]}, {"_id": 0})
    assert contact["source"] == "discord" and contact["email"] == owner["email"]
    for _ in range(tickets.MAX_OPEN_PER_PERSON - 1):
        await tickets.open_from_discord(flow.db, OWNER_DISCORD, GUILD, "general", "Hallo", "Eine Frage")
    result = await tickets.open_from_discord(flow.db, OWNER_DISCORD, GUILD, "general", "Hallo", "Eine Frage")
    assert result == tickets.TEXTS["too_many"]


@pytest.mark.asyncio
async def test_limit_applies_to_contact_form_and_inbox(flow):
    """Die Grenze gilt in ``open_ticket`` - also auch für das Formular und „Raum öffnen“ in der Inbox (QA #3164)."""
    owner = await person(flow, "Paula", discord_id=OWNER_DISCORD)
    admin = await person(flow, "Vera", club=True)
    await configure(flow)
    sent = [await submit(flow, owner) for _ in range(tickets.MAX_OPEN_PER_PERSON)]
    assert all(row["ticket"] for row in sent)
    over = await submit(flow, owner)
    assert over["ticket"] is None, "über der Grenze bleibt es eine Anfrage in der Inbox"
    assert len(flow.rooms.created) == tickets.MAX_OPEN_PER_PERSON, "kein weiterer Kanal"
    flow.act_as(admin)
    refused = await flow.post(f"/api/tickets/contact/{over['id']}/open")
    assert refused.status_code == 409 and refused.json()["detail"] == tickets.TEAM_TEXTS["too_many"]
    assert len(flow.rooms.created) == tickets.MAX_OPEN_PER_PERSON
    again = await flow.post(f"/api/tickets/contact/{sent[0]['id']}/open")
    assert again.status_code == 200, "ein schon offener Raum zählt nicht gegen sich selbst"
    await tickets.close_ticket(flow.db, await room_of(flow, sent[0]["id"]), "Vera")
    opened_now = await flow.post(f"/api/tickets/contact/{over['id']}/open")
    assert opened_now.status_code == 200 and opened_now.json()["state"] == "open", "nach dem Schließen geht der Raum auf"


@pytest.mark.asyncio
async def test_limit_holds_for_simultaneous_requests(flow):
    """Zwei Anfragen gleichzeitig auf den letzten Platz: höchstens eine bekommt den Raum (vorher: beide)."""
    owner = await person(flow, "Paula", discord_id=OWNER_DISCORD)
    await configure(flow)
    for _ in range(tickets.MAX_OPEN_PER_PERSON - 1):
        await submit(flow, owner)
    contacts = []
    for index in range(2):
        contact = {"id": f"race-{index}", "topic": "general", "subject": "Frage", "message": "Noch eine Frage", "user_id": owner["id"], "status": "new"}
        await flow.db.contact_messages.insert_one(dict(contact))
        contacts.append(contact)
    gate = InterleavedReads(flow.db, "discord_tickets", parties=2, before=("insert_one",))
    results = await asyncio.gather(*(tickets.open_ticket(gate, contact) for contact in contacts))
    assert sum(bool(result["ok"]) for result in results) <= 1
    assert {result["reason"] for result in results if not result["ok"]} == {"too_many"}
    active = await flow.db.discord_tickets.count_documents({"user_id": owner["id"], "state": {"$in": ["opening", "open"]}})
    assert active == tickets.MAX_OPEN_PER_PERSON and len(flow.rooms.created) == tickets.MAX_OPEN_PER_PERSON


@pytest.mark.asyncio
async def test_ticket_command_is_rate_limited_when_rooms_fail(flow, monkeypatch):
    """Geht der Raum nicht auf (z. B. Recht fehlt), zählt die Grenze nicht - die Anfragen je Stunde schon, samt Vorstand."""
    from services import discord_announcements

    board: list[str] = []

    async def count_board(_kind, text, *_args, **_kwargs):
        board.append(text)

    monkeypatch.setattr(discord_announcements, "notify_board", count_board)
    owner = await person(flow, "Paula", discord_id=OWNER_DISCORD)
    await configure(flow)
    flow.rooms.fail_with = "forbidden"
    answers = [await tickets.open_from_discord(flow.db, OWNER_DISCORD, GUILD, "general", "Hallo", "Eine Frage")
               for _ in range(tickets.DISCORD_REQUESTS_PER_WINDOW + 2)]
    assert all("ging nicht auf" in answer for answer in answers[: tickets.DISCORD_REQUESTS_PER_WINDOW])
    assert answers[tickets.DISCORD_REQUESTS_PER_WINDOW:] == [tickets.TEXTS["too_fast"]] * 2
    assert len(board) == tickets.DISCORD_REQUESTS_PER_WINDOW, "der Vorstand wird nicht weiter geweckt"
    assert await flow.db.contact_messages.count_documents({"user_id": owner["id"]}) == tickets.DISCORD_REQUESTS_PER_WINDOW
    old = (now_utc() - tickets.DISCORD_WINDOW - timedelta(minutes=1)).isoformat()
    await flow.db.contact_messages.update_many({"user_id": owner["id"]}, {"$set": {"created_at": old}})
    later = await tickets.open_from_discord(flow.db, OWNER_DISCORD, GUILD, "general", "Hallo", "Eine Frage")
    assert "ging nicht auf" in later, "nach einer Stunde geht es wieder"


@pytest.mark.asyncio
async def test_own_list_shows_history_without_internal_fields(flow):
    owner, room = await opened(flow)
    await flow.db.contact_messages.update_one({"id": room["contact_id"]}, {"$set": {"internal_note": "geheim"}})
    await tickets.handle_reply(flow.db, OWNER_DISCORD, set(), room["channel_id"], room["id"], "Noch eine Frage", "Paula")
    flow.act_as(owner)
    data = (await flow.get("/api/tickets/mine")).json()["items"]
    assert len(data) == 1 and data[0]["replies"][0]["text"] == "Noch eine Frage" and data[0]["ticket"]["state"] == "open"
    assert "internal_note" not in data[0] and "assigned_to" not in data[0] and "discord_user_id" not in data[0]["ticket"]
    assert not {"error", "mode", "delete_after", "discord_user_id"} & set(data[0]["ticket"]), "nichts, was nur das Team braucht"
    flow.act_as(await person(flow, "Otto"))
    assert (await flow.get("/api/tickets/mine")).json()["items"] == [], "nur die eigenen"


@pytest.mark.asyncio
async def test_own_list_hides_the_team_text_of_a_failed_room(flow):
    owner = await person(flow, "Paula", discord_id=OWNER_DISCORD)
    await configure(flow)
    flow.rooms.fail_with = "forbidden"
    await tickets.open_from_discord(flow.db, OWNER_DISCORD, GUILD, "general", "Hallo", "Eine Frage")
    flow.act_as(owner)
    room = (await flow.get("/api/tickets/mine")).json()["items"][0]["ticket"]
    assert room["state"] == "failed" and "error" not in room


def test_room_overwrites_hide_the_room_from_everyone_else():
    """Die Rechte des Kanals mit echten discord.py-Werten: @everyone sieht nichts, Person und Rolle lesen, schreiben aber nicht
    (geantwortet wird über den Knopf), der Bot darf den Kanal später schließen und löschen."""
    import discord

    class Thing:
        def __init__(self, ident):
            self.id = ident

        def __hash__(self):
            return hash(self.id)

    everyone, me, member, role = Thing(1), Thing(2), Thing(3), Thing(4)
    guild = type("Guild", (), {"default_role": everyone, "me": me})()
    overwrites = discord_ticket_rooms.room_overwrites(discord, guild, member, role)
    assert set(overwrites) == {everyone, me, member, role}, "niemand sonst bekommt ein Recht"
    assert overwrites[everyone].view_channel is False
    for reader in (member, role):
        allowed = overwrites[reader]
        assert allowed.view_channel is True and allowed.read_message_history is True
        assert allowed.send_messages is False and allowed.create_private_threads is False and allowed.send_messages_in_threads is False
    assert overwrites[me].manage_channels is True and overwrites[me].send_messages is True
